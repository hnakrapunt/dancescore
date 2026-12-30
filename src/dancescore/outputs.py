"""Build the pages the app is made of. The compiler itself returns only a dance's data."""

import base64
import json
import re
from functools import cache
from importlib.resources import files

# Couples differ in lightness as well as hue, so they stay apart without full color vision.
# Earlier entries are the most distinct, since most dances use the first few.
PALETTE = ["#85a5e0", "#7f2408", "#568153", "#533b69", "#b19452", "#2d6a5d", "#c9688c", "#728dbb"]
# Where a page that stands alone carries its dance.
ISLAND = '<script id="dance" type="application/json">'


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


def embedded_json(value):
    """JSON that is safe inside a script element, whatever text the value holds."""
    return (
        json.dumps(value, separators=(",", ":"), ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )


@cache
def _player():
    templates = files("dancescore").joinpath("templates")
    replacements = {
        "__PALETTE__": json.dumps(PALETTE),
        "__GIFENC__": templates.joinpath("gifenc.js").read_text(),
        "__EXPORT__": templates.joinpath("export.js").read_text(),
        "__TUNE__": templates.joinpath("tune.js").read_text(),
        "__MUSIC__": templates.joinpath("music.js").read_text(),
    }
    return re.sub(
        "|".join(replacements),
        lambda match: replacements[match.group()],
        styled_template("player.html"),
    )


def player_page(dance=None):
    """The player, one fixed page for every dance. The app hands it a compiled dance to show.

    Given a dance, return a copy that stands alone and carries it, for tests and preview images.
    """
    page = _player()
    return page if dance is None else page.replace(ISLAND, ISLAND + embedded_json(dance), 1)
