"""What the compiler and the pages say, read from data/messages.yaml."""

import re
from functools import cache
from importlib.resources import files

from ruamel.yaml import YAML


@cache
def messages():
    """Every message by its name, as group.name."""
    text = files("dancescore").joinpath("data/messages.yaml").read_text(encoding="utf-8")
    groups = YAML(typ="safe", pure=True).load(text)
    return {f"{group}.{name}": said for group, all in groups.items() for name, said in all.items()}


def message(name, /, **values):
    """A message with its values in their places."""
    return messages()[name].format(**values)


def named_in(script):
    """The messages a page's script asks for by name, for the page to carry."""
    names = re.findall(r"\bmessage\('([a-z-]+\.[a-z-]+)'", script)
    return {name: messages()[name] for name in sorted(set(names))}
