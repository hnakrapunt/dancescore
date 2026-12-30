"""Angles and easing on the floor. Angles use SVG axes: 0 is up, and they grow clockwise."""

from itertools import pairwise
from math import atan2, cos, degrees, dist, pi, sin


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
