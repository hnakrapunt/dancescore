"""A still picture of a dance: which moment best stands for it, and that moment drawn small."""

from collections import Counter
from html import escape
from itertools import combinations
from math import atan2, cos, degrees, dist, hypot, radians, sin

from .compiler import figure_paths
from .outputs import PALETTE
from .paths import movers, remaining, tracks

SHOULDERS, DEPTH, HEAD = 72, 44, 16  # a dancer as the player draws one, at floor scale
ARM = 30  # how far from a dancer's center the shoulder an arm starts at is, as in the player
ROOM = 34  # the room a path leaves for its arrowhead behind the dancer it runs to
MARGIN = 62
FRAME = 4, 3  # the shape of the frame a library card shows a thumbnail in
REACH, APART = 100, 130  # two dancers this near could take hands; this far, they are not together


def frames_of(data, event):
    end = event["start"] + event["counts"]
    return [frame for frame in data["frames"] if event["start"] <= frame["count"] <= end]


def meetings(data, event):
    """The pairs of dancers a figure brings within reach who did not start it there. A ring
    walking round brings none. A reel, a chain or a change of partners brings many."""
    frames = frames_of(data, event)

    def within(frame, reach):
        return {
            (i, j)
            for (i, a), (j, b) in combinations(enumerate(frame["poses"]), 2)
            if dist(a[:2], b[:2]) < reach
        }

    met = set().union(*(within(frame, REACH) for frame in frames[::2]))
    return met - within(frames[0], APART)


def defining_moment(data, weight=lambda figure: 1):
    """The count that best stands for a dance in one still picture.

    The figure is the one that brings the most dancers to someone new, times whatever `weight`
    the caller gives it; of two that tie, the one whose paths cover more floor. Within it, the
    moment is early enough to leave most of the way still to draw, and is the one where the most
    hands are joined and the dancers have best left their places."""
    form = [event for event in data["events"] if event["round"] == 1]

    def reach(path):
        xs, ys = zip(*path)
        return hypot(max(xs) - min(xs), max(ys) - min(ys))

    def character(pair):
        event, paths = pair
        return len(meetings(data, event)) * weight(event["figure"]), sum(map(reach, paths))

    event, _ = max(zip(form, figure_paths(data)), key=character)
    frames = frames_of(data, event)
    first = frames[0]["poses"]

    def telling(frame):
        moved = sum(min(dist(a[:2], b[:2]), 120) for a, b in zip(first, frame["poses"]))
        return 60 * len(frame["hands"]) + moved

    early = frames[len(frames) // 5 : len(frames) * 11 // 20 + 1]
    return max(early, key=telling)["count"]


def defining_moments(dances, kind=lambda figure: figure):
    """A moment for each dance of a collection, by name, chosen so the pictures tell the
    dances apart. A figure counts for less the more of the dances have it, since what most
    share defines none. It counts for less again once an earlier dance's picture shows a
    movement of the same `kind`, so two dances seldom get the same picture."""
    use = Counter(
        figure for data in dances.values() for figure in {e["figure"] for e in data["events"]}
    )
    shown = Counter()
    moments = {}
    for name, data in dances.items():
        count = defining_moment(data, lambda figure: 1 / (use[figure] * (1 + shown[kind(figure)])))
        shown[kind(figure_at(data, count)["figure"])] += 1
        moments[name] = count
    return moments


def figure_at(data, count):
    return next(e for e in data["events"] if e["start"] <= count <= e["start"] + e["counts"])


def thumbnail(data, count, frame=FRAME):
    """The floor at `count` as a small SVG: the dancers, the hands they hold, and where each
    goes in the rest of the figure, drawn as the player draws it at that moment: a dancer who
    follows another shows the path as far as them, so no path runs over another. A longways set of minor sets shows its first one, which is
    the whole pattern at twice the size. The floor lies on its side, up the hall to the left as
    in the player, where that draws it larger in a frame of the given proportions. Colors other than the couples'
    follow the page's text."""
    event = figure_at(data, count)
    whole = frames_of(data, event)
    frames = [frame for frame in whole if frame["count"] >= count]
    now, at = frames[0], len(whole) - len(frames)
    inks = [PALETTE[dancer["couple"] % len(PALETTE)] for dancer in data["dancers"]]
    minor = data["longways-groups"]
    shown = set(minor[0][0]) if minor else set(range(len(inks)))
    moves = tracks(data, event)
    cuts = {path["dancer"]: path["cut"] for path in event.get("paths", [])}

    def way(i):
        """The path of `i` from now to where the player ends it."""
        track = [frame[i] for frame in moves]
        left, last = remaining(track), len(track) - 1
        cut = cuts[i][at] if i in cuts else last
        whole, part = min(last, int(cut)), cut % 1
        reach = left[whole] - (left[whole] - left[min(last, whole + 1)]) * part
        # A path that stops at the dancer in front leaves room there for its arrowhead.
        tip = min(reach + ROOM * min(1, (last - cut) / 6), left[min(last, at + 1)])
        kept = [point for point, togo in zip(track[at:], left[at:]) if togo > tip]
        before = next((k for k in range(at, last) if left[k + 1] <= tip), None)
        if before is None or left[at] - tip < 4:
            return []
        step = left[before] - left[before + 1]
        along = (left[before] - tip) / step if step else 0
        return [*kept, [a + (b - a) * along for a, b in zip(track[before], track[before + 1])]]

    ways = {i: way(i) for i in sorted(shown.intersection(movers(moves, event)))}
    points = [frame["poses"][i][:2] for frame in frames for i in shown]
    left, top = (min(p[axis] for p in points) - MARGIN for axis in (0, 1))
    right, bottom = (max(p[axis] for p in points) + MARGIN for axis in (0, 1))
    width, height = right - left, bottom - top
    across, down = frame
    sideways = min(across / height, down / width) > min(across / width, down / height)
    box = (top, -right, height, width) if sideways else (left, top, width, height)

    def ahead(way, ink):
        before = next((p for p in reversed(way) if dist(p, way[-1]) > 4), None)
        if not before:
            return ""
        tip = way[-1]
        turn = degrees(atan2(tip[1] - before[1], tip[0] - before[0]))
        line = " ".join(f"{x:.0f},{y:.0f}" for x, y in way)
        return (
            f'<polyline points="{line}" stroke="{ink}" stroke-dasharray="3 13"/>'
            f'<path d="M0-13 22 0 0 13Z" fill="{ink}" stroke="none" '
            f'transform="translate({tip[0]:.0f} {tip[1]:.0f}) rotate({turn:.0f})"/>'
        )

    def shoulder(dancer, hand):
        x, y, facing = now["poses"][dancer]
        reach = -ARM if hand == "left" else ARM
        return x + reach * cos(radians(facing)), y + reach * sin(radians(facing))

    def held(i, j, mine, theirs):
        (ax, ay), (bx, by) = shoulder(i, mine), shoulder(j, theirs)
        return f'<line x1="{ax:.0f}" y1="{ay:.0f}" x2="{bx:.0f}" y2="{by:.0f}"/>'

    def body(dancer, pose, ink):
        x, y, facing = pose
        shape = (
            f'<rect x="{-SHOULDERS / 2}" y="{-DEPTH / 2}" width="{SHOULDERS}" height="{DEPTH}" rx="2"/>'
            if dancer["role"] == "men"
            else f'<ellipse rx="{SHOULDERS / 2}" ry="{DEPTH / 2}"/>'
        )
        return (
            f'<g fill="{ink}" transform="translate({x:.0f} {y:.0f}) rotate({facing % 360:.0f})">'
            f'<circle cy="{-DEPTH / 2}" r="{HEAD}"/>{shape}</g>'
        )

    return (
        f'<svg viewBox="{" ".join(f"{edge:.0f}" for edge in box)}" '
        f'role="img" aria-label="{escape(data["title"])}: {escape(event["call"])}">'
        f'<g transform="rotate({-90 if sideways else 0})">'
        '<g fill="none" stroke-width="7" stroke-linecap="round" stroke-linejoin="round">'
        + "".join(ahead(way, inks[i]) for i, way in ways.items() if way)
        + '</g><g stroke="currentColor" stroke-width="4" stroke-linecap="round">'
        + "".join(held(*hold[:4]) for hold in now["hands"] if set(hold[:2]) <= shown)
        + '</g><g stroke="currentColor" stroke-width="3.4">'
        + "".join(body(data["dancers"][i], now["poses"][i], inks[i]) for i in sorted(shown))
        + "</g></g></svg>"
    )
