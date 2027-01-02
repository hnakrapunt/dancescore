"""Generate editor and CLI validation from the same resolved library."""

from copy import deepcopy
from weakref import WeakKeyDictionary

from jsonschema import Draft7Validator

from .library import CALL_LEAD, LIBRARY_SCHEMA, STEPS, Library

REPEATS = {"type": "integer", "minimum": 1, "maximum": 32}


def object_schema(properties, required=()):
    # Empty keywords are left out, so the published YAML has nothing written inline.
    return {
        "type": "object",
        **({"properties": properties} if properties else {}),
        **({"required": list(required)} if required else {}),
        "additionalProperties": False,
    }


# The validator of each library still in use, since working out its schema takes a while.
_validators = WeakKeyDictionary()


def dance_validator(library: Library):
    if library not in _validators:
        _validators[library] = Draft7Validator(dance_schema(library))
    return _validators[library]


def dance_schema(library: Library):
    variants = []
    for name, figure in library.figures.items():
        properties = deepcopy(figure.get("parameters", {}))
        for key, spec in properties.items():
            spec["default"] = figure["defaults"][key]
        # Anything with a call of its own can have that call timed.
        if "call" in figure:
            properties["lead"] = {
                **CALL_LEAD,
                "description": "Start this call this many counts early, overriding calling.lead.",
            }
        params = object_schema(properties)
        variants.extend(
            [
                {"type": "string", "const": name, "description": figure.get("description", name)},
                {
                    **object_schema({name: params}, [name]),
                    "description": figure.get("description", name),
                },
            ]
        )
    # anyOf preserves per-identifier documentation in YAML language servers.
    step = {"anyOf": variants}
    sequence = {
        "type": "array",
        "minItems": 1,
        "maxItems": 256,
        "items": {"$ref": "#/definitions/step"},
    }
    section = object_schema(
        {
            "label": {"type": "string", "minLength": 1},
            "counts": {
                **STEPS,
                "maximum": 4096,
                "description": "The counts this section must come to. Left out where they vary with the set.",
            },
            "sequence": sequence,
        },
        ["label", "sequence"],
    )
    result = object_schema(
        {
            "format": {"const": "dancescore/0.1", "default": "dancescore/0.1"},
            "title": {"type": "string", "minLength": 1},
            "appearance": object_schema(
                {
                    "color-by": {
                        "enum": ["couple", "role", "position"],
                        "default": "couple",
                        "description": "Color by original couple, men/women, or current position in the minor set.",
                    },
                }
            ),
            "libraries": {"type": "array", "uniqueItems": True, "items": {"type": "string"}},
            "formation": {
                "enum": list(library.formations),
                "default": "two-couple-proper",
                "description": "Starting positions; up is toward the band at the top.",
            },
            "couples": {
                "type": "integer",
                "minimum": 2,
                "maximum": 16,
                "description": "Fixed sets use their named size. Other formations default to four couples, or four lines of three.",
            },
            "tempo": {
                "type": "number",
                "minimum": 30,
                "maximum": 240,
                "default": 112,
                "description": "Dancing counts per minute, independent of musical meter.",
            },
            "repeats": {
                "anyOf": [REPEATS, {"const": "couples"}],
                "description": "The number of rounds, or `couples` for one to each couple in the set.",
                "default": 4,
            },
            "counts-per-bar": {"type": "number", "enum": [1, 1.5, 2, 3, 4, 5, 6], "default": 2},
            "sequence": sequence,
            "sections": {"type": "array", "minItems": 1, "maxItems": 32, "items": section},
            "calling": object_schema(
                {
                    "profile": {"enum": ["concise", "teaching"], "default": "concise"},
                    "fade-after": {"type": "integer", "minimum": 0, "maximum": 32, "default": 4},
                    "lead": {
                        **CALL_LEAD,
                        "description": "Fixed counts before each movement. Omit for two counts with extra time for longer calls.",
                    },
                    "speech-rate": {
                        "type": "number",
                        "minimum": 60,
                        "maximum": 300,
                        "default": 180,
                        "description": "Estimated spoken words/minute; not a speech guarantee.",
                    },
                }
            ),
            "tune": {
                "type": "string",
                "pattern": r"^(https://[^\s/]+/\S+|[a-z0-9]+(-[a-z0-9]+)*)$",
                "description": "The name of a tune in the library, or the https address of a MIDI "
                "file anywhere that lets other sites read it.",
            },
            "lead-in": {
                "type": "integer",
                "minimum": 0,
                "maximum": 32,
                "description": "Beats of the tune before count one, where its file does not mark "
                "count one, or marks it wrongly.",
            },
            "source": object_schema(
                {
                    "url": {"type": "string"},
                    "author": {"type": "string"},
                    "interpreter": {"type": "string"},
                    "license": {"type": "string"},
                    "notes": {"type": "string"},
                    "aliases": {"type": "array", "items": {"type": "string"}},
                }
            ),
        },
        ["format", "title"],
    )
    result.update(
        {
            "$schema": "http://json-schema.org/draft-07/schema#",
            "definitions": {"step": step},
            "title": "DanceScore",
            "description": "Figure-based country dance choreography",
            "oneOf": [
                {"required": ["sequence"], "not": {"required": ["sections"]}},
                {"required": ["sections"], "not": {"required": ["sequence"]}},
            ],
        }
    )
    return result


def published_schema(library: Library):
    """The schema for writing a dance. It goes further than the one the compiler starts from,
    which leaves to the compiler what that can say better: here each formation has only its own
    figures to choose from, and as many couples as it and they take."""
    schema = dance_schema(library)
    # Each figure is written once, by name alone and with its parameters, and listed by formation.
    variants = schema["definitions"].pop("step")["anyOf"]
    names = list(library.figures)
    for name, plain, changed in zip(names, variants[::2], variants[1::2]):
        schema["definitions"] |= {name: plain, f"{name}-with": changed}
    outline = {"type": "array", "minItems": 1, "maxItems": 256}
    schema["properties"]["sequence"] = outline
    schema["properties"]["sections"]["items"]["properties"]["sequence"] = outline

    def everywhere(step):
        """The dance's figures, in sections or as one run of them."""
        sequence = {"properties": {"sequence": step}}
        return {"sequence": step, "sections": {"items": sequence}}

    def danced_in(name, formation):
        choices = [
            {"$ref": f"#/definitions/{written}"}
            for figure in names
            if name in library.danced_in(figure)
            for written in (figure, f"{figure}-with")
        ]
        fixed, fewest = formation.get("couples"), formation["fewest"]
        couples = {"const": fixed} if fixed else {"minimum": fewest} if fewest > 2 else None
        # A dance that names no formation is in the default one.
        default = name == schema["properties"]["formation"]["default"]
        return {
            "if": {
                "properties": {"formation": {"const": name}},
                **({} if default else {"required": ["formation"]}),
            },
            "then": {
                "properties": {
                    **everywhere({"items": {"anyOf": choices}}),
                    **({"couples": couples} if couples else {}),
                }
            },
        }

    def needing(fewest, figures):
        """A dance with any of these figures has at least this many couples."""
        one = {"anyOf": [{"enum": figures}, {"type": "object", "minProperties": 1}]}
        one["anyOf"][1]["propertyNames"] = {"enum": figures}
        found = {"required": ["sequence"], "properties": {"sequence": {"contains": one}}}
        return {
            "if": {
                "anyOf": [
                    found,
                    {"required": ["sections"], "properties": {"sections": {"contains": found}}},
                ]
            },
            "then": {"properties": {"couples": {"minimum": fewest}}},
        }

    by_fewest = {}
    for name in names:
        by_fewest.setdefault(library.fewest_for([name]), []).append(name)
    schema["allOf"] = [
        *(danced_in(name, formation) for name, formation in library.formations.items()),
        *(needing(fewest, figures) for fewest, figures in by_fewest.items() if fewest > 2),
    ]
    return schema


def library_schema(library: Library):
    """The schema for writing a library, with what is already there to choose from. The compiler
    checks a library by `LIBRARY_SCHEMA` and then by what its figures come to; this says as much
    of that as a schema can, so an editor completes and checks a figure as it is written."""
    schema = deepcopy(LIBRARY_SCHEMA)

    def known(names):
        # A library can name things of its own as well.
        return {"anyOf": [{"enum": sorted(names)}, {"type": "string"}]}

    figure = schema["properties"]["figures"]["patternProperties"]
    [pattern] = figure
    properties = figure[pattern]["properties"]
    properties["extends"].update(known(library.figures))
    properties["motion"].update(known(library.movements))
    properties["icon"].update(known(library.icons))
    properties["formations"]["items"] = known([*library.families, *library.formations])
    step = {
        "anyOf": [
            {"enum": sorted(library.figures)},
            {"type": "string"},
            {"type": "object", "minProperties": 1, "maxProperties": 1},
        ]
    }
    properties["sequence"]["items"] = step
    # What a figure sets are the parameters of the movement it dances, its own or its parent's.
    danced = {
        motion: sorted(
            name for name, each in library.figures.items() if each.get("motion") == motion
        )
        for motion in sorted(library.movements)
    }

    def only_where(formed):
        """Only the formations that have this set. Any a library adds is for the compiler."""
        lacking = [
            name
            for name, formation in sorted(library.formations.items())
            if formed not in ("group", *formation["sets"])
        ]
        return {"formations": {"items": {"not": {"enum": lacking}}}} if lacking else {}

    def chosen(key, value):
        """A figure that sets this as its default, or lets a dance choose it."""
        offered = {"required": ["enum"], "properties": {"enum": {"contains": {"const": value}}}}
        return {
            "anyOf": [
                {"required": [part], "properties": {part: {"required": [key], "properties": found}}}
                for part, found in [
                    ("defaults", {key: {"const": value}}),
                    ("parameters", {key: offered}),
                ]
            ]
        }

    def rules(motion):
        movement, contract = library.movements[motion], library.contract(motion)
        deciding = movement.chooses_pair()
        always = {} if deciding else only_where(movement.set_formed({}))
        by_choice = [
            {
                "if": chosen(key, value),
                "then": {"properties": only_where(movement.set_formed({key: value}))},
            }
            for key in deciding
            for value in movement.parameters[key]["enum"]
        ]
        return {
            "properties": {
                "defaults": object_schema(contract),
                "parameters": object_schema(dict.fromkeys(contract, True)),
                **always,
            },
            **({"allOf": by_choice} if by_choice else {}),
        }

    def inherited(motion, key):
        """What an alias keeps from its parent holds as well: a pair it chooses must be in the
        formations it keeps, and the formations it lists must have the pair it keeps."""
        movement = library.movements[motion]
        kept, danceable = {}, {}
        for name in danced[motion]:
            each = library.figures[name]
            kept.setdefault(each["defaults"][key], []).append(name)
            fits = [
                value
                for value in movement.parameters[key]["enum"]
                if all(
                    movement.set_formed({key: value}) in library.formations[formation]["sets"]
                    for formation in each["formations"]
                )
            ]
            danceable.setdefault(tuple(fits), []).append(name)

        def alias(names, own, without):
            return {
                "required": ["extends", *own],
                "properties": {"extends": {"enum": names}, "motion": False, **without},
            }

        return [
            {
                "if": alias(names, ["defaults"], {"formations": False}),
                "then": {"properties": {"defaults": {"properties": {key: {"enum": list(fits)}}}}},
            }
            for fits, names in danceable.items()
        ] + [
            {
                "if": alias(names, ["formations"], {"defaults": {"properties": {key: False}}}),
                "then": {"properties": only_where(movement.set_formed({key: value}))},
            }
            for value, names in kept.items()
        ]

    schema["definitions"] = {motion: rules(motion) for motion in danced}
    figure[pattern]["allOf"] = [
        {
            "if": {"required": ["motion"], "properties": {"motion": {"const": motion}}},
            "then": {"$ref": f"#/definitions/{motion}"},
        }
        for motion in danced
    ] + [
        {
            "if": {
                "required": ["extends"],
                "properties": {"extends": {"enum": names}, "motion": False},
            },
            "then": {"$ref": f"#/definitions/{motion}"},
        }
        for motion, names in danced.items()
        if names
    ]
    for motion in danced:
        for key in library.movements[motion].chooses_pair():
            figure[pattern]["allOf"] += inherited(motion, key)
    return schema
