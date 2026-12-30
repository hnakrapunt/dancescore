"""What is said is written in the specs, and the code asks for it by name."""

import re
import string
from pathlib import Path

import pytest

import dancescore
from dancescore.messages import messages, named_in
from dancescore.outputs import player_page, styled_template

SOURCE = Path(dancescore.__file__).parent
CODE = {
    path.relative_to(SOURCE).as_posix(): path.read_text(encoding="utf-8")
    for pattern in ("*.py", "templates/**/*.js", "templates/*.html")
    for path in sorted(SOURCE.glob(pattern))
    if path.name not in ("gifenc.js", "worker.js")
}


def test_every_message_is_said_somewhere_and_every_one_asked_for_is_there():
    written = " ".join(CODE.values())
    asked = set(re.findall(r"""["' ]([a-z]+\.[a-z-]+)["' ]""", written))
    assert set(messages()) - asked == set()
    named = set(re.findall(r"""message\(\s*["']([^"']+)""", written))
    assert named - set(messages()) == set()


@pytest.mark.parametrize("name", [name for name in CODE if name.endswith(".js")])
def test_a_message_is_given_the_values_it_names(name):
    for key, given in re.findall(r"message\('([^']+)'(?:,\{(.*?)\})?\)", CODE[name]):
        values = {part.split(":")[0] for part in re.split(r",(?![^(]*\))", given) if part}
        assert values == {
            field for _, field, _, _ in string.Formatter().parse(messages()[key]) if field
        }


@pytest.mark.parametrize("name", [name for name in CODE if not name.endswith(".html")])
def test_no_error_is_worded_in_the_code(name):
    """An error is raised with a message by name, or with one a spec has given."""
    worded = r"""(?:DanceError|ProgressionError|new Error|throw Error)\(\s*f?["'`]"""
    assert not re.findall(worded, CODE[name])


def test_a_page_carries_the_messages_its_scripts_ask_for():
    for page in (styled_template("app.html"), player_page()):
        assert named_in(page) and "__MESSAGES__" not in page and "<!-- message" not in page


@pytest.mark.parametrize("name", [name for name in CODE if name.endswith(".js")])
def test_no_variable_hides_the_messages(name):
    hidden = (
        r"(?:const|let|var|function)\s+message\b|[(,{]\s*message\s*(?:[,)}]|=(?!>))|\bmessage=>"
    )
    assert name == "templates/messages.js" or not re.findall(hidden, CODE[name])
