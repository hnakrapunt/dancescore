"""Angles and easing on the floor. Angles use SVG axes: 0 is up, and they grow clockwise."""

from math import atan2, cos, degrees, pi, sin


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
    return angle_to(track(u - step), track(u + step))
