"""Expand figures into one explicit, sampled choreography and cue timeline."""

import itertools
import re
from bisect import bisect_left
from copy import deepcopy
from dataclasses import dataclass
from math import atan2, ceil, cos, dist, hypot, pi, sin
from pathlib import Path

from jsonschema import Draft7Validator

from .library import FORMATIONS, DanceError, Library, load_yaml
from .patterns import (
    ABREAST,
    ALLEY,
    FACING,
    LINE,
    MIXERS,
    PASSING,
    REEL,
    THREE,
    TOUCHING,
    advance_and_retire,
    angle_to,
    arch_and_under,
    blend_angle,
    both_hands,
    branle,
    cast,
    cast_off_and_arch,
    chain,
    circle_ring,
    cross_and_cast,
    down_and_back,
    ease,
    half_poussette,
    lead_up_and_cast,
    line_around,
    line_of_four_down,
    mixer_ring,
    outside_and_back,
    pass_through,
    promenade,
    promenade_place,
    reel_of_three,
    reel_the_set,
    rotate,
    sashay_the_set,
    swell,
    swing,
    window,
)
from .schema import dance_schema

# How far standing corners ease back while the other corners turn in the middle of the set.
CORNER_ROOM = 20
# How far each of two neighboring couples waiting out moves away to turn past the other.
WAITING_ROOM = 24
# Motions the top couple dances with the whole set.
WHOLE_SET = ("sashay-the-set", "reel-the-set", "cast-off-and-arch")
# Longways sets danced as one, where the top couple finishes at the bottom.
WHOLE_SETS = ("three-couple-proper", "longways-proper")
# Motions danced by two dancers together.
PAIRED = ("swing", "clap", "double-and-back", "turn", "back-to-back", "set", "changes")
# Motions whose dancers hardly leave their places.
IN_PLACE = (
    "set",
    "clap",
    "balance",
    "turn-single",
    "corner-set",
    "forward-and-back",
    "advance-and-retire",
)
# The farthest a standing dancer steps aside to let others pass.
STEP_ASIDE = 48
# Motions danced by a line of three.
THREES = ("reel-of-three", "advance-and-retire", "pass-through")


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


def pairs(dancers, indices):
    by_couple = {}
    for i in indices:
        by_couple.setdefault(dancers[i]["couple"], []).append(i)
    if any(len(p) != 2 for p in by_couple.values()):
        raise DanceError("Partner figure requires both members of each couple")
    return list(by_couple.values())


def lines_of_three(dancers, poses, group):
    """Each line of three in a set of two that face each other: its middle dancer, then the
    partners on the right and left, with the ways along the line to the right and forward."""
    by_three = {}
    for i in group:
        by_three.setdefault(dancers[i]["couple"], []).append(i)
    if len(by_three) != 2 or any(len(three) != 3 for three in by_three.values()):
        raise DanceError("Figure requires two lines of three facing each other")
    centre = [sum(poses[i][axis] for i in group) / len(group) for axis in (0, 1)]
    lines = []
    for three in by_three.values():
        middle = min(three, key=lambda i: sum(dist(poses[i][:2], poses[j][:2]) for j in three))
        x, y = poses[middle][:2]
        travel = dist((x, y), centre)
        if travel < 1:
            raise DanceError("Figure requires two lines of three facing each other")
        forward = [(centre[0] - x) / travel, (centre[1] - y) / travel]
        along = [-forward[1], forward[0]]
        ends = sorted(
            (i for i in three if i != middle),
            key=lambda i: -sum((poses[i][k] - poses[middle][k]) * along[k] for k in (0, 1)),
        )
        if any(
            not close(poses[i], [v + side * THREE * a for v, a in zip((x, y), along)])
            for i, side in zip(ends, (1, -1))
        ):
            raise DanceError("Figure requires two lines of three facing each other")
        lines.append(
            {
                "dancers": [middle, *ends],
                "middle": [x, y],
                "along": along,
                "forward": forward,
                "travel": 2 * travel,
            }
        )
    return lines


def taking_part(motion, frames):
    """The dancers who dance a figure. The others stand, or step aside and back to let it pass."""
    first, last = frames[0]["poses"], frames[-1]["poses"]
    held = {i for frame in frames for a, b, *_ in frame["hands"] for i in (a, b)}

    def dances(i):
        reach = max(dist(frame["poses"][i][:2], first[i][:2]) for frame in frames)
        return reach > 0 and (
            motion in IN_PLACE or i in held or reach > STEP_ASIDE or not close(first[i], last[i])
        )

    return [i for i in range(len(first)) if dances(i)]


def close(a, b):
    return hypot(a[0] - b[0], a[1] - b[1]) < 0.01


def square_slots(poses, group, require_partners=False, dancers=None):
    if len(group) != 4:
        raise DanceError("Figure requires a four-person set")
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


def set_lines(poses, indices, dancers, width=80):
    """Couples across from each other in two lines, top row first, as [left, right] pairs."""
    ordered = sorted(indices, key=lambda i: (round(poses[i][1], 2), poses[i][0]))
    rows = [ordered[n : n + 2] for n in range(0, len(ordered), 2)]
    top = poses[ordered[0]][1]
    for n, row in enumerate(rows):
        if (
            len(row) != 2
            or dancers[row[0]]["couple"] != dancers[row[1]]["couple"]
            or not close(poses[row[0]], [-width, top + 160 * n])
            or not close(poses[row[1]], [width, top + 160 * n])
        ):
            raise DanceError("Figure requires partners across from each other in two lines")
    return rows


def head_and_lines(params, initial, indices, dancers):
    """The couple dancing a whole-set figure, and the lines they dance it with."""
    if params.get("path") == "up":
        after_reel = DanceError(
            "Figure requires the head couple in the middle below the foot of the set"
        )
        head = sorted((i for i in indices if abs(initial[i][0]) < 80), key=lambda i: initial[i][0])
        if len(head) != 2:
            raise after_reel
        try:
            lines = set_lines(initial, [i for i in indices if i not in head], dancers, 80 + ALLEY)
        except DanceError:
            raise after_reel from None
        below = initial[lines[-1][0]][1] + 80
        if any(not close(initial[i], [side * REEL, below]) for side, i in zip((-1, 1), head)):
            raise after_reel
    else:
        head, *lines = set_lines(initial, indices, dancers)
    if not lines:
        raise DanceError("Figure requires at least two couples")
    return head, lines


def motion_frames(motion, params, initial, dancers, groups, samples=8):
    """Render native geometric primitives; library supplies all wording and defaults."""
    counts = params["counts"]
    indices = [i for g in groups for i in g]
    mixer = any(motion in motions for motions in MIXERS.values())
    if mixer and any(len(g) != 2 for g in groups):
        raise DanceError("Figure requires partners side by side around a circle")
    who = params.get("with", "partner")
    threes = (
        [line for g in groups for line in lines_of_three(dancers, initial, g)]
        if motion in THREES or who.endswith("-partner")
        else []
    )
    partner_pairs = (
        groups if mixer else pairs(dancers, indices) if motion in PAIRED and not threes else []
    )
    if threes:
        partner_pairs = [
            [line["dancers"][0], line["dancers"][1 if who == "right-partner" else 2]]
            for line in threes
        ]
    elif who != "partner":
        # Within each hands four: the two on each side of the set, or the two men or women.
        if any(len(g) != 4 for g in groups):
            raise DanceError(f"A figure with {who} requires hands four")
        partner_pairs = [
            pair
            for g in groups
            for pair in (
                [[i for i in g if (initial[i][0] < 0) == left] for left in (True, False)]
                if who == "neighbor"
                else [[i for i in g if dancers[i]["role"] == who]]
            )
        ]
        if any(len(pair) != 2 for pair in partner_pairs):
            raise DanceError(f"Figure requires two {who}s to dance together")
    if motion == "swing" and any(
        dancers[a]["role"] == dancers[b]["role"] for a, b in partner_pairs
    ):
        raise DanceError("A swing requires a man and a woman")
    if motion == "chain" and any(
        len(g) != 4
        or sorted((initial[i][0] < 0, dancers[i]["role"]) for i in g)
        != [(False, "men"), (False, "women"), (True, "men"), (True, "women")]
        for g in groups
    ):
        raise DanceError("A chain requires a man and a woman on each side of the set")
    centres = {
        tuple(g): [sum(initial[i][axis] for i in g) / len(g) for axis in (0, 1)] for g in groups
    }
    changes = []
    squares = []
    waiting = []

    def give_way(poses, standing, centre, amount):
        """Standing corners ease away from the middle while the others turn or pass there."""
        for i in standing:
            out = [v - c for v, c in zip(initial[i], centre)]
            poses[i][:2] = [v + amount * d / hypot(*out) for v, d in zip(initial[i], out)]

    if motion in (
        "cast",
        "corner-cross",
        "corner-turn",
        "corner-set",
        "down-and-back",
        "star",
        "turn-single",
        "outside-and-back",
        "line-of-four-down",
    ):
        partners = motion in ("cast", "down-and-back", "outside-and-back", "line-of-four-down")
        squares = [square_slots(initial, g, partners, dancers) for g in groups]
    if motion == "arch-and-under":
        lines = [sorted(g, key=lambda i: initial[i][0]) for g in groups]
        if any(
            len(line) != 4
            or any(
                not close(initial[i], [x, initial[line[0]][1]])
                for i, x in zip(line, (-LINE, -ABREAST / 2, ABREAST / 2, LINE))
            )
            for line in lines
        ):
            raise DanceError("Figure requires a line of four across the set")
    if motion == "half-poussette" and all(len(g) == 4 for g in groups):
        squares = [square_slots(initial, g, True, dancers) for g in groups]
    elif motion in ("line-around", "half-poussette", "cross-and-cast", "lead-up-and-cast"):
        rows = sorted(indices, key=lambda i: (round(initial[i][1], 2), initial[i][0]))
        if len(rows) != 6 or any(
            not close(initial[i], [80 if n % 2 else -80, 160 * (n // 2)])
            for n, i in enumerate(rows)
        ):
            raise DanceError("Figure requires three couples in longways places")
        selected = rows[:4] if params.get("rows") == "top" else rows[2:]
        squares = [selected]
    if motion in ("corner-turn", "corner-set"):
        diagonals = [
            (g[0], g[3]) if params["corners"] == "first" else (g[1], g[2]) for g in squares
        ]
        if motion == "corner-turn":
            motion = "turn"
            partner_pairs = diagonals
            waiting = [
                (set(slots) - set(pair), centres[tuple(g)])
                for g, slots, pair in zip(groups, squares, diagonals)
            ]
            params = {**params, "direction": "right", "hands": "both"}
    if motion in WHOLE_SET:
        head, lines = head_and_lines(params, initial, indices, dancers)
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
        if motion in MIXERS["circle-mixer"]:
            branle(poses, hands, groups, motion, params, u)
        elif motion in MIXERS["double-circle-mixer"]:
            promenade(poses, hands, groups, motion, params, u)
        elif motion == "reel-of-three":
            for line in threes:
                reel_of_three(poses, line, params["shoulder"], u)
        elif motion == "advance-and-retire":
            for line in threes:
                advance_and_retire(poses, hands, line, params["distance"], u)
        elif motion == "pass-through":
            for line in threes:
                pass_through(poses, line, u)
        elif motion == "line-around":
            line_around(poses, hands, rows, params["line"], u)
        elif motion == "half-poussette":
            for slots in squares:
                half_poussette(poses, hands, slots, params["top-man"], u)
        elif motion == "cross-and-cast":
            cross_and_cast(poses, hands, selected, u)
        elif motion == "lead-up-and-cast":
            lead_up_and_cast(poses, hands, rows, u)
        elif motion == "sashay-the-set":
            sashay_the_set(poses, hands, head, lines, params["path"], u)
        elif motion == "reel-the-set":
            reel_the_set(poses, hands, head, lines, u)
        elif motion == "cast-off-and-arch":
            cast_off_and_arch(poses, hands, head, lines, u)
        elif motion == "corner-set":
            for a, b in diagonals:
                dx, dy = initial[b][0] - initial[a][0], initial[b][1] - initial[a][1]
                along = 0.24 * sin(pi * u) ** 2
                side = 0.055 * sin(4 * pi * u) if u < 0.5 else 0
                for i, j, sign in [(a, b, 1), (b, a, -1)]:
                    poses[i] = [
                        initial[i][0] + sign * (dx * along - dy * side),
                        initial[i][1] + sign * (dy * along + dx * side),
                        angle_to(initial[i], initial[j]),
                    ]
        elif motion == "double-and-back":
            direction = -1 if params["direction"] == "up" else 1
            for a, b in partner_pairs:
                left, right = sorted((a, b), key=lambda i: initial[i][0])
                for i in (left, right):
                    poses[i][1] += direction * 80 * sin(pi * u)
                    poses[i][2] = blend_angle(
                        0 if direction < 0 else 180, 90 if i == left else 270, max(0, 8 * u - 7)
                    )
                hands.append(
                    [left, right, "right", "left"]
                    if direction < 0
                    else [left, right, "left", "right"]
                )
        elif motion == "outside-and-back":
            for slots in squares:
                outside_and_back(poses, slots, u)
        elif motion == "line-of-four-down":
            for slots in squares:
                line_of_four_down(poses, hands, slots, u)
        elif motion == "arch-and-under":
            for line in lines:
                arch_and_under(poses, hands, line, u)
        elif motion == "swing":
            for a, b in partner_pairs:
                lady = a if dancers[a]["role"] == "women" else b
                swing(poses, hands, initial, (a, b), lady, counts, params["balance"], u)
        elif motion == "chain":
            for g in groups:
                by_role = {
                    role: [i for i in g if dancers[i]["role"] == role] for role in ("women", "men")
                }
                chain(poses, hands, initial, by_role["women"], by_role["men"], u)
        elif motion == "star":
            sign = 1 if params["hand"] == "right" else -1
            for group, slots in zip(groups, squares):
                centre = centres[tuple(group)]
                for i in slots:
                    point = rotate(initial[i], centre, sign * 2 * pi * params["turns"] * u)
                    poses[i][:2] = [
                        c + (v - c) * (1 - 0.32 * sin(pi * u)) for c, v in zip(centre, point)
                    ]
                    poses[i][2] = angle_to(poses[i], centre) - sign * 70
                for a, b in [(slots[0], slots[3]), (slots[1], slots[2])]:
                    hands.append([a, b, params["hand"], params["hand"]])
        elif motion == "turn-single":
            sign = 1 if params["direction"] == "right" else -1
            for group in groups:
                centre = centres[tuple(group)]
                for i in group:
                    pivot = [x + 0.19 * (x - c) for x, c in zip(initial[i], centre)]
                    poses[i][:2] = rotate(initial[i], pivot, sign * 2 * pi * u)
                    poses[i][2] = initial[i][2] + sign * 360 * u
        elif motion == "down-and-back":
            for slots in squares:
                down_and_back(poses, hands, slots, params["style"], u)
        elif motion == "clap":
            for a, b in partner_pairs:
                for i, j in [(a, b), (b, a)]:
                    poses[i][2] = angle_to(initial[i], initial[j])
                    poses[i][0] += (
                        4 * sin(4 * pi * u) ** 2 * (1 if initial[j][0] > initial[i][0] else -1)
                    )
        elif motion == "cast":
            for slots in squares:
                cast(poses, hands, slots, params, u)
        elif motion == "corner-cross":
            for group, slots in zip(groups, squares):
                a, b = (
                    (slots[0], slots[3]) if params["corners"] == "first" else (slots[1], slots[2])
                )
                room = 8 * window(u, 0.1, 0.36, 0.64, 0.9)
                give_way(poses, set(slots) - {a, b}, centres[tuple(group)], room)
                for i, j in [(a, b), (b, a)]:
                    dx, dy = initial[j][0] - initial[i][0], initial[j][1] - initial[i][1]
                    offset = ABREAST / 2 / hypot(dx, dy) * swell(u)
                    poses[i][0] += u * dx + offset * dy
                    poses[i][1] += u * dy - offset * dx
                    # Having passed by the right shoulder, each turns right, toward the other,
                    # to face back across.
                    poses[i][2] = (angle_to(initial[i], initial[j]) + 180 * ease(4 * u - 3)) % 360
        elif motion == "circle":
            theta = 2 * pi * params["turns"] * u * (1 if params["direction"] == "left" else -1)
            for g in groups:
                centre = centres[tuple(g)]
                ring = sorted(
                    g, key=lambda i: atan2(initial[i][1] - centre[1], initial[i][0] - centre[0])
                )
                # A set that does not stand in a ring rounds out into one as it circles.
                reach = [dist(initial[i][:2], centre) for i in ring]
                turn = [atan2(initial[i][1] - centre[1], initial[i][0] - centre[0]) for i in ring]
                step = 2 * pi / len(ring)
                first = sum(a - k * step for k, a in enumerate(turn)) / len(ring)
                round_ = window(u, 0, 0.15, 0.85, 1)
                for k, i in enumerate(ring):
                    radius = reach[k] + (sum(reach) / len(ring) - reach[k]) * round_
                    angle = turn[k] + (first + k * step - turn[k]) * round_ + theta
                    poses[i][:2] = [
                        centre[0] + radius * cos(angle),
                        centre[1] + radius * sin(angle),
                    ]
                    poses[i][2] = angle_to(poses[i], centre)
                hands.extend([a, b, "left", "right"] for a, b in zip(ring, ring[1:] + ring[:1]))
        elif motion in ("turn", "back-to-back", "set"):
            for line in threes:
                # The partner not dancing faces the other line.
                for i in set(line["dancers"]) - {i for pair in partner_pairs for i in pair}:
                    poses[i][2] = angle_to([0, 0], line["forward"])
            for standing, centre in waiting:
                closed = min(1, min(u, 1 - u) * 8 * params["turns"])
                give_way(poses, standing, centre, CORNER_ROOM * sin(closed * pi / 2) ** 2)
            for a, b in partner_pairs:
                centre = [(initial[a][0] + initial[b][0]) / 2, (initial[a][1] + initial[b][1]) / 2]
                if motion == "turn":
                    way = 1 if params["direction"] == "right" else -1
                    theta = 2 * pi * params["turns"] * u * way
                    # Close to half the distance, or until face to face, before the adjacent
                    # pairs pass abreast. Corners keep a round turn in the middle of their set.
                    approach = min(1, min(u, 1 - u) * 8 * params["turns"])
                    apart = dist(initial[a][:2], initial[b][:2])
                    # With elbows hooked the two are side by side, shoulders touching.
                    hold, _, elbows = params["hands"].partition("-")
                    closing = max(
                        0, 1 - TOUCHING / apart if elbows else min(0.5, 1 - FACING / apart)
                    )
                    radius_scale = 1 - closing * sin(approach * pi / 2) ** 2
                    for i in (a, b):
                        point = rotate(initial[i], centre, theta)
                        poses[i][:2] = [c + (v - c) * radius_scale for v, c in zip(point, centre)]
                    if hold == "both":
                        both_hands(hands, a, b)
                    elif hold != "none":
                        hands.append([a, b, hold, hold])
                elif motion == "back-to-back":
                    for i, j in [(a, b), (b, a)]:
                        dx, dy = initial[j][0] - initial[i][0], initial[j][1] - initial[i][1]
                        along = sin(pi * u) ** 2
                        lane = -PASSING / 2 / hypot(dx, dy) * swell(2 * u)
                        side = lane * (1 if params["shoulder"] == "right" else -1)
                        poses[i][0] += along * dx - side * dy
                        poses[i][1] += along * dy + side * dx
                else:
                    for i, j in [(a, b), (b, a)]:
                        face = angle_to(initial[i], initial[j]) * pi / 180
                        offset = 10 * sin(2 * pi * u)
                        poses[i][0] += offset * cos(face)
                        poses[i][1] += offset * sin(face)
                for i, j in [(a, b), (b, a)]:
                    poses[i][2] = angle_to(
                        *((poses[i], poses[j]) if motion == "turn" else (initial[i], initial[j]))
                    )
                    if motion == "turn" and elbows:
                        # Hooked elbows turn each dancer to face the way they walk. They have
                        # turned before they close, and face each other again as they part.
                        onward = angle_to(poses[i], rotate(poses[i], centre, 0.01 * way))
                        poses[i][2] = blend_angle(poses[i][2], onward, ease(2 * approach))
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
                        lane = -PASSING / 2 / hypot(dx, dy) * swell(t)
                        offset = lane * (1 if right else -1)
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
        # Ease the transition into a new facing, without changing positional timing. This takes
        # the shorter way round, so a cast makes its own turn, which is the longer way. A swing turns as it closes.
        if motion not in ("wait", "cast", "swing"):
            turned = min(1, u * counts)
            for i in indices:
                poses[i][2] = blend_angle(initial[i][2], poses[i][2], turned)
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
                    [(0, -THREE, THREE)[member], c * 160, 180 if directions[c] == 1 else 0]
                )
                continue
            if formation == "double-circle-mixer":
                poses.append(promenade_place(c, couples, member))
            elif circle or formation == "circle-mixer":
                # Keep neighboring dancers 100 units apart at any circle size.
                radius = (mixer_ring if mixer else circle_ring)(couples)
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
            if definition["motion"] == "changes" and params["counts"] / params["changes"] < 2:
                raise DanceError(f"{name}: allow at least two counts per change")
            try:
                # End effects run against the round's original positions, even across short figures.
                local = motion_frames(definition["motion"], params, poses, dancers, groups, samples)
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
            dancing = taking_part(definition["motion"], local)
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
