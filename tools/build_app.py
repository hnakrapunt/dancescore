"""Build the self-contained file:// player and the static GitHub Pages site."""

import argparse
import base64
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import zipfile
from concurrent.futures import ProcessPoolExecutor
from html import escape
from pathlib import Path
from urllib.parse import quote

from dancescore.checks import problems
from dancescore.library import BUILTIN, Library, load_yaml
from dancescore.outputs import embedded_json, player_page, styled_template, theme_css
from dancescore.preview import open_selection
from dancescore.thumbnail import defining_moments, thumbnail

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/dancescore"
TEMPLATES = SOURCE / "templates"
CACHE = ROOT / "build/browser"
# Where the library's tunes are on the web, as the dances give their addresses.
TUNES = "https://hnakrapunt.github.io/dancescore/tunes/"
VERSION = "0.29.3"
PREVIEW_VIEWPORT = {"width": 1200, "height": 630}
PREVIEW_FRAME = 1102, 532  # what is left of the viewport inside the picture's border


def download(url, sha256):
    path = CACHE / url.split("/")[-1]
    if not path.exists():
        subprocess.run(["curl", "-fsSL", "--retry", "2", url, "-o", path], check=True)
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ValueError(f"Checksum mismatch for {path}")
    return data


def encode(data):
    return base64.b64encode(data).decode("ascii")


def page_metadata(site, template, title, description, base, slug, image, alt):
    title, description = escape(title), escape(description)
    tags = [
        f"<title>{title}</title>",
        f'<meta name="description" content="{description}">',
        '<meta property="og:type" content="website">',
        f'<meta property="og:title" content="{title}">',
        f'<meta property="og:description" content="{description}">',
    ]
    if base:
        root = base.rstrip("/") + "/"
        url = escape(root + quote(slug))
        image_url = escape(root + quote(image) + ".png")
        version = hashlib.sha256((site / f"{image}.png").read_bytes()).hexdigest()[:16]
        tags.extend(
            [
                f'<meta property="og:url" content="{url}">',
                f'<meta property="og:image" content="{image_url}?v={version}">',
                '<meta property="og:image:type" content="image/png">',
                f'<meta property="og:image:width" content="{PREVIEW_VIEWPORT["width"]}">',
                f'<meta property="og:image:height" content="{PREVIEW_VIEWPORT["height"]}">',
                f'<meta property="og:image:alt" content="{escape(alt)}">',
                '<meta name="twitter:card" content="summary_large_image">',
            ]
        )
    return template.replace("<title>DanceScore</title>", "\n".join(tags), 1)


def dance_page(site, template, slug, entry, base):
    title = entry["title"]
    formation = entry["formation"].replace("-", " ").capitalize()
    page = page_metadata(
        site,
        template,
        title,
        f"{formation} dance for {entry['couples']} {entry['units']}.",
        base,
        slug,
        slug,
        f"Dance diagram for {title}",
    )
    return page.replace(
        '<html lang="en-US">', f'<html lang="en-US" data-score="{escape(slug)}">', 1
    )


def preview_image(browser, site, slug, dance=None, count=0):
    """The picture a link to the site or to a dance shows: the emblem, or the dance's still."""
    page = browser.new_page(viewport=PREVIEW_VIEWPORT, color_scheme="dark", reduced_motion="reduce")
    try:
        page.set_content(styled_template("share.html", theme_css()))
        if dance:
            # The same still as the dance's library card, drawn to fill this wider frame.
            page.add_style_tag(
                content="main{display:block;padding:16px;color:var(--ink)}"
                "main svg{display:block;width:100%;height:100%}"
            )
            page.evaluate(
                "still => document.querySelector('main').innerHTML = still",
                thumbnail(dance, count, PREVIEW_FRAME),
            )
        page.screenshot(path=site / f"{slug}.png")
    finally:
        page.close()


def plan(places):
    """A set's starting places drawn to scale in a box of 30, neighbors at most 12 apart."""
    spans = [[place[axis] for place in places] for axis in (1, 2)]
    scale = min(12 / 160, *(22 / (max(span) - min(span) or 1) for span in spans))
    middles = [(max(span) + min(span)) / 2 for span in spans]
    return [
        [role, *(round(15 + (v - middle) * scale, 1) for v, middle in zip(at, middles))]
        for role, *at in places
    ]


def prepare(path):
    """A dance made ready to publish: what is wrong with it, the text of its YAML files, and
    the answer the compiler gives for it, compiled once from that text as it is in the browser."""
    document = load_yaml(path)
    filenames = [path.name, *document.get("libraries", [])]
    for filename in filenames:
        if Path(filename).name != filename or not filename.endswith((".yaml", ".yml")):
            raise ValueError(f"Expected a sibling YAML file for {path.name}")
    texts = {filename: (path.parent / filename).read_text() for filename in filenames}
    return problems(path), texts, open_selection(texts)


def tune_library(folder):
    """The library of tunes by address: the title of each, from the MIDI file itself, its file,
    and its length and meter as the app's own reader finds them."""
    tunes, paths = {}, sorted(folder.glob("*.mid"))
    for path in paths:
        data = path.read_bytes()
        # The first track opens with the file's title, at most 127 bytes of it.
        title = re.match(rb"MThd\0\0\0\x06.{6}MTrk.{4}\0\xff\x03([\x01-\x7f])", data, re.DOTALL)
        if not title or b"\xff\x06\x09Count one" not in data:
            raise ValueError(f"{path}: give it a title and count one with tools/mark_tune.mjs")
        name = data[title.end() : title.end() + title[1][0]].decode()
        tunes[TUNES + quote(path.name)] = {"title": name, "file": path.name}
    command = ["node", ROOT / "tools/measure_tunes.mjs", *paths]
    measures = json.loads(subprocess.run(command, check=True, capture_output=True).stdout)
    return {url: {**tune, "measure": measures[tune["file"]]} for url, tune in tunes.items()}


def packed(frames):
    """A dance's frames in a tenth of the room, for the website to send: each dancer's x, y and
    facing by their changes from frame to frame, in hundredths, and the hands where they change."""

    def changes(values):
        whole = [round(100 * value) for value in values]
        return [after - before for before, after in zip([0, *whole], whole)]

    hands = [frame["hands"] for frame in frames]
    return {
        "counts": [frame["count"] for frame in frames],
        "tracks": [
            [changes(part) for part in zip(*track)]
            for track in zip(*(frame["poses"] for frame in frames))
        ],
        "hands": [[k, now] for k, now in enumerate(hands) if not k or now != hands[k - 1]],
    }


def music(tunes, folder, dance):
    """The library tune a dance is played with, as the player takes it, or None."""
    url = dance.get("tune")
    if url not in tunes:
        # An address among the library's own must be one of them.
        if url and url.startswith(TUNES):
            raise ValueError(f"{dance['title']}: not in the library of tunes: {url}")
        return None
    tune = tunes[url]
    return {
        "title": tune["title"],
        **({"lead-in": dance["lead-in"]} if "lead-in" in dance else {}),
        "data": encode((folder / tune["file"]).read_bytes()),
    }


def publish(worker, library, out, base="", browser=None):
    # The offline edition embeds the same YAML and compiler the website fetches on demand.
    site = out / "site"
    dances = site / "dances"
    compiled = site / "compiled"
    out.mkdir(parents=True, exist_ok=True)
    if site.exists():
        shutil.rmtree(site)
    dances.mkdir(parents=True)
    compiled.mkdir()
    shutil.copytree(ROOT / "schemas", site / "schemas")
    tunes = tune_library(library / "tunes")
    (site / "tunes").mkdir()
    for tune in tunes.values():
        shutil.copy(library / "tunes" / tune["file"], site / "tunes")
    (site / "tunes/index.json").write_text(json.dumps(tunes, ensure_ascii=False))
    catalog = {}
    sources = {}
    compiled_dances = {}
    paths = sorted(library.glob("*.dance.yaml"))
    # Each dance is made ready on a core of its own.
    with ProcessPoolExecutor() as pool:
        ready = list(pool.map(prepare, paths))
    # A dance that compiles can still be wrong: dancers overlapping, or a couple left facing
    # out of the set. Those stop the build too.
    wrong = [f"{path.name}: {problem}" for path, made in zip(paths, ready) for problem in made[0]]
    if wrong:
        raise ValueError("\n".join(wrong))
    for path, (_, texts, answer) in zip(paths, ready):
        filenames = list(texts)
        sources.update(texts)
        for filename in filenames:
            (dances / filename).write_text(texts[filename])
        slug = path.name.removesuffix(".dance.yaml")
        if slug.lower() in {"index", "dancescore", "tunes"}:
            raise ValueError(f"Reserved library filename: {path.name}")
        # The website opens a library dance from this ready-made answer, the same one the
        # compiler gives in the browser, so a visitor need not fetch and start the compiler.
        if "error" in answer:
            raise ValueError(f"{path.name}: {answer['error']}")
        dance = answer["dance"]
        # Its tune comes with it, so the player has it from the start.
        if tune := music(tunes, library / "tunes", dance):
            dance["music"] = tune
        (compiled / f"{slug}.json").write_text(
            json.dumps(
                {**answer, "dance": {**dance, "frames": packed(dance["frames"])}},
                separators=(",", ":"),
                ensure_ascii=False,
            )
        )
        compiled_dances[slug] = dance
        catalog[slug] = {
            "title": dance["title"],
            "formation": dance["formation"],
            "couples": len({dancer["couple"] for dancer in dance["dancers"]}),
            "units": dance["units"],
            "group": dance["listing"]["group"],
            "order": dance["listing"]["order"],
            "label": dance["listing"]["label"],
            "plan": plan(dance["listing"]["plan"]),
            "aliases": dance["source"].get("aliases", []),
            # One from outside the library goes by its file's name.
            "tune": tune["title"] if tune else dance.get("tune", "").rsplit("/", 1)[-1],
            "author": dance["source"].get("author", ""),
            "files": filenames,
        }

    # One still stands for each dance, in the library's cards and in link previews alike.
    figures = Library().figures
    moments = defining_moments(
        compiled_dances, lambda figure: figures.get(figure, {}).get("motion", figure)
    )
    for slug, count in moments.items():
        catalog[slug]["thumb"] = thumbnail(compiled_dances[slug], count)
        if browser:
            preview_image(browser, site, slug, compiled_dances[slug], count)

    shell = styled_template("app.html", theme_css())
    shutil.copytree(ROOT / "src/dancescore/templates/fonts", site / "fonts")
    # The two nearly every page shows are asked for before its styles are read.
    preloads = "".join(
        f'<link rel="preload" href="fonts/{name}.woff2" as="font" type="font/woff2" crossorigin>'
        for name in ("atkinson-latin", "fell-latin")
    )
    hosted = styled_template("app.html", theme_css(embedded=False)).replace(
        '<link rel="icon"', f'{preloads}\n<link rel="icon"', 1
    )
    player = player_page()
    # One id for everything a visitor runs. The site publishes it so open pages can tell they are old.
    version = hashlib.sha256(worker + hosted.encode() + player.encode()).hexdigest()[:16]

    carried = {
        url: {**tune, "data": encode((library / "tunes" / tune["file"]).read_bytes())}
        for url, tune in tunes.items()
    }

    def page(compiler):
        # The offline file carries the player and library. The website names where to fetch them.
        source = (
            ""
            if compiler
            else f' data-src="compiler.gz?v={version}" data-player="player.html?v={version}"'
            f' data-build="{version}"'
        )
        data = (
            embedded_json({"scores": catalog, "files": sources, "tunes": carried})
            if compiler
            else "null"
        )
        embedded = (
            f'<script id="player-page" type="application/json">{embedded_json(player)}</script>'
            if compiler
            else ""
        )
        return (shell if compiler else hosted).replace(
            "<!-- offline -->",
            f'<script id="catalog" type="application/json">{data}</script>{embedded}'
            f'<script id="offline" type="application/octet-stream"{source}>{compiler}</script>',
        )

    output = out / "DanceScore.html"
    output.write_text(page(encode(worker)))
    shutil.copyfile(output, site / output.name)
    (dances / "index.json").write_text(json.dumps(catalog, ensure_ascii=False))
    (site / "compiler.gz").write_bytes(worker)
    (site / "player.html").write_text(player)
    (site / "build.txt").write_text(version + "\n")
    template = page("")
    if browser:
        preview_image(browser, site, "dancescore")
    (site / "index.html").write_text(
        page_metadata(
            site,
            template,
            "DanceScore",
            "Animated diagrams and calls for country dances.",
            base,
            "",
            "dancescore",
            "DanceScore wordmark and dance emblem",
        )
    )
    for slug, entry in catalog.items():
        (site / f"{slug}.html").write_text(dance_page(site, template, slug, entry, base))
    print(output, site, sep="\n")


def build(library, out):
    CACHE.mkdir(exist_ok=True, parents=True)
    runtime = download(
        f"https://registry.npmjs.org/pyodide/-/pyodide-{VERSION}.tgz",
        "924f3167d6bf5e553bda392615eaa82edd82a9cffc32a1cc49853a926b148c5c",
    )
    with tarfile.open(fileobj=io.BytesIO(runtime)) as archive:

        def asset(name):
            return archive.extractfile("package/" + name).read()

        scripts = [asset(name).decode() for name in ("pyodide.js", "pyodide.asm.js")]
        assets = {name: encode(asset(name)) for name in ("pyodide.asm.wasm", "python_stdlib.zip")}
        lock = json.loads(asset("pyodide-lock.json"))

    # Resolve the dependency closure from the matching WebAssembly distribution.
    packages = {}
    pending = ["ruamel-yaml", "jsonschema"]
    while pending:
        key = re.sub(r"[-_.]+", "-", pending.pop()).lower()
        if key in packages:
            continue
        package = packages[key] = lock["packages"][key]
        pending.extend(package["depends"])
        name = package["file_name"]
        assets[name] = encode(
            download(f"https://cdn.jsdelivr.net/pyodide/v{VERSION}/full/{name}", package["sha256"])
        )
    lock["packages"] = packages
    bundle = io.BytesIO()
    with zipfile.ZipFile(bundle, "w") as app:

        def carry(name, contents):
            # Keep the cache key independent of the build time.
            app.writestr(zipfile.ZipInfo("dancescore/" + name), contents)

        for name in (
            "__init__.py",
            "preview.py",
            "editor.py",
            "suggest.py",
            "compiler.py",
            "errors.py",
            "messages.py",
            "geometry.py",
            "movement.py",
            "paths.py",
            "library.py",
            "schema.py",
        ):
            carry(name, (SOURCE / name).read_bytes())
        # JSON is YAML too, and far quicker to read.
        for name in ("messages", *BUILTIN):
            data = load_yaml(SOURCE / f"data/{name}.yaml")
            carry(f"data/{name}.yaml", json.dumps(data, ensure_ascii=False))
    scripts.extend(
        [
            f"const assets = {json.dumps(assets)};",
            f"const lock = {json.dumps(lock)};",
            f"const app = '{encode(bundle.getvalue())}';",
            (TEMPLATES / "worker.js").read_text(),
        ]
    )
    worker = gzip.compress("\n".join(scripts).encode(), compresslevel=6, mtime=0)
    if base := os.getenv("DANCESCORE_SITE_URL"):
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=shutil.which("google-chrome"))
            try:
                publish(worker, library, out, base, browser)
            finally:
                browser.close()
    else:
        publish(worker, library, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dances", type=Path, default=ROOT / "dances", help="dances to publish")
    parser.add_argument(
        "--out", type=Path, default=ROOT / "build", help="where the app and site go"
    )
    args = parser.parse_args()
    build(args.dances.resolve(), args.out.resolve())
