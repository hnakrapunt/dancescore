"""Command-line interface, including editor-friendly diagnostics."""

import argparse
import json
import sys
from pathlib import Path

from .compiler import compile_file
from .library import LIBRARY_SCHEMA, DanceError, Library, load_yaml
from .outputs import write_artifacts, write_video
from .schema import dance_schema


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
        if args.command == "schema":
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
            content = json.dumps(schema, indent=2) + "\n"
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
                directory / "schema.json": json.dumps(dance_schema(Library()), indent=2) + "\n",
                directory / "practice.dance.yaml": """# yaml-language-server: $schema=./schema.json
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
            print(f"Created {directory}/practice.dance.yaml and schema.json")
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
                print(f"Wrote {', '.join(names)} to {directory.resolve()}")
        return 0
    except (DanceError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
