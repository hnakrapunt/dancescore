"""Expand figures into one explicit, sampled choreography and cue timeline."""

import itertools
import re
from copy import deepcopy
from dataclasses import dataclass
from math import atan2, ceil, cos, degrees, hypot, pi, sin
from pathlib import Path

from jsonschema import Draft7Validator

from .library import DanceError, Library, load_yaml
from .schema import dance_schema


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


def angle_to(a, b):
    # SVG: zero points up; positive angles turn clockwise.
    return degrees(atan2(b[0] - a[0], a[1] - b[1])) % 360


def blend_angle(a, b, t):
    return (a + ((b - a + 180) % 360 - 180) * t) % 360


def rotate(point, centre, radians):
    x, y = point[0] - centre[0], point[1] - centre[1]
    return [
        centre[0] + x * cos(radians) - y * sin(radians),
        centre[1] + x * sin(radians) + y * cos(radians),
    ]


def pairs(dancers, indices):
    by_couple = {}
    for i in indices:
        by_couple.setdefault(dancers[i]["couple"], []).append(i)
    if any(len(p) != 2 for p in by_couple.values()):
        raise DanceError("Partner figure requires both members of each couple")
    return list(by_couple.values())


def close(a, b):
    return hypot(a[0] - b[0], a[1] - b[1]) < 0.01


def square_slots(poses, group, require_partners=False, dancers=None):
    ordered = sorted(group, key=lambda i: (round(poses[i][1], 2), poses[i][0]))
    a, b, c, d = [poses[i] for i in ordered]
    if not (
        abs(a[1] - b[1]) < 0.01
        and abs(c[1] - d[1]) < 0.01
        and abs(a[0] - c[0]) < 0.01
        and abs(b[0] - d[0]) < 0.01
        and abs(b[0] - a[0] - 160) < 0.01
        and abs(c[1] - a[1] - 160) < 0.01
    ):
        raise DanceError("Figure requires a square minor set with dancers in the four places")
    if require_partners and (
        dancers[ordered[0]]["couple"] != dancers[ordered[1]]["couple"]
        or dancers[ordered[2]]["couple"] != dancers[ordered[3]]["couple"]
    ):
        raise DanceError("Changes must start across with partner; current partners are not across")
    return ordered


def cast(poses, hands, slots, params, u):
    """Cast outside the other couple, returning or progressing through the middle."""
    direction = 1 if params["direction"] == "down" else -1
    active, other = slots[:2], slots[2:]
    if direction < 0:
        active, other = other, active
    if params["return"]:
        # Go far enough beyond the standing couple to turn the corner safely.
        angle = 2 * pi * u
        for side, i in zip((-1, 1), active):
            poses[i][0] += side * 56 * sin(angle)
            poses[i][1] += direction * 111 * (1 - cos(angle))
            poses[i][2] = angle_to((0, 0), (side * 56 * cos(angle), direction * 111 * sin(angle)))
        leading = active
    else:
        angle = pi * u
        for pair, width, dy in [(active, 66, direction * 80), (other, -45, -direction * 80)]:
            for side, i in zip((-1, 1), pair):
                poses[i][0] += side * width * sin(angle)
                poses[i][1] += dy * (1 - cos(angle))
                poses[i][2] = angle_to((0, 0), (side * width * cos(angle), dy * sin(angle)))
        leading = other
    if (0.56 if params["return"] else 0.16) < u < 0.9:
        a, b = leading
        hands.append([a, b, "right", "left"] if direction > 0 else [a, b, "left", "right"])
    for a, b in (active, other):
        for i, j in [(a, b), (b, a)]:
            poses[i][2] = blend_angle(poses[i][2], angle_to(poses[i], poses[j]), max(0, 8 * u - 7))


def motion_frames(motion, params, initial, dancers, groups, samples=8):
    """Render native geometric primitives; library supplies all wording and defaults."""
    counts = params["counts"]
    indices = [i for g in groups for i in g]
    partner_pairs = pairs(dancers, indices)
    centres = {
        tuple(g): [sum(initial[i][axis] for i in g) / len(g) for axis in (0, 1)] for g in groups
    }
    changes = []
    squares = []
    if motion in ("cast", "corner-cross"):
        squares = [square_slots(initial, g, motion == "cast", dancers) for g in groups]
    if motion == "changes":
        for g in groups:
            slots = square_slots(initial, g, True, dancers)
            changes.append((slots, [initial[i][:2] for i in slots]))
    if motion == "forward-and-back" and any(abs(abs(initial[i][0]) - 80) > 0.01 for i in indices):
        raise DanceError("Forward and back requires dancers on the two sidelines")
    frame_count = max(2, ceil(counts * samples))
    frames = []
    for n in range(frame_count + 1):
        u = n / frame_count
        poses = deepcopy(initial)
        hands = []
        if motion == "cast":
            for slots in squares:
                cast(poses, hands, slots, params, u)
        elif motion == "corner-cross":
            for slots in squares:
                a, b = (
                    (slots[0], slots[3]) if params["corners"] == "first" else (slots[1], slots[2])
                )
                for i, j in [(a, b), (b, a)]:
                    dx, dy = initial[j][0] - initial[i][0], initial[j][1] - initial[i][1]
                    offset = 0.15 * sin(pi * u)
                    poses[i][0] += u * dx + offset * dy
                    poses[i][1] += u * dy - offset * dx
                    poses[i][2] = blend_angle(
                        angle_to(initial[i], initial[j]),
                        angle_to(initial[j], initial[i]),
                        max(0, 4 * u - 3),
                    )
        elif motion == "circle":
            theta = 2 * pi * params["turns"] * u * (1 if params["direction"] == "left" else -1)
            for g in groups:
                centre = centres[tuple(g)]
                ring = sorted(
                    g, key=lambda i: atan2(initial[i][1] - centre[1], initial[i][0] - centre[0])
                )
                for i in g:
                    poses[i][:2] = rotate(initial[i], centre, theta)
                    poses[i][2] = angle_to(poses[i], centre)
                hands.extend([a, b, "left", "right"] for a, b in zip(ring, ring[1:] + ring[:1]))
        elif motion in ("turn", "back-to-back", "set"):
            for a, b in partner_pairs:
                centre = [(initial[a][0] + initial[b][0]) / 2, (initial[a][1] + initial[b][1]) / 2]
                if motion == "turn":
                    theta = (
                        2 * pi * params["turns"] * u * (1 if params["direction"] == "right" else -1)
                    )
                    # Close to turning distance before the adjacent pairs pass abreast.
                    approach = min(1, min(u, 1 - u) * 8 * params["turns"])
                    radius_scale = 1 - 0.45 * sin(approach * pi / 2) ** 2
                    for i in (a, b):
                        point = rotate(initial[i], centre, theta)
                        poses[i][:2] = [c + (v - c) * radius_scale for v, c in zip(point, centre)]
                    if params["hands"] == "both":
                        hands += [[a, b, "left", "right"], [a, b, "right", "left"]]
                    elif params["hands"] != "none":
                        hands.append([a, b, params["hands"], params["hands"]])
                elif motion == "back-to-back":
                    for i, j in [(a, b), (b, a)]:
                        dx, dy = initial[j][0] - initial[i][0], initial[j][1] - initial[i][1]
                        along = sin(pi * u) ** 2
                        side = -0.3 * sin(2 * pi * u) * (1 if params["shoulder"] == "right" else -1)
                        poses[i][0] += along * dx - side * dy
                        poses[i][1] += along * dy + side * dx
                else:
                    for i, j in [(a, b), (b, a)]:
                        face = angle_to(initial[i], initial[j]) * pi / 180
                        offset = 10 * sin(2 * pi * u)
                        poses[i][0] += offset * cos(face)
                        poses[i][1] += offset * sin(face)
                poses[a][2] = (
                    angle_to(poses[a], poses[b])
                    if motion == "turn"
                    else angle_to(initial[a], initial[b])
                )
                poses[b][2] = (
                    angle_to(poses[b], poses[a])
                    if motion == "turn"
                    else angle_to(initial[b], initial[a])
                )
        elif motion == "forward-and-back":
            for i in indices:
                poses[i][0] -= (1 if initial[i][0] > 0 else -1) * params["distance"] * sin(pi * u)
                poses[i][2] = 270 if initial[i][0] > 0 else 90
            # Along each line, join adjacent participants (including across minor-set boundaries).
            for side in (-1, 1):
                line = sorted(
                    [i for i in indices if initial[i][0] * side > 0], key=lambda i: initial[i][1]
                )
                hands.extend(
                    [
                        [a, b, "right", "left"]
                        for a, b in itertools.pairwise(line)
                        if initial[b][1] - initial[a][1] < 161
                    ]
                )
        elif motion == "changes":
            scaled = min(u * params["changes"], params["changes"] - 1e-9)
            change = int(scaled)
            t = scaled - change
            for original, slots in changes:
                occupants = original[:]
                for k in range(change):
                    swaps = [(0, 1), (2, 3)] if k % 2 == 0 else [(0, 2), (1, 3)]
                    for a, b in swaps:
                        occupants[a], occupants[b] = occupants[b], occupants[a]
                swaps = [(0, 1), (2, 3)] if change % 2 == 0 else [(0, 2), (1, 3)]
                right = (params["first-pass"] == "right") == (change % 2 == 0)
                for sa, sb in swaps:
                    ia, ib = occupants[sa], occupants[sb]
                    for i, start, end in [(ia, slots[sa], slots[sb]), (ib, slots[sb], slots[sa])]:
                        dx, dy = end[0] - start[0], end[1] - start[1]
                        offset = -0.22 * sin(pi * t) * (1 if right else -1)
                        poses[i][:2] = [
                            start[0] + t * dx - offset * dy,
                            start[1] + t * dy + offset * dx,
                        ]
                        poses[i][2] = angle_to(start, end)
                    if params["hands"] == "alternating" and 0.15 < t < 0.85:
                        hand = "right" if right else "left"
                        hands.append([ia, ib, hand, hand])
            if u == 1:
                # Exact endpoints, with partners facing one another for the next figure.
                for a, b in partner_pairs:
                    poses[a][0:2] = [round(v, 6) for v in poses[a][:2]]
                    poses[b][0:2] = [round(v, 6) for v in poses[b][:2]]
                    poses[a][2], poses[b][2] = (
                        angle_to(poses[a], poses[b]),
                        angle_to(poses[b], poses[a]),
                    )
        # Ease the transition into a new facing, without changing positional timing.
        if motion != "wait":
            ease = min(1, u * counts)
            for i in indices:
                poses[i][2] = blend_angle(initial[i][2], poses[i][2], ease)
        frames.append(
            {
                "count": round(u * counts, 6),
                "poses": [[round(v, 5) for v in p] for p in poses],
                "hands": hands,
            }
        )
    return frames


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
    progressive = formation.startswith("duple-minor")
    improper = formation.endswith("improper")
    circle = formation == "circle"
    couples = document.get("couples", 4 if progressive or circle else 2)
    if not (progressive or circle) and couples != 2:
        raise DanceError("two-couple formations require couples: 2")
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
            if circle and definition["motion"] not in (
                "circle",
                "set",
                "turn",
                "back-to-back",
                "wait",
            ):
                raise DanceError(f"{name} requires a longways or two-couple set")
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
    directions = {c: 1 if c % 2 == 0 else -1 for c in range(couples)}
    for c in range(couples):
        for member, role in enumerate(("men", "women")):
            i = len(dancers)
            x = (-80 if member == 0 else 80) * (-1 if improper and c % 2 == 0 else 1)
            dancers.append(
                {
                    "id": f"{c + 1}{'M' if member == 0 else 'W'}",
                    "couple": c,
                    "role": role,
                    "partner": i + 1 if member == 0 else i - 1,
                }
            )
            if circle:
                # Keep neighboring dancers 100 units apart at any circle size.
                radius = 50 / sin(pi / (2 * couples))
                theta = -pi / 2 - (i - 0.5) * pi / couples
                point = [radius * cos(theta), radius * sin(theta)]
                poses.append([*point, angle_to(point, [0, 0])])
            else:
                poses.append([x, c * 160, 90 if x < 0 else 270])
    frames = [{"count": 0, "poses": deepcopy(poses), "hands": []}]
    events, cues, warnings = [], [], []
    longways_groups = []
    calling = {
        "profile": "concise",
        "fade-after": 4,
        "speech-rate": 180,
        **document.get("calling", {}),
    }
    for repetition in range(repeats):
        # Resolve grouping from physical positions; never teleport dancers to implement progression.
        order = sorted(range(couples), key=lambda c: (poses[2 * c][1] + poses[2 * c + 1][1]) / 2)
        groups, active_couples = [], set()
        if progressive:
            for a, b in itertools.pairwise(order):
                if directions[a] == 1 and directions[b] == -1:
                    groups.append([2 * a, 2 * a + 1, 2 * b, 2 * b + 1])
                    active_couples.update((a, b))
        else:
            groups = [list(range(2 * couples))]
            active_couples = set(range(couples))
        waiting = [[2 * c, 2 * c + 1] for c in order if c not in active_couples]
        if progressive:
            # In floor order, each group is a hands four or a couple waiting out.
            longways_groups.append(sorted(groups + waiting, key=lambda g: order.index(g[0] // 2)))
        before = deepcopy(poses)
        waiting_progress = 0
        for index, (name, definition, params, section, offset) in enumerate(score):
            start = repetition * cycle + offset
            if definition["motion"] == "changes" and params["counts"] / params["changes"] < 2:
                raise DanceError(f"{name}: allow at least two counts per change")
            try:
                # End effects run against the round's original positions, even across short figures.
                local = motion_frames(definition["motion"], params, poses, dancers, groups, samples)
                if improper and waiting:
                    for frame in local:
                        t = min(1, (waiting_progress + frame["count"]) / 8)
                        for a, b in waiting:
                            centre = [(before[a][0] + before[b][0]) / 2, before[a][1]]
                            frame["poses"][a][:2] = [
                                round(v, 5) for v in rotate(before[a], centre, pi * t)
                            ]
                            frame["poses"][b][:2] = [
                                round(v, 5) for v in rotate(before[b], centre, pi * t)
                            ]
                            frame["poses"][a][2] = angle_to(frame["poses"][a], frame["poses"][b])
                            frame["poses"][b][2] = angle_to(frame["poses"][b], frame["poses"][a])
                    waiting_progress += params["counts"]
            except DanceError as exc:
                raise DanceError(f"Round {repetition + 1}, {section}, {name}: {exc}") from exc
            poses = deepcopy(local[-1]["poses"])
            for frame in local[1:]:
                frame["count"] = round(frame["count"] + start, 6)
                frames.append(frame)
            event = {
                "figure": name,
                "parameters": deepcopy(params),
                "section": section,
                "round": repetition + 1,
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
                a, b = group[0] // 2, group[2] // 2
                for c, target in [(a, before[2 * b][1]), (b, before[2 * a][1])]:
                    for i in (2 * c, 2 * c + 1):
                        expected_x = before[i][0]
                        if not close(poses[i], [expected_x, target]):
                            raise DanceError(
                                f"Round {repetition + 1}: progression failed for {dancers[i]['id']}; "
                                "the choreography must exchange the couples' rows and preserve sides"
                            )
            for a, b in waiting:
                directions[a // 2] *= -1
                if abs(poses[a][1] - before[a][1]) > 0.01 or abs(poses[b][1] - before[b][1]) > 0.01:
                    raise DanceError("Waiting couples must remain at their end of the set")
        elif any(not close(a, b) for a, b in zip(poses, before)):
            raise DanceError("Fixed-set sequence does not return dancers to their starting places")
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
            "dancers": dancers,
            "longways-groups": longways_groups,
            "sections": section_info,
            "events": events,
            "cues": cues,
            "frames": frames,
        },
        warnings,
    )
