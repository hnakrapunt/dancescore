"""What could be danced at a place in a round, found by dancing the round on from there."""

from copy import deepcopy
from typing import NamedTuple

from .compiler import ProgressionError, check_place, compile_document, groups_after
from .errors import DanceError
from .movement import movement_frames

# The most ways to finish a round that are offered.
WAYS = 8


class Floor(NamedTuple):
    """The floor between two moves: where everyone is, who dances with whom, and the count."""

    poses: list
    groups: list
    at: int = 0


class Round:
    """The first round of a dance, to be danced one move at a time."""

    def __init__(self, document, library):
        empty = {**document, "sections": [{"label": "A", "sequence": []}]}
        start = compile_document(empty, library, samples=1, paths=False, draft=True)
        self.library = library
        self.formation = start.data["formation"]
        self.couples = len(start.data["dancers"]) // len(library.formations[self.formation]["unit"])
        self.dancers, poses, groups, self.check_end = start.floor
        self.start = Floor(poses, groups)
        self.shape = library.formations[self.formation]
        self.figures = [
            name for name in library.figures if self.formation in library.danced_in(name)
        ]
        self.known = {}

    def dance(self, floor, step):
        """The floor after one more move. A move that cannot be danced here is an error."""
        poses, groups, at = floor
        for name, definition, params, *_ in self.library.expand([step], self.couples, at):
            check_place(self.formation, self.couples, name, definition)
            movement = self.library.movements[definition["motion"]]
            frames = movement_frames(movement, params, poses, self.dancers, groups, 1)
            poses = deepcopy(frames[-1]["poses"])
            groups = groups_after(self.shape, self.start.poses, poses, groups)
            at += params["counts"]
        return Floor(poses, groups, at)

    def state(self, floor):
        """What of the floor decides how the round can go on."""
        return (
            tuple(round(value, 2) for pose in floor.poses for value in pose),
            floor.at,
            str(floor.groups),
        )

    def trouble(self, floor, rest, index=0):
        """The first of the moves still to come that cannot be danced, and why. Past the last of
        them is the end of the round, which may not be where it must. Nothing if all is well."""
        key = (index, self.state(floor))
        if key not in self.known:
            try:
                if index == len(rest):
                    self.check_end(floor.poses)
                    self.known[key] = None
                else:
                    self.known[key] = self.trouble(self.dance(floor, rest[index]), rest, index + 1)
            except DanceError as exc:
                self.known[key] = (index, str(exc))
        return self.known[key]


def named(step):
    return step if isinstance(step, str) else next(iter(step))


def choices(document, library, s, k, options=None):
    """What stands against each step that could be danced at a place in the round, by its key in
    `options`, or by name for all the figures there are: `refused`, with why it cannot be there,
    or `warned`, with what it would break that is sound now. A figure that would leave a
    finished round unfinished is refused as the last one, since others can be added before it. Nothing is known of a
    place after a move that cannot be danced itself."""
    steps = [step for section in document["sections"] for step in section["sequence"]]
    place = sum(len(section["sequence"]) for section in document["sections"][:s]) + k
    rest = steps[place + 1 :]
    result = {"refused": {}, "warned": {}}
    try:
        part = Round(document, library)
        floor = part.start
        for step in steps[:place]:
            floor = part.dance(floor, step)
    except DanceError:
        return result
    try:
        now = part.trouble(part.dance(floor, steps[place]), rest)
        # How far the round is sound now. Its end counts as one more move.
        sound = len(rest) + 1 if now is None else now[0]
    except DanceError:
        # With this move broken the end is not known, but the moves to come should be danced.
        sound = len(rest)
    for key, step in (options or {name: name for name in part.figures}).items():
        try:
            trouble = part.trouble(part.dance(floor, step), rest)
        except DanceError as exc:
            result["refused"][key] = str(exc)
            continue
        if trouble and trouble[0] < sound:
            index, reason = trouble
            if index == len(rest):
                result["warned" if rest or options else "refused"][key] = (
                    "Leaves the round unfinished"
                )
            else:
                broken = named(rest[index])
                result["warned"][key] = f"Breaks {broken}: {reason[0].lower()}{reason[1:]}"
    return result


def variants(library, name):
    """A figure as it is, and with each one of its choices made another way."""
    yield name
    figure = library.figures[name]
    for key, spec in figure.get("parameters", {}).items():
        allowed = [
            value for part in (spec, *spec.get("allOf", [])) for value in part.get("enum", [])
        ]
        for value in dict.fromkeys(allowed):
            if value != figure["defaults"][key]:
                yield {name: {key: value}}


def finishes(document, library):
    """Ways to finish a round that does not yet end where it must: one move, or two where no
    one move will do. Those that fill out the music's phrase come first."""
    steps = [step for section in document["sections"] for step in section["sequence"]]
    phrase = 8 * document.get("counts-per-bar", 2)
    try:
        part = Round(document, library)
        floor = part.start
        for step in steps:
            floor = part.dance(floor, step)
    except DanceError:
        return []

    def after(floor, tries):
        """Each move that can be danced from here, and the floor it leaves."""
        for step in tries:
            try:
                yield step, part.dance(floor, step)
            except DanceError:
                continue

    def ends(floor):
        try:
            part.check_end(floor.poses)
        except ProgressionError:
            return False
        return True

    every = [step for name in part.figures for step in variants(library, name)]
    first = list(after(floor, every))
    ways = [([step], end) for step, end in first if ends(end)]
    if not ways:
        # Many moves leave the same floor, and need only be danced on from once.
        middles = {}
        for step, middle in first:
            if isinstance(step, str):
                middles.setdefault(part.state(middle), (step, middle))
        ways = [
            ([step, last], end)
            for step, middle in middles.values()
            for last, end in after(middle, part.figures)
            if ends(end)
        ]
    ways.sort(key=lambda way: (way[1].at % phrase != 0, sum(isinstance(s, dict) for s in way[0])))
    found, seen = [], set()
    for moves, end in ways:
        if len(found) == WAYS:
            break
        # One way to dance each figure is enough to choose from.
        figures = tuple(named(step) for step in moves)
        if figures in seen:
            continue
        # The later rounds must go as the first does.
        whole = [{"label": "A", "sequence": [*steps, *moves]}]
        try:
            compile_document({**document, "sections": whole}, library, samples=1, paths=False)
        except DanceError:
            continue
        seen.add(figures)
        found.append({"moves": moves, "counts": end.at - floor.at})
    return found
