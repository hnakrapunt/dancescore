import json
from pathlib import Path
from textwrap import dedent

import pytest
from jsonschema import Draft7Validator

from dancescore.editor import control, describe, edit
from dancescore.library import Library, parse_yaml
from dancescore.schema import dance_schema

DANCES = Path(__file__).parent / "dances"
SPECS = sorted(DANCES.glob("*.dance.yaml"))


def selection(path):
    return {file.name: file.read_text() for file in [path, *DANCES.glob("*.figures.yaml")]}


def offered(how):
    """A few of the values a control lets through, its ends among them."""
    if "choices" in how:
        return how["choices"]
    if how.get("text"):
        return ["Some words"]
    least, most, step = how["least"], how["most"], how["step"]
    return [value for value in (least, most, least + (step or 1)) if value is not None]


def test_every_value_a_control_offers_is_one_the_library_allows():
    library = Library()
    allowed = describe(library)
    assert set(allowed["figures"]) == set(library.figures)
    for name, figure in library.figures.items():
        for key, spec in figure.get("parameters", {}).items():
            how = allowed["figures"][name]["parameters"][key]
            valid = Draft7Validator(spec).is_valid
            assert offered(how), (name, key)
            assert all(valid(value) for value in offered(how)), (name, key)
            # What a figure does unless told otherwise is among them, or is a formula.
            default = how["default"]
            assert valid(default), (name, key)
            assert default in how.get("choices", [default]) or how.get("formula"), (name, key)


def test_every_setting_of_a_dance_offers_only_what_the_schema_allows():
    library = Library()
    schema = dance_schema(library)["properties"]
    for key, how in describe(library)["fields"].items():
        valid = Draft7Validator(schema[key]).is_valid
        assert offered(how) and all(valid(value) for value in offered(how)), key


def test_a_control_knows_choices_numbers_formulas_and_words():
    counts = {"anyOf": [{"type": "number", "minimum": 0.5, "multipleOf": 0.5}, {"type": "string"}]}
    assert control(counts, 8) == {
        "default": 8,
        "formula": True,
        "least": 0.5,
        "most": None,
        "step": 0.5,
    }
    narrowed = {"allOf": [{"enum": ["top", "bottom", "men"]}, {"enum": ["men", "top"]}]}
    assert control(narrowed, "top") == {"default": "top", "choices": ["top", "men"]}
    assert control({"type": "string", "minLength": 1}) == {
        "default": None,
        "formula": False,
        "text": True,
    }


@pytest.mark.parametrize("path", SPECS, ids=lambda path: path.name.split(".")[0])
def test_a_dance_read_and_written_again_is_the_same_dance(path):
    files = selection(path)
    read = edit({"do": "read", "files": files, "name": path.name})
    written = edit({"do": "write", "document": read["document"], "head": read["head"]})["text"]
    assert json.loads(json.dumps(parse_yaml(written, path))) == read["document"]
    # Written in block style, under the comments that opened the file.
    assert written.startswith(read["head"])
    assert not any(line.rstrip().endswith(("]", "}")) for line in written.splitlines())
    before = edit({"do": "preview", "files": files})
    after = edit({"do": "preview", "files": {**files, path.name: written}})
    assert after["dance"]["frames"] == before["dance"]["frames"]


def test_a_dance_that_does_not_end_where_it_must_is_previewed_as_one_round():
    spec = dedent("""\
        format: dancescore/0.1
        title: Half written
        formation: two-couple-proper
        sequence:
          - circle-left:
              turns: 0.5
        """)
    result = edit({"do": "preview", "files": {"half.dance.yaml": spec}})
    assert "return dancers to their starting places" in result["unfinished"]
    dance = result["dance"]
    assert dance["duration-counts"] == dance["cycle-counts"] == 8
    # One that cannot be danced at all is still refused.
    broken = spec.replace("circle-left", "no-such-figure")
    assert "error" in edit({"do": "preview", "files": {"half.dance.yaml": broken}})


def test_a_whole_dance_previews_every_round_and_lacks_nothing():
    path = DANCES / "orchard-lane.dance.yaml"
    result = edit({"do": "preview", "files": selection(path)})
    assert "unfinished" not in result
    assert result["dance"]["duration-counts"] > result["dance"]["cycle-counts"]
