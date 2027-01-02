"""Compile a selection of YAML files into a dance for the app to play."""

import json
from pathlib import Path

from .compiler import compile_source, normalise_angles
from .library import DanceError, parse_yaml
from .messages import message


def render(path, loader, draft=False):
    try:
        result = compile_source(path, loader, draft=draft)
        return {
            "dance": normalise_angles(result.data),
            "warnings": result.warnings,
            **({"unfinished": result.unfinished[0], "at": ["end"]} if result.unfinished else {}),
        }
    except (DanceError, ValueError, TypeError, RecursionError) as exc:
        return {
            "error": str(exc),
            # For an editor that shows it at its place: the reason alone, and the round.
            "plain": getattr(exc, "plain", str(exc)),
            "round": getattr(exc, "round", None),
            "at": list(getattr(exc, "at", ())),
        }


def check_selection(value):
    # Uploaded parameter schemas must not cause jsonschema to fetch other files.
    if isinstance(value, dict):
        if "$ref" in value:
            raise DanceError(message("file.schema-reference"))
        for child in value.values():
            check_selection(child)
    elif isinstance(value, list):
        for child in value:
            check_selection(child)


def loader(selected):
    """Reads YAML from a selection of files by name, and from nowhere else."""

    def isolated(source):
        if str(source) not in selected:
            raise FileNotFoundError(str(source))
        data = parse_yaml(selected[str(source)], source)
        check_selection(data)
        return data

    return isolated


def open_selection(selected, draft=False):
    try:
        if not isinstance(selected, dict) or not all(isinstance(v, str) for v in selected.values()):
            raise DanceError(message("file.no-selection"))
        dances = [name for name in selected if name.endswith((".dance.yaml", ".dance.yml"))]
        if len(selected) == 1:
            dances = list(selected)
        if len(dances) != 1:
            raise DanceError(message("file.not-one-dance"))

        return render(Path(dances[0]), loader(selected), draft)
    except FileNotFoundError as exc:
        return {
            "missing": str(exc),
            "error": message("file.missing", name=exc),
        }
    except (ValueError, RecursionError) as exc:
        return {"error": str(exc)}


def open_json(payload):
    return json.dumps(open_selection(json.loads(payload)))
