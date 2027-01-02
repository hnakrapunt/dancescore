"""Run with DANCESCORE_BROWSER_TESTS=1 after playwright install chromium."""

import base64
import fcntl
import json
import os
import re
import struct
import subprocess
import sys
from itertools import pairwise
from pathlib import Path
from time import time as now
from urllib.parse import parse_qsl, urlsplit

import pytest

from dancescore.compiler import compile_file, normalise_angles
from dancescore.errors import DanceError
from dancescore.library import Library, parse_yaml
from dancescore.outputs import player_page

pytestmark = pytest.mark.skipif(
    not os.getenv("DANCESCORE_BROWSER_TESTS"), reason="opt-in headless browser check"
)
ROOT = Path(__file__).resolve().parents[1]
# The tests have dances of their own, so the published library can change freely.
DANCES = Path(__file__).parent / "dances"
# Every control in the playback bar but Play, in order.
KEYS = ["#restart", "#previous", "#next", "#loop", "#paths", "#speed", "#export"]


@pytest.fixture(scope="session")
def built(tmp_path_factory, worker_id):
    """The offline app and the website, built from the test dances. The tests run in several
    processes at once: the first to ask builds it, and the others wait and share it."""

    def build(out):
        command = [sys.executable, ROOT / "tools/build_app.py", "--dances", DANCES, "--out", out]
        subprocess.run(command, check=True)
        return out

    if worker_id == "master":
        return build(tmp_path_factory.mktemp("build"))
    # Each process has its own folder inside the one this run was given.
    out = tmp_path_factory.getbasetemp().parent / "build"
    with open(f"{out}.lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        if not out.exists():
            build(tmp_path_factory.mktemp("build")).rename(out)
    return out


def choose_menu(container, trigger, option):
    """Choose from a key's menu. Where a phone's strip folds the settings away, the choices are
    laid out in the More sheet instead."""
    key, more = (
        container.get_by_role("button", name=trigger, exact=True),
        container.locator("#more"),
    )
    if key.count():
        key.click()
    elif container.locator("#more-menu").is_hidden():
        more.click()
    container.get_by_role("menuitemradio", name=option, exact=True).click()


def press_key(page, selector, press="click"):
    """Press a settings key. Where a phone's strip folds the settings away, the More sheet is
    opened first, and Speed and Save need no pressing: their choices are laid out in it."""
    more, key = page.locator("#more"), page.locator(selector)
    # A page just resized folds its keys on the next frame.
    page.evaluate("new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    if more.is_visible() and not key.is_visible() and page.locator("#more-menu").is_hidden():
        getattr(more, press)()
    if key.is_visible():
        getattr(key, press)()


def write_player(compiled, directory):
    """Write the standalone player page the app shows for a compiled dance."""
    (directory / "index.html").write_text(player_page(normalise_angles(compiled.data)))


def test_offline_app(built):
    from playwright.sync_api import expect, sync_playwright

    app = built / "DanceScore.html"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(offline=True)
            requests = []
            page.on("request", lambda req: requests.append(req.url))
            page.goto(app.as_uri())
            player = page.frame_locator("#player")
            # The library page has one way to open a file, and nothing in a header above it.
            expect(page.locator("header")).to_be_hidden()
            page.evaluate("window.showOpenFilePicker = undefined")
            with page.expect_file_chooser(timeout=3000):
                page.locator("#choose").click()
            page.set_input_files("#files", DANCES / "practice.dance.yaml")
            expect(page.locator("#loading")).to_be_visible()
            assert page.locator("#loading").evaluate(
                "el => el.offsetWidth === innerWidth && el.offsetHeight === innerHeight"
            )
            expect(page.locator("#loading-name")).to_have_text("Back Where We Started")
            assert page.evaluate("""() => [
                previewTitle("title: 'Sam''s #1' # note"),
                previewTitle('title: "Turn #2"'),
                previewTitle("title: Circle left # note"),
                previewTitle("title: |\\n  Two lines"),
                previewTitle("source:\\n  title: Nested"),
            ]""") == ["Sam's #1", "Turn #2", "Circle left", "", ""]
            # The loading screen hands over to the player with a reveal.
            page.wait_for_function(
                "document.querySelector('#loading.revealing #loading-name span')", timeout=15000
            )
            expect(player.locator("#cue")).to_have_text("Circle left", timeout=15000)
            expect(player.locator("#loop")).to_have_attribute("aria-pressed", "true")
            expect(page.locator("#loading")).to_be_hidden()
            assert player.locator("h1").evaluate("""async el => {
                const fonts=el.ownerDocument.fonts;
                await fonts.ready;
                const loaded=[...fonts].filter(face=>face.status==='loaded');
                return ['IM Fell Double Pica','Atkinson Hyperlegible Next'].every(
                    family=>loaded.some(face=>face.family.includes(family))
                );
            }""")
            expect(page.locator("header")).to_be_hidden()
            expect(player.locator("#play .play")).to_be_visible()
            # A dance opens paused before its first beat, and shows the beats that lead in to it.
            expect(player.locator("#lead-in-beats")).to_be_visible()
            expect(page).to_have_url(re.compile(r"\?dance=practice\.dance\.yaml$"))
            expect(player.locator("#play")).to_have_attribute("data-hint", "Play")
            player.locator("#play").click()
            expect(player.locator("#play")).to_have_accessible_name("Pause")
            expect(player.locator("#play")).to_have_attribute("data-hint", "Pause")
            page.set_input_files("#files", DANCES / "custom.dance.yaml")
            expect(page.locator("#notice")).to_contain_text("Select local.figures.yaml")
            expect(player.locator("h1")).to_have_text("Back Where We Started")
            expect(page).to_have_url(re.compile(r"\?dance=practice\.dance\.yaml$"))
            page.set_input_files(
                "#files", [DANCES / "custom.dance.yaml", DANCES / "local.figures.yaml"]
            )
            expect(player.locator("h1")).to_have_text("Library Example")
            choose_menu(player, "Playback speed", "¾×")
            player.locator("#loop").click()
            choose_menu(player, "Color theme", "Dark")
            player.locator("#paths").click()
            page.frames[1].evaluate("dancescore.seek(6.26)")
            assert dict(parse_qsl(urlsplit(page.url).query)) == {
                "dance": "custom.dance.yaml",
                "speed": "0.75",
                "loop": "0",
                "paths": "0",
            }
            page.reload()
            expect(page.locator("#loading-name")).to_have_text("Library Example")
            expect(player.locator("h1")).to_have_text("Library Example", timeout=15000)
            expect(player.locator("#scrub")).to_have_value("0")
            expect(player.locator("#speed")).to_have_text("¾×")
            expect(player.locator("#loop")).to_have_attribute("aria-pressed", "false")
            expect(player.locator("#theme")).to_have_attribute("aria-description", "Dark")
            expect(player.locator("#paths")).to_have_attribute("aria-pressed", "false")
            expect(player.locator("#play")).to_have_accessible_name("Play")
            expect(page.locator("#name")).to_contain_text("Saved copy")
            page.emulate_media(reduced_motion="reduce")
            page.goto(app.as_uri() + "?dance=practice.dance.yaml&play=1")
            expect(player.locator("#play")).to_have_accessible_name("Play", timeout=15000)
            expect(page.locator("#loading")).to_be_hidden()
            assert page.frames[1].evaluate("dancescore.time") == -2
            player.locator("#play").click()
            page.frames[1].wait_for_function("dancescore.time > -2")
            page.goto(app.as_uri() + "?dance=missing.dance.yaml")
            expect(page.locator("#requested")).to_have_text("missing.dance.yaml")
            expect(page.locator("#notice")).to_be_empty()
            expect(page.locator("#loading")).to_be_hidden()
            assert not any(url.startswith(("http:", "https:")) for url in requests)
        finally:
            browser.close()


def test_offline_bookmark_reads_updated_file(tmp_path, built):
    from playwright.sync_api import expect, sync_playwright

    app = built / "DanceScore.html"
    dance = tmp_path / "Left & Right.dance.yaml"
    source = (DANCES / "practice.dance.yaml").read_text()
    dance.write_text(source)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(offline=True)
            page.goto(app.as_uri())
            session = page.context.new_cdp_session(page)
            for kind in ("dragEnter", "dragOver", "drop"):
                session.send(
                    "Input.dispatchDragEvent",
                    {
                        "type": kind,
                        "x": 100,
                        "y": 150,
                        "data": {"items": [], "files": [str(dance)], "dragOperationsMask": 1},
                    },
                )
            expect(page).to_have_url(
                re.compile(r"\?dance=Left\+%26\+Right\.dance\.yaml"), timeout=15000
            )
            dance.write_text(source.replace("Back Where We Started", "After editing"))
            page.reload()
            expect(page.frame_locator("#player").locator("h1")).to_have_text(
                "After editing", timeout=15000
            )
            dance.rename(tmp_path / "moved.dance.yaml")
            page.reload()
            expect(page.locator("#name")).to_contain_text("Saved copy", timeout=15000)
            expect(page.frame_locator("#player").locator("#reconnect")).to_be_visible()
            expect(page.frame_locator("#player").locator("h1")).to_have_text("After editing")
        finally:
            browser.close()


def test_player_playback_scrubbing_and_mobile(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    result = compile_file(DANCES / "a-change-of-neighbors.dance.yaml")
    write_player(result, tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page(
                viewport={"width": 1280, "height": 1000}, reduced_motion="reduce"
            )
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto((tmp_path / "index.html").as_uri())
            assert page.locator("h1").inner_text() == "A Change of Neighbors"
            assert page.locator("#pair, #score").count() == 0
            assert page.locator("#info").is_hidden()
            assert page.get_by_label("Color theme").is_visible()
            assert page.locator("#cue").inner_text() == "Circle left"
            expect(page.locator("#figure")).to_be_hidden()
            expect(page.locator(".cue #teaching")).to_be_visible()
            expect(page.locator("#spoken-call")).to_be_hidden()
            expect(page.locator("#move-meter")).to_be_hidden()
            play = page.locator("#play")
            icon = play.locator("svg")
            expect(play).to_have_accessible_name("Play")
            expect(play.locator(".play")).to_be_visible()
            play.hover()
            expect(play.locator(".play")).to_be_visible()
            expect(page.locator("#lead-in-beats")).to_be_visible()
            assert play.evaluate("""el => {
                const style=getComputedStyle(el);
                return style.webkitTapHighlightColor === 'rgba(0, 0, 0, 0)'
                    && style.userSelect === 'none' && style.borderRadius === '50%';
            }""")
            page.locator("#restart").focus()
            page.keyboard.press("Tab")
            assert play.evaluate(
                "el => el.matches(':focus-visible') && getComputedStyle(el).outlineStyle === 'solid'"
            )
            page.evaluate("dancescore.seek(1)")
            expect(icon).to_be_visible()
            expect(page.locator("#beat")).to_be_hidden()
            page.evaluate("dancescore.seek(0)")
            expect(page.locator("#cue")).to_have_text("Circle right")
            expect(page.locator("#call-mark")).to_be_visible()
            page.evaluate("dancescore.seek(-2)")
            card = page.locator(".cue")
            badge = page.locator("#beat")
            assert card.get_attribute("data-phase") == "ready"
            digit = page.locator("#digit")

            def opacity(el):
                return el.evaluate("el => Number(getComputedStyle(el).opacity)")

            def cue_at(count):
                return page.evaluate(
                    """count => {
                    // Sample the continuous animation between user-selectable counts.
                    const saved=time;
                    const savedIndex=activeIndex;
                    const wasPlaying=playing;
                    playing=true;
                    time=count;
                    activeIndex=eventAt(count);
                    drawCue();
                    time=saved;
                    activeIndex=savedIndex;
                    playing=wasPlaying;
                    return document.querySelector('#digit').textContent;
                }""",
                    count,
                )

            # The count rides on the upcoming move, and Play stays a play button.
            assert cue_at(14.25) == "2"
            expect(badge).to_be_visible()
            expect(play.locator(".play")).to_be_visible()
            assert play.evaluate("el => !el.querySelector('#beat') && !el.dataset.phase")
            box, frame = badge.bounding_box(), page.locator(".cue-frame").bounding_box()
            assert box["x"] + box["width"] / 2 > frame["x"] + frame["width"]
            assert box["y"] + box["height"] / 2 == pytest.approx(
                frame["y"] + frame["height"] / 2, abs=1
            )
            cue_at(14.95)
            assert opacity(digit) == 1
            # Once the move has begun there is nothing left to count.
            cue_at(16.8)
            expect(badge).to_be_hidden()
            assert card.get_attribute("data-phase") is None
            page.emulate_media(reduced_motion="no-preference")
            page.evaluate(
                "new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))"
            )
            assert cue_at(14.25) == "2"
            assert card.get_attribute("data-phase") == "ready"
            assert page.locator("#beat").inner_text() == "2"
            cue_at(14.95)
            assert 0 < opacity(digit) < 1
            cue_at(15.05)
            assert digit.inner_text() == "1"
            assert 0 < opacity(digit) < 1
            assert cue_at(15.75) == "1"
            assert card.get_attribute("data-phase") == "set"
            assert page.locator("#beat").inner_text() == "1"
            title = page.locator("#figure")
            prompt = page.locator("#cue")
            cue_at(0)
            expect(badge).to_be_hidden()
            assert opacity(title) == 1
            assert page.locator("#cue-label").text_content() == "Next move"
            assert prompt.inner_text() == "Circle right"
            cue_at(0.8)
            assert opacity(prompt) == 1
            assert prompt.inner_text() == "Circle right"
            cue_at(1)
            assert page.locator("#zoom").count() == 0
            assert card.get_attribute("data-phase") is None
            assert cue_at(13) == "3"
            assert card.get_attribute("data-phase") == "lead"
            expect(badge).to_be_visible()
            assert prompt.inner_text() == "Partner, back to back"
            expect(page.locator("#spoken-call")).to_be_hidden()
            assert cue_at(-2) == "2"
            play.click()
            expect(play).to_have_accessible_name("Pause")
            expect(badge).to_be_visible()
            expect(play.locator(".pause")).to_be_visible()
            # The list shows the same thing playing or paused: it depends on the count alone.
            expect(page.locator("#teaching")).to_be_visible()
            page.wait_for_timeout(150)
            assert page.evaluate("window.dancescore.time") > -2
            assert "play" not in dict(parse_qsl(urlsplit(page.url).query))
            play.click()
            expect(play).to_have_accessible_name("Play")
            expect(play.locator(".play")).to_be_visible()
            expect(badge).to_be_visible()
            expect(page.locator("#teaching")).to_be_visible()
            paused = page.evaluate("dancescore.time")
            assert paused == int(paused)
            assert not {"count", "tick", "play"}.intersection(
                dict(parse_qsl(urlsplit(page.url).query))
            )
            page.locator("#scrub").press("ArrowRight")
            assert page.evaluate("dancescore.time") == max(0, paused) + 1
            expect(page.locator("#scrub")).to_have_value(str(max(0, paused) + 1))
            expect(page.locator("#position")).to_be_visible()
            page.evaluate("window.dancescore.seek(1)")
            assert opacity(card) == 1
            assert page.locator("#cue").inner_text() == "Circle right"
            page.evaluate("window.dancescore.seek(10)")
            assert page.locator("#cue").inner_text() == "Partner, back to back"
            page.evaluate("window.dancescore.seek(1)")
            assert page.locator("#figure").inner_text() == "Circle left"
            move_meter = page.locator("#strip .part.active #move-meter")
            scrub = page.get_by_role("slider", name="Dance timeline in counts")
            call_mark = page.locator("#call-mark")
            assert page.locator("#rim, #sweep, #ticks, #beats, #call-entry").count() == 0
            expect(move_meter).to_be_visible()
            assert move_meter.evaluate("el => Number(el.style.getPropertyValue('--elapsed'))") == 1
            expect(page.locator("#move-cells .move-cell")).to_have_count(8)
            expect(page.locator("#move-cells .group-start")).to_have_count(1)
            expect(call_mark).to_be_visible()
            assert call_mark.evaluate("el => el.style.getPropertyValue('--entry')") == "75%"
            expect(scrub).to_have_attribute(
                "aria-valuetext", "Circle left, count 2 of 64, move count 2 of 8, call in 5 counts"
            )
            page.evaluate("dancescore.seek(5.75)")
            assert move_meter.evaluate("el => Number(el.style.getPropertyValue('--elapsed'))") == 5
            expect(scrub).to_have_attribute(
                "aria-valuetext", "Circle left, count 6 of 64, move count 6 of 8, call in 1 count"
            )
            assert page.evaluate("""() => {
                time=5.75;
                draw();
                return Number(document.querySelector('#move-meter').style.getPropertyValue('--elapsed'));
            }""") == pytest.approx(5.75)
            page.evaluate("dancescore.seek(6)")
            expect(call_mark).to_have_class("due")
            # Paused where a call is due, the list shows that call as it does while playing.
            expect(badge).to_be_visible()
            assert page.locator("#cue-label").text_content() == "Call now"
            page.evaluate("dancescore.seek(7)")
            expect(call_mark).to_have_class("due")
            assert page.locator("#clock, #round").count() == 0
            for time, expected in [(3.87, 4), (4, 5), (9, 10), (63.75, 64), (64, 1), (256, 64)]:
                page.evaluate("t => window.dancescore.seek(t)", time)
                expect(page.locator("#position")).to_have_text(f"{expected} / 64")
                assert page.evaluate("dancescore.time") == int(time)
                assert "count" not in dict(parse_qsl(urlsplit(page.url).query))
            page.evaluate("window.dancescore.seek(32)")
            expect(move_meter.locator(".move-cell")).to_have_count(12)
            expect(scrub).to_have_attribute("aria-valuetext", re.compile("move count 1 of 12"))
            tracks = page.locator("#floor polyline")
            assert tracks.count() == 8
            page.locator("#paths").click()
            assert not tracks.first.is_visible()
            page.locator("#paths").click()
            assert tracks.first.is_visible()
            assert page.locator("#figure").inner_text() == "3 changes"
            assert page.locator("#strip .round").count() == 1
            assert page.locator("#strip .caption").all_text_contents() == ["A1", "A2", "B1", "B2"]
            parts = page.locator("#strip .part")
            assert parts.count() == 8
            assert parts.nth(4).bounding_box()["width"] == pytest.approx(
                3 * parts.nth(5).bounding_box()["width"], abs=0.1
            )
            # Preview a move without moving the playhead, then scrub into it.
            target = parts.nth(4).bounding_box()
            x, y = target["x"] + target["width"] / 2, target["y"] + 4
            page.mouse.move(x, y)
            assert page.locator("#preview").inner_text() == "B1 · 3 changes · 12 counts"
            expect(page.locator("#scrub")).to_have_attribute(
                "aria-valuetext", re.compile("^3 changes, count 33 of 64, move count 1 of 12")
            )
            page.evaluate("dancescore.seek(96)")
            page.mouse.move(x, y)
            expect(page.locator("#preview")).to_have_text("Round 2 · B1 · 3 changes · 12 counts")
            expect(page.locator("#scrub")).to_have_attribute(
                "aria-valuetext",
                re.compile("^Round 2, 3 changes, count 33 of 64, move count 1 of 12"),
            )
            page.evaluate("dancescore.seek(32)")
            page.mouse.move(x, y)
            assert page.locator("#before").inner_text() == "Partner, two-hand turn"
            assert page.locator("#after").inner_text() == "Set to your partner"
            assert "preview" in parts.nth(4).get_attribute("class")
            assert page.evaluate("dancescore.time") == 32
            expect(page.locator("#position")).to_be_hidden()
            page.mouse.down()
            assert page.evaluate("dancescore.time") == 38
            expect(page.locator("#position")).to_be_visible()
            expect(page.locator("#position")).to_have_text("39 / 64")
            expect(page.locator("#preview")).to_have_text("B1 · 3 changes")
            page.mouse.up()
            expect(page.locator("#position")).to_be_hidden()
            assert "active" in parts.nth(4).get_attribute("class")
            page.mouse.move(0, 0)
            assert page.locator("#hint").is_hidden()
            page.locator("#next").click()
            assert page.evaluate("dancescore.time") == 44
            page.evaluate("dancescore.seek(32)")
            page.locator("#next").click()
            assert page.evaluate("window.dancescore.time") == 44
            page.locator("#restart").click()
            assert page.evaluate("window.dancescore.time") == -2
            page.evaluate("window.dancescore.seek(36)")
            (ROOT / "build").mkdir(exist_ok=True)
            page.screenshot(path=str(ROOT / "build/preview-desktop.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.screenshot(path=str(ROOT / "build/preview-mobile.png"), full_page=True)

            def background():
                return page.evaluate("getComputedStyle(document.documentElement).backgroundColor")

            page.emulate_media(color_scheme="light")
            light = background()
            page.emulate_media(color_scheme="dark")
            assert background() != light
            theme = page.get_by_role("button", name="Color theme")
            theme.press("ArrowDown")
            theme_menu = page.get_by_role("menu", name="Color theme")
            expect(theme_menu.get_by_role("menuitemradio", name="Match device")).to_be_focused()
            page.keyboard.press("ArrowDown")
            light_option = theme_menu.get_by_role("menuitemradio", name="Light")
            expect(light_option).to_be_focused()
            page.keyboard.press("Enter")
            assert background() == light
            expect(theme).to_be_focused()
            theme.click()
            expect(light_option).to_have_attribute("aria-checked", "true")
            page.keyboard.press("Escape")
            expect(theme_menu).to_be_hidden()
            expect(theme).to_be_focused()
            choose_menu(page, "Color theme", "Match device")
            assert background() != light
            page.set_viewport_size({"width": 320, "height": 568})
            speed_menu = page.get_by_role("menu", name="Playback speed")
            # On a phone the speeds are a row of the More sheet, stepped through with the arrows.
            press_key(page, "#speed")
            speed_menu.get_by_role("menuitemradio", name="1×").focus()
            page.keyboard.press("ArrowLeft")
            expect(speed_menu.get_by_role("menuitemradio", name="¾×")).to_be_focused()
            page.keyboard.press("Enter")
            expect(page.locator("#speed")).to_have_text("¾×")
            choose_menu(page, "Playback speed", "1×")
            page.keyboard.press("Escape")
            for width, height in [
                (320, 568),
                (390, 844),
                (480, 268),
                (667, 320),
                (768, 1024),
                (960, 720),
                (961, 720),
                (1024, 540),
                (1024, 541),
                (1280, 720),
            ]:
                page.set_viewport_size({"width": width, "height": height})
                # Measure the reel at rest, after the last step between moves has settled and
                # the page has fitted the move list and the floor to the new size.
                expect(page.locator(".ghost")).to_have_count(0)
                page.evaluate(
                    "() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))"
                )
                for selector in ("h1", "#meta"):
                    box = page.locator(selector).bounding_box()
                    if box:
                        assert box["x"] + box["width"] / 2 == pytest.approx(width / 2, abs=1)
                        assert (
                            page.locator(selector).evaluate("el => getComputedStyle(el).textAlign")
                            == "center"
                        )
                layouts = page.evaluate("""[-2, 1, 12, 24, 36, 55].map(t => {
                    window.dancescore.seek(t);
                    return ['.instructions', '#floor'].map(selector => {
                        const el=document.querySelector(selector);
                        const {top, left, width, height} = el.getBoundingClientRect();
                        return [top, left, width, height];
                    });
                })""")
                assert all(layout == layouts[0] for layout in layouts)
                _, floor = layouts[0]
                page.evaluate("dancescore.seek(1)")
                cue, movement = page.evaluate("""['.cue', '.movement'].map(selector => {
                    const {top, left, width, height} =
                        document.querySelector(selector).getBoundingClientRect();
                    return [top, left, width, height];
                })""")
                side_by_side = width > height and height <= 540
                # Under the floor, the instructions leave it centered on the page.
                # Beside it, the floor takes the rest of the width.
                if width <= 960 and not side_by_side:
                    assert floor[1] + floor[2] / 2 == pytest.approx(width / 2, abs=1)
                play = page.locator("#play").bounding_box()
                play_center = play["x"] + play["width"] / 2
                # Back and Next sit either side of Play at every size, in one row with the rest.
                previous = page.locator("#previous").bounding_box()
                next_move = page.locator("#next").bounding_box()
                assert play_center - (previous["x"] + previous["width"] / 2) == pytest.approx(
                    next_move["x"] + next_move["width"] / 2 - play_center, abs=1
                )
                # Where the strip is too narrow for every key, the settings keys fold into More.
                on_strip = [
                    key for key in KEYS if page.locator(f".controls > .bank > {key}").count()
                ]
                assert on_strip == (KEYS if width > 520 else ["#restart", "#previous", "#next"])
                keys = [page.locator(key).bounding_box() for key in on_strip]
                assert all(key["width"] >= 44 for key in keys) or width > 520
                assert len({(key["y"], key["width"], key["height"]) for key in keys}) == 1
                assert [key["x"] for key in keys] == sorted(key["x"] for key in keys)
                assert all(a["x"] + a["width"] <= b["x"] + 0.5 for a, b in pairwise(keys))
                assert keys[0]["x"] >= 0 and keys[-1]["x"] + keys[-1]["width"] <= width
                timeline = page.locator("#timeline").bounding_box()
                if width > 960 and height > 540:
                    # A wide bar holds the timeline and the keys in one row, the keys at the right.
                    assert timeline["x"] + timeline["width"] <= keys[0]["x"]
                    assert (
                        timeline["y"]
                        < play["y"] + play["height"] / 2
                        < (timeline["y"] + timeline["height"])
                    )
                    assert width - keys[-1]["x"] - keys[-1]["width"] <= 48
                else:
                    # A narrower one gives the timeline its own row, with Play in the middle below.
                    assert play_center == pytest.approx(width / 2, abs=1)
                    assert timeline["y"] + timeline["height"] <= keys[0]["y"] + 0.5
                if height >= width and width <= 960:
                    page.evaluate("dancescore.seek(-1)")
                    expect(page.locator("#figure")).to_be_hidden()
                    for selector in ("#cue", "#play svg"):
                        box = page.locator(selector).bounding_box()
                        assert box["x"] + box["width"] / 2 == pytest.approx(width / 2, abs=1)
                    assert page.locator("#lead-in-beats").is_visible()
                    assert page.locator("#play .play").is_visible()
                if side_by_side or width > 960:
                    # Beside the floor, the moves are on its right, over the keys.
                    assert min(movement[1], cue[1]) >= floor[1] + floor[2] - 1
                else:
                    assert min(cue[0], movement[0]) >= floor[0] + floor[3] - 1
                # The upcoming move always sits directly below the current one.
                assert cue[1] == movement[1]
                assert cue[0] == pytest.approx(movement[0] + movement[3], abs=1)
                surface = page.evaluate("""['header', '.controls', '.instructions'].map(
                    selector => getComputedStyle(document.querySelector(selector)).backgroundColor)""")
                # The floor and its moves are one ground, between the bars above and below.
                assert surface[0] == surface[1] != surface[2] == "rgba(0, 0, 0, 0)"
                centered = not side_by_side and width <= 960
                assert (
                    page.locator(".instructions").evaluate("el => getComputedStyle(el).textAlign")
                    == "center"
                ) == centered
                page.evaluate("dancescore.seek(5)")
                expect(page.locator("#teaching")).to_be_visible()
                assert page.locator("#teaching").bounding_box()["height"] > 8
                # The three lines of the reel stack inside the panel: before, current, next.
                reel = page.evaluate("""['.instructions', '#earlier', '#figure', '#cue'].map(
                    selector => (({top, bottom}) => [top, bottom])(
                        document.querySelector(selector).getBoundingClientRect()))""")
                assert reel[0][0] <= reel[1][0] and reel[3][1] <= reel[0][1] + 0.5
                assert all(above[1] <= below[0] + 0.5 for above, below in pairwise(reel[1:]))
                sizes = page.evaluate("""['#earlier', '#cue', '#figure'].map(
                    selector => parseFloat(getComputedStyle(document.querySelector(selector)).fontSize))""")
                assert sizes == sorted(sizes) and sizes[1] < sizes[2]
                # The instruction is plain text that fits the panel. As a scroller it would
                # show a scrollbar on phones whenever rounding left it a pixel short.
                assert page.evaluate("""() => {
                    const text=document.querySelector('#teaching'), lines=document.createRange();
                    lines.selectNodeContents(text);
                    const end=Math.max(...[...lines.getClientRects()].map(({bottom})=>bottom));
                    return ['overflowX','overflowY'].every(
                            axis=>getComputedStyle(text)[axis]==='visible') &&
                        end<=text.closest('.instructions').getBoundingClientRect().bottom+.5;
                }""")
                rail = page.locator("#strip").bounding_box()
                timing = move_meter.bounding_box()
                assert timing["y"] == pytest.approx(rail["y"], abs=1)
                assert timing["height"] == pytest.approx(rail["height"], abs=1)
                expect(call_mark).to_be_visible()
                if width == 320:
                    expect(move_meter.locator(".move-cell")).to_have_count(2)
                for top, left, w, h in (cue, movement):
                    assert (
                        top + h <= floor[0]
                        or left + w <= floor[1]
                        or top >= floor[0] + floor[3]
                        or left >= floor[1] + floor[2]
                    )
                assert page.evaluate("""document.documentElement.scrollHeight <= innerHeight &&
                    document.documentElement.scrollWidth <= innerWidth &&
                    [...document.querySelectorAll('button, select, #floor, #scrub')]
                      .filter(e=>e.offsetWidth).every(e=>{
                        const r=e.getBoundingClientRect();
                        return r.left>=0 && r.right<=innerWidth && r.bottom<=innerHeight && r.height>0;
                      })""")
                assert page.locator("#figure").evaluate(
                    "el => getComputedStyle(el).overflowY === 'visible'"
                )
            page.goto((tmp_path / "index.html").as_uri() + "?sequence=1")
            assert "sequence" not in dict(parse_qsl(urlsplit(page.url).query))
            write_player(compile_file(DANCES / "casts-and-crossings.dance.yaml"), tmp_path)
            page.reload()
            page.get_by_role("button", name="Source and notes").click()
            assert page.get_by_role("dialog").is_visible()
            assert "Made up for the tests" in page.get_by_role("dialog").inner_text()
            assert "notes" not in dict(parse_qsl(urlsplit(page.url).query))
            page.keyboard.press("Escape")
            assert not errors
        finally:
            browser.close()


def test_floor_paths_and_gif_export(tmp_path):
    from PIL import Image
    from playwright.sync_api import expect, sync_playwright

    write_player(compile_file(DANCES / "orchard-lane.dance.yaml"), tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(
                viewport={"width": 390, "height": 844},
                has_touch=True,
                is_mobile=True,
                reduced_motion="reduce",
            )
            # This browser saves the GIF as a download: it has no share sheet.
            page.add_init_script("navigator.canShare = undefined")
            page.goto((tmp_path / "index.html").as_uri() + "?count=6&zoom=2&pan=0,0")
            assert page.locator("#zoom").count() == 0
            assert not {"zoom", "pan"}.intersection(dict(parse_qsl(urlsplit(page.url).query)))
            assert page.evaluate("visualViewport.scale") == 1
            assert (
                page.evaluate("getComputedStyle(document.documentElement).overscrollBehavior")
                == "none"
            )
            # Close passes cannot change avatar size.
            assert (
                page.evaluate("""() => {
                const sizes=new Set();
                for(const frame of dance.frames){
                    drawDancers(frame);
                    for(const {g} of nodes)sizes.add(g.transform.baseVal.getItem(1).matrix.a);
                }
                draw();
                return sizes.size;
            }""")
                == 1
            )
            assert page.locator(".cue #beat").count() == 1
            assert page.locator("#strip .part").count() == 4
            expect(page.locator("#scrub")).to_have_attribute("max", "32")
            page.evaluate("seek(8)")
            path = page.locator("#tracks polyline").first
            initial = path.evaluate("p=>p.points.numberOfItems")
            # Partners circling each other share one line, so each path stops at the other
            # dancer until late in the move. By then only the last of it is left.
            page.evaluate("seek(15)")
            assert path.evaluate("p=>p.points.numberOfItems") < initial
            # The path runs from where the move ends back to the dancer.
            assert path.evaluate(
                "p=>(({x,y})=>[x,y])(p.points[p.points.numberOfItems-1])"
            ) == pytest.approx(
                page.evaluate("poseAt(time).poses[remainingPaths[0].i].slice(0,2)"), abs=0.01
            )
            page.evaluate("seek(34)")
            assert page.locator("#options, #colors").count() == 0
            # Each pass through the rounds hands every dancer on to another's starting place.
            # The whole-dance GIF repeats the rounds until all of them are home: three passes here.
            assert (
                page.evaluate("""() => {
                const passes=exportPasses(), start=frameAt(0).poses, finish=dance.frames.at(-1).poses;
                const joined=passes.every((pass,k)=>pass.every((dancer,track)=>{
                    const [x,y,facing]=finish[track];
                    const [x0,y0,facing0]=start[passes[(k+1)%passes.length].indexOf(dancer)];
                    return Math.hypot(x-x0,y-y0)<.5 && Math.abs(((facing-facing0)%360+540)%360-180)<.5;
                }));
                return joined && passes[0].every((dancer,track)=>dancer===track) && passes.length;
            }""")
                == 3
            )
            page.evaluate("""() => {
                window.renderFull=renderGif;
                renderGif=options=>renderFull({...options,fps:2,width:160});
                saveAs('gif');
                document.querySelector('#export').click();
            }""")
            expect(page.locator("#export-status")).to_have_text("GIF export canceled.")

            # The floor is posed and put back between paints, so nothing on screen may move.
            visible = """() => [time, playing, stoppingAt, looping,
                document.querySelector('#figure').textContent,
                document.querySelector('#scrub').value,
                document.querySelector('#floor').innerHTML,
                document.querySelector('#meta').textContent].join('|')"""

            def export(seek=None):
                before, still = page.url, page.evaluate(visible)
                page.evaluate(
                    """source => {
                    window.painted=new Set(); window.progress=[];
                    const visible=eval(source);
                    const watch=()=>{
                        painted.add(visible());
                        const percent=document.querySelector('#export-percent').textContent;
                        if(percent && percent!==progress.at(-1))progress.push(percent);
                        window.watching=requestAnimationFrame(watch);
                    };
                    watch();
                }""",
                    visible,
                )
                with page.expect_download() as download:
                    # The Save key offers the kinds of file.
                    press_key(page, "#export")
                    page.get_by_role("menuitem", name="GIF").click()
                    expect(page.get_by_role("button", name="Cancel GIF export")).to_be_visible()
                    if seek is not None:
                        # The player stays usable while the GIF renders.
                        page.wait_for_function("progress.length > 2")
                        page.evaluate("count => dancescore.seek(count)", seek)
                assert download.value.suggested_filename.endswith(".gif")
                painted, progress = page.evaluate(
                    """cancelAnimationFrame(watching),
                    [[...painted], progress.map(text => parseFloat(text.replace('GIF ', '')))]"""
                )
                if seek is None:
                    assert painted == [still] == [page.evaluate(visible)]
                else:
                    assert len(painted) == 2 and page.evaluate("dancescore.time") == seek
                assert progress == sorted(progress) and progress[0] < 50 < progress[-1] <= 100
                assert page.url == before
                image = Image.open(download.value.path())
                assert image.info["loop"] == 0

                def delay(frame):
                    image.seek(frame)
                    return image.info["duration"]

                return [delay(frame) for frame in range(image.n_frames)], image.size

            # Every GIF is the whole dance at double speed, with the band on the left.
            form = 32 * 60 / 108 * 1000
            delays, size = export()
            assert sum(delays) == pytest.approx(3 * 4 * form / 2, abs=10)
            assert size[0] > size[1]
            # Nothing the player is set to, or is changed to on the way, alters it.
            press_key(page, "#loop")
            press_key(page, "#paths")
            choose_menu(page, "Playback speed", "1½×")
            choose_menu(page, "Color theme", "Light")
            assert export(seek=40) == (delays, size)
            # Dark, whatever the theme on screen.
            assert (
                page.evaluate(
                    """renderGif().then(gif => createImageBitmap(gif)).then(image => {
                const canvas=new OffscreenCanvas(1,1).getContext('2d');
                canvas.drawImage(image,0,0);
                return Math.max(...canvas.getImageData(0,0,1,1).data.slice(0,3));
            })"""
                )
                < 80
            )
        finally:
            browser.close()


def boxes(data, start=0, end=None):
    """The boxes of an MP4 file between two offsets: (name, where its contents start, its end)."""
    end, found = len(data) if end is None else end, []
    while start < end:
        size, name = struct.unpack(">I4s", data[start : start + 8])
        found.append((name.decode(), start + 8, start + size))
        start += size
    return found


def box(data, *path):
    """The contents of the box at a path of names from the top of an MP4 file."""
    start, end = 0, len(data)
    for name in path:
        (start, end), *others = [(a, b) for found, a, b in boxes(data, start, end) if found == name]
        assert not others
    return data[start:end]


def test_mp4_export_is_the_gif_as_a_video(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    compiled = compile_file(DANCES / "orchard-lane.dance.yaml")
    write_player(compiled, tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            page.goto((tmp_path / "index.html").as_uri())
            page.wait_for_function("window.dancescore")
            # A coarse video is enough to check, and quick to make.
            page.evaluate("""() => {
                window.renderFull=renderVideo;
                renderVideo=options=>renderFull({...options,rate:5,longest:320});
            }""")
            # The whole dance at double speed, as the GIF is.
            seconds = (
                compiled.data["duration-counts"]
                * page.evaluate("exportPasses().length")
                * 60
                / compiled.data["tempo"]
                / 2
            )
            frames = round(seconds * 5)
            status = page.locator("#export-status")

            def check(data):
                names = [name for name, *_ in boxes(data)]
                assert names == ["ftyp", "moov", "mdat"]
                assert box(data, "ftyp")[:4] == b"isom"
                scale, duration = struct.unpack(">II", box(data, "moov", "mvhd")[12:20])
                assert (
                    duration / scale == pytest.approx(frames / 5) == pytest.approx(seconds, abs=0.2)
                )
                table = ("moov", "trak", "mdia", "minf", "stbl")
                assert struct.unpack(">II", box(data, *table, "stts")[4:12]) == (1, frames)
                uniform, count = struct.unpack(">II", box(data, *table, "stsz")[4:12])
                sizes = struct.unpack(f">{count}I", box(data, *table, "stsz")[12:])
                assert (uniform, count) == (0, frames)
                # Every sample lies in the data, which the one chunk's offset points to.
                (offset,) = struct.unpack(">I", box(data, *table, "stco")[8:12])
                ((start, end),) = [(a, b) for name, a, b in boxes(data) if name == "mdat"]
                assert (offset, offset + sum(sizes)) == (start, end) == (start, len(data))
                keys = struct.unpack(">I", box(data, *table, "stss")[4:8])[0]
                assert struct.unpack(">I", box(data, *table, "stss")[8:12]) == (1,) and keys > 1
                entry = box(data, *table, "stsd")[8:]
                width, height = struct.unpack(">HH", entry[32:36])
                assert width == 320 and height % 2 == 0 and width > height
                return entry[4:8].decode(), width, height

            # The browser plays it: the right size and length, and a frame from the middle.
            plays = """async bytes => {
                const video=document.createElement('video');
                video.muted=true;
                video.src=URL.createObjectURL(new Blob([new Uint8Array(bytes)],{type:'video/mp4'}));
                await new Promise((done,fail)=>{video.onloadedmetadata=done;video.onerror=()=>fail(video.error);});
                video.currentTime=video.duration/2;
                await new Promise((done,fail)=>{video.onseeked=done;video.onerror=()=>fail(video.error);});
                const canvas=new OffscreenCanvas(video.videoWidth,video.videoHeight).getContext('2d');
                canvas.drawImage(video,0,0);
                const pixels=canvas.getImageData(0,0,video.videoWidth,video.videoHeight).data;
                let lit=0,dark=0;
                for(let p=0;p<pixels.length;p+=4)Math.max(pixels[p],pixels[p+1],pixels[p+2])>120?lit++:dark++;
                return [video.videoWidth,video.videoHeight,video.duration,lit>50,dark>lit];
            }"""

            # V saves the video without the menu, and the key cancels it while it renders.
            page.keyboard.press("v")
            expect(page.get_by_role("button", name="Cancel MP4 export")).to_be_visible()
            page.keyboard.press("v")
            expect(status).to_have_text("MP4 export canceled.")
            page.get_by_role(
                "button", name="Save a GIF, video or the dance spec", exact=True
            ).click()
            expect(page.get_by_role("menuitem")).to_have_text(["GIF picture", "MP4 video"])
            expect(page.get_by_role("menuitem", name="GIF")).to_be_focused()
            page.keyboard.press("ArrowDown")
            with page.expect_download() as download:
                page.keyboard.press("Enter")
            expect(status).to_have_text("MP4 download started.")
            assert download.value.suggested_filename == "orchard-lane.mp4"
            data = Path(download.value.path()).read_bytes()
            codec, width, height = check(data)
            # Dark, with the dancers on it, whatever the theme on screen.
            assert page.evaluate(plays, list(data)) == [
                width,
                height,
                pytest.approx(frames / 5),
                True,
                True,
            ]

            # Where the browser has no H.264 encoder the video is VP9, in the same file.
            other = "vp09" if codec == "avc1" else "avc1"
            if page.evaluate(
                "code => videoCodec(320,180,videoCodecs.filter(c=>c.startsWith(code)))", other
            ):
                data = bytes(
                    page.evaluate(
                        """code => renderFull({rate:5,longest:320,
                        codecs:videoCodecs.filter(c=>c.startsWith(code))})
                        .then(file => file.arrayBuffer()).then(bytes => [...new Uint8Array(bytes)])""",
                        other,
                    )
                )
                assert check(data) == (other, width, height)
                assert page.evaluate(plays, list(data))[:3] == [
                    width,
                    height,
                    pytest.approx(frames / 5),
                ]

            # A browser that cannot encode video offers the GIF alone.
            bare = browser.new_page()
            bare.add_init_script("delete window.VideoEncoder")
            bare.goto((tmp_path / "index.html").as_uri())
            bare.wait_for_function("window.dancescore")
            bare.get_by_role(
                "button", name="Save a GIF, video or the dance spec", exact=True
            ).click()
            expect(bare.get_by_role("menuitem")).to_have_text(["GIF picture"])
            bare.keyboard.press("Escape")
            bare.keyboard.press("v")
            expect(bare.locator("#export-status")).to_be_empty()
            expect(bare.locator("#export")).not_to_have_attribute("data-exporting", "")
        finally:
            browser.close()


def test_previous_figure_near_start_and_across_rounds(tmp_path):
    from playwright.sync_api import sync_playwright

    write_player(compile_file(DANCES / "practice.dance.yaml"), tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.goto((tmp_path / "index.html").as_uri())
            back = page.locator("#previous")
            for count, target in [(9.75, 0), (10, 8), (8, 0), (33, 24), (128, 120)]:
                page.evaluate("t => dancescore.seek(t)", count)
                back.click()
                assert page.evaluate("dancescore.time") == target
            page.evaluate("dancescore.seek(1)")
            back.click()
            assert page.evaluate("dancescore.time") < 0
            page.locator("#next").click()
            assert page.evaluate("dancescore.time") == 0
            page.evaluate("dancescore.seek(127)")
            page.locator("#next").click()
            assert page.evaluate("dancescore.time") == 0
        finally:
            browser.close()


def test_loop_repeats_forms_without_lead_and_finishes_current_form(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    result = compile_file(DANCES / "practice.dance.yaml")
    write_player(result, tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.clock.install()
            page.goto((tmp_path / "index.html").as_uri())
            page.evaluate("seek(127)")
            loop = page.get_by_role("button", name="Loop dance")
            expect(loop).to_have_attribute("aria-pressed", "true")
            page.locator("#play").click()
            page.clock.run_for(900)
            assert 0 <= page.evaluate("dancescore.time") < 2
            expect(page.locator("#position")).to_have_text("1 / 32", use_inner_text=True)
            loop.click()
            expect(page.locator("#play")).to_have_accessible_name("Pause")
            expect(loop).to_have_attribute("aria-pressed", "false")
            page.evaluate("dancescore.seek(31)")
            page.clock.run_for(1000)
            expect(page.locator("#play")).to_have_accessible_name("Play")
            assert page.evaluate("dancescore.time") == 32
            assert dict(parse_qsl(urlsplit(page.url).query))["loop"] == "0"
            expect(page.locator("#progress")).to_have_text("Complete")
        finally:
            browser.close()


def test_loop_cues_respect_silent_forms_and_refresh_while_paused(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    result = compile_file(DANCES / "promenade-mixer.dance.yaml")
    write_player(result, tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(reduced_motion="reduce")
            page.goto((tmp_path / "index.html").as_uri() + "?loop=1")
            cue = page.locator("#cue")
            call_mark = page.locator("#call-mark")
            loop = page.get_by_role("button", name="Loop dance")
            for count, move in (
                (126, "Forward, turn, back"),
                (140, "Balance"),
                (160, "And back again"),
                (187, "Under to next"),
            ):
                page.evaluate("count => dancescore.seek(count)", count)
                expect(cue).to_have_text(move)
                expect(page.locator("#cue-label")).to_have_text("Next move")
                expect(call_mark).to_be_hidden()
            page.evaluate("dancescore.seek(188)")
            expect(cue).to_have_text("Forward, turn, back")
            expect(page.locator("#spoken-call")).to_be_hidden()
            expect(call_mark).to_be_visible()
            expect(page.locator("#scrub")).to_have_attribute(
                "aria-valuetext", re.compile("call in 1 count$")
            )
            loop.click()
            expect(cue).to_be_empty()
            expect(call_mark).to_be_hidden()
            loop.click()
            expect(call_mark).to_be_visible()
            expect(page.locator("#scrub")).to_have_attribute(
                "aria-valuetext", re.compile("call in 1 count$")
            )

            def announced(count):
                page.evaluate(
                    """count => {
                        dancescore.seek(Math.floor(count));
                        time=count; draw();
                    }""",
                    count,
                )
                return page.evaluate("""(() => {
                    const frame=document.querySelector('.cue-frame');
                    const name=document.querySelector('#cue-text').getBoundingClientRect();
                    const box=frame.getBoundingClientRect();
                    return [document.querySelector('.cue').hasAttribute('data-calling-preview'),
                        getComputedStyle(frame,'::before').boxShadow!=='none',
                        Math.abs(box.top-name.top)<1 && Math.abs(box.left-name.left)<1,
                        getComputedStyle(document.querySelector('#cue')).color,
                        document.querySelector('#beat').hidden,
                        document.querySelector('#cue-label').textContent,
                        getComputedStyle(document.querySelector('#cue-label')).visibility,
                        document.querySelector('#spoken-call').hidden];
                })()""")

            # As each move's call begins, one frame is drawn in the same place, round the
            # move's name. The name is the call, so there are no other words to quote.
            ink = page.evaluate("getComputedStyle(document.querySelector('#figure')).color")
            assert announced(15) == [True, True, True, ink, False, "Call now", "visible", True]
            assert announced(26.5) == [True, True, True, ink, False, "Call now", "visible", True]
            # After the calls fade there is nothing to say: the name is still framed and
            # counted down, without the label.
            assert announced(175) == [True, True, True, ink, False, "Next move", "hidden", True]
            page.evaluate("dancescore.seek(189)")
            # Paused inside a call, the words to say are on show as they are while playing.
            expect(page.locator("#cue-label")).to_have_text("Call now")
            expect(page.locator("#cue-text")).to_have_text("Forward, turn, back")
            expect(page.locator("#spoken-call")).to_be_hidden()
            cue.click()
            assert page.evaluate("dancescore.time") == 0
            expect(page.locator("#figure")).to_have_text("Forward, turn, back")
        finally:
            browser.close()


def test_overlapping_calls_prioritize_the_nearest_movement(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    source = tmp_path / "overlapping.dance.yaml"
    practice = (DANCES / "practice.dance.yaml").read_text()
    source.write_text(
        practice.replace("- partner-back-to-back", "- partner-back-to-back: {lead: 12}")
    )
    write_player(compile_file(source), tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(reduced_motion="reduce")
            page.goto((tmp_path / "index.html").as_uri())
            for time, prompt in [
                (5, "Circle right"),
                (6, "Circle right"),
                (8, "Partner, back to back"),
            ]:
                page.evaluate("count => dancescore.seek(count)", time)
                expect(page.locator("#cue-text")).to_have_text(prompt)
            page.evaluate("dancescore.seek(5)")
            expect(page.locator("#spoken-call")).to_have_text("Partner, back to back")
        finally:
            browser.close()


def test_a_call_in_other_words_is_quoted_under_the_move_name(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    # The teaching profile speaks each move's instruction, which is not its name.
    source = tmp_path / "teaching.dance.yaml"
    source.write_text(
        (DANCES / "practice.dance.yaml").read_text() + "calling:\n  profile: teaching\n"
    )
    result = compile_file(source)
    write_player(result, tmp_path)
    second = result.data["events"][1]
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(reduced_motion="reduce")
            page.goto((tmp_path / "index.html").as_uri())
            frame = page.evaluate("""(() => {
                dancescore.seek(0);
                return document.querySelector('.cue-frame').getBoundingClientRect().height;
            })()""")
            page.evaluate("count => dancescore.seek(count)", second["start"] - 1)
            expect(page.locator("#cue-label")).to_have_text("Call now")
            expect(page.locator("#cue-text")).to_have_text(second["call"])
            expect(page.locator("#spoken-call")).to_have_text(second["teaching"])
            expect(page.locator("#spoken-call")).to_be_visible()
            # The words to say sit inside the frame, which grows to take them in.
            assert page.evaluate(
                """frame => {
                    const box=document.querySelector('#spoken-call').getBoundingClientRect();
                    const now=document.querySelector('.cue-frame').getBoundingClientRect();
                    return box.bottom<=now.bottom+1 && box.top>=now.top && now.height>frame;
                }""",
                frame,
            )
        finally:
            browser.close()


def test_phone_move_controls_and_scrub_tooltip(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    result = compile_file(DANCES / "promenade-mixer.dance.yaml")
    write_player(result, tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(
                viewport={"width": 390, "height": 844},
                is_mobile=True,
                has_touch=True,
                reduced_motion="reduce",
            )
            page.goto((tmp_path / "index.html").as_uri())
            expect(page.locator("#previous")).to_be_disabled()
            expect(page.locator("#next")).to_be_enabled()
            # The panel is as tall as the dance's tallest page, a move with the next call under
            # way: every move fits, the tallest leaves nothing spare above the controls, and the
            # floor has the rest of the height.
            spare = page.evaluate("""dance.events.filter(event => event.round === 1).map(event => {
                dancescore.seek(event.start + event.counts - 1);
                const bottom = selector => document.querySelector(selector).getBoundingClientRect().bottom;
                return bottom('#page') - bottom('#cue');
            })""")
            assert 13 < min(spare) < 16 and max(spare) > min(spare)
            page.evaluate("dancescore.seek(-4)")
            # Before the first move, its name stands alone with its instruction.
            expect(page.locator("#page button:visible")).to_have_count(1)
            expect(page.locator(".cue #teaching")).to_be_visible()
            expect(page.locator("#spoken-call")).to_be_hidden()
            page.evaluate("dancescore.seek(140)")
            page.get_by_role("button", name="Restart And back again").tap()
            assert page.evaluate("dancescore.time") == 136
            page.get_by_role("button", name="Jump to Balance").tap()
            assert page.evaluate("dancescore.time") == 144
            assert page.locator("#cue").inner_text() == "Switch sides"

            slider = page.get_by_role("slider", name="Dance timeline in counts")
            hint = page.locator("#hint")
            position = page.locator("#position")
            bounds = slider.bounding_box()
            y = bounds["y"] + bounds["height"] / 2
            page.mouse.move(bounds["x"] + bounds["width"] * 0.2, y)
            expect(position).to_be_hidden()
            page.mouse.down()
            expect(position).to_be_visible()
            before = hint.bounding_box()["x"]
            page.mouse.move(bounds["x"] + bounds["width"] * 0.8, y)
            expect(position).to_be_visible()
            expect(page.locator("#current-count")).to_be_visible()
            expect(page.locator("#total-count")).to_be_visible()
            expect(position).to_have_text(re.compile(r"\d+ / 32"))
            assert hint.bounding_box()["x"] > before
            assert page.locator("#preview").is_visible()
            page.mouse.up()
            expect(position).to_be_hidden()
        finally:
            browser.close()


def touch_drag(page, selector, dy, *, steps=8, pause=16, release=True):
    """Drag one finger vertically from the middle of an element, as a phone would.

    Each touch carries its own timestamp, `pause` milliseconds apart, so the speed
    the player sees does not depend on how fast this machine drives the browser.
    """
    from playwright.sync_api import expect

    expect(page.locator(".ghost")).to_have_count(0)
    session = page.context.new_cdp_session(page)
    box = page.locator(selector).bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    began = now()

    def touch(kind, step, points):
        session.send(
            "Input.dispatchTouchEvent",
            {"type": kind, "touchPoints": points, "timestamp": began + step * pause / 1000},
        )

    touch("touchStart", 0, [{"x": x, "y": y}])
    for step in range(1, steps + 1):
        touch("touchMove", step, [{"x": x, "y": y + dy * step / steps}])
    session.lift = lambda: touch("touchEnd", steps, [])
    if release:
        session.lift()
    return session


@pytest.mark.parametrize("path", sorted(DANCES.glob("*.dance.yaml")), ids=lambda path: path.name)
def test_paths_never_come_and_go_within_a_move(tmp_path, path):
    from playwright.sync_api import sync_playwright

    write_player(compile_file(path), tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 900, "height": 800})
            page.goto((tmp_path / "index.html").as_uri())
            # From one eighth of a count to the next, the length of path drawn for a dancer
            # changes by what the dancers walk, never by a whole stretch appearing or going.
            jumps = page.evaluate("""() => dance.events.filter(e => e.round === 1).flatMap(event => {
                seek(event.start);
                let before = null;
                const jumps = [];
                for (let t = event.start; t < event.start + event.counts - .01; t += .125) {
                    time = t;
                    draw();
                    const now = new Map(remainingPaths.map(({i, path}) => {
                        const points = [...path.points].map(({x, y}) => [x, y]);
                        return [i, path.style.visibility === 'hidden' ? 0 : points.slice(1).reduce(
                            (sum, [x, y], k) => sum + Math.hypot(x - points[k][0], y - points[k][1]), 0)];
                    }));
                    if (before) for (const [i, length] of now)
                        if (Math.abs(length - before.get(i)) > 40)
                            jumps.push([event.figure, t, i, before.get(i), length]);
                    before = now;
                }
                return jumps;
            })""")
            assert jumps == []
            # A path that ends at the dancer in front waits while they pause with further to
            # go, as partners do at the turn of a balance. It does not run on without them,
            # unless they have been on its line and left it.
            creeps = page.evaluate("""() => dance.events.filter(e => e.round === 1).flatMap(event => {
                seek(event.start);
                return remainingPaths.flatMap(({i, cut, leaders: followed}) => {
                    const track = pathFrames.map(frame => frame.poses[i]);
                    const leaders = followed.map(o => {
                        const places = pathFrames.map(frame => frame.poses[o]);
                        const near = places.map(([x, y], t) => track.slice(t + 1).some(
                            ([px, py]) => Math.hypot(px - x, py - y) <= 18));
                        return {left: remaining(places), near, met: near.indexOf(true)};
                    });
                    return leaders.length ? [...cut.keys()].slice(4, -12).filter(t =>
                        leaders.every(({left, near, met}) => left[t + 8] > 2
                            && left[t] - left[t + 8] < 2 && (near[t] || met < 0 || met > t))
                        && cut[t + 1] - cut[t] > 1.2).map(t => [event.figure, i, t]) : [];
                });
            })""")
            assert creeps == []
        finally:
            browser.close()


def test_landing_places_show_where_dancers_finish(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    write_player(compile_file(DANCES / "balance-and-swing.dance.yaml"), tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 900, "height": 800})
            page.goto((tmp_path / "index.html").as_uri())
            # Only a dancer who winds round to finish a move somewhere else, or facing another
            # way, has a landing place. Any other path shows where it ends.
            wrong = page.evaluate("""() => dance.events.filter(e => e.round === 1).flatMap(event => {
                seek(event.start + event.counts / 2);
                const first = frameAt(event.start).poses, last = frameAt(event.start + event.counts).poses;
                const wound = new Set(remainingPaths.filter(track => track.wound).map(track => track.i));
                return ghostNodes.map((ghost, i) => {
                    const moves = Math.hypot(last[i][0] - first[i][0], last[i][1] - first[i][1]) > 20
                        || Math.abs(((last[i][2] - first[i][2]) % 360 + 540) % 360 - 180) > 60;
                    return (ghost.getAttribute('display') !== 'none')
                        === (moves && event.dancing.includes(i) && wound.has(i))
                        ? null : [event.figure, i];
                }).filter(Boolean);
            })""")
            assert wrong == []
            # A swing winds round and round to somewhere new, so it shows where the dancers
            # finish as well as the way to their partner, as any turn does. A do-si-do brings
            # them back, so it shows the way and no place.
            look = """figure => {
                const event = dance.events.find(e => e.figure === figure);
                seek(event.start + event.counts / 2);
                return [remainingPaths.filter(({path}) => path.style.display !== 'none').length,
                    ghostNodes.filter(ghost => ghost.getAttribute('display') !== 'none'
                        && Number(ghost.getAttribute('opacity')) > 0.5).length];
            }"""
            assert page.evaluate(look, "partner-swing") == [8, 8]
            assert page.evaluate(look, "partner-do-si-do") == [8, 0]
            # Once it has appeared a landing place stays as it is, until its dancer is nearly there.
            flickers = page.evaluate("""() => [...Array(cycle).keys()].flatMap(count => {
                seek(count);
                const event = dance.events[activeIndex], ends = pathFrames.at(-1).poses, now = poseAt(time).poses;
                return count === event.start ? [] : [...landings.keys()].filter(i =>
                    Math.hypot(now[i][0] - ends[i][0], now[i][1] - ends[i][1]) > 60
                    && ghostNodes[i].getAttribute('opacity') !== '1').map(i => [count, i]);
            })""")
            assert flickers == []
            # It fades once, as its dancer arrives for good. Passing close by in the middle
            # of a swing leaves it alone.
            returns = page.evaluate("""() => dance.events.filter(e => e.round === 1).flatMap(event => {
                const shown = [...Array(8 * event.counts - 8).keys()].map(k => {
                    seek(event.start + 1);
                    time = event.start + 1 + k / 8;
                    draw();
                    return lastEvent === event
                        && ghostNodes.map(ghost => Number(ghost.getAttribute('opacity')));
                }).filter(Boolean);
                return shown.slice(1).flatMap((now, k) => now.flatMap((opacity, i) =>
                    opacity > shown[k][i] + .05 ? [[event.figure, i, k]] : []));
            })""")
            assert returns == []
            # They belong to the paths, and go when the paths do.
            page.locator("#paths").click()
            expect(page.locator("#ghosts")).to_be_hidden()
        finally:
            browser.close()


def phone_page(browser, tmp_path, dance="promenade-mixer", **options):
    write_player(compile_file(DANCES / f"{dance}.dance.yaml"), tmp_path)
    page = browser.new_page(
        viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, **options
    )
    page.goto((tmp_path / "index.html").as_uri())
    return page


@pytest.mark.parametrize("start", ["#figure", "#teaching", "#cue", "#page .cue"])
@pytest.mark.parametrize("playing", [False, True])
def test_swipe_steps_moves_from_anywhere_in_the_move_panel(tmp_path, start, playing):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = phone_page(browser, tmp_path)
            figure = page.locator("#figure")
            page.evaluate("dancescore.seek(5)")
            if playing:
                page.locator("#play").tap()
                page.evaluate("dancescore.seek(5)")
            expect(figure).to_have_text("Forward, turn, back")
            touch_drag(page, start, -80)
            expect(figure).to_have_text("And back again")
            touch_drag(page, start, 80)
            expect(figure).to_have_text("Forward, turn, back")
            touch_drag(page, start, 80)
            expect(figure).to_be_hidden()
            expect(page.locator("#cue-text")).to_have_text("Forward, turn, back")
        finally:
            browser.close()


def test_swipe_follows_the_finger_and_previews_the_neighboring_move(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = phone_page(browser, tmp_path)
            page.evaluate("dancescore.seek(144)")
            figure, live, ghost = (
                page.locator("#figure"),
                page.locator("#page"),
                page.locator(".ghost"),
            )
            expect(figure).to_have_text("Balance")
            rest = live.bounding_box()["y"]
            upcoming = page.locator("#cue")

            def name(locator):
                """Where a name starts and how large its type is drawn."""
                return locator.evaluate("""el => {
                    const {top, height} = el.getBoundingClientRect();
                    return [top, height / el.offsetHeight * parseFloat(getComputedStyle(el).fontSize)];
                }""")

            (current_top, current_size), (next_top, next_size) = name(figure), name(upcoming)
            assert next_top > current_top and next_size < current_size

            # The names move with the finger: the next move rises toward the current place,
            # growing as it goes, and the move after it comes into view below.
            session = touch_drag(page, "#teaching", -30, steps=20, pause=8, release=False)
            expect(ghost.locator(".earlier")).to_have_text("Balance")
            expect(ghost.locator(".figure")).to_have_text("Switch sides")
            expect(ghost.locator(".cue-text")).to_have_text("Balance")
            rising_top, rising_size = name(upcoming)
            assert current_top < rising_top < next_top
            assert next_size < rising_size < current_size
            # The same name on the arriving page lies exactly over it.
            assert name(ghost.locator(".figure")) == pytest.approx(
                [rising_top, rising_size], abs=0.5
            )
            assert name(figure)[0] < current_top
            assert page.evaluate("dancescore.time") == 144
            # A slow drag that stops short of halfway returns to the current move.
            session.lift()
            expect(ghost).to_have_count(0)
            expect(figure).to_have_text("Balance")
            assert name(upcoming) == pytest.approx([next_top, next_size], abs=0.5)

            # A short flick is enough, and the panel settles without leftovers.
            touch_drag(page, "#cue", -36, steps=3, pause=10)
            expect(figure).to_have_text("Switch sides")
            expect(ghost).to_have_count(0)
            assert name(figure) == pytest.approx([current_top, current_size], abs=0.5)
            expect(page.locator("#earlier")).to_have_text("Balance")
            assert page.evaluate("dancescore.time") == 148

            # A swipe steps from the move on show when the finger landed,
            # even if the dance moves on before it lifts.
            page.evaluate("dancescore.seek(144)")
            session = touch_drag(page, "#cue", -80, release=False)
            page.evaluate("dancescore.seek(148)")
            session.lift()
            expect(figure).to_have_text("Switch sides")
            assert page.evaluate("dancescore.time") == 148

            # A twitch is neither a swipe nor a tap, and the next tap still lands.
            touch_drag(page, "#cue", -15, steps=2, pause=10)
            expect(ghost).to_have_count(0)
            assert page.evaluate("dancescore.time") == 148
            page.get_by_role("button", name="Jump to Balance").tap()
            assert page.evaluate("dancescore.time") == 152

            # Pulling past the first page resists and springs back.
            page.evaluate("dancescore.seek(-4)")
            session = touch_drag(page, "#cue", 120, release=False)
            assert 0 < live.bounding_box()["y"] - rest < 30
            expect(ghost).to_have_count(0)
            session.lift()
            expect(page.locator(".instructions")).not_to_have_class(re.compile("turning"))
            expect(figure).to_be_hidden()
            assert live.bounding_box()["y"] == pytest.approx(rest, abs=0.5)

            # A sideways drag or a tap never turns the page.
            page.evaluate("dancescore.seek(144)")
            box = figure.bounding_box()
            session.send(
                "Input.dispatchTouchEvent",
                {"type": "touchStart", "touchPoints": [{"x": box["x"] + 60, "y": box["y"] + 10}]},
            )
            session.send(
                "Input.dispatchTouchEvent",
                {"type": "touchMove", "touchPoints": [{"x": box["x"] + 160, "y": box["y"] + 30}]},
            )
            session.lift()
            expect(figure).to_have_text("Balance")
            page.evaluate("dancescore.seek(146)")
            figure.tap()
            assert page.evaluate("dancescore.time") == 144
        finally:
            browser.close()


def test_move_keys_and_reduced_motion_swipe(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = phone_page(browser, tmp_path, reduced_motion="reduce")
            figure, live = page.locator("#figure"), page.locator("#page")
            back = page.get_by_role("button", name="Previous move")
            forward = page.get_by_role("button", name="Next move", exact=True)
            expect(back).to_be_disabled()
            forward.tap()
            expect(figure).to_have_text("Forward, turn, back")
            forward.tap()
            expect(figure).to_have_text("And back again")
            # Back returns to the start of a move that is under way, then to the move before.
            page.evaluate("dancescore.seek(11)")
            back.tap()
            assert page.evaluate("dancescore.time") == 8
            back.tap()
            expect(figure).to_have_text("Forward, turn, back")
            assert page.evaluate("dancescore.time") == 0
            # The faint line above the current move names the move before and goes to it.
            expect(page.locator("#earlier")).to_be_disabled()
            page.evaluate("dancescore.seek(11)")
            page.get_by_role("button", name="Back to Forward, turn, back").tap()
            expect(figure).to_have_text("Forward, turn, back")
            assert page.evaluate("dancescore.time") == 0

            # Reduced motion keeps the gesture and leaves the names in place.
            rest = live.bounding_box()["y"]
            session = touch_drag(page, "#teaching", -70, release=False)
            assert live.bounding_box()["y"] == rest
            expect(page.locator(".ghost")).to_have_count(0)
            session.lift()
            expect(figure).to_have_text("And back again")

            # Without looping, the last move steps to the final count and stops there.
            press_key(page, "#loop", "tap")
            page.evaluate("dancescore.seek(30)")
            expect(figure).to_have_text("Under to next")
            forward.tap()
            assert page.evaluate("dancescore.time") == 32
            expect(figure).to_have_text("Under to next")
            expect(forward).to_be_disabled()
            back.tap()
            assert page.evaluate("dancescore.time") == 28
            page.set_viewport_size({"width": 1280, "height": 800})
            expect(back).to_be_visible()
            expect(forward).to_be_visible()
        finally:
            browser.close()


def test_reel_rolls_on_as_each_move_begins(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    watch = """() => {
        window.rolls = 0;
        new MutationObserver(records => {
            rolls += records.flatMap(({addedNodes}) => [...addedNodes])
                .filter(node => node.classList?.contains('ghost')).length;
        }).observe(document.querySelector('.pages'), {childList: true});
    }"""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = phone_page(browser, tmp_path)
            page.evaluate(watch)
            page.evaluate("dancescore.seek(7)")
            page.locator("#play").tap()
            # The page that was showing leaves as the next move takes the current place.
            page.wait_for_function("rolls === 1")
            expect(page.locator("#figure")).to_have_text("And back again")
            expect(page.locator(".ghost")).to_have_count(0)
            assert page.evaluate("""['.earlier', '.movement', '.cue'].every(line => {
                const {translate, scale, opacity} = document.querySelector('#page ' + line).style;
                return !translate && !scale && !opacity;
            })""")
            page.close()

            # With reduced motion the names change in place.
            page = phone_page(browser, tmp_path, reduced_motion="reduce")
            page.evaluate(watch)
            page.evaluate("dancescore.seek(7)")
            page.locator("#play").tap()
            expect(page.locator("#figure")).to_have_text("And back again")
            assert page.evaluate("rolls") == 0
        finally:
            browser.close()


def test_switches_show_their_state_and_touch_devices_share_the_gif(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            write_player(compile_file(DANCES / "practice.dance.yaml"), tmp_path)
            page = browser.new_page(
                viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True
            )
            # A phone with a share sheet, where a tap stops counting before the GIF is done.
            page.add_init_script("""
                navigator.canShare = data => data.files.every(file => file.type === 'image/gif');
                navigator.share = async data => { (window.shared ??= []).push(data); };
                Object.defineProperty(navigator, 'userActivation', {get: () => ({isActive: window.tapped})});
            """)
            page.goto((tmp_path / "index.html").as_uri())

            # Every key but Play carries its name. A switch that is off is struck through.
            def caption(key):
                return page.locator(key).evaluate("el => getComputedStyle(el, '::after').content")

            assert [caption(key) for key in KEYS] == [
                '"Restart"',
                '"Back"',
                '"Next"',
                '"Loop"',
                '"Paths"',
                '"Speed"',
                '"Save"',
            ]
            for switch in ("#loop", "#paths"):
                strike = page.locator(f"{switch} .off").last
                expect(strike).to_be_hidden()
                press_key(page, switch, "tap")
                expect(strike).to_be_visible()
                page.locator(switch).tap()
            speed = page.locator("#speed")
            assert speed.get_attribute("data-changed") is None
            choose_menu(page, "Playback speed", "¾×")
            assert speed.get_attribute("data-changed") == ""
            choose_menu(page, "Playback speed", "1×")

            page.evaluate("""() => {
                window.renderFull=renderGif;
                renderGif=options=>renderFull({...options,fps:2,width:160});
            }""")
            gif = page.locator("#export")

            def save():
                press_key(page, "#export", "tap")
                page.get_by_role("menuitem", name="GIF").tap()

            expect(gif).to_have_attribute("data-share", "")
            save()
            # The finished GIF waits on the button for a tap that can open the share sheet. On a
            # phone the button shows in the More sheet in place of the kinds of file, and More
            # is lit.
            expect(gif).to_have_accessible_name("Share GIF")
            expect(gif.locator(".share")).to_be_visible()
            expect(page.get_by_role("menuitem", name="GIF")).to_be_hidden()
            expect(page.locator("#more")).to_have_attribute("data-busy", "")
            expect(gif).to_have_attribute("data-ready", "")
            assert caption("#export") == '"Share"'
            assert page.evaluate("window.shared") is None
            page.evaluate("window.tapped = true")
            gif.tap()
            expect(page.locator("#export-status")).to_have_text("GIF shared.")
            assert page.evaluate(
                "shared.map(({files, title}) => [files.length, files[0].name, files[0].type, title])"
            ) == [[1, "back-where-we-started.gif", "image/gif", "Back Where We Started"]]
            expect(gif).not_to_have_attribute("data-ready", "")

            # While a tap still counts, the share sheet opens as soon as the GIF is done.
            save()
            expect(page.locator("#export-status")).to_have_text("GIF shared.")
            page.wait_for_function("shared.length === 2")

            # A GIF is the same whatever the player is set to, so one that is waiting is still
            # shared after the theme and speed change.
            page.evaluate("window.tapped = false")
            save()
            expect(gif).to_have_accessible_name("Share GIF")
            choose_menu(page, "Color theme", "Light")
            choose_menu(page, "Playback speed", "1½×")
            page.evaluate("window.tapped = true")
            gif.tap()
            page.wait_for_function("shared.length === 3")
            assert page.evaluate("shared.map(({files}) => files[0].size)")[2] == page.evaluate(
                "shared[1].files[0].size"
            )
        finally:
            browser.close()


def midi(
    notes,
    *,
    division=96,
    quarter=500000,
    signature=(4, 2),
    upbeat=0,
    volumes=(),
    markers=(),
    bends=(),
    reach=None,
):
    """A one-track MIDI file of (start tick, length in ticks, pitch, channel) notes.

    An upbeat is that many ticks in a short bar of its own before the first whole bar.
    Volumes are (tick, channel, setting) changes of a channel's volume. Markers
    are (tick, name). Bends are (tick, channel, setting) moves of a channel's pitch wheel,
    and `reach` sets how many semitones the first channel's goes.
    """

    def varlen(value):
        groups = [value & 127]
        while value := value >> 7:
            groups.append(value & 127 | 128)
        return bytes(reversed(groups))

    def meter(beats, note):
        return b"\xff\x58\x04" + bytes([beats, note, 24, 8])

    events = sorted(
        [
            (0, -1, b"\xff\x51\x03" + quarter.to_bytes(3, "big")),
            *([(0, -1, meter(1, 3))] if upbeat else []),
            (upbeat, -1, meter(*signature)),
            *((tick, -1, bytes([0xB0 | channel, 7, level])) for tick, channel, level in volumes),
            *(
                (tick, -1, b"\xff\x06" + bytes([len(name)]) + name.encode())
                for tick, name in markers
            ),
            *(
                # Which setting it is comes before its value.
                (0, order, bytes([0xB0, *setting]))
                for order, setting in ((-1, (101, 0)), (-1, (100, 0)), (-0.5, (6, reach)))
                if reach
            ),
            *(
                (tick, 0.5, bytes([0xE0 | channel, setting & 127, setting >> 7]))
                for tick, channel, setting in bends
            ),
            *(
                event
                for start, length, pitch, channel in notes
                for event in (
                    (start, 1, bytes([0x90 | channel, pitch, 96])),
                    (start + length, 0, bytes([0x80 | channel, pitch, 0])),
                )
            ),
        ]
    )
    track, at = b"", 0
    for tick, _, message in events:
        track += varlen(tick - at) + message
        at = tick
    track += b"\x00\xff\x2f\x00"
    header = b"MThd" + (6).to_bytes(4, "big") + bytes([0, 0, 0, 1]) + division.to_bytes(2, "big")
    return header + b"MTrk" + len(track).to_bytes(4, "big") + track


def test_music_plays_a_midi_file_beat_for_count(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        try:
            write_player(compile_file(DANCES / "practice.dance.yaml"), tmp_path)
            page = browser.new_page(viewport={"width": 1100, "height": 800})
            page.goto((tmp_path / "index.html").as_uri())
            tempo, counts = page.evaluate("[dance.tempo, dance['duration-counts']]")

            def beats(notes, **options):
                data = list(midi(notes, **options))
                return page.evaluate(
                    "([data, tempo]) => readTune(new Uint8Array(data), tempo).notes"
                    ".map(({start, end}) => [start, end])",
                    [data, tempo],
                )

            pace = round(6e7 / tempo)
            # A beat is the signature's note, and a dotted one in jig time.
            assert beats([(0, 96, 60, 0), (96, 48, 62, 0)], quarter=pace) == [[0, 1], [1, 1.5]]
            jig = beats([(0, 48, 60, 0), (144, 48, 62, 0)], signature=(6, 3), quarter=pace * 2 // 3)
            assert jig == [[0, 1 / 3], [1, 4 / 3]]
            # The notes of an upbeat come before beat zero.
            lifted = beats(
                [(0, 48, 57, 0), (48, 144, 60, 0), (192, 144, 62, 0)] + [(336, 2880, 64, 0)],
                signature=(6, 3),
                upbeat=48,
            )
            assert lifted[:3] == [[-1 / 3, 0], [0, 1], [1, 2]]
            # A reel written in four at twice the dancers' pace has two of its notes to a count.
            assert beats([(96, 96, 60, 0)], quarter=pace // 2) == [[0.5, 1]]
            # A channel's volume setting scales the notes that follow it on that channel.
            data = list(
                midi([(0, 96, 60, 0), (0, 96, 64, 1), (96, 96, 64, 1)], volumes=[(96, 1, 50)])
            )
            forces = page.evaluate(
                "data => readTune(new Uint8Array(data), 120).notes.map(({force}) => force)", data
            )
            assert forces == pytest.approx([96 / 127, 96 / 127, 96 / 127 / 4])
            # Percussion is left out.
            assert beats([(0, 96, 60, 9), (96, 96, 60, 0)], quarter=pace) == [[1, 2]]

            music = page.locator("#music")
            expect(music).to_have_attribute("data-on", "false")
            page.evaluate("""() => {
                window.sang = [];
                window.heardAt = [];
                const rate = () => dance.tempo / 60 * speed;
                const voice = sing;
                sing = (note, when, length) => {
                    sang.push([note.start, length]);
                    heardAt.push(Math.round(8 * (dancescore.time + (when - audio.currentTime) * rate())) / 8);
                    voice(note, when, length);
                };
            }""")

            def give(name, notes, lead=0, **options):
                """The dance's tune, as the player holds it once read."""
                data = list(midi(notes, quarter=pace, **options))
                page.evaluate(
                    "([data, name, beats]) => { tune = readTune(new Uint8Array(data), dance.tempo);"
                    " tuneName = name; lead = beats; markMusic(); wakeSound(); }",
                    [data, name, lead],
                )
                expect(music).to_have_attribute("data-on", "true")
                expect(music).to_have_attribute("data-hint", f"Mute {name}")

            # A dance without a tune has nothing to mute.
            expect(music).to_be_disabled()
            expect(music).to_have_attribute("data-hint", "This dance has no music")
            page.keyboard.press("m")
            expect(music).to_have_attribute("data-on", "false")
            # A tune shorter than the dance goes round again: here after its one bar of four.
            lead_in = page.evaluate("dancescore.first")
            assert lead_in > -6
            give("short.mid", [(0, 96, 60, 0), (96, 96, 64, 0)])
            for _ in range(3):
                page.keyboard.press(">")
            rate = tempo / 60 * 2
            page.evaluate("seek(0)")
            page.keyboard.press("k")
            page.wait_for_function("dancescore.time > 4.1")
            page.keyboard.press("k")
            assert page.evaluate("sang.slice(0, 3)") == [
                [0, 1 / rate],
                [1, 1 / rate],
                [0, 1 / rate],
            ]
            assert page.evaluate("heardAt.slice(0, 3)") == [0, 1, 4]
            # Each note lights its own spot on the edge of the bandstand, low on the left, while it
            # sounds. Stopped or muted, none is lit.
            lit = "() => {showBand(); return spots.flatMap((s, key) => +s.style.opacity ? [key + LOWEST] : [])}"
            assert page.evaluate(lit) == []
            at = "count => {playing = true; time = count; last = null; const now = (%s)(); playing = false; return now;}"
            assert [page.evaluate(at % lit, count) for count in (0.1, 1.7, 3, 4.1)] == [
                [60],
                [64],
                [],
                [60],
            ]
            page.evaluate("muted = true")
            assert page.evaluate(at % lit, 0.1) == []
            page.evaluate("muted = false")
            page.evaluate("seek(0)")
            page.wait_for_function("dancescore.voices === 0")
            # Beats of music before count one sound in a lead-in long enough to hold them,
            # and the dance starts there.
            give("short.mid", [(0, 96, 60, 0), (96, 96, 64, 0)], lead=2)
            page.evaluate("sang.length = 0; heardAt.length = 0; seek(dancescore.first)")
            page.keyboard.press("k")
            page.wait_for_function("dancescore.time > 1")
            page.keyboard.press("k")
            assert page.evaluate("sang") == [[0, 1 / rate], [1, 1 / rate]]
            assert page.evaluate("heardAt") == [-2, -1]
            page.keyboard.press("Home")
            give("short.mid", [(0, 96, 60, 0), (96, 96, 64, 0)], lead=6)
            # Its beats light one by one until the dance starts, through the first call as well,
            # and are the only countdown.
            beats = page.locator("#lead-in-beats")
            expect(beats.locator("i")).to_have_count(6)
            name = page.locator("#cue")
            page.wait_for_function("!document.getAnimations().length")
            top = name.bounding_box()["y"]
            labels = []
            for count in range(-6, 0):
                page.evaluate(f"dancescore.seek({count})")
                expect(beats.locator("i.lit")).to_have_count(0 if count == -6 else count + 7)
                expect(beats).to_be_visible()
                expect(page.locator("#beat")).to_be_hidden()
                assert name.bounding_box()["y"] == pytest.approx(top, abs=1)
                labels.append(page.locator("#lead-in-label").inner_text())
            assert labels == sorted(labels, reverse=True) and set(labels) == {"Lead-in", "Call now"}
            # The first move's name stays where it is as the dance starts.
            page.evaluate("dancescore.seek(0)")
            expect(beats).to_be_hidden()
            assert page.locator("#figure").bounding_box()["y"] == pytest.approx(top, abs=1)
            page.evaluate("dancescore.seek(dancescore.first)")
            assert page.evaluate("[dancescore.first, dancescore.time]") == [-6, -6]
            # One key mutes the music, which gives the dance its own lead-in back, and the same
            # key brings the tune and its lead-in back. So does the key on the screen.
            page.keyboard.press("m")
            expect(music).to_have_attribute("data-on", "false")
            assert page.evaluate("[dancescore.first, dancescore.time]") == [lead_in, lead_in]
            expect(music).to_have_attribute("data-hint", "Unmute short.mid")
            page.keyboard.press("m")
            expect(music).to_have_attribute("data-on", "true")
            assert page.evaluate("dancescore.first") == -6
            music.click()
            expect(music).to_have_attribute("data-on", "false")
            music.click()
            expect(music).to_have_attribute("data-on", "true")

            # A pick-up marked at the end of the tune leads into each time through but the first,
            # and is left out where the music is about to stop.
            looped = page.locator("#loop")
            rounds = page.evaluate("cycle")
            assert rounds % 4 == 0
            give(
                "pick-up.mid",
                [(0, 96, 60, 0), (336, 48, 59, 0)],
                markers=[(336, "Pick-up")],
            )
            for loops in (True, False):
                if (looped.get_attribute("aria-pressed") == "true") != loops:
                    page.keyboard.press("r")
                for start, goes_on in ((0, True), (rounds - 4, loops)):
                    page.evaluate(f"sang.length = 0; heardAt.length = 0; seek({start})")
                    page.keyboard.press("k")
                    page.wait_for_function("sang.length > 0")
                    if goes_on:
                        page.wait_for_function(
                            f"dancescore.time > {start + 4} || dancescore.time < {start}"
                        )
                        page.keyboard.press("k")
                    else:
                        # It stops by itself, and a key pressed then would start it again.
                        page.wait_for_function("!playing")
                    pick_ups = page.evaluate("sang.filter(([start]) => start === 3.5).length")
                    assert pick_ups == goes_on, (loops, start)

            # A pitch wheel slides the notes of its own channel, by two semitones at its full
            # reach unless the file sets another.
            for reach, low in ((None, -2), (12, -12)):
                give(
                    "slide.mid",
                    [(0, 96, 60, 0), (0, 96, 48, 1), (96, 96, 62, 0)],
                    bends=[(0, 0, 0), (24, 0, 4096), (48, 0, 8192)],
                    reach=reach,
                )
                assert page.evaluate(
                    "tune.notes.map(({pitch, bends}) => [pitch, bends.map(({at, by}) => [at, by])])"
                ) == [[60, [[0, low], [0.25, low / 2], [0.5, 0]]], [48, []], [62, []]]

            # A longer tune is cut off where the dance ends.
            last = counts - 1
            give("long.mid", [(last * 96, 960, 60, 0), ((counts + 1) * 96, 96, 64, 0)])
            if page.locator("#loop").get_attribute("aria-pressed") == "true":
                page.keyboard.press("r")
            page.evaluate(f"sang.length = 0; heardAt.length = 0; seek({counts - 2})")
            page.keyboard.press("k")
            expect(page.locator("#play")).to_have_accessible_name("Play")
            assert page.evaluate("sang") == [[last, 1 / rate]]
        finally:
            browser.close()


def test_focus_tracks_first_minor_set_and_waiting_couple(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    write_player(compile_file(DANCES / "orchard-lane.dance.yaml"), tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            # A speed from the link is the only one checked in the menu.
            page.goto((tmp_path / "index.html").as_uri() + "?speed=1.5")
            assert page.locator("#speed-menu [aria-checked=true]").all_inner_texts() == ["1½×"]
            assert urlsplit(page.url).query == "speed=1.5"
            page.goto((tmp_path / "index.html").as_uri() + "?speed=2")
            assert page.locator("#speed-menu [aria-checked=true]").all_inner_texts() == ["2×"]
            expect(page.locator("#speed")).to_have_text("2×")
            # On the narrowest phone the speeds are a row of the More sheet, which stays on screen
            # and stays open while a speed is chosen.
            page.set_viewport_size({"width": 320, "height": 568})
            press_key(page, "#speed")
            left, right = page.evaluate("""(() => {
                const box=document.querySelector('#more-menu').getBoundingClientRect();
                return [box.left, innerWidth-box.right];
            })()""")
            assert left >= 8 and right >= 8
            page.get_by_role("menuitemradio", name="¾×").click()
            assert urlsplit(page.url).query == "speed=0.75"
            expect(page.locator("#more-menu")).to_be_visible()
            page.get_by_role("menuitemradio", name="2×").click()
            page.keyboard.press("Escape")
            expect(page.locator("#more-menu")).to_be_hidden()
            page.set_viewport_size({"width": 1280, "height": 720})
            page.goto((tmp_path / "index.html").as_uri() + "?tick=8&speed=1&loop=1&paths=1")
            # Settings at their defaults stay out of the address.
            assert urlsplit(page.url).query == ""
            page.locator("#paths").click()
            assert urlsplit(page.url).query == "paths=0"
            page.locator("#paths").click()
            assert urlsplit(page.url).query == ""
            page.evaluate("seek(2)")
            focus = page.get_by_role("button", name="Focus on first set")
            labels = page.locator(".dancer-label:visible")

            def shown():
                return page.locator("[data-dancer]:visible").evaluate_all(
                    "nodes => nodes.map(node => node.dataset.dancer)"
                )

            floor = page.locator("#floor")

            def long_axis():
                return floor.evaluate(
                    "el=>Math.max(el.viewBox.baseVal.width, el.viewBox.baseVal.height)"
                )

            full_length = long_axis()
            assert labels.count() == 12
            focus.click()
            assert shown() == ["1M", "1W", "2M", "2W"]
            # Numbers follow the call: ones and twos in each minor set.
            assert labels.all_text_contents() == ["1", "1", "2", "2"]
            view = floor.get_attribute("viewBox")
            assert long_axis() < full_length
            assert page.locator("#tracks polyline").count() == 4
            assert page.locator("#hands line").count() == 2
            assert page.evaluate("dancescore.time") == 2
            page.evaluate("dancescore.seek(34)")
            assert shown() == ["1M", "1W", "2M", "2W", "4M", "4W"]
            # The second couple waits out this round, so it carries no number.
            assert page.locator("[data-dancer]:visible text").all_text_contents() == [
                *["1", "1", "", "", "2", "2"]
            ]
            assert floor.get_attribute("viewBox") == view
            assert page.locator("#tracks polyline").count() == 6
            assert page.locator("#hands line").count() == 2
            assert (
                page.locator("#trails g").evaluate_all(
                    "ribbons=>ribbons.filter(el=>el.style.display!=='none').length"
                )
                == 6
            )
            assert dict(parse_qsl(urlsplit(page.url).query))["focus"] == "1"
            page.reload()
            expect(focus).to_have_attribute("aria-pressed", "true")
            assert page.evaluate("dancescore.time") == -3
            assert labels.count() == 4
            page.evaluate("dancescore.seek(64)")
            assert shown() == ["2M", "2W", "4M", "4W"]
            focus.click()
            assert labels.count() == 12
            assert page.evaluate("dancescore.time") == 64
            assert "focus" not in dict(parse_qsl(urlsplit(page.url).query))
            for width, height, band in [(320, 480, "left"), (390, 844, "top"), (844, 390, "left")]:
                page.set_viewport_size({"width": width, "height": height})
                expect(floor).to_have_attribute(
                    "aria-label", f"Dancers viewed from above, band at the {band}"
                )
                assert page.evaluate("dancescore.time") == 64
                assert labels.first.evaluate("el => el.getScreenCTM().b") == pytest.approx(0)
                view_width, view_height = floor.evaluate(
                    "el => [el.viewBox.baseVal.width, el.viewBox.baseVal.height]"
                )
                assert (view_width > view_height) == (band == "left")
                # The bandstand sits inside the stage, on the band's side of every dancer.
                stand, room = (page.locator(css).bounding_box() for css in (".band", ".stage"))
                side, length = ("x", "width") if band == "left" else ("y", "height")
                nearest = min(
                    box[side]
                    for box in labels.evaluate_all(
                        "all => all.map(el => el.getBoundingClientRect().toJSON())"
                    )
                )
                assert room[side] <= stand[side] and stand[side] + stand[length] < nearest
                assert (stand["width"] < stand["height"]) == (band == "left")
        finally:
            browser.close()


def test_hosted_page_reloads_once_when_the_site_has_a_newer_build(built):
    from playwright.sync_api import expect, sync_playwright

    site = built / "site"
    base = "https://example.org/dancescore/"
    current = (site / "build.txt").read_text().strip()
    published, pages = [current], []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()

            def serve(route):
                name = urlsplit(route.request.url).path.removeprefix("/dancescore/") or "index.html"
                if name == "build.txt":
                    return route.fulfill(body=published[-1])
                if route.request.resource_type == "document":
                    pages.append(name)
                route.fulfill(path=site / name)

            page.route(base + "**", serve)
            page.goto(base)
            expect(page.locator("#offline")).to_have_attribute("data-build", current)
            expect(page.locator("#library")).to_be_visible()
            page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            page.wait_for_timeout(200)
            assert pages == ["index.html"]

            # A newer build goes live while this page sits in a background tab.
            published.append("0123456789abcdef")
            page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            page.wait_for_function(
                "performance.getEntriesByType('navigation')[0].type === 'reload'"
            )
            # The page served here still carries the old id. It must not reload forever.
            page.wait_for_timeout(300)
            assert pages == ["index.html"] * 2

            # A file from this device may need permission again, so it is left alone.
            published.append("fedcba9876543210")
            page.evaluate("history.replaceState(null, '', '?dance=mine.dance.yaml')")
            page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            page.wait_for_timeout(300)
            assert pages == ["index.html"] * 2
        finally:
            browser.close()


def test_keyboard_works_the_library_and_the_player(built):
    from playwright.sync_api import expect, sync_playwright

    site = built / "site"
    base = "https://example.org/dancescore/"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1100, "height": 800})

            def serve(route):
                name = urlsplit(route.request.url).path.removeprefix("/dancescore/") or "index.html"
                target = site / name
                if not target.is_file() and not target.suffix:
                    target = target.with_suffix(".html")
                route.fulfill(path=target)

            page.route(base + "**", serve)
            page.goto(base)
            # The search has the focus and the first dance is picked.
            picked = page.locator("#scores .picked")
            expect(page.locator("#filter")).to_be_focused()
            rows = page.locator("#scores div:not([hidden])")
            expect(picked).to_have_count(1)
            first = rows.first.get_attribute("data-search")
            assert picked.get_attribute("data-search") == first
            # The arrows move the pick: across the row, and to the row below and back.
            page.keyboard.press("ArrowRight")
            assert picked.get_attribute("data-search") == rows.nth(1).get_attribute("data-search")
            page.keyboard.press("ArrowLeft")
            top = picked.bounding_box()["y"]
            page.keyboard.press("ArrowDown")
            assert picked.bounding_box()["y"] > top
            page.keyboard.press("ArrowUp")
            assert picked.get_attribute("data-search") == first
            # Typing searches wherever the focus is, and Escape clears the search.
            page.evaluate("document.activeElement.blur()")
            page.keyboard.type("hall promenade")
            expect(page.locator("#filter")).to_have_value("hall promenade")
            expect(picked.locator("b")).to_have_text("Promenade Mixer")
            page.keyboard.press("Escape")
            expect(page.locator("#filter")).to_have_value("")
            # Enter opens the picked dance.
            page.keyboard.type("orchard")
            page.keyboard.press("Enter")
            player = page.frame_locator("#player")
            expect(player.locator("h1")).to_have_text("Orchard Lane", timeout=20000)
            play, paths = player.locator("#play"), player.locator("#paths")
            expect(play).to_have_accessible_name("Play")
            # Space plays whichever control was clicked last, and does not press it again.
            paths.click()
            expect(paths).to_have_attribute("aria-pressed", "false")
            page.keyboard.press("Space")
            expect(play).to_have_accessible_name("Pause")
            expect(paths).to_have_attribute("aria-pressed", "false")
            page.keyboard.press("k")
            expect(play).to_have_accessible_name("Play")
            page.keyboard.press("p")
            expect(paths).to_have_attribute("aria-pressed", "true")
            page.keyboard.press(">")
            expect(player.locator("#speed span")).to_have_text("1¼×")
            page.keyboard.press("<")
            expect(player.locator("#speed span")).to_have_text("1×")
            frame = page.frames[1]
            start = frame.evaluate("dancescore.time")
            page.keyboard.press("ArrowRight")
            assert frame.evaluate("dancescore.time") == start + 1
            page.keyboard.press("l")
            assert frame.evaluate("dancescore.time") > start + 1
            page.keyboard.press("Home")
            assert frame.evaluate("dancescore.time") == start
            looping = player.locator("#loop").get_attribute("aria-pressed")
            page.keyboard.press("r")
            expect(player.locator("#loop")).not_to_have_attribute("aria-pressed", looping)
            # The metronome ticks each count while the dance plays, and the bandstand lights.
            beat = player.locator("#metronome")
            expect(beat).to_have_attribute("aria-pressed", "false")
            page.keyboard.press("b")
            expect(beat).to_have_attribute("aria-pressed", "true")
            page.keyboard.press("k")
            # The light fades within the beat, so both are looked for at once.
            frame.wait_for_function(
                "dancescore.ticked >= dancescore.time && dancescore.ticked > 1"
                " && document.querySelector('.band').style.getPropertyValue('--pulse') > 0"
            )
            page.keyboard.press("k")
            assert (
                frame.evaluate("document.querySelector('.band').style.getPropertyValue('--pulse')")
                == "0"
            )
            assert frame.evaluate("host.localStorage.getItem('dancescore.metronome')") == "1"
            page.keyboard.press("b")
            expect(beat).to_have_attribute("aria-pressed", "false")
            # A key pressed with the focus outside the player still reaches it.
            page.evaluate("window.focus()")
            page.keyboard.press("k")
            expect(play).to_have_accessible_name("Pause")
            page.keyboard.press("k")
            # The keys are listed, and the list keeps the keyboard while it is open.
            page.keyboard.press("?")
            expect(player.locator("#keys")).to_be_visible()
            expect(player.locator("#keys dt")).to_have_count(
                frame.evaluate("shortcuts.length + offered.length")
            )
            page.keyboard.press("p")
            expect(paths).to_have_attribute("aria-pressed", "true")
            page.keyboard.press("Escape")
            expect(player.locator("#keys")).to_be_hidden()
            # Slash asks for another dance, ready to search, and goes nowhere.
            address = page.url
            page.keyboard.press("/")
            expect(page.locator("#switcher input")).to_be_focused()
            assert page.url == address
            # There an H is a letter to search for. In the player it goes to the library page.
            page.keyboard.press("h")
            expect(page.locator("#switcher input")).to_have_value("h")
            page.keyboard.press("Escape")
            expect(page.locator("#switcher")).to_be_hidden()
            page.keyboard.press("h")
            expect(page.locator("#scores")).to_be_visible()
            expect(page.locator("#player")).to_be_hidden()
        finally:
            browser.close()


def test_hosted_library_url_and_local_selection(built):
    from playwright.sync_api import expect, sync_playwright

    site = built / "site"
    base = "https://example.org/dancescore/"
    remote = "https://music.example.org/raw.yaml?version=1&lang=en"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(reduced_motion="reduce")

            def serve(route):
                name = urlsplit(route.request.url).path.removeprefix("/dancescore/") or "index.html"
                target = site / name
                if not target.is_file() and not target.suffix:
                    target = target.with_suffix(".html")
                route.fulfill(path=target)

            page.route(base + "**", serve)
            fetched = []
            page.on("request", lambda request: fetched.append(urlsplit(request.url).path))
            page.route(
                remote,
                lambda route: route.fulfill(
                    headers={"Access-Control-Allow-Origin": "*"},
                    path=DANCES / "lantern-ring.dance.yaml",
                ),
            )
            page.goto(base)
            expect(page.locator('meta[property="og:title"]')).to_have_attribute(
                "content", "DanceScore"
            )
            if (site / "dancescore.png").exists():
                expect(page.locator('meta[property="og:image"]')).to_have_attribute(
                    "content", re.compile(r"/dancescore\.png\?v=[0-9a-f]{16}$")
                )
            page.add_init_script(
                """window.shown=0;
                const show=HTMLDialogElement.prototype.showModal;
                HTMLDialogElement.prototype.showModal=function(){
                    if(this.id==='loading')shown++;
                    return show.call(this);
                };"""
            )
            page.goto(base + "orchard-lane?focus=1&count=34.09&theme=dark")
            player = page.frame_locator("#player")
            expect(player.locator("h1")).to_have_text("Orchard Lane", timeout=20000)
            expect(page).to_have_title("Orchard Lane")
            assert urlsplit(page.url).path == "/dancescore/orchard-lane"
            assert "score" not in dict(parse_qsl(urlsplit(page.url).query))
            assert "theme" not in dict(parse_qsl(urlsplit(page.url).query))
            expect(player.locator("#theme")).to_have_attribute("aria-description", "Match device")
            shared = page.url
            choose_menu(player, "Color theme", "Dark")
            assert page.url == shared
            page.reload()
            expect(page.locator('meta[property="og:title"]')).to_have_attribute(
                "content", "Orchard Lane"
            )
            if (site / "orchard-lane.png").exists():
                expect(page.locator('meta[property="og:image"]')).to_have_attribute(
                    "content", re.compile(r"/orchard-lane\.png\?v=[0-9a-f]{16}$")
                )
                expect(page.locator('meta[property="og:image:width"]')).to_have_attribute(
                    "content", "1200"
                )
                expect(page.locator('meta[property="og:image:height"]')).to_have_attribute(
                    "content", "630"
                )
            expect(player.locator("h1")).to_have_text("Orchard Lane", timeout=20000)
            expect(player.locator(".dancer-label:visible")).to_have_count(4)
            expect(player.locator("#theme")).to_have_attribute("aria-description", "Dark")
            assert "count" not in dict(parse_qsl(urlsplit(page.url).query))
            page.goto(base + "orchard-lane?count=22&zoom=2")
            expect(player.locator("h1")).to_have_text("Orchard Lane", timeout=20000)
            assert urlsplit(page.url).path == "/dancescore/orchard-lane"
            assert page.frames[1].evaluate("dancescore.time") == -3
            assert player.locator("#zoom").count() == 0
            assert "zoom" not in dict(parse_qsl(urlsplit(page.url).query))
            # The library is a page of its own, with its own address, and Back returns.
            to_library(page)
            expect(page.locator("#library")).to_be_visible()
            assert urlsplit(page.url).path == "/dancescore/" and not urlsplit(page.url).query
            page.go_back()
            expect(player.locator("h1")).to_have_text("Orchard Lane", timeout=20000)
            page.go_forward()
            # Where two fit side by side the dances are cards with a still; narrower, rows.
            expect(page.locator("#scores .thumb svg").first).to_be_visible()
            expect(page.locator("#scores .plan").first).to_be_hidden()
            # The wheel scrolls the page with the pointer over a card.
            page.locator("#scores .thumb").first.hover()
            page.mouse.wheel(0, 200)
            page.wait_for_function("document.querySelector('main').scrollTop === 200")
            page.evaluate("document.querySelector('main').scrollTop = 0")
            wide = page.viewport_size
            page.set_viewport_size({"width": 390, "height": 844})
            expect(page.locator("#scores .thumb").first).to_be_hidden()
            expect(page.locator("#scores .plan").first).to_be_visible()
            page.set_viewport_size(wide)
            search = page.get_by_role("searchbox", name="Search dances")
            search.fill("improper 6")
            expect(page.locator("#scores div:visible")).to_have_count(1)
            expect(page.locator("#scores div:visible")).to_contain_text("Orchard Lane")
            # A search leaves only the headings that still have a dance under them.
            expect(page.locator("#scores h3:visible")).to_have_text(["Longways, improper"])
            search.fill("unlisted")
            expect(page.locator("#status")).to_have_text("No matching dances.")
            expect(page.locator("#scores h3:visible")).to_have_count(0)
            for term, title in [
                ("hall promenade", "Promenade Mixer"),
                ("Harper’s Welcome", "March of the Two Couples"),
                ("Ring the", "Circle Exchange"),
            ]:
                search.fill(term)
                expect(page.locator("#scores div:visible")).to_have_count(1)
                expect(page.locator("#scores div:visible")).to_contain_text(title)
            search.clear()
            page.get_by_role("link", name="Library Example", exact=True).click()
            expect(player.locator("h1")).to_have_text("Library Example")
            expect(page).to_have_title("Library Example")
            assert urlsplit(page.url).path == "/dancescore/custom"
            # A dance opened from the library page leaves the library one step back.
            page.go_back()
            expect(page.locator("#library")).to_be_visible()
            assert urlsplit(page.url).path == "/dancescore/"
            page.go_forward()
            expect(player.locator("h1")).to_have_text("Library Example", timeout=20000)
            expect(player.locator("#focus")).to_be_hidden()
            # Library dances arrive compiled, too soon for the loading screen to show.
            assert page.evaluate("shown") == 0
            # Only a visitor's own YAML needs the compiler.
            assert "/dancescore/compiled/custom.json" in fetched
            assert "/dancescore/compiler.gz" not in fetched
            # A link opens from a dance as it does from the library.
            player.locator("#browse").click()
            page.locator("#switcher input").fill(remote)
            page.keyboard.press("Enter")
            expect(player.locator("h1")).to_have_text("Lantern Ring", timeout=20000)
            expect(page).to_have_title("Lantern Ring")
            assert "/dancescore/compiler.gz" in fetched
            assert urlsplit(page.url).path == "/dancescore/"
            expect(player.locator("#focus")).to_be_hidden()
            params = dict(parse_qsl(urlsplit(page.url).query))
            assert params["url"] == remote and "score" not in params
            page.reload()
            expect(player.locator("h1")).to_have_text("Lantern Ring", timeout=20000)
            to_library(page)
            page.locator("#filter").fill("file:///tmp/secret.yaml")
            page.get_by_role("button", name="Open link").click()
            expect(page.locator("#notice")).to_contain_text("HTTPS")
            expect(page.locator("#library")).to_be_visible()
            page.set_input_files("#files", DANCES / "practice.dance.yaml")
            expect(player.locator("h1")).to_have_text("Back Where We Started")
            params = dict(parse_qsl(urlsplit(page.url).query))
            assert params["dance"] == "practice.dance.yaml" and "url" not in params
        finally:
            browser.close()


def test_text_from_a_dance_is_shown_as_text(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    markup = '<img src=x onerror="window.bad=1"><script>window.bad=1</script>'
    compiled = compile_file(DANCES / "practice.dance.yaml")
    compiled.data["title"] = markup
    compiled.data["source"] = {
        "url": "https://example.org/dance?a=1&b=2",
        "author": markup,
        "aliases": ["One", markup],
        "notes": "javascript:window.bad=1",
    }
    write_player(compiled, tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.goto((tmp_path / "index.html").as_uri())
            expect(page.locator("h1")).to_have_text(markup)
            expect(page).to_have_title(markup)
            page.locator("#info").click()
            source = page.locator("#notes .source")
            expect(source).to_have_text(
                f"Sourceexample.org ↗Author{markup}Also calledOne, {markup}Notesjavascript:window.bad=1"
            )
            # Only the web address is a link, and nothing from the dance became an element.
            expect(source.locator("*:not(dt, dd)")).to_have_count(1)
            expect(source.locator("a")).to_have_attribute(
                "href", "https://example.org/dance?a=1&b=2"
            )
            assert page.locator("h1 *").count() == 0
            assert page.evaluate("window.bad") is None
        finally:
            browser.close()


@pytest.mark.parametrize("size", [{"width": 390, "height": 844}, {"width": 1180, "height": 820}])
def test_loading_title_lands_on_the_heading_word_for_word(built, size):
    from playwright.sync_api import sync_playwright

    site = built / "site"
    base = "https://example.org/dancescore/"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport=size)

            def serve(route):
                name = urlsplit(route.request.url).path.removeprefix("/dancescore/")
                target = site / name
                # A slow dance brings up the loading screen, as a visitor's own file does.
                if name.startswith("compiled/"):
                    page.wait_for_timeout(700)
                route.fulfill(path=target if target.is_file() else target.with_suffix(".html"))

            page.route(base + "**", serve)
            # Hold the reveal still so it can be measured where the title lands.
            page.add_init_script(
                """const animate=Element.prototype.animate;
                window.held=[];
                Element.prototype.animate=function(...args){
                    const animation=animate.apply(this,args);
                    animation.pause();
                    held.push(animation);
                    return animation;
                };"""
            )
            # This title takes one line while loading and two in a phone's heading.
            page.goto(base + "doubles-and-changes")
            page.wait_for_function("held.some(a=>a.effect.target.id==='loading')")
            landed = page.evaluate(
                """() => {
                    const frame=document.getElementById('player'), at=frame.getBoundingClientRect();
                    const heading=frame.contentDocument.querySelector('h1');
                    for(const animation of held)animation.currentTime=410;
                    const spot=range=>{
                        const {left,top,width,height}=range.getBoundingClientRect();
                        return [left+width/2,top+height/2];
                    };
                    const words=[...document.querySelectorAll('#loading-name span')].map(span=>{
                        const range=new Range();
                        range.selectNodeContents(span);
                        return [span.textContent,...spot(range)];
                    });
                    const targets=[...heading.firstChild.data.matchAll(/\\S+/g)].map(({0:word,index})=>{
                        const range=new Range();
                        range.setStart(heading.firstChild,index);
                        range.setEnd(heading.firstChild,index+word.length);
                        const [x,y]=spot(range);
                        return [word,x+at.left,y+at.top];
                    });
                    return {words,targets,lines:new Set(targets.map(([,,y])=>Math.round(y))).size,
                        hidden:heading.getAnimations().length
                            || getComputedStyle(document.getElementById('loading-name')).opacity!=='1'};
                }"""
            )
            # The title is never faded out and back in: its words rest on the heading's own.
            assert not landed["hidden"]
            assert landed["lines"] == (2 if size["width"] < 600 else 1)
            assert [word for word, *_ in landed["words"]] == [
                "March",
                "of",
                "the",
                "Two",
                "Couples",
            ]
            for (word, x, y), (target, tx, ty) in zip(landed["words"], landed["targets"]):
                assert word == target and abs(x - tx) < 1 and abs(y - ty) < 1
            # The loading screen is gone before its animations let go of it.
            page.evaluate("held.forEach(animation=>animation.finish())")
            page.wait_for_function("!document.getElementById('loading').open")
        finally:
            browser.close()


@pytest.mark.parametrize("hosted", [True, False], ids=["website", "offline app"])
def test_an_open_dance_offers_its_own_spec_to_save(built, hosted):
    from playwright.sync_api import expect, sync_playwright

    base = "https://example.org/dancescore/"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 1100, "height": 800})

            def serve(route):
                name = urlsplit(route.request.url).path.removeprefix("/dancescore/") or "index.html"
                target = built / "site" / name
                route.fulfill(path=target if target.is_file() else target.with_suffix(".html"))

            page.route(base + "**", serve)
            page.goto(base if hosted else (built / "DanceScore.html").as_uri())
            # The search works once the library has its list.
            expect(page.locator("#scores div").first).to_be_visible(timeout=20000)
            page.keyboard.type("orchard")
            page.keyboard.press("Enter")
            player = page.frame_locator("#player")
            expect(player.locator("h1")).to_have_text("Orchard Lane", timeout=20000)
            player.locator("#export").click()
            spec = player.get_by_role("menuitem", name="Dance spec")
            expect(spec).to_be_visible()
            with page.expect_download() as download:
                spec.click()
            # The file is the dance as it was written, under its own name.
            assert download.value.suggested_filename == "orchard-lane.dance.yaml"
            written = (DANCES / "orchard-lane.dance.yaml").read_bytes()
            assert Path(download.value.path()).read_bytes() == written
            expect(player.locator("#export-status")).to_have_text("Dance spec download started.")
        finally:
            browser.close()


@pytest.mark.parametrize("name", ["lantern-ring", "balance-and-swing"])
def test_going_round_again_turns_nobody_abruptly(tmp_path, name):
    from playwright.sync_api import sync_playwright

    write_player(compile_file(DANCES / f"{name}.dance.yaml"), tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.goto((tmp_path / "index.html").as_uri())
            # Each dancer's facing through the last half count, the lap, and the first half
            # count, read from the track that carries them on.
            walk = page.evaluate(
                """() => {
                    const span=dance['duration-counts'],walk=[];
                    for(let t=span-.5;t<=span;t+=.02)walk.push(poseAt(Math.min(t,span)).poses.map(p=>p[2]));
                    lapOn();
                    for(let t=0;t<=.5;t+=.02)walk.push(handOn.map(track=>poseAt(t).poses[track][2]));
                    return {walk,apart:dance.frames.at(-1).poses.map((p,i)=>p[2]-dance.frames[0].poses[handOn[i]][2])};
                }"""
            )

            def turn(a, b):
                return abs((a - b + 180) % 360 - 180)

            # The dance ends with dancers facing another way than the next lap begins.
            assert max(turn(gap, 0) for gap in walk["apart"]) > 20
            steps = [turn(a, b) for now, then in pairwise(walk["walk"]) for a, b in zip(now, then)]
            assert max(steps) < 12
        finally:
            browser.close()


@pytest.mark.parametrize("name", ["promenade-mixer", "orchard-lane"])
def test_looping_carries_every_dancer_on_from_where_they_finished(tmp_path, name):
    from playwright.sync_api import sync_playwright

    write_player(compile_file(DANCES / f"{name}.dance.yaml"), tmp_path)
    snapshot = """() => [...document.querySelectorAll('[data-dancer]')].map(g => {
        const [x, y] = g.getAttribute('transform').match(/-?[\\d.]+(?:e-?\\d+)?/g).map(Number);
        return [x, y, g.querySelector('.dancer-body').getAttribute('fill'),
            g.querySelector('text').textContent];
    })"""

    def worn(dancers, numbered):
        # Who stands at each place: their color, and their number where it is their own.
        return sorted(
            (round(x), round(y), color, number if numbered else "")
            for x, y, color, number in dancers
        )

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            # Without easing, a dancer stands exactly on the compiled place.
            page = browser.new_page(reduced_motion="reduce")
            page.goto((tmp_path / "index.html").as_uri())
            # A circle numbers each dancer's own couple. A longways number is this round's place.
            numbered = page.evaluate("ownNumbers")
            page.evaluate("seek(0)")
            home = worn(page.evaluate(snapshot), numbered)
            page.evaluate("time=dance['duration-counts']; draw()")
            finish = worn(page.evaluate(snapshot), numbered)
            assert finish != home

            # Stepping past the last move goes round again from where everyone finished.
            page.evaluate("seek(dance.events.at(-1).start); nextMove()")
            assert page.evaluate("time") == 0
            assert worn(page.evaluate(snapshot), numbered) == finish

            # So does playing through the end.
            page.locator("#restart").click()
            page.evaluate("seek(0)")
            assert worn(page.evaluate(snapshot), numbered) == home
            page.evaluate("time=dance['duration-counts']-.2; stoppingAt=null")
            page.locator("#play").click()
            page.wait_for_function("time<1")
            page.locator("#play").click()
            assert page.evaluate("time") == 0
            assert worn(page.evaluate(snapshot), numbered) == finish

            # Enough laps bring everyone home, as the whole-dance GIF does.
            for _ in range(page.evaluate("exportPasses().length") - 1):
                page.evaluate("seek(dance.events.at(-1).start); nextMove()")
            assert worn(page.evaluate(snapshot), numbered) == home
        finally:
            browser.close()


def test_a_dance_plays_its_own_tune_until_muted(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    tune = midi([(0, 96, 67, 0), (96, 96, 71, 0), (192, 96, 60, 0), (288, 96, 64, 0)])
    score = (DANCES / "practice.dance.yaml").read_text()
    path = tmp_path / "fetched.dance.yaml"
    for wrong in ("reel.mid", "http://tunes.example/reel.mid", "https://tunes.example"):
        path.write_text(score + f"tune: {wrong}\n")
        with pytest.raises(DanceError, match="does not match"):
            compile_file(path)
    path.write_text(score + "tune: https://tunes.example/reel.mid\nlead-in: 2\n")
    fetched = compile_file(path)
    # The app gives the player a tune from its library whole.
    held = compile_file(DANCES / "practice.dance.yaml")
    held.data["music"] = {
        "title": "Practice",
        "lead-in": 2,
        "data": base64.b64encode(tune).decode(),
    }

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        try:
            write_player(held, tmp_path)
            context = browser.new_context(viewport={"width": 1100, "height": 800})
            page = context.new_page()
            page.goto((tmp_path / "index.html").as_uri())
            music = page.locator("#music")
            expect(music).to_have_attribute("data-on", "true")
            expect(music).to_have_attribute("data-hint", "Mute Practice")
            # Its two lead-in beats sound before count one.
            assert page.evaluate("[lead, dancescore.first, dancescore.tune.notes.length]") == [
                2,
                -2,
                4,
            ]
            page.keyboard.press("k")
            page.wait_for_function("dancescore.time > 0.5 && dancescore.sung > 0")
            page.keyboard.press("k")
            # A mute is remembered for the next dance, and so is its undoing.
            page.keyboard.press("m")
            expect(music).to_have_attribute("data-on", "false")
            page.reload()
            expect(music).to_have_attribute("data-hint", "Unmute Practice")
            assert page.evaluate("dancescore.first") == -2
            page.keyboard.press("m")
            expect(music).to_have_attribute("data-on", "true")
            # A tune given by its address is fetched as the dance opens.
            asked = []

            def serve(route):
                asked.append(route.request.url)
                if len(asked) == 1:
                    route.fulfill(status=200, content_type="audio/midi", body=tune)
                else:
                    route.fulfill(status=404)

            context.route("https://tunes.example/**", serve)
            write_player(fetched, tmp_path)
            page.goto((tmp_path / "index.html").as_uri())
            expect(music).to_have_attribute("data-hint", "Mute reel.mid")
            assert page.evaluate("[lead, dancescore.tune.notes.length]") == [2, 4]
            assert asked == ["https://tunes.example/reel.mid"]
            page.reload()
            expect(page.locator("#export-status")).to_have_text(
                "Could not play reel.mid: HTTP 404."
            )
            expect(music).to_have_attribute("data-on", "false")
        finally:
            browser.close()


def test_hands_held_up_are_drawn_over_the_dancers(tmp_path):
    from playwright.sync_api import sync_playwright

    compiled = compile_file(DANCES / "under-and-over.dance.yaml")
    dive = next(e for e in compiled.data["events"] if e["figure"] == "dip-and-dive")
    write_player(compiled, tmp_path)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.goto((tmp_path / "index.html").as_uri())
            page.wait_for_function("window.dancescore")

            def arching(frame):
                return {i for a, b, _, _, *up in frame["hands"] if up for i in (a, b)}

            # A moment with an arch up and other hands held low, the same just before and after.
            frames = compiled.data["frames"]
            frame = next(
                now
                for before, now, after in zip(frames, frames[1:], frames[2:])
                # The player seeks to whole counts.
                if now["count"] > dive["start"]
                and now["count"] % 1 == 0
                and arching(now)
                and any(len(hold) == 4 for hold in now["hands"])
                and arching(before) == arching(now) == arching(after)
            )
            page.evaluate(f"dancescore.seek({frame['count']})")
            # An arch's arms are painted over every dancer but the two whose arms they are.
            # Arms held low stay under everyone.
            assert page.locator("#raised line").count() > 0
            assert page.locator("#hands line").count() > 0
            over = page.evaluate("""() => {
                const after=(a,b)=>Boolean(a.compareDocumentPosition(b)&Node.DOCUMENT_POSITION_FOLLOWING);
                const low=document.querySelector('#hands'),high=document.querySelector('#raised');
                const dancers=[...document.querySelectorAll('[data-dancer]')];
                if(!dancers.every(d=>after(low,d)))throw new Error('an arm held low is over a dancer');
                return dancers.map(d=>after(high,d));
            }""")
            ids = page.locator("[data-dancer]").evaluate_all(
                "els => els.map(el => el.dataset.dancer)"
            )
            names = [dancer["id"] for dancer in compiled.data["dancers"]]
            assert {names.index(name) for name, on_top in zip(ids, over) if on_top} == arching(
                frame
            )
            page.evaluate("dancescore.seek(2)")
            assert page.locator("#raised line").count() == 0
        finally:
            browser.close()


def choose(field, words):
    """Pick from a list of choices by typing, as a user would."""
    field.click()
    field.page.keyboard.type(words)
    field.page.keyboard.press("Enter")


def to_library(page):
    page.frame_locator("#player").locator("#browse").click()
    page.get_by_role("link", name="Go to library page").click()


def to_another(page):
    page.frame_locator("#player").locator("#browse").click()
    page.locator("#switcher [role=option]").filter(has_text="Figure Eights").click()


def editing_page(browser, built, hosted):
    """The built app, on the website or as the offline file, saving by download."""
    base = "https://example.org/dancescore/"
    page = browser.new_page(viewport={"width": 1200, "height": 1200})
    page.add_init_script("delete window.showSaveFilePicker")

    def serve(route):
        name = urlsplit(route.request.url).path.removeprefix("/dancescore/") or "index.html"
        target = built / "site" / name
        route.fulfill(path=target if target.is_file() else target.with_suffix(".html"))

    page.route(base + "**", serve)
    page.goto(base if hosted else (built / "DanceScore.html").as_uri())
    return page


@pytest.mark.parametrize("hosted", [True, False], ids=["website", "offline app"])
def test_a_new_dance_is_written_in_the_editor_and_previewed_as_it_changes(built, hosted):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = editing_page(browser, built, hosted)
            page.get_by_role("button", name="New dance").click()
            editor, player = page.locator("#editor"), page.frame_locator("#player")
            expect(player.locator("h1")).to_have_text("New dance", timeout=90000)
            moves = editor.locator(".move")
            expect(moves).to_have_count(2)
            length = editor.locator(".section>header small")
            expect(length).to_have_text("16 counts")
            expect(page.locator("#loading")).to_be_hidden()

            # A move is one of the figures its formation can dance, and nothing else.
            # Each move wears its library's icon, and the two circles turn opposite ways.
            drawn = [
                moves.nth(k).locator(".move-icon path").first.get_attribute("d") for k in (0, 1)
            ]
            assert drawn == [Library().icons["ring-left"], Library().icons["ring-right"]]
            move = moves.nth(1).get_by_label("Move", exact=True)
            move.focus()
            names = moves.nth(1).locator("li[role=option]").all_text_contents()
            assert "circle right" in names and "reel the set" not in names
            # The whole list is in the editor, on a wide screen as on a phone.
            for width in (1280, 800, 390):
                page.set_viewport_size({"width": width, "height": 800})
                assert editor.evaluate("""editor => {
                    const list=editor.querySelector('.chooser ul:not([hidden])').getBoundingClientRect();
                    const {left,right}=editor.getBoundingClientRect();
                    return list.left>=left && list.right<=right && editor.scrollWidth<=editor.clientWidth;
                }"""), width
            page.set_viewport_size({"width": 1280, "height": 720})
            # One that cannot be danced from where the dancers stand says why, and comes last.
            warned = moves.nth(1).locator("li.warned")
            expect(warned.filter(has_text="line up and back")).to_have_count(1)
            why = moves.nth(1).locator("li.reason.warned")
            expect(why.filter(has_text="Needs a line of four across the set")).to_have_count(1)
            # A reason is said once, however many moves it is true of.
            assert len(set(why.all_text_contents())) == why.count()
            # Typing narrows the list to the names with those words, and plays nothing.
            page.keyboard.type("two hand")
            found = moves.nth(1).locator("li[role=option]").all_text_contents()
            assert found and all("two" in name and "hand" in name for name in found)
            expect(player.locator("#play")).to_have_accessible_name("Play")
            # Only a figure from the list can be chosen: anything else leaves the move as it was.
            page.keyboard.type(" zzz")
            expect(moves.nth(1).locator("li[role=option]")).to_have_count(0)
            page.keyboard.press("Enter")
            page.keyboard.press("Escape")
            expect(move).to_have_value("circle right")
            # Its parameters offer the library's values, and the preview follows each change.
            moves.nth(1).get_by_label("counts", exact=True).fill("12")
            moves.nth(1).get_by_label("counts", exact=True).press("Tab")
            expect(length).to_have_text("20 counts")
            moves.nth(1).get_by_label("turns", exact=True).focus()
            assert moves.nth(1).locator("li[role=option]:visible").all_text_contents() == [
                "1",
                "1.25",
                "1.5",
                "2",
            ]
            # A number out of range becomes the nearest one allowed.
            tempo = editor.get_by_label("Tempo", exact=True)
            tempo.fill("999")
            tempo.press("Tab")
            expect(tempo).to_have_value("240")
            expect(player.locator("#meta")).to_contain_text("240 counts/min")

            # A move at rest is one line, which says what it changes. Working on one opens it.
            expect(moves.nth(0).get_by_label("turns", exact=True)).to_be_hidden()
            choose(moves.nth(1).get_by_label("turns", exact=True), "1.25")
            moves.nth(0).locator(".length").click()
            expect(moves.nth(1).locator(".changes")).to_have_text("once and a quarter")
            expect(moves.nth(1).locator(".length")).to_have_text("12")
            expect(moves.nth(1).get_by_label("turns", exact=True)).to_be_hidden()

            # A changed value can be set back to its default, and only a changed one offers to.
            reset = moves.nth(0).get_by_role("button", name="Reset turns to 1")
            expect(reset).to_be_hidden()
            choose(moves.nth(0).get_by_label("turns", exact=True), "1.5")
            reset.click()
            expect(moves.nth(0).get_by_label("turns", exact=True)).to_have_value("1")
            expect(reset).to_be_hidden()
            # A circle to the left goes no other way.
            expect(moves.nth(0).get_by_label("direction", exact=True)).to_have_count(0)

            # Escape folds the open move, and so does a press on its line or outside it.
            opened = editor.locator(".move.at")
            page.keyboard.press("Escape")
            expect(opened).to_have_count(0)
            # It leaves neither the editor nor, from the player, for the library.
            page.keyboard.press("Escape")
            player.locator("#figure").click()
            page.keyboard.press("Escape")
            expect(editor).to_be_visible()
            moves.nth(0).locator(".length").click()
            expect(opened).to_have_count(1)
            moves.nth(0).locator(".length").click()
            expect(opened).to_have_count(0)
            moves.nth(0).locator(".length").click()
            editor.get_by_role("heading", name="Sections").click()
            expect(opened).to_have_count(0)
            moves.nth(0).locator(".length").click()
            opened.get_by_role("button", name="Fold move").click()
            expect(opened).to_have_count(0)

            # A dance that does not yet end where it began is still shown, with what it lacks
            # said after its last move.
            moves.nth(1).locator(".length").click()
            title_at = editor.get_by_label("Title", exact=True).evaluate("e => e.offsetTop")
            choose(moves.nth(1).get_by_label("turns", exact=True), "1.5")
            expect(editor.locator(".section>.add .problem")).to_contain_text("where they began")
            assert editor.get_by_label("Title", exact=True).evaluate("e => e.offsetTop") == title_at
            expect(page.locator("#notice")).to_be_empty()
            expect(player.locator("#meta")).to_contain_text("20 counts")
            # With it come moves that would finish the round, each a press away.
            ways = editor.locator(".ways button")
            expect(ways.first).to_be_visible()
            ways.first.click()
            expect(moves).to_have_count(3)
            expect(editor.locator(".problem")).to_have_count(0)
            moves.nth(2).get_by_role("button", name="Remove move").click()
            expect(editor.locator(".section>.add .problem")).to_contain_text("where they began")
            choose(moves.nth(1).get_by_label("turns", exact=True), "1")
            # A move that would leave the round unfinished says so in the list, and can still be chosen.
            move.focus()
            crossing = moves.nth(1).locator("li.warned").filter(has_text="partners cross").first
            expect(crossing).to_be_visible()
            expect(moves.nth(1).locator("li.reason.warned")).to_contain_text(
                ["Leaves the round unfinished"]
            )
            page.keyboard.press("Escape")
            expect(editor.locator(".problem")).to_have_count(0)
            expect(editor.locator("#editor-error")).to_be_empty()

            editor.get_by_label("Title", exact=True).fill("Garden Gate")
            editor.get_by_label("Title", exact=True).press("Tab")
            expect(player.locator("h1")).to_have_text("Garden Gate")
            editor.get_by_role("button", name="Add move").click()
            expect(moves).to_have_count(3)
            expect(length).to_have_text("24 counts")

            # Rounds can be one to each couple, and a move so many counts to each. Set another way,
            # a length stays what it was.
            rounds = editor.locator(".row", has=page.get_by_label("Rounds", exact=True))
            choose(rounds.get_by_label("Set by"), "one per couple")
            expect(rounds.get_by_label("Rounds", exact=True)).to_have_value("2")
            wait = moves.nth(2)
            expect(wait.get_by_label("counts", exact=True)).to_have_value("4")
            choose(wait.get_by_label("Set by"), "per couple")
            expect(wait.get_by_label("counts", exact=True)).to_have_value("2")
            expect(wait.get_by_text("= 4 with 2 couples")).to_be_visible()
            # Whatever is typed, it comes to a length that is allowed.
            wait.get_by_label("Plus").fill("-90")
            wait.get_by_label("Plus").press("Tab")
            expect(wait.get_by_label("Plus")).to_have_value("-3")
            expect(length).to_have_text("21 counts")
            # Only a wait can fill a phrase.
            moves.nth(0).locator(".length").click()
            moves.nth(0).get_by_label("Set by").click()
            expect(moves.nth(0).locator("li[role=option]")).to_have_text(["counts", "per couple"])
            page.keyboard.press("Escape")
            wait.locator(".length").click()
            # What is chosen from a list is said there, and the list stays closed.
            choose(wait.get_by_label("Set by"), "counts")
            expect(wait.get_by_label("Set by")).to_be_focused()
            expect(wait.get_by_role("listbox")).to_have_count(0)
            # Every menu is the editor's own.
            expect(editor.locator("select")).to_have_count(0)
            # Lengths are added up at once, before the compiler has been asked.
            page.evaluate("() => { window.asked = ask; ask = () => new Promise(() => {}); }")
            choose(wait.get_by_label("Set by"), "to fill")
            expect(wait.locator(".length")).to_have_text("12")
            page.evaluate("() => { ask = window.asked; }")
            expect(wait.get_by_label("counts", exact=True)).to_have_value("16")
            expect(length).to_have_text("32 counts")
            wait.get_by_role("button", name="Reset counts to 4").click()
            expect(length).to_have_text("24 counts")
            choose(wait.get_by_label("Set by"), "per couple")

            # Alt with an arrow key puts a move a place up or down, and its line keeps the focus.
            def named(k):
                return moves.nth(k).get_by_label("Move", exact=True)

            moves.nth(2).locator(".grip").focus()
            page.keyboard.press("Alt+ArrowUp")
            for k, name in enumerate(["circle left", "wait", "circle right"]):
                expect(named(k)).to_have_value(name)
            expect(moves.nth(1).locator(".grip")).to_be_focused()
            # A press on a move at rest opens the move and not its list, so its values are in view.
            # The next one opens the list, on its icon as on its name, and another closes it.
            listed, icon = moves.nth(0).get_by_role("listbox"), moves.nth(0).locator(".move-icon")

            def press_on_icon():
                at = icon.first.bounding_box()
                page.mouse.click(at["x"] + at["width"] / 2, at["y"] + at["height"] / 2)

            expect(moves.nth(0)).not_to_have_class("move at")
            for shown in (0, 1, 0, 1):
                press_on_icon()
                expect(moves.nth(0)).to_have_class("move at")
                expect(listed).to_have_count(shown)
            # A press beside an open list closes the list, and leaves the move open.
            editor.get_by_role("heading", name="Sections").click()
            expect(listed).to_have_count(0)
            expect(moves.nth(0)).to_have_class("move at")
            # The buttons of a line are in line with one another.
            middles = moves.nth(0).evaluate(
                """move => [...move.firstChild.querySelectorAll('.glyph')].map(glyph => {
                  const box=glyph.getBoundingClientRect();
                  return Math.round(box.top+box.height/2);
                })"""
            )
            assert len(middles) == 4 and len(set(middles)) == 1
            # A move just lifted leaves one gap, its own place, and let go there nothing changes.
            grip = moves.nth(1).locator(".grip").bounding_box()
            x, y = grip["x"] + grip["width"] / 2, grip["y"] + grip["height"] / 2
            for way in (12, -12):
                page.mouse.move(x, y)
                page.mouse.down()
                page.mouse.move(x, y + way, steps=3)
                expect(editor.locator(".gap")).to_have_count(1)
                assert editor.evaluate(
                    "e => e.querySelector('.gap').nextElementSibling.classList.contains('lifted')"
                )
                page.mouse.up()
                expect(named(1)).to_have_value("wait")
            # Dragging by the grip drops a move where the gap is: here, after the last. Escape
            # puts it back.
            grip, last = moves.nth(0).locator(".grip").bounding_box(), moves.nth(2).bounding_box()
            page.mouse.move(grip["x"] + grip["width"] / 2, grip["y"] + grip["height"] / 2)
            page.mouse.down()
            page.mouse.move(grip["x"] + 40, last["y"] + last["height"] - 4, steps=8)
            expect(editor.locator(".gap")).to_have_count(1)
            page.keyboard.press("Escape")
            page.mouse.up()
            expect(named(0)).to_have_value("circle left")
            page.mouse.move(grip["x"] + grip["width"] / 2, grip["y"] + grip["height"] / 2)
            page.mouse.down()
            page.mouse.move(grip["x"] + 40, last["y"] + last["height"] - 4, steps=8)
            page.mouse.up()
            for k, name in enumerate(["wait", "circle right", "circle left"]):
                expect(named(k)).to_have_value(name)
            expect(editor.locator(".gap")).to_have_count(0)
            expect(length).to_have_text("24 counts")

            # Everything written about the dance is free text, kept when given.
            editor.get_by_text("About the dance").click()
            editor.get_by_label("Notes", exact=True).fill("Gently.\nThen again.")
            editor.get_by_label("Aliases", exact=True).fill("The Gate\n\n The Garden ")
            editor.get_by_label("Author", exact=True).fill("A. Nonymous")
            editor.get_by_label("Tune", exact=True).fill("Latch")
            editor.get_by_label("Tune", exact=True).fill("")
            editor.get_by_label("Title", exact=True).focus()

            # A section is dragged whole, and a move can cross between them.
            editor.get_by_role("button", name="Add section").click()
            sections = editor.locator(".section")
            expect(sections).to_have_count(2)
            sections.nth(1).scroll_into_view_if_needed()
            grip = sections.nth(1).locator(".grip").first.bounding_box()
            x, y = grip["x"] + grip["width"] / 2, grip["y"] + grip["height"] / 2
            page.mouse.move(x, y)
            page.mouse.down()
            expect(moves.first).to_be_visible()
            page.mouse.move(x, sections.nth(0).bounding_box()["y"] + 10, steps=8)
            page.mouse.up()
            expect(sections.nth(0).get_by_label("Section name")).to_have_value("New section")
            sections.nth(1).locator(".move .grip").first.focus()
            page.keyboard.press("Alt+ArrowUp")
            expect(sections.nth(0).locator(".move")).to_have_count(2)
            page.keyboard.press("Alt+ArrowDown")
            expect(sections.nth(0).locator(".move")).to_have_count(1)
            with page.expect_download() as download:
                editor.get_by_role("button", name="Save file").click()
            assert download.value.suggested_filename == "garden-gate.dance.yaml"
            saved = parse_yaml(Path(download.value.path()).read_text(), "saved")
            assert saved["title"] == "Garden Gate" and saved["tempo"] == 240
            assert saved["source"] == {
                "notes": "Gently.\nThen again.",
                "aliases": ["The Gate", "The Garden"],
                "author": "A. Nonymous",
            }
            assert list(saved)[-1] == "sections" and saved["repeats"] == "couples"
            assert saved["sections"][1]["sequence"] == [
                {"wait": {"counts": {"per-couple": 2}}},
                {"circle-right": {"counts": 12}},
                "circle-left",
            ]
        finally:
            browser.close()


def test_a_request_nobody_waits_for_does_not_hold_up_the_next(built):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = editing_page(browser, built, hosted=False)
            answers = page.evaluate(
                """async () => {
                  const write={edit:{do:'write',document:{title:'x'},head:''}};
                  const [skipped,kept]=await Promise.all([ask(write,()=>true),ask(write)]);
                  return [skipped===STALE,kept.text];
                }"""
            )
            assert answers == [True, "title: x\n"]
        finally:
            browser.close()


def test_escape_closes_one_thing_and_is_never_left_to_the_browser(built):
    """A browser leaves a full-screen window on an Escape that the page has not taken."""
    from playwright.sync_api import expect, sync_playwright

    escape = """() => !document.activeElement.dispatchEvent(
        new KeyboardEvent('keydown', {key: 'Escape', bubbles: true, cancelable: true}))"""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = editing_page(browser, built, hosted=True)
            expect(page.locator("#scores div").first).to_be_visible(timeout=20000)
            assert page.evaluate(escape)
            page.goto(page.url + "orchard-lane")
            player = page.frame_locator("#player")
            expect(player.locator("#tune")).to_be_visible(timeout=90000)
            frame = page.frames[1]
            for opener, opened in (
                ("#tune", "#tunes"),
                ("#speed", "#speed-menu"),
                ("#theme", "#theme-menu"),
            ):
                player.locator(opener).click()
                expect(player.locator(opened)).to_be_visible()
                assert frame.evaluate(escape), opened
                expect(player.locator(opened)).to_be_hidden()
                expect(player.locator("h1")).to_be_visible()
            # With nothing open it does nothing: it is no way to leave the dance.
            address = page.url
            assert frame.evaluate(escape)
            page.wait_for_timeout(300)
            assert page.url == address
            expect(player.locator("h1")).to_be_visible()
            page.keyboard.press("e")
            page.wait_for_function("() => editing?.shown", timeout=90000)
            page.locator(".move .length").first.click()
            expect(page.locator(".move.at")).to_have_count(1)
            assert page.evaluate(escape)
            expect(page.locator(".move.at")).to_have_count(0)
            assert page.evaluate(escape)
            assert frame.evaluate(escape)
            expect(page.locator("#editor")).to_be_visible()
        finally:
            browser.close()


@pytest.mark.parametrize("hosted", [True, False], ids=["website", "offline app"])
def test_another_dance_is_chosen_over_the_one_that_is_playing(built, hosted):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = editing_page(browser, built, hosted)
            page.locator("#scores").get_by_role("link", name="Orchard Lane", exact=True).click()
            player, switcher = page.frame_locator("#player"), page.locator("#switcher")
            heading, search = player.locator("h1"), switcher.locator("input")
            rows, marked = switcher.locator("[role=option]"), switcher.locator(".at")
            expect(heading).to_have_text("Orchard Lane", timeout=90000)
            expect(page.locator("#loading")).to_be_hidden()
            address, clock = page.url.split("&count")[0], "dancescore.time"
            page.keyboard.press("Space")
            frame = page.frames[1]
            frame.wait_for_function(f"{clock} > -2")

            # The list opens at the dance that is on, which plays on behind it.
            page.keyboard.press("/")
            expect(search).to_be_focused()
            expect(rows).not_to_have_count(0)
            expect(marked).to_contain_text("Orchard Lane")
            expect(marked).to_have_attribute("aria-selected", "true")
            began = frame.evaluate(clock)
            frame.wait_for_function(f"{clock} > {began} + 1")
            # What is typed is a search, and works nothing in the player.
            page.keyboard.type("eights m9")
            expect(search).to_have_value("eights m9")
            expect(switcher).to_contain_text("No matching dances.")
            page.keyboard.press("ControlOrMeta+a")
            page.keyboard.type("eights")
            expect(marked).to_contain_text("Figure Eights")
            # Escape goes back to the dance, which has the keys again.
            page.keyboard.press("Escape")
            expect(switcher).to_be_hidden()
            expect(heading).to_have_text("Orchard Lane")
            began = frame.evaluate(clock)
            frame.wait_for_function(f"{clock} > {began} + .5")
            page.keyboard.press("Space")
            stopped = frame.evaluate(clock)
            page.wait_for_timeout(300)
            assert frame.evaluate(clock) == stopped
            # The dance that is on is not started again.
            page.keyboard.press("/")
            page.keyboard.press("Enter")
            expect(switcher).to_be_hidden()
            page.wait_for_timeout(300)
            assert frame.evaluate(clock) == stopped

            # Tab goes round the box, and a link that does not work can be put right in it.
            page.route("https://dances.example/**", lambda route: route.fulfill(status=404))
            page.keyboard.press("/")
            for _ in range(3):
                page.keyboard.press("Tab")
            expect(search).to_be_focused()
            for link, why in (
                ("http://dances.example/a.yaml", "HTTPS"),
                ("https://dances.example/a.yaml", "HTTP 404"),
            ):
                search.fill(link)
                page.keyboard.press("Enter")
                expect(switcher.locator("#switcher-said")).to_contain_text(why)
                expect(search).to_have_value(link)
            expect(page.locator("#notice")).to_be_empty()
            page.keyboard.press("Escape")

            # Another takes its place, and Back returns.
            page.keyboard.press("/")
            page.keyboard.type("eights")
            page.keyboard.press("Enter")
            expect(heading).to_have_text("Figure Eights", timeout=90000)
            expect(switcher).to_be_hidden()
            page.go_back()
            expect(heading).to_have_text("Orchard Lane", timeout=90000)
            assert page.url.startswith(address.split("?count")[0])
        finally:
            browser.close()


def test_what_belongs_together_stays_together_at_every_size(built):
    """The music goes with its tune, the keys are even about Play, the tune has a line
    of its own, and the header does not grow as the tunes arrive."""
    from playwright.sync_api import expect, sync_playwright

    boxes = """ids => ids.map(id => {
        const {x, y, width, height} = $(id).getBoundingClientRect();
        return {x: x + width / 2, top: y, bottom: y + height};
    })"""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = editing_page(browser, built, hosted=True)
            root = page.url
            for width, height in ((1600, 900), (1000, 700), (700, 700), (540, 700), (390, 760)):
                page.set_viewport_size({"width": width, "height": height})
                for dance in ("orchard-lane", "facing-fours"):
                    page.goto(root + dance)
                    player = page.frame_locator("#player")
                    expect(player.locator("#tune-name")).to_be_visible(timeout=90000)
                    frame = page.frames[1]
                    details, tune = frame.evaluate(boxes, ["meta", "tune-name"])
                    assert tune["top"] >= details["bottom"] - 6
                    assert tune["x"] == pytest.approx(details["x"], abs=1)
                    header = "document.querySelector('header').offsetHeight"
                    known = frame.evaluate(header)
                    frame.evaluate("$('tune-name').classList.add('awaited')")
                    assert frame.evaluate(header) == known
                if width > 520:
                    # The groups differ, but the keys beside Play and at the ends are as far off.
                    play, *keys = frame.evaluate(
                        boxes, ["play", "previous", "next", "music", "export"]
                    )
                    for before, after in (keys[:2], keys[2:]):
                        assert play["x"] - before["x"] == pytest.approx(
                            after["x"] - play["x"], abs=1
                        )
                else:
                    player.locator("#more").click()
                    music, tune, beat = frame.evaluate(boxes, ["music", "tune", "metronome"])
                    assert music["top"] == tune["top"] == beat["top"]
                    assert music["x"] < tune["x"] < beat["x"]
        finally:
            browser.close()


def test_the_library_says_which_dances_have_a_tune(built):
    from playwright.sync_api import expect, sync_playwright

    catalog = json.loads((built / "site/dances/index.json").read_text())
    catalog["orchard-lane"]["tune"] = "Orchard Air"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = editing_page(browser, built, hosted=True)
            page.route("**/dances/index.json", lambda route: route.fulfill(json=catalog))
            page.reload()
            cards = page.locator("#scores div")
            expect(cards.first).to_be_visible(timeout=20000)
            expect(cards.locator(".played")).to_have_count(len(catalog))
            expect(cards.filter(has_text="Orchard Lane").locator(".played")).to_have_text(
                "Orchard Air"
            )
            expect(cards.filter(has_text="Figure Eights").locator(".played")).to_have_text(
                "No tune"
            )
        finally:
            browser.close()


@pytest.mark.parametrize("hosted", [True, False], ids=["website", "offline app"])
def test_a_listener_chooses_another_tune_and_can_link_to_it(built, hosted):
    from playwright.sync_api import expect, sync_playwright

    def serve(route):
        found = urlsplit(route.request.url).path == "/reel.mid"
        route.fulfill(
            status=200 if found else 404,
            headers={"access-control-allow-origin": "*"},
            body=midi([(k * 96, 96, 60, 0) for k in range(66)]) if found else b"",
        )

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        try:
            page = editing_page(browser, built, hosted)
            page.route("https://tunes.example/**", serve)
            root = page.url.split("?")[0]
            address = root + ("orchard-lane" if hosted else "?score=orchard-lane")
            player = page.frame_locator("#player")
            music, dialog = player.locator("#music"), player.locator("#tunes")
            key, items = player.locator("#tune"), dialog.locator("#tune-list [role=option]")
            search, said = dialog.locator("#tune-search"), dialog.locator("#tune-said")

            def linked():
                return dict(parse_qsl(urlsplit(page.url).query)).get("tune")

            page.goto(address)
            expect(key).to_be_visible(timeout=90000)
            expect(music).to_be_disabled()
            # The dance's own comes first, then those that go with it. The rest are folded away,
            # and come with what is wrong with them.
            key.click()
            expect(items).to_have_text(["Orchard Air32 counts", "Show 1 that don’t match"])
            expect(dialog.locator("h3")).to_have_count(0)
            # Nothing is chosen, so there is nothing to clear.
            expect(dialog.locator("[aria-selected=true]")).to_have_count(0)
            expect(dialog.get_by_role("button", name="Clear")).to_be_hidden()
            # The arrows move one mark, and the typing goes on.
            marked = dialog.locator("#tune-list .at")
            expect(marked).to_have_text("Orchard Air32 counts")
            page.keyboard.press("ArrowDown")
            expect(marked).to_have_text("Show 1 that don’t match")
            page.keyboard.press("Enter")
            expect(items).to_have_text(["Orchard Air32 counts", "The Long Way"])
            expect(dialog.locator("h3")).to_have_text("40 counts, round is 32")
            expect(marked).to_have_text("The Long Way")
            expect(search).to_be_focused()
            dialog.locator("h3").click()
            page.keyboard.type("orch")
            expect(search).to_have_value("orch")
            expect(marked).to_have_text("Orchard Air32 counts")
            # Escape closes the list and nothing more.
            page.keyboard.press("Escape")
            expect(dialog).to_be_hidden()
            expect(player.locator("h1")).to_be_visible()
            key.click()
            expect(search).to_have_value("")
            search.fill("long")
            expect(items).to_have_count(1)
            search.press("Enter")
            expect(dialog).to_be_hidden()
            expect(music).to_have_attribute("data-hint", "Mute The Long Way")
            assert linked() == "the-long-way"
            # The link opens the dance with that tune, and with any other settings it has.
            page.goto(page.url + "&speed=2")
            expect(music).to_have_attribute("data-hint", "Mute The Long Way", timeout=90000)
            expect(player.locator("#speed")).to_have_text("2×")
            assert linked() == "the-long-way"
            # Choosing a tune turns muted music on, and the dance's own leaves the link.
            page.keyboard.press("m")
            expect(music).to_have_attribute("data-on", "false")
            page.keyboard.press("c")
            items.filter(has_text="Orchard Air").click()
            expect(music).to_have_attribute("data-on", "true")
            expect(music).to_have_attribute("data-hint", "Mute Orchard Air")
            # The header names the tune, which opens the list, and clears it in one press.
            named = player.locator("#tune-name")
            expect(named).to_have_text("Orchard Air")
            named.click()
            expect(dialog.locator("[aria-selected=true]")).to_have_text("Orchard Air32 counts")
            page.keyboard.press("Escape")
            # So does the bandstand, with the same list.
            stand = player.locator(".band")
            expect(stand).to_have_attribute("data-hint", key.get_attribute("data-hint"))
            stand.click()
            expect(search).to_be_focused()
            expect(dialog.locator("[aria-selected=true]")).to_have_text("Orchard Air32 counts")
            dialog.get_by_role("button", name="Clear").click()
            expect(dialog.locator("[aria-selected=true]")).to_have_count(0)
            page.keyboard.press("Escape")
            expect(music).to_be_disabled()
            assert linked() is None
            expect(named).to_have_text("Choose a tune")
            named.click()
            items.first.click()
            expect(named).to_have_text("Orchard Air")
            player.locator("#tune-clear").click()
            expect(music).to_be_disabled()
            expect(player.locator("#tune-clear")).to_be_hidden()
            assert linked() is None
            # A tune from elsewhere goes by its address. One that cannot be had says why, and
            # the tune before it stays.
            page.keyboard.press("c")
            for text, why in (
                ("https://tunes.example/none.mid", "This could not be loaded (HTTP 404)."),
                ("http://tunes.example/reel.mid", "Use an address that begins with https://."),
            ):
                search.fill(text)
                search.press("Enter")
                expect(said).to_have_text(why)
                expect(music).to_be_disabled()
            search.fill("https://tunes.example/reel.mid")
            search.press("Enter")
            expect(music).to_have_attribute("data-hint", "Mute reel.mid")
            assert linked() == "https://tunes.example/reel.mid"
            page.reload()
            expect(music).to_have_attribute("data-hint", "Mute reel.mid", timeout=90000)
            # A link to a tune that is not there says so, and the dance opens all the same.
            page.goto(address + ("?" if hosted else "&") + "tune=nothing")
            expect(player.locator("#export-status")).to_have_text(
                "The library has no tune called “nothing”.", timeout=90000
            )
            # A dance being edited has its own tune, which is set in the editor.
            page.goto(address + ("?" if hosted else "&") + "tune=orchard-air")
            expect(music).to_have_attribute("data-hint", "Mute Orchard Air", timeout=90000)
            page.keyboard.press("e")
            expect(page.locator("#editor").get_by_label("Tune", exact=True)).to_have_value(
                "", timeout=90000
            )
            expect(key).to_be_hidden()
            expect(named).to_be_hidden()
            assert linked() is None
        finally:
            browser.close()


def test_tunes_are_in_the_order_of_their_titles_wherever_they_are_chosen(built):
    from playwright.sync_api import expect, sync_playwright

    # Given out of order: those of 32 counts fit the dance, and the others do not.
    counts = {
        "Zigzag": 32,
        "The Long Way": 56,
        "Étude": 32,
        "The Apple": 32,
        "Short Cut": 40,
        "L'Avenue": 32,
        "The Back Way": 56,
        "Mill 10": 32,
        "Mill 9": 32,
        "Waltz": 24,
    }
    files = {title: f"{k}.mid" for k, title in enumerate(counts)}
    library = {
        f"https://tunes.example/{file}": {
            "title": title,
            "file": file,
            "measure": {
                "bar": 3 if title == "Waltz" else 4,
                "beats": counts[title],
                "lead": 0,
                "pace": 120,
                "halves": title != "Waltz",
            },
        }
        for title, file in files.items()
    }
    served = {
        file: midi(
            [(k * 96, 96, 60, 0) for k in range(counts[title])],
            signature=(3, 2) if title == "Waltz" else (4, 2),
        )
        for title, file in files.items()
    }

    def serve(route):
        name = urlsplit(route.request.url).path.rsplit("/", 1)[-1]
        if name == "index.json":
            route.fulfill(json=library)
        else:
            route.fulfill(body=served[name])

    fitting = ["The Apple", "L'Avenue", "Étude", "Mill 9", "Mill 10", "Zigzag"]
    everything = [*fitting, "Short Cut", "The Back Way", "The Long Way", "Waltz"]
    others = "Show 4 that don’t match"
    first_line = "rows => rows.map(row => row.firstChild.textContent)"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = editing_page(browser, built, True)
            page.route("**/tunes/*", serve)
            root = page.url
            page.goto(root + "orchard-lane")
            player = page.frame_locator("#player")
            key, dialog = player.locator("#tune"), player.locator("#tunes")
            items, reasons = dialog.locator("#tune-list [role=option]"), dialog.locator("h3")
            # A tune in three goes against a dance in two, and is the furthest from fitting.
            nearest_first = [
                "40 counts, round is 32",
                "56 counts, round is 32",
                "24 counts in 3, round is 32 in 2",
            ]
            expect(key).to_be_visible(timeout=90000)
            key.click()
            expect(items.last).to_have_text(others)
            assert items.evaluate_all(first_line) == [*fitting, others]
            items.last.click()
            expect(reasons).to_have_text(nearest_first)
            assert items.evaluate_all(first_line) == everything
            # The tune that is playing keeps its place.
            items.filter(has_text="Mill 9").click()
            expect(dialog).to_be_hidden()
            key.click()
            expect(dialog.locator("[aria-selected=true]")).to_contain_text("Mill 9")
            assert items.evaluate_all(first_line) == [*fitting, others]
            # A search goes through them all, and one that is playing is never folded away.
            page.keyboard.type("waltz")
            expect(items).to_have_text(["Waltz"])
            page.keyboard.press("Enter")
            expect(dialog).to_be_hidden()
            key.click()
            expect(dialog.locator("[aria-selected=true]")).to_contain_text("Waltz")
            expect(items.last).to_have_text("Show 3 that don’t match")
            # The editor lists them alike.
            page.goto(root + "orchard-lane?edit=1")
            page.wait_for_function("() => editing?.shown", timeout=90000)
            page.locator("#editor").get_by_label("Tune", exact=True).click()
            options = page.locator(".tune li[role=option]")
            expect(options.last).to_have_text(others)
            expect(options).to_have_count(len(fitting) + 1)
            page.keyboard.press("ArrowUp")
            options.last.click()
            expect(page.locator(".tune li.at")).to_contain_text("Short Cut")
            assert page.locator("#editor").evaluate("e => e.scrollTop") == 0
            expect(page.locator(".tune li.reason")).to_have_text(nearest_first)
            assert (
                options.evaluate_all(
                    "rows => rows.map(row => row.querySelector('span').firstChild.textContent)"
                )
                == everything
            )
        finally:
            browser.close()


@pytest.mark.parametrize("hosted", [True, False], ids=["website", "offline app"])
def test_a_tune_is_chosen_from_the_library_or_by_its_address(built, hosted):
    from playwright.sync_api import expect, sync_playwright

    served = {
        "/reel.mid": midi([(k * 96, 96, 60, 0) for k in range(66)]),
        "/marked.mid": midi(
            [(k * 96, 96, 60, 0) for k in range(44)], markers=[(4 * 96, "Count one")]
        ),
        "/page.mid": b"<!doctype html>",
    }

    def serve(route):
        body = served.get(urlsplit(route.request.url).path)
        route.fulfill(
            status=200 if body else 404,
            headers={"access-control-allow-origin": "*"},
            body=body or b"",
        )

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = editing_page(browser, built, hosted)
            page.route("https://tunes.example/**", serve)
            root = page.url.split("?")[0]
            page.goto(root + ("orchard-lane?edit=1" if hosted else "?score=orchard-lane&edit=1"))
            editor, player = page.locator("#editor"), page.frame_locator("#player")
            page.wait_for_function("() => editing?.shown", timeout=90000)
            tune = editor.get_by_label("Tune", exact=True)
            said = editor.locator(".tune-said")
            expect(tune).to_have_value("")
            expect(editor.get_by_role("button", name="Clear tune")).to_be_hidden()
            # Its open list stays inside the editor, which would slide sideways to show it.
            tune.click()
            assert editor.evaluate("e => [e.scrollWidth - e.clientWidth, e.scrollLeft]") == [0, 0]
            tune.press("Escape")
            # Before it is chosen, each tune says how long it is. Those that do not fit are folded
            # away, and come with a warning.
            tune.click()
            options = editor.locator(".tune li[role=option]")
            expect(options).to_have_text(["Orchard Air32 counts", "Show 1 that don’t match"])
            options.last.click()
            expect(options).to_contain_text(["Orchard Air32 counts", "The Long Way"])
            expect(editor.locator(".tune li.reason")).to_have_text("40 counts, round is 32")
            # One that does not fit can still be chosen, and the warning stays in view.
            options.last.click()
            expect(tune).to_have_value("The Long Way")
            expect(said).to_contain_text("40 counts, round is 32")
            expect(said).to_have_class("tune-said off")
            expect(player.locator("#music")).to_have_attribute("data-hint", "Mute The Long Way")
            # It goes with the length of the dance as that changes.
            editor.locator(".move .length").first.click()
            counts = editor.locator(".move.at").get_by_label("counts", exact=True)
            counts.fill("16")
            counts.press("Tab")
            expect(said).to_have_text("40 counts")
            expect(said).to_have_class("tune-said")
            # Its bars must go with the dance's too.
            editor.locator(".settings summary").click()
            choose(editor.get_by_label("Counts per bar", exact=True), "3")
            expect(said).to_contain_text("40 counts in 4, dance is in 3")
            expect(said).to_have_class("tune-said off")
            editor.get_by_role("button", name="Reset Counts per bar to 2").click()
            expect(said).to_have_text("40 counts")
            # What a control does shows in the page's own type, after a moment, and not over a press.
            expect(page.locator("#editor [title]")).to_have_count(0)
            shown = page.locator(".control-hint")
            save = editor.get_by_role("button", name="Save file")
            save.hover()
            expect(shown).to_be_visible()
            page.mouse.move(600, 500)
            expect(shown).to_be_hidden()

            # An address is checked before it is taken, and a bad one leaves the tune as it was.
            for wrong, why in (
                ("http://tunes.example/reel.mid", "begins with https"),
                ("https://tunes.example/none.mid", "HTTP 404"),
                ("https://tunes.example/page.mid", "not a MIDI file"),
            ):
                tune.fill(wrong)
                expect(editor.locator(".tune li.reason")).to_contain_text(why)
                tune.press("Enter")
                expect(said).to_contain_text(why)
                assert page.evaluate("() => editing.document.tune").endswith("the-long-way.mid")
            tune.fill("https://tunes.example/reel.mid")
            expect(editor.locator(".tune li.reason")).to_contain_text("68 counts, round is 40")
            tune.press("Tab")
            expect(said).to_contain_text("68 counts")
            # A tune from elsewhere can have its lead-in given beside it.
            beats = editor.get_by_label("Lead-in beats", exact=True)
            beats.fill("2")
            beats.press("Tab")
            expect(said).to_contain_text("64 counts")
            expect(player.locator("#music")).to_have_attribute("data-hint", "Mute reel.mid")
            with page.expect_download() as download:
                editor.get_by_role("button", name="Save file").click()
            saved = parse_yaml(Path(download.value.path()).read_text(), "saved")
            assert (saved["tune"], saved["lead-in"]) == ("https://tunes.example/reel.mid", 2)
            # One that marks count one brings its own.
            tune.fill("https://tunes.example/marked.mid")
            tune.press("Enter")
            expect(said).to_have_text("40 counts")
            expect(beats).to_have_value("4")
            assert page.evaluate("() => 'lead-in' in editing.document") is False
            page.wait_for_function("() => frame.contentWindow.dancescore?.first === -4")
            editor.get_by_role("button", name="Clear tune").click()
            expect(tune).to_have_value("")
            expect(beats).to_have_count(0)
            assert (
                page.evaluate("() => 'tune' in editing.document || 'lead-in' in editing.document")
                is False
            )
        finally:
            browser.close()


def test_a_dance_is_edited_from_the_keyboard(built):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = editing_page(browser, built, hosted=False)
            page.goto(page.url + "?score=orchard-lane")
            player, editor = page.frame_locator("#player"), page.locator("#editor")
            press = page.keyboard.press
            expect(player.locator("h1")).to_have_text("Orchard Lane", timeout=20000)
            expect(page.locator("#loading")).to_be_hidden()
            press("e")
            moves = editor.locator(".move")
            expect(moves).to_have_count(4, timeout=90000)
            page.wait_for_function("() => editing.shown")

            def on(k):
                expect(moves.nth(k).locator(".grip")).to_be_focused()

            def names():
                return [
                    field.input_value() for field in moves.get_by_label("Move", exact=True).all()
                ]

            # The arrows go along the lines, headings too, and leave the dance where it is.
            def count():
                return page.evaluate("() => frame.contentWindow.dancescore.time")

            began = count()
            on(0)
            press("ArrowDown")
            on(1)
            press("ArrowDown")
            expect(editor.locator(".section>header .grip").nth(1)).to_be_focused()
            press("ArrowDown")
            on(2)
            for key in ["ArrowRight", "ArrowLeft", "ArrowRight", "Home"]:
                press(key)
            on(2)
            assert count() == began
            assert page.evaluate("() => editing.at") is None
            # While the dance plays, the move being danced is marked in the list, which is
            # otherwise left as it was.
            danced = editor.locator(".move.danced")
            expect(danced).to_have_count(0)
            press_play = "() => frame.contentDocument.getElementById('play').click()"
            page.evaluate(press_play)
            expect(moves.first).to_have_class("move danced")
            expect(danced).to_have_count(1)
            on(2)
            assert page.evaluate("() => editing.at") is None
            page.evaluate("() => frame.contentWindow.dancescore.seek(9)")
            expect(
                moves.nth(page.evaluate("() => frame.contentWindow.dancescore.move"))
            ).to_have_class("move danced")
            page.evaluate(press_play)
            expect(danced).to_have_count(0)
            page.evaluate("began => frame.contentWindow.dancescore.seek(began)", began)
            # E gives the arrows to the dance, which leaves the list where it is, and back.
            press("e")
            expect(moves.nth(2).locator(".grip")).not_to_be_focused()
            press("ArrowRight")
            press("ArrowRight")
            assert count() == began + 2
            press("ArrowDown")
            assert count() > began + 2
            expect(editor.locator(".move.at")).to_have_count(0)
            press("e")
            on(0)
            # A press on a line gives them to the list too.
            player.locator("#meta").click()
            moves.nth(2).locator(".length").click()
            on(2)
            opened = count()
            press("ArrowUp")
            press("ArrowDown")
            on(2)
            assert count() == opened
            press("Escape")
            # The player's letters work from either side.
            press("k")
            expect(player.get_by_role("button", name="Pause")).to_be_visible()
            press("k")
            # Enter opens a move at its name, and Escape closes the list and then the move.
            press("Enter")
            expect(moves.nth(2).get_by_role("listbox")).to_be_visible()
            press("Escape")
            press("Escape")
            on(2)
            expect(editor.locator(".move.at")).to_have_count(0)

            # A move is added below, chosen by typing, moved, removed, and all of it undone.
            before = names()
            press("a")
            expect(moves).to_have_count(5)
            page.keyboard.type("partner set")
            press("Enter")
            on(3)
            assert names() == [*before[:3], "partner set", *before[3:]]
            press("Alt+ArrowUp")
            on(2)
            added = names()
            assert added == [*before[:2], "partner set", *before[2:]]
            press("Delete")
            on(2)
            assert names() == before
            press("ControlOrMeta+z")
            assert names() == added
            press("ControlOrMeta+Shift+z")
            assert names() == before
            # Both have a button, which works while there is something to go to.
            back, again = editor.locator("#undo"), editor.locator("#redo")
            expect(again).to_be_disabled()
            back.click()
            assert names() == added
            again.click()
            assert names() == before
            for _ in range(4):
                press("ControlOrMeta+z")
            assert names() == before
            expect(back).to_be_disabled()

            # Removing a move leaves another one open.
            moves.nth(2).locator(".length").click()
            moves.nth(0).locator(".grip").focus()
            press("Delete")
            expect(moves.nth(1)).to_have_class("move at")
            press("ControlOrMeta+z")
            assert names() == before

            # The focus is never lost: not by Tab from an open list, a press on a grip, or an
            # undo that takes away the line it was on.
            lost = "() => document.activeElement === document.body"
            moves.nth(1).locator(".chooser input").first.focus()
            press("Tab")
            assert page.evaluate(lost) is False
            press("Escape")
            moves.nth(3).locator(".grip").click()
            on(3)
            press("a")
            press("Escape")
            press("Escape")
            press("ControlOrMeta+z")
            assert names() == before
            assert page.evaluate(lost) is False
            # Undoing what was typed stops at the field. The next undo is the dance's.
            press("Escape")
            moves.nth(0).locator(".grip").focus()
            press("Delete")
            moves.nth(0).locator(".chooser input").first.focus()
            page.keyboard.type("zzz")
            for _ in range(4):
                press("ControlOrMeta+z")
            assert names() == before
            assert editor.locator(".chooser ul:not([hidden])").count() <= 1
            press("Escape")

            # What is still being typed is saved with the rest.
            editor.get_by_label("Title", exact=True).fill("Orchard Row")
            with page.expect_download() as download:
                press("ControlOrMeta+s")
            assert download.value.suggested_filename == "orchard-row.dance.yaml"
            # The player lists the editor's keys with its own, and E goes back to the list.
            moves.nth(1).locator(".grip").focus()
            press("?")
            expect(player.locator("#keys")).to_contain_text("Remove a move or a section")
            press("Escape")
            expect(player.locator("#keys")).to_be_hidden()
            press("e")
            on(0)
        finally:
            browser.close()


def test_a_setting_offers_only_what_the_dance_can_take(built):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = editing_page(browser, built, hosted=False)
            page.goto(page.url + "?score=promenade-mixer&edit=1")
            editor = page.locator("#editor")
            moves = editor.locator(".move")
            expect(moves).to_have_count(6, timeout=90000)
            page.wait_for_function("() => editing.shown")
            # One that leaves the round unfinished can be chosen, and the list says so first.
            moves.last.get_by_label("Move", exact=True).focus()
            option = moves.last.get_by_role("option", name="balance", exact=True)
            expect(option).to_have_class("warned", timeout=20000)
            page.keyboard.press("Escape")
            # A formation says which of the moves it does not have.
            editor.locator(".settings summary").click()
            formation = editor.locator("[data-key=formation]")
            formation.get_by_role("combobox").click()
            expect(formation.locator("li.reason").first).to_contain_text("Without")
            page.keyboard.press("Escape")
            # No fewer couples can be chosen than the moves need.
            page.evaluate(
                """() => {
                    editing.document.formation = 'circle';
                    editing.document.sections = [{label: 'A', sequence: ['chain-and-turn']}];
                    changed({rebuild: true});
                }"""
            )
            couples = editor.locator("[data-key=couples] input")
            couples.fill("2")
            couples.press("Tab")
            expect(couples).to_have_value("3")
        finally:
            browser.close()


def test_the_player_does_not_pass_off_the_dance_before_a_refused_change(built):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = editing_page(browser, built, hosted=False)
            page.goto(page.url + "?score=promenade-mixer&edit=1")
            player, moves = page.frame_locator("#player"), page.locator("#editor .move")
            expect(moves).to_have_count(6, timeout=90000)
            page.wait_for_function("() => editing.shown")
            danced, play = page.locator("#editor .move.danced"), player.locator("#play")
            play.click()
            expect(danced).to_have_count(1)
            # The men are never inside for the turn that needs them there.
            moves.nth(3).locator(".grip").focus()
            page.keyboard.press("Delete")
            expect(danced).to_have_count(0)
            expect(page.locator("#editor .move.wrong")).to_have_count(1, timeout=20000)
            expect(player.locator("#outdated")).to_be_visible()
            expect(play).to_have_attribute("aria-label", "Play")
            page.keyboard.press("Space")
            expect(play).to_have_attribute("aria-label", "Play")
            expect(danced).to_have_count(0)
            # Put right, it is there to play again.
            page.keyboard.press("ControlOrMeta+z")
            page.wait_for_function("() => editing.shown", timeout=20000)
            expect(player.locator("#outdated")).to_be_hidden()
            play.click()
            expect(danced).to_have_count(1)
        finally:
            browser.close()


@pytest.mark.parametrize("hosted", [True, False], ids=["website", "offline app"])
def test_a_link_opens_the_editor_on_a_copy_of_its_dance(built, hosted):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = editing_page(browser, built, hosted)
            address = page.url.split("?")[0] + (
                "orchard-lane?edit=1&speed=0.5"
                if hosted
                else "?score=orchard-lane&edit=1&speed=0.5"
            )
            page.goto(address)
            editor = page.locator("#editor")
            expect(editor.locator(".move")).to_have_count(4, timeout=90000)
            expect(editor.get_by_label("Title", exact=True)).to_have_value("Orchard Lane")
            page.wait_for_function("() => editing.shown")
            assert dict(parse_qsl(urlsplit(page.url).query))["edit"] == "1"
            assert dict(parse_qsl(urlsplit(page.url).query))["speed"] == "0.5"
            # Closed, the address is the dance's own again, and the button brings the editor back.
            editor.get_by_role("button", name="Close").click()
            expect(editor).to_be_hidden()
            assert "edit" not in dict(parse_qsl(urlsplit(page.url).query))
            page.frame_locator("#player").get_by_role("button", name="Edit a copy").click()
            expect(editor.locator(".move")).to_have_count(4)
            assert dict(parse_qsl(urlsplit(page.url).query))["edit"] == "1"
        finally:
            browser.close()


@pytest.mark.parametrize("hosted", [True, False], ids=["website", "offline app"])
def test_a_library_dance_is_edited_as_a_copy(built, hosted):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = editing_page(browser, built, hosted)
            # The search works once the library has its list.
            expect(page.locator("#scores div").first).to_be_visible(timeout=20000)
            page.keyboard.type("orchard")
            page.keyboard.press("Enter")
            player = page.frame_locator("#player")
            expect(player.locator("h1")).to_have_text("Orchard Lane", timeout=20000)
            player.get_by_role("button", name="Edit a copy").click()
            editor = page.locator("#editor")
            # The editor's place says at once that it is on its way.
            expect(editor.get_by_text("Opening the editor…")).to_be_visible()
            expect(editor.locator(".emblem")).to_be_visible()
            expect(editor.locator(".move")).to_have_count(4, timeout=90000)
            expect(editor.get_by_label("Title", exact=True)).to_have_value("Orchard Lane")
            expect(editor.locator(".settings summary")).to_contain_text("6 couples")
            # Working on a move shows it in the player.
            editor.locator(".move").nth(2).get_by_label("Move", exact=True).focus()
            expect(player.locator("#figure")).to_contain_text("changes", ignore_case=True)
            editor.locator(".settings summary").click()
            editor.get_by_label("Couples", exact=True).fill("8")
            editor.get_by_label("Couples", exact=True).press("Tab")
            expect(player.locator("#meta")).to_contain_text("8 couples")
            with page.expect_download() as download:
                editor.get_by_role("button", name="Save file").click()
            saved = Path(download.value.path()).read_text()
            # The copy keeps what the original said and takes the change.
            original = parse_yaml((DANCES / "orchard-lane.dance.yaml").read_text(), "original")
            assert parse_yaml(saved, "saved") == {**original, "couples": 8}
            expect(editor.locator("#kept")).to_have_text("Saved as orchard-lane.dance.yaml")
            # In another formation, each move it does not have says so on the move itself.
            choose(editor.get_by_label("Formation", exact=True), "circle")
            strange = editor.locator(".move>.problem")
            expect(strange.first).to_contain_text("Not danced in circle")
            choose(editor.get_by_label("Formation", exact=True), "duple minor improper")
            # Closing without saving goes back to what was saved, or to the dance that was copied.
            editor.get_by_label("Title", exact=True).fill("Something else")
            editor.get_by_label("Title", exact=True).press("Tab")
            expect(player.locator("h1")).to_have_text("Something else")
            expect(editor.locator("#kept")).to_have_text("Not saved yet")
            editor.get_by_role("button", name="Close").click()
            page.get_by_role("button", name="Don’t save").click()
            expect(editor).to_be_hidden()
            expect(player.locator("h1")).to_have_text("Orchard Lane")
            expect(player.locator("#meta")).to_contain_text("8 couples")

            # A press on the player's timeline opens the move danced there in the list.
            player.get_by_role("button", name="Edit a copy").click()
            expect(editor.locator("#kept")).to_have_text("Original unchanged")
            expect(page.locator("#loading")).to_be_hidden()
            page.wait_for_function("() => editing.shown")
            expect(player.locator("#strip")).to_be_visible()
            strip = player.locator("#strip").bounding_box()
            page.mouse.click(strip["x"] + strip["width"] - 6, strip["y"] + strip["height"] / 2)
            expect(editor.locator(".move").last).to_have_class("move at")
            expect(editor.locator(".move").last).to_be_in_viewport()
            page.mouse.click(strip["x"] + 6, strip["y"] + strip["height"] / 2)
            expect(editor.locator(".move").first).to_have_class("move at")
            expect(editor.locator(".move.at")).to_have_count(1)
            editor.get_by_role("button", name="Close").click()

            # On a phone the list and the dance take turns on the screen.
            page.set_viewport_size({"width": 390, "height": 844})
            player.get_by_role("button", name="Edit a copy").click()
            expect(editor.locator("#kept")).to_have_text("Original unchanged")
            expect(page.locator("#player")).to_be_hidden()
            editor.get_by_role("button", name="Preview").click()
            expect(player.locator("#play")).to_be_visible()
            expect(editor.locator(".move").first).to_be_hidden()
            editor.get_by_role("button", name="Moves", exact=True).click()
            expect(editor.locator(".move").first).to_be_visible()
        finally:
            browser.close()


def test_a_press_that_closes_a_list_still_does_what_it_was_for(built):
    """An open list at the foot of the editor makes it longer, and closing it slides the rest."""
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = editing_page(browser, built, False)
            page.set_viewport_size({"width": 820, "height": 700})
            page.get_by_role("button", name="New dance").click()
            editor = page.locator("#editor")
            moves = editor.locator(".move")
            expect(moves).to_have_count(2, timeout=90000)
            for count in (3, 4):
                page.keyboard.press("Escape")
                editor.get_by_role("button", name="Add move").click()
                expect(moves).to_have_count(count)
                expect(moves.nth(count - 1).locator("li[role=option]").first).to_be_visible()
                assert editor.evaluate("editor => editor.scrollWidth <= editor.clientWidth")
            about = editor.locator("details.about")
            about.locator("summary").scroll_into_view_if_needed()
            place = about.locator("summary").bounding_box()
            page.mouse.click(place["x"] + 40, place["y"] + 8)
            expect(about).to_have_attribute("open", "")
            expect(editor.locator(".chooser ul:visible")).to_have_count(0)
        finally:
            browser.close()


ENDLESS = """format: dancescore-library/0.1
id: endless/1
movements:
  spin:
    let:
      twice(n): 0 if n == 0 else twice(n - 1) + twice(n - 1)
    dancers:
      - who: all
        at: home + (twice(60), 0)
        facing: 0
figures:
  spin:
    motion: spin
    formations:
      - circle
    defaults:
      counts: 4
    description: Never ends.
    call: Spin
    teaching: Spin.
"""


def test_a_library_that_never_finishes_is_stopped_and_the_next_dance_opens(built, tmp_path):
    from playwright.sync_api import expect, sync_playwright

    (tmp_path / "endless.figures.yaml").write_text(ENDLESS)
    (tmp_path / "endless.dance.yaml").write_text(
        "format: dancescore/0.1\ntitle: Endless\nformation: circle\n"
        "libraries:\n  - endless.figures.yaml\nsequence:\n  - spin\n"
    )
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.goto((built / "DanceScore.html").as_uri())
            page.evaluate("""() => {
                // Minutes pass in moments, once the compiler is at work.
                const wait=setTimeout;
                window.setTimeout=(act,time,...rest)=>wait(act,time>=60000?1500:time,...rest);
            }""")
            page.set_input_files("#files", sorted(tmp_path.glob("endless.*.yaml")))
            expect(page.locator("#notice")).to_contain_text("Stopped after", timeout=30000)
            page.set_input_files("#files", DANCES / "practice.dance.yaml")
            player = page.frame_locator("#player")
            expect(player.locator("#cue")).to_have_text("Circle left", timeout=30000)
        finally:
            browser.close()


@pytest.mark.parametrize("hosted", [True, False], ids=["website", "offline app"])
def test_changes_are_asked_about_in_the_app_before_they_are_left(built, hosted):
    from playwright.sync_api import expect, sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = editing_page(browser, built, hosted)
            asked_by_browser = []
            page.on("dialog", lambda dialog: (asked_by_browser.append(dialog), dialog.accept()))
            editor, player = page.locator("#editor"), page.frame_locator("#player")
            ask, title = page.locator("#leave"), editor.get_by_label("Title", exact=True)

            def edit_a_copy(change=None):
                page.locator("#scores a", has_text="Orchard Lane").first.click()
                player.get_by_role("button", name="Edit a copy").click(timeout=20000)
                expect(editor.locator(".move")).to_have_count(4, timeout=90000)
                if change:
                    title.fill(change)
                    title.press("Tab")
                    expect(player.locator("h1")).to_have_text(change)

            def answer(name):
                expect(ask).to_be_visible()
                ask.get_by_role("button", name=name).click()
                expect(ask).to_be_hidden()

            # Each way out asks, and goes nowhere if told to keep editing.
            edit_a_copy("Mine")
            ways = [
                lambda: editor.get_by_role("button", name="Close").click(),
                lambda: to_library(page),
                lambda: to_another(page),
                lambda: page.go_back(),
                lambda: page.go_back(),
                lambda: page.set_input_files("#files", DANCES / "practice.dance.yaml"),
            ]
            for leave in ways:
                leave()
                expect(ask.locator("h2")).to_have_text("Save your changes to Mine?")
                answer("Keep editing")
                expect(title).to_have_value("Mine")
            # Escape is no way to lose anything, and is not the editor's while it asks.
            to_library(page)
            expect(ask).to_be_visible()
            page.keyboard.press("Escape")
            expect(ask).to_be_hidden()
            expect(title).to_have_value("Mine")

            # Back goes where it would have gone.
            page.go_back()
            answer("Don’t save")
            expect(page.locator("#library")).to_be_visible()
            expect(editor).to_be_hidden()

            # Saving first leaves with the changes in a file.
            edit_a_copy("Kept")
            to_library(page)
            with page.expect_download() as download:
                answer("Save file")
            assert "Kept" in Path(download.value.path()).read_text()
            expect(page.locator("#library")).to_be_visible()

            # With nothing to lose, or once it is saved, one step back is enough and nothing asks.
            edit_a_copy()
            page.go_back()
            expect(page.locator("#library")).to_be_visible()
            edit_a_copy("Again")
            with page.expect_download():
                editor.get_by_role("button", name="Save file").click()
            expect(editor.locator("#kept")).to_contain_text("Saved as")
            page.go_back()
            expect(page.locator("#library")).to_be_visible()

            # A new dance goes back to the library it was begun from.
            page.get_by_role("button", name="New dance").click()
            expect(player.locator("h1")).to_have_text("New dance", timeout=90000)
            expect(page.locator("#loading")).to_be_hidden()
            title.fill("Fresh")
            title.press("Tab")
            page.go_back()
            answer("Don’t save")
            expect(page.locator("#library")).to_be_visible()
            expect(editor).to_be_hidden()
            assert not asked_by_browser
        finally:
            browser.close()
