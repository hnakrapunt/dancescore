"""All artifacts consume the same resolved timeline."""

import json
import shutil
import subprocess
import xml.etree.ElementTree as ET
from copy import deepcopy
from html import escape
from importlib.resources import files
from math import ceil, cos, pi, sin
from pathlib import Path

from .library import DanceError

PALETTE = ["#447eac", "#b86b55", "#718b4c", "#956ba0", "#b09138", "#4e9c94", "#af6285", "#777db0"]


def normalise_angles(data):
    data = deepcopy(data)
    previous = data["frames"][0]["poses"]
    for frame in data["frames"][1:]:
        for i, p in enumerate(frame["poses"]):
            p[2] = previous[i][2] + ((p[2] - previous[i][2] + 180) % 360 - 180)
        previous = frame["poses"]
    return data


def bounds(data):
    poses = [p for f in data["frames"] for p in f["poses"]]
    return (
        min(p[0] for p in poses) - 65,
        min(p[1] for p in poses) - 85,
        max(p[0] for p in poses) + 65,
        max(p[1] for p in poses) + 65,
    )


def html_player(data):
    template = files("dancescore").joinpath("templates/player.html").read_text()
    encoded = (
        json.dumps(data, separators=(",", ":"), ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    source = data.get("source", {})
    parts = [escape(f"{k}: {v}") for k, v in source.items()]
    # Do one-pass replacement: source titles must not be interpreted as template tokens.
    import re

    replacements = {
        "__TITLE__": escape(data["title"]),
        "__DATA__": encoded,
        "__SOURCE__": " · ".join(parts),
    }
    return re.sub(
        "|".join(re.escape(k) for k in replacements),
        lambda match: replacements[match.group()],
        template,
    )


def caller_markdown(data, warnings):
    lines = [
        f"# {data['title'].replace(chr(10), ' ')}",
        "",
        f"{data['formation']} · {data['cycle-counts']:g} counts · {data['tempo']:g} counts/min",
        "",
        "## Walkthrough",
        "",
    ]
    for e in (e for e in data["events"] if e["round"] == 1):
        lines.append(
            f"- **{e['section']}, {e['start'] + 1:g}–{e['start'] + e['counts']:g}:** {e['teaching']}"
        )
    lines += [
        "",
        "## Spoken prompts",
        "",
        "Times are dancing counts relative to the start of each round. Negative counts are the lead-in.",
        "",
        "| Round | Say at count | Movement at count | Prompt |",
        "|---|---:|---:|---|",
    ]
    for c in data["cues"]:
        base = (c["round"] - 1) * data["cycle-counts"]
        text = c["text"].replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| {c['round']} | {c['start'] - base:g} | {c['action-start'] - base:g} | {text} |"
        )
    if data["formation"].startswith("duple-minor"):
        lines += [
            "",
            (
                "At either end, wait out one round and reverse progression direction. "
                "In improper formation, cross over during the first eight counts waiting out."
            ),
        ]
    if warnings:
        lines += ["", "## Timing warnings", "", *[f"- {w}" for w in warnings]]
    if data.get("source"):
        lines += ["", "## Source", "", *[f"- {k}: {v}" for k, v in data["source"].items()]]
    return "\n".join(lines) + "\n"


def timestamp(seconds):
    ms = round(seconds * 1000)
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02}.{ms:03}"


def webvtt(data):
    lines = [
        "WEBVTT",
        "",
        "NOTE Caller prompts, including lead-in; the dance begins after the pre-roll.",
        "",
    ]
    shift = data["preroll-counts"]
    for i, cue in enumerate(data["cues"], 1):
        start, end = [(cue[key] + shift) * 60 / data["tempo"] for key in ("start", "end")]
        lines.extend(
            [
                str(i),
                f"{timestamp(start)} --> {timestamp(end)}",
                escape(cue["text"]).replace("\n", " "),
                "",
            ]
        )
    return "\n".join(lines)


def animated_svg(data):
    ET.register_namespace("", "http://www.w3.org/2000/svg")

    def element(parent, tag, **attrs):
        return ET.SubElement(parent, tag, {k.replace("_", "-"): str(v) for k, v in attrs.items()})

    x0, y0, x1, y1 = bounds(data)
    root = ET.Element(
        "svg",
        {
            "xmlns": "http://www.w3.org/2000/svg",
            "viewBox": f"{x0} {y0} {x1 - x0} {y1 - y0}",
            "role": "img",
            "aria-label": data["title"],
        },
    )
    element(root, "title").text = data["title"]
    element(root, "rect", x=x0, y=y0, width=x1 - x0, height=y1 - y0, fill="#fcfcf9")
    element(
        root,
        "text",
        x=(x0 + x1) / 2,
        y=y0 + 25,
        text_anchor="middle",
        fill="#62756c",
        font_family="sans-serif",
        font_size=12,
    ).text = "BAND / UP"
    shift = data["preroll-counts"]
    total = data["duration-counts"] + shift
    frames = [{**data["frames"][0], "count": -shift}, *data["frames"]] if shift else data["frames"]
    times = ";".join(f"{(f['count'] + shift) / total:.8f}" for f in frames)
    duration = f"{total * 60 / data['tempo']:.6f}s"

    def animate(parent, attr, values, discrete=False):
        element(
            parent,
            "animate",
            attributeName=attr,
            dur=duration,
            values=";".join(values),
            keyTimes=times,
            calcMode="discrete" if discrete else "linear",
            fill="freeze",
        )

    # Hand links follow the same frames as the dancers.
    links = sorted({tuple(h) for f in frames for h in f["hands"]})
    for a, b, ah, bh in links:
        link = element(root, "line", stroke="#84958c", stroke_width=2, opacity=0)
        for attr, index, coordinate in [("x1", a, 0), ("y1", a, 1), ("x2", b, 0), ("y2", b, 1)]:
            animate(link, attr, [str(f["poses"][index][coordinate]) for f in frames])
        animate(
            link, "opacity", ["1" if [a, b, ah, bh] in f["hands"] else "0" for f in frames], True
        )
    for i, d in enumerate(data["dancers"]):
        p = frames[0]["poses"][i]
        group = element(root, "g", transform=f"translate({p[0]} {p[1]})")
        element(
            group,
            "animateTransform",
            attributeName="transform",
            type="translate",
            dur=duration,
            values=";".join(f"{f['poses'][i][0]} {f['poses'][i][1]}" for f in frames),
            keyTimes=times,
            fill="freeze",
        )
        body = element(group, "g", transform=f"rotate({p[2]})")
        element(
            body,
            "animateTransform",
            attributeName="transform",
            type="rotate",
            dur=duration,
            values=";".join(str(f["poses"][i][2]) for f in frames),
            keyTimes=times,
            fill="freeze",
        )
        colour = PALETTE[d["couple"] % len(PALETTE)]
        if d["role"] == "men":
            element(body, "rect", x=-13, y=-16, width=26, height=32, rx=5, fill=colour)
        else:
            element(body, "ellipse", cx=0, cy=0, rx=13, ry=17, fill=colour)
        element(body, "path", d="M -5 -14 L 0 -23 L 5 -14", fill="#20332d")
        element(
            group,
            "text",
            x=0,
            y=36,
            text_anchor="middle",
            font_family="sans-serif",
            font_size=12,
            fill="#20332d",
        ).text = d["id"]
    return ET.tostring(root, encoding="unicode")


def write_artifacts(compiled, directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    data = normalise_angles(compiled.data)
    outputs = {
        "index.html": html_player(data),
        "diagram.svg": animated_svg(data),
        "dance.json": json.dumps({**data, "warnings": compiled.warnings}, indent=2) + "\n",
        "caller.md": caller_markdown(data, compiled.warnings),
        "calls.vtt": webvtt(data),
    }
    for name, content in outputs.items():
        (directory / name).write_text(content)
    return list(outputs)


def write_video(compiled, destination, fps=24):
    """Optional silent MP4 via Pillow and ffmpeg; no browser or external media required."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as exc:
        raise DanceError("MP4 export needs Pillow: install dancescore[video]") from exc
    if not shutil.which("ffmpeg"):
        raise DanceError("MP4 export needs ffmpeg on PATH")
    data = normalise_angles(compiled.data)
    x0, y0, x1, y1 = bounds(data)
    width, height = 1280, 720
    scale = min(850 / (x1 - x0), 570 / (y1 - y0))

    def xy(p):
        return (450 + (p[0] - (x0 + x1) / 2) * scale, 360 + (p[1] - (y0 + y1) / 2) * scale)

    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 18)
        titlefont = ImageFont.truetype("DejaVuSans.ttf", 28)
    except OSError:
        font = ImageFont.load_default(size=18)
        titlefont = ImageFont.load_default(size=28)
    duration = (data["duration-counts"] + data["preroll-counts"]) * 60 / data["tempo"]
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-s",
        f"{width}x{height}",
        "-r",
        str(fps),
        "-i",
        "-",
        "-an",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(destination),
    ]
    import tempfile

    # ffmpeg diagnostics go to a file so a full stderr pipe cannot deadlock frame delivery.
    with tempfile.TemporaryFile() as diagnostics:
        process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=diagnostics)
        cursor = 0
        try:
            for frame_index in range(ceil(duration * fps) + 1):
                count = min(
                    data["duration-counts"],
                    frame_index / fps * data["tempo"] / 60 - data["preroll-counts"],
                )
                frames = data["frames"]
                while cursor + 1 < len(frames) and frames[cursor + 1]["count"] <= max(0, count):
                    cursor += 1
                a, b = frames[cursor], frames[min(cursor + 1, len(frames) - 1)]
                u = max(0, min(1, (count - a["count"]) / (b["count"] - a["count"] or 1)))
                poses = [
                    [v + (b["poses"][i][k] - v) * u for k, v in enumerate(p)]
                    for i, p in enumerate(a["poses"])
                ]
                image = Image.new("RGB", (width, height), "#f6f5ef")
                draw = ImageDraw.Draw(image)
                draw.text((30, 20), data["title"], font=titlefont, fill="#20332d")
                draw.text((375, 70), "BAND / UP", font=font, fill="#62756c")
                for ia, ib, _, _ in a["hands"]:
                    draw.line([xy(poses[ia]), xy(poses[ib])], fill="#84958c", width=2)
                for i, dancer in enumerate(data["dancers"]):
                    x, y = xy(poses[i])
                    size = max(6, 14 * scale)
                    colour = PALETTE[dancer["couple"] % len(PALETTE)]
                    box = (x - size, y - size, x + size, y + size)
                    if dancer["role"] == "men":
                        # Rotate the body as well as the facing marker.
                        theta = poses[i][2] * pi / 180
                        points = [
                            (
                                x + dx * cos(theta) - dy * sin(theta),
                                y + dx * sin(theta) + dy * cos(theta),
                            )
                            for dx, dy in [
                                (-size, -size),
                                (size, -size),
                                (size, size),
                                (-size, size),
                            ]
                        ]
                        draw.polygon(points, fill=colour)
                    else:
                        draw.ellipse(box, fill=colour)
                    angle = poses[i][2] * pi / 180
                    draw.line(
                        [(x, y), (x + sin(angle) * size * 1.5, y - cos(angle) * size * 1.5)],
                        fill="#20332d",
                        width=3,
                    )
                    draw.text((x - 14, y + size + 4), dancer["id"], font=font, fill="#20332d")
                event = next(
                    (e for e in reversed(data["events"]) if e["start"] <= count), data["events"][0]
                )
                cue = next(
                    (
                        c
                        for c in data["cues"]
                        if c["start"] <= count <= max(c["end"], c["deadline"])
                    ),
                    None,
                )
                draw.text((930, 180), "DANCERS", font=font, fill="#62756c")
                words = event["figure"].replace("-", " ").split()
                import textwrap

                draw.multiline_text(
                    (930, 220),
                    textwrap.fill(" ".join(words), 22),
                    font=font,
                    fill="#20332d",
                    spacing=8,
                )
                draw.text((930, 350), "CALLER", font=font, fill="#62756c")
                if cue:
                    draw.multiline_text(
                        (930, 390),
                        textwrap.fill(cue["text"], 22),
                        font=font,
                        fill="#2a6550",
                        spacing=8,
                    )
                draw.text(
                    (30, 675),
                    f"Count {count:.1f} / {data['duration-counts']:g}",
                    font=font,
                    fill="#62756c",
                )
                process.stdin.write(image.tobytes())
            process.stdin.close()
            code = process.wait()
        except BaseException:
            process.kill()
            process.wait()
            raise
        if code:
            diagnostics.seek(0)
            raise DanceError(f"ffmpeg failed: {diagnostics.read().decode()}")
