"""Render the player page from the resolved timeline."""

import base64
import json
import re
from bisect import bisect_left
from copy import deepcopy
from functools import cache
from html import escape
from importlib.resources import files

# Couples differ in lightness as well as hue, so they stay apart without full color vision.
# Earlier entries are the most distinct, since most dances use the first few.
PALETTE = ["#85a5e0", "#7f2408", "#568153", "#533b69", "#b19452", "#2d6a5d", "#c9688c", "#728dbb"]


@cache
def theme_css():
    templates = files("dancescore").joinpath("templates")
    fonts = templates.joinpath("fonts")

    def embed_font(match):
        payload = base64.b64encode(fonts.joinpath(match[1]).read_bytes()).decode("ascii")
        return f"data:font/woff2;base64,{payload}"

    css = re.sub(r"fonts/([\w-]+\.woff2)", embed_font, templates.joinpath("theme.css").read_text())
    licenses = "\n\n".join(
        fonts.joinpath(name).read_text() for name in ("alegreya-OFL.txt", "atkinson-OFL.txt")
    )
    return f"/*\n{licenses}\n*/\n{css}"


def styled_template(name):
    templates = files("dancescore").joinpath("templates")
    template = templates.joinpath(name).read_text().replace("/* __THEME__ */", theme_css(), 1)
    if "<!-- emblem -->" in template:
        template = template.replace(
            "<!-- emblem -->", templates.joinpath("emblem.svg").read_text().strip(), 1
        )
    return template


def normalise_angles(data):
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


def html_player(data):
    template = styled_template("player.html")
    encoded = (
        json.dumps(data, separators=(",", ":"), ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    source = data.get("source", {})
    parts = []
    for key, value in source.items():
        if key == "url" and value.startswith(("https://", "http://")):
            parts.append(f'<a href="{escape(value)}" target="_blank" rel="noreferrer">Source ↗</a>')
        elif key == "notes":
            parts.append(escape(value))
        elif key == "aliases":
            parts.append(escape("Also called " + ", ".join(value)))
        else:
            parts.append(escape(f"{key.capitalize()} · {value}"))
    # Do one-pass replacement: source titles must not be interpreted as template tokens.
    replacements = {
        "__TITLE__": escape(data["title"]),
        "__DATA__": encoded,
        "__PALETTE__": json.dumps(PALETTE),
        "__SOURCE__": " · ".join(parts),
        "__GIFENC__": files("dancescore").joinpath("templates/gifenc.js").read_text(),
        "__GIF_EXPORT__": files("dancescore").joinpath("templates/export-gif.js").read_text(),
    }
    return re.sub(
        "|".join(re.escape(k) for k in replacements),
        lambda match: replacements[match.group()],
        template,
    )
