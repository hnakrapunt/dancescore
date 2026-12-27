"""Command-line interface, including editor-friendly diagnostics."""

import argparse
import json
import sys
from io import StringIO
from pathlib import Path

from ruamel.yaml import YAML

from .compiler import compile_file
from .library import LIBRARY_SCHEMA, DanceError, Library, load_yaml
from .outputs import write_artifacts, write_gif, write_video
from .schema import dance_schema


def schema_text(schema, output=None):
    if output and output.suffix.lower() == ".json":
        return json.dumps(schema, indent=2) + "\n"
    yaml = YAML()
    yaml.width = 120
    yaml.representer.ignore_aliases = lambda _: True
    yaml.indent(mapping=2, sequence=4, offset=2)
    stream = StringIO()
    yaml.dump(schema, stream)
    return stream.getvalue()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="dancescore", description="Compile concise dance YAML")
    parser.add_argument("--version", action="version", version="DanceScore 0.1.0")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("check", "compile"):
        p = sub.add_parser(
            command, help="Validate choreography" if command == "check" else "Generate artifacts"
        )
        p.add_argument("file", type=Path)
        p.add_argument(
            "--strict", action="store_true", help="Treat estimated call timing warnings as errors"
        )
        if command == "compile":
            p.add_argument("-o", "--output", type=Path, help="Default: build/<file stem>")
            p.add_argument(
                "--mp4", action="store_true", help="Also render silent MP4 (Pillow + ffmpeg)"
            )
            p.add_argument("--fps", type=int, choices=range(1, 61), default=24, metavar="1..60")
            p.add_argument(
                "--gif",
                action="store_true",
                help="Also render one form as animated GIF (Playwright)",
            )
    p = sub.add_parser("play", help="Open a local player and watch a dance for edits")
    p.add_argument("file", nargs="?", type=Path)
    p.add_argument("--no-browser", action="store_true", help="Only print the local URL")
    p = sub.add_parser("schema", help="Generate JSON Schema including local library identifiers")
    p.add_argument("--library", action="append", type=Path, default=[])
    p.add_argument("--kind", choices=["dance", "library"], default="dance")
    p.add_argument(
        "--for", dest="for_file", type=Path, help="Include libraries declared in this dance file"
    )
    p.add_argument("-o", "--output", type=Path)
    p = sub.add_parser("figures", help="List figure identifiers and descriptions")
    p.add_argument("--library", action="append", type=Path, default=[])
    p = sub.add_parser("init", help="Create an authoring workspace, schema, and an example dance")
    p.add_argument("directory", type=Path, nargs="?", default=Path("."))
    args = parser.parse_args(argv)
    try:
        if args.command == "play":
            from .live import play

            play(args.file, args.no_browser)
        elif args.command == "schema":
            if args.for_file:
                document = load_yaml(args.for_file)
                if (
                    not isinstance(document, dict)
                    or not isinstance(document.get("libraries", []), list)
                    or any(not isinstance(p, str) for p in document.get("libraries", []))
                ):
                    raise DanceError("Expected a dance mapping with a libraries list")
                args.library.extend(
                    args.for_file.resolve().parent / p for p in document.get("libraries", [])
                )
            schema = (
                LIBRARY_SCHEMA if args.kind == "library" else dance_schema(Library(args.library))
            )
            content = schema_text(schema, args.output)
            if args.output:
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(content)
            else:
                print(content, end="")
        elif args.command == "figures":
            for name, figure in Library(args.library).figures.items():
                print(f"{name:32} {figure.get('description', '')}")
        elif args.command == "init":
            directory = args.directory.resolve()
            targets = {
                directory / "schema.yaml": schema_text(dance_schema(Library())),
                directory / "practice.dance.yaml": """# yaml-language-server: $schema=./schema.yaml
format: dancescore/0.1
title: Back Where We Started
formation: two-couple-proper
sequence:
  - circle-left
  - circle-right
  - partner-back-to-back
  - partner-two-hand-turn
""",
            }
            existing = [str(p) for p in targets if p.exists()]
            if existing:
                raise DanceError(f"Refusing to overwrite existing files: {', '.join(existing)}")
            directory.mkdir(parents=True, exist_ok=True)
            for path, text in targets.items():
                path.write_text(text)
            print(f"Created {directory}/practice.dance.yaml and schema.yaml")
        else:
            compiled = compile_file(args.file)
            for warning in compiled.warnings:
                print(f"{args.file}:1:1: warning: {warning}", file=sys.stderr)
            if compiled.warnings and args.strict:
                return 1
            if args.command == "check":
                data = compiled.data
                print(
                    f"OK: {data['title']} · {data['cycle-counts']:g} counts/round · "
                    f"{len(data['dancers'])} dancers · {len(data['events'])} figure instances"
                )
            else:
                directory = args.output or Path("build") / args.file.stem
                names = write_artifacts(compiled, directory)
                if args.mp4:
                    write_video(compiled, directory / "diagram.mp4", args.fps)
                    names.append("diagram.mp4")
                if args.gif:
                    write_gif(compiled, directory / "diagram.gif", min(30, args.fps))
                    names.append("diagram.gif")
                print(f"Wrote {', '.join(names)} to {directory.resolve()}")
        return 0
    except (DanceError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
