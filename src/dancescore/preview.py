"""Compile a selection of YAML files into a dance for the app to play."""

import base64
import binascii
import json
from pathlib import Path

from .compiler import compile_source, normalise_angles
from .library import DanceError, parse_yaml


def render(path, loader, read=None, draft=False):
    try:
        result = compile_source(path, loader, read=read, draft=draft)
        return {
            "dance": normalise_angles(result.data),
            "warnings": result.warnings,
            **({"unfinished": result.unfinished[0], "at": ["end"]} if result.unfinished else {}),
        }
    except (DanceError, ValueError, TypeError, RecursionError) as exc:
        return {"error": str(exc), "at": list(getattr(exc, "at", ()))}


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


def open_selection(selected, draft=False):
    try:
        if not isinstance(selected, dict) or not all(isinstance(v, str) for v in selected.values()):
            raise DanceError("Expected a selection of dance files.")
        dances = [name for name in selected if name.endswith((".dance.yaml", ".dance.yml"))]
        if len(selected) == 1:
            dances = list(selected)
        if len(dances) != 1:
            raise DanceError("Choose one dance spec and its optional libraries.")

        def isolated(source):
            if str(source) not in selected:
                raise FileNotFoundError(str(source))
            data = parse_yaml(selected[str(source)], source)
            check_selection(data)
            return data

        def music(source):
            # A MIDI file comes with the selection as base64 text, or not at all.
            try:
                return base64.b64decode(selected.get(str(source), ""), validate=True)
            except binascii.Error:
                return None

        return render(Path(dances[0]), isolated, music, draft)
    except FileNotFoundError as exc:
        return {
            "missing": str(exc),
            "error": f"Select {exc} together with the dance.",
        }
    except (ValueError, RecursionError) as exc:
        return {"error": str(exc)}


def open_json(payload):
    return json.dumps(open_selection(json.loads(payload)))
