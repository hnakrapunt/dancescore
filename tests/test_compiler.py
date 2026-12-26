import json
import xml.etree.ElementTree as ET
from copy import deepcopy
from pathlib import Path

import pytest
from jsonschema import Draft7Validator

from dancescore.cli import main
from dancescore.compiler import compile_document, compile_file
from dancescore.library import DanceError, Library, load_yaml
from dancescore.outputs import html_player, normalise_angles, webvtt, write_artifacts
from dancescore.schema import dance_schema

ROOT = Path(__file__).resolve().parents[1]


def test_schema_and_compiler_agree_on_every_identifier():
    library = Library()
    schema = dance_schema(library)
    Draft7Validator.check_schema(schema)
    for name in library.figures:
        for step in [name, {name: {}}]:
            assert Draft7Validator(schema).is_valid(
                {"format": "dancescore/0.1", "title": "Test", "sequence": [step]}
            )
    for step in [
        "typo",
        {"circle-left": {"turns": 0.33}},
        {"circle-left": {"typo": 8}},
        {"wait": None},
    ]:
        assert not Draft7Validator(schema).is_valid(
            {"format": "dancescore/0.1", "title": "Test", "sequence": [step]}
        )


def test_fixed_set_exact_positions_and_no_boundary_jumps():
    result = compile_file(ROOT / "examples/practice.dance.yaml").data
    assert result["cycle-counts"] == 32
    for index in [0, 256, 512]:
        assert [p[:2] for p in result["frames"][index]["poses"]] == [
            [-80, 0],
            [80, 0],
            [-80, 160],
            [80, 160],
        ]
    for a, b in zip(result["frames"], result["frames"][1:]):
        assert b["count"] > a["count"]
        assert all(abs(q[k] - p[k]) < 20 for p, q in zip(a["poses"], b["poses"]) for k in (0, 1))


@pytest.mark.parametrize("couples", [2, 3, 4, 5, 6])
@pytest.mark.parametrize("improper", [False, True])
def test_progression_and_end_effects(couples, improper):
    document = deepcopy(load_yaml(ROOT / "examples/progression.dance.yaml"))
    document["formation"] = "duple-minor-improper" if improper else "duple-minor-proper"
    document["couples"] = couples
    document["repeats"] = 6
    result = compile_document(document, Library()).data
    poses = next(f["poses"] for f in result["frames"] if f["count"] == 64)
    assert poses[0][1] == 160  # first couple physically progresses down
    assert poses[2][1] == 0  # second couple physically progresses up
    if couples % 2:
        assert poses[-1][1] == (couples - 1) * 160  # unpaired bottom couple waits
    for frame in result["frames"]:
        assert all(-220 < p[0] < 220 and -100 < p[1] < couples * 160 for p in frame["poses"])
    # At all round boundaries couples occupy unique, stable places with their original partners.
    for frame in result["frames"]:
        if frame["count"] % 64 == 0:
            positions = frame["poses"]
            assert len({(round(p[0]), round(p[1])) for p in positions}) == 2 * couples
            for a, b in zip(positions[::2], positions[1::2]):
                assert a[1] == b[1]
                assert a[0] == -b[0]
    for a, b in zip(result["frames"], result["frames"][1:]):
        assert all(abs(q[k] - p[k]) < 20 for p, q in zip(a["poses"], b["poses"]) for k in (0, 1))


def test_invalid_progression_is_not_repaired_by_teleporting():
    document = {
        "title": "Bad progression",
        "formation": "duple-minor-proper",
        "sequence": ["circle-left"],
    }
    with pytest.raises(DanceError, match="progression failed"):
        compile_document(document, Library())


def test_bad_section_duration_and_precondition():
    with pytest.raises(DanceError, match="expected 16 counts, got 8"):
        compile_document(
            {
                "title": "Bad",
                "sections": [{"label": "A1", "counts": 16, "sequence": ["circle-left"]}],
            },
            Library(),
        )
    document = {"title": "Bad", "sequence": [{"circle-left": {"turns": 0.25}}, "three-changes"]}
    with pytest.raises(DanceError, match="partners are not across"):
        compile_document(document, Library())


def test_aliases_and_macros_are_loaded_into_editor_schema():
    library = Library([ROOT / "examples/local.figures.yaml"])
    expanded = list(library.expand(["circle-there-and-back", "left-first-three-changes"]))
    assert [e[0] for e in expanded] == ["circle-left", "circle-right", "left-first-three-changes"]
    assert expanded[-1][2]["hands"] == "none"
    assert expanded[-1][2]["first-pass"] == "left"
    assert Draft7Validator(dance_schema(library)).is_valid(
        {"format": "dancescore/0.1", "title": "Test", "sequence": ["left-first-three-changes"]}
    )


def test_duplicate_keys_and_source_locations(tmp_path):
    p = tmp_path / "bad.dance.yaml"
    p.write_text("format: dancescore/0.1\ntitle: A\ntitle: B\nsequence: [wait]\n")
    with pytest.raises(DanceError, match="duplicate key"):
        compile_file(p)
    p.write_text("format: dancescore/0.1\ntitle: A\ntempo: fast\nsequence: [wait]\n")
    with pytest.raises(DanceError, match=r"bad.dance.yaml:3:1:"):
        compile_file(p)


@pytest.mark.parametrize(
    "definition, message",
    [
        ("a: {extends: b}\n  b: {extends: a}", "cyclic"),
        ("a: {sequence: [b]}\n  b: {sequence: [a]}", "Cyclic"),
        ("a: {extends: wait, defaults: {counts: -1}}", "invalid parameter"),
        ("a: {extends: wait, call: '{typo}'}", "unknown placeholder"),
        ("wait: {extends: circle-left}", "Duplicate figure"),
    ],
)
def test_invalid_library_definitions(tmp_path, definition, message):
    p = tmp_path / "bad.yaml"
    p.write_text("format: dancescore-library/0.1\nid: test/1\nfigures:\n  " + definition + "\n")
    with pytest.raises(DanceError, match=message):
        Library([p])


def test_preroll_fade_and_call_timing():
    document = {
        "title": "Calls",
        "repeats": 3,
        "calling": {"fade-after": 1},
        "sequence": ["partner-set"],
    }
    result = compile_document(document, Library())
    assert len(result.data["cues"]) == 1
    assert result.data["cues"][0]["start"] == -4
    assert result.data["preroll-counts"] == 4
    assert "00:00:00.000 -->" in webvtt(result.data)
    assert not result.warnings
    document["calling"]["profile"] = "teaching"
    assert compile_document(document, Library()).warnings
    document["calling"]["fade-after"] = 0
    result = compile_document(document, Library())
    assert result.data["preroll-counts"] == 0
    assert not result.data["cues"]


def test_artifacts_share_timing_and_escape_html(tmp_path):
    result = compile_file(ROOT / "examples/practice.dance.yaml")
    result.data["title"] = "</script><script>window.bad=true</script>__DATA__"
    names = write_artifacts(result, tmp_path)
    assert len(names) == 5
    data = json.loads((tmp_path / "dance.json").read_text())
    assert data["duration-counts"] == 64
    ET.parse(tmp_path / "diagram.svg")
    html = (tmp_path / "index.html").read_text()
    assert "<script>window.bad=true</script>" not in html
    assert "\\u003c/script\\u003e" in html
    assert "window.bad=true" in html
    normalised = normalise_angles(data)
    for a, b in zip(normalised["frames"], normalised["frames"][1:]):
        assert all(abs(p[2] - q[2]) <= 180 for p, q in zip(a["poses"], b["poses"]))
    assert html_player(data).startswith("<!doctype html>")


def test_cli_init_check_compile_and_strict(tmp_path, capsys):
    assert main(["init", str(tmp_path)]) == 0
    assert main(["init", str(tmp_path)]) == 1
    assert "Refusing to overwrite" in capsys.readouterr().err
    path = tmp_path / "practice.dance.yaml"
    assert main(["check", str(path), "--strict"]) == 0
    assert main(["compile", str(path), "-o", str(tmp_path / "artifacts")]) == 0
    assert (tmp_path / "artifacts/index.html").exists()


def test_checked_in_schemas_match_their_libraries():
    from dancescore.library import LIBRARY_SCHEMA

    assert json.loads((ROOT / "schemas/dance.schema.json").read_text()) == dance_schema(Library())
    assert json.loads((ROOT / "schemas/library.schema.json").read_text()) == LIBRARY_SCHEMA
    assert json.loads((ROOT / "schemas/custom.schema.json").read_text()) == dance_schema(
        Library([ROOT / "examples/local.figures.yaml"])
    )


def test_custom_parameter_schema_cannot_widen_primitive_support(tmp_path):
    p = tmp_path / "custom.yaml"
    p.write_text("""format: dancescore-library/0.1
id: test/1
figures:
  wide-circle:
    extends: circle-left
    parameters:
      turns: {type: number}
""")
    library = Library([p])
    schema = dance_schema(library)
    assert not Draft7Validator(schema).is_valid(
        {
            "format": "dancescore/0.1",
            "title": "Test",
            "sequence": [{"wide-circle": {"turns": 0.33}}],
        }
    )
    with pytest.raises(DanceError):
        library.step({"wide-circle": {"turns": 0.33}})


@pytest.mark.parametrize("value", [".nan", ".inf", "2026-12-26"])
def test_yaml_input_uses_json_compatible_values(tmp_path, value):
    p = tmp_path / "bad.dance.yaml"
    p.write_text(f"format: dancescore/0.1\ntitle: A\ntempo: {value}\nsequence: [wait]\n")
    with pytest.raises(DanceError):
        compile_file(p)
