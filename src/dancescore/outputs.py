"""All artifacts consume the same resolved timeline."""

import base64
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from bisect import bisect_left
from copy import deepcopy
from functools import cache
from html import escape
from importlib.resources import files
from itertools import pairwise
from math import ceil, cos, hypot, pi, sin
from pathlib import Path

from .library import DanceError

PALETTE = ["#385d83", "#a34c35", "#56713c", "#775581", "#8b6326", "#367773", "#983e62", "#5b6796"]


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


def dancer_color(data, index, count=0):
    dancer = data["dancers"][index]
    mode = data.get("appearance", {}).get("color-by", "couple")
    slot = dancer["couple"]
    if mode == "role":
        slot = 0 if dancer["role"] == "men" else 1
    elif mode == "position":
        round_index = max(
            0, min(len(data["position-colors"]) - 1, int(count // data["cycle-counts"]))
        )
        slot = data["position-colors"][round_index][index]
    return "#788887" if slot < 0 else PALETTE[slot % len(PALETTE)]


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


def hand_line(poses, a, b, ah, bh):
    x, y, _ = poses[a]
    u, v, _ = poses[b]
    dx, dy = u - x, v - y
    offset = (0 if ah == bh else 6 if ah == "left" else -6) / (hypot(dx, dy) or 1)
    return [(x - dy * offset, y + dx * offset), (u - dy * offset, v + dx * offset)]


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

    for index, (event, paths) in enumerate(zip(data["events"], figure_paths(data))):
        layer = element(
            root,
            "g",
            fill="none",
            stroke="#668697",
            stroke_width=2,
            opacity=".55",
            display="none",
            stroke_dasharray="5 4",
        )
        begin = event["start"] + shift if index else 0
        element(
            layer,
            "set",
            attributeName="display",
            to="inline",
            begin=f"{begin * 60 / data['tempo']}s",
            dur=f"{(event['counts'] + (shift if not index else 0)) * 60 / data['tempo']}s",
            fill="freeze" if index == len(data["events"]) - 1 else "remove",
        )
        local = [
            f
            for f in data["frames"]
            if event["start"] <= f["count"] <= event["start"] + event["counts"]
        ]
        for path_index, points in enumerate(paths):
            coordinates = " ".join(f"{x},{y}" for x, y in points)
            mask_id = f"remaining-{index}-{path_index}"
            mask = element(
                root,
                "mask",
                id=mask_id,
                maskUnits="userSpaceOnUse",
                x=x0,
                y=y0,
                width=x1 - x0,
                height=y1 - y0,
            )
            cover = element(
                mask,
                "polyline",
                points=coordinates,
                fill="none",
                stroke="white",
                stroke_width=6,
                pathLength=1,
                stroke_dasharray="1 1",
            )
            distances = [0]
            for a, b in pairwise(points):
                distances.append(distances[-1] + hypot(b[0] - a[0], b[1] - a[1]))
            element(
                cover,
                "animate",
                attributeName="stroke-dashoffset",
                values=";".join(str(-d / distances[-1]) for d in distances),
                keyTimes=";".join(
                    str((f["count"] - event["start"]) / event["counts"]) for f in local
                ),
                begin=f"{(event['start'] + shift) * 60 / data['tempo']}s",
                dur=f"{event['counts'] * 60 / data['tempo']}s",
                fill="freeze",
            )
            element(layer, "polyline", points=coordinates, mask=f"url(#{mask_id})")

    # Hand links follow the same frames as the dancers.
    links = sorted({tuple(h) for f in frames for h in f["hands"]})
    for a, b, ah, bh in links:
        link = element(root, "line", stroke="#84958c", stroke_width=2, opacity=0)
        segments = [hand_line(f["poses"], a, b, ah, bh) for f in frames]
        for attr, end, axis in [("x1", 0, 0), ("y1", 0, 1), ("x2", 1, 0), ("y2", 1, 1)]:
            animate(link, attr, [str(round(line[end][axis], 4)) for line in segments])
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
        colour = dancer_color(data, i)
        body.attrib.update(fill=colour, stroke="#233849", **{"stroke-width": "2.5"})
        if data.get("appearance", {}).get("color-by") == "position":
            animate(body, "fill", [dancer_color(data, i, f["count"]) for f in frames], True)
        element(body, "circle", cx=0, cy=-11, r=8)
        if d["role"] == "men":
            element(body, "rect", x=-18, y=-11, width=36, height=22, rx=1)
        else:
            element(body, "ellipse", cx=0, cy=0, rx=18, ry=11)
        element(
            group,
            "text",
            x=0,
            y=3.5,
            text_anchor="middle",
            font_family="sans-serif",
            font_size=10,
            font_weight="bold",
            fill="white",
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
    cycle = data["cycle-counts"]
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
        event_index = 0
        label_font = ImageFont.load_default(size=max(5, round(10 * scale)))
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
                while (
                    event_index + 1 < len(data["events"])
                    and data["events"][event_index + 1]["start"] <= count
                ):
                    event_index += 1
                event = data["events"][event_index]
                future = [
                    f
                    for f in frames
                    if max(0, count) < f["count"] <= event["start"] + event["counts"]
                ]
                for i, pose in enumerate(poses):
                    points = [pose, *[f["poses"][i] for f in future]]
                    if len(points) > 1 and any(p[:2] != pose[:2] for p in points[1:]):
                        draw.line(
                            [xy(p) for p in points], fill="#a5b7be", width=max(1, round(2 * scale))
                        )
                for link in a["hands"]:
                    draw.line([xy(p) for p in hand_line(poses, *link)], fill="#84958c", width=2)
                for i, dancer in enumerate(data["dancers"]):
                    x, y = xy(poses[i])
                    colour = dancer_color(data, i, count)
                    angle = poses[i][2] * pi / 180

                    def local_point(dx, dy, x=x, y=y, angle=angle):
                        return (
                            x + scale * (dx * cos(angle) - dy * sin(angle)),
                            y + scale * (dx * sin(angle) + dy * cos(angle)),
                        )

                    edge = "#233849"
                    width_px = max(1, round(2.5 * scale))
                    hx, hy = local_point(0, -11)
                    r = 8 * scale
                    draw.ellipse(
                        (hx - r, hy - r, hx + r, hy + r), fill=colour, outline=edge, width=width_px
                    )
                    if dancer["role"] == "men":
                        points = [
                            local_point(dx, dy)
                            for dx, dy in [(-18, -11), (18, -11), (18, 11), (-18, 11)]
                        ]
                    else:
                        points = [
                            local_point(18 * cos(k * pi / 24), 11 * sin(k * pi / 24))
                            for k in range(48)
                        ]
                    draw.polygon(points, fill=colour, outline=edge, width=width_px)
                    draw.text((x, y), dancer["id"], font=label_font, fill="white", anchor="mm")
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
                elapsed = count - (event["round"] - 1) * cycle
                total = ceil(cycle)
                current = min(total, 1 + int(elapsed))
                counter = f"Lead-in {ceil(-count)}" if count < 0 else f"{current} / {total}"
                draw.text(
                    (160, 675),
                    counter,
                    anchor="ra",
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


def write_gif(compiled, destination, fps=20):
    """Render one form using the browser player's SVG and bundled GIF encoder."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise DanceError("GIF export needs Playwright: install dancescore[gif]") from exc
    with sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch(executable_path=shutil.which("google-chrome"))
        except Exception as exc:
            raise DanceError("Install a GIF renderer with: playwright install chromium") from exc
        try:
            page = browser.new_page(
                viewport={"width": 800, "height": 600},
                color_scheme="dark",
                reduced_motion="reduce",
            )
            page.set_content(html_player(compiled.data))
            payload = page.evaluate(
                """async fps => {
                const blob=await renderGif({fps});
                const bytes=new Uint8Array(await blob.arrayBuffer());
                let binary='';
                for(const byte of bytes)binary+=String.fromCharCode(byte);
                return btoa(binary);
            }""",
                fps,
            )
            import base64

            Path(destination).write_bytes(base64.b64decode(payload))
        finally:
            browser.close()
