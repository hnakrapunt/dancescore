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
from html import escape
from itertools import pairwise
from math import dist
from pathlib import Path
from urllib.parse import quote

from dancescore.compiler import compile_file, figure_paths
from dancescore.library import load_yaml
from dancescore.outputs import embedded_json, player_page, styled_template
from dancescore.preview import open_selection

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/dancescore"
TEMPLATES = SOURCE / "templates"
CACHE = ROOT / "build/browser"
VERSION = "0.29.3"
PREVIEW_VIEWPORT = {"width": 1200, "height": 630}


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
        f"{formation} dance for {entry['couples']} couples.",
        base,
        slug,
        slug,
        f"Dance diagram for {title}",
    )
    return page.replace(
        '<html lang="en-US">', f'<html lang="en-US" data-score="{escape(slug)}">', 1
    )


def preview_count(dance):
    form = (event for event in dance["events"] if event["round"] == 1)

    def path_score(figure):
        # Favor directional changes that read clearly in a static diagram.
        _, paths = figure
        return sum(
            1.15 * sum(dist(a, b) for a, b in pairwise(path)) - dist(path[0], path[-1])
            for path in paths
        )

    event, _ = max(zip(form, figure_paths(dance)), key=path_score)
    return event["start"] + event["counts"] / 8


def preview_image(browser, site, slug, dance=None):
    page = browser.new_page(viewport=PREVIEW_VIEWPORT, color_scheme="dark", reduced_motion="reduce")
    try:
        if dance is None:
            page.set_content(styled_template("share.html"))
        else:
            page.set_content(player_page(dance))
            page.add_style_tag(
                content="""
                header,.instructions,.controls {display:none}
                main {grid-template-rows:1fr;padding:30px}
                .floor {grid-template-columns:1fr;grid-template-areas:"stage";padding:12px 16px;
                    background:var(--card);border:3px double var(--edge)}
                .stage::before {content:"▲  Band";color:var(--amber);font-size:15px}
                #floor {margin:auto}
                #tracks {opacity:.78}
                """
            )
            page.evaluate("count => {time=count; draw();}", preview_count(dance))
        page.screenshot(path=site / f"{slug}.png")
    finally:
        page.close()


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
    catalog = {}
    sources = {}
    for path in sorted(library.glob("*.dance.yaml")):
        filenames = [path.name, *load_yaml(path).get("libraries", [])]
        for filename in filenames:
            if Path(filename).name != filename or not filename.endswith((".yaml", ".yml")):
                raise ValueError(f"Expected a sibling YAML file for {path.name}")
            sources[filename] = (path.parent / filename).read_text()
            (dances / filename).write_text(sources[filename])
        dance = compile_file(path).data
        slug = path.name.removesuffix(".dance.yaml")
        if slug.lower() in {"index", "dancescore"}:
            raise ValueError(f"Reserved library filename: {path.name}")
        # The website opens a library dance from this ready-made answer, the same one the
        # compiler gives in the browser, so a visitor need not fetch and start the compiler.
        answer = open_selection({name: sources[name] for name in filenames})
        if "error" in answer:
            raise ValueError(f"{path.name}: {answer['error']}")
        (compiled / f"{slug}.json").write_text(
            json.dumps(answer, separators=(",", ":"), ensure_ascii=False)
        )
        if browser:
            preview_image(browser, site, slug, dance)
        catalog[slug] = {
            "title": dance["title"],
            "formation": dance["formation"],
            "couples": len(dance["dancers"]) // 2,
            "aliases": dance["source"].get("aliases", []),
            "tune": dance["source"].get("tune", ""),
            "author": dance["source"].get("author", ""),
            "files": filenames,
        }

    shell = styled_template("app.html")
    player = player_page()
    # One id for everything a visitor runs. The site publishes it so open pages can tell they are old.
    version = hashlib.sha256(worker + shell.encode() + player.encode()).hexdigest()[:16]

    def page(compiler):
        # The offline file carries the player and library. The website names where to fetch them.
        source = (
            ""
            if compiler
            else f' data-src="compiler.gz?v={version}" data-player="player.html?v={version}"'
            f' data-build="{version}"'
        )
        data = embedded_json({"scores": catalog, "files": sources}) if compiler else "null"
        embedded = (
            f'<script id="player-page" type="application/json">{embedded_json(player)}</script>'
            if compiler
            else ""
        )
        return shell.replace(
            "<!-- offline -->",
            f'<script id="catalog" type="application/json">{data}</script>{embedded}'
            f'<script id="offline" type="application/octet-stream"{source}>{compiler}</script>',
        )

    output = out / "DanceScore.html"
    output.write_text(page(encode(worker)))
    shutil.copyfile(output, site / output.name)
    (dances / "index.json").write_text(json.dumps(catalog, indent=2) + "\n")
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
        for name in (
            "__init__.py",
            "preview.py",
            "compiler.py",
            "patterns.py",
            "library.py",
            "schema.py",
            "data/english-country.yaml",
        ):
            # Keep the cache key independent of the build time.
            app.writestr(zipfile.ZipInfo("dancescore/" + name), (SOURCE / name).read_bytes())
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
    parser.add_argument("--dances", type=Path, default=ROOT / "examples", help="dances to publish")
    parser.add_argument(
        "--out", type=Path, default=ROOT / "build", help="where the app and site go"
    )
    args = parser.parse_args()
    build(args.dances.resolve(), args.out.resolve())
