"""Build the pages the app is made of. The compiler itself returns only a dance's data."""

import base64
import json
import re
from functools import cache
from importlib.resources import files

from .messages import message, named_in

# Couples differ in lightness as well as hue, so they stay apart without full color vision.
# Earlier entries are the most distinct, since most dances use the first few.
PALETTE = ["#85a5e0", "#7f2408", "#568153", "#533b69", "#b19452", "#2d6a5d", "#c9688c", "#728dbb"]
# Where a page that stands alone carries its dance.
ISLAND = '<script id="dance" type="application/json">'


@cache
def theme_css(embedded=True):
    """The look every page shares. Its fonts are in it, or for the website are files beside it,
    which a browser keeps from one page to the next."""
    templates = files("dancescore").joinpath("templates")
    fonts = templates.joinpath("fonts")

    def embed_font(match):
        payload = base64.b64encode(fonts.joinpath(match[1]).read_bytes()).decode("ascii")
        return f"data:font/woff2;base64,{payload}"

    css = templates.joinpath("theme.css").read_text()
    if embedded:
        css = re.sub(r"fonts/([\w-]+\.woff2)", embed_font, css)
    licenses = "\n\n".join(
        fonts.joinpath(name).read_text() for name in ("fell-OFL.txt", "atkinson-OFL.txt")
    )
    # The first two couples' colors, for the dancers of the emblem.
    couples = "".join(f"--couple-{n}:{color};" for n, color in enumerate(PALETTE[:2], 1))
    return f"/*\n{licenses}\n*/\n{css}\n:root{{{couples}}}\n"


def styled_template(name, theme=None):
    """A page with its theme, and with the files its `include` lines name in their places."""
    templates = files("dancescore").joinpath("templates")
    template = re.sub(
        r"^/\* include (\S+) \*/\n",
        lambda match: templates.joinpath(match[1]).read_text(),
        templates.joinpath(name).read_text(),
        flags=re.MULTILINE,
    )
    if theme:
        template = template.replace("/* __THEME__ */", theme, 1)
    template = re.sub(r"<!-- message (\S+) -->", lambda match: message(match[1]), template)
    template = template.replace("__MESSAGES__", embedded_json(named_in(template)), 1)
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
def _player(theme=None):
    return styled_template("player.html", theme).replace("__PALETTE__", json.dumps(PALETTE), 1)


def player_page(dance=None):
    """The player, one fixed page for every dance. The app hands it a theme and a compiled dance.

    Given a dance, return a copy that stands alone and carries it, for tests and preview images.
    """
    if dance is None:
        return _player()
    return _player(theme_css()).replace(ISLAND, ISLAND + embedded_json(dance), 1)
