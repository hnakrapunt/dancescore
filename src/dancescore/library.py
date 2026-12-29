"""Declarative libraries are the source for defaults, documentation and schemas."""

import functools
import json
import re
import string
from copy import deepcopy
from importlib.resources import files
from pathlib import Path

from jsonschema import Draft7Validator
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from .errors import DanceError
from .movement import SHAPES, compile_movements


def load_yaml(path):
    path = Path(path)
    try:
        return parse_yaml(path.read_text(), path)
    except (OSError, UnicodeError) as exc:
        raise DanceError(f"{path}: {exc}") from exc


def parse_yaml(text, path):
    try:
        yaml = YAML(typ="rt")  # YAML 1.2, locations, duplicate-key errors, no code execution
        data = yaml.load(text)
        json.dumps(data, allow_nan=False)
    except (OSError, YAMLError, TypeError, ValueError) as exc:
        raise DanceError(f"{path}: {exc}") from exc
    return data


IDENTIFIER = r"^[a-z][a-z0-9-]*$"
# The libraries every dance has: the movements, and the figures that dance them.
BUILTIN = ("movements", "english-country")
# Starting formations. A fixed set names its number of couples; the others take any number.
FORMATIONS = {
    "circle": {"description": "One inward-facing circle with partners side by side."},
    "circle-mixer": {
        "description": "Inward-facing circle. Women pass to the next man on the left."
    },
    "double-circle-mixer": {
        "description": "Couples facing counterclockwise, men inside. Women progress back."
    },
    "three-couple-proper": {
        "description": "Longways set of three couples. The ones progress to the bottom.",
        "couples": 3,
    },
    "longways-proper": {
        "description": "Longways set of any length danced as one. The ones progress to the bottom."
    },
    "two-couple-proper": {
        "description": "Two couples, men on the left as viewed from the band.",
        "couples": 2,
    },
    "two-couple-improper": {
        "description": "Two couples; the first couple crosses over.",
        "couples": 2,
    },
    "duple-minor-proper": {"description": "Progressive longways, proper, hands four from the top."},
    "duple-minor-improper": {"description": "Progressive longways; the ones cross over."},
    "threes-facing-threes": {
        "description": "Lines of three, a man between two women, facing each other down the "
        "room. Each three passes on to meet the next, and waits a round at either end.",
        "size": 3,
    },
}
CALL_LEAD = {"type": "number", "minimum": 1, "maximum": 16}
# Where and when a figure may be danced. An alias inherits these with everything else.
RULES = {
    "formations": {
        "type": "array",
        "minItems": 1,
        "uniqueItems": True,
        "items": {"enum": list(FORMATIONS)},
        "description": "The formations this figure can be danced in.",
    },
    "after": {
        "type": "string",
        "description": "A figure that must come earlier in the round, or an alias of it.",
    },
    "changes-partners": {
        "type": "boolean",
        "description": "Dancers finish with a new partner, so this figure must end the round.",
    },
}
FIGURE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "description": {"type": "string"},
        "extends": {"type": "string"},
        "motion": {"type": "string", "description": "The movement this figure dances."},
        "sequence": {"type": "array", "minItems": 1, "maxItems": 256},
        "defaults": {"type": "object"},
        "parameters": {"type": "object"},
        "call": {"type": "string"},
        "teaching": {"type": "string"},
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
        "in-place": {
            "type": "boolean",
            "description": "Dancers hardly leave their places, yet all who move are dancing.",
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
LIBRARY_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "type": "object",
    "required": ["format", "id"],
    "additionalProperties": False,
    "properties": {
        "format": {"const": "dancescore-library/0.1"},
        "id": {"type": "string"},
        "count-step": {
            "enum": [0.25, 0.5, 1],
            "description": "Required increment for dancing counts.",
        },
        "figures": {
            "type": "object",
            "minProperties": 1,
            "patternProperties": {IDENTIFIER: FIGURE_SCHEMA},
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
    },
}


@functools.cache
def builtin(name):
    """A library every dance has, read once."""
    data = load_yaml(str(files("dancescore").joinpath(f"data/{name}.yaml")))
    checked_library().validate(data)
    return data


@functools.cache
def checked_library():
    return Draft7Validator(LIBRARY_SCHEMA)


@functools.cache
def builtin_movements():
    """The movements of the built-in libraries, compiled once."""
    data = [builtin(name) for name in BUILTIN]
    return compile_movements(
        **{
            kind: {name: value for library in data for name, value in library.get(kind, {}).items()}
            for kind in ("constants", "functions", "movements")
        }
    )


class Library:
    def __init__(self, paths=(), *, loader=load_yaml):
        self.raw = {}
        self.figures = {}
        self.lineage = {}
        self.ids = []
        increments = []
        geometry = {"constants": {}, "functions": {}, "movements": {}}
        own = 0
        for path in [*BUILTIN, *paths]:
            data = builtin(path) if path in BUILTIN else loader(path)
            errors = [] if path in BUILTIN else list(checked_library().iter_errors(data))
            if errors:
                raise DanceError(f"{path}: {errors[0].message}")
            if data["id"] in self.ids:
                raise DanceError(f"Duplicate library id: {data['id']}")
            self.ids.append(data["id"])
            if "count-step" in data:
                increments.append(data["count-step"])
            for kind, known in geometry.items():
                for name, definition in data.get(kind, {}).items():
                    if name in known:
                        raise DanceError(f"Duplicate name in {kind}: {name}")
                    known[name] = definition
                    own += path not in BUILTIN
            for name, definition in data.get("figures", {}).items():
                if name in self.raw:
                    raise DanceError(f"Duplicate figure identifier: {name}")
                self.raw[name] = deepcopy(definition)
        self.movements, self.constants = (
            compile_movements(**geometry) if own else builtin_movements()
        )
        # The supported increments nest, so the largest satisfies every library.
        self.count_step = max(increments)
        self.call_lead = {**CALL_LEAD, "multipleOf": self.count_step}
        self.counts = {
            "type": "number",
            "minimum": self.count_step,
            "multipleOf": self.count_step,
            "maximum": 256,
            "description": f"Dancing counts in increments of {self.count_step:g}.",
        }
        for name in self.raw:
            self._resolve(name, [])
        for name, figure in self.figures.items():
            if "after" in figure and "motion" not in self.figures.get(figure["after"], {}):
                raise DanceError(f"{name}.after: unknown figure {figure['after']}")
        self._check_macros()

    def _resolve(self, name, stack):
        if name in self.figures:
            return self.figures[name]
        if name in stack or len(stack) > 64 or name not in self.raw:
            raise DanceError(f"Unknown or cyclic figure inheritance: {' -> '.join([*stack, name])}")
        own = deepcopy(self.raw[name])
        parent = own.pop("extends", None)
        result = deepcopy(self._resolve(parent, [*stack, name])) if parent else {}
        for key, value in own.items():
            if key in ("defaults", "parameters"):
                result.setdefault(key, {}).update(value)
            else:
                result[key] = value
        if ("motion" in result) == ("sequence" in result):
            raise DanceError(f"{name}: define either motion or sequence")
        if "sequence" in result:
            if result.get("parameters") or result.get("defaults"):
                raise DanceError(
                    f"{name}: sequence aliases do not take parameters; use figure aliases"
                )
            if any(rule in result for rule in RULES):
                raise DanceError(f"{name}: sequence aliases take their rules from their figures")
        else:
            if result["motion"] not in self.movements:
                raise DanceError(f"{name}: unknown movement {result['motion']}")
            contract = {"counts": self.counts, **self.movements[result["motion"]].parameters}
            params = result.setdefault("parameters", {})
            for param, spec in contract.items():
                params.setdefault(param, deepcopy(spec))
            defaults = result.get("defaults", {})
            if set(defaults) != set(contract) or set(params) != set(contract):
                raise DanceError(f"{name}: parameters/defaults must be exactly {sorted(contract)}")
            for param, spec in params.items():
                try:
                    Draft7Validator.check_schema(spec)
                    Draft7Validator(spec).validate(defaults[param])
                    Draft7Validator(contract[param]).validate(defaults[param])
                except Exception as exc:
                    raise DanceError(
                        f"{name}.{param}: invalid parameter schema/default: {exc}"
                    ) from exc
            for param, spec in list(params.items()):
                native = contract[param]
                if spec != native and (
                    not isinstance(spec, dict) or native not in spec.get("allOf", [])
                ):
                    params[param] = {"allOf": [deepcopy(native), spec]}
            for key in ("call", "teaching", "formations"):
                if key not in result:
                    raise DanceError(f"{name}: missing {key}")
            for key in ("call", "teaching"):
                try:
                    for _, field, _, _ in string.Formatter().parse(result[key]):
                        if field and (not re.fullmatch(IDENTIFIER, field) or field not in params):
                            raise ValueError(f"unknown placeholder {field}")
                    result[key].format_map(defaults)
                except (ValueError, KeyError, TypeError) as exc:
                    raise DanceError(f"{name}.{key}: {exc}") from exc
        self.figures[name] = result
        self.lineage[name] = [name, *self.lineage.get(parent, [])]
        return result

    def is_a(self, name, figure):
        """Whether a figure is the named one or an alias of it."""
        return figure in self.lineage[name]

    def _check_macros(self):
        checked = set()

        def visit(name, stack):
            if name in stack or len(stack) > 64:
                raise DanceError(
                    f"Cyclic or excessively deep figure sequence: {' -> '.join([*stack, name])}"
                )
            if name in checked:
                return
            for step in self.figures[name].get("sequence", []):
                child, _ = self.step(step)
                visit(child, [*stack, name])
            checked.add(name)

        for name in self.figures:
            visit(name, [])

    def step(self, value):
        if isinstance(value, str):
            name, overrides = value, {}
        elif isinstance(value, dict) and len(value) == 1:
            name, overrides = next(iter(value.items()))
            if not isinstance(overrides, dict):
                raise DanceError(f"{name}: expected a parameter mapping (use {{}} for defaults)")
        else:
            raise DanceError("Expected a figure identifier or a single-key parameter mapping")
        if name not in self.figures:
            raise DanceError(f"Unknown figure: {name}")
        figure = self.figures[name]
        if "sequence" in figure:
            if overrides:
                raise DanceError(f"{name}: sequence aliases do not accept parameters")
        else:
            schema = {
                "type": "object",
                "additionalProperties": False,
                "properties": {**figure["parameters"], "lead": self.call_lead},
            }
            errors = list(Draft7Validator(schema).iter_errors(overrides))
            if errors:
                raise DanceError(f"{name}: {errors[0].message}")
            resolved = {**figure["defaults"], **overrides}
            for key, spec in {
                "counts": self.counts,
                **self.movements[figure["motion"]].parameters,
            }.items():
                if not Draft7Validator(spec).is_valid(resolved[key]):
                    raise DanceError(f"{name}.{key}: outside the movement's supported values")
        return name, overrides

    def expand(self, sequence):
        for step in sequence:
            name, overrides = self.step(step)
            figure = self.figures[name]
            if "sequence" in figure:
                yield from self.expand(figure["sequence"])
            else:
                yield name, figure, {**figure["defaults"], **overrides}
