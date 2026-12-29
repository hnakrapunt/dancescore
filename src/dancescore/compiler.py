"""Expand figures into one explicit, sampled choreography and cue timeline."""

import itertools
import re
from bisect import bisect_left
from copy import deepcopy
from dataclasses import dataclass
from math import atan2, ceil, cos, degrees, dist, pi, sin, tan
from pathlib import Path

from jsonschema import Draft7Validator

from .geometry import angle_to, ease, rotate, swell
from .library import FORMATIONS, DanceError, Library, load_yaml
from .movement import close, movement_frames
from .schema import dance_schema

# How far each of two neighboring couples waiting out moves away to turn past the other.
WAITING_ROOM = 24
# Longways sets danced as one, where the top couple finishes at the bottom.
WHOLE_SETS = ("three-couple-proper", "longways-proper")
# Formations whose couples change partners each round.
MIXERS = ("circle-mixer", "double-circle-mixer")
# The farthest a standing dancer steps aside to let others pass.
STEP_ASIDE = 48


class ProgressionError(DanceError):
    """A round that was danced, but left the dancers in the wrong places for the next one."""


@dataclass
class Compiled:
    data: dict
    warnings: list[str]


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


def circle_ring(couples, room):
    """Neighbors stand 100 apart, or further in a small ring so its pairs can pass inside."""
    inside = room["PASSING"] / 2 + 39 + 22 / tan(pi / couples)
    return max(50 / sin(pi / (2 * couples)), inside / cos(pi / (2 * couples)))


def mixer_ring(couples, room):
    """Neighbors stand 100 apart, with room for every woman to pass inside at once."""
    return max(
        50 / sin(pi / (2 * couples)),
        room["PASS_INSIDE"] + room["ABREAST"] / 2 / sin(pi / couples),
    )


def promenade_place(couple, couples, member):
    angle = -pi / 2 - couple * 2 * pi / couples
    # A large ring is nearly straight, so its couples stand further apart to change places.
    step = sin(pi / couples)
    radius = max(52, 100 - 96 * step) / step + 48 + (96 if member else 0)
    return [radius * cos(angle), radius * sin(angle), degrees(angle)]


def compile_file(path, samples=8):
    path = Path(path).resolve()
    return compile_source(path, load_yaml, samples)


def compile_source(path, loader, samples=8):
    document = loader(path)
    if not isinstance(document, dict):
        raise DanceError(f"{path}:1:1: Expected a dance mapping")
    library_paths = document.get("libraries", [])
    if not isinstance(library_paths, list) or any(not isinstance(p, str) for p in library_paths):
        raise DanceError(f"{path}:1:1: libraries must be a list of file paths")
    library = Library([path.parent / p for p in library_paths], loader=loader)
    errors = sorted(
        Draft7Validator(dance_schema(library)).iter_errors(document),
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
                for section in sections:
                    for step in section.get("sequence", []):
                        library.step(step)
            except (DanceError, AttributeError, TypeError) as exc:
                line, col = location(document, trail)
                raise DanceError(f"{path}:{line}:{col}: {exc}") from exc
        line, col = location(document, trail)
        raise DanceError(f"{path}:{line}:{col}: {error.message}")
    try:
        return compile_document(document, library, samples)
    except DanceError as exc:
        # Structural errors have exact schema locations; semantic errors carry the figure context.
        raise DanceError(f"{path}:1:1: {exc}") from exc


def compile_document(document, library, samples=8):
    formation = document.get("formation", "two-couple-proper")
    size = FORMATIONS[formation].get("size", 2)
    progressive = formation.startswith("duple-minor") or size == 3

    def members(c):
        return list(range(size * c, size * c + size))

    improper = formation.endswith("improper")
    circle = formation == "circle"
    mixer = formation in MIXERS
    whole = formation in WHOLE_SETS
    fixed = FORMATIONS[formation].get("couples")
    couples = document.get("couples", fixed or 4)
    if fixed and couples != fixed:
        raise DanceError(f"{formation} requires couples: {fixed}")
    repeats, tempo = document.get("repeats", 4), document.get("tempo", 112)
    sections = document.get(
        "sections", [{"label": "Dance", "sequence": document.get("sequence", [])}]
    )
    score = []
    section_info = []
    cycle = 0
    for section in sections:
        start = cycle
        for name, definition, params in library.expand(section["sequence"]):
            # The library says where and when each figure may be danced.
            if formation not in definition["formations"]:
                raise DanceError(
                    f"{name} is not danced in {formation}. "
                    f"Its formations: {', '.join(definition['formations'])}"
                )
            after = definition.get("after")
            if after and not any(library.is_a(earlier, after) for earlier, *_ in score):
                raise DanceError(f"{name} must come after {after} in the round")
            if score and score[-1][1].get("changes-partners"):
                raise DanceError(f"{score[-1][0]} changes partners, so it must end the round")
            if len(score) >= 1024:
                raise DanceError("Expanded dance exceeds 1024 figures")
            score.append((name, definition, params, section["label"], cycle))
            cycle += params["counts"]
        if "counts" in section and abs(cycle - start - section["counts"]) > 1e-6:
            raise DanceError(
                f"Section {section['label']}: expected {section['counts']} counts, got {cycle - start}"
            )
        section_info.append({"label": section["label"], "start": start, "counts": cycle - start})
    if cycle > 4096 or len(score) > 1024:
        raise DanceError("Expanded dance exceeds 4096 counts or 1024 figures")
    dancers, poses = [], []
    three = library.constants["THREE"]
    directions = {c: 1 if c % 2 == 0 else -1 for c in range(couples)}
    for c in range(couples):
        for member, role in enumerate(("men", "women", "women")[:size]):
            i = len(dancers)
            x = (-80 if member == 0 else 80) * (-1 if improper and c % 2 == 0 else 1)
            dancers.append(
                {
                    "id": f"{c + 1}{('M', 'W', 'V')[member]}",
                    "couple": c,
                    "role": role,
                    "partner": i + 1 if member == 0 else size * c,
                }
            )
            if size == 3:
                poses.append(
                    [(0, -three, three)[member], c * 160, 180 if directions[c] == 1 else 0]
                )
                continue
            if formation == "double-circle-mixer":
                poses.append(promenade_place(c, couples, member))
            elif circle or formation == "circle-mixer":
                # Keep neighboring dancers 100 units apart at any circle size.
                radius = (mixer_ring if mixer else circle_ring)(couples, library.constants)
                theta = -pi / 2 - (i - 0.5) * pi / couples
                point = [radius * cos(theta), radius * sin(theta)]
                poses.append([*point, angle_to(point, [0, 0])])
            else:
                poses.append([x, c * 160, 90 if x < 0 else 270])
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
    for repetition in range(repeats):
        # Resolve grouping from physical positions; never teleport dancers to implement progression.
        order = sorted(range(couples), key=lambda c: sum(poses[i][1] for i in members(c)))
        groups, active_couples = [], set()
        if progressive:
            for a, b in itertools.pairwise(order):
                if directions[a] == 1 and directions[b] == -1:
                    groups.append(members(a) + members(b))
                    active_couples.update((a, b))
        elif mixer:
            # IDs and colors stay with the original dancers. Each woman moves one
            # couple back, arriving beside the preceding man in floor order.
            groups = [[2 * c, 2 * ((c + repetition) % couples) + 1] for c in range(couples)]
            mixer_pairs.append(groups)
            active_couples = set(range(couples))
        else:
            groups = [list(range(2 * couples))]
            active_couples = set(range(couples))
        waiting = [members(c) for c in order if c not in active_couples]
        if progressive:
            # In floor order, each group is a hands four or a couple waiting out.
            longways_groups.append(
                sorted(groups + waiting, key=lambda g: order.index(g[0] // size))
            )
        # A couple's place is the number a caller uses for it this round: ones and twos
        # within each minor set, with -1 for a couple waiting out.
        positions = [order.index(d["couple"]) if whole else d["couple"] for d in dancers]
        if progressive:
            positions = [-1] * len(dancers)
            for group in groups:
                for slot, dancer in enumerate(group):
                    positions[dancer] = slot // size
        places.append(positions)
        before = deepcopy(poses)
        waiting_progress = 0
        for index, (name, definition, params, section, offset) in enumerate(score):
            start = repetition * cycle + offset
            movement = library.movements[definition["motion"]]
            try:
                # End effects run against the round's original positions, even across short figures.
                local = movement_frames(movement, params, poses, dancers, groups, samples)
                if improper and waiting:
                    for frame in local:
                        t = min(1, (waiting_progress + frame["count"]) / 8)
                        for a, b in waiting:
                            # Two couples out side by side ease apart as they cross over.
                            away = sum(
                                (before[a][1] - before[other][1]) / 160
                                for other, _ in waiting
                                if abs(abs(before[a][1] - before[other][1]) - 160) < 0.01
                            )
                            centre = [(before[a][0] + before[b][0]) / 2, before[a][1]]
                            aside = away * WAITING_ROOM * swell(t)
                            for i in (a, b):
                                x, y = rotate(before[i], centre, pi * t)
                                frame["poses"][i][:2] = [round(x, 5), round(y + aside, 5)]
                            frame["poses"][a][2] = angle_to(frame["poses"][a], frame["poses"][b])
                            frame["poses"][b][2] = angle_to(frame["poses"][b], frame["poses"][a])
                elif waiting:
                    # A couple who arrive at an end facing out of the set, as after leading up
                    # from an arch, turn toward each other to face back in while they wait.
                    middle = sum(pose[1] for pose in before) / len(before)
                    for frame in local:
                        t = ease((waiting_progress + frame["count"]) / 4)
                        for i in (i for pair in waiting for i in pair):
                            out = 0 if before[i][1] < middle else 180
                            if abs((before[i][2] - out + 180) % 360 - 180) < 45:
                                partner = 90 if before[i][0] < 0 else 270
                                way = 1 if (partner - before[i][2]) % 360 < 180 else -1
                                frame["poses"][i][2] = round(
                                    (before[i][2] + way * 180 * t) % 360, 5
                                )
                if waiting:
                    waiting_progress += params["counts"]
            except DanceError as exc:
                raise DanceError(f"Round {repetition + 1}, {section}, {name}: {exc}") from exc
            dancing = taking_part(movement.in_place, local)
            poses = deepcopy(local[-1]["poses"])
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
                "teaching": definition["teaching"].format_map(params),
                "call": definition["call"].format_map(params),
            }
            events.append(event)
            text = event["teaching"] if calling["profile"] == "teaching" else event["call"]
            if text and repetition < calling["fade-after"]:
                spoken_counts = (
                    max(1, len(re.findall(r"\S+", text))) * tempo / calling["speech-rate"]
                )
                margin = 0.5
                lead = params.get("lead", calling.get("lead"))
                if lead is None:
                    # Add whole counts for longer prompts without anticipating the previous move.
                    lead = min(library.call_lead["maximum"], max(2, ceil(spoken_counts + margin)))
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
                    warnings.append(
                        f"Round {repetition + 1}, {name}: estimated call overruns its window by "
                        f"{cue['end'] - cue['deadline']:.1f} counts"
                    )
                if cues and cue["start"] < cues[-1]["end"]:
                    warnings.append(
                        f"Round {repetition + 1}, {name}: estimated call overlaps previous call"
                    )
                cues.append(cue)
        if progressive:
            for group in groups:
                a, b = group[0] // size, group[size] // size
                for c, target in [(a, before[size * b][1]), (b, before[size * a][1])]:
                    for i in members(c):
                        expected_x = before[i][0]
                        if not close(poses[i], [expected_x, target]):
                            raise ProgressionError(
                                f"Round {repetition + 1}: progression failed for {dancers[i]['id']}; "
                                "the choreography must exchange the two rows and preserve sides"
                            )
            for out in waiting:
                directions[out[0] // size] *= -1
                if any(abs(poses[i][1] - before[i][1]) > 0.01 for i in out):
                    raise ProgressionError(
                        "Dancers waiting out must remain at their end of the set"
                    )
        elif whole:
            for row, c in enumerate(order[1:] + order[:1]):
                if not close(poses[2 * c], [-80, 160 * row]) or not close(
                    poses[2 * c + 1], [80, 160 * row]
                ):
                    raise ProgressionError(
                        "The top couple must finish at the bottom and the others one place up, "
                        "on proper sides"
                    )
        elif mixer:
            # A shared rotation is immaterial. Check all actual places against
            # the starting formation with the next round's partners.
            origin = frames[0]["poses"]
            rotation = atan2(poses[0][1], poses[0][0]) - atan2(origin[0][1], origin[0][0])
            for c in range(couples):
                for place, i in [
                    (2 * c, 2 * c),
                    (2 * c + 1, 2 * ((c + repetition + 1) % couples) + 1),
                ]:
                    if not close(poses[i], rotate(origin[place], (0, 0), rotation)):
                        raise ProgressionError(
                            "Mixer progression must finish beside the next partner"
                        )
        elif any(not close(a, b) for a, b in zip(poses, before)):
            raise ProgressionError(
                "Fixed-set sequence does not return dancers to their starting places"
            )
    preroll = max(0, -min((c["start"] for c in cues), default=0))
    return Compiled(
        {
            "format": "dancescore-compiled/0.1",
            "title": document["title"],
            "formation": formation,
            "tempo": tempo,
            "counts-per-bar": document.get("counts-per-bar", 2),
            "cycle-counts": cycle,
            "count-step": library.count_step,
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
        warnings,
    )


def normalise_angles(data):
    """Unwind each dancer's facing so a player can interpolate it without spinning the long way."""
    data = deepcopy(data)
    previous = data["frames"][0]["poses"]
    for frame in data["frames"][1:]:
        for i, p in enumerate(frame["poses"]):
            p[2] = previous[i][2] + ((p[2] - previous[i][2] + 180) % 360 - 180)
        previous = frame["poses"]
    return data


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
