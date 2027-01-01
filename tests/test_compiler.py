import json
import re
from contextlib import suppress
from copy import deepcopy
from functools import cache
from itertools import accumulate, combinations, pairwise
from math import cos, dist, radians, sin
from pathlib import Path
from types import SimpleNamespace

import pytest
from jsonschema import Draft7Validator

from dancescore.checks import crowded, facing_out, problems, room
from dancescore.compiler import (
    BESIDE,
    TURN,
    ProgressionError,
    close,
    compile_document,
    compile_file,
)
from dancescore.geometry import angle_to, heading, unhurried
from dancescore.library import BUILTIN, DanceError, Library, load_yaml
from dancescore.movement import PAIRS, SHAPES, movement_frames
from dancescore.outputs import player_page
from dancescore.paths import cut_points, stubs
from dancescore.preview import open_selection
from dancescore.schema import dance_schema, library_schema, published_schema
from dancescore.suggest import Round
from dancescore.thumbnail import (
    defining_moment,
    defining_moments,
    figure_at,
    meetings,
    thumbnail,
)

ROOT = Path(__file__).resolve().parents[1]
# The tests have dances of their own, so the published library can change freely.
DANCES = Path(__file__).parent / "dances"
SCORES = {path.name.split(".")[0]: load_yaml(path) for path in sorted(DANCES.glob("*.dance.yaml"))}
# What the library says about each of its figures is what the tests hold the compiler to.
FORMATIONS = Library().formations
FIGURES = {name: figure for name, figure in Library().figures.items() if "motion" in figure}
MOVEMENTS = Library().movements


@cache
def round_in(formation):
    """A round with nothing danced in it yet."""
    return Round({"title": "Way in", "formation": formation, "sections": []}, Library())


@cache
def lead_in(name, formation=None):
    """The fewest figures that bring the dancers to where this one can begin."""
    name = name.removeprefix("any-")
    formation = formation or FIGURES[name]["formations"][0]
    way = round_in(formation)

    def after(floors, figures):
        for before, floor in floors:
            for figure in figures:
                with suppress(DanceError):
                    yield (*before, figure), way.dance(floor, figure)

    floors = [((), way.start)]
    for _ in range(3):
        if found := next(after(floors, [name]), None):
            return found[0][:-1]
        # Many figures leave the same floor, and need only be danced on from once.
        floors = {way.state(floor): (path, floor) for path, floor in after(floors, way.figures)}
        floors = list(floors.values())
    raise AssertionError(f"Nothing leads into {name} in {formation}")


def dance_figures(library, formation, sequence, couples=None):
    """Dance a few figures from a formation's starting places."""
    document = {"title": "Figures", "formation": formation, "repeats": 1, "sequence": sequence}
    try:
        compile_document(document | ({"couples": couples} if couples else {}), library)
    except ProgressionError:
        pass  # A few figures seldom make a whole round.


def sizes(formation):
    fewest = max(2, FORMATIONS[formation]["fewest"])
    return [None] if "couples" in FORMATIONS[formation] else [fewest, None, 7]


@pytest.mark.parametrize("path", sorted(DANCES.glob("*.dance.yaml")), ids=lambda path: path.name)
def test_dancers_touch_but_never_overlap_at_full_size(path):
    result = compile_file(path)
    assert not result.warnings
    assert crowded(result.data) == []


@pytest.mark.parametrize(
    "name,couples",
    [
        (name, couples)
        for name, score in SCORES.items()
        if "couples" not in FORMATIONS[score.get("formation", "two-couple-proper")]
        for couples in (2, 3, 6, 16)
        if couples >= Library().fewest(score)
    ],
)
def test_other_set_sizes_leave_the_same_room(name, couples):
    document = {**SCORES[name], "couples": couples, "repeats": 2}
    assert crowded(compile_document(document, Library()).data) == []


@pytest.mark.parametrize("name", FIGURES)
def test_library_decides_where_each_figure_is_danced(name):
    library = Library()
    for formation in FORMATIONS:
        if formation in FIGURES[name]["formations"]:
            for couples in sizes(formation):
                if (couples or 4) < FIGURES[name].get("fewest", 1):
                    with pytest.raises(DanceError, match=f"{name}: Takes at least"):
                        dance_figures(library, formation, [name], couples)
                else:
                    dance_figures(library, formation, [*lead_in(name, formation), name], couples)
        else:
            with pytest.raises(DanceError, match=f"{name}: Not danced in {formation}"):
                dance_figures(library, formation, [name])


def test_a_figure_follows_any_that_leaves_the_dancers_where_it_begins():
    led = {name: lead_in(name) for name in FIGURES}
    assert any(led.values())
    for name, before in led.items():
        # Without them, the places the dancers stand in refuse it.
        if before:
            with pytest.raises(DanceError, match=name):
                dance_figures(Library(), FIGURES[name]["formations"][0], [name])


@pytest.mark.parametrize("name", FIGURES)
def test_a_figure_faces_its_dancers_the_same_way_however_they_arrive(name):
    """One who only stands or turns in place keeps the way they faced. One who goes somewhere has
    a way to face as they do, which is the figure's to say and not that of whatever came before.
    Where the way they face is part of where a figure begins, as in a wave, it is refused."""
    library = Library()
    for formation in FIGURES[name]["formations"]:
        way = Round({"title": "Facing", "formation": formation, "sections": []}, library)
        floor = way.start
        for before in lead_in(name, formation):
            floor = way.dance(floor, before)
        _, definition, params, *_ = next(iter(library.expand([name], way.couples, floor.at)))
        movement = library.movements[definition["motion"]]

        def dance(turn, movement=movement, params=params, floor=floor, way=way):
            poses = [[x, y, (facing + turn) % 360] for x, y, facing in floor.poses]
            return movement_frames(movement, params, poses, way.dancers, floor.groups)

        straight = dance(0)
        try:
            turned = dance(90)
        except DanceError:
            continue
        for i, (*home, _) in enumerate(floor.poses):
            if max(dist(home, frame["poses"][i][:2]) for frame in straight) < 48:
                continue
            for one, other in zip(straight, turned):
                # They have had time to turn to it by now.
                if one["count"] >= 0.75 * params["counts"]:
                    off = abs((one["poses"][i][2] - other["poses"][i][2] + 180) % 360 - 180)
                    assert off < 5, f"{formation}: dancer {i} at count {one['count']}"


def test_partners_can_change_more_than_once_in_a_round():
    """A move is danced with whoever the dancers have come to stand beside."""
    turn = "partner-two-hand-turn"
    for formation, change in [
        ("double-circle", ["trade-sides", "turn-under"]),
        ("circle", ["toss"]),
        ("circle", ["chain-and-turn"]),
    ]:
        document = {"title": "Try", "formation": formation, "couples": 6, "repeats": 2}
        document["sequence"] = [turn, *change, turn, *change, turn]
        data = compile_document(document, Library()).data
        partners = []
        for event in data["events"]:
            if event["figure"] == turn:
                middle = event["start"] + event["counts"] / 2
                hands = next(f["hands"] for f in data["frames"] if f["count"] >= middle)
                partners.append(next(b if a == 0 else a for a, b, *_ in hands if 0 in (a, b)))
        first, second, third, again, *_ = partners
        assert len({first, second, third}) == 3
        # The next round goes on from there.
        assert again == third
        for frame in data["frames"]:
            assert all(dist(a[:2], b[:2]) >= 44 for a, b in combinations(frame["poses"], 2))


def test_the_end_of_a_round_says_what_is_wrong_with_it():
    def ending(formation, *sequence):
        document = {"title": "Try", "formation": formation, "couples": 6}
        with pytest.raises(ProgressionError) as caught:
            compile_document({**document, "sequence": list(sequence)}, Library())
        return str(caught.value)

    assert "on the right" in ending("double-circle", "trade-sides")
    assert "each other's places" in ending("duple-minor-improper", "circle-left")
    assert "side they began on" in ending("duple-minor-improper", "half-circle-left")


def having(library, name):
    """The formations with every set a figure can be danced in."""
    formed = library.sets_formed(library.figures[name]) - {"group"}
    return [each for each in FORMATIONS if formed <= set(library.formations[each]["sets"])]


def test_a_figure_claimed_for_the_wrong_formation_is_refused_not_broken(tmp_path):
    path = tmp_path / "anywhere.yaml"
    known = Library()
    anywhere = {
        f"any-{name}": {"extends": name, "formations": having(known, name)} for name in FIGURES
    }
    path.write_text(
        json.dumps({"format": "dancescore-library/0.1", "id": "anywhere/1", "figures": anywhere})
    )
    library = Library([path])
    for name in anywhere:
        for formation in library.danced_in(name):
            before = [f"any-{step}" for step in lead_in(name)]
            if any(formation not in library.danced_in(step) for step in before):
                continue
            # Only the places the dancers stand in can rule a figure out here.
            with suppress(DanceError):
                dance_figures(library, formation, [*before, name])


def test_the_schema_and_the_compiler_agree_on_where_a_figure_can_be_danced():
    library = Library()
    schema = Draft7Validator(library_schema(library))
    for name in FIGURES:
        fits = having(library, name)
        assert set(library.figures[name]["formations"]) <= set(fits)
        for formation in FORMATIONS:
            alias = {"extends": name, "formations": [formation]}
            written = {"format": "dancescore-library/0.1", "id": "own/1", "figures": {"a": alias}}
            assert schema.is_valid(written) == (formation in fits), (name, formation)


RIGHT = {
    "defaults": {"with": "right-partner"},
    "parameters": {"with": {"enum": ["right-partner"]}},
}


@pytest.mark.parametrize(
    "figure",
    [
        # In the formations it lists, in those it takes from its parent, by the pair it takes from
        # its parent, and as a figure of its own.
        {"extends": "partner-two-hand-turn", "formations": ["circle"], **RIGHT},
        {"extends": "partner-swing", **RIGHT},
        {"extends": "turn-on-the-right", "formations": ["circle"], "defaults": {"counts": 4}},
        {
            "motion": "swing",
            "formations": ["circle", "threes-facing-threes"],
            "call": "Swing",
            "teaching": "Swing.",
            "parameters": RIGHT["parameters"],
            "defaults": {"counts": 8, **RIGHT["defaults"]},
        },
    ],
)
def test_a_pair_a_formation_does_not_have_is_found_in_the_editor_and_on_loading(figure):
    library = {"format": "dancescore-library/0.1", "id": "own/1", "figures": {"a": figure}}
    assert not Draft7Validator(library_schema(Library())).is_valid(library)
    with pytest.raises(DanceError, match="a: there is no right-partner in"):
        Library(["own.yaml"], loader=lambda _: library)


@pytest.mark.parametrize("formation", FORMATIONS)
def test_a_formation_has_just_the_sets_its_dancers_can_form(formation):
    """Tried from its own starting places, but for lines across, which are come to on the way."""
    part = Round({"title": "Try", "formation": formation, "sections": []}, Library())
    said = set(part.shape["sets"]) - {"line-of-four", "lines-across"}

    def forms(name):
        poses, groups, _ = part.start
        everyone = [i for group in groups for i in group]
        movement = next(iter(part.library.movements.values()))
        scene = SimpleNamespace(
            initial=poses,
            groups=groups,
            dancers=part.dancers,
            everyone=everyone,
            constants=movement.constants,
        )
        try:
            shapes = (
                SHAPES["pairs"](scene, {"of": name}) if name in PAIRS else SHAPES[name](scene, {})
            )
        except (DanceError, ValueError, IndexError, KeyError):
            return False
        return bool(shapes)

    assert {name for name in PAIRS if forms(name)} == said & set(PAIRS)
    assert all(forms(name) for name in said if name not in ("rows", "square"))


@pytest.mark.parametrize("name", Library().figures)
def test_every_figure_leaves_dancers_room_wherever_it_is_danced(name):
    library = Library()
    for formation in library.danced_in(name):
        before = lead_in(name, formation) if name in FIGURES else []
        document = {"title": "Room", "formation": formation, "sequence": [*before, name]}
        data = compile_document(document, library, draft=True).data
        for problem in crowded(data):
            assert float(problem.split()[-1]) >= 1.9, f"{formation}: {problem}"


def test_ones_come_up_between_the_twos_and_cast_off_below_them():
    """From a set or from a diamond, they come into one line of four and trade places with the
    twos. In the cast off, each pair turns out as one."""
    ways = {
        "two-couple-improper": [{"ones-down-the-center": {"who": "top"}}],
        "two-couple-proper": [
            "into-a-diamond",
            *["petronella-turn"] * 3,
            "diamond-down-the-center",
        ],
    }
    for formation, sequence in ways.items():
        document = {"title": "Cast", "formation": formation, "repeats": 1}
        document["sequence"] = [*sequence, "hand-cast-off"]
        data = compile_document(document, Library(), draft=True).data
        start, end = data["frames"][0]["poses"], data["frames"][-1]["poses"]
        # Each keeps to their own side, with the ones a place down and the twos a place up.
        for i, (before, after) in enumerate(zip(start, end)):
            assert close(after, [before[0], before[1] + (160 if i < 2 else -160)])
        casting = [f for f in data["frames"] if f["count"] >= data["events"][-1]["start"]]
        first = casting[0]["poses"]
        assert len({round(y) for _, y, _ in first}) == 1
        for frame in casting[:-1]:
            poses = sorted(range(4), key=lambda i: first[i][0])
            for a, b in (poses[:2], poses[2:]):
                assert (frame["poses"][a][2] - frame["poses"][b][2]) % 360 == pytest.approx(0)


@pytest.mark.parametrize("couples", [2, 6, 16])
def test_those_who_dance_inside_the_ring_come_back_to_place(couples):
    for who, other in (("men", "women"), ("women", "men")):
        inside = [f"{who}-circle-inside"]
        meeting = [f"{x}-meet-and-clap" for x in (who, other, who)]
        for sequence in (inside, [*meeting, f"{who}-turn-single-to-place"]):
            document = {"title": "Inside", "formation": "circle", "couples": couples}
            data = compile_document({**document, "sequence": sequence}, Library()).data
            start, end = data["frames"][0]["poses"], data["frames"][-1]["poses"]
            assert all(close(a, b) for a, b in zip(start, end))
    # Nobody turns back to the ring who has not gone in.
    with pytest.raises(DanceError, match="must have gone in"):
        dance_figures(Library(), "circle", ["men-turn-single-to-place"])


def test_a_right_and_left_through_trades_sides_with_the_lady_still_on_the_right():
    document = {"title": "Through", "sequence": ["right-and-left-through"]}
    document["formation"] = "two-couple-improper"
    frames = compile_document(document, Library(), draft=True).data["frames"]
    start, end = frames[0]["poses"], frames[-1]["poses"]
    # Each stands where the one diagonally across did, and faces back in.
    assert all(close(end[i], start[(i + 2) % 4]) for i in range(4))
    assert all(pose[2] == (90 if pose[0] < 0 else 270) for pose in end)


@pytest.mark.parametrize("first", ["women", "men"])
def test_a_hey_for_four_brings_everyone_home_and_half_of_one_across(first):
    def dance(name):
        document = {"title": "Hey", "formation": "two-couple-improper"}
        document["sequence"] = [{name: {"first": first}}]
        return compile_document(document, Library(), draft=True).data

    whole, half = dance("hey-for-four"), dance("half-hey-for-four")
    home = whole["frames"][0]["poses"]
    assert all(close(a, b) for a, b in zip(whole["frames"][-1]["poses"], home))
    centre = [sum(pose[axis] for pose in home) / 4 for axis in (0, 1)]
    for start, end in zip(home, half["frames"][-1]["poses"]):
        assert close(end, [2 * centre[0] - start[0], 2 * centre[1] - start[1]])
    # Those named start by passing each other in the middle, two counts in.
    passing = next(frame["poses"] for frame in whole["frames"] if frame["count"] == 2)
    middle = {i for i, pose in enumerate(passing) if abs(pose[0] - centre[0]) < 20}
    assert {whole["dancers"][i]["role"] for i in middle} == {first} and len(middle) == 2


def test_a_petronella_turn_moves_everyone_one_place_to_the_right():
    document = {"title": "Spin", "formation": "two-couple-improper"}
    document["sequence"] = ["petronella-turn"] * 4
    frames = compile_document(document, Library()).data["frames"]
    places = [pose[:2] for pose in frames[0]["poses"]]
    once = next(frame for frame in frames if frame["count"] == 4)["poses"]
    # Facing in from the top left, the dancer on the right hand stands below.
    moved = [places.index([round(v) for v in pose[:2]]) for pose in once]
    assert sorted(moved) == [0, 1, 2, 3] and moved[0] in (1, 2)
    assert all(close(a, b) for a, b in zip(frames[0]["poses"], frames[-1]["poses"]))


def test_a_three_couple_set_changes_order_as_each_couple_leads():
    data = compile_file(DANCES / "three-couple-poussettes.dance.yaml").data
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


def test_places_follow_progression_and_waiting():
    data = compile_file(DANCES / "orchard-lane.dance.yaml").data
    # The second couple becomes neutral while out, then rejoins in first position.
    assert [row[2] for row in data["places"][:3]] == [1, -1, 0]
    data = compile_file(DANCES / "three-couple-poussettes.dance.yaml").data
    assert [row[0] for row in data["places"][:3]] == [0, 2, 1]


@pytest.mark.parametrize("couples", [3, 4, 6, 7, 16])
def test_triple_minor_couples_all_come_to_dance_at_every_place(couples):
    """The ones go down a place a round, with the two couples below or at the foot with one. Each
    who starts from the top is a one all the way down, and so everyone comes to be."""
    document = {"title": "Threes", "formation": "triple-minor-proper", "couples": couples}
    document |= {"repeats": 3 * couples + 3, "sequence": [{"cast-and-lead": {"counts": 8}}]}
    data = compile_document(document, Library()).data
    for groups, places in zip(data["longways-groups"], data["places"]):
        assert {len(group) for group in groups} <= {2, 4, 6}
        for group in groups:
            numbers = [places[i] for i in group]
            assert numbers == ([-1, -1] if len(group) == 2 else [0, 0, 1, 1, 2, 2][: len(group)])
    started = {
        d["couple"]
        for places in data["places"]
        for d in data["dancers"]
        if places[d["couple"] * 2] == 0
    }
    assert started == set(range(couples))


@pytest.mark.parametrize("formation", ["duple-minor-proper", "duple-minor-improper"])
def test_contra_corners_reach_into_the_next_set_and_bring_the_ones_home(formation):
    document = {"title": "Corners", "formation": formation, "couples": 6, "repeats": 1}
    document["sequence"] = ["cast-and-lead", "contra-corners"]
    data = compile_document(document, Library()).data
    figure = [f for f in data["frames"] if f["count"] >= data["events"][1]["start"]]
    assert all(close(a, b) for a, b in zip(figure[0]["poses"], figure[-1]["poses"]))
    turned = {}
    for frame in figure:
        for i, j, mine, _ in frame["hands"]:
            turned.setdefault(i, {}).setdefault(j, mine)
    # Each of the ones gives a right hand to their partner and a left to both their corners, and
    # those with a corner beyond the end of the line do without.
    ones = [i for group in data["longways-groups"][0] for i in group[:2]]
    given = [sorted(turned.get(i, {}).values()) for i in ones]
    lefts = [hands.count("left") for hands in given]
    assert set(lefts) == {1, 2}
    assert lefts.count(1) == 2


def test_a_round_for_four_changes_places_until_partners_meet_again():
    document = {"title": "Round", "formation": "round-for-four", "repeats": 1}
    change = ["beside-side-left-and-change", "corner-side-left-and-change"]
    data = compile_document(document | {"sequence": change}, Library(), draft=True).data
    start, half = data["frames"][0]["poses"], data["frames"][-1]["poses"]
    # Each has gone on a quarter of the way, the men one way round and the women the other.
    for i, d in enumerate(data["dancers"]):
        x, y = start[i][:2]
        assert close(half[i], [y, -x] if d["role"] == "men" else [-y, x])
    data = compile_document(document | {"sequence": change * 4}, Library()).data
    assert all(close(a, b) for a, b in zip(data["frames"][0]["poses"], data["frames"][-1]["poses"]))


@pytest.mark.parametrize("name", ["promenade-mixer", "circle-exchange"])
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
    if name == "circle-exchange":
        # Without the exchange everyone keeps the same partner, which is a round too.
        assert len({str(p) for p in compile_document(doc, Library()).data["mixer-pairs"]}) == 1
    else:
        with pytest.raises(ProgressionError, match="on the right of their partners"):
            compile_document(doc, Library())


def test_doubles_changes_corner_turns_and_claps():
    doubles = compile_file(DANCES / "doubles-and-changes.dance.yaml").data
    frames = {f["count"]: f for f in doubles["frames"]}
    home = [p[:2] for p in frames[0]["poses"][:4]]
    for count in [16, 36, 40]:
        assert [p[:2] for p in frames[count]["poses"][:4]] == home[::-1]
    for count in [32, 44, 48]:
        assert [p[:2] for p in frames[count]["poses"][:4]] == home
    assert [p[:2] for p in frames[64]["poses"][:4]] == home[2:] + home[:2]
    corners = compile_file(DANCES / "corner-turns.dance.yaml").data
    assert corners["cycle-counts"] == 48
    for count, diagonal in [(3, [0, 3]), (15, [1, 2])]:
        frame = next(f for f in corners["frames"] if f["count"] == count)
        assert frame["hands"][0][:2] == diagonal
    claps = compile_file(DANCES / "claps-and-turns.dance.yaml").data
    assert [
        e["start"] for e in claps["events"] if e["figure"] == "clap-four" and e["round"] == 1
    ] == [48, 72]


def test_casts_and_crossings_first_round():
    data = compile_file(DANCES / "casts-and-crossings.dance.yaml").data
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


def test_hooked_elbows_turn_partners_side_by_side():
    for name, figure in FIGURES.items():
        hold, _, elbows = str(figure["defaults"].get("hands", "")).partition("-")
        if not elbows or figure["defaults"]["with"] != "partner":
            continue
        counts = figure["defaults"]["counts"]
        document = {"title": "Elbows", "repeats": 1, "sequence": [name]}
        frames = compile_document(document, Library()).data["frames"]
        (ax, ay, a), (bx, by, b) = next(f for f in frames if f["count"] == counts / 2)["poses"][:2]
        # Shoulders touch, the two face opposite ways, and the hooked elbow is the near one.
        assert dist((ax, ay), (bx, by)) == pytest.approx(76, abs=0.01)
        assert (a - b) % 360 == pytest.approx(180, abs=1)
        right = (bx - ax) * cos(radians(a)) + (by - ay) * sin(radians(a))
        assert right == pytest.approx(76 if hold == "right" else -76, abs=0.5)
        # They face each other again as they finish.
        assert [pose[2] for pose in frames[-1]["poses"][:2]] == [90, 270]


def danced(name, times=1):
    """A figure's frames, in the first of its formations where it makes a round by itself, or
    where dancing it `times` over does. The frames are those of the first time through."""
    for formation in FIGURES[name]["formations"]:
        document = {"title": "Figure", "formation": formation, "repeats": 1}
        with suppress(ProgressionError):
            data = compile_document(document | {"sequence": [name] * times}, Library()).data
            return [f for f in data["frames"] if f["count"] <= data["events"][0]["counts"]]


def turns(frames, i, way=1):
    """How far a dancer has turned to the right by each frame, or to the left with way -1."""
    return list(
        accumulate(
            way * ((b["poses"][i][2] - a["poses"][i][2] + 180) % 360 - 180)
            for a, b in pairwise(frames)
        )
    )


def test_a_cast_turns_out_the_long_way():
    """To cast down, a dancer first turns up and out, away from their partner."""
    for name, figure in FIGURES.items():
        if figure["motion"] != "cast":
            continue
        direction = 1 if figure["defaults"]["direction"] == "down" else -1
        frames = danced(name)
        early = frames[: len(frames) // 3]
        # Whoever goes round the outside is casting; a couple stepping back stays within 120.
        casters = [
            i
            for i, (x, *_) in enumerate(frames[0]["poses"])
            if any(abs(frame["poses"][i][0]) > 130 for frame in frames)
        ]
        assert casters
        for i in casters:
            x, y, _ = frames[0]["poses"][i]
            way = direction if x > 0 else -direction
            turned = turns(early, i, way)
            # Never the short way, across the set: round past facing out to go along the set.
            assert min(turned) > -1 and turned[-1] > 180
            # Facing the band to cast down, or the foot to cast up, they have stepped that way.
            facing_away = next(n for n, turn in enumerate(turned) if turn >= 90)
            assert direction * (early[facing_away + 1]["poses"][i][1] - y) < -5


@pytest.mark.parametrize("path", sorted(DANCES.glob("*.dance.yaml")), ids=lambda path: path.name)
def test_a_couple_waiting_out_does_not_stand_facing_out_of_the_set(path):
    assert facing_out(compile_file(path).data) == []


def test_the_checks_a_published_dance_must_pass_catch_what_they_are_for():
    data = compile_file(DANCES / "practice.dance.yaml").data
    assert crowded(data) == []
    # Two dancers put in the same place overlap, and the check says who and when.
    frame = data["frames"][len(data["frames"]) // 2]
    frame["poses"][1] = list(frame["poses"][0])
    (problem,) = crowded(data)
    assert f"dancers 1 and 2 overlap at count {frame['count']:g}" in problem
    # A whole dance is checked from its file, at its own size and at others.
    assert problems(DANCES / "orchard-lane.dance.yaml") == []


def test_corners_who_cross_turn_toward_each_other():
    """After passing by the right shoulder, each turns right to face back across."""
    for name, figure in FIGURES.items():
        if figure["motion"] != "corner-cross":
            continue
        frames = danced(name, times=2)  # there and back again makes a round
        first, last = frames[0]["poses"], frames[-1]["poses"]
        crossers = [i for i, (a, b) in enumerate(zip(first, last)) if dist(a[:2], b[:2]) > 100]
        assert crossers
        for i in crossers:
            # They walk straight across, then make the half turn to the right as they arrive.
            turned = turns(frames[len(frames) // 2 :], i)
            assert min(turned) == 0 and turned[-1] == pytest.approx(180)


@pytest.mark.parametrize("path", sorted(DANCES.glob("*.dance.yaml")), ids=lambda path: path.name)
def test_a_dance_is_pictured_at_the_figure_that_brings_most_dancers_together(path):
    data = compile_file(path).data
    count = defining_moment(data)
    chosen = figure_at(data, count)
    form = [event for event in data["events"] if event["round"] == 1]
    assert chosen in form and chosen["start"] < count < chosen["start"] + chosen["counts"]
    assert len(meetings(data, chosen)) == max(len(meetings(data, event)) for event in form)
    # The picture shows one minor set of a longways dance, and everyone otherwise.
    shown = len(data["longways-groups"][0][0] if data["longways-groups"] else data["dancers"])
    picture = thumbnail(data, count)
    assert picture.count("<circle") == shown
    # Each hold is an arm of its own from the shoulder of the hand given, so two hands held
    # show as two arms.
    arms = re.findall(r"<line [^>]*>", picture)
    assert len(arms) == len(set(arms))
    # The floor is drawn whichever way round fills a 4:3 frame better.
    width, height = map(int, picture.split('"')[1].split()[2:])
    assert min(4 / width, 3 / height) >= min(4 / height, 3 / width)


def test_a_figure_everyone_dances_alike_brings_nobody_together():
    """Walking round a ring or along the lines is no meeting; changing partners is."""
    for path in sorted(DANCES.glob("*.dance.yaml")):
        data = compile_file(path).data
        for event in data["events"]:
            if event["figure"] in ("toss", "turn-under", "chain-and-turn"):
                assert meetings(data, event)
            if FIGURES.get(event["figure"], {}).get("motion") == "wait":
                assert not meetings(data, event)


def test_pictures_of_a_collection_avoid_showing_the_same_movement_twice():
    dances = {path.name: compile_file(path).data for path in sorted(DANCES.glob("*.dance.yaml"))}

    def kind(figure):
        return FIGURES.get(figure, {}).get("motion", figure)

    together = [
        kind(figure_at(dances[name], count)["figure"])
        for name, count in defining_moments(dances, kind).items()
    ]
    alone = [kind(figure_at(data, defining_moment(data))["figure"]) for data in dances.values()]
    assert len(set(together)) > len(set(alone))


def test_a_chain_ends_with_each_man_wheeling_beside_the_woman_he_turns():
    """In the courtesy turn the two stand side by side and face the same way."""
    for name, figure in FIGURES.items():
        if figure["motion"] != "chain":
            continue
        document = {"title": "Chain", "formation": figure["formations"][0], "sequence": [name]}
        frames = compile_document(document, Library(), draft=True).data["frames"]
        for frame in frames[len(frames) * 5 // 8 : len(frames) * 7 // 8]:
            hands = [(i, j) for i, j, *_ in frame["hands"]]
            assert len(hands) == len(frame["poses"]) // 2
            for i, j in hands:
                man, woman = frame["poses"][i], frame["poses"][j]
                assert man[2] == pytest.approx(woman[2])
                assert (angle_to(man, woman) - man[2]) % 180 == pytest.approx(90, abs=1)


def test_each_move_lists_the_dancers_who_dance_it():
    events = compile_document(SCORES["casts-and-crossings"] | {"couples": 2}, Library()).data[
        "events"
    ]
    cast, back, *_ = events
    # The ones cast while the twos step aside for them, and then the other way about.
    assert (cast["figure"], cast["dancing"]) == ("cast-down-and-return", [0, 1])
    assert (back["figure"], back["dancing"]) == ("cast-up-and-return", [2, 3])
    # Setting hardly moves a dancer, and still counts as dancing.
    threes = compile_document(SCORES["lines-of-three"], Library()).data
    setting = next(e for e in threes["events"] if e["figure"] == "set-on-the-right")
    assert len(setting["dancing"]) == 8


def test_lines_of_three_pass_on_and_wait_a_round_at_each_end():
    data = compile_document(SCORES["lines-of-three"], Library()).data
    first, last = data["frames"][0]["poses"], data["frames"][-1]["poses"]
    # Four lines down the room: after four rounds each stands where its opposite began.
    assert [d["role"] for d in data["dancers"][:3]] == ["men", "women", "women"]
    assert all(close(a, b) for a, b in zip(last[:3], first[9:]))
    # Having waited the last round out at the foot, the line has turned about to face up.
    assert last[0][2] % 360 == first[9][2] == 0
    assert [sorted(set(places)) for places in data["places"]] == [[0, 1], [-1, 0, 1]] * 2
    # In a reel the middle dancer first passes the partner on the right, who heads in to meet them.
    reel = next(e for e in data["events"] if e["figure"] == "reel-of-three")
    early = next(f for f in data["frames"] if f["count"] >= reel["start"] + 2)["poses"]
    assert early[0][0] < first[0][0] - 20 and early[1][0] > first[1][0] + 20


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


def test_dancing_is_counted_in_whole_counts_and_calls_are_timed_to_a_quarter():
    library = Library()
    validator = Draft7Validator(dance_schema(library))
    dance = {"format": "dancescore/0.1", "title": "Grid", "sequence": ["wait"]}
    for duration in (0.25, 0.5, 1, 1.5, 2):
        whole = duration % 1 == 0
        dance["sequence"] = [{"wait": {"counts": duration}}]
        assert validator.is_valid(dance) == whole
        if not whole:
            with pytest.raises(DanceError):
                compile_document(dance, library)
    for lead in (2, 2.25, 2.5):
        assert validator.is_valid({**dance, "sequence": [{"circle-left": {"lead": lead}}]})
    assert not validator.is_valid({**dance, "sequence": [{"circle-left": {"lead": 2.1}}]})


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
        assert all(-220 < p[0] < 220 and -110 < p[1] < couples * 160 for p in frame["poses"])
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
    with pytest.raises(DanceError, match="must finish in each other's places"):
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
    document = {
        "title": "Bad",
        "sequence": [{"star-right": {}}, "star-right-three-quarters", "three-changes"],
    }
    with pytest.raises(DanceError, match="partners are not across"):
        compile_document(document, Library())


def test_aliases_and_macros_are_loaded_into_editor_schema():
    library = Library([DANCES / "local.figures.yaml"])
    expanded = list(library.expand(["circle-there-and-back", "left-first-three-changes"], 2))
    assert [e[0] for e in expanded] == ["circle-left", "circle-right", "left-first-three-changes"]
    assert expanded[-1][2]["hands"] == "none"
    assert expanded[-1][2]["first-pass"] == "left"
    assert Draft7Validator(dance_schema(library)).is_valid(
        {"format": "dancescore/0.1", "title": "Test", "sequence": ["left-first-three-changes"]}
    )


def test_a_sequence_with_a_call_is_called_once_for_all_its_figures(tmp_path):
    path = tmp_path / "called.figures.yaml"
    path.write_text(
        "format: dancescore-library/0.1\nid: called/1\nfigures:\n"
        "  round-and-back:\n    call: Circle both ways\n    teaching: Circle left, then right.\n"
        "    sequence:\n      - circle-left\n      - circle-right\n"
        "  twice-round:\n    sequence:\n      - round-and-back\n      - circle-left\n"
    )
    library = Library([path])

    def compiled(step, **calling):
        document = {"title": "Called", "repeats": 1, "sequence": [step], "calling": calling}
        Draft7Validator(dance_schema(library)).validate({"format": "dancescore/0.1", **document})
        return compile_document(document, library).data

    dance = compiled("twice-round")
    # Each figure is a move of its own, under its own name.
    assert [event["call"] for event in dance["events"]] == [
        "Circle left",
        "Circle right",
        "Circle left",
    ]
    # The sequence's call is said before its first figure, and nothing before the others in
    # it. A figure outside it is called as usual.
    assert [(cue["action-start"], cue["text"]) for cue in dance["cues"]] == [
        (0, "Circle both ways"),
        (16, "Circle left"),
    ]
    assert compiled("twice-round", profile="teaching")["cues"][0]["text"] == (
        "Circle left, then right."
    )
    # The one call can be timed like any other.
    cue = compiled({"round-and-back": {"lead": 4}})["cues"][0]
    assert cue["action-start"] - cue["start"] == 4
    with pytest.raises(DanceError, match="accept no parameters but lead"):
        compile_document({"title": "Bad", "sequence": [{"round-and-back": {"counts": 8}}]}, library)
    with pytest.raises(DanceError, match="accept no parameters$"):
        compile_document({"title": "Bad", "sequence": [{"twice-round": {"lead": 4}}]}, library)


def test_a_sequence_shown_whole_marks_who_dances_on_and_until_when(tmp_path):
    path = tmp_path / "whole.figures.yaml"
    path.write_text(
        "format: dancescore-library/0.1\nid: whole/1\nfigures:\n"
        "  round-and-back:\n    paths: whole\n"
        "    sequence:\n      - circle-left\n      - circle-right\n      - circle-left\n"
    )
    library = Library([path])
    document = {"title": "Whole", "repeats": 1, "sequence": ["round-and-back", "circle-right"]}
    events = compile_document(document, library).data["events"]
    # Every figure but the last says its dancers carry on to the end of the sequence. The
    # last one, and a figure outside the sequence, say nothing.
    assert [event.get("onward") for event in events] == [
        [{"dancers": events[0]["dancing"], "until": 24}],
        [{"dancers": events[1]["dancing"], "until": 24}],
        None,
        None,
    ]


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
        (
            "a: {motion: wait, defaults: {counts: 4}, call: Wait, teaching: Wait}",
            "missing formations",
        ),
        ("a: {extends: wait, formations: [ballroom]}", "unknown formation ballroom"),
        ("a: {sequence: [wait], formations: [circle]}", "take their rules from their figures"),
        ("a: {sequence: [wait], call: Wait}", "give both call and teaching, or neither"),
        ("a: {sequence: [wait], call: '{counts}', teaching: Wait}", "no parameters to name"),
        ("a: {extends: wait, paths: whole}", "only a sequence shows its paths whole"),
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

    assert leads() == [2, 2, 3, 3]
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
    warnings = compile_document(document, Library()).warnings
    # What is so in every round is said once.
    assert warnings and len(set(warnings)) == len(warnings)
    assert not any("Round" in warning for warning in warnings)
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

    assert load_yaml(ROOT / "schemas/dance.schema.yaml") == published_schema(Library())
    assert load_yaml(ROOT / "schemas/library.schema.yaml") == library_schema(Library())
    assert load_yaml(ROOT / "schemas/custom.schema.yaml") == published_schema(
        Library([ROOT / "docs/custom-library/local.figures.yaml"])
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


MOVEMENT = """format: dancescore-library/0.1
id: test/1
figures:
  step-in:
    motion: step-in
    formations:
      - two-couple-proper
    defaults:
      counts: 4
      reach: 20
    call: Step in
    teaching: Step in and back.
movements:
  step-in:
    parameters:
      reach:
        type: number
    set: pairs
    dancers:
      - who: dancing
        at: {at}
        facing: angle_to(home, partner)
    hands:
      - with: partner
        give: both
"""
STEP_IN = "home + (partner - home) * (reach / length(partner - home) * sin(pi * u))"


def test_a_library_describes_its_own_movements(tmp_path):
    p = tmp_path / "own.yaml"
    p.write_text(MOVEMENT.format(at=STEP_IN))
    dance = {"title": "Own", "sequence": ["step-in"], "repeats": 1}
    data = compile_document(dance, Library([p])).data
    middle = next(frame for frame in data["frames"] if frame["count"] == 2)
    # Each of the four dancers is the figure's reach nearer their partner, holding both hands.
    assert [pose[0] for pose in middle["poses"]] == [-60, 60, -60, 60]
    assert len(middle["hands"]) == 4
    assert data["events"][0]["dancing"] == [0, 1, 2, 3]


@pytest.mark.parametrize(
    "at, message",
    [
        ("home.real", "Attribute is not allowed"),
        ("sum(v for v in home)", "GeneratorExp is not allowed"),
        ("__import__('os')", "cannot begin with an underscore"),
        ("home +", "in formula"),
        ("open('notes')", "name 'open' is not defined"),
        ("nobody", "name 'nobody' is not defined"),
        # A power that would grow without end overflows at once, and a formula has a length.
        ("home * 9 ** 9 ** 9", "OverflowError"),
        ("home" + " + 0 * u" * 300, "at most 2000 characters"),
    ],
)
def test_a_formula_is_arithmetic_and_nothing_else(tmp_path, at, message):
    p = tmp_path / "own.yaml"
    p.write_text(MOVEMENT.format(at=at))
    with pytest.raises(DanceError, match=message):
        compile_document({"title": "Own", "sequence": ["step-in"], "repeats": 1}, Library([p]))


def test_a_figure_names_a_movement_some_library_describes(tmp_path):
    p = tmp_path / "own.yaml"
    p.write_text(MOVEMENT.format(at=STEP_IN).replace("motion: step-in", "motion: leap"))
    with pytest.raises(DanceError, match="unknown movement leap"):
        Library([p])


FORMATION = """format: dancescore-library/0.1
id: test/1
formations:
  facing-couples:
    description: Two couples, each side by side facing the other.
    group: Set dances
    couples: 2
    sets:
      - ring
    start:
      at: (-80 if (member == 0) == (unit == 0) else 80, 160 * unit)
      facing: 180 if unit == 0 else 0
    ends:
      - that: dist(here, began) < 0.01
        else: Back to where you were
figures:
  round-and-back:
    extends: circle-left
    formations:
      - facing-couples
"""


def test_a_library_describes_its_own_formations(tmp_path):
    p = tmp_path / "own.yaml"
    p.write_text(FORMATION)
    library = Library([p])
    dance = {
        "title": "Own",
        "formation": "facing-couples",
        "sequence": ["round-and-back", {"round-and-back": {"turns": 2}}],
    }
    data = compile_document(dance, library).data
    assert data["frames"][0]["poses"] == [[-80, 0, 180], [80, 0, 180], [80, 160, 0], [-80, 160, 0]]
    assert data["listing"]["group"] == "Set dances"
    assert "facing-couples" in dance_schema(library)["properties"]["formation"]["enum"]
    with pytest.raises(DanceError, match="facing-couples requires couples: 2"):
        compile_document({**dance, "couples": 3}, library)


@pytest.mark.parametrize("formation", FORMATIONS)
def test_every_formation_stands_its_dancers_apart_and_lists_them(formation):
    library = Library()
    for couples in sizes(formation):
        units = couples or FORMATIONS[formation].get("couples", 4)
        dancers, poses = library.start(formation, units)
        assert len(dancers) == len(poses) == units * len(FORMATIONS[formation]["unit"])
        assert len({dancer["id"] for dancer in dancers}) == len(dancers)
        roles = [dancer["role"] for dancer in dancers]
        assert all(
            room(a, b, (roles[i], roles[j])) >= 2
            for (i, a), (j, b) in combinations(enumerate(poses), 2)
            if dist(a[:2], b[:2]) < 90
        )
        listing = library.listing(formation, units)
        assert listing["group"] and len(listing["plan"]) <= 3 * len(FORMATIONS[formation]["unit"])


def sized_dance(couples, **parts):
    document = {"format": "dancescore/0.1", "title": "Sized", "formation": "circle"}
    return compile_document({**document, "couples": couples, **parts}, Library())


@pytest.mark.parametrize("couples", [2, 3, 7])
def test_counts_and_repeats_follow_the_number_of_couples(couples):
    sequence = [{"wait": {"counts": {"per-couple": 4, "plus": -1}}}, "wait"]
    dance = sized_dance(couples, repeats="couples", sequence=sequence).data
    assert dance["cycle-counts"] == 4 * couples + 3
    assert {event["round"] for event in dance["events"]} == set(range(1, couples + 1))


@pytest.mark.parametrize("couples, waits", [(3, 2), (4, 1), (5, 2), (8, 1)])
def test_a_wait_fills_what_the_round_has_left_of_a_phrase(couples, waits):
    # Counted from the start of the round, not of the section, and nothing where it is full.
    sections = [
        {"label": "A", "sequence": [{"wait": {"counts": {"per-couple": 3}}}]},
        {"label": "B", "sequence": [{"wait": {"counts": {"fill": 4}}}, "partner-two-hand-turn"]},
    ]
    dance = sized_dance(couples, repeats=1, sections=sections).data
    assert len(dance["events"]) == waits + 1
    assert dance["cycle-counts"] == -(-3 * couples // 4) * 4 + 8


def test_only_a_movement_that_says_so_fills_a_phrase():
    library = Library()
    fill = {"fill": 16}
    for name, figure in library.figures.items():
        if "motion" in figure:
            valid = Draft7Validator(figure["parameters"]["counts"]).is_valid(fill)
            assert valid == library.movements[figure["motion"]].fills, name


@pytest.mark.parametrize(
    "parts, message",
    [
        (
            {"sequence": [{"wait": {"counts": {"per-couple": 1, "plus": -3}}}]},
            "Comes to 0 for 3 couples",
        ),
        ({"sequence": [{"wait": {"counts": {"per-couple": 64, "plus": 200}}}]}, "Comes to 392"),
        ({"sequence": [{"wait": {"counts": {"per-couple": 1.5}}}]}, "wait"),
        ({"sequence": [{"wait": {"counts": {"plus": 4}}}]}, "wait"),
        # A length is never worked out from text.
        ({"sequence": [{"wait": {"counts": "4 * couples"}}]}, "wait"),
    ],
)
def test_a_length_must_come_to_counts_that_are_allowed(parts, message):
    with pytest.raises(DanceError, match=message):
        sized_dance(3, **parts)


def test_rounds_are_a_number_or_one_to_each_couple():
    schema = Draft7Validator(dance_schema(Library())["properties"]["repeats"])
    assert schema.is_valid(4) and schema.is_valid("couples")
    assert not schema.is_valid("couples * 2")


@pytest.mark.parametrize("path", sorted(DANCES.glob("*.dance.yaml")), ids=lambda path: path.name)
def test_each_move_says_where_its_followers_paths_end(path):
    data = compile_file(path).data
    counts = [frame["count"] for frame in data["frames"]]
    for event in data["events"]:
        end = max(
            [event["start"] + event["counts"], *(c["until"] for c in event.get("onward", []))]
        )
        frames = sum(event["start"] <= count <= end for count in counts)
        for following in event.get("paths", []):
            # Followers and those they follow all dance the move.
            assert {following["dancer"], *following["leaders"]} <= set(event["dancing"])
            # A path shown only so far ahead of its dancer follows nobody by rule.
            ahead = MOVEMENTS[FIGURES[event["figure"]]["motion"]].paths_ahead
            assert bool(following["leaders"]) != bool(ahead)
            assert following["dancer"] not in following["leaders"]
            # A path's end is given for every frame, never falls back, and reaches the
            # end of the track as the move finishes.
            cut = following["cut"]
            assert len(cut) == frames and cut == sorted(cut)
            assert 0 < cut[0] and cut[-1] == pytest.approx(frames - 1, abs=1e-3)
        # No path is cut so short that it leads nowhere.
        assert not stubs(data, event)


def test_a_dancer_far_from_a_path_does_not_cut_it_short():
    # One walks a straight line. The other, followed later, is for now far off to the side.
    # The line's nearest point to them is still across the floor, so the path runs on past it.
    frames = [[(5 * t, 0), (100 + t / 8, 150)] for t in range(65)]
    assert cut_points(frames, 0, [1])[8] > 40
    # Standing on the line ahead, the same dancer is where the path ends.
    frames = [[(5 * t, 0), (200 + t / 8, 0)] for t in range(65)]
    assert cut_points(frames, 0, [1])[8] == pytest.approx(40, abs=4)


def test_a_dancer_who_has_stopped_keeps_the_heading_they_arrived_with():
    def track(u):
        # Standing, then walking to the right, then standing again.
        return (100 * min(1, max(0, (u - 0.2) / 0.6)), 0)

    assert heading(track, 0.5) == pytest.approx(90)
    assert heading(track, 0.95) == pytest.approx(90)
    assert heading(track, 0.05) == pytest.approx(90)


def test_nobody_turns_in_an_instant_and_each_stands_as_written_once_turned():
    # Facing right, then at once the other way and on round, as a figure may end.
    written = [90] * 12 + [270, 265, 260, 255]
    calm = unhurried(written, set(), 30)
    turns = [(b - a + 180) % 360 - 180 for a, b in pairwise(calm)]
    assert max(map(abs, turns)) <= 30 + 1e-6
    # The turn is begun early, goes the way the dancer turns next, and is made in time.
    assert calm[12:] == written[12:] and calm[:6] == written[:6]
    assert all(turn <= 0 for turn in turns)
    # On a figure's first step the turn is finished late, so the figure begins as written.
    late = unhurried(written, {12}, 30)
    assert late[:12] == written[:12] and late[12:] == [60, 30, 0, 330]
    # Beside someone, a dancer turns only as written.
    assert unhurried(written, set(), 30, set(range(16))) == written


@pytest.mark.parametrize("path", sorted(DANCES.glob("*.dance.yaml")), ids=lambda path: path.name)
def test_no_dancer_standing_clear_of_the_others_turns_faster_than_dancers_do(path):
    frames = compile_file(path).data["frames"]
    for a, b in pairwise(frames):
        for i, (was, now) in enumerate(zip(a["poses"], b["poses"])):
            others = [pose for j, pose in enumerate(a["poses"]) if j != i]
            others += [pose for j, pose in enumerate(b["poses"]) if j != i]
            if all(dist(pose[:2], here[:2]) >= BESIDE for pose in others for here in (was, now)):
                turn = abs((now[2] - was[2] + 180) % 360 - 180)
                assert turn <= TURN / 8 + 1e-3, (b["count"], i)


def test_a_couple_waiting_out_a_round_turns_to_face_across_the_set():
    dance = {
        "format": "dancescore/0.1",
        "title": "Stars",
        "formation": "duple-minor-proper",
        "couples": 4,
        "sequence": [
            {"neighbor-two-hand-turn": {"turns": 1.5}},
            {"partner-two-hand-turn": {"turns": 1}},
            "star-right",
            "star-left",
        ],
    }
    data = compile_document(dance, Library()).data
    cycle = data["cycle-counts"]
    frames = {frame["count"]: frame["poses"] for frame in data["frames"]}
    # The star leaves everyone facing round it. In the second round the end couples wait.
    out = [i for i in range(8) if frames[cycle][i][:2] == frames[2 * cycle - 1][i][:2]]
    assert len(out) == 4
    assert all(frames[cycle][i][2] % 180 != 90 for i in out)
    for i in out:
        x, _, facing = frames[cycle + 4][i]
        assert facing == pytest.approx(90 if x < 0 else 270)
        assert frames[2 * cycle - 1][i][2] == pytest.approx(facing)


def test_one_who_passes_the_end_of_a_path_going_another_way_is_not_followed():
    # Round a square, half go one way and half the other. One who goes round the other way
    # passes the path's end without being walked after.
    dance = {
        "format": "dancescore/0.1",
        "title": "Changes",
        "formation": "two-couple-proper",
        "sequence": [{"three-changes": {"hands": "none"}}, "wait", "three-changes", "wait"],
    }
    data = compile_document(dance, Library()).data
    changes = data["events"][0]
    start = data["frames"][0]["poses"]
    assert len(changes["paths"]) == 4
    for following in changes["paths"]:
        # Whoever begins in the opposite corner goes round the same way, two places on.
        (leader,) = following["leaders"]
        x, y = start[following["dancer"]][:2]
        assert start[leader][:2] == [-x, 160 - y]


def test_dancers_round_a_ring_follow_the_one_in_front():
    data = compile_file(DANCES / "practice.dance.yaml").data
    ring = next(event for event in data["events"] if event["figure"] == "circle-left")
    assert sorted(following["dancer"] for following in ring["paths"]) == ring["dancing"]


def test_a_crossing_that_outlasts_a_short_figure_is_marked_to_its_end():
    # The dance opens with a four-count balance, half the eight counts in which a couple
    # waiting out cross over. That figure says who is still crossing and when they finish.
    dance = compile_file(DANCES / "balance-and-swing.dance.yaml").data
    marked = [event for event in dance["events"] if "onward" in event]
    assert marked and all(event["counts"] < 8 for event in marked)
    frames = {frame["count"]: frame["poses"] for frame in dance["frames"]}
    for event in marked:
        start = (event["round"] - 1) * dance["cycle-counts"]
        (crossing,) = event["onward"]
        assert event["start"] == start and crossing["until"] == start + 8
        for dancer in crossing["dancers"]:
            assert frames[start][dancer][:2] != frames[start + 8][dancer][:2]
            assert frames[start + 8][dancer][:2] == frames[start + 12][dancer][:2]


def test_an_arch_is_made_of_hands_held_up():
    # In a dip and dive the couple going over join hands above the couple going under. The
    # hold says it is raised, and no other hold says anything of the kind.
    data = compile_file(DANCES / "under-and-over.dance.yaml").data
    dive = next(event for event in data["events"] if event["figure"] == "dip-and-dive")
    during = [
        f for f in data["frames"] if dive["start"] < f["count"] < dive["start"] + dive["counts"]
    ]
    arches = [hold for frame in during for hold in frame["hands"] if len(hold) == 5]
    # Neither of the two who make an arch is under it.
    assert arches and all(hold[4] == [] for hold in arches)
    assert any(len(hold) == 4 for frame in during for hold in frame["hands"])
    before = [f for f in data["frames"] if f["count"] < dive["start"]]
    assert all(len(hold) == 4 for frame in before for hold in frame["hands"])
    # A couple under an arch are between the two who make it.
    passed = False
    for frame in during:
        for a, b, *_ in (hold for hold in frame["hands"] if len(hold) == 5):
            (ax, ay), bx = frame["poses"][a][:2], frame["poses"][b][0]
            passed |= any(
                min(ax, bx) < x < max(ax, bx) and abs(y - ay) < 20
                for i, (x, y, _) in enumerate(frame["poses"])
                if i not in (a, b)
            )
    assert passed


def test_a_formation_says_how_its_round_must_end(tmp_path):
    p = tmp_path / "own.yaml"
    half = "  half-round:\n    extends: half-circle-left\n    formations:\n      - facing-couples\n"
    p.write_text(FORMATION + half)
    dance = {
        "title": "Own",
        "formation": "facing-couples",
        "sequence": ["half-round"],
    }
    with pytest.raises(ProgressionError, match="^Back to where you were$"):
        compile_document(dance, Library([p]))


@pytest.mark.parametrize("couples", [3, 4, 8])
def test_a_circle_dances_with_the_neighbor_on_the_other_side(couples):
    """A corner swing leaves the woman on the man's right, so she is his next partner."""
    library = Library()
    dance = {"title": "Corners", "formation": "circle", "couples": couples, "repeats": 2}
    data = compile_document({**dance, "sequence": ["neighbor-swing"]}, library).data
    held = [
        {frozenset(hold[:2]) for hold in frame["hands"]}
        for frame in data["frames"]
        if frame["count"] in (4, 12)
    ]
    # Each man swings the woman of the couple beside him, and the round after, of the next.
    assert held == [
        {frozenset((2 * c, 2 * ((c - on) % couples) + 1)) for c in range(couples)} for on in (1, 2)
    ]
    # And every move for neighbors can be danced there.
    for name in library.figures:
        if name.startswith("neighbor") and "circle" in library.danced_in(name):
            compile_document({**dance, "sequence": [name]}, library)


@pytest.mark.parametrize("couples", [2, 3, 4])
def test_a_couple_waiting_out_crosses_over_in_the_time_a_short_round_has(couples):
    dance = {"title": "Short", "formation": "duple-minor-improper", "couples": couples}
    assert compile_document({**dance, "sequence": ["cast-and-lead"]}, Library()).data["events"]


def test_a_round_that_lasts_no_time_cannot_be_danced():
    """At its start a round has reached every phrase, so nothing is left of one to fill."""
    filling = {"wait": {"counts": {"fill": 16}}}
    with pytest.raises(DanceError, match="at least one count") as caught:
        compile_document({"title": "Still", "sequence": [filling]}, Library())
    assert caught.value.at == ("sequence", 0)
    compile_document({"title": "Late", "sequence": ["circle-left", filling]}, Library())


DATA = ROOT / "src/dancescore/data"
FILES = [path for path in sorted(DATA.rglob("*.yaml")) if path.name != "messages.yaml"]


def test_every_file_of_the_library_is_read():
    assert {str(path.relative_to(DATA).with_suffix("")) for path in FILES} == set(BUILTIN)


@pytest.mark.parametrize("path", [*FILES, *(ROOT / "docs").rglob("*.figures.yaml")], ids=str)
def test_a_library_file_names_its_schema_and_passes_it(path):
    first = path.read_text().splitlines()[0]
    schema = path.parent / first.removeprefix("# yaml-language-server: $schema=")
    assert schema.resolve() == ROOT / "schemas/library.schema.yaml"
    Draft7Validator(library_schema(Library())).validate(load_yaml(path))


@pytest.mark.parametrize(
    "figure, said",
    [
        # A value, a name and a choice that the movement of the figure it extends does not have.
        ({"extends": "circle-left", "defaults": {"turns": "twice"}}, "a.turns"),
        ({"extends": "circle-left", "defaults": {"turn": 2}}, "must be exactly"),
        ({"extends": "circle-left", "defaults": {"counts": 0}}, "a.counts"),
        ({"extends": "circle-left", "parameters": {"way": {"enum": ["left"]}}}, "must be exactly"),
        # And the same of the movement it names itself.
        (
            {
                "motion": "turn-alone",
                "formations": ["circle"],
                "defaults": {"counts": 4, "direction": "up"},
                "call": "Turn",
                "teaching": "Turn.",
            },
            "a.direction",
        ),
    ],
)
def test_a_wrong_default_is_found_in_the_editor_and_on_loading(tmp_path, figure, said):
    library = {"format": "dancescore-library/0.1", "id": "own/1", "figures": {"a": figure}}
    assert not Draft7Validator(library_schema(Library())).is_valid(library)
    with pytest.raises(DanceError, match=said) as caught:
        Library(["own.yaml"], loader=lambda _: library)
    # It is said in a line, without the whole of the schema it broke.
    assert "\n" not in str(caught.value)


def test_a_choice_its_movement_cannot_take_is_found_on_loading():
    choices = {"direction": {"enum": ["left", "up"]}}
    figure = {"extends": "circle-left", "parameters": choices}
    library = {"format": "dancescore-library/0.1", "id": "own/1", "figures": {"a": figure}}
    with pytest.raises(DanceError, match="a.direction: circle cannot take up"):
        Library(["own.yaml"], loader=lambda _: library)


@pytest.mark.parametrize("wrong", [("160 * unit", "160 * units_"), ("dist(here, began)", "hre")])
def test_a_mistake_in_a_formation_is_found_on_loading(tmp_path, wrong):
    p = tmp_path / "own.yaml"
    p.write_text(FORMATION.replace(*wrong))
    with pytest.raises(DanceError, match="facing-couples"):
        Library([p])
