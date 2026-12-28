"""Floor geometry for longways sets and traveling circles. Angles use SVG axes."""

from itertools import pairwise
from math import atan2, cos, degrees, dist, hypot, pi, sin, tan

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


# The player draws a dancer at twice life size: 72 units across the shoulders, 22
# behind the center and 38 in front to the tip of the head, with an outline. Paths keep them apart.
TOUCHING = 76  # shoulder to shoulder, outlines just meeting
ABREAST = 78  # two dancers side by side
FACING = 80  # two dancers face to face
PASSING = 80  # the lane two dancers share as they pass by the shoulder
ROOM = 40  # how far a standing dancer steps back for a couple leading past abreast
REEL = 42  # elbow in elbow, each dancer walks this far from the middle of the turn
ALLEY = 46  # how far the lines stand back for elbow turns in the middle and at each side
ARCH = 80 + ROOM  # where a dancer stands in an arch, for a couple to lead through abreast
CAST_RISE = 20  # sets how far a dancer steps up as they turn out to cast down: about 12
LANE = 184  # where a line marches down the outside, clear of a dancer standing in an arch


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


def make_room(poses, row, amount):
    """A standing couple steps back from the middle, facing in."""
    for side, i in zip((-1, 1), row):
        poses[i][0] += side * amount
        poses[i][2] = -side * 90


def both_hands(hands, a, b):
    hands.extend([[a, b, "left", "right"], [a, b, "right", "left"]])


def down_and_back(poses, hands, slots, style, u):
    # Narrow before passing between the twos, who step back to let the ones through.
    t = 1 - abs(2 * u - 1)
    slip = style == "slip"
    make_room(poses, slots[2:], (ROOM - 12 * slip) * ease((t - 0.15) / 0.3))
    # The ones turn toward each other at the bottom, so they keep room to face.
    for side, i in zip((-1, 1), slots[:2]):
        poses[i][0] -= side * (80 - FACING / 2) * sin(min(1, 2 * t) * pi / 2)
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


def swing(poses, hands, initial, pair, lady, counts, balance, u):
    """Two dancers swing clockwise, right sides together and turned in toward each other. On one side of the set they finish facing
    across with the lady on the right; across the set they finish where they began, facing.
    With a balance, they first step in and out for 4 counts."""
    a, b = pair
    side = -1 if initial[a][0] < 0 else 1
    centre = [(initial[a][axis] + initial[b][axis]) / 2 for axis in (0, 1)]
    apart = dist(initial[a][:2], initial[b][:2])
    lead = 4 / counts if balance else 0
    if u < lead:
        step = 12 * sin(pi * u / lead) / apart
        for i, j in ((a, b), (b, a)):
            poses[i][:2] = [v + step * (w - v) for v, w in zip(initial[i][:2], initial[j][:2])]
            # They turn to each other on the first count.
            poses[i][2] = blend_angle(
                initial[i][2], angle_to(initial[i], initial[j]), ease(u * counts)
            )
        hands.append([a, b, "right", "right"])
        return
    v = (u - lead) / (1 - lead)
    # Facing across from the left side a dancer's right is down the set; from the right, up.
    gent = b if lady == a else a
    beside = abs(initial[a][0] - initial[b][0]) < 0.01
    trade = beside and (initial[lady][1] - initial[gent][1]) * side > 0
    turns = max(1, round(counts * (1 - lead) / 4 - trade / 2)) + trade / 2
    approach = min(1, min(v, 1 - v) * 8 * turns)
    close = sin(approach * pi / 2) ** 2
    across = 90 if side < 0 else 270
    for i in pair:
        x, y = rotate(initial[i], centre, 2 * pi * turns * v)
        scale = 1 - (1 - SWING_APART / apart) * close
        poses[i][:2] = [c + (p - c) * scale for p, c in zip((x, y), centre)]
        onward = angle_to(poses[i], rotate(poses[i], centre, 0.01))
        other = b if i == a else a
        # They turn from facing each other to walk round, each turned in toward the other as
        # in a ballroom hold, and open out to face across.
        facing = angle_to(initial[i], initial[other]) if balance else initial[i][2]
        still = across if beside and v > 0.5 else facing
        poses[i][2] = blend_angle(still, onward + SWING_IN, ease(2 * approach))
    if close > 0.5:
        both_hands(hands, a, b)


def chain(poses, hands, initial, women, men, u):
    """The women pull by the right across the set. Each man comes to the left side of the
    woman who arrives, facing out of the set as she does, and the two wheel to the left, the
    man backing up, until both face across with her in the place the other woman left."""
    for man in men:
        near = initial[man][0] < 0
        woman, leaving = sorted(women, key=lambda w: (initial[w][0] < 0) == near)
        courtesy_turn(poses, hands, initial, man, woman, leaving, u)
    if 0.15 < u < 0.38:
        hands.append([*women, "right", "right"])


def courtesy_turn(poses, hands, initial, man, woman, leaving, u, arrive=0.5):
    """One side of a chain: the woman crosses to the man, and they wheel to the left. Where
    the women stand at the left of the men, the whole figure is drawn as its mirror image."""
    side = -1 if initial[man][0] < 0 else 1
    home, place = initial[man], initial[leaving]
    centre = [(home[0] + place[0]) / 2, (home[1] + place[1]) / 2]
    gap = hypot(place[0] - home[0], place[1] - home[1])
    along = [(place[0] - home[0]) / gap, (place[1] - home[1]) / gap]
    out = 90 * side % 360
    hand = 1 if side * along[1] < 0 else -1  # 1 with the woman's place at the man's right
    wheel = ease((u - arrive) / (1 - arrive))

    def arm(reach, turned):
        """A point `reach` from the centre toward the woman's place, wheeled left."""
        return [
            centre[0] + reach * (cos(turned) * along[0] - sin(turned) * side),
            centre[1] + reach * cos(turned) * along[1],
        ]

    start, end = initial[woman], arm(-CHAIN_HER, 0)

    def walk(v):
        """Her way across, swinging over to pass the other woman by the right."""
        t = ease(v / arrive)
        dx, dy = end[0] - start[0], end[1] - start[1]
        swing = hand * CHAIN_PASS / hypot(dx, dy) * sin(pi * t)
        return start[0] + t * dx + swing * dy, start[1] + t * dy - swing * dx

    if u < arrive:
        # He steps back as the women pass, then turns left, as he will in the wheel, to face out.
        step = ease((u - CHAIN_WAIT) / (arrive - 0.05 - CHAIN_WAIT))
        there = arm(CHAIN_HIS, 0)
        wide = side * CHAIN_WIDE * window(u, 0, 0.15, 0.4, arrive)
        poses[man][0] = home[0] + (there[0] - home[0]) * step + wide
        poses[man][1] = home[1] + (there[1] - home[1]) * step
        poses[man][2] = (out + 180 - hand * 180 * step) % 360
        poses[woman][:2] = walk(u)
        poses[woman][2] = blend_angle(heading(walk, u), out, ease((u / arrive - 0.6) / 0.4))
    else:
        # The wheel starts close and opens out to the two places as it comes round.
        his = CHAIN_HIS + (CHAIN_TURN - CHAIN_HIS) * ease(wheel / 0.35)
        his += (gap / 2 - CHAIN_TURN) * ease((wheel - 0.5) / 0.5)
        hers = CHAIN_HER + (gap / 2 - CHAIN_HER) * ease((wheel - 0.2) / 0.8)
        poses[man][:2] = arm(his, pi * wheel)
        poses[woman][:2] = arm(-hers, pi * wheel)
        poses[man][2] = poses[woman][2] = (out - hand * 180 * wheel) % 360
    # They let go as the wheel opens out to their places.
    if arrive - 0.04 < u < 0.86:
        hands.append([man, woman, *(["left"] * 2 if hand > 0 else ["right"] * 2)])


def outside_and_back(poses, slots, u):
    """The ones part, walk down the outside past the twos, turn alone and come back."""
    t = 1 - abs(2 * u - 1)

    def track(v, side):
        along = 1 - abs(2 * v - 1)
        return side * 68 * ease(along / 0.3), 208 * ease(along)

    for side, i, j in zip((-1, 1), slots[:2], slots[2:]):
        x, y = track(u, side)
        poses[i][0] += x
        poses[i][1] += y
        poses[j][2] = -side * 90 % 360  # the twos stand facing their partners
        # Walking forward both ways, each turns in toward the set at the bottom.
        poses[i][2] = (
            heading(lambda v, side=side: track(v, side), u)
            if t < 0.88
            else 180 + side * 180 * ease((u - 0.44) / 0.12)
        ) % 360


LINE = 3 * ABREAST / 2  # where the ends of a line of four stand, the middles being abreast
# A ladies chain. The women swing CHAIN_PASS over to pass by the right. The man waits
# CHAIN_WAIT of the figure, standing CHAIN_WIDE back while they pass. The wheel starts with
# him CHAIN_HIS and her CHAIN_HER from the middle of their side, and he comes in to CHAIN_TURN.
SWING_APART = TOUCHING + 1  # turned in, their shoulders need a little more room
SWING_IN = 40  # how far each partner in a swing turns from the way they walk toward the other
LINE_TILT = 20  # how far a dancer in a hand-held line turns in from the way it travels
CHAIN_PASS = 126
CHAIN_HIS = 52
CHAIN_HER = 40
CHAIN_TURN = 33
CHAIN_WAIT = 0.2
CHAIN_WIDE = 46
LOOP = 38  # how far below the line its ends turn in: clear of the middles backing up, and
# of a couple waiting a place below
LINE_ROW = 40  # how far below the twos' places a line of four walks before the arch


def line_of_four_down(poses, hands, slots, u):
    """The ones come down the middle and take the twos, who have stepped out, into a line of
    four that walks on down the hall. All finish facing down."""
    ones, twos = slots[:2], slots[2:]
    down = (160 + LINE_ROW) * ease(u)
    for side, i, j in zip((-1, 1), ones, twos):
        poses[i][0] -= side * (80 - ABREAST / 2) * ease(u / 0.4)
        poses[i][1] += down
        poses[j][0] += side * (LINE - 80) * ease(u / 0.5)
        poses[j][1] += max(0, down - 160)
        poses[i][2] = poses[j][2] = 180
    if down >= 160:
        left, right = ones
        hands.extend(
            [a, b, "left", "right"] for a, b in [(twos[0], left), (left, right), (right, twos[1])]
        )


def arch_and_under(poses, hands, line, u):
    """From a line of four facing down: the middles arch and back up a place while the ends
    turn in, come under the arch and lead up to the places above."""
    out_left, left, right, out_right = line
    row = poses[left][1]
    for side, i, j in zip((-1, 1), (left, right), (out_left, out_right)):
        # The middles back up and open the arch once the ends are in front of them, then close.
        wide = ease((u - 0.08) / 0.22) * (1 - ease((u - 0.75) / 0.25))
        poses[i][0] = side * (ABREAST / 2 + (ARCH - ABREAST / 2) * wide)
        poses[i][0] += side * (80 - ABREAST / 2) * ease((u - 0.75) / 0.25)
        poses[i][1] = row - LINE_ROW * ease(u / 0.18)
        poses[i][2] = 180

        def track(v, side=side):
            if v <= 0.4:
                bend = pi * v / 0.4
                return [
                    side * (ABREAST + ABREAST / 2 * cos(bend) + 8 * max(0, sin(2 * bend))),
                    row + LOOP * sin(bend),
                ]
            up = (v - 0.4) / 0.6
            return [
                side * (ABREAST / 2 + (80 - ABREAST / 2) * ease((up - 0.55) / 0.45)),
                row - (160 + LINE_ROW) * up,
            ]

        poses[j][:2] = track(u)
        poses[j][2] = heading(track, min(u, 0.999))
    if u < 0.8:
        hands.append([left, right, "left", "right"])
    if 0.45 < u < 0.9:
        hands.append([out_left, out_right, "right", "left"])


def line_around(poses, hands, slots, line, u):
    """Each follower takes the leader's track one row behind, including on the bends. The
    line they go round stands facing across, and they turn to face across as they come home."""
    side = 1 if line == "women" else -1
    moving = slots[1::2] if side == 1 else slots[::2]
    for i in slots[::2] if side == 1 else slots[1::2]:
        poses[i][2] = side * 90 % 360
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
        # Holding hands along the line, each turns a little toward the line they go round.
        walking = -side * (degrees(theta) + LINE_TILT) + 180 * returning
        poses[i] = [side * (x - 40), y, blend_angle(walking, -side * 90, ease((u - 0.9) / 0.1))]
    # The hand on the inside of the loop reaches back to the outside hand of the one behind.
    ahead, behind = ("left", "right") if side == 1 else ("right", "left")
    hands.extend([a, b, ahead, behind] for a, b in pairwise(moving))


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
        # Square off the loop: wide past the standing couple, round below them, and back up
        # the middle abreast while they step back.
        def track(v, side):
            out, up = swell(2 * v), cos(2 * pi * v) * (1 + sin(2 * pi * v) ** 2 / 2)
            return side * (53 * out + 11 * out**2), direction * 120 * (1 - up)

        make_room(poses, other, ROOM * window(u, 0.42, 0.58, 0.79, 0.94))
        leading = active
    else:

        def track(v, side):
            return side * 66 * sin(pi * v), direction * 80 * (1 - cos(pi * v))

        lead = ABREAST / 2 - 80
        for side, i in zip((-1, 1), other):
            poses[i][0] += side * lead * sin(pi * u)
            poses[i][1] -= direction * 80 * (1 - cos(pi * u))
            poses[i][2] = angle_to(
                (0, 0), (side * lead * cos(pi * u), -direction * 80 * sin(pi * u))
            )
        leading = other
    # A cast is the long way round: it starts by turning away from where it is going. To cast
    # down, a dancer turns up and out, away from their partner, and never across the set. A
    # dancer who already faces out just goes.
    turning = 0.15 if params["return"] else 0.3
    for side, i in zip((-1, 1), active):
        way = side * direction
        about = way * (90 * side - poses[i][2]) % 360 / 180  # how much of an about-turn it is

        def turning_out(v, side=side, about=about):
            x, y = track(v, side)
            q = min(1, v / turning)
            return x, y - direction * about * CAST_RISE * sin(pi * q) * (1 - q)

        behind = way * (heading(turning_out, 0) - poses[i][2]) % 360
        x, y = turning_out(u)
        poses[i][0] += x
        poses[i][1] += y
        poses[i][2] = (
            heading(turning_out, u)
            - way * (behind - 360 * (behind > 270)) * (1 - ease(u / turning))
        ) % 360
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
        poses[i][1] += side * ABREAST / 2 * swell(t)
        poses[i][2] = -side * 90
    if u > 0.5:
        cast(poses, hands, [b, a, c, d], {"direction": "down", "return": False}, 2 * u - 1)


def lead_up_and_cast(poses, hands, slots, u):
    # The two standing couples have moved up during the two preceding crosses. Each steps back
    # as the threes lead up between them abreast, and is home again before the cast comes by.
    def track(v, side):
        lead = (80 - ABREAST / 2) * window(v, 0, 0.14, 0.38, 0.56)
        cast = 64 * window(v, 0.44, 0.62, 0.85, 1)
        return side * (80 - lead + cast), -222 * (1 - cos(2 * pi * v))

    for side, i in zip((-1, 1), slots[-2:]):
        x, y = track(u, side)
        poses[i][0] = x
        poses[i][1] += y
        poses[i][2] = heading(lambda v, side=side: track(v, side), u)
    for row, times in [
        (slots[:2], (0.16, 0.27, 0.38, 0.5)),
        (slots[2:4], (0.02, 0.15, 0.25, 0.38)),
    ]:
        make_room(poses, row, ROOM * window(u, *times))
    if u < 0.46:
        hands.append([*slots[-2:], "right", "left"])


def sashay_the_set(poses, hands, head, lines, path, u):
    """The top couple slips the length of the set with both hands joined."""
    foot = poses[lines[-1][0]][1]
    if path == "up":
        # After a reel: from the middle below the foot, home to the top. The lines, still
        # standing back, close in as the couple opens out into place.
        start, top = poses[head[0]][1], poses[lines[0][0]][1] - 160
        home = ease(1 - (start - top) * (1 - u) / 80)
        for side, i in zip((-1, 1), head):
            poses[i] = [side * (REEL + (80 - REEL) * home), start + (top - start) * u, 0]
        for row in lines:
            make_room(poses, row, -ALLEY * home)
    else:
        # Down to the last couple and back. The lines make way once the couple has closed in.
        gone = (foot - poses[head[0]][1]) * (1 - abs(2 * u - 1))
        near = ease(gone / 80)
        for side, i in zip((-1, 1), head):
            poses[i][0] -= side * (80 - FACING / 2) * near
            poses[i][1] += gone
        for row in lines:
            make_room(poses, row, (ROOM - 12) * near)
    make_room(poses, head, 0)
    both_hands(hands, *head)


def reel_the_set(poses, hands, head, lines, u):
    """Right elbow to your partner in the middle, left elbow to the next in each line, and so
    on to the foot. Each turn takes the same time, the opening one and a half its share more."""
    man, woman = head
    top = poses[man][1]
    turns = 2 * len(lines) + 1
    v = u * turns

    def middle(y, radius, angle):
        reach = [radius * cos(angle), radius * sin(angle)]
        return {man: [reach[0], y + reach[1]], woman: [-reach[0], y - reach[1]]}

    def stage(v):
        """The row being reeled, and how far into its two turns: the line's, then the partner's."""
        row, turn = divmod(max(0, v - 1.5), 2)
        return min(int(row), len(lines) - 1), turn if row < len(lines) else turn + 2

    def spots(v):
        """Where everyone turning stands after v turns of the reel."""
        if v < 1.5:
            # Once and a half, closing in on the way down to the second couple.
            return middle(top + 160 * v / 1.5, 80 - (80 - REEL) * ease(2 * v), pi + 2 * pi * v)
        row, turn = stage(v)
        y = top + 160 * (row + 1)
        if turn >= 1:
            # Once round with your partner while moving on a place, or half round below the foot.
            return middle(y + 160 * (turn - 1), REEL, 2 * pi * (turn - 1))
        # The lines stand back far enough for both elbow turns to pass in the middle.
        reach = [REEL * cos(2 * pi * turn), -REEL * sin(2 * pi * turn)]
        left, right = lines[row]
        side = 80 + ALLEY - REEL
        return {
            man: [side - reach[0], y - reach[1]],
            right: [side + reach[0], y + reach[1]],
            woman: [reach[0] - side, y + reach[1]],
            left: [-side - reach[0], y - reach[1]],
        }

    for row in lines:
        make_room(poses, row, ALLEY * ease(2 * v))
    here = spots(v)
    row, turn = stage(v)
    sides = v >= 1.5 and turn < 1
    for i, point in here.items():
        # Elbow in elbow, each dancer faces the way they walk.
        before, after = (spots(min(max(x, 0), turns)).get(i, point) for x in (v - 1e-3, v + 1e-3))
        walking = angle_to(before, after)
        if i in head:
            partner = angle_to(point, here[woman if i == man else man])
            facing = blend_angle(walking, partner, ease(4 * (v - turns) + 1))
        else:
            facing = blend_angle(poses[i][2], walking, window(turn, 0, 0.12, 0.88, 1))
        poses[i] = [*point, facing]
    if sides:
        left, right = lines[row]
        hands.extend([[man, right, "left", "left"], [woman, left, "left", "left"]])
    elif v > 0.4:
        hands.append([man, woman, "right", "right"])


def cast_off_and_arch(poses, hands, head, lines, u):
    """Each line follows its leader down the outside. The leaders make an arch at the foot and
    the others come up through it, the second couple to the top."""
    top, foot = poses[head[0]][1], poses[lines[-1][0]][1]
    out, under = (LANE - 80) / 2, (LANE - ABREAST / 2) / 2
    turn = foot + 70  # the lines turn in below the arch
    lane = pi * out + turn - top  # how far a dancer has walked where the outside lane ends
    middle = lane + pi * under  # and where the walk up the middle begins
    length = 160 + middle + turn - top  # every follower walks this far, a place apart
    arrive = pi * out + foot - top
    # The arch stands until the last couple is through it.
    through = (middle + turn - foot + 64 + 160 * len(lines)) / length

    def track(s):
        """The left line's way: up to the top, out, down the lane, in below the arch and up."""
        if s <= 0:
            return [-80, top - s]
        if s <= pi * out:
            return [-80 - out + out * cos(s / out), top - out * sin(s / out)]
        if s <= lane:
            return [-LANE, top + s - pi * out]
        if s <= middle:
            bend = (s - lane) / under
            return [under - LANE - under * cos(bend), turn + under * sin(bend)]
        return [-ABREAST / 2, turn - (s - middle)]

    def leader(x):
        s = length * x
        if s >= arrive:
            return [(ARCH - 80) * ease((x - through) / (1 - through)) - ARCH, foot]
        x, y = track(s)
        return [x + (LANE - ARCH) * ease((s - arrive) / 100 + 1), y]

    def follower(row):
        def spot(x):
            px, py = track(length * x - 160 * row)
            # Step out from the middle into place over the last few steps.
            return [px - (80 - ABREAST / 2) * ease(1 - length * (1 - x) / 90), py]

        return spot

    def place(i, side, spot, settled):
        behind, ahead = spot(max(0, u - 1e-3)), spot(min(1, u + 1e-3))
        walking = angle_to(behind, ahead) if dist(behind, ahead) > 1e-6 else 90
        x, y = spot(u)
        # The right line mirrors the left. Everyone turns to face in as they stop.
        poses[i] = [-side * x, y, -side * blend_angle(walking, 90, settled)]

    for side, i in zip((-1, 1), head):
        place(i, side, leader, ease((length * u - arrive) / 60 + 1))
    for row, pair in enumerate(lines, 1):
        for side, i in zip((-1, 1), pair):
            place(i, side, follower(row), ease(20 * u - 19))
        if length * u - 160 * row >= middle and length * (1 - u) >= 90:
            hands.append([*pair, "right", "left"])
    if arrive <= length * u and u < through:
        both_hands(hands, *head)


# A woman passing in front of a man clears his head by her own depth.
PASS_INSIDE = 84


def circle_ring(couples):
    """Neighbors stand 100 apart, or further in a small ring so its pairs can pass inside."""
    inside = PASSING / 2 + 39 + 22 / tan(pi / couples)
    return max(50 / sin(pi / (2 * couples)), inside / cos(pi / (2 * couples)))


def mixer_ring(couples):
    """Neighbors stand 100 apart, with room for every woman to pass inside at once."""
    return max(50 / sin(pi / (2 * couples)), PASS_INSIDE + ABREAST / 2 / sin(pi / couples))


MIXERS = {
    "circle-mixer": {"branle-double", "six-singles", "pass-in-front"},
    "double-circle-mixer": {"promenade-turn", "balance", "trade-sides", "turn-under"},
}


def promenade_place(couple, couples, member):
    angle = -pi / 2 - couple * 2 * pi / couples
    # A large ring is nearly straight, so its couples stand further apart to change places.
    step = sin(pi / couples)
    radius = max(52, 100 - 96 * step) / step + 48 + (96 if member else 0)
    return [radius * cos(angle), radius * sin(angle), degrees(angle)]


def branle(poses, hands, pairs, motion, params, u):
    pitch = pi / len(pairs)
    ring = [i for pair in pairs for i in pair]
    if motion == "pass-in-front":
        for man, woman in pairs:
            # Move in front of the current partner and out to the next man's right.
            point = rotate(poses[woman], (0, 0), 2 * pitch * u)
            scale = 1 - PASS_INSIDE * swell(u) / hypot(*point)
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
                # Partners stand 96 apart and close until their shoulders meet.
                radius += sign * (1 if inside else -1) * (96 - TOUCHING) / 2 * sin(pi * u) ** 2
            elif motion == "trade-sides":
                angle += sign * 50 * sin(pi * u) / radius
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


THREE = 82  # between neighbors in a line of three, with room for its middle to turn to either
REEL_LOOP = 52  # how far a reel of three swings to each side of its line
REEL_WAIT = 0.02  # how much of a reel its middle dancer stands at each end of it


def reel_of_three(poses, trio, shoulder, u):
    """All three follow one figure of eight along their line, the middle dancer first passing
    the partner on the right. The ends start at its two ends and soon fall in evenly spaced."""
    (x, y), along, forward = trio["middle"], trio["along"], trio["forward"]
    side = REEL_LOOP * (1 if shoulder == "left" else -1)
    facing = angle_to([0, 0], forward)
    for i, phase, drift, wait in zip(
        trio["dancers"], (0, 0.25, 0.75), (0, 1 / 12, -1 / 12), (REEL_WAIT, 0, 0)
    ):

        def track(v, phase=phase, drift=drift, wait=wait):
            # The middle dancer leaves a moment after the ends and is home a moment before them.
            v = min(1, max(0, (v - wait) / (1 - 2 * wait)))
            turn = 2 * pi * (phase + v + drift * window(v, 0, 0.15, 0.85, 1))
            reach, swing = THREE * sin(turn), side * sin(2 * turn)
            return [
                x + reach * along[0] - swing * along[1],
                y + reach * along[1] + swing * along[0],
            ]

        poses[i][:2] = track(u)
        poses[i][2] = blend_angle(heading(track, u), facing, ease((u - 0.95) / 0.05))


def advance_and_retire(poses, hands, trio, distance, u):
    """A line of three walks toward the line it faces and falls back, hands joined."""
    middle, right, left = trio["dancers"]
    for i in trio["dancers"]:
        poses[i][:2] = [v + distance * sin(pi * u) * f for v, f in zip(poses[i], trio["forward"])]
        poses[i][2] = angle_to([0, 0], trio["forward"])
    hands.extend([[left, middle, "right", "left"], [middle, right, "right", "left"]])


def pass_through(poses, trio, u):
    """A line of three walks through the line it faces to the place behind it. Both lines open
    out and keep left, so everyone passes the dancers they meet by the right shoulder."""
    along, forward = trio["along"], trio["forward"]
    open_ = window(u, 0, 0.25, 0.75, 1)
    for i, place in zip(trio["dancers"], (0, 1, -1)):
        aside = (place * THREE - PASSING / 2) * open_
        poses[i][:2] = [
            v + aside * a + trio["travel"] * u * f for v, a, f in zip(poses[i], along, forward)
        ]
        poses[i][2] = angle_to([0, 0], forward)
