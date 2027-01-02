"""Dance movements as the library describes them.

A movement names the shape of set it is danced in, which names the dancers. For each of them
it gives a formula for where they stand at every moment of the movement, another for the way
they face, and rules for the hands they hold. Nothing here knows any particular movement.
"""

import ast
import keyword
from functools import lru_cache
from itertools import pairwise
from math import (
    atan2,
    ceil,
    cos,
    degrees,
    dist,
    floor,
    hypot,
    pi,
    radians,
    sin,
    tan,
)

from .errors import DanceError
from .geometry import angle_to, blend_angle, ease, heading, rotate, swell, weave, window
from .messages import message


class V(tuple):
    """A point or an offset on the floor. Formulas add, subtract and scale them."""

    __slots__ = ()

    def __add__(self, other):
        return V((self[0] + other[0], self[1] + other[1]))

    __radd__ = __add__

    def __sub__(self, other):
        return V((self[0] - other[0], self[1] - other[1]))

    def __rsub__(self, other):
        return V((other[0] - self[0], other[1] - self[1]))

    def __mul__(self, factor):
        return V((self[0] * factor, self[1] * factor))

    __rmul__ = __mul__

    def __truediv__(self, divisor):
        return V((self[0] / divisor, self[1] / divisor))

    def __neg__(self):
        return V((-self[0], -self[1]))


# What a formula may call. Everything else it uses is a number, a point or a word.
FUNCTIONS = {
    "abs": abs,
    "angle_to": angle_to,
    "atan2": atan2,
    "blend_angle": blend_angle,
    "ceil": ceil,
    "cos": cos,
    "degrees": degrees,
    "dist": lambda a, b: dist(a[:2], b[:2]),
    "ease": ease,
    "float": float,
    "floor": floor,
    "heading": heading,
    "hypot": hypot,
    "int": int,
    "len": len,
    "length": lambda v: hypot(v[0], v[1]),
    "max": max,
    "min": min,
    "mix": lambda a, b, t: V((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)),
    "pi": pi,
    "polar": lambda radius, angle: V((radius * cos(angle), radius * sin(angle))),
    "radians": radians,
    "rotate": lambda point, centre, turn: V(rotate(point, centre, turn)),
    "round": round,
    "sin": sin,
    "swell": swell,
    "tan": tan,
    "weave": lambda v, start, posts, end: V(weave(v, start, posts, end)),
    "window": window,
}
SYNTAX = (
    ast.Expression,
    ast.BinOp,
    ast.UnaryOp,
    ast.BoolOp,
    ast.Compare,
    ast.IfExp,
    ast.Call,
    ast.Name,
    ast.Load,
    ast.Constant,
    ast.Tuple,
    ast.List,
    ast.Subscript,
    ast.Slice,
    ast.Lambda,
    ast.arguments,
    ast.arg,
    ast.operator,
    ast.unaryop,
    ast.boolop,
    ast.cmpop,
)


# The most characters in one formula.
LONGEST = 2000


class Points(ast.NodeTransformer):
    """Written as (x, y), a pair is a point. A power is of a decimal, which overflows with an
    error where a whole number would grow without end."""

    def visit_BinOp(self, node):
        self.generic_visit(node)
        if isinstance(node.op, ast.Pow):
            node.left = ast.Call(ast.Name("float", ast.Load()), [node.left], [])
        return node

    def visit_Tuple(self, node):
        self.generic_visit(node)
        return ast.copy_location(
            ast.Call(ast.Name("V", ast.Load()), [ast.Tuple(node.elts, ast.Load())], []), node
        )


def formula(text, where):
    """Compile a formula: arithmetic, comparisons, choices and calls to the named functions."""
    if isinstance(text, bool | int | float):
        text = repr(text)
    if text is None:
        text = "None"
    if not isinstance(text, str):
        raise DanceError(message("formula.not-one", where=where))
    if len(text) > LONGEST:
        raise DanceError(message("formula.too-long", where=where, most=LONGEST))
    try:
        tree = ast.parse(f"({text.strip()}\n)", mode="eval")
    except SyntaxError as exc:
        raise DanceError(message("formula.syntax", where=where, error=exc.msg, text=text)) from exc
    for node in ast.walk(tree):
        if not isinstance(node, SYNTAX):
            raise DanceError(message("formula.not-allowed", where=where, kind=type(node).__name__))
        if isinstance(node, ast.Name | ast.arg) and (
            getattr(node, "id", None) or node.arg
        ).startswith("_"):
            raise DanceError(message("formula.underscore", where=where))
        if isinstance(node, ast.Call) and (node.keywords or not isinstance(node.func, ast.Name)):
            raise DanceError(message("formula.calls", where=where))
        if isinstance(node, ast.Constant) and not isinstance(
            node.value, bool | int | float | str | None
        ):
            raise DanceError(message("formula.value", where=where))
    return compile(ast.fix_missing_locations(Points().visit(tree)), where, "eval")


def name_of(key):
    """A name as formulas write it. One that Python reserves takes a trailing underscore."""
    name = key.replace("-", "_")
    return f"{name}_" if keyword.iskeyword(name) else name


def define(key, body, where):
    """A named value, or a function written as name(arguments)."""
    name, bracket, arguments = key.partition("(")
    if not bracket:
        return name_of(name), formula(body, f"{where}.{name}")
    return name_of(name), formula(f"lambda {arguments.rstrip(')')}: ({body}\n)", f"{where}.{name}")


def definitions(mapping, where):
    return [define(key, body, where) for key, body in (mapping or {}).items()]


def centre_of(poses, group):
    return V(sum(poses[i][axis] for i in group) / len(group) for axis in (0, 1))


def close(a, b):
    return hypot(a[0] - b[0], a[1] - b[1]) < 0.01


class Shape:
    """One set of dancers named for a movement: who is who, and what each knows of the rest."""

    def __init__(self, members, centre=None, role=None):
        self.members = list(members)
        self.roles = {"all": self.members}
        if role:
            self.roles[role] = self.members
        self.values = {i: {} for i in self.members}
        self.related = {i: {} for i in self.members}
        self.shared = {} if centre is None else {"centre": centre}

    def role(self, name, members):
        self.roles[name] = list(members)

    def relate(self, name, pairs):
        for a, b in pairs:
            self.related[a][name] = b
            self.related[b][name] = a


def in_rows(scene, members, width, otherwise):
    """Couples across from each other in two lines, top row first, as [left, right] pairs."""
    poses = scene.initial
    ordered = sorted(members, key=lambda i: (round(poses[i][1], 2), poses[i][0]))
    rows = [ordered[n : n + 2] for n in range(0, len(ordered), 2)]
    top = poses[ordered[0]][1] if ordered else 0
    for n, row in enumerate(rows):
        if (
            len(row) != 2
            or scene.dancers[row[0]]["couple"] != scene.dancers[row[1]]["couple"]
            or not close(poses[row[0]], [-width, top + 160 * n])
            or not close(poses[row[1]], [width, top + 160 * n])
        ):
            raise DanceError(otherwise)
    return rows


def three_couples(scene, group):
    """Three couples in longways places, as six dancers by rows. At the foot of a triple minor set
    there may be only two."""
    poses = scene.initial
    rows = sorted(group, key=lambda i: (round(poses[i][1], 2), poses[i][0]))
    if len(rows) not in (4, 6) or any(
        not close(poses[i], [80 if n % 2 else -80, poses[rows[0]][1] + 160 * (n // 2)])
        for n, i in enumerate(rows)
    ):
        raise DanceError(message("shape.three-couples"))
    return rows


def four(scene, group, partners):
    """The dancers of a hands four by place: top left, top right, bottom left, bottom right."""
    if len(group) != 4:
        raise DanceError(message("shape.four"))
    poses = scene.initial
    slots = sorted(group, key=lambda i: (round(poses[i][1], 2), poses[i][0]))
    a, b, c, d = (poses[i] for i in slots)
    if not (
        abs(a[1] - b[1]) < 0.01
        and abs(c[1] - d[1]) < 0.01
        and abs(a[0] - c[0]) < 0.01
        and abs(b[0] - d[0]) < 0.01
        and abs(b[0] - a[0] - 160) < 0.01
        and abs(c[1] - a[1] - 160) < 0.01
    ):
        raise DanceError(message("shape.square"))
    couple = [scene.dancers[i]["couple"] for i in slots]
    if partners and (couple[0] != couple[1] or couple[2] != couple[3]):
        raise DanceError(message("shape.across"))
    return slots


def square(scene, options):
    """Hands four: two dancers across from two more, a place apart each way. Of three couples,
    the top two, or with `rows`, the top or bottom two as its `rows` parameter says."""
    partners = options.get("partners")
    bottom = options.get("rows") and scene.params.get("rows") == "bottom"
    sets = [
        four(
            scene,
            group if len(group) != 6 else three_couples(scene, group)[2 if bottom else 0 :][:4],
            partners,
        )
        for group in scene.groups
    ]
    shapes = []
    for slots in sets:
        shape = Shape(slots, centre_of(scene.initial, slots))
        for name, members in {
            "top": slots[:2],
            "bottom": slots[2:],
            "left": slots[::2],
            "right": slots[1::2],
        }.items():
            shape.role(name, members)
        for n, i in enumerate(slots):
            shape.values[i] = {
                "side": 1 if n % 2 else -1,
                "row": n // 2,
                "corner": "first" if n in (0, 3) else "second",
            }
        shape.relate("partner", [slots[:2], slots[2:]])
        shape.relate("neighbor", [slots[::2], slots[1::2]])
        shape.relate("diagonal", [(slots[0], slots[3]), (slots[1], slots[2])])
        shapes.append(shape)
    return shapes


def rows(scene, options):
    """Three couples in longways places."""
    shapes = []
    for group in scene.groups:
        members = three_couples(scene, group)
        shape = Shape(members)
        for n, i in enumerate(members):
            shape.values[i] = {"side": 1 if n % 2 else -1, "row": n // 2}
        shape.relate("partner", [members[n : n + 2] for n in range(0, len(members), 2)])
        for i, other in zip(members, members[2:]):
            shape.related[i]["below"] = other
        if len(members) == 6:
            shape.relate("diagonal", [(members[0], members[5]), (members[1], members[4])])
        shapes.append(shape)
    return shapes


def lines_across(scene, options):
    """Lines of three across the set at its top and bottom, facing each other, with one of the
    active couple in the middle of each. At the foot of a set, the bottom one may be alone."""
    poses, shapes = scene.initial, []
    for group in scene.groups:
        line = sorted(group, key=lambda i: (round(poses[i][1], 2), poses[i][0]))
        active = [i for i in line if abs(poses[i][0]) < 0.01]
        top = poses[line[0]][1]
        if len(active) != 2 or any(
            not close(poses[i], [x, y])
            for i, (x, y) in zip(
                [*line[:3], *(line[3:] if len(line) == 6 else active[1:])],
                [
                    *((x, top) for x in (-80, 0, 80)),
                    *((x, top + 320) for x in ((-80, 0, 80) if len(line) == 6 else (0,))),
                ],
            )
        ):
            raise DanceError(message("shape.lines-across"))
        shape = Shape(line, V((0, top + 160)))
        shape.role("active", active)
        shape.role("corners", [i for i in line if i not in active])
        for n, i in enumerate(line):
            shape.values[i] = {"row": -1 if n < 3 else 1}
        shape.relate("partner", [active])
        for three in (line[:3], line[3:]):
            for i, other in pairwise(three):
                shape.related[i]["on-east"] = other
        shapes.append(shape)
    return shapes


def ring(scene, options):
    """Any set, taken in order round its middle. Couples round a circle make one ring."""
    shapes = []
    couples = scene.groups and all(len(group) == 2 for group in scene.groups)
    for group in [scene.everyone] if couples else scene.groups:
        centre = centre_of(scene.initial, group)

        def bearing(i, centre=centre):
            return atan2(scene.initial[i][1] - centre[1], scene.initial[i][0] - centre[0])

        order = sorted(group, key=bearing)
        shape = Shape(order, centre)
        reach = [dist(scene.initial[i][:2], centre) for i in order]
        turn = [bearing(i) for i in order]
        step = 2 * pi / len(order)
        shape.shared.update(
            step=step,
            even_reach=sum(reach) / len(order),
            first=sum(a - k * step for k, a in enumerate(turn)) / len(order),
        )
        for k, i in enumerate(order):
            shape.values[i] = {"k": k, "reach": reach[k], "bearing": turn[k]}
            shape.related[i]["next"] = order[(k + 1) % len(order)]
            if len(order) % 2 == 0:
                shape.related[i]["across"] = order[(k + len(order) // 2) % len(order)]
        shapes.append(shape)
    return shapes


def couples_ring(scene, options):
    """Couples side by side round one circle, each a man and the woman beside him."""
    if any(len(group) != 2 for group in scene.groups):
        raise DanceError(message("shape.ring"))
    members = scene.everyone
    shape = Shape(members, V((0, 0)))
    shape.shared["couples"] = len(scene.groups)
    for k, i in enumerate(members):
        shape.values[i] = {"k": k, "member": k % 2}
        shape.related[i]["previous"] = members[k - 1]
        # From a man, the women of the next couple round the ring and of the one after.
        shape.related[i]["onward"] = members[(k + 3) % len(members)]
        shape.related[i]["beyond"] = members[(k + 5) % len(members)]
        # The next dancer of the same role.
        shape.related[i]["after"] = members[(k + 2) % len(members)]
    shape.relate("partner", scene.groups)
    return [shape]


def sidelines(scene, options):
    """Everyone dancing, standing in the two lines of a longways set."""
    shape = Shape(scene.everyone)
    for side in (-1, 1):
        line = sorted(
            (i for i in shape.members if scene.initial[i][0] * side > 0),
            key=lambda i: scene.initial[i][1],
        )
        for a, b in pairwise(line):
            if scene.initial[b][1] - scene.initial[a][1] < 161:
                shape.related[a]["below"] = b
    return [shape]


def whole(scene, options):
    """Each set as it stands."""
    return [Shape(group, centre_of(scene.initial, group)) for group in scene.groups]


def line_of_four(scene, options):
    """Four in a line across the set, the middle two abreast."""
    reach = scene.constants["LINE"], scene.constants["ABREAST"] / 2
    shapes = []
    for group in scene.groups:
        line = sorted(group, key=lambda i: scene.initial[i][0])
        if len(line) != 4 or any(
            not close(scene.initial[i], [x, scene.initial[line[0]][1]])
            for i, x in zip(line, (-reach[0], -reach[1], reach[1], reach[0]))
        ):
            raise DanceError(message("shape.line-of-four"))
        shape = Shape(line, centre_of(scene.initial, line))
        shape.role("ends", [line[0], line[3]])
        shape.role("middles", line[1:3])
        for n, i in enumerate(line):
            shape.values[i] = {"side": -1 if n < 2 else 1, "place": n}
        shape.relate("partner", [line[1:3], (line[0], line[3])])
        shape.relate("neighbor", [line[:2], line[2:]])
        shapes.append(shape)
    return shapes


def contra_corners(scene, options):
    """The couple at the bottom of each hands four, in their places or in one long wave down the
    middle, and their contra corners. Each one's first corner is the dancer diagonally to the
    right across the set and the second the one to the left, above them or in the set below."""
    poses = scene.initial
    shape = Shape([])
    pairs = []
    for group in scene.groups:
        line = sorted(group, key=lambda i: (round(poses[i][1], 2), poses[i][0]))
        centre = V((0, poses[line[0]][1] + 160))
        wave = len(line) == 4 and abs(poses[line[2]][0]) < 0.01
        places = ((-80, -160), (80, -160), *(((0, -80), (0, 80)) if wave else ((-80, 0), (80, 0))))
        if len(line) != 4 or any(
            not close(poses[i], centre + V(place)) for i, place in zip(line, places)
        ):
            raise DanceError(message("shape.contra-corners"))
        pairs.append(line[2:])
        for i in line[2:]:
            # In a wave, those who came from the left line face right.
            side = (-1 if poses[i][2] < 180 else 1) if wave else (-1 if poses[i][0] < 0 else 1)
            shape.values[i] = {"side": side, "centre": centre, "wave": wave}
            shape.related[i] = {}
    active = [i for pair in pairs for i in pair]
    corners = {}
    for i in active:
        side, centre = shape.values[i]["side"], shape.values[i]["centre"]
        for name, down in (("first", 160), ("second", -160)):
            place = centre + V((-side * 80, -side * down))
            for j in range(len(poses)):
                if j not in active and close(poses[j], place):
                    corners[j] = {"side": -side, "centre": place, "wave": None}
                    shape.related.setdefault(j, {})[name] = i
                    shape.related[i][name] = j
    shape.values.update(corners)
    shape.members += [*active, *corners]
    shape.role("active", active)
    shape.role("corners", corners)
    shape.relate("partner", pairs)
    # Down a long wave, the dancer beyond on the other side from a partner.
    shape.relate(
        "along", [(a[1], b[0]) for a, b in pairwise(sorted(pairs, key=lambda p: poses[p[0]][1]))]
    )
    return [shape]


def round_for_four(scene, options):
    """Four couples evenly round a ring, two to a side, whoever they have come to stand beside."""
    if len(scene.groups) != 1:
        raise DanceError(message("shape.round-for-four"))
    poses, members = scene.initial, scene.everyone
    bearings = {i: atan2(poses[i][1], poses[i][0]) for i in members}
    places = {i: round(bearings[i] / (pi / 2)) % 4 for i in members}
    shape = Shape(members, V((0, 0)))
    at = {}
    for i in members:
        off = (bearings[i] - places[i] * pi / 2 + pi) % (2 * pi) - pi
        if (
            abs(abs(off) - pi / 8) > 0.001
            or abs(dist(poses[i][:2], (0, 0)) - dist(poses[members[0]][:2], (0, 0))) > 0.01
        ):
            raise DanceError(message("shape.round-for-four"))
        hand = 1 if off > 0 else -1
        at[places[i], hand] = i
        shape.values[i] = {"place": places[i], "hand": hand, "couple": scene.dancers[i]["couple"]}

    if len(at) != 8:
        raise DanceError(message("shape.round-for-four"))
    for place in range(4):
        after, over = (place + 1) % 4, (place + 2) % 4
        shape.relate("beside", [(at[place, -1], at[place, 1])])
        shape.relate("corner", [(at[place, 1], at[after, -1])])
        pair = at[place, -1], at[place, 1]
        together = len({shape.values[i]["couple"] % 2 for i in pair}) == 1
        for i in pair:
            shape.values[i]["together"] = together
        # The one met by going out round the next side, and the one straight across.
        shape.relate("met", [(at[place, 1], at[over, -1])])
        for hand in (-1, 1):
            shape.related[at[place, hand]]["opposite"] = at[over, hand]
        shape.related[at[place, 1]]["across"] = at[over, -1]
        shape.related[at[place, -1]]["across"] = at[over, 1]
    return [shape]


def lines_of_three(scene, group):
    """Each line of three in a set of two that face each other."""
    poses = scene.initial
    by_three = {}
    for i in group:
        by_three.setdefault(scene.dancers[i]["couple"], []).append(i)
    if len(by_three) != 2 or any(len(three) != 3 for three in by_three.values()):
        raise DanceError(message("shape.threes"))
    centre = centre_of(poses, group)
    pitch = scene.constants["THREE"]
    shapes = []
    for three in by_three.values():
        middle = min(three, key=lambda i: sum(dist(poses[i][:2], poses[j][:2]) for j in three))
        place = V(poses[middle][:2])
        travel = dist(place, centre)
        if travel < 1:
            raise DanceError(message("shape.threes"))
        forward = (centre - place) / travel
        along = V((-forward[1], forward[0]))
        ends = sorted(
            (i for i in three if i != middle),
            key=lambda i: -sum((poses[i][k] - place[k]) * along[k] for k in (0, 1)),
        )
        if any(
            not close(poses[i], place + along * (side * pitch)) for i, side in zip(ends, (1, -1))
        ):
            raise DanceError(message("shape.threes"))
        shape = Shape([middle, *ends], centre)
        shape.shared.update(
            middle=place,
            along=along,
            forward=forward,
            travel=2 * travel,
            ahead=angle_to([0, 0], forward),
        )
        for i, where in zip(shape.members, (0, 1, -1)):
            shape.values[i] = {"place": where}
        shape.related[ends[1]]["on-right"] = middle
        shape.related[middle]["on-right"] = ends[0]
        shapes.append(shape)
    return shapes


def threes(scene, options):
    """Lines of three, facing each other in twos."""
    return [shape for group in scene.groups for shape in lines_of_three(scene, group)]


def inward(scene, pair):
    """Which way each of a pair faces to look into the set, and whether they are side by side as
    they do: across from their own side of it, or to the middle of a ring."""
    a, b = (V(scene.initial[i][:2]) for i in pair)
    if all(len(group) == 2 for group in scene.groups):
        middle = centre_of(scene.initial, scene.everyone)
        return [angle_to(a, middle), angle_to(b, middle)], abs(
            dist(a, middle) - dist(b, middle)
        ) < 0.01
    return [90 if a[0] < 0 else 270] * 2, abs(a[0] - b[0]) < 0.01


def ring_neighbors(scene):
    """Each man of a circle with the woman on his other side, who is not his partner."""
    [ring_of] = ring(scene, {})
    order = ring_of.members
    reach = [ring_of.values[i]["reach"] for i in order]
    partners = {frozenset(group) for group in scene.groups}
    beside = [pair for pair in zip(order, order[1:] + order[:1]) if frozenset(pair) not in partners]
    if max(reach) - min(reach) > 1 or len(beside) != len(partners):
        raise DanceError(message("shape.circle"))
    man_first = [sorted(pair, key=lambda i: scene.dancers[i]["role"]) for pair in beside]
    if any([scene.dancers[i]["role"] for i in pair] != ["men", "women"] for pair in man_first):
        raise DanceError(message("shape.circle"))
    return man_first


def pairs(scene, options):
    """Two dancers together, as `of` says: partners, the two on each side of a hands four, its
    two men or women, its first or second corners, the couple at its top or bottom, or in a
    line of three its middle dancer and the one on their right or left. Those of the set left
    standing are named too."""
    who = options.get("of", "partner")
    poses, dancers = scene.initial, scene.dancers
    found, standing = [], []
    if who in ("right-partner", "left-partner"):
        for line in threes(scene, options):
            middle, right, left = line.members
            found.append([middle, right if who == "right-partner" else left])
            standing.append(
                (
                    [left if who == "right-partner" else right],
                    line.shared["centre"],
                    0,
                    line.shared["ahead"],
                )
            )
    elif who == "partner" and all(len(group) == 2 for group in scene.groups):
        # In a mixer each group is a man and the partner he has this round.
        found = [list(group) for group in scene.groups]
    elif who == "partner":
        by_couple = {}
        for i in scene.everyone:
            by_couple.setdefault(dancers[i]["couple"], []).append(i)
        if any(len(pair) != 2 for pair in by_couple.values()):
            raise DanceError(message("shape.partners"))
        found = list(by_couple.values())
    elif who == "neighbor" and scene.groups and all(len(group) == 2 for group in scene.groups):
        found = ring_neighbors(scene)
    elif who in ("beside", "corner"):
        [about] = round_for_four(scene, options)
        found = list({frozenset((i, about.related[i][who])) for i in about.members})
        found = [sorted(pair) for pair in found]
    elif who in ("first", "second"):
        for group in scene.groups:
            slots = four(scene, group, False)
            pair = [slots[0], slots[3]] if who == "first" else [slots[1], slots[2]]
            found.append(pair)
            standing.append(([i for i in slots if i not in pair], centre_of(poses, group), 1, None))
    elif who in ("top", "middle", "bottom"):
        for group in scene.groups:
            # The couple at the top or bottom of a hands four, or one of three couples.
            slots = three_couples(scene, group)
            at = {"top": 0, "middle": 2, "bottom": len(slots) - 2}[who]
            if who == "middle" and len(slots) != 6:
                raise DanceError(message("shape.three-couples"))
            pair = slots[at : at + 2]
            found.append(pair)
            standing.append(([i for i in slots if i not in pair], centre_of(poses, group), 0, None))
    else:
        # Within each hands four: the two on each side of the set, or the two men or women.
        if any(len(group) != 4 for group in scene.groups):
            raise DanceError(message("shape.hands-four", who=who))
        found = [
            pair
            for group in scene.groups
            for pair in (
                [[i for i in group if (poses[i][0] < 0) == left] for left in (True, False)]
                if who == "neighbor"
                else [[i for i in group if dancers[i]["role"] == who]]
            )
        ]
        if any(len(pair) != 2 for pair in found):
            raise DanceError(message("shape.pairs", who=who))
        if who != "neighbor":
            for group, pair in zip(scene.groups, found):
                # Those on a corner dance in the middle, where the other two make them room.
                across = all(abs(poses[pair[0]][n] - poses[pair[1]][n]) > 1 for n in (0, 1))
                rest = [i for i in group if i not in pair]
                standing.append((rest, centre_of(poses, group), int(across), None))
    shapes = []
    for members, centre, aside, ahead in standing:
        shape = Shape(members, centre, "standing")
        for i in members:
            # Whether they make room, and the way they face: in a line of three, the other line.
            shape.values[i] = {"aside": aside, "ahead": poses[i][2] if ahead is None else ahead}
        shapes.append(shape)
    for pair in found:
        shape = Shape(pair, centre_of(poses, pair), "dancing")
        across, beside = inward(scene, pair)
        shape.shared.update(first=V(poses[pair[0]][:2]), beside=beside)
        shape.values.update({i: {"across": facing} for i, facing in zip(pair, across)})
        shape.relate("partner", [pair])
        shapes.append(shape)
    return shapes


def longways(scene, options):
    """A whole longways set with its head couple: at the top, or with `below`, in the middle
    below the foot where a reel leaves them, the lines still standing back."""
    alley, reel = scene.constants["ALLEY"], scene.constants["REEL"]
    poses, members = scene.initial, scene.everyone
    if options.get("below"):
        after_reel = message("shape.after-reel")
        head = sorted((i for i in members if abs(poses[i][0]) < 80), key=lambda i: poses[i][0])
        if len(head) != 2:
            raise DanceError(after_reel)
        lines = in_rows(scene, [i for i in members if i not in head], 80 + alley, after_reel)
        below = poses[lines[-1][0]][1] + 80 if lines else 0
        if any(not close(poses[i], [side * reel, below]) for side, i in zip((-1, 1), head)):
            raise DanceError(after_reel)
    else:
        head, *lines = in_rows(scene, members, 80, message("shape.two-lines"))
    if not lines:
        raise DanceError(message("shape.two-couples"))
    shape = Shape([*head, *(i for row in lines for i in row)])
    shape.role("head", head)
    shape.role("lines", shape.members[2:])
    shape.shared.update(
        rows=len(lines),
        top=poses[head[0]][1],
        first=poses[lines[0][0]][1],
        foot=poses[lines[-1][0]][1],
    )
    for n, i in enumerate(shape.members):
        shape.values[i] = {"side": 1 if n % 2 else -1, "row": n // 2}
        if n > 1:
            shape.related[i]["reeler"] = head[1 - n % 2]
    shape.relate("partner", [head, *lines])
    return [shape]


SHAPES = {
    "contra-corners": contra_corners,
    "couples-ring": couples_ring,
    "group": whole,
    "line-of-four": line_of_four,
    "lines-across": lines_across,
    "longways": longways,
    "pairs": pairs,
    "ring": ring,
    "round-for-four": round_for_four,
    "rows": rows,
    "sidelines": sidelines,
    "square": square,
    "threes": threes,
}


# The two dancers `pairs` can bring together, by the names `of` gives them.
PAIRS = (
    "partner",
    "neighbor",
    "men",
    "women",
    "first",
    "second",
    "top",
    "middle",
    "bottom",
    "right-partner",
    "left-partner",
    "beside",
    "corner",
)
# What a formation may have besides the group itself, which every formation has.
SETS = (*(shape for shape in SHAPES if shape not in ("group", "pairs")), *PAIRS)


class Movement:
    """A movement compiled from its description."""

    def __init__(self, name, spec, context, constants):
        self.name = name
        self.context = context
        self.constants = constants
        self.parameters = spec.get("parameters", {})
        self.in_place = spec.get("in-place", False)
        self.icon = spec.get("icon")
        self.fills = spec.get("fills", False)
        self.settle = spec.get("settle", True)
        self.paths_ahead = spec.get("paths-ahead")
        shape = spec.get("set", "group")
        options = dict(shape) if isinstance(shape, dict) else {"shape": shape}
        self.shape = options.pop("shape", None)
        if self.shape not in SHAPES:
            raise DanceError(message("library.unknown-shape", name=name, shape=self.shape))
        self.options = definitions(options, f"{name}.set")
        self.let = definitions(spec.get("let"), f"{name}.let")
        self.each = definitions(spec.get("each"), f"{name}.each")
        self.relations = definitions(spec.get("relations"), f"{name}.relations")
        self.require = [
            (formula(rule["that"], f"{name}.require"), rule.get("each", False), rule["else"])
            for rule in spec.get("require", [])
        ]
        self.rules = []
        for n, rule in enumerate(spec.get("dancers", [])):
            where = f"{name}.dancers[{n}]"
            self.rules.append(
                {
                    "who": who_of(rule),
                    "if": formula(rule["if"], f"{where}.if") if "if" in rule else None,
                    "let": definitions(rule.get("let"), f"{where}.let"),
                    "at": formula(rule["at"], f"{where}.at") if "at" in rule else None,
                    "facing": formula(rule["facing"], f"{where}.facing")
                    if "facing" in rule
                    else None,
                }
            )
        self.hands = []
        for n, rule in enumerate(spec.get("hands", [])):
            where = f"{name}.hands[{n}]"
            give = rule["give"]
            self.hands.append(
                {
                    "who": who_of(rule),
                    "with": rule["with"],
                    "give": give
                    if give == "both"
                    else [g if g in ("left", "right") else formula(g, where) for g in give],
                    "when": formula(rule["when"], f"{where}.when") if "when" in rule else None,
                    "raised": formula(rule["raised"], f"{where}.raised")
                    if "raised" in rule
                    else None,
                }
            )

    def chooses_pair(self):
        """The parameters that decide which two dancers are paired, if any do."""
        of = dict(self.options).get("of") if self.shape == "pairs" else None
        return [name for name in self.parameters if of and name_of(name) in of.co_names]

    def set_formed(self, params):
        """The set this movement is danced in, given the parameters that decide it: the name of
        its shape, or of the two dancers it pairs."""
        if self.shape != "pairs":
            return self.shape
        of = dict(self.options).get("of")
        env = {"__builtins__": {}, **{name_of(key): value for key, value in params.items()}}
        return work_out(of, env) if of else "partner"


def who_of(rule):
    """The roles a rule is for."""
    who = rule.get("who", "all")
    return {who} if isinstance(who, str) else set(who)


def work_out(code, env):
    """Evaluate a formula, reporting what goes wrong in it to the author."""
    try:
        return eval(code, env)
    except DanceError:
        raise
    except Exception as exc:
        raise DanceError(exc, within=f"{code.co_filename}: {type(exc).__name__}") from exc


def hold(i, j, mine, theirs):
    """A hold, written the same way whichever of the two gives it."""
    return (i, j, mine, theirs) if i < j else (j, i, theirs, mine)


class Scene:
    """One dancing of a movement: these dancers, from these places, for this many counts."""

    def __init__(self, movement, params, initial, dancers, groups):
        self.movement = movement
        self.params = params
        self.initial = initial
        self.dancers = dancers
        self.groups = groups
        self.constants = movement.constants
        self.everyone = [i for group in groups for i in group]
        self.base = {
            "__builtins__": {},
            "V": V,
            **FUNCTIONS,
            **movement.context,
            **{name_of(key): value for key, value in params.items()},
        }
        options = {name: work_out(code, self.base) for name, code in movement.options}
        self.shapes = SHAPES[movement.shape](self, options)
        self.cache = {}
        self.static = {}
        # Relations are worked out from what the shape gives, before anything else is.
        self.related = False
        for shape in self.shapes:
            for i in shape.members:
                env = self.env(shape, i, 0)
                for name, code in movement.relations:
                    other = work_out(code, env)
                    if other is not None:
                        shape.related[i][name] = shape.related[i][other]
        self.cache.clear()
        self.related = True
        for shape in self.shapes:
            for check, each, otherwise in movement.require:
                for i in shape.members if each else shape.members[:1]:
                    if not work_out(check, self.env(shape, i, 0)):
                        raise DanceError(otherwise)
        self.cache.clear()

    def known(self, shape, i):
        """What a dancer knows throughout: the set, their place in it and the others' places."""
        home = self.initial[i]
        related = shape.related[i]
        roles = {name for name, members in shape.roles.items() if i in members}
        return {
            **self.base,
            **shape.shared,
            **shape.values[i],
            "n": len(shape.members),
            "home": V(home[:2]),
            "turned": home[2],
            "role": self.dancers[i]["role"],
            "role_of": lambda who: self.dancers[related[who]]["role"] if who in related else None,
            **{name_of(name): V(self.initial[j][:2]) for name, j in related.items()},
            "_rule": None,
            "_rules": [rule for rule in self.movement.rules if roles & rule["who"]],
            "_hands": [
                (rule, related[rule["with"]])
                for rule in self.movement.hands
                if roles & rule["who"] and rule["with"] in related
            ],
        }

    def shared(self, shape, u):
        """What the whole set works out at a moment."""
        key = (id(shape), u)
        if key not in self.cache:
            env = {**self.base, **shape.shared, "u": u, "n": len(shape.members)}
            for name, code in self.movement.let:
                env[name] = work_out(code, env)
            self.cache[key] = {"u": u, **{name: env[name] for name, _ in self.movement.let}}
        return self.cache[key]

    def env(self, shape, i, u):
        """What one dancer knows at a moment, with the rule that places them."""
        key = (i, u)
        if key in self.cache:
            return self.cache[key]
        if not self.related:
            return self.known(shape, i)
        if i not in self.static:
            self.static[i] = self.known(shape, i)
        env = self.static[i].copy()
        env.update(self.shared(shape, u))
        related = shape.related[i]
        env["track"] = lambda v: self.at(shape, i, v)
        env["now"] = lambda who: self.at(shape, related[who], u)
        self.cache[key] = env
        for name, code in self.movement.each:
            env[name] = work_out(code, env)
        for rule in env["_rules"]:
            if rule["if"] is not None and not work_out(rule["if"], env):
                continue
            # A value may ask where its dancer is, once all that `at` needs is worked out.
            env["_rule"] = rule
            for name, code in rule["let"]:
                env[name] = work_out(code, env)
            break
        return env

    def at(self, shape, i, u):
        env = self.env(shape, i, u)
        if "here" not in env:
            rule = env["_rule"]
            env["here"] = (
                V(work_out(rule["at"], env)) if rule and rule["at"] is not None else env["home"]
            )
        return env["here"]

    def frame(self, u, poses, hands):
        self.cache.clear()
        held = {}
        for shape in self.shapes:
            for i in shape.members:
                env = self.env(shape, i, u)
                rule = env["_rule"]
                if rule is None:
                    continue
                poses[i][:2] = self.at(shape, i, u)
                if rule["facing"] is not None:
                    poses[i][2] = work_out(rule["facing"], env)
            for i in shape.members:
                env = self.env(shape, i, u)
                for rule, j in env["_hands"]:
                    if rule["when"] is not None and not work_out(rule["when"], env):
                        continue
                    gives = (
                        [("left", "right"), ("right", "left")]
                        if rule["give"] == "both"
                        else [[g if isinstance(g, str) else work_out(g, env) for g in rule["give"]]]
                    )
                    # Hands held up are marked with which of the two, if either, is under them,
                    # for their arms to be drawn over whoever they pass above.
                    raised = rule["raised"] is not None and work_out(rule["raised"], env)
                    if raised not in (None, False, True, "self", "other"):
                        raise DanceError(message("library.raised", value=raised))
                    under = [
                        [{"self": i, "other": j}[raised]] if raised in ("self", "other") else []
                    ]
                    # A hold is given once, whichever of the two the rules reach first.
                    for mine, theirs in gives:
                        held.setdefault(
                            hold(i, j, mine, theirs),
                            [i, j, mine, theirs, *(under if raised else [])],
                        )
        hands.extend(held.values())


def compile_movements(movements, constants, functions):
    """Every movement of a library, ready to dance."""
    specs = movements
    constants = _constants(constants)
    context = dict(constants)
    env = {"__builtins__": {}, "V": V, **FUNCTIONS, **context}
    for name, code in definitions(functions, "functions"):
        # A function sees the constants and the other functions, and what it is given.
        env[name] = context[name] = eval(code, env)

    def resolved(name, seen=()):
        """A movement with what it takes from the one it extends."""
        spec = specs[name]
        parent = spec.get("extends")
        if parent is None:
            return spec
        if parent not in specs or parent in seen:
            raise DanceError(message("library.cyclic-movement", name=name, parent=parent))
        base = resolved(parent, (*seen, name))
        own = spec.get("let", {})
        inherited = {key: value for key, value in base.get("let", {}).items() if key not in own}
        # It declares its own parameters, and fixes those it takes away in its `let`.
        return {
            **base,
            **spec,
            "parameters": spec.get("parameters", {}),
            "let": {**own, **inherited},
        }

    return (
        {name: Movement(name, resolved(name), context, constants) for name in specs},
        constants,
        context,
    )


def _constants(specs):
    """Constants in order, each able to use those before it."""
    values = {}
    for name, value in specs.items():
        values[name] = work_out(
            formula(value, f"constants.{name}"), {"__builtins__": {}, **FUNCTIONS, **values}
        )
    return values


def movement_frames(movement, params, initial, dancers, groups, samples=8):
    """The sampled poses and hands of one dancing of a movement, for the caller to change."""
    frames = _danced(
        movement,
        tuple(params.items()),
        tuple(map(tuple, initial)),
        tuple(tuple(dancer.items()) for dancer in dancers),
        tuple(map(tuple, groups)),
        samples,
    )
    return [{**frame, "poses": [pose[:] for pose in frame["poses"]]} for frame in frames]


# Kept by where it begins, so that an edit to a dance works out only the moves it changes.
@lru_cache(maxsize=256)
def _danced(movement, params, initial, dancers, groups, samples):
    params, dancers = dict(params), [dict(dancer) for dancer in dancers]
    initial, groups = ([list(each) for each in several] for several in (initial, groups))
    scene = Scene(movement, params, initial, dancers, groups)
    counts = params["counts"]
    frame_count = max(2, ceil(counts * samples))
    frames = []
    for n in range(frame_count + 1):
        u = n / frame_count
        poses = [pose[:] for pose in initial]
        hands = []
        scene.frame(u, poses, hands)
        if movement.settle:
            # Ease into a new facing over the first count, the shorter way round.
            turned = min(1, u * counts)
            for i in scene.everyone:
                poses[i][2] = blend_angle(initial[i][2], poses[i][2], turned)
        frames.append(
            {
                "count": round(u * counts, 6),
                "poses": [[round(v, 5) for v in p] for p in poses],
                "hands": hands,
            }
        )
    return frames


def starting_places(start, context, units, roles):
    """Where a formation stands its dancers: a pose for each member of each unit, in order."""
    at = formula(start["at"], "start.at")
    facing = formula(start["facing"], "start.facing")
    poses = []
    for unit in range(units):
        for member in range(len(roles)):
            env = {
                "__builtins__": {},
                "V": V,
                **FUNCTIONS,
                **context,
                "unit": unit,
                "member": member,
                "units": units,
                "i": len(poses),
                "role": roles[member],
            }
            env["here"] = V(work_out(at, env))
            poses.append([*env["here"], work_out(facing, env)])
    return poses
