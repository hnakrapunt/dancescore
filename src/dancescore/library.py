"""Declarative libraries are the source for defaults, documentation and schemas."""

import functools
import json
import re
import string
from copy import copy, deepcopy
from importlib.resources import files
from itertools import accumulate, chain, product, repeat
from pathlib import Path

from jsonschema import Draft7Validator
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from .errors import DanceError, placed
from .messages import message
from .movement import (
    FUNCTIONS,
    SETS,
    SHAPES,
    V,
    compile_movements,
    formula,
    starting_places,
    work_out,
)


def load_yaml(path):
    path = Path(path)
    try:
        return parse_yaml(path.read_text(), path)
    except (OSError, UnicodeError) as exc:
        raise DanceError(getattr(exc, "strerror", None) or exc, within=path) from exc


def parse_yaml(text, path):
    try:
        yaml = YAML(typ="rt")  # YAML 1.2, locations, duplicate-key errors, no code execution
        data = yaml.load(text)
        json.dumps(data, allow_nan=False)
    except (OSError, YAMLError, TypeError, ValueError) as exc:
        # What the parser found and where, without the lines around it.
        if mark := getattr(exc, "problem_mark", None):
            within = f"{path}:{mark.line + 1}:{mark.column + 1}"
            raise DanceError(exc.problem, within=within) from exc
        raise DanceError(exc, within=path) from exc
    return data


def whole(least, most, description):
    return {
        "type": "number",
        "minimum": least,
        "maximum": most,
        "multipleOf": 1,
        "description": description,
    }


# A length that grows with the set.
PER_COUPLE = {
    "type": "object",
    "properties": {
        "per-couple": whole(1, 64, "Counts for each couple in the set."),
        "plus": whole(-256, 256, "Counts added to that, or taken away."),
    },
    "required": ["per-couple"],
    "additionalProperties": False,
}
# A length that is whatever the round has left of a phrase.
FILL = {
    "type": "object",
    "properties": {"fill": whole(2, 64, "The length of the phrase to fill, in counts.")},
    "required": ["fill"],
    "additionalProperties": False,
}


IDENTIFIER = r"^[a-z][a-z0-9-]*$"
# The words for a figure: its short call, and the fuller one for teaching.
SAID = ("call", "teaching")
TIMES = {
    0.25: "a quarter of the way",
    0.5: "halfway",
    0.75: "three quarters",
    1: "once round",
    1.25: "once and a quarter",
    1.5: "once and a half",
    2: "twice round",
}


class Said(string.Formatter):
    """Fills a call or a teaching line, putting a parameter into a caller's words.

    `{turns:times}` says how far round, as "once and a half". `{hands:none=no hands|by
    the hand}` says the words given for the value, or the last ones for any other."""

    def format_field(self, value, spec):
        if spec == "times":
            if value not in TIMES:
                raise ValueError(message("library.no-words", value=value))
            return TIMES[value]
        if "|" in spec or "=" in spec:
            choices = spec.split("|")
            otherwise = "" if "=" in choices[-1] else choices.pop()
            words = dict(choice.split("=", 1) for choice in choices)
            return words.get(str(value), otherwise)
        return super().format_field(value, spec)


def say(template, params):
    return Said().vformat(template, (), params)


# The libraries every dance has: the movements, and the figures that dance them.
FAMILIES = (
    "partners",
    "couples",
    "corners",
    "contras",
    "hands-four",
    "whole-set",
    "rings",
    "round-for-four",
    "threes",
    "everyone",
)
BUILTIN = ("movements", "formations", *(f"english-country/{family}" for family in FAMILIES))
# The icon of a figure whose library gives it none.
PLAIN_ICON = "move"
# A call may be timed to a quarter of a count.
CALL_LEAD = {"type": "number", "minimum": 1, "maximum": 16, "multipleOf": 0.25}
# Dancing is counted in whole counts.
STEPS = {"type": "number", "minimum": 1, "multipleOf": 1, "maximum": 256}
# A figure can take longer in a longer set, so its counts can depend on the set's size.
COUNTS = {
    "anyOf": [STEPS, PER_COUPLE],
    "description": "Whole dancing counts, or so many for each couple in the set.",
}
FILLING = {
    "anyOf": [STEPS, PER_COUPLE, FILL],
    "description": "Whole dancing counts, so many for each couple in the set, or what is left of a phrase.",
}
# Where and when a figure may be danced. An alias inherits these with everything else.
RULES = {
    "formations": {
        "type": "array",
        "minItems": 1,
        "uniqueItems": True,
        "items": {"type": "string"},
        "description": "The formations this figure can be danced in, or families of them.",
    },
    "fewest": {
        "type": "integer",
        "minimum": 1,
        "description": "The fewest couples there must be to dance this figure: one unless given.",
    },
}
FIGURE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "description": {"type": "string"},
        "extends": {"type": "string"},
        "motion": {"type": "string", "description": "The movement this figure dances."},
        "icon": {
            "type": "string",
            "description": "One of the library's icons, in place of its movement's.",
        },
        "sequence": {"type": "array", "minItems": 1, "maxItems": 256},
        "defaults": {"type": "object"},
        "parameters": {"type": "object"},
        "call": {"type": "string"},
        "teaching": {"type": "string"},
        "paths": {
            "const": "whole",
            "description": "For a sequence: dancers who keep moving from one of its figures "
            "into the next show their path to the end of the sequence.",
        },
        **RULES,
    },
}
FORMULA = {"type": ["string", "number", "boolean"]}
FORMULAS = {"type": "object", "additionalProperties": FORMULA}
WHO = {"anyOf": [{"type": "string"}, {"type": "array", "items": {"type": "string"}}]}
HAND = {"type": "string", "description": "left, right, or a formula that gives one of them."}
# A movement is the geometry behind figures: who stands where, facing which way, holding whom.
MOVEMENT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "extends": {
            "type": "string",
            "description": "A movement to take everything from but the parameters. Its `let` "
            "can fix a parameter of that movement.",
        },
        "parameters": {
            "type": "object",
            "description": "What a figure may set, each a JSON Schema. Figures also set counts.",
        },
        "set": {
            "description": "The shape of set the movement is danced in, which names its dancers.",
            "anyOf": [
                {"enum": list(SHAPES)},
                {
                    "type": "object",
                    "required": ["shape"],
                    "properties": {"shape": {"enum": list(SHAPES)}},
                    "additionalProperties": FORMULA,
                },
            ],
        },
        "icon": {"type": "string", "description": "The icon for figures that dance this."},
        "in-place": {
            "type": "boolean",
            "description": "Dancers hardly leave their places, yet all who move are dancing.",
        },
        "fills": {
            "type": "boolean",
            "description": "Its figures may last for whatever is left of a phrase, as a wait can.",
        },
        "paths-ahead": {
            "type": ["number", "string"],
            "description": "The share of the movement each path is shown ahead of its dancer, where whole paths would cross and recross: a number, or a formula of couples.",
        },
        "settle": {
            "type": "boolean",
            "description": "Ease into a new facing over the first count. On unless set false.",
        },
        "let": {**FORMULAS, "description": "Values and functions the whole set shares."},
        "each": {**FORMULAS, "description": "Values and functions worked out for each dancer."},
        "relations": {
            **FORMULAS,
            "description": "Further dancers each one knows, as the name of a relation the set gives.",
        },
        "require": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["that", "else"],
                "additionalProperties": False,
                "properties": {
                    "that": FORMULA,
                    "each": {"type": "boolean"},
                    "else": {"type": "string"},
                },
            },
        },
        "dancers": {
            "type": "array",
            "description": "Rules that place dancers. Each dancer takes the first that applies.",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "who": WHO,
                    "if": FORMULA,
                    "let": FORMULAS,
                    "at": FORMULA,
                    "facing": FORMULA,
                },
            },
        },
        "hands": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["with", "give"],
                "additionalProperties": False,
                "properties": {
                    "who": WHO,
                    "with": {"type": "string"},
                    "when": FORMULA,
                    "raised": {
                        **FORMULA,
                        "description": "Whether the hands are held up: true for an arch, or a formula giving 'self' or 'other' for a turn under them by the one who gives the hand or the one who takes it. Raised arms are drawn over whoever is under them, and never over the dancers whose arms they are.",
                    },
                    "give": {
                        "anyOf": [
                            {"const": "both"},
                            {"type": "array", "items": HAND, "minItems": 2, "maxItems": 2},
                        ]
                    },
                },
            },
        },
    },
}
# A formation is how a set stands at the start and how each round is made up of it.
FORMATION_SCHEMA = {
    "type": "object",
    "required": ["description", "group", "start", "sets", "ends"],
    "additionalProperties": False,
    "properties": {
        "description": {"type": "string"},
        "group": {"type": "string", "description": "The heading the library page lists it under."},
        "label": {"type": "string", "description": "A few words for it beside a dance's title."},
        "couples": {
            "type": "integer",
            "minimum": 1,
            "description": "The number of units in a fixed set. Others take any number.",
        },
        "unit": {
            "type": "array",
            "minItems": 2,
            "items": {"enum": ["men", "women"]},
            "description": "The roles of the dancers who stand together: a couple unless given.",
        },
        "units": {"type": "string", "description": "What to call the units: couples unless given."},
        "start": {
            "type": "object",
            "required": ["at", "facing"],
            "additionalProperties": False,
            "description": "Where each dancer stands and faces: formulas of unit, member, units "
            "and i, the dancer's number. In facing, here is where they stand.",
            "properties": {"at": FORMULA, "facing": FORMULA},
        },
        "rounds": {
            "enum": ["home", "minor-sets", "to-the-bottom", "next-partner"],
            "description": "How each round is made up and where it takes everyone. home: one set, "
            "back in place. minor-sets: neighboring units dance together in twos, or as "
            "`minor` says, and the first of each passes on, waiting a round at each end. to-the-bottom: one set, the top couple going "
            "to the bottom. next-partner: couples round a circle, each man coming beside a woman, "
            "the same or a new one.",
        },
        "sets": {
            "type": "array",
            "uniqueItems": True,
            "items": {"enum": list(SETS)},
            "description": "The sets and pairs its dancers can form, at the start or on the way.",
        },
        "ends": {
            "type": "array",
            "minItems": 1,
            "description": "What must hold of every dancer when a round ends, in the order it is "
            "checked: formulas of here, where they stand; began, where they stood when it began; "
            "goal, where `rounds` takes them; waiting, whether they sat it out; and beside, the "
            "side of the men the women of a ring are on: right, left or None.",
            "items": {
                "type": "object",
                "required": ["that", "else"],
                "additionalProperties": False,
                "properties": {
                    "that": FORMULA,
                    "else": {"type": "string", "description": "What to say when it does not hold."},
                },
            },
        },
        "fewest": {
            "type": "integer",
            "minimum": 1,
            "description": "The fewest units a set of any number can have: one unless given.",
        },
        "minor": {
            "type": "integer",
            "minimum": 2,
            "maximum": 3,
            "description": "How many units dance together in minor sets: two unless given.",
        },
        "waiting": {
            "enum": ["face-in", "cross-over"],
            "description": "What a couple waiting out at an end does: turn to face back in, or "
            "also change sides.",
        },
        "lengthwise": {
            "type": "boolean",
            "description": "A long set down the room, which the player can show a part of.",
        },
    },
}
LIBRARY_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "type": "object",
    "required": ["format", "id"],
    "additionalProperties": False,
    "properties": {
        "format": {"const": "dancescore-library/0.1"},
        "id": {"type": "string"},
        "figures": {
            "type": "object",
            "minProperties": 1,
            "patternProperties": {IDENTIFIER: FIGURE_SCHEMA},
            "additionalProperties": False,
        },
        "formations": {
            "type": "object",
            "patternProperties": {IDENTIFIER: FORMATION_SCHEMA},
            "additionalProperties": False,
        },
        "constants": {
            **FORMULAS,
            "description": "Named measurements for movement formulas, each able to use those above.",
        },
        "functions": {
            **FORMULAS,
            "description": "Functions for movement formulas, written as name(arguments).",
        },
        "movements": {
            "type": "object",
            "patternProperties": {IDENTIFIER: MOVEMENT_SCHEMA},
            "additionalProperties": False,
        },
        "families": {
            "type": "object",
            "description": "Names for several formations at once, for figures to list.",
            "patternProperties": {
                IDENTIFIER: {"type": "array", "minItems": 1, "items": {"type": "string"}}
            },
            "additionalProperties": False,
        },
        "settings": {
            "type": "object",
            "description": "The words for a setting of a move, where a move is listed with what "
            "was set: a template that refers to it in braces, as a call does.",
            "patternProperties": {IDENTIFIER: {"type": "string"}},
            "additionalProperties": False,
        },
        "icons": {
            "type": "object",
            "description": "Named drawings for moves: the path of an SVG 24 units square, drawn as a line.",
            "patternProperties": {
                IDENTIFIER: {
                    "type": "string",
                    "pattern": "^[MLHVCSQTAZmlhvcsqtaz0-9 ,.-]+$",
                    "maxLength": 600,
                }
            },
            "additionalProperties": False,
        },
    },
}


def packaged(name):
    """A file of the package's own data. The app carries each as JSON, which is YAML too and far
    quicker to read."""
    text = files("dancescore").joinpath(f"data/{name}.yaml").read_text(encoding="utf-8")
    return json.loads(text if text.startswith("{") else json.dumps(parse_yaml(text, name)))


@functools.cache
def checked_library():
    return Draft7Validator(LIBRARY_SCHEMA)


@functools.cache
def builtin_library():
    """What every dance has, worked out once. Any other library starts from a copy of it."""
    library = Library.__new__(Library)
    library.ids = []
    library.geometry = {"constants": {}, "functions": {}, "movements": {}}
    for kind in ("raw", "figures", "families", "formations", "ends", "icons", "settings"):
        setattr(library, kind, {})
    library.add({name: packaged(name) for name in BUILTIN})
    return library


def library_of(paths, loader=load_yaml):
    """The library of a dance that names these files, which for none is the same one each time."""
    return Library(paths, loader=loader) if paths else builtin_library()


class Library:
    def __init__(self, paths=(), *, loader=load_yaml):
        known = vars(builtin_library())
        self.__dict__ |= {kind: copy(value) for kind, value in known.items()}
        self.geometry = {kind: dict(named) for kind, named in self.geometry.items()}
        if paths:
            self.add({path: loader(path) for path in paths})

    def add(self, libraries):
        """Take in the libraries read from these files, which build on those already here."""
        for path, data in libraries.items():
            if error := next(checked_library().iter_errors(data), None):
                raise DanceError(error.message, within=path)
            self._name(data)
        if any(data.get(kind) for data in libraries.values() for kind in self.geometry):
            self.movements, self.constants, self.context = compile_movements(**self.geometry)
        added = [name for data in libraries.values() for name in data.get("figures", {})]
        for name in added:
            self._resolve(name, [])
        self._check_macros(added)
        for name in chain.from_iterable(data.get("formations", {}) for data in libraries.values()):
            self._check_formation(name)
        for name in added:
            if self.icon(name) not in self.icons:
                raise DanceError(message("library.unknown-icon", name=name, icon=self.icon(name)))

    def _name(self, data):
        """Enter what a library names, none of which may have been named before."""
        if data["id"] in self.ids:
            raise DanceError(message("library.duplicate-id", name=data["id"]))
        self.ids.append(data["id"])

        def new(kind, known, problem, /, **values):
            for name, definition in data.get(kind, {}).items():
                if name in known:
                    raise DanceError(message(problem, name=name, **values))
                yield name, definition

        for kind, known in self.geometry.items():
            known |= new(kind, known, "library.duplicate-name", kind=kind)
        for name, definition in new("formations", self.formations, "library.duplicate-formation"):
            self.formations[name] = {
                "unit": ["men", "women"],
                "units": "couples",
                "rounds": "home",
                "fewest": 1,
                "minor": 2,
                "waiting": "face-in",
                "lengthwise": False,
                **definition,
            }
            self.ends[name] = [
                (formula(rule["that"], f"{name}.ends"), rule["else"]) for rule in definition["ends"]
            ]
        for name, words in new("settings", self.settings, "library.duplicate-setting"):
            if {field for _, field, _, _ in Said().parse(words) if field is not None} != {name}:
                raise DanceError(message("library.setting-words", name=name))
            self.settings[name] = words
        self.families |= new("families", self.families, "library.duplicate-formation")
        self.icons |= new("icons", self.icons, "library.duplicate-icon")
        self.raw |= new("figures", self.raw, "library.duplicate-move")

    def worded(self, key, value):
        """A setting of a move in words, or None where the library has none for that value."""
        try:
            words = say(self.settings.get(key, ""), {key: value})
        except ValueError:
            return None
        return words.strip() or None

    def danced_in(self, name):
        """The formations a figure is danced in: for one made of others, those they share."""
        figure = self.figures[name]
        if "sequence" not in figure:
            return figure["formations"]
        parts = [self.danced_in(self.step(step)[0]) for step in figure["sequence"]]
        return [formation for formation in parts[0] if all(formation in part for part in parts)]

    def icon(self, name):
        """The name of a figure's icon: its own, or its movement's, or that of the first figure
        it is made of. One with none takes the plain icon every library has."""
        figure = self.figures[name]
        if "icon" in figure:
            return figure["icon"]
        if "motion" in figure:
            return self.movements[figure["motion"]].icon or PLAIN_ICON
        first = figure["sequence"][0]
        return self.icon(first if isinstance(first, str) else next(iter(first)))

    def _resolve(self, name, stack):
        if name in self.figures:
            return self.figures[name]
        if name in stack or len(stack) > 64 or name not in self.raw:
            raise DanceError(message("library.cyclic-extends", names=" -> ".join([*stack, name])))
        own = deepcopy(self.raw[name])
        parent = own.pop("extends", None)
        if "formations" in own:
            families = [self.families.get(name, [name]) for name in own["formations"]]
            own["formations"] = list(dict.fromkeys(chain.from_iterable(families)))
        result = deepcopy(self._resolve(parent, [*stack, name])) if parent else {}
        for key, value in own.items():
            if key in ("defaults", "parameters"):
                result.setdefault(key, {}).update(value)
            else:
                result[key] = value
        if ("motion" in result) == ("sequence" in result):
            raise DanceError(message("library.motion-or-sequence", name=name))
        if "paths" in result and "sequence" not in result:
            raise DanceError(message("library.paths-whole", name=name))
        if "sequence" in result:
            if result.get("parameters") or result.get("defaults"):
                raise DanceError(message("library.sequence-parameters", name=name))
            if any(rule in result for rule in RULES):
                raise DanceError(message("library.sequence-rules", name=name))
            # A sequence with a call of its own is called once, for all of its figures.
            if ("call" in result) != ("teaching" in result):
                raise DanceError(message("library.call-and-teaching", name=name))
            for key in ("call", "teaching"):
                if any(field for _, field, _, _ in string.Formatter().parse(result.get(key, ""))):
                    raise DanceError(message("library.sequence-words", name=name, key=key))
        else:
            if result["motion"] not in self.movements:
                raise DanceError(
                    message("library.unknown-movement", name=name, movement=result["motion"])
                )
            contract = self.contract(result["motion"])
            params = result.setdefault("parameters", {})
            for param, spec in contract.items():
                params.setdefault(param, deepcopy(spec))
            defaults = result.get("defaults", {})
            if set(defaults) != set(contract) or set(params) != set(contract):
                raise DanceError(
                    message("library.parameters-differ", name=name, parameters=sorted(contract))
                )
            for param, spec in params.items():
                try:
                    Draft7Validator.check_schema(spec)
                    Draft7Validator(spec).validate(defaults[param])
                    Draft7Validator(contract[param]).validate(defaults[param])
                except Exception as exc:
                    raise DanceError(
                        message(
                            "library.invalid-parameter",
                            name=name,
                            key=param,
                            error=getattr(exc, "message", exc),
                        )
                    ) from exc
                # A choice the movement does not have could never be danced.
                for value in spec.get("enum", []) if isinstance(spec, dict) else []:
                    if not Draft7Validator(contract[param]).is_valid(value):
                        raise DanceError(
                            message(
                                "library.unsupported-choice",
                                name=name,
                                key=param,
                                value=value,
                                movement=result["motion"],
                            )
                        )
            for param, spec in list(params.items()):
                native = contract[param]
                if spec != native and (
                    not isinstance(spec, dict) or native not in spec.get("allOf", [])
                ):
                    params[param] = {"allOf": [deepcopy(native), spec]}
            for key in ("call", "teaching", "formations"):
                if key not in result:
                    raise DanceError(message("library.missing", name=name, key=key))
            for formation in result["formations"]:
                if formation not in self.formations:
                    raise DanceError(
                        message("library.unknown-formation", name=name, formation=formation)
                    )
                for formed in self.sets_formed(result):
                    if formed not in ("group", *self.formations[formation]["sets"]):
                        raise DanceError(
                            message("library.no-set", name=name, formation=formation, set=formed)
                        )
            for key in ("call", "teaching"):
                try:
                    for _, field, _, _ in string.Formatter().parse(result[key]):
                        if field and (not re.fullmatch(IDENTIFIER, field) or field not in params):
                            raise ValueError(message("library.unknown-placeholder", name=field))
                    say(result[key], defaults)
                except (ValueError, KeyError, TypeError) as exc:
                    raise DanceError(exc, within=f"{name}.{key}") from exc
        self.figures[name] = result
        return result

    def sets_formed(self, figure):
        """Every set a figure can be danced in, whichever of its choices are made."""
        movement = self.movements[figure["motion"]]
        deciding = movement.chooses_pair()
        choices = [
            [
                value
                for value in movement.parameters[key]["enum"]
                if Draft7Validator(figure["parameters"][key]).is_valid(value)
            ]
            for key in deciding
        ]
        return {movement.set_formed(dict(zip(deciding, chosen))) for chosen in product(*choices)}

    def formulas(self):
        """What any formula can use."""
        return {"__builtins__": {}, "V": V, **FUNCTIONS, **self.context}

    def start(self, formation, units):
        """The dancers of a formation with this many units, and where they stand."""
        spec = self.formations[formation]
        roles = spec["unit"]
        letters = {"men": iter("MN"), "women": iter("WV")}
        names = [next(letters[role]) for role in roles]
        dancers = [
            {
                "id": f"{unit + 1}{names[member]}",
                "couple": unit,
                "role": role,
                "partner": len(roles) * unit + (1 if member == 0 else 0),
            }
            for unit in range(units)
            for member, role in enumerate(roles)
        ]
        return dancers, starting_places(spec["start"], self.context, units, roles)

    def _check_formation(self, name):
        """Work its formulas out once, so that a mistake in one is found as the library loads."""
        spec = self.formations[name]
        try:
            _, poses = self.start(name, spec.get("couples", max(2, spec["fewest"])))
            place = V(poses[0][:2])
            own = {"here": place, "began": place, "goal": place, "waiting": False, "beside": None}
            for code, _ in self.ends[name]:
                work_out(code, {**self.formulas(), **own})
        except (DanceError, ValueError, TypeError) as exc:
            raise DanceError(exc, within=name) from exc

    def listing(self, formation, units):
        """How the library page lists a dance: its heading and where that comes among the
        headings, a label, and a plan of the first few units as they stand at the start."""
        spec = self.formations[formation]
        headings = list(dict.fromkeys(each["group"] for each in self.formations.values()))
        dancers, poses = self.start(formation, min(units, 3))
        return {
            "group": spec["group"],
            "order": headings.index(spec["group"]),
            "label": spec.get("label", ""),
            "plan": [
                [dancer["role"], round(x, 2), round(y, 2)]
                for dancer, (x, y, _) in zip(dancers, poses)
            ],
        }

    def _check_macros(self, names):
        checked = set()

        def visit(name, stack):
            if name in stack or len(stack) > 64:
                raise DanceError(
                    message("library.cyclic-sequence", names=" -> ".join([*stack, name]))
                )
            if name in checked:
                return
            for step in self.figures[name].get("sequence", []):
                child, _ = self.step(step)
                visit(child, [*stack, name])
            checked.add(name)

        for name in names:
            visit(name, [])

    def step(self, value):
        if isinstance(value, str):
            name, overrides = value, {}
        elif isinstance(value, dict) and len(value) == 1:
            name, overrides = next(iter(value.items()))
            if not isinstance(overrides, dict):
                raise DanceError(message("move.not-a-mapping", name=name))
        else:
            raise DanceError(message("move.not-a-move"))
        if name not in self.figures:
            raise DanceError(message("move.unknown", name=name))
        figure = self.figures[name]
        if "sequence" in figure:
            # Only a sequence that is called as one has a call to time.
            schema = {
                "type": "object",
                "additionalProperties": False,
                "properties": {"lead": CALL_LEAD} if "call" in figure else {},
            }
            if not Draft7Validator(schema).is_valid(overrides):
                raise DanceError(
                    message(
                        "move.only-lead" if "call" in figure else "move.no-parameters", name=name
                    )
                )
        else:
            schema = {
                "type": "object",
                "additionalProperties": False,
                "properties": {**figure["parameters"], "lead": CALL_LEAD},
            }
            errors = list(Draft7Validator(schema).iter_errors(overrides))
            if errors:
                raise DanceError(errors[0].message, list(errors[0].path)[:1], within=name)
            resolved = {**figure["defaults"], **overrides}
            for key, spec in self.contract(figure["motion"]).items():
                if not Draft7Validator(spec).is_valid(resolved[key]):
                    raise DanceError(
                        message("move.unsupported-value"), [key], within=f"{name}.{key}"
                    )
        return name, overrides

    def contract(self, motion):
        """The parameters every figure of a movement takes, its counts among them."""
        movement = self.movements[motion]
        return {"counts": FILLING if movement.fills else COUNTS, **movement.parameters}

    def amount(self, value, couples, where, schema, at=0):
        """A number as given, or for a set of this size: one for each couple, so many for each
        couple, or what is left of a phrase `at` counts into the round, which may be none."""
        if value == "couples":
            result = couples
        elif not isinstance(value, dict):
            return value
        elif "fill" in value:
            return -at % value["fill"]
        else:
            result = value["per-couple"] * couples + value.get("plus", 0)
        if not Draft7Validator(schema).is_valid(result):
            raise DanceError(message("move.amount", result=result, couples=couples), within=where)
        return result

    def number(self, value, couples, where, schema):
        """A movement's number as given, or worked out from its formula of `couples`."""
        if not isinstance(value, str):
            return value
        env = {"__builtins__": {}, **FUNCTIONS, **self.context, "couples": couples}
        result = work_out(formula(value, where), env)
        if isinstance(result, float) and result.is_integer():
            result = int(result)
        if isinstance(result, bool) or not Draft7Validator(schema).is_valid(result):
            raise DanceError(
                message("move.amount-given", value=value, result=result, couples=couples),
                within=where,
            )
        return result

    def fewest(self, document):
        """The fewest couples a dance can be danced by, for its formation and its figures."""
        formation = self.formations[document.get("formation", "two-couple-proper")]
        sections = document.get("sections", [document])
        steps = [step for section in sections for step in section["sequence"]]
        return max(formation["fewest"], self.fewest_for([self.step(step)[0] for step in steps]))

    def fewest_for(self, names):
        """The fewest couples these figures, and those they are made of, can be danced by."""
        while any("sequence" in self.figures[name] for name in names):
            names = [
                part
                for name in names
                for part in (
                    [self.step(step)[0] for step in self.figures[name].get("sequence", [])]
                    or [name]
                )
            ]
        return max((self.figures[name].get("fewest", 1) for name in names), default=1)

    def expand(self, sequence, couples, at=0):
        """Each figure to dance, with its parameters, the words that call it, and how many
        counts of a sequence that shows its paths whole are still to come after it. A
        sequence with a call of its own is called once, before its first figure, and the
        rest of it is danced without a word. The sequence begins `at` counts into the round."""
        for step in sequence:
            name, overrides = self.step(step)
            figure = self.figures[name]
            said = {key: figure.get(key, "") for key in SAID}
            if "sequence" not in figure:
                params = {**figure["defaults"], **overrides}
                with placed("counts"):
                    params["counts"] = self.amount(
                        params["counts"], couples, f"{name}.counts", STEPS, at
                    )
                # A phrase that is already full has nothing left to fill.
                if not params["counts"]:
                    continue
                at += params["counts"]
                yield name, figure, params, {key: say(said[key], params) for key in SAID}, 0
                continue
            parts = list(self.expand(figure["sequence"], couples, at))
            at += sum(params["counts"] for _, _, params, *_ in parts)
            if "call" in figure:
                voices = chain([said], repeat(dict.fromkeys(SAID, "")))
                leads = chain([overrides], repeat({}))
                parts = [
                    (part, definition, {**params, **lead}, voice, ahead)
                    for (part, definition, params, _, ahead), voice, lead in zip(
                        parts, voices, leads
                    )
                ]
            if "paths" in figure:
                # What is left of the sequence after each figure, last to first.
                left = [0, *accumulate(params["counts"] for _, _, params, *_ in reversed(parts))]
                parts = [
                    (*part[:4], max(part[4], after))
                    for part, after in zip(parts, reversed(left[:-1]))
                ]
            yield from parts
