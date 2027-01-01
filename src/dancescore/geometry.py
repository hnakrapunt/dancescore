"""Angles and easing on the floor. Angles use SVG axes: 0 is up, and they grow clockwise."""

from functools import lru_cache
from itertools import pairwise
from math import asin, atan2, cos, degrees, dist, pi, sin


def angle_to(a, b):
    return degrees(atan2(b[0] - a[0], a[1] - b[1])) % 360


@lru_cache(maxsize=4096)
def woven(start, posts, end):
    """The lines and arcs of a path from `start` round each post in turn to `end`, as each one's
    length and how to find a point along it. A post is a centre, how wide to go round it, and 1
    to go round it clockwise or -1 the other way."""
    stops = [(start, 0, 1), *posts, (end, 0, 1)]
    lines = []
    for (a, r, way), (b, s, onward) in pairwise(stops):
        apart = dist(a, b)
        # The line touches both circles, leaving the one and joining the other the way it turns.
        slant = max(-1, min(1, (way * r - onward * s) / apart)) if apart else 0
        ahead = atan2(b[1] - a[1], b[0] - a[0]) + asin(slant)
        normal = (sin(ahead), -cos(ahead))
        lines.append(
            (
                (a[0] + way * r * normal[0], a[1] + way * r * normal[1]),
                (b[0] + onward * s * normal[0], b[1] + onward * s * normal[1]),
            )
        )
    legs = []
    for k, (begin, finish) in enumerate(lines):
        if k:
            centre, r, way = posts[k - 1]
            joined = lines[k - 1][1]
            first = atan2(joined[1] - centre[1], joined[0] - centre[0])
            last = atan2(begin[1] - centre[1], begin[0] - centre[0])
            turn = way * (way * (last - first) % (2 * pi))
            legs.append((abs(turn) * r, (centre, r, first, turn)))
        legs.append((dist(begin, finish), (begin, finish)))
    return tuple(legs)


def weave(v, start, posts, end):
    """Where a dancer is at `v`, from 0 to 1, walking evenly from `start` round each of the posts
    to `end`."""
    legs = woven(tuple(start), tuple((tuple(c), r, way) for c, r, way in posts), tuple(end))
    left = min(1, max(0, v)) * sum(length for length, _ in legs)
    for length, leg in legs:
        if left <= length or leg is legs[-1][1]:
            break
        left -= length
    share = min(1, left / length) if length else 1
    if len(leg) == 2:
        (x, y), (to_x, to_y) = leg
        return x + (to_x - x) * share, y + (to_y - y) * share
    centre, r, first, turn = leg
    angle = first + turn * share
    return centre[0] + r * cos(angle), centre[1] + r * sin(angle)


def blend_angle(a, b, t):
    return (a + ((b - a + 180) % 360 - 180) * t) % 360


def rotate(point, centre, radians):
    x, y = point[0] - centre[0], point[1] - centre[1]
    return [
        centre[0] + x * cos(radians) - y * sin(radians),
        centre[1] + x * sin(radians) + y * cos(radians),
    ]


def ease(x):
    x = min(1, max(0, x))
    return x * x * (3 - 2 * x)


def window(u, start, full, until, end):
    """Rise from start to full, hold until `until`, and fall away by end."""
    return ease((u - start) / (full - start)) * (1 - ease((u - until) / (end - until)))


def swell(t):
    """A sine arch that reaches full width early, so dancers are clear before they draw level."""
    return sin(pi * t) * (1 + cos(pi * t) ** 2 / 2)


def heading(track, u, step=1e-3):
    """The way a dancer walks along `track` at moment `u`. Standing still, they face the way
    they last walked, or before they have set off, the way they are about to."""

    def moving(v):
        return dist(track(v - step), track(v + step)) > 1e-6

    def last_moving(still, walking):
        for _ in range(16):
            middle = (still + walking) / 2
            still, walking = (still, middle) if moving(middle) else (middle, walking)
        return walking

    if not moving(u):
        for sign in (-1, 1):
            reach = next(
                (r for r in (step * 2**k for k in range(1, 11)) if moving(u + sign * r)), 0
            )
            if reach:
                u = last_moving(u, u + sign * reach)
                break
    return angle_to(track(u - step), track(u + step))


def unhurried(facings, opening, most, close=()):
    """One dancer's facing at each sample, turning no more than `most` degrees from one sample
    to the next. A faster turn is begun early, so the dancer faces as written once it is made;
    one made on the first step of a figure, in `opening`, is finished late instead, so they
    stand as written when the figure begins. Half a turn goes the way the dancer turns next,
    or was turning. At the samples in `close` the dancer is beside someone and turns only as
    written, so as not to turn into them."""
    step = [0, *((b - a + 180) % 360 - 180 for a, b in pairwise(facings))]

    def drift(around):
        return sum(turn for turn in around if abs(turn) <= most)

    # The same facings counted on without wrapping, so that a turn has one way to go.
    wound = list(facings[:1])
    for k, turn in enumerate(step[1:], 1):
        if abs(turn) > 150:
            way = drift(step[k + 1 : k + 9]) or drift(step[max(0, k - 8) : k])
            if way * turn < 0:
                turn += 360 if turn < 0 else -360
        wound.append(wound[-1] + turn)

    def within(value, beside):
        return min(beside + most, max(beside - most, value))

    calm = list(wound)
    for k in range(len(calm) - 2, -1, -1):
        if k + 1 not in opening and k not in close:
            calm[k] = within(calm[k], calm[k + 1])
    for k in range(1, len(calm)):
        if k not in close:
            calm[k] = within(calm[k], calm[k - 1])
    return [round(facing % 360, 5) for facing in calm]
