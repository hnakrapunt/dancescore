"""Build the self-contained file:// player and the static GitHub Pages site."""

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
from pathlib import Path
from urllib.parse import quote

from dancescore.compiler import compile_file
from dancescore.library import load_yaml
from dancescore.outputs import html_player

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/dancescore"
TEMPLATES = SOURCE / "templates"
CACHE = ROOT / "build/browser"
VERSION = "0.29.3"
SITE = ROOT / "build/site"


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


def dance_page(template, slug, entry, base):
    title = escape(entry["title"])
    formation = entry["formation"].replace("-", " ")
    description = escape(
        f"Animated {formation} dance for {entry['couples']} couples with timed caller cues."
    )
    tags = [
        f"<title>{title}</title>",
        f'<meta name="description" content="{description}">',
        '<meta property="og:type" content="website">',
        f'<meta property="og:title" content="{title}">',
        f'<meta property="og:description" content="{description}">',
    ]
    if base:
        url = escape(base.rstrip("/") + "/" + quote(slug))
        tags.extend(
            [
                f'<meta property="og:url" content="{url}.html">',
                f'<meta property="og:image" content="{url}.png">',
                f'<meta property="og:image:alt" content="Dance diagram for {title}">',
                '<meta name="twitter:card" content="summary_large_image">',
            ]
        )
    return template.replace(
        '<html lang="en-US">', f'<html lang="en-US" data-score="{escape(slug)}">'
    ).replace("<title>DanceScore</title>", "\n".join(tags), 1)


def preview_image(browser, dance, slug):
    page = browser.new_page(viewport={"width": 1200, "height": 630}, reduced_motion="reduce")
    try:
        page.set_content(html_player(dance))
        page.add_style_tag(
            content="""
            main {grid-template-columns: 46% 54%;grid-template-rows: 1fr;padding: 42px}
            header {display:block;align-self:center;border:0;text-align:left;padding:0 28px}
            h1 {font-size:64px;white-space:normal;text-wrap:balance;line-height:1.06}
            #meta {font-size:23px;line-height:1.5;margin-top:24px;white-space:pre-line}
            .tools,.instructions,.controls {display:none}
            .floor {grid-template-columns:1fr;grid-template-areas:"stage";padding:0 12px}
            .stage::before {font-size:14px;top:0}
            .title::before {content:"";display:block;width:64px;height:6px;
                border-radius:3px;background:var(--accent);margin-bottom:26px}
        """
        )
        page.evaluate(r"""() => {
            dancescore.seek(1);
            const meta=document.getElementById('meta');
            meta.textContent=meta.textContent.replace(' couples · ', ' couples\n');
        }""")
        page.screenshot(path=SITE / f"{slug}.png")
    finally:
        page.close()


def publish(worker, base="", browser=None):
    # The offline edition embeds the same YAML and compiler the website fetches on demand.
    dances = SITE / "dances"
    if SITE.exists():
        shutil.rmtree(SITE)
    dances.mkdir(parents=True)
    shutil.copytree(ROOT / "schemas", SITE / "schemas")
    catalog = {}
    sources = {}
    for path in sorted((ROOT / "examples").glob("*.dance.yaml")):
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
        if browser:
            preview_image(browser, dance, slug)
        catalog[slug] = {
            "title": dance["title"],
            "formation": dance["formation"],
            "couples": len(dance["dancers"]) // 2,
            "aliases": dance["source"].get("aliases", []),
            "tune": dance["source"].get("tune", ""),
            "files": filenames,
        }

    def page(compiler):
        version = hashlib.sha256(worker).hexdigest()[:16]
        source = "" if compiler else f' data-src="compiler.gz?v={version}"'
        data = (
            json.dumps({"scores": catalog, "files": sources}).replace("<", "\\u003c")
            if compiler
            else "null"
        )
        return (
            (TEMPLATES / "live.html")
            .read_text()
            .replace(
                "<!-- offline -->",
                f'<script id="catalog" type="application/json">{data}</script>'
                f'<script id="offline" type="application/octet-stream"{source}>{compiler}</script>',
            )
        )

    output = ROOT / "build/DanceScore.html"
    output.write_text(page(encode(worker)))
    shutil.copyfile(output, SITE / output.name)
    (dances / "index.json").write_text(json.dumps(catalog, indent=2) + "\n")
    (SITE / "compiler.gz").write_bytes(worker)
    template = page("")
    (SITE / "index.html").write_text(template)
    for slug, entry in catalog.items():
        (SITE / f"{slug}.html").write_text(dance_page(template, slug, entry, base))
    print(output, SITE, sep="\n")


def build():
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
            "outputs.py",
            "data/english-country.yaml",
            "templates/player.html",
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
                publish(worker, base, browser)
            finally:
                browser.close()
    else:
        publish(worker)


if __name__ == "__main__":
    build()
