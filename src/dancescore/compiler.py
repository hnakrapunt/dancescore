"""Expand figures into one explicit, sampled choreography and cue timeline."""

import base64
import itertools
import re
from bisect import bisect_left
from copy import deepcopy
from dataclasses import dataclass, field
from math import atan2, ceil, dist, pi
from pathlib import Path

from jsonschema import Draft7Validator

from .errors import placed
from .geometry import angle_to, ease, rotate, swell, unhurried
from .library import DanceError, Library, load_yaml, say
from .movement import close, movement_frames
from .paths import followers
from .schema import REPEATS, dance_schema

# The most a dancer turns in a count, in degrees: half a turn takes three quarters of a count.
TURN = 240
# Nearer than this, two dancers are beside each other and could turn into one another.
BESIDE = 90
# How far each of two neighboring couples waiting out moves away to turn past the other.
WAITING_ROOM = 24
# The farthest a standing dancer steps aside to let others pass.
STEP_ASIDE = 48


class ProgressionError(DanceError):
    """A round that was danced, but left the dancers in the wrong places for the next one."""

    def __init__(self, message):
        super().__init__(message, ["end"])


@dataclass
class Compiled:
    data: dict
    warnings: list[str]
    # What a draft still lacks before it is a whole dance.
    unfinished: list[str] = field(default_factory=list)
    # Where the last round left off: its figures, and the dancers, their places and their sets.
    score: list = field(default_factory=list)
    floor: tuple = ()


def location(node, path):
    line, col = 0, 0
    try:
        for key in path:
            line, col = node.lc.item(key) if isinstance(key, int) else node.lc.key(key)
            node = node[key]
    except (AttributeError, KeyError, IndexError, TypeError):
        pass
    return line + 1, col + 1


def taking_part(in_place, frames):
    """The dancers who dance a figure. The others stand, or step aside and back to let it pass."""
    first, last = frames[0]["poses"], frames[-1]["poses"]
    held = {i for frame in frames for a, b, *_ in frame["hands"] for i in (a, b)}

    def dances(i):
        reach = max(dist(frame["poses"][i][:2], first[i][:2]) for frame in frames)
        return reach > 0 and (
            in_place or i in held or reach > STEP_ASIDE or not close(first[i], last[i])
        )

    return [i for i in range(len(first)) if dances(i)]


def compile_file(path, samples=8):
    path = Path(path).resolve()
    return compile_source(path, load_yaml, samples, Path.read_bytes)


def own_music(document, path, read):
    """The tune a dance brings for the player: a MIDI file beside the dance, carried in the
    compiled dance, or the address of one for the player to fetch. Where files cannot be
    read, as for a dance opened alone in a browser, a file is left out."""
    music = document.get("music")
    if not music:
        return None
    if ("file" in music) == ("url" in music):
        raise DanceError("music: give a file or a url")
    lead = {"lead-in": music.get("lead-in", 0)}
    if "url" in music:
        return {"name": music["url"].rstrip("/").rsplit("/", 1)[-1], "url": music["url"], **lead}
    name = music["file"]
    if Path(name).name != name:
        raise DanceError("music.file: name a MIDI file beside the dance")
    try:
        data = read and read(path.parent / name)
    except OSError as exc:
        raise DanceError(f"music.file: cannot read {name}") from exc
    if not data:
        return None
    if data[:4] != b"MThd":
        raise DanceError(f"music.file: {name} is not a MIDI file")
    return {"name": name, "data": base64.b64encode(data).decode(), **lead}


def compile_source(path, loader, samples=8, read=None, draft=False):
    document = loader(path)
    if not isinstance(document, dict):
        raise DanceError(f"{path}:1:1: Expected a dance mapping")
    library_paths = document.get("libraries", [])
    if not isinstance(library_paths, list) or any(not isinstance(p, str) for p in library_paths):
        raise DanceError(f"{path}:1:1: libraries must be a list of file paths")
    library = Library([path.parent / p for p in library_paths], loader=loader)
    errors = sorted(
        Draft7Validator(dance_schema(library)).iter_errors(document),
        key=lambda e: len(e.absolute_path),
        reverse=True,
    )
    if errors:
        error = errors[0]
        # Get the useful leaf rather than the huge anyOf inventory.
        trail = list(error.absolute_path)
        if trail and trail[0] in ("sequence", "sections"):
            try:
                sections = document.get("sections", [{"sequence": document.get("sequence", [])}])
                for s, section in enumerate(sections):
                    for k, step in enumerate(section.get("sequence", [])):
                        with placed(*step_path(document, s, k)):
                            library.step(step)
            except (DanceError, AttributeError, TypeError) as exc:
                line, col = location(document, trail)
                raise DanceError(f"{path}:{line}:{col}: {exc}", getattr(exc, "at", trail)) from exc
        line, col = location(document, trail)
        raise DanceError(f"{path}:{line}:{col}: {error.message}", trail)
    try:
        result = compile_document(document, library, samples, draft=draft)
        music = own_music(document, path, read)
        return Compiled(
            {**result.data, **({"music": music} if music else {})},
            result.warnings,
            result.unfinished,
        )
    except DanceError as exc:
        line, col = location(document, exc.at)
        raise DanceError(f"{path}:{line}:{col}: {exc}", exc.at) from exc


def step_path(document, s, k):
    """The path to a figure in a dance written in sections, or as one run of figures."""
    return ("sections", s, "sequence", k) if "sections" in document else ("sequence", k)


def check_place(library, formation, name, definition, score):
    """The library says where, and when in the round, each figure may be danced."""
    if formation not in definition["formations"]:
        raise DanceError(
            f"{name} is not danced in {formation}. "
            f"Its formations: {', '.join(definition['formations'])}"
        )
    after = definition.get("after")
    if after and not any(library.is_a(earlier, after) for earlier, *_ in score):
        raise DanceError(f"{name} must come after {after} in the round")
    if score and score[-1][1].get("changes-partners"):
        raise DanceError(f"{score[-1][0]} changes partners, so it must end the round")


def refusals(document, library, s, k):
    """Why each figure of the formation that cannot be danced at this place in the round
    cannot. Nothing is known of a place after a figure that cannot be danced itself."""
    before = [dict(section) for section in document["sections"][: s + 1]]
    before[s]["sequence"] = before[s]["sequence"][:k]
    for section in before:
        section.pop("counts", None)
    try:
        so_far = compile_document(
            {**document, "sections": before}, library, samples=1, paths=False, draft=True
        )
    except DanceError:
        return {}
    formation, (dancers, places, groups) = so_far.data["formation"], so_far.floor
    size = len(library.formations[formation]["unit"])
    found = {}
    for name in library.figures:
        if formation not in library.danced_in(name):
            continue
        poses, score = deepcopy(places), list(so_far.score)
        try:
            for part, definition, params, *_ in library.expand(
                [name], len(dancers) // size, so_far.data["cycle-counts"]
            ):
                check_place(library, formation, part, definition, score)
                movement = library.movements[definition["motion"]]
                poses = deepcopy(
                    movement_frames(movement, params, poses, dancers, groups, 1)[-1]["poses"]
                )
                score.append((part, definition))
        except DanceError as exc:
            found[name] = str(exc)
    return found


def compile_document(document, library, samples=8, paths=True, draft=False):
    """`draft` compiles one round of a dance that does not yet end where it must, and says so
    in the result's `unfinished`."""
    unfinished = []
    formation = document.get("formation", "two-couple-proper")
    shape = library.formations[formation]
    size = len(shape["unit"])
    progressive = shape["rounds"] == "minor-sets"
    whole = shape["rounds"] == "to-the-bottom"
    mixer = shape["rounds"] == "next-partner"
    passes = shape["partners-on"]
    improper = shape["waiting"] == "cross-over"

    def members(c):
        return list(range(size * c, size * c + size))

    fixed = shape.get("couples")
    couples = document.get("couples", fixed or 4)
    if fixed and couples != fixed:
        raise DanceError(f"{formation} requires couples: {fixed}", ["couples"])
    if couples < shape["fewest"]:
        raise DanceError(f"{formation} requires at least {shape['fewest']} couples", ["couples"])
    with placed("repeats"):
        repeats = library.amount(document.get("repeats", 4), couples, "repeats", REPEATS)
    if draft:
        repeats = 1
    tempo = document.get("tempo", 112)
    sections = document.get(
        "sections", [{"label": "Dance", "sequence": document.get("sequence", [])}]
    )
    score = []
    section_info = []
    cycle = moves = 0
    for s, section in enumerate(sections):
        start = cycle
        for k, step in enumerate(section["sequence"]):
            at = step_path(document, s, k)
            with placed(*at):
                for name, definition, params, said, ahead in library.expand([step], couples, cycle):
                    check_place(library, formation, name, definition, score)
                    if len(score) >= 1024:
                        raise DanceError("Expanded dance exceeds 1024 figures")
                    score.append(
                        (name, definition, params, section["label"], cycle, said, ahead, at, moves)
                    )
                    cycle += params["counts"]
            moves += 1
        expected = section.get("counts", cycle - start)
        if abs(cycle - start - expected) > 1e-6:
            raise DanceError(
                f"Section {section['label']}: expected {expected} counts, got {cycle - start}",
                ["sections", s],
            )
        section_info.append({"label": section["label"], "start": start, "counts": cycle - start})
    if cycle > 4096 or len(score) > 1024:
        raise DanceError("Expanded dance exceeds 4096 counts or 1024 figures")
    dancers, poses = library.start(formation, couples)
    directions = {c: 1 if c % 2 == 0 else -1 for c in range(couples)}
    frames = [{"count": 0, "poses": deepcopy(poses), "hands": []}]
    events, cues, warnings = [], [], []
    longways_groups = []
    mixer_pairs = []
    places = []
    calling = {
        "profile": "concise",
        "fade-after": 4,
        "speech-rate": 180,
        **document.get("calling", {}),
    }
    for repetition in range(repeats):
        # Resolve grouping from physical positions; never teleport dancers to implement progression.
        order = sorted(range(couples), key=lambda c: sum(poses[i][1] for i in members(c)))
        groups, active_couples = [], set()
        if progressive:
            for a, b in itertools.pairwise(order):
                if directions[a] == 1 and directions[b] == -1:
                    groups.append(members(a) + members(b))
                    active_couples.update((a, b))
        elif mixer:
            # IDs and colors stay with the original dancers. Each round a man's partner is
            # the woman so many couples further on, as the formation says.
            groups = [
                [2 * c, 2 * ((c + passes * repetition) % couples) + 1] for c in range(couples)
            ]
            mixer_pairs.append(groups)
            active_couples = set(range(couples))
        else:
            groups = [list(range(2 * couples))]
            active_couples = set(range(couples))
        waiting = [members(c) for c in order if c not in active_couples]
        if progressive:
            # In floor order, each group is a hands four or a couple waiting out.
            longways_groups.append(
                sorted(groups + waiting, key=lambda g: order.index(g[0] // size))
            )
        # A couple's place is the number a caller uses for it this round: ones and twos
        # within each minor set, with -1 for a couple waiting out.
        positions = [order.index(d["couple"]) if whole else d["couple"] for d in dancers]
        if progressive:
            positions = [-1] * len(dancers)
            for group in groups:
                for slot, dancer in enumerate(group):
                    positions[dancer] = slot // size
        places.append(positions)
        before = deepcopy(poses)
        waiting_progress = through = 0
        for index, (name, definition, params, section, offset, said, ahead, at, move) in enumerate(
            score
        ):
            start = repetition * cycle + offset
            movement = library.movements[definition["motion"]]
            try:
                # End effects run against the round's original positions, even across short figures.
                local = movement_frames(movement, params, poses, dancers, groups, samples)
                if improper and waiting:
                    for frame in local:
                        t = min(1, (waiting_progress + frame["count"]) / 8)
                        for a, b in waiting:
                            # Two couples out side by side ease apart as they cross over.
                            away = sum(
                                (before[a][1] - before[other][1]) / 160
                                for other, _ in waiting
                                if abs(abs(before[a][1] - before[other][1]) - 160) < 0.01
                            )
                            centre = [(before[a][0] + before[b][0]) / 2, before[a][1]]
                            aside = away * WAITING_ROOM * swell(t)
                            for i in (a, b):
                                x, y = rotate(before[i], centre, pi * t)
                                frame["poses"][i][:2] = [round(x, 5), round(y + aside, 5)]
                            frame["poses"][a][2] = angle_to(frame["poses"][a], frame["poses"][b])
                            frame["poses"][b][2] = angle_to(frame["poses"][b], frame["poses"][a])
                elif waiting:
                    # A couple who arrive at an end facing out of the set, as after leading up
                    # from an arch, turn toward each other to face back in while they wait.
                    # Anyone else left facing some other way, as after a star, turns the short
                    # way to face across the set, where that is how the dance began.
                    middle = sum(pose[1] for pose in before) / len(before)
                    for frame in local:
                        t = ease((waiting_progress + frame["count"]) / 4)
                        for i in (i for pair in waiting for i in pair):
                            out = 0 if before[i][1] < middle else 180
                            partner = 90 if before[i][0] < 0 else 270
                            if abs((before[i][2] - out + 180) % 360 - 180) < 45:
                                way = 1 if (partner - before[i][2]) % 360 < 180 else -1
                                turn = way * 180
                            elif frames[0]["poses"][i][2] % 180 == 90:
                                turn = (partner - before[i][2] + 180) % 360 - 180
                            else:
                                turn = 0
                            if turn:
                                frame["poses"][i][2] = round((before[i][2] + turn * t) % 360, 5)
                if waiting:
                    waiting_progress += params["counts"]
            except DanceError as exc:
                raise DanceError(f"Round {repetition + 1}, {section}, {name}: {exc}", at) from exc
            dancing = taking_part(movement.in_place, local)
            poses = deepcopy(local[-1]["poses"])
            for frame in local[1:]:
                frame["count"] = round(frame["count"] + start, 6)
                frames.append(frame)
            event = {
                "figure": name,
                "parameters": deepcopy(params),
                "section": section,
                "round": repetition + 1,
                "dancing": dancing,
                "start": start,
                "counts": params["counts"],
                # Which of the moves written in the dance this is part of.
                "move": move,
                "teaching": say(definition["teaching"], params),
                "call": say(definition["call"], params),
            }
            # Some dancers carry on through the next figure, and their paths are shown whole.
            # A couple still crossing over when a short figure ends: to where the crossing ends.
            carrying = []
            if improper and waiting and waiting_progress < 8:
                crossed = start + params["counts"] + 8 - waiting_progress
                carrying.append(
                    {
                        "dancers": sorted(i for pair in waiting for i in pair),
                        "until": min(crossed, start - offset + cycle),
                    }
                )
            # In a sequence that shows its paths whole, whoever danced the figure before and
            # dances this one too: to the end of the sequence.
            if through:
                keeping = sorted(set(events[-1]["dancing"]) & set(dancing))
                if keeping:
                    events[-1].setdefault("onward", []).append(
                        {"dancers": keeping, "until": start + params["counts"] + ahead}
                    )
            through = ahead
            if carrying:
                event["onward"] = carrying
            events.append(event)
            # A figure called as part of a sequence is named in the list but not called itself.
            text = said["teaching" if calling["profile"] == "teaching" else "call"]
            if text and repetition < calling["fade-after"]:
                spoken_counts = (
                    max(1, len(re.findall(r"\S+", text))) * tempo / calling["speech-rate"]
                )
                margin = 0.5
                lead = params.get("lead", calling.get("lead"))
                if lead is None:
                    # Add whole counts for longer prompts without anticipating the previous move.
                    lead = min(library.call_lead["maximum"], max(2, ceil(spoken_counts + margin)))
                    if cues:
                        available = int(start - cues[-1]["action-start"] - margin)
                        lead = min(lead, max(2, available))
                cue = {
                    "start": start - lead,
                    "end": start - lead + spoken_counts,
                    "deadline": start - margin,
                    "action-start": start,
                    "text": text,
                    "figure": name,
                    "round": repetition + 1,
                }
                if cue["end"] > cue["deadline"]:
                    warnings.append(
                        f"Round {repetition + 1}, {name}: estimated call overruns its window by "
                        f"{cue['end'] - cue['deadline']:.1f} counts"
                    )
                if cues and cue["start"] < cues[-1]["end"]:
                    warnings.append(
                        f"Round {repetition + 1}, {name}: estimated call overlaps previous call"
                    )
                cues.append(cue)
        # A dance still being written is shown as far as it goes, and says what it lacks.
        try:
            if progressive:
                for group in groups:
                    a, b = group[0] // size, group[size] // size
                    for c, target in [(a, before[size * b][1]), (b, before[size * a][1])]:
                        for i in members(c):
                            expected_x = before[i][0]
                            if not close(poses[i], [expected_x, target]):
                                raise ProgressionError(
                                    f"Round {repetition + 1}: progression failed. {dancers[i]['id']} does not "
                                    "end in the next place: ones and twos must change places and keep their sides"
                                )
                for out in waiting:
                    directions[out[0] // size] *= -1
                    if any(abs(poses[i][1] - before[i][1]) > 0.01 for i in out):
                        raise ProgressionError(
                            "Dancers waiting out must remain at their end of the set"
                        )
            elif whole:
                for row, c in enumerate(order[1:] + order[:1]):
                    if not close(poses[2 * c], [-80, 160 * row]) or not close(
                        poses[2 * c + 1], [80, 160 * row]
                    ):
                        raise ProgressionError(
                            "The top couple must finish at the bottom and the others one place up, "
                            "on proper sides"
                        )
            elif mixer:
                # A shared rotation is immaterial. Check all actual places against
                # the starting formation with the next round's partners.
                origin = frames[0]["poses"]
                rotation = atan2(poses[0][1], poses[0][0]) - atan2(origin[0][1], origin[0][0])
                for c in range(couples):
                    for place, i in [
                        (2 * c, 2 * c),
                        (2 * c + 1, 2 * ((c + passes * (repetition + 1)) % couples) + 1),
                    ]:
                        if not close(poses[i], rotate(origin[place], (0, 0), rotation)):
                            raise ProgressionError(
                                "Mixer progression must finish beside the next partner"
                            )
            elif any(not close(a, b) for a, b in zip(poses, before)):
                raise ProgressionError(
                    "Fixed-set sequence does not return dancers to their starting places"
                )
        except ProgressionError as exc:
            if not draft:
                raise
            unfinished.append(str(exc))
    # Nobody turns in an instant: a figure that ends by facing a new way turns to it in time.
    begun = {round(event["start"], 6) for event in events}
    opening = {k + 1 for k, frame in enumerate(frames) if round(frame["count"], 6) in begun}
    for i in range(len(dancers)):
        beside = {
            k
            for k, frame in enumerate(frames)
            if any(
                j != i and dist(pose[:2], frame["poses"][i][:2]) < BESIDE
                for j, pose in enumerate(frame["poses"])
            )
        }
        calm = unhurried(
            [frame["poses"][i][2] for frame in frames], opening, TURN / samples, beside
        )
        for frame, facing in zip(frames, calm):
            frame["poses"][i][2] = facing
    preroll = max(0, -min((c["start"] for c in cues), default=0))
    for event in events:
        motion = library.figures[event["figure"]]["motion"]
        ahead = library.number(
            library.movements[motion].paths_ahead,
            couples,
            f"{motion}.paths-ahead",
            {"type": ["number", "null"], "exclusiveMinimum": 0, "maximum": 1},
        )
        # Working out where each path ends is most of the work, and a caller who only wants
        # to know where the dancers are can go without.
        if paths and (following := followers({"frames": frames, "dancers": dancers}, event, ahead)):
            event["paths"] = following
    return Compiled(
        {
            "format": "dancescore-compiled/0.1",
            "title": document["title"],
            "formation": formation,
            "units": shape["units"],
            "lengthwise": shape["lengthwise"],
            "listing": library.listing(formation, couples),
            "tempo": tempo,
            "counts-per-bar": document.get("counts-per-bar", 2),
            "cycle-counts": cycle,
            "duration-counts": cycle * repeats,
            "preroll-counts": preroll,
            "libraries": library.ids,
            "source": dict(document.get("source", {})),
            "appearance": dict(document.get("appearance", {})),
            "dancers": dancers,
            "longways-groups": longways_groups,
            "mixer-pairs": mixer_pairs,
            "places": places,
            "sections": section_info,
            "events": events,
            "cues": cues,
            "frames": frames,
        },
        warnings,
        unfinished,
        score,
        (dancers, poses, groups),
    )


def normalise_angles(data):
    """Unwind each dancer's facing so a player can interpolate it without spinning the long way."""
    data = deepcopy(data)
    previous = data["frames"][0]["poses"]
    for frame in data["frames"][1:]:
        for i, p in enumerate(frame["poses"]):
            p[2] = previous[i][2] + ((p[2] - previous[i][2] + 180) % 360 - 180)
        previous = frame["poses"]
    return data


def figure_paths(data):
    """Use the same sampled tracks as playback, including both boundary poses."""
    frames = data["frames"]
    start = 0
    for event in data["events"]:
        stop = bisect_left(
            frames, event["start"] + event["counts"], lo=start, key=lambda frame: frame["count"]
        )
        paths = []
        for i in range(len(data["dancers"])):
            points = [frame["poses"][i][:2] for frame in frames[start : stop + 1]]
            if any(point != points[0] for point in points):
                paths.append(points)
        yield paths
        start = stop
