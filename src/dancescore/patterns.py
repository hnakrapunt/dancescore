"""Floor geometry for longways sets and traveling circles. Angles use SVG axes."""

from itertools import pairwise
from math import atan2, cos, degrees, hypot, pi, sin

from .library import DanceError


def angle_to(a, b):
    return degrees(atan2(b[0] - a[0], a[1] - b[1])) % 360


def blend_angle(a, b, t):
    return (a + ((b - a + 180) % 360 - 180) * t) % 360


def rotate(point, centre, radians):
    x, y = point[0] - centre[0], point[1] - centre[1]
    return [
        centre[0] + x * cos(radians) - y * sin(radians),
        centre[1] + x * sin(radians) + y * cos(radians),
    ]


def both_hands(hands, a, b):
    hands.extend([[a, b, "left", "right"], [a, b, "right", "left"]])


def down_and_back(poses, hands, slots, style, u):
    # Narrow before passing between the twos, then widen again at home.
    t = 1 - abs(2 * u - 1)
    slip = style == "slip"
    for side, i in zip((-1, 1), slots[:2]):
        poses[i][0] -= side * 51 * sin(min(1, 2 * t) * pi / 2)
        poses[i][1] += (164 if slip else 208) * t
        if slip:
            poses[i][2] = -side * 90
        else:
            poses[i][2] = 180 + side * 180 * min(1, max(0, 8 * u - 3.5))
    if slip:
        both_hands(hands, *slots[:2])
    else:
        grips = ("left", "right") if u < 0.5 else ("right", "left")
        hands.append([*slots[:2], *grips])


def line_around(poses, hands, slots, line, u):
    """Each follower takes the leader's track one row behind, including on the bends."""
    side = 1 if line == "women" else -1
    moving = slots[1::2] if side == 1 else slots[::2]
    radius, length = 120, 320
    half = length + pi * radius
    for row, i in enumerate(moving):
        distance = (2 * half * u - row * 160) % (2 * half)
        returning = distance >= half
        t = distance % half
        theta = min(pi, t / radius)
        x = radius * cos(theta)
        y = -radius * sin(theta) + max(0, t - pi * radius)
        if returning:
            x, y = -x, length - y
        poses[i] = [side * (x - 40), y, -side * degrees(theta) + 180 * returning]
    hands.extend([a, b, "right", "left"] for a, b in pairwise(moving))


def half_poussette(poses, hands, slots, top_man, u):
    # The two couples translate as units on opposite sides of the center line.
    sign = 1 if top_man == "forward" else -1
    for direction, row in [(1, slots[:2]), (-1, slots[2:])]:
        for i, heading in zip(row, (90, 270)):
            poses[i][0] += direction * sign * 122 * sin(pi * u)
            poses[i][1] += direction * 80 * (1 - cos(pi * u))
            poses[i][2] = heading
        both_hands(hands, *row)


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


def cross_and_cast(poses, hands, slots, u):
    a, b, c, d = slots
    t = min(1, 2 * u)
    for side, i in [(-1, a), (1, b)]:
        poses[i][0] = side * 80 * (1 - 2 * t)
        poses[i][1] += side * 32 * sin(pi * t)
        poses[i][2] = -side * 90
    if u > 0.5:
        cast(poses, hands, [b, a, c, d], {"direction": "down", "return": False}, 2 * u - 1)


def lead_up_and_cast(poses, hands, slots, u):
    # The two standing couples have moved up during the two preceding crosses.
    for side, i in zip((-1, 1), slots[-2:]):
        theta = 2 * pi * u
        poses[i][0] = side * (80 - 54 * sin(theta))
        poses[i][1] -= 222 * (1 - cos(theta))
        poses[i][2] = angle_to((0, 0), (-side * 54 * cos(theta), -222 * sin(theta)))
    if u < 0.46:
        hands.append([*slots[-2:], "right", "left"])


MIXERS = {
    "circle-mixer": {"branle-double", "six-singles", "pass-in-front"},
    "double-circle-mixer": {"promenade-turn", "balance", "trade-sides", "turn-under"},
}


def promenade_place(couple, couples, member):
    angle = -pi / 2 - couple * 2 * pi / couples
    radius = 52 / sin(pi / couples) + 48 + (96 if member else 0)
    return [radius * cos(angle), radius * sin(angle), degrees(angle)]


def branle(poses, hands, pairs, motion, params, u):
    pitch = pi / len(pairs)
    ring = [i for pair in pairs for i in pair]
    if motion == "pass-in-front":
        for man, woman in pairs:
            # Move in front of the current partner and out to the next man's right.
            point = rotate(poses[woman], (0, 0), 2 * pitch * u)
            scale = 1 - 50 * sin(pi * u) / hypot(*point)
            poses[woman][:2] = [v * scale for v in point]
            # Turn in to meet hands, then open out toward the next partner.
            poses[woman][2] = angle_to(poses[woman], (0, 0)) - 360 * u
            if 0.18 < u < 0.82:
                both_hands(hands, man, woman)
        return
    singles = motion == "six-singles"
    steps = 6 if singles else 2
    # Each step closes before the next weight transfer.
    travel = steps * u - sin(2 * pi * steps * u) / (2 * pi)
    angle = travel * pitch / 2 * (1 if params.get("direction", "left") == "left" else -1)
    for index, i in enumerate(ring):
        poses[i][:2] = rotate(poses[i], (0, 0), angle)
        glance = (1 if index % 2 == 0 else -1) * 50 * sin(6 * pi * u) if singles else 0
        poses[i][2] = angle_to(poses[i], (0, 0)) + glance
        hands.append([i, ring[index - 1], "left", "right"])


def promenade(poses, hands, pairs, motion, params, u):
    pitch = 2 * pi / len(pairs)
    for man, woman in pairs:
        inside = hypot(*poses[man][:2]) < hypot(*poses[woman][:2])
        if motion in ("trade-sides", "turn-under") and inside != (motion == "trade-sides"):
            raise DanceError("Trade sides from men inside, then turn under from women inside")
        for i, sign in [(man, 1), (woman, -1)]:
            x, y, facing = poses[i]
            radius, angle = hypot(x, y), atan2(y, x)
            if motion == "promenade-turn":
                direction = 1 if params["direction"] == "out" else -1
                angle -= direction * 2 * pitch * u
                turn = min(1, max(0, 8 * u - 3.5))
                facing = (
                    degrees(angle) + (0 if direction == 1 else 180) + direction * sign * 180 * turn
                )
            elif motion == "balance":
                radius += sign * (1 if inside else -1) * 22 * sin(pi * u) ** 2
            elif motion == "trade-sides":
                angle += sign * 46 * sin(pi * u) / radius
                radius += sign * 48 * (1 - cos(pi * u))
                if i == woman:
                    facing -= 360 * u
            else:
                angle -= sign * pitch * u / 2
                radius -= sign * 48 * (1 - cos(pi * u))
                facing = degrees(angle) + (360 * u if i == woman else 0)
            poses[i] = [radius * cos(angle), radius * sin(angle), facing]
        if motion == "turn-under" and u > 0.55:
            continue
        if motion == "trade-sides" and 0.2 < u < 0.8:
            continue
        right = inside
        if motion == "promenade-turn":
            right = (params["direction"] == "out") == (u < 0.5)
        if motion == "trade-sides" and u > 0.5:
            right = False
        hands.append([man, woman, "right" if right else "left", "left" if right else "right"])
