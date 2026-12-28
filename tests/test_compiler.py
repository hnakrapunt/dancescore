from copy import deepcopy
from functools import cache
from itertools import combinations
from math import cos, dist, pi, radians, sin
from pathlib import Path

import pytest
from jsonschema import Draft7Validator

from dancescore.compiler import compile_document, compile_file
from dancescore.library import DanceError, Library, load_yaml
from dancescore.outputs import player_page
from dancescore.preview import open_selection
from dancescore.schema import dance_schema

ROOT = Path(__file__).resolve().parents[1]
# The tests keep their own copies of dances, so the published examples can change freely.
DANCES = Path(__file__).parent / "dances"


# The player's dancer at life size: a body 36 across and 22 deep (square for men, oval for
# women) with a head of radius 8 on its front edge, each inside an outline 1.7 wide. It always draws
# them at twice that.
EDGE = 0.85
HEAD = [((8 + EDGE) * cos(t), -11 + (8 + EDGE) * sin(t)) for t in (k * pi / 8 for k in range(16))]
OUTLINES = {
    "men": [(x * (18 + EDGE), y * (11 + EDGE)) for x in (-1, 1) for y in (-1, 1)] + HEAD,
    "women": [
        ((18 + EDGE) * cos(t), (11 + EDGE) * sin(t)) for t in (k * pi / 16 for k in range(32))
    ]
    + HEAD,
}
AXES = [(cos(t), sin(t)) for t in (k * pi / 36 for k in range(72))]


@cache
def reach(role, turn):
    """How far a dancer turned by `turn` extends from its center along each axis."""
    turned = [
        (x * cos(turn) - y * sin(turn), x * sin(turn) + y * cos(turn)) for x, y in OUTLINES[role]
    ]
    return [max(x * ax + y * ay for x, y in turned) for ax, ay in AXES]


def apart(a, b, roles):
    """The size at which two outlines meet, judged along axes fixed to the first dancer."""
    (ax, ay, facing), (bx, by, other) = a, b
    turn = radians(facing)
    x, y = bx - ax, by - ay
    across, along = x * cos(turn) + y * sin(turn), y * cos(turn) - x * sin(turn)
    mine, theirs = reach(roles[0], 0), reach(roles[1], radians(round((other - facing) % 360, 1)))
    return max(
        (across * ux + along * uy) / (mine[k] + theirs[k - len(AXES) // 2])
        for k, (ux, uy) in enumerate(AXES)
    )


def room(a, b, roles):
    """The largest size at which two dancers' outlines stay apart."""
    return max(apart(a, b, roles), apart(b, a, roles[::-1]))


def tightest(data):
    roles = [dancer["role"] for dancer in data["dancers"]]
    return min(
        (room(a, b, (roles[i], roles[j])), frame["count"], i, j)
        for frame in data["frames"]
        for (i, a), (j, b) in combinations(enumerate(frame["poses"]), 2)
        if dist(a[:2], b[:2]) < 90
    )


@pytest.mark.parametrize("path", sorted(DANCES.glob("*.dance.yaml")), ids=lambda path: path.name)
def test_dancers_touch_but_never_overlap_at_full_size(path):
    result = compile_file(path)
    assert not result.warnings
    assert tightest(result.data)[0] >= 2


@pytest.mark.parametrize(
    "name,couples",
    [
        ("lantern-ring", 2),
        ("lantern-ring", 3),
        ("toss-the-duchess", 2),
        ("toss-the-duchess", 4),
        ("la-chapelloise", 2),
        ("la-chapelloise", 8),
        ("la-chapelloise", 16),
        ("hole-in-the-wall", 5),
        ("virginia-reel", 2),
        ("virginia-reel", 3),
        ("virginia-reel", 6),
    ],
)
def test_other_set_sizes_leave_the_same_room(name, couples):
    document = {**load_yaml(DANCES / f"{name}.dance.yaml"), "couples": couples, "repeats": 2}
    assert tightest(compile_document(document, Library()).data)[0] >= 2


def test_physical_snob_three_couple_order():
    data = compile_file(DANCES / "physical-snob.dance.yaml").data
    assert data["cycle-counts"] == 72
    positions = {f["count"]: f["poses"] for f in data["frames"]}
    for count, order in [
        (24, "123"),
        (30, "213"),
        (36, "231"),
        (42, "213"),
        (48, "123"),
        (54, "213"),
        (60, "231"),
        (72, "231"),
        (144, "312"),
        (216, "123"),
    ]:
        for row, couple in enumerate(order):
            man = 2 * (int(couple) - 1)
            side = 80 if count == 54 and couple == "1" else -80
            assert positions[count][man][:2] == [side, 160 * row]
            assert positions[count][man + 1][:2] == [-side, 160 * row]


@pytest.mark.parametrize("couples", [2, 4, 7])
def test_virginia_reel_sends_each_head_couple_to_the_foot(couples):
    document = {**load_yaml(DANCES / "virginia-reel.dance.yaml"), "couples": couples, "repeats": 2}
    data = compile_document(document, Library()).data
    assert data["cycle-counts"] == 124
    positions = {f["count"]: f["poses"] for f in data["frames"]}
    foot = 160 * (couples - 1)
    # The reel leaves the head couple in the middle below the foot, the lines standing back.
    assert positions[92][0] == [-42, foot + 80, 90] and positions[92][1][:2] == [42, foot + 80]
    assert [positions[92][i][0] for i in range(2, 2 * couples)] == [-126, 126] * (couples - 1)
    # The sashay brings everyone home before the lines cast off.
    assert [p[:2] for p in positions[100]] == [p[:2] for p in positions[0]]
    for round_, top in [(1, 1), (2, 2)]:
        order = [(top + row) % couples for row in range(couples)]
        for row, couple in enumerate(order):
            assert positions[124 * round_][2 * couple] == [-80, 160 * row, 90]
            assert positions[124 * round_][2 * couple + 1] == [80, 160 * row, 270]
    # A caller numbers couples by this round's place, so the new head couple are the ones.
    assert [row[2] for row in data["places"]] == [1, 0]
    assert [row[0] for row in data["places"]] == [0, couples - 1]


def test_whole_set_figures_need_their_set():
    document = load_yaml(DANCES / "virginia-reel.dance.yaml")
    with pytest.raises(DanceError, match="requires a longways set danced as one"):
        compile_document({**document, "formation": "duple-minor-proper"}, Library())
    document["sections"][4]["sequence"] = ["partner-set", "sashay-back"]
    document["sections"][4]["counts"] = 12
    with pytest.raises(DanceError, match="Sashay up follows a reel"):
        compile_document(document, Library())


def test_places_follow_progression_and_waiting():
    data = compile_file(DANCES / "orchard-lane.dance.yaml").data
    # The second couple becomes neutral while out, then rejoins in first position.
    assert [row[2] for row in data["places"][:3]] == [1, -1, 0]
    data = compile_file(DANCES / "physical-snob.dance.yaml").data
    assert [row[0] for row in data["places"][:3]] == [0, 2, 1]


@pytest.mark.parametrize("name", ["la-chapelloise", "toss-the-duchess"])
@pytest.mark.parametrize("couples", [2, 6, 16])
def test_mixers_progress_without_reset(name, couples):
    doc = load_yaml(DANCES / f"{name}.dance.yaml")
    doc.update(couples=couples, repeats=3)
    data = compile_document(doc, Library()).data
    assert data["cycle-counts"] == 32
    for n, pairs in enumerate(data["mixer-pairs"]):
        assert pairs == [[2 * i, 2 * ((i + n) % couples) + 1] for i in range(couples)]
        frame = next(f for f in data["frames"] if f["count"] == n * 32 + 1)
        assert all(any({a, b} == {m, w} for a, b, *_ in frame["hands"]) for m, w in pairs)
    for frame in data["frames"]:
        assert all(dist(a[:2], b[:2]) >= 44 for a, b in combinations(frame["poses"], 2))
    doc["sections"][-1]["sequence"].pop()
    del doc["sections"][-1]["counts"]
    with pytest.raises(DanceError, match="partner exchange"):
        compile_document(doc, Library())


def test_king_and_corner_figures():
    kings = compile_file(DANCES / "march-of-the-three-kings.dance.yaml").data
    assert kings["source"]["tune"] == "O'Carolan's Welcome"
    frames = {f["count"]: f for f in kings["frames"]}
    home = [p[:2] for p in frames[0]["poses"][:4]]
    for count in [16, 36, 40]:
        assert [p[:2] for p in frames[count]["poses"][:4]] == home[::-1]
    for count in [32, 44, 48]:
        assert [p[:2] for p in frames[count]["poses"][:4]] == home
    assert [p[:2] for p in frames[64]["poses"][:4]] == home[2:] + home[:2]
    yellow = compile_file(DANCES / "yellow-stockings.dance.yaml").data
    assert yellow["cycle-counts"] == 48
    for count, diagonal in [(3, [0, 3]), (15, [1, 2])]:
        frame = next(f for f in yellow["frames"] if f["count"] == count)
        assert frame["hands"][0][:2] == diagonal
    comical = compile_file(DANCES / "comical-fellow.dance.yaml").data
    assert [
        e["start"] for e in comical["events"] if e["figure"] == "clap-four" and e["round"] == 1
    ] == [48, 72]


def test_hole_in_the_wall_first_round():
    data = compile_file(DANCES / "hole-in-the-wall.dance.yaml").data
    positions = {f["count"]: [p[:2] for p in f["poses"][:4]] for f in data["frames"]}
    a, b, c, d = positions[0]
    assert positions[12] == positions[24] == positions[42] == positions[0]
    assert positions[30] == [d, b, c, a]
    assert positions[36] == [d, c, b, a]
    assert positions[48] == [c, d, a, b]


@pytest.mark.parametrize("couples", [2, 6, 16])
def test_single_circle_links_every_dancer_and_returns_home(couples):
    dance = load_yaml(DANCES / "lantern-ring.dance.yaml")
    dance.update(couples=couples, repeats=1)
    frames = compile_document(dance, Library()).data["frames"]
    links = frames[1]["hands"]
    assert len(links) == 2 * couples
    assert {link[0] for link in links} == {link[1] for link in links} == set(range(2 * couples))
    assert frames[-1]["count"] == 64
    for start, end in zip(frames[0]["poses"], frames[-1]["poses"]):
        assert end[:2] == pytest.approx(start[:2], abs=0.001)


def test_single_circle_rejects_longways_figures():
    dance = {"title": "Circle", "formation": "circle", "sequence": ["cast-down-and-return"]}
    with pytest.raises(DanceError, match="requires a longways or two-couple set"):
        compile_document(dance, Library())


@pytest.mark.parametrize("turns", [0.5, 1, 1.5, 2])
def test_adjacent_turns_keep_separate_tracks(turns):
    step = {"partner-two-hand-turn": {"turns": turns}}
    result = compile_document({"title": "Turns", "sequence": [step, step], "repeats": 1}, Library())
    frames = result.data["frames"]
    for frame in frames:
        for a, b in combinations(frame["poses"], 2):
            assert dist(a[:2], b[:2]) >= 70
    assert max(p[1] for f in frames for p in f["poses"][:2]) <= 45
    assert min(p[1] for f in frames for p in f["poses"][2:]) >= 115


@pytest.mark.parametrize("step", [0.25, 0.5, 1])
def test_library_grid_controls_validation_and_playback(tmp_path, step):
    path = tmp_path / "style.yaml"
    path.write_text(f"""format: dancescore-library/0.1
id: style/1
count-step: {step}
figures:
  pause: {{extends: wait}}
""")
    library = Library([path])
    validator = Draft7Validator(dance_schema(library))
    dance = {"format": "dancescore/0.1", "title": "Grid", "sequence": ["pause"]}
    assert compile_document(dance, library).data["count-step"] == step
    for duration in (0.125, 0.25, 0.5, 1):
        expected = duration % step == 0
        dance["sequence"] = [{"pause": {"counts": duration}}]
        assert validator.is_valid(dance) == expected
        if not expected:
            with pytest.raises(DanceError):
                compile_document(dance, library)
        lead = 2 + duration
        assert validator.is_valid({**dance, "sequence": [{"pause": {"lead": lead}}]}) == expected
        assert (
            validator.is_valid({**dance, "sequence": ["pause"], "calling": {"lead": lead}})
            == expected
        )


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
    result = compile_file(DANCES / "practice.dance.yaml").data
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
    document = deepcopy(load_yaml(DANCES / "a-change-of-neighbors.dance.yaml"))
    document["formation"] = "duple-minor-improper" if improper else "duple-minor-proper"
    document["couples"] = couples
    document["repeats"] = 6
    result = compile_document(document, Library()).data
    for index, groups in enumerate(result["longways-groups"]):
        assert sorted(i for group in groups for i in group) == list(range(2 * couples))
        assert len(groups[0]) == (2 if index % 2 else 4)
        assert len(groups[-1]) == (2 if (index + couples) % 2 else 4)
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
    library = Library([DANCES / "local.figures.yaml"])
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


def test_automatic_and_explicit_call_leads():
    library = Library()
    document = load_yaml(DANCES / "practice.dance.yaml")
    document["repeats"] = 1

    def leads():
        result = compile_document(document, library)
        return [c["action-start"] - c["start"] for c in result.data["cues"]]

    assert leads() == [2, 2, 3, 2]
    document["calling"] = {"lead": 2.5}
    assert compile_document(document, library).data["preroll-counts"] == 2.5
    document["calling"] = {"lead": 4}
    assert leads() == [4, 4, 4, 4]
    document["sequence"][1] = {"circle-right": {"lead": 2}}
    validator = Draft7Validator(dance_schema(library))
    validator.validate(document)
    assert leads() == [4, 2, 4, 4]
    assert compile_document(document, library).data["cycle-counts"] == 32
    document["sequence"][1]["circle-right"]["lead"] = 0
    assert not validator.is_valid(document)
    with pytest.raises(DanceError):
        compile_document(document, library)


def test_preroll_fade_and_call_timing():
    document = {
        "title": "Calls",
        "repeats": 3,
        "calling": {"fade-after": 1},
        "sequence": ["circle-left"],
    }
    result = compile_document(document, Library())
    assert len(result.data["cues"]) == 1
    assert result.data["cues"][0]["start"] == -2
    assert result.data["preroll-counts"] == 2
    assert not result.warnings
    document["calling"]["profile"] = "teaching"
    document["calling"]["lead"] = 2
    assert compile_document(document, Library()).warnings
    document["calling"]["fade-after"] = 0
    result = compile_document(document, Library())
    assert result.data["preroll-counts"] == 0
    assert not result.data["cues"]


def test_compiler_returns_data_and_the_player_page_never_changes():
    source = (DANCES / "practice.dance.yaml").read_text()
    hostile = "</script><script>window.bad=true</script>"
    answer = open_selection(
        {"practice.dance.yaml": source.replace("Back Where We Started", hostile)}
    )
    assert set(answer) == {"dance", "warnings"}
    dance = answer["dance"]
    assert dance["title"] == hostile and dance["duration-counts"] == 128
    # Facings are unwound, so a player never turns a dancer the long way round.
    for a, b in zip(dance["frames"], dance["frames"][1:]):
        assert all(abs(p[2] - q[2]) <= 180 for p, q in zip(a["poses"], b["poses"]))
    # The app's player is the same page whatever the dance.
    page = player_page()
    assert page.startswith("<!doctype html>") and hostile not in page
    # A copy that stands alone carries the dance where its text cannot end the script.
    alone = player_page(dance)
    assert "<script>window.bad=true</script>" not in alone
    assert "\\u003c/script\\u003e\\u003cscript\\u003ewindow.bad=true" in alone
    assert alone != page


def test_checked_in_schemas_match_their_libraries():
    from dancescore.library import LIBRARY_SCHEMA

    assert load_yaml(ROOT / "schemas/dance.schema.yaml") == dance_schema(Library())
    assert load_yaml(ROOT / "schemas/library.schema.yaml") == LIBRARY_SCHEMA
    assert load_yaml(ROOT / "schemas/custom.schema.yaml") == dance_schema(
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
