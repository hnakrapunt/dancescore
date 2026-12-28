"""Declarative libraries are the source for defaults, documentation and schemas."""

import json
import re
import string
from copy import deepcopy
from importlib.resources import files
from pathlib import Path

from jsonschema import Draft7Validator
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError


class DanceError(ValueError):
    """An author-facing diagnostic."""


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
CALL_LEAD = {"type": "number", "minimum": 1, "maximum": 16}
DIAGONAL = {"enum": ["first", "second"]}
ROWS = {"enum": ["top", "bottom"]}
# Primitive contracts also constrain custom libraries. Defaults must satisfy these.
CONTRACTS = {
    "cast": {"direction": {"enum": ["down", "up"]}, "return": {"type": "boolean"}},
    "corner-cross": {"corners": DIAGONAL},
    "corner-turn": {"corners": DIAGONAL, "turns": {"enum": [1, 2]}},
    "corner-set": {"corners": DIAGONAL},
    "down-and-back": {"style": {"enum": ["lead", "slip"]}},
    "clap": {},
    "double-and-back": {"direction": {"enum": ["up", "down"]}},
    "half-star": {"hand": {"enum": ["right", "left"]}},
    "turn-single": {"direction": {"enum": ["left", "right"]}},
    "line-around": {"line": {"enum": ["women", "men"]}},
    "half-poussette": {"rows": ROWS, "top-man": {"enum": ["forward", "back"]}},
    "cross-and-cast": {"rows": ROWS},
    "lead-up-and-cast": {},
    "sashay-the-set": {"path": {"enum": ["down-and-back", "up"]}},
    "reel-the-set": {},
    "cast-off-and-arch": {},
    "branle-double": {"direction": {"enum": ["left", "right"]}},
    "six-singles": {},
    "pass-in-front": {},
    "promenade-turn": {"direction": {"enum": ["out", "back"]}},
    "balance": {},
    "trade-sides": {},
    "turn-under": {},
    "circle": {
        "turns": {"type": "number", "enum": [0.25, 0.5, 0.75, 1, 1.25, 1.5, 2]},
        "direction": {"enum": ["left", "right"]},
    },
    "turn": {
        "turns": {"type": "number", "enum": [0.5, 1, 1.5, 2]},
        "direction": {"enum": ["left", "right"]},
        "hands": {"enum": ["both", "right", "left", "none"]},
    },
    "back-to-back": {"shoulder": {"enum": ["right", "left"]}},
    "forward-and-back": {"distance": {"type": "number", "minimum": 10, "maximum": 40}},
    "changes": {
        "changes": {"type": "integer", "minimum": 1, "maximum": 8},
        "first-pass": {"enum": ["left", "right"]},
        "hands": {"enum": ["alternating", "none"]},
    },
    "set": {},
    "wait": {},
}
FIGURE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "description": {"type": "string"},
        "extends": {"type": "string"},
        "motion": {"enum": list(CONTRACTS)},
        "sequence": {"type": "array", "minItems": 1, "maxItems": 256},
        "defaults": {"type": "object"},
        "parameters": {"type": "object"},
        "call": {"type": "string"},
        "teaching": {"type": "string"},
    },
}
LIBRARY_SCHEMA = {
    "$schema": "http://json-schema.org/draft-07/schema#",
    "type": "object",
    "required": ["format", "id", "figures"],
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
    },
}


class Library:
    def __init__(self, paths=(), *, loader=load_yaml):
        self.raw = {}
        self.figures = {}
        self.ids = []
        increments = []
        builtin = files("dancescore").joinpath("data/english-country.yaml")
        for path in [builtin, *paths]:
            data = load_yaml(str(path)) if path is builtin else loader(path)
            errors = list(Draft7Validator(LIBRARY_SCHEMA).iter_errors(data))
            if errors:
                raise DanceError(f"{path}: {errors[0].message}")
            if data["id"] in self.ids:
                raise DanceError(f"Duplicate library id: {data['id']}")
            self.ids.append(data["id"])
            if "count-step" in data:
                increments.append(data["count-step"])
            for name, definition in data["figures"].items():
                if name in self.raw:
                    raise DanceError(f"Duplicate figure identifier: {name}")
                self.raw[name] = deepcopy(definition)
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
        else:
            contract = {"counts": self.counts, **CONTRACTS[result["motion"]]}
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
            for key in ("call", "teaching"):
                if key not in result:
                    raise DanceError(f"{name}: missing {key}")
                try:
                    for _, field, _, _ in string.Formatter().parse(result[key]):
                        if field and (not re.fullmatch(IDENTIFIER, field) or field not in params):
                            raise ValueError(f"unknown placeholder {field}")
                    result[key].format_map(defaults)
                except (ValueError, KeyError, TypeError) as exc:
                    raise DanceError(f"{name}.{key}: {exc}") from exc
        self.figures[name] = result
        return result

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
            for key, spec in {"counts": self.counts, **CONTRACTS[figure["motion"]]}.items():
                if not Draft7Validator(spec).is_valid(resolved[key]):
                    raise DanceError(f"{name}.{key}: outside movement primitive's supported values")
        return name, overrides

    def expand(self, sequence):
        for step in sequence:
            name, overrides = self.step(step)
            figure = self.figures[name]
            if "sequence" in figure:
                yield from self.expand(figure["sequence"])
            else:
                yield name, figure, {**figure["defaults"], **overrides}
