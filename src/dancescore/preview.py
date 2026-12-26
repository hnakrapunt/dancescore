"""Render a dance for the local server or the offline browser worker."""

import json
from pathlib import Path

from .compiler import compile_source
from .library import DanceError, parse_yaml
from .outputs import html_player, normalise_angles


def render(path, loader):
    try:
        result = compile_source(path, loader)
        return {"html": html_player(normalise_angles(result.data)), "warnings": result.warnings}
    except (DanceError, ValueError, TypeError, RecursionError) as exc:
        return {"error": str(exc)}


def check_selection(value):
    # Uploaded parameter schemas must not cause jsonschema to fetch other files.
    if isinstance(value, dict):
        if "$ref" in value:
            raise DanceError("Browser selections must use inline schemas without $ref.")
        for child in value.values():
            check_selection(child)
    elif isinstance(value, list):
        for child in value:
            check_selection(child)


def open_selection(selected):
    try:
        if not isinstance(selected, dict) or not all(isinstance(v, str) for v in selected.values()):
            raise DanceError("Expected a selection of YAML files.")
        dances = [name for name in selected if name.endswith((".dance.yaml", ".dance.yml"))]
        if len(selected) == 1:
            dances = list(selected)
        if len(dances) != 1:
            raise DanceError("Choose one .dance.yaml file and its optional libraries.")

        def isolated(source):
            if str(source) not in selected:
                raise FileNotFoundError(str(source))
            data = parse_yaml(selected[str(source)], source)
            check_selection(data)
            return data

        return render(Path(dances[0]), isolated)
    except FileNotFoundError as exc:
        return {
            "missing": str(exc),
            "error": f"Select {exc} with the dance, or launch the dance from the terminal.",
        }
    except (ValueError, RecursionError) as exc:
        return {"error": str(exc)}


def open_json(payload):
    return json.dumps(open_selection(json.loads(payload)))
