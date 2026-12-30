import json
from copy import deepcopy
from pathlib import Path
from textwrap import dedent

import pytest
from jsonschema import Draft7Validator

from dancescore.editor import control, describe, edit
from dancescore.library import DanceError, Library, parse_yaml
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
            # What a figure does unless told otherwise is among them.
            default = how["default"]
            assert valid(default), (name, key)
            assert default in how.get("choices", [default]), (name, key)


def test_every_setting_of_a_dance_offers_only_what_the_schema_allows():
    library = Library()
    schema = dance_schema(library)["properties"]
    for key, how in describe(library)["fields"].items():
        valid = Draft7Validator(schema[key]).is_valid
        assert offered(how) and all(valid(value) for value in offered(how)), key


def test_a_control_knows_choices_numbers_and_words():
    counts = {"type": "number", "minimum": 0.5, "multipleOf": 0.5}
    assert control(counts, 8) == {"default": 8, "least": 0.5, "most": None, "step": 0.5}
    narrowed = {"allOf": [{"enum": ["top", "bottom", "men"]}, {"enum": ["men", "top"]}]}
    assert control(narrowed, "top") == {"default": "top", "choices": ["top", "men"]}
    assert control({"type": "string", "minLength": 1}) == {"default": None, "text": True}


def test_a_figure_made_of_others_is_danced_where_they_all_are():
    library = Library()
    for name, how in describe(library)["figures"].items():
        parts = [library.step(step)[0] for step in library.figures[name].get("sequence", [name])]
        shared = set.intersection(*(set(library.danced_in(part)) for part in parts))
        assert set(how["formations"]) == shared and shared, name


def test_a_number_that_can_depend_on_the_dance_says_how_it_can_be_set():
    allowed = describe(Library())
    assert allowed["fields"]["repeats"]["ways"] == {"couples": {}}
    figures = allowed["figures"]
    assert list(figures["wait"]["parameters"]["counts"]["ways"]) == ["per-couple", "fill"]
    assert list(figures["circle-left"]["parameters"]["counts"]["ways"]) == ["per-couple"]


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
              turns: 1.5
        """)
    result = edit({"do": "preview", "files": {"half.dance.yaml": spec}})
    assert "where they began" in result["unfinished"]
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


def test_every_figure_has_an_icon_from_its_library():
    library = Library()
    allowed = describe(library)
    for name in library.figures:
        assert library.icon(name) in library.icons, name
        assert allowed["figures"][name]["icon"] == library.icons[library.icon(name)]
    # Every drawing is used, and none is left for a figure that has the plain one.
    assert {library.icon(name) for name in library.figures} | {"move"} == set(library.icons)


def test_what_a_move_changes_is_said_in_words():
    figures = describe(Library())["figures"]
    for name, figure in figures.items():
        for key, how in figure["parameters"].items():
            assert len(how["says"]) == len(how.get("choices", [])), (name, key)
            # Whatever there is to choose has words for all of its values.
            if len(how["says"]) > 1:
                assert all(how["says"]), (name, key)
                assert len(set(how["says"])) == len(how["says"]), (name, key)


def test_a_library_words_its_own_settings(tmp_path):
    path = tmp_path / "own.yaml"

    def words(template):
        path.write_text(
            f'format: dancescore-library/0.1\nid: own/1\nsettings:\n  height: "{template}"\n'
        )
        return Library([path])

    library = words("{height:high=up high|low=down low}")
    assert library.worded("height", "high") == "up high"
    assert library.worded("height", "middling") is None
    assert library.worded("width", "wide") is None
    with pytest.raises(DanceError, match="must refer to {height} alone"):
        words("{width} wide")


def test_a_library_draws_its_own_icons_and_a_figure_names_one(tmp_path):
    path = tmp_path / "own.figures.yaml"
    spec = dedent("""\
        format: dancescore-library/0.1
        id: own/1
        icons:
          spiral: M12 12A2 2 0 1 1 14 14A4 4 0 1 1 8 12
        figures:
          wind-up:
            extends: circle-left
            icon: spiral
          wind-up-twice:
            sequence:
              - wind-up
              - circle-right
          once-round:
            extends: circle-left
        """)
    path.write_text(spec)
    library = Library([path])
    assert library.icons[library.icon("wind-up")] == "M12 12A2 2 0 1 1 14 14A4 4 0 1 1 8 12"
    # A figure made of others takes the icon of its first. One that only extends keeps its parent's.
    assert library.icon("wind-up-twice") == "spiral"
    assert library.icon("once-round") == library.icon("circle-left")
    # An icon must be one a library draws, and a drawing must be a path and nothing else.
    path.write_text(spec.replace("icon: spiral", "icon: whirl"))
    with pytest.raises(DanceError, match="wind-up.icon: unknown icon whirl"):
        Library([path])
    path.write_text(spec.replace("M12 12A2", "<script>M12 12A2"))
    with pytest.raises(DanceError):
        Library([path])


def test_a_passage_of_several_lines_is_kept():
    document = {"title": "Lines", "source": {"notes": "One line.\nAnother, after it."}}
    written = edit({"do": "write", "document": document})["text"]
    assert json.loads(json.dumps(parse_yaml(written, "lines"))) == document
    assert "notes: |" in written


def broken(**changes):
    document = {
        "format": "dancescore/0.1",
        "title": "Broken",
        "formation": "two-couple-proper",
        "sections": [
            {"label": "A", "sequence": ["circle-left", "circle-right"]},
            {"label": "A", "sequence": ["wait", "wait"]},
        ],
        **changes,
    }
    text = edit({"do": "write", "document": document})["text"]
    return edit({"do": "preview", "files": {"broken.dance.yaml": text}})


def section(*sequence):
    return [
        {"label": "A", "sequence": ["circle-left", "circle-right"]},
        {"label": "A", "sequence": list(sequence)},
    ]


@pytest.mark.parametrize(
    "changes, at",
    [
        ({"sections": section("wait", "line-up-and-back")}, ["sections", 1, "sequence", 1]),
        ({"sections": section("wait", "reel-the-set")}, ["sections", 1, "sequence", 1]),
        (
            {"sections": section({"wait": {"counts": {"per-couple": 1, "plus": -9}}})},
            ["sections", 1, "sequence", 0, "counts"],
        ),
        (
            {"sections": section("wait", {"circle-left": {"turns": 99}})},
            ["sections", 1, "sequence", 1, "turns"],
        ),
        ({"couples": 3}, ["couples"]),
        ({"repeats": 99}, ["repeats"]),
        ({"sections": section({"partner-two-hand-turn": {"turns": 0.5}})}, ["end"]),
    ],
)
def test_what_is_wrong_says_where(changes, at):
    result = broken(**changes)
    assert result.get("error") or result.get("unfinished")
    assert result["at"] == at


def in_sections(path):
    files = selection(path)
    document = edit({"do": "read", "files": files, "name": path.name})["document"]
    if "sections" not in document:
        document["sections"] = [{"label": "A", "sequence": document.pop("sequence")}]
    return files, document


@pytest.mark.parametrize("path", SPECS, ids=lambda path: path.name.split(".")[0])
def test_what_a_sound_dance_does_is_never_refused_or_warned_of(path):
    files, document = in_sections(path)
    for s, part in enumerate(document["sections"]):
        for k, step in enumerate(part["sequence"]):
            # Where the dance has its figure as the library gives it, that is a sound choice.
            if not isinstance(step, str):
                continue
            place = {"document": document, "files": files, "place": [s, k]}
            limits = edit({"do": "choices", **place})
            assert step not in limits["refused"] and step not in limits["warned"]


def judged(sequence, k, **more):
    document = {"title": "Try", "sections": [{"label": "A", "sequence": list(sequence)}], **more}
    return edit({"do": "choices", "document": document, "files": {}, "place": [0, k]})


def test_a_choice_warns_of_what_it_would_break():
    sound = judged(["circle-left", "fall-into-line", "line-up-and-back"], 1)["warned"]
    assert "line-up-and-back" in sound["circle-left"]
    whole = judged(["circle-left", "circle-right"], 0)["warned"]
    assert "unfinished" in whole["partners-cross"] and "circle-right" not in whole
    # The size of the set is the one thing no other move can put right.
    small = judged(["partner-set"], 0, formation="circle", couples=2)["refused"]
    assert set(small) == {"chain-and-turn"}


@pytest.mark.parametrize(
    "formation, sequence",
    [
        ("double-circle", ["trade-sides", "turn-under", "trade-sides", "turn-under"]),
        ("two-couple-proper", ["circle-left", "fall-into-line", "line-up-and-back"]),
    ],
)
def test_a_round_is_judged_alike_however_it_is_come_by(formation, sequence):
    """What is said of a choice depends on the round it makes, and on nothing it replaces."""
    for k, chosen in enumerate(sequence):
        verdicts = []
        for there in ("wait", "partner-two-hand-turn", *sequence):
            limits = judged([*sequence[:k], there, *sequence[k + 1 :]], k, formation=formation)
            verdicts.append((limits["refused"].get(chosen), limits["warned"].get(chosen)))
        assert len(set(verdicts)) == 1, chosen
        # Nor does building it from the start, one move after another, stop anywhere.
        assert chosen not in judged([*sequence[:k], "wait"], k, formation=formation)["refused"]


def test_the_values_of_a_move_are_judged_as_moves_are():
    turn = "partner-two-hand-turn"
    options = [{turn: {"turns": turns}} for turns in (0.5, 1, 1.5)]
    for sequence, k in [(["circle-left", turn], 1), ([turn, "circle-left"], 0)]:
        document = {"title": "Try", "sections": [{"label": "A", "sequence": sequence}]}
        request = {"document": document, "files": {}, "place": [0, k], "options": options}
        assert set(edit({"do": "choices", **request})["warned"]) == {0, 2}


@pytest.mark.parametrize("path", SPECS, ids=lambda path: path.name.split(".")[0])
def test_every_way_to_finish_makes_a_whole_dance(path):
    files, document = in_sections(path)
    last = document["sections"][-1]
    last["sequence"].pop()
    last.pop("counts", None)
    if not last["sequence"]:
        document["sections"].pop()
    if not document["sections"]:
        return
    document["sections"][-1].pop("counts", None)
    ways = edit({"do": "finishes", "document": document, "files": files})["ways"]
    for way in ways:
        whole = deepcopy(document)
        whole["sections"][-1]["sequence"] += way["moves"]
        text = edit({"do": "write", "document": whole})["text"]
        result = edit({"do": "preview", "files": {**files, path.name: text}})
        assert "error" not in result and "unfinished" not in result, way


def test_a_round_one_move_short_is_offered_that_move():
    sequence = ["circle-left", "partners-cross"]
    document = {"title": "Try", "sections": [{"label": "A", "sequence": sequence}]}
    ways = edit({"do": "finishes", "document": document, "files": {}})["ways"]
    assert ["partners-cross"] in [way["moves"] for way in ways]
    # Those that fill out the phrase come first.
    counts = [(way["counts"] + 12) % 16 != 0 for way in ways]
    assert counts == sorted(counts)


def test_the_lengths_of_a_figure_are_those_it_is_danced_in():
    library = Library()
    for figure, how in describe(library)["figures"].items():
        for couples in (4, 6):
            danced = [params["counts"] for _, _, params, *_ in library.expand([figure], couples)]
            # A figure that fills a phrase has nothing left to fill at the start of a round.
            written = [
                library.amount(length, couples, figure, library.filling)
                for length in how["lengths"]
            ]
            assert sum(written) == sum(danced), figure


def test_what_a_figure_is_named_for_cannot_be_set_otherwise():
    means = {"two": "both", "three": 3, "four": 4, "half": 0.5, "twice": 2}
    library = Library()
    for name, how in describe(library)["figures"].items():
        words = {means.get(word, word) for word in name.split("-")}
        for key, value in how["parameters"].items():
            if key != "counts" and value["default"] in words and value["default"] is not True:
                assert value.get("choices") == [value["default"]], f"{name}: {key}"


def test_circling_three_places_is_for_rings_of_four():
    figures = describe(Library())["figures"]
    # A big circle walks round some way, and not by parts of a turn.
    assert not any(
        "circle" in figures[name]["formations"] for name in ("circle-left", "half-circle-left")
    )
    assert "circle" in figures["all-circle-left"]["formations"]
    assert not {"circle", "longways-proper", "three-couple-proper", "threes-facing-threes"} & set(
        figures["circle-left-three-quarters"]["formations"]
    )
