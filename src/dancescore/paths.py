"""Where a dancer's path ends while a move is danced.

Dancers who follow one another along the same line each show the path to the dancer in front,
so nobody's path runs over another's. The compiler settles this once for each move and records
it there, and the player and the still pictures both draw what it says."""

from array import array
from bisect import bisect_left, bisect_right
from functools import cache
from hashlib import sha1
from math import ceil, dist

LANE = 12
# How near a track must come to a dancer to be going to them: about a turn's width.
REACH = 5 * LANE


def tracks(data, event):
    """The frames of a move as the player draws its paths: to the end of the move, or for
    dancers whose movement carries on past it, to the end of that, each then standing still."""
    end = event["start"] + event["counts"]
    until = {i: carry["until"] for carry in event.get("onward", []) for i in carry["dancers"]}
    first = bisect_left(data["frames"], event["start"], key=lambda frame: frame["count"])
    after = bisect_right(
        data["frames"], max([end, *until.values()]), key=lambda frame: frame["count"]
    )
    frames = data["frames"][first:after]
    rest = [
        next(f for f in reversed(frames) if f["count"] <= until.get(i, end))["poses"][i][:2]
        for i in range(len(data["dancers"]))
    ]
    return [
        [
            pose[:2] if frame["count"] <= until.get(i, end) else rest[i]
            for i, pose in enumerate(frame["poses"])
        ]
        for frame in frames
    ]


def movers(frames, event):
    """The dancers who have a path: those dancing the move who go anywhere in it."""
    return [i for i in event["dancing"] if any(frame[i] != frames[0][i] for frame in frames)]


def remaining(points):
    """The distance still to go from each point of a track."""
    left = [0.0] * len(points)
    for k in range(len(points) - 2, -1, -1):
        left[k] = left[k + 1] + dist(points[k], points[k + 1])
    return left


def leaders_of(frames, i, others):
    """The dancers `i` follows: those who, for much of the move, are on the line ahead and
    travelling along it the same way. One who crosses the line, stands on it or comes the other
    way is not followed."""
    track = [frame[i] for frame in frames]
    left, last = remaining(track), len(track) - 1
    sample, thin = max(1, ceil(last / 32)), max(1, ceil(last / 128))
    tally = {o: {"along": 0, "against": 0, "early": 0} for o in others}
    asked = 0
    for t in range(0, last, sample):
        if left[t + 1] <= 2 * LANE:
            break
        asked += 1
        for o in others:
            (ox, oy), (nx, ny) = frames[t][o], frames[t + 1][o]
            vx, vy = nx - ox, ny - oy
            speed = dist((0, 0), (vx, vy))
            for k in range(t + 1, last, thin):
                if left[k] <= 2 * LANE:
                    break
                x, y = track[k]
                if (x - ox) ** 2 + (y - oy) ** 2 >= (1.5 * LANE) ** 2:
                    continue
                dx, dy = track[k + 1][0] - x, track[k + 1][1] - y
                along = speed > 0.2 and dx * vx + dy * vy > 0.5 * speed * dist((0, 0), (dx, dy))
                tally[o]["along" if along else "against"] += 1
                tally[o]["early"] += along and asked <= 4
                break

    # One who is ahead on the line as the move begins and walks off its end is followed too.
    # One who comes by its end going some other way, as round a ring the other way, is not.
    finish = next((k for k in range(last - 1, -1, -1) if dist(track[k], track[last]) > 1), 0)
    ex, ey = track[last][0] - track[finish][0], track[last][1] - track[finish][1]

    def off_end(o):
        def leaving(t):
            (ax, ay), (bx, by) = frames[t][o], frames[min(t + 1, last)][o]
            vx, vy = bx - ax, by - ay
            # Standing there counts; moving counts when it is along the line.
            return vx * ex + vy * ey >= 0.5 * dist((0, 0), (vx, vy)) * dist((0, 0), (ex, ey))

        return any(
            dist(frames[t][o], track[last]) < 1.5 * LANE and leaving(t) for t in range(1, last + 1)
        )

    def followed(o):
        along, against, early = (tally[o][key] for key in ("along", "against", "early"))
        return (
            asked > 1
            and against <= along / 2
            and (along >= 0.3 * asked or early >= 2 and against <= 1 and off_end(o))
        )

    return [o for o in others if followed(o)]


def cut_points(frames, i, leaders):
    """For each frame of the move, how far along the track of `i` their path is drawn, counted
    in frames. A follower's path runs to the dancer in front: the first point ahead where it
    comes nearest to them. Once that dancer stops for good, leaves the line or is past the end,
    the path runs on to its own end, gathering speed."""
    track = [frame[i] for frame in frames]
    last = len(track) - 1
    togo = {o: remaining([frame[o] for frame in frames]) for o in leaders}

    # Measured once: the path is run twice, and asks after each leader more than once a frame.
    @cache
    def distances(o, t):
        spot = frames[t][o]
        return [dist(spot, point) for point in track[t + 1 :]]

    def run(free):
        met = set()
        reached, pace, freed = 0, 1, last
        cut = []
        for t, frame in enumerate(frames):
            start = max(ceil(reached), t + 1)
            near = max(t + 1, start - 4)

            def same_way(o, k, t=t, frame=frame):
                """Whether `o` is travelling along the track at its point `k`, not against it."""
                (ax, ay), (bx, by) = frame[o], frames[min(t + 1, last)][o]
                (cx, cy), (dx, dy) = track[k], track[min(k + 1, last)]
                return (bx - ax) * (dx - cx) + (by - ay) * (dy - cy) > 0

            # The search begins a little behind the path's end, so a path that has run a step
            # past the dancer in front waits there for them and is not taken to have lost them.
            # One met there coming the other way is only passing, and does not hold the path.
            def ahead(o, start=start, near=near):
                found = reach(o, near)
                return found if found >= start or same_way(o, found) else reach(o, start)

            def reach(o, start, t=t):
                far = distances(o, t)[start - t - 1 :]
                if min(far) <= 1.5 * LANE:
                    met.add(o)
                elif o in met:
                    # One who has been on the line and left it no longer cuts it short.
                    return last
                # The first place the track comes to them and clearly draws away again. Coming
                # no nearer than across the floor is not coming to them: the search goes on.
                first, begin = 0, 0
                for k in range(1, len(far)):
                    if far[k] < far[first]:
                        first = k
                    elif first > begin and far[k] - far[first] > 2 * LANE:
                        if far[first] <= REACH:
                            break
                        first = begin = k
                if far[first] > REACH:
                    return last
                low = far[first]
                while first and far[first - 1] <= low + LANE / 3:
                    first -= 1
                return start + first

            if start >= last or t >= free:
                stop = last
            else:
                # One who only pauses is still followed; one with nowhere left to go is not.
                stop = max(start, min([last, *(ahead(o) for o in leaders if togo[o][t] >= 2)]))
            if stop == last and start < last:
                freed = min(freed, t)
            if t:
                stop = min(stop, reached + min(pace + 0.35, 5, (last - reached) / 4 + 1))
                pace = max(1, stop - reached)
            reached = stop
            cut.append(reached)
        return cut, freed

    # The path is let go as the one in front begins to slow, so it keeps its pace.
    cut, freed = run(last)
    if freed < 2 or freed >= last:
        return cut
    start = max(1, freed - 12)
    gains = [cut[k] - cut[k - 1] for k in range(start, freed)]
    slow = next((k for k, gain in enumerate(gains) if gain < 0.95 * max(gains)), None)
    return cut if slow is None else run(start + slow)[0]


def stubs(data, event):
    """The followers whose path, for most of a count, shows next to nothing of a long way
    still to go. A path cut that short tells nobody where its dancer is going."""
    frames = tracks(data, event)
    found = []
    for following in event.get("paths", []):
        left = remaining([frame[following["dancer"]] for frame in frames])
        short = sum(
            left[t] > 10 * LANE and left[t] - left[min(len(left) - 1, round(far))] < 2.5 * LANE
            for t, far in enumerate(following["cut"])
        )
        if following["leaders"] and short > 6:
            found.append(following["dancer"])
    return found


def even(cut):
    """Averaged over a few frames, so a path's end keeps an even pace."""
    return [sum(near) / len(near) for near in (cut[max(0, t - 3) : t + 4] for t in range(len(cut)))]


# Every round of a dance traces the same paths, with the couples in one another's places. What
# was found for a dancer is kept by the shape of their track and of all the others.
_found = {}


def followed_path(frames, i, others, shapes):
    """The dancers `i` follows, and how far along their track the path is drawn: or None."""
    ranked = sorted(others, key=lambda o: shapes[o])
    key = (shapes[i], *(shapes[o] for o in ranked))
    if key not in _found:
        if len(_found) > 5000:
            _found.clear()
        leaders = leaders_of(frames, i, ranked)
        cut = leaders and [round(far, 3) for far in even(cut_points(frames, i, leaders))]
        _found[key] = [ranked.index(o) for o in leaders], cut
    places, cut = _found[key]
    return {"dancer": i, "leaders": sorted(ranked[k] for k in places), "cut": list(cut)}


def shape(track):
    return sha1(array("d", (round(v, 6) + 0.0 for point in track for v in point))).digest()


def followers(data, event, ahead=None):
    """The dancers of a move whose paths end at another dancer: for each, the `leaders` they
    follow and `cut`, how far along their track the path is drawn at each frame of the move,
    counted in frames. Every other path is drawn to its end throughout.

    A movement whose whole paths would cross and recross shows each path only so far `ahead`
    of its dancer instead, as a share of the movement."""
    frames = tracks(data, event)
    moving = movers(frames, event)
    if ahead:
        last = len(frames) - 1
        step = ahead * last
        return [
            {
                "dancer": i,
                "leaders": [],
                "cut": [round(min(last, t + step), 3) for t in range(last + 1)],
            }
            for i in moving
        ]
    shapes = {i: shape([frame[i] for frame in frames]) for i in moving}
    paths = [followed_path(frames, i, [o for o in moving if o != i], shapes) for i in moving]
    return [path for path in paths if path["leaders"]]
