"""What an editor needs to change a dance and offer only valid values: the dance as plain
data, what its libraries allow, and the dance written out again."""

import io
import json
from itertools import accumulate
from pathlib import Path
from textwrap import wrap

from jsonschema import Draft7Validator
from ruamel.yaml import YAML
from ruamel.yaml.scalarstring import FoldedScalarString, LiteralScalarString

from .library import DanceError, library_of, parse_yaml
from .messages import message
from .preview import check_selection, open_selection
from .schema import dance_validator
from .suggest import choices, finishes

# The parts of a dance an editor sets with a single control.
FIELDS = ("title", "formation", "couples", "repeats", "tempo", "counts-per-bar", "lead-in")


def parts(schema):
    """Every schema nested in one by `allOf` and `anyOf`, itself included."""
    yield schema
    for key in ("allOf", "anyOf"):
        for part in schema.get(key, []):
            yield from parts(part)


def control(schema, default=None):
    """How one value is chosen: from `choices`, or as a number between `least` and `most` in
    steps of `step`, or as free `text`. A number that can depend on the dance has other `ways` to
    be set, each by its name with the numbers it takes."""
    valid = Draft7Validator(schema).is_valid
    found = [value for part in parts(schema) for value in part.get("enum", [])]
    found += [part["const"] for part in parts(schema) if "const" in part]
    choices = [value for k, value in enumerate(found) if value not in found[:k] and valid(value)]
    kinds = {part.get("type") for part in parts(schema)}
    result = {"default": default}
    numeric = bool(kinds & {"number", "integer"})
    ways = {value: {} for value in choices if numeric and isinstance(value, str)}
    for part in parts(schema):
        if part.get("type") == "object":
            numbers = {key: control(spec) for key, spec in part["properties"].items()}
            if valid({key: numbers[key]["least"] for key in part["required"]}):
                ways[part["required"][0]] = numbers
    if ways:
        result["ways"] = ways
    elif choices:
        return {**result, "choices": choices}
    if numeric:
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


def parameter(library, key, spec, default):
    """How a parameter of a figure is chosen, what it is called, and its choices in words."""
    how = control(spec, default)
    titles = [part["title"] for part in parts(spec) if "title" in part]
    return {
        **how,
        "title": titles[-1] if titles else key,
        "says": [library.worded(key, value) for value in how.get("choices", [])],
    }


def lengths(library, name, overrides=None):
    """The counts of each figure danced for this one, as written: one alone, or several in turn."""
    figure = library.figures[name]
    if "sequence" not in figure:
        return [{**figure["defaults"], **(overrides or {})}["counts"]]
    return [
        counts for step in figure["sequence"] for counts in lengths(library, *library.step(step))
    ]


def describe(library):
    """What these libraries allow: each formation and its size, each figure with the
    formations it is danced in and how each of its parameters is chosen, and the dance's own
    settings."""
    schema = dance_validator(library).schema["properties"]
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
                "formations": library.danced_in(name),
                "icon": library.icons[library.icon(name)],
                "lengths": lengths(library, name),
                "fewest": library.fewest_for([name]),
                "parameters": {
                    key: parameter(library, key, spec, figure.get("defaults", {}).get(key))
                    for key, spec in figure.get("parameters", {}).items()
                },
            }
            for name, figure in library.figures.items()
        },
        "fields": {key: control(schema[key], schema[key].get("default")) for key in FIELDS},
        # What may be written about the dance: free text, or a list of it.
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
    library = library_of([Path(file) for file in document.get("libraries", [])], read_yaml)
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


def edit(request):
    try:
        if request.get("do") == "read":
            return read(request["files"], request["name"])
        if request.get("do") == "preview":
            # A dance that does not yet end where it must is still shown, as one round.
            whole = open_selection(request["files"])
            if "dance" in whole:
                return whole
            draft = open_selection(request["files"], draft=True)
            # What goes wrong only in a later round is still said.
            return {**whole, "unfinished": whole["error"], "error": None, **draft}
        if request.get("do") in ("choices", "finishes"):
            document = request["document"]
            libraries = [Path(file) for file in document.get("libraries", [])]
            library = library_of(libraries, loader(request["files"]))
            if request["do"] == "finishes":
                return {"ways": finishes(document, library)}
            options = dict(enumerate(request["options"])) if "options" in request else None
            return choices(document, library, *request["place"], options)
        if request.get("do") == "write":
            return write(request["document"], request.get("head", ""))
        raise DanceError(message("file.unknown-request"))
    except FileNotFoundError as exc:
        return {"missing": str(exc), "error": message("file.missing", name=exc)}
    except (DanceError, ValueError, TypeError, KeyError, RecursionError) as exc:
        return {"error": str(exc)}


def edit_json(payload):
    return json.dumps(edit(json.loads(payload)))
