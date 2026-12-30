"""Generate editor and CLI validation from the same resolved library."""

from copy import deepcopy

from .library import LIBRARY_SCHEMA, Library

REPEATS = {"type": "integer", "minimum": 1, "maximum": 32}


def object_schema(properties, required=()):
    # Empty keywords are left out, so the published YAML has nothing written inline.
    return {
        "type": "object",
        **({"properties": properties} if properties else {}),
        **({"required": list(required)} if required else {}),
        "additionalProperties": False,
    }


def dance_schema(library: Library):
    variants = []
    for name, figure in library.figures.items():
        properties = deepcopy(figure.get("parameters", {}))
        for key, spec in properties.items():
            spec["default"] = figure["defaults"][key]
        # Anything with a call of its own can have that call timed.
        if "call" in figure:
            properties["lead"] = {
                **library.call_lead,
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
                **library.steps,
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
                        **library.call_lead,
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
                "pattern": r"^https://[^\s/]+/\S+$",
                "description": "The address of a MIDI file, from the library of tunes or anywhere "
                "that lets other sites read it.",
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
    properties["formations"]["items"] = known(library.formations)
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
    schema["definitions"] = {
        motion: {
            "properties": {
                "defaults": object_schema(library.contract(motion)),
                "parameters": object_schema(dict.fromkeys(library.contract(motion), True)),
            }
        }
        for motion in danced
    }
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
    return schema
