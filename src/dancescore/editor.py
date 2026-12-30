"""What an editor needs to change a dance and offer only valid values: the dance as plain
data, what its libraries allow, and the dance written out again."""

import io
import json
import re
from itertools import accumulate
from pathlib import Path
from textwrap import wrap

from jsonschema import Draft7Validator
from ruamel.yaml import YAML
from ruamel.yaml.scalarstring import FoldedScalarString, LiteralScalarString

from .library import DanceError, Library, parse_yaml
from .preview import check_selection, open_selection
from .schema import dance_schema

# What a formula for counts or rounds can be written with, for an editor to suggest. Movement
# formulas know more, but these are the ones that make one number from another.
FORMULA = {
    "couples": "the number in the set",
    "max(": "the largest of several",
    "min(": "the smallest of several",
    "ceil(": "rounded up",
    "floor(": "rounded down",
    "round(": "to the nearest whole",
    "abs(": "without its sign",
}
# The library of the dance last read, whose own functions its formulas may use.
opened = {}
# The parts of a dance an editor sets with a single control.
FIELDS = ("title", "formation", "couples", "repeats", "tempo", "counts-per-bar")


def parts(schema):
    """Every schema nested in one by `allOf` and `anyOf`, itself included."""
    yield schema
    for key in ("allOf", "anyOf"):
        for part in schema.get(key, []):
            yield from parts(part)


def control(schema, default=None):
    """How one value is chosen: from `choices`, or as a number between `least` and `most` in
    steps of `step`, or as free `text`. `formula` says a formula of `couples` may stand in."""
    valid = Draft7Validator(schema).is_valid
    found = [value for part in parts(schema) for value in part.get("enum", [])]
    found += [part["const"] for part in parts(schema) if "const" in part]
    choices = [value for k, value in enumerate(found) if value not in found[:k] and valid(value)]
    kinds = {part.get("type") for part in parts(schema)}
    result = {"default": default}
    # A string that is not one of the choices is allowed only where a formula is.
    if valid("couples") and "couples" not in choices:
        result["formula"] = bool(choices or kinds & {"number", "integer"})
    if choices:
        return {**result, "choices": choices}
    if kinds & {"number", "integer"}:
        limits = {
            key: [part[key] for part in parts(schema) if key in part]
            for key in ("minimum", "maximum", "multipleOf")
        }
        whole = "integer" in kinds and "number" not in kinds
        return {
            **result,
            "least": max(limits["minimum"], default=None),
            "most": min(limits["maximum"], default=None),
            "step": max(limits["multipleOf"], default=1 if whole else None),
        }
    if "boolean" in kinds:
        return {**result, "choices": [True, False]}
    return {**result, "text": True}


def describe(library):
    """What these libraries allow: each formation and its size, each figure with the
    formations it is danced in and how each of its parameters is chosen, and the dance's own
    settings."""
    schema = dance_schema(library)["properties"]
    return {
        "formations": {
            name: {
                "description": formation.get("description", ""),
                "units": formation.get("units", "couples"),
                "couples": formation.get("couples"),
                "fewest": formation.get("fewest", 1),
            }
            for name, formation in library.formations.items()
        },
        "figures": {
            name: {
                "description": figure.get("description", ""),
                "formations": figure.get("formations"),
                "icon": library.icons[library.icon(name)],
                # A figure made of others is danced as that many moves.
                "moves": len(figure["sequence"]) if "sequence" in figure else 1,
                "parameters": {
                    key: control(spec, figure.get("defaults", {}).get(key))
                    | ({"optional": True} if key == "counts" else {})
                    for key, spec in figure.get("parameters", {}).items()
                },
            }
            for name, figure in library.figures.items()
        },
        "fields": {key: control(schema[key], schema[key].get("default")) for key in FIELDS},
        # What may be written about the dance: free text, or a list of it.
        "formula": FORMULA,
        "source": {
            key: "list" if spec["type"] == "array" else "text"
            for key, spec in schema["source"]["properties"].items()
        },
    }


def loader(selected):
    def isolated(source):
        if str(source) not in selected:
            raise FileNotFoundError(str(source))
        data = parse_yaml(selected[str(source)], source)
        check_selection(data)
        return data

    return isolated


def plain(value):
    """A parsed dance as plain lists, mappings and scalars."""
    return json.loads(json.dumps(value))


def read(selected, name):
    """A dance from a selection of files, and what its libraries allow."""
    read_yaml = loader(selected)
    document = plain(read_yaml(Path(name)))
    library = Library([Path(file) for file in document.get("libraries", [])], loader=read_yaml)
    opened["library"] = library
    # The comments that open the file are kept when it is written again.
    lines = selected[name].splitlines()
    head = [
        line
        for line in lines[
            : next((k for k, line in enumerate(lines) if not line.startswith("#")), 0)
        ]
    ]
    return {"document": document, "head": "\n".join(head), "allowed": describe(library)}


def folded(value):
    """The same data with each long passage of prose folded over several lines."""
    if isinstance(value, dict):
        return {key: folded(child) for key, child in value.items()}
    if isinstance(value, list):
        return [folded(child) for child in value]
    if isinstance(value, str) and "\n" in value:
        return LiteralScalarString(value)
    if not isinstance(value, str) or len(value) <= 80 or " " not in value:
        return value
    passage = FoldedScalarString(value)
    lines = wrap(value, 92, break_long_words=False, break_on_hyphens=False)
    passage.fold_pos = list(accumulate(len(line) + 1 for line in lines[:-1]))
    return passage


def write(document, head=""):
    """A dance written out in block style."""
    yaml = YAML()
    yaml.default_flow_style = False
    yaml.width = 4096
    yaml.indent(mapping=2, sequence=4, offset=2)
    text = io.StringIO()
    yaml.dump(folded(document), text)
    return {"text": (head + "\n" if head else "") + text.getvalue()}


def plainly(message, text):
    """What is wrong with a formula, without the names of errors or of where it was."""
    message = message.removeprefix("formula: ").removesuffix(f" in formula {text!r}")
    message = re.sub(r"^\w+Error: ", "", message)
    message = re.sub(r"^name '(\w+)' is not defined$", r"There is nothing called \1", message)
    message = message.replace("invalid syntax", "This is unfinished or mistyped")
    return message[:1].upper() + message[1:]


def work_out(text, couples, how):
    """What a formula comes to for a set of this size, if that is a value its control allows. A
    figure's counts may come to none, which leaves it out."""
    limits = {"minimum": how["least"], "maximum": how["most"], "multipleOf": how["step"]}
    schema = {"type": "number", **{key: value for key, value in limits.items() if value}}
    library = opened.get("library") or Library()
    value = library.number(text, couples, "formula", {})
    if isinstance(value, bool) or not isinstance(value, int | float):
        return {"error": "Does not come to a number"}
    if value == 0 and how.get("optional"):
        return {"value": 0}
    if not Draft7Validator(schema).is_valid(value):
        whole = "a whole number " if how["step"] == 1 else ""
        return {"error": f"Comes to {value:g}, not {whole}from {how['least']} to {how['most']}"}
    return {"value": value}


def edit(request):
    try:
        if request.get("do") == "read":
            return read(request["files"], request["name"])
        if request.get("do") == "preview":
            # A dance that does not yet end where it must is still shown, as one round.
            whole = open_selection(request["files"])
            return whole if "dance" in whole else open_selection(request["files"], draft=True)
        if request.get("do") == "work-out":
            try:
                return work_out(request["text"], request["couples"], request["how"])
            except DanceError as exc:
                return {"error": plainly(str(exc), request["text"])}
        if request.get("do") == "write":
            return write(request["document"], request.get("head", ""))
        raise DanceError("Expected a dance to read, preview or write.")
    except FileNotFoundError as exc:
        return {"missing": str(exc), "error": f"Select {exc} together with the dance."}
    except (DanceError, ValueError, TypeError, KeyError, RecursionError) as exc:
        return {"error": str(exc)}


def edit_json(payload):
    return json.dumps(edit(json.loads(payload)))
