"""What a dance must pass to be published: checks of the compiled dance that hold for any
choreography. The build runs them on every dance of the library, and the tests on their own."""

from functools import cache
from itertools import combinations
from math import cos, dist, pi, radians, sin
from pathlib import Path

from .compiler import compile_document, compile_file
from .library import library_of, load_yaml
from .messages import message
from .paths import stubs

SIZES = 2, 3, 6, 16  # the numbers of couples a dance for any number is also tried with

# The player's dancer at life size: a body 36 across and 22 deep (square for men, oval for
# women) with a head of radius 8 on its front edge, each inside an outline 1.7 wide. It always draws
# them at twice that.
EDGE = 0.85
HEAD = [((8 + EDGE) * cos(t), -11 + (8 + EDGE) * sin(t)) for t in (k * pi / 8 for k in range(16))]
OUTLINES = {
    "men": [(x * (18 + EDGE), y * (11 + EDGE)) for x in (-1, 1) for y in (-1, 1)] + HEAD,
    "women": [
        ((18 + EDGE) * cos(t), (11 + EDGE) * sin(t)) for t in (k * pi / 16 for k in range(32))
    ]
    + HEAD,
}
AXES = [(cos(t), sin(t)) for t in (k * pi / 36 for k in range(72))]


@cache
def reach(role, turn):
    """How far a dancer turned by `turn` extends from its center along each axis."""
    turned = [
        (x * cos(turn) - y * sin(turn), x * sin(turn) + y * cos(turn)) for x, y in OUTLINES[role]
    ]
    return [max(x * ax + y * ay for x, y in turned) for ax, ay in AXES]


def apart(a, b, roles):
    """The size at which two outlines meet, judged along axes fixed to the first dancer."""
    (ax, ay, facing), (bx, by, other) = a, b
    turn = radians(facing)
    x, y = bx - ax, by - ay
    across, along = x * cos(turn) + y * sin(turn), y * cos(turn) - x * sin(turn)
    mine, theirs = reach(roles[0], 0), reach(roles[1], radians(round((other - facing) % 360, 1)))
    return max(
        (across * ux + along * uy) / (mine[k] + theirs[k - len(AXES) // 2])
        for k, (ux, uy) in enumerate(AXES)
    )


def room(a, b, roles):
    """The largest size at which two dancers' outlines stay apart."""
    return max(apart(a, b, roles), apart(b, a, roles[::-1]))


def tightest(data):
    """The least room any two dancers have, when and between whom; none if all keep well apart."""
    roles = [dancer["role"] for dancer in data["dancers"]]
    return min(
        (
            (room(a, b, (roles[i], roles[j])), frame["count"], i, j)
            for frame in data["frames"]
            for (i, a), (j, b) in combinations(enumerate(frame["poses"]), 2)
            if dist(a[:2], b[:2]) < 90
        ),
        default=None,
    )


def crowded(data):
    """The closest two dancers come, if at the size the player draws them they overlap."""
    room, count, i, j = tightest(data) or (2, 0, 0, 0)
    if room >= 2:
        return []
    return [message("check.overlap", a=i + 1, b=j + 1, count=f"{count:g}", room=f"{room:.2f}")]


def facing_out(data):
    """Couples who stand facing out of the set while they wait out a round."""
    cycle = data["cycle-counts"]
    found = []
    for round_, places in enumerate(data["places"]):
        frame = next(f for f in data["frames"] if f["count"] >= (round_ + 0.5) * cycle)
        middle = sum(pose[1] for pose in frame["poses"]) / len(frame["poses"])
        for i, ((_, y, facing), place) in enumerate(zip(frame["poses"], places)):
            out = 0 if y < middle else 180
            if place == -1 and abs((facing - out + 180) % 360 - 180) <= 45:
                found.append(message("check.facing-out", dancer=i + 1, round=round_ + 1))
    return found


def lost_paths(data):
    """Moves in which a dancer's path is cut so short that it leads nowhere."""
    return [
        message("check.lost-path", dancer=i + 1, name=event["figure"], count=f"{event['start']:g}")
        for event in data["events"]
        if event["start"] < data["cycle-counts"]
        for i in stubs(data, event)
    ]


def problems(path):
    """Everything wrong with the dance in a file, as a list of sentences: none if it can be
    published. A dance for any number of couples must also leave room at other sizes."""
    path = Path(path).resolve()
    result = compile_file(path)
    document = load_yaml(path)
    library = library_of([path.parent / name for name in document.get("libraries", [])])
    found = [
        *result.warnings,
        *crowded(result.data),
        *facing_out(result.data),
        *lost_paths(result.data),
    ]
    formation = library.formations[document.get("formation", "two-couple-proper")]
    if "couples" not in formation:
        for couples in (size for size in SIZES if size >= library.fewest(document)):
            sized = compile_document(
                {**document, "couples": couples, "repeats": 2}, library, paths=False
            )
            found += [
                message("check.at-size", couples=couples, problem=problem)
                for problem in crowded(sized.data)
            ]
    return found
