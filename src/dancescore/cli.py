"""The `dancescore` command."""

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .checks import problems
from .errors import DanceError
from .library import Library, load_yaml
from .messages import message

KINDS = ("*.dance.yaml", "*.dance.yml", "*.figures.yaml", "*.figures.yml")


def files_in(path):
    """A file as it is given, or every dance and figure library in a folder."""
    return sorted(file for kind in KINDS for file in path.rglob(kind)) if path.is_dir() else [path]


def near(path):
    """A path from the folder the command is run in, where it is inside it."""
    path, here = Path(path).resolve(), Path.cwd()
    return str(path.relative_to(here) if path.is_relative_to(here) else path)


def check(path):
    """What is wrong with a dance or a figure library, a line for each thing, by its place in the
    file where it has one."""
    path = Path(path).resolve()
    try:
        document = load_yaml(path)
        if isinstance(document, dict) and "dancescore-library" in str(document.get("format")):
            Library([path])
            return []
        found = problems(path)
    except DanceError as exc:
        found = [str(exc)]
    # The compiler names a file in full. What names none is about this one.
    root = f"{path.parent}/"
    return [
        near(root + said.removeprefix(root)) if said.startswith(root) else f"{near(path)}: {said}"
        for said in found
    ]


def main(arguments=None):
    parser = argparse.ArgumentParser(prog="dancescore")
    commands = parser.add_subparsers(dest="command", required=True)
    checking = commands.add_parser(
        "check", help="Compile dances and figure libraries, and say what is wrong with them."
    )
    checking.add_argument("paths", nargs="+", type=Path, help="Files, or folders to look in.")
    paths = parser.parse_args(arguments).paths
    files = list(dict.fromkeys(file for path in paths for file in files_in(path)))
    if not files:
        parser.error(message("check.no-files", paths=", ".join(map(str, paths))))
    with ProcessPoolExecutor() as pool:
        found = list(pool.map(check, files))
    for line in (line for lines in found for line in lines):
        print(line)
    wrong = sum(map(bool, found))
    name = "check.wrong" if wrong else "check.sound"
    values = {"files": len(files), **({"wrong": wrong} if wrong else {})}
    print(message(name, **values), file=sys.stderr)
    return 1 if wrong else 0
