"""Expand figures into one explicit, sampled choreography and cue timeline."""

import itertools
import re
from bisect import bisect_left
from copy import deepcopy
from dataclasses import dataclass, field
from functools import partial
from itertools import combinations
from math import atan2, ceil, dist, hypot, pi
from pathlib import Path

from .errors import placed
from .geometry import angle_to, ease, rotate, swell, unhurried
from .library import CALL_LEAD, DanceError, library_of, load_yaml, say
from .messages import message
from .movement import V, close, movement_frames, work_out
from .paths import followers
from .schema import REPEATS, dance_validator

# The most a dancer turns in a count, in degrees: half a turn takes three quarters of a count.
TURN = 240
# Nearer than this, two dancers are beside each other and could turn into one another.
BESIDE = 90
# How far a couple waiting out moves away from those beside them to change sides.
WAITING_ROOM = 24
# The farthest a standing dancer steps aside to let others pass.
STEP_ASIDE = 48


class ProgressionError(DanceError):
    """A round that was danced, but left the dancers in the wrong places for the next one."""

    def __init__(self, reason):
        super().__init__(reason, ["end"])


@dataclass
class Compiled:
    data: dict
    warnings: list[str]
    # What a draft still lacks before it is a whole dance.
    unfinished: list[str] = field(default_factory=list)
    # Where the last round left off: the dancers, their places and sets, and the check of its end.
    floor: tuple = ()


def location(node, path):
    line, col = 0, 0
    try:
        for key in path:
            line, col = node.lc.item(key) if isinstance(key, int) else node.lc.key(key)
            node = node[key]
    except (AttributeError, KeyError, IndexError, TypeError):
        pass
    return line + 1, col + 1


def taking_part(in_place, frames):
    """The dancers who dance a figure. The others stand, or step aside and back to let it pass."""
    first, last = frames[0]["poses"], frames[-1]["poses"]
    held = {i for frame in frames for a, b, *_ in frame["hands"] for i in (a, b)}

    def dances(i):
        reach = max(dist(frame["poses"][i][:2], first[i][:2]) for frame in frames)
        return reach > 0 and (
            in_place or i in held or reach > STEP_ASIDE or not close(first[i], last[i])
        )

    return [i for i in range(len(first)) if dances(i)]


def compile_file(path, samples=8):
    path = Path(path).resolve()
    return compile_source(path, load_yaml, samples)


def compile_source(path, loader, samples=8, draft=False):
    document = loader(path)
    if not isinstance(document, dict):
        raise DanceError(message("dance.not-a-mapping", path=path))
    library_paths = document.get("libraries", [])
    if not isinstance(library_paths, list) or any(not isinstance(p, str) for p in library_paths):
        raise DanceError(message("dance.libraries-not-a-list", path=path))
    library = library_of([path.parent / p for p in library_paths], loader)
    errors = sorted(
        dance_validator(library).iter_errors(document),
        key=lambda e: len(e.absolute_path),
        reverse=True,
    )
    if errors:
        error = errors[0]
        # Get the useful leaf rather than the huge anyOf inventory.
        trail = list(error.absolute_path)
        if trail and trail[0] in ("sequence", "sections"):
            try:
                sections = document.get("sections", [{"sequence": document.get("sequence", [])}])
                for s, section in enumerate(sections):
                    for k, step in enumerate(section.get("sequence", [])):
                        with placed(*step_path(document, s, k)):
                            library.step(step)
            except (DanceError, AttributeError, TypeError) as exc:
                line, col = location(document, trail)
                raise DanceError(
                    exc, getattr(exc, "at", trail), within=f"{path}:{line}:{col}"
                ) from exc
        line, col = location(document, trail)
        raise DanceError(error.message, trail, within=f"{path}:{line}:{col}")
    try:
        result = compile_document(document, library, samples, draft=draft)
        # The app has the tunes of its library, and the player fetches any other.
        tune = {key: document[key] for key in ("tune", "lead-in") if key in document}
        return Compiled({**result.data, **tune}, result.warnings, result.unfinished)
    except DanceError as exc:
        line, col = location(document, exc.at)
        raise DanceError(exc, exc.at, within=f"{path}:{line}:{col}") from exc


def step_path(document, s, k):
    """The path to a figure in a dance written in sections, or as one run of figures."""
    return ("sections", s, "sequence", k) if "sections" in document else ("sequence", k)


def check_place(formation, couples, name, definition):
    """The library says where each figure may be danced."""
    if formation not in definition["formations"]:
        raise DanceError(message("move.not-in-formation", formation=formation), within=name)
    if couples < definition.get("fewest", 1):
        raise DanceError(message("move.too-few-couples", fewest=definition["fewest"]), within=name)


def next_partners(origin, poses):
    """Each man with the woman he has come to stand beside, all of them as many places on, or
    nothing where they do not stand as they began. How far the ring has turned is immaterial."""
    couples = len(poses) // 2
    rotation = atan2(poses[0][1], poses[0][0]) - atan2(origin[0][1], origin[0][0])
    places = [rotate(place, (0, 0), rotation) for place in origin]
    if not all(close(poses[2 * c], places[2 * c]) for c in range(couples)):
        return None
    for on in range(couples):
        pairs = [[2 * c, 2 * ((c + on) % couples) + 1] for c in range(couples)]
        if all(close(poses[woman], places[man + 1]) for man, woman in pairs):
            return pairs
    return None


def groups_after(shape, origin, poses, groups):
    """Who dances with whom after a figure. In a mixer a man's partner is the woman he has come
    to stand beside, and until everyone is beside someone they keep the partners they had."""
    if shape["rounds"] != "next-partner":
        return groups
    return next_partners(origin, poses) or groups


def goals(shape, groups, order, before):
    """Where the way a formation's rounds go on takes each dancer by the end of one."""
    size = len(shape["unit"])
    goal = [place[:2] for place in before]
    if shape["rounds"] == "minor-sets":
        # The first two units of each set change places, each dancer staying on their own side.
        for group in groups:
            for i, other in zip(group, group[size : 2 * size] + group[:size]):
                goal[i] = [before[i][0], before[other][1]]
    elif shape["rounds"] == "to-the-bottom":
        for unit, place in zip(order[1:] + order[:1], order):
            for member in range(size):
                goal[size * unit + member] = before[size * place + member][:2]
    return goal


def standing_beside(origin, poses):
    """The side of the men a ring's women have come to stand on, or nothing where they are not
    beside them."""
    if next_partners(origin, poses):
        return "right"
    # As they stand, but with each woman where a man should be, and each man where a woman.
    return "left" if next_partners(origin, [poses[i ^ 1] for i in range(len(poses))]) else None


def check_end(library, formation, groups, waiting, order, before, origin, poses):
    """A round must leave everyone where the formation says one ends."""
    shape = library.formations[formation]
    goal = goals(shape, groups, order, before)
    out = {i for group in waiting for i in group}
    mixer = shape["rounds"] == "next-partner"
    shared = {
        **library.formulas(),
        "beside": standing_beside(origin, poses) if mixer else None,
    }
    for code, reason in library.ends[formation]:
        for i, pose in enumerate(poses):
            own = {
                "here": V(pose[:2]),
                "began": V(before[i][:2]),
                "goal": V(goal[i]),
                "waiting": i in out,
            }
            if not work_out(code, {**shared, **own}):
                raise ProgressionError(reason)


def minor_sets(order, directions, minor):
    """The units that dance together, from the top: an active one going down the set and up to
    `minor - 1` below it that are not."""
    sets = []
    for n, unit in enumerate(order):
        below = itertools.takewhile(lambda c: directions[c] == -1, order[n + 1 : n + minor])
        if directions[unit] == 1 and (others := list(below)):
            sets.append([unit, *others])
    return sets


def turn_back(order, directions, minor, waited):
    """Who is active in the next round, once one is over. A unit that waited at the bottom is so
    no longer, and at the top one begins as soon as a whole set has gathered there."""
    if order[-1] in waited:
        directions[order[-1]] = -1
    if all(directions[unit] == -1 for unit in order[:minor]):
        directions[order[0]] = 1


def compile_document(document, library, samples=8, paths=True, draft=False):
    """`draft` compiles one round of a dance that does not yet end where it must, and says so
    in the result's `unfinished`."""
    unfinished = []
    formation = document.get("formation", "two-couple-proper")
    shape = library.formations[formation]
    size = len(shape["unit"])
    progressive = shape["rounds"] == "minor-sets"
    whole = shape["rounds"] == "to-the-bottom"
    mixer = shape["rounds"] == "next-partner"
    improper = shape["waiting"] == "cross-over"

    def members(c):
        return list(range(size * c, size * c + size))

    fixed = shape.get("couples")
    couples = document.get("couples", fixed or 4)
    if fixed and couples != fixed:
        raise DanceError(
            message("dance.fixed-couples", formation=formation, couples=fixed), ["couples"]
        )
    if couples < shape["fewest"]:
        raise DanceError(
            message("dance.too-few-couples", formation=formation, fewest=shape["fewest"]),
            ["couples"],
        )
    with placed("repeats"):
        repeats = library.amount(document.get("repeats", 4), couples, "repeats", REPEATS)
    if draft:
        repeats = 1
    tempo = document.get("tempo", 112)
    sections = document.get(
        "sections", [{"label": "Dance", "sequence": document.get("sequence", [])}]
    )
    score = []
    section_info = []
    cycle = moves = 0
    for s, section in enumerate(sections):
        start = cycle
        for k, step in enumerate(section["sequence"]):
            at = step_path(document, s, k)
            with placed(*at):
                for name, definition, params, said, ahead in library.expand([step], couples, cycle):
                    check_place(formation, couples, name, definition)
                    if len(score) >= 1024:
                        raise DanceError(message("dance.too-many-moves"))
                    score.append(
                        (name, definition, params, section["label"], cycle, said, ahead, at, moves)
                    )
                    cycle += params["counts"]
            moves += 1
        expected = section.get("counts", cycle - start)
        if abs(cycle - start - expected) > 1e-6:
            raise DanceError(
                message(
                    "dance.section-counts",
                    section=section["label"],
                    expected=expected,
                    counts=cycle - start,
                ),
                ["sections", s],
            )
        section_info.append({"label": section["label"], "start": start, "counts": cycle - start})
    if moves and not cycle:
        first = next(s for s, section in enumerate(sections) if section["sequence"])
        raise DanceError(message("dance.no-counts"), step_path(document, first, 0))
    if cycle > 4096 or len(score) > 1024:
        raise DanceError(message("dance.too-long"))
    # The counts a couple waiting out takes to cross over, or the whole of a shorter round.
    crossing = min(8, cycle)
    dancers, poses = library.start(formation, couples)
    minor = shape["minor"]
    directions = {c: 1 if c % minor == 0 else -1 for c in range(couples)}
    frames = [{"count": 0, "poses": deepcopy(poses), "hands": []}]
    events, cues, warnings = [], [], []
    longways_groups = []
    mixer_pairs = []
    places = []
    calling = {
        "profile": "concise",
        "fade-after": 4,
        "speech-rate": 180,
        **document.get("calling", {}),
    }
    origin = deepcopy(poses)
    for repetition in range(repeats):
        # Resolve grouping from physical positions; never teleport dancers to implement progression.
        order = sorted(range(couples), key=lambda c: sum(poses[i][1] for i in members(c)))
        groups, active_couples = [], set()
        if progressive:
            for units in minor_sets(order, directions, minor):
                groups.append([i for c in units for i in members(c)])
                active_couples.update(units)
        elif mixer:
            # IDs and colors stay with the original dancers. Each round a man's partner is
            # the woman he has come to stand beside.
            groups = next_partners(origin, poses)
            mixer_pairs.append(groups)
            active_couples = set(range(couples))
        else:
            groups = [list(range(2 * couples))]
            active_couples = set(range(couples))
        waiting = [members(c) for c in order if c not in active_couples]
        if progressive:
            # In floor order, each group is a minor set or a couple waiting out.
            longways_groups.append(
                sorted(groups + waiting, key=lambda g: order.index(g[0] // size))
            )
        # A couple's place is the number a caller uses for it this round: ones, twos and threes
        # within each minor set, with -1 for a couple waiting out.
        positions = [order.index(d["couple"]) if whole else d["couple"] for d in dancers]
        if progressive:
            positions = [-1] * len(dancers)
            for group in groups:
                for slot, dancer in enumerate(group):
                    positions[dancer] = slot // size
        places.append(positions)
        before = deepcopy(poses)
        waiting_progress = through = 0
        for index, (name, definition, params, section, offset, said, ahead, at, move) in enumerate(
            score
        ):
            start = repetition * cycle + offset
            movement = library.movements[definition["motion"]]
            try:
                # End effects run against the round's original positions, even across short figures.
                local = movement_frames(movement, params, poses, dancers, groups, samples)
                if improper and waiting and waiting_progress < crossing:
                    for frame in local:
                        t = min(1, (waiting_progress + frame["count"]) / crossing)
                        for a, b in waiting:
                            # They ease away from whoever is beside them as they cross over.
                            away = sum(
                                (before[a][1] - before[other][1]) / 160
                                for other in range(0, len(dancers), size)
                                if abs(abs(before[a][1] - before[other][1]) - 160) < 0.01
                            )
                            centre = [(before[a][0] + before[b][0]) / 2, before[a][1]]
                            aside = away * WAITING_ROOM * swell(t)
                            for i in (a, b):
                                x, y = rotate(before[i], centre, pi * t)
                                frame["poses"][i][:2] = [round(x, 5), round(y + aside, 5)]
                            frame["poses"][a][2] = angle_to(frame["poses"][a], frame["poses"][b])
                            frame["poses"][b][2] = angle_to(frame["poses"][b], frame["poses"][a])
                elif waiting and not improper and waiting_progress < 4:
                    # A couple who arrive at an end facing out of the set, as after leading up
                    # from an arch, turn toward each other to face back in while they wait.
                    # Anyone else left facing some other way, as after a star, turns the short
                    # way to face across the set, where that is how the dance began.
                    middle = sum(pose[1] for pose in before) / len(before)
                    for frame in local:
                        t = ease((waiting_progress + frame["count"]) / 4)
                        for i in (i for pair in waiting for i in pair):
                            out = 0 if before[i][1] < middle else 180
                            partner = 90 if before[i][0] < 0 else 270
                            if abs((before[i][2] - out + 180) % 360 - 180) < 45:
                                way = 1 if (partner - before[i][2]) % 360 < 180 else -1
                                turn = way * 180
                            elif frames[0]["poses"][i][2] % 180 == 90:
                                turn = (partner - before[i][2] + 180) % 360 - 180
                            else:
                                turn = 0
                            if turn:
                                frame["poses"][i][2] = round((before[i][2] + turn * t) % 360, 5)
                if waiting:
                    waiting_progress += params["counts"]
            except DanceError as exc:
                within = message("dance.in-move", round=repetition + 1, section=section, name=name)
                raise DanceError(exc, at, within, repetition + 1) from exc
            dancing = taking_part(movement.in_place, local)
            poses = deepcopy(local[-1]["poses"])
            groups = groups_after(shape, origin, poses, groups)
            for frame in local[1:]:
                frame["count"] = round(frame["count"] + start, 6)
                frames.append(frame)
            event = {
                "figure": name,
                "parameters": deepcopy(params),
                "section": section,
                "round": repetition + 1,
                "dancing": dancing,
                "start": start,
                "counts": params["counts"],
                # Which of the moves written in the dance this is part of.
                "move": move,
                "teaching": say(definition["teaching"], params),
                "call": say(definition["call"], params),
            }
            # Some dancers carry on through the next figure, and their paths are shown whole.
            # A couple still crossing over when a short figure ends: to where the crossing ends.
            carrying = []
            if improper and waiting and waiting_progress < crossing:
                crossed = start + params["counts"] + crossing - waiting_progress
                carrying.append(
                    {
                        "dancers": sorted(i for pair in waiting for i in pair),
                        "until": min(crossed, start - offset + cycle),
                    }
                )
            # In a sequence that shows its paths whole, whoever danced the figure before and
            # dances this one too: to the end of the sequence.
            if through:
                keeping = sorted(set(events[-1]["dancing"]) & set(dancing))
                if keeping:
                    events[-1].setdefault("onward", []).append(
                        {"dancers": keeping, "until": start + params["counts"] + ahead}
                    )
            through = ahead
            if carrying:
                event["onward"] = carrying
            events.append(event)
            # A figure called as part of a sequence is named in the list but not called itself.
            text = said["teaching" if calling["profile"] == "teaching" else "call"]
            if text and repetition < calling["fade-after"]:
                spoken_counts = (
                    max(1, len(re.findall(r"\S+", text))) * tempo / calling["speech-rate"]
                )
                margin = 0.5
                lead = params.get("lead", calling.get("lead"))
                if lead is None:
                    # Add whole counts for longer prompts without anticipating the previous move.
                    lead = min(CALL_LEAD["maximum"], max(2, ceil(spoken_counts + margin)))
                    if cues:
                        available = int(start - cues[-1]["action-start"] - margin)
                        lead = min(lead, max(2, available))
                cue = {
                    "start": start - lead,
                    "end": start - lead + spoken_counts,
                    "deadline": start - margin,
                    "action-start": start,
                    "text": text,
                    "figure": name,
                    "round": repetition + 1,
                }
                if cue["end"] > cue["deadline"]:
                    over = cue["end"] - cue["deadline"]
                    warnings.append(message("call.too-long", name=name, over=f"{over:.1f}"))
                if cues and cue["start"] < cues[-1]["end"]:
                    warnings.append(message("call.overlaps", name=name))
                cues.append(cue)
        # A dance still being written is shown as far as it goes, and says what it lacks.
        ends = partial(check_end, library, formation, groups, waiting, order, before, origin)
        try:
            ends(poses)
        except ProgressionError as exc:
            if not draft:
                raise
            unfinished.append(str(exc))
        if progressive:
            after = sorted(order, key=lambda c: poses[size * c][1])
            turn_back(after, directions, minor, {out[0] // size for out in waiting})
    # Nobody turns in an instant: a figure that ends by facing a new way turns to it in time.
    begun = {round(event["start"], 6) for event in events}
    opening = {k + 1 for k, frame in enumerate(frames) if round(frame["count"], 6) in begun}
    beside = [set() for _ in dancers]
    for k, frame in enumerate(frames):
        for (i, (ax, ay, _)), (j, (bx, by, _)) in combinations(enumerate(frame["poses"]), 2):
            if abs(ax - bx) < BESIDE and abs(ay - by) < BESIDE and hypot(ax - bx, ay - by) < BESIDE:
                beside[i].add(k)
                beside[j].add(k)
    for i in range(len(dancers)):
        calm = unhurried(
            [frame["poses"][i][2] for frame in frames], opening, TURN / samples, beside[i]
        )
        for frame, facing in zip(frames, calm):
            frame["poses"][i][2] = facing
    preroll = max(0, -min((c["start"] for c in cues), default=0))
    for event in events:
        motion = library.figures[event["figure"]]["motion"]
        ahead = library.number(
            library.movements[motion].paths_ahead,
            couples,
            f"{motion}.paths-ahead",
            {"type": ["number", "null"], "exclusiveMinimum": 0, "maximum": 1},
        )
        # Working out where each path ends is most of the work, and a caller who only wants
        # to know where the dancers are can go without.
        if paths and (following := followers({"frames": frames, "dancers": dancers}, event, ahead)):
            event["paths"] = following
    return Compiled(
        {
            "format": "dancescore-compiled/0.1",
            "title": document["title"],
            "formation": formation,
            "units": shape["units"],
            "lengthwise": shape["lengthwise"],
            "listing": library.listing(formation, couples),
            "tempo": tempo,
            "counts-per-bar": document.get("counts-per-bar", 2),
            "cycle-counts": cycle,
            "duration-counts": cycle * repeats,
            "preroll-counts": preroll,
            "libraries": library.ids,
            "source": dict(document.get("source", {})),
            "appearance": dict(document.get("appearance", {})),
            "dancers": dancers,
            "longways-groups": longways_groups,
            "mixer-pairs": mixer_pairs,
            "places": places,
            "sections": section_info,
            "events": events,
            "cues": cues,
            "frames": frames,
        },
        # Said once, though it is so in every round.
        list(dict.fromkeys(warnings)),
        unfinished,
        (dancers, poses, groups, ends),
    )


def normalise_angles(data):
    """Unwind each dancer's facing so a player can interpolate it without spinning the long way."""
    previous, *_ = [frame["poses"] for frame in data["frames"]]
    frames = []
    for frame in data["frames"]:
        previous = [
            [x, y, before + ((facing - before + 180) % 360 - 180)]
            for (x, y, facing), (*_, before) in zip(frame["poses"], previous)
        ]
        frames.append({**frame, "poses": previous})
    return {**data, "frames": frames}


def figure_paths(data):
    """Use the same sampled tracks as playback, including both boundary poses."""
    frames = data["frames"]
    start = 0
    for event in data["events"]:
        stop = bisect_left(
            frames, event["start"] + event["counts"], lo=start, key=lambda frame: frame["count"]
        )
        paths = []
        for i in range(len(data["dancers"])):
            points = [frame["poses"][i][:2] for frame in frames[start : stop + 1]]
            if any(point != points[0] for point in points):
                paths.append(points)
        yield paths
        start = stop
