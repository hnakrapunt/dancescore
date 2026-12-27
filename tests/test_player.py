"""Run with DANCESCORE_BROWSER_TESTS=1 after playwright install chromium."""

import os
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import pytest

from dancescore.compiler import compile_file
from dancescore.outputs import write_artifacts

pytestmark = pytest.mark.skipif(
    not os.getenv("DANCESCORE_BROWSER_TESTS"), reason="opt-in headless browser check"
)
ROOT = Path(__file__).resolve().parents[1]


def choose_menu(container, trigger, option):
    container.get_by_role("button", name=trigger, exact=True).click()
    container.get_by_role("menuitemradio", name=option, exact=True).click()


def test_live_player(tmp_path):
    from threading import Thread

    from playwright.sync_api import expect, sync_playwright

    from dancescore.live import server

    dance = tmp_path / "preview.dance.yaml"
    library = tmp_path / "local.figures.yaml"
    source = (ROOT / "examples/custom.dance.yaml").read_text()
    figures = (ROOT / "examples/local.figures.yaml").read_text()
    dance.write_text(source)
    library.write_text(figures)
    with server(dance) as http, sync_playwright() as playwright:
        thread = Thread(target=http.serve_forever, daemon=True)
        thread.start()
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(f"http://127.0.0.1:{http.server_port}/")
            player = page.frame_locator("#player")
            expect(player.locator("h1")).to_have_text("Library Example")
            expect(page.locator("#loading-name")).to_have_text("Library Example")
            library.write_text(figures.replace("circle-left", "missing-step"))
            expect(page.locator("#notice")).to_contain_text("missing-step")
            expect(player.locator("h1")).to_have_text("Library Example")
            library.write_text(figures)
            dance.write_text(source.replace("Library Example", "Repaired"))
            expect(player.locator("h1")).to_have_text("Repaired")
            page.set_input_files("#files", str(dance))
            expect(page.locator("#notice")).to_contain_text("Select local.figures.yaml")
            page.set_input_files("#files", [dance, library])
            expect(page.locator("#name")).to_have_text(dance.name)
            expect(page.locator("#notice")).to_be_empty()
            page.set_input_files("#files", ROOT / "examples/practice.dance.yaml")
            expect(player.locator("h1")).to_have_text("Back Where We Started")
            player.locator("#play").click()
            expect(player.locator("#play")).to_have_accessible_name("Pause")
            player.locator("#resume").click()
            expect(player.locator("h1")).to_have_text("Repaired")
            assert set(tmp_path.iterdir()) == {dance, library}
        finally:
            browser.close()
            http.shutdown()
            thread.join()


def test_picker_without_watched_dance():
    from threading import Thread

    from playwright.sync_api import expect, sync_playwright

    from dancescore.live import server

    with server() as http, sync_playwright() as playwright:
        thread = Thread(target=http.serve_forever, daemon=True)
        thread.start()
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 320, "height": 568})
            page.goto(f"http://127.0.0.1:{http.server_port}/", wait_until="networkidle")
            expect(page.locator("#welcome")).to_be_visible()
            for text, message in [(b"sequence: [", "bad.yaml"), (b"$ref: file:///x", "$ref")]:
                page.set_input_files(
                    "#files", {"name": "bad.yaml", "mimeType": "application/yaml", "buffer": text}
                )
                expect(page.locator("#notice")).to_contain_text(message)
            page.set_input_files("#files", ROOT / "examples/practice.dance.yaml")
            expect(page.frame_locator("#player").locator("#play")).to_be_visible()
            expect(page.frame_locator("#player").locator("#resume")).to_be_hidden()
            for frame in page.frames:
                assert frame.evaluate("""document.documentElement.scrollHeight <= innerHeight &&
                    document.documentElement.scrollWidth <= innerWidth""")
        finally:
            browser.close()
            http.shutdown()
            thread.join()


def test_offline_app():
    from playwright.sync_api import expect, sync_playwright

    app = ROOT / "build/DanceScore.html"
    if not app.exists():
        pytest.skip("Build the offline app with python tools/build_app.py")
    examples = ROOT / "examples"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(offline=True)
            requests = []
            page.on("request", lambda req: requests.append(req.url))
            page.goto(app.as_uri())
            player = page.frame_locator("#player")
            page.set_input_files("#files", examples / "practice.dance.yaml")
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
            # Align the loading title with the player heading before the reveal ends.
            page.wait_for_function(
                """() => {
                if(!document.querySelector('#loading.revealing'))return false;
                const frame=document.getElementById('player');
                const offset=frame.getBoundingClientRect();
                const title=document.querySelector('#loading-name').getBoundingClientRect();
                const heading=frame.contentDocument.querySelector('h1').getBoundingClientRect();
                return Math.abs(title.top+title.height/2-offset.top-heading.top-heading.height/2)<1;
            }""",
                timeout=15000,
            )
            expect(player.locator("#cue")).to_have_text("Circle left", timeout=15000)
            expect(player.locator("#loop")).to_have_attribute("aria-pressed", "true")
            expect(page.locator("#loading")).to_be_hidden()
            assert player.locator("h1").evaluate("""async el => {
                const fonts=el.ownerDocument.fonts;
                await fonts.ready;
                const loaded=[...fonts].filter(face=>face.status==='loaded');
                return ['Alegreya','Atkinson Hyperlegible Next'].every(
                    family=>loaded.some(face=>face.family.includes(family))
                );
            }""")
            expect(page.locator("header")).to_be_hidden()
            expect(player.locator("#open")).to_have_attribute(
                "title", "Open YAML · practice.dance.yaml"
            )
            expect(player.locator("#play .play")).to_be_visible()
            expect(player.locator("#beat")).to_be_hidden()
            expect(page).to_have_url(re.compile(r"\?dance=practice\.dance\.yaml&"))
            player.locator("#play").click()
            expect(player.locator("#play")).to_have_accessible_name("Pause")
            page.set_input_files("#files", examples / "custom.dance.yaml")
            expect(page.locator("#notice")).to_contain_text("Select local.figures.yaml")
            expect(player.locator("h1")).to_have_text("Back Where We Started")
            expect(page).to_have_url(re.compile(r"\?dance=practice\.dance\.yaml&"))
            page.set_input_files(
                "#files", [examples / "custom.dance.yaml", examples / "local.figures.yaml"]
            )
            expect(player.locator("h1")).to_have_text("Library Example")
            page.evaluate("window.showOpenFilePicker = undefined")
            with page.expect_file_chooser(timeout=3000):
                player.locator("#open").click()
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


def test_offline_bookmark_reads_updated_file(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    app = ROOT / "build/DanceScore.html"
    if not app.exists():
        pytest.skip("Build the offline app with python tools/build_app.py")
    dance = tmp_path / "Left & Right.dance.yaml"
    source = (ROOT / "examples/practice.dance.yaml").read_text()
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

    result = compile_file(ROOT / "examples/a-change-of-neighbors.dance.yaml")
    write_artifacts(result, tmp_path)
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
            expect(play.locator("#beat")).to_be_hidden()
            assert play.evaluate("""el => {
                const style=getComputedStyle(el);
                return style.webkitTapHighlightColor === 'rgba(0, 0, 0, 0)'
                    && style.userSelect === 'none' && style.borderRadius === '50%';
            }""")
            page.locator("#previous").focus()
            page.keyboard.press("Tab")
            assert play.evaluate(
                "el => el.matches(':focus-visible') && getComputedStyle(el).outlineStyle === 'solid'"
            )
            page.evaluate("dancescore.seek(1)")
            expect(icon).to_be_visible()
            expect(play.locator("#beat")).to_be_hidden()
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

            assert cue_at(-1.75) == "2"
            expect(icon).to_be_hidden()
            expect(badge).to_be_visible()
            cue_at(6)
            assert opacity(badge) == 1
            cue_at(-1.75)
            assert (
                page.locator("#play").evaluate(
                    "el => Number(el.style.getPropertyValue('--approach'))"
                )
                == 1
            )
            cue_at(-1.05)
            assert opacity(digit) == 1
            cue_at(0.8)
            assert opacity(card) == 1
            assert page.locator("#play").get_attribute("data-phase") == "go"
            page.emulate_media(reduced_motion="no-preference")
            page.evaluate(
                "new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))"
            )
            assert cue_at(-1.75) == "2"
            assert card.get_attribute("data-phase") == "ready"
            assert (
                0
                < page.locator("#play").evaluate(
                    "el => Number(el.style.getPropertyValue('--approach'))"
                )
                < 1
            )
            assert page.locator("#beat").inner_text() == "2"
            cue_at(-1.05)
            assert 0 < opacity(digit) < 1
            cue_at(-0.95)
            assert digit.inner_text() == "1"
            assert 0 < opacity(digit) < 1
            assert cue_at(-0.25) == "1"
            assert card.get_attribute("data-phase") == "set"
            assert page.locator("#beat").inner_text() == "1"
            title = page.locator("#figure")
            prompt = page.locator("#cue")
            assert cue_at(0) == "GO"
            assert opacity(title) == 1
            assert page.locator("#play").get_attribute("data-phase") == "go"
            assert page.locator("#cue-label").inner_text().lower() == "next move"
            assert prompt.inner_text() == "Circle right"
            cue_at(0.8)
            assert opacity(prompt) == 1
            assert prompt.inner_text() == "Circle right"
            cue_at(1)
            assert page.locator("#zoom").count() == 0
            assert card.get_attribute("data-phase") is None
            assert cue_at(13) == "3"
            assert card.get_attribute("data-phase") == "lead"
            assert opacity(badge) == 0
            cue_at(13.16)
            assert opacity(badge) == pytest.approx(0.5)
            cue_at(13.4)
            assert opacity(badge) == 1
            assert prompt.inner_text() == "Partner back to back"
            expect(page.locator("#spoken-call")).to_be_hidden()
            assert cue_at(-2) == "2"
            play.click()
            expect(play).to_have_accessible_name("Pause")
            expect(badge).to_be_visible()
            expect(icon).to_be_hidden()
            expect(page.locator("#teaching")).to_be_hidden()
            page.wait_for_timeout(150)
            assert page.evaluate("window.dancescore.time") > -2
            assert "play" not in dict(parse_qsl(urlsplit(page.url).query))
            play.click()
            expect(play).to_have_accessible_name("Play")
            expect(play.locator(".play")).to_be_visible()
            expect(badge).to_be_hidden()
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
            assert page.locator("#cue").inner_text() == "Partner back to back"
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
            assert opacity(badge) == 1
            assert page.locator("#cue-label").inner_text().lower() == "next move"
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
            assert page.locator("#figure").inner_text() == "Three changes"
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
            assert page.locator("#preview").inner_text() == "B1 · Three changes · 12 counts"
            expect(page.locator("#scrub")).to_have_attribute(
                "aria-valuetext", re.compile("^Three changes, count 33 of 64, move count 1 of 12")
            )
            page.evaluate("dancescore.seek(96)")
            page.mouse.move(x, y)
            expect(page.locator("#preview")).to_have_text(
                "Round 2 · B1 · Three changes · 12 counts"
            )
            expect(page.locator("#scrub")).to_have_attribute(
                "aria-valuetext",
                re.compile("^Round 2, Three changes, count 33 of 64, move count 1 of 12"),
            )
            page.evaluate("dancescore.seek(32)")
            page.mouse.move(x, y)
            assert page.locator("#before").inner_text() == "Partner two hand turn"
            assert page.locator("#after").inner_text() == "Partner set"
            assert "preview" in parts.nth(4).get_attribute("class")
            assert page.evaluate("dancescore.time") == 32
            expect(page.locator("#position")).to_be_hidden()
            page.mouse.down()
            assert page.evaluate("dancescore.time") == 38
            expect(page.locator("#position")).to_be_visible()
            expect(page.locator("#position")).to_have_text("39 / 64")
            expect(page.locator("#preview")).to_have_text("B1 · Three changes")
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
            page.get_by_role("button", name="Playback speed").press("ArrowDown")
            expect(speed_menu.get_by_role("menuitemradio", name="1×")).to_be_focused()
            page.keyboard.press("ArrowLeft")
            expect(speed_menu.get_by_role("menuitemradio", name="¾×")).to_be_focused()
            page.keyboard.press("Enter")
            expect(page.get_by_role("button", name="Playback speed")).to_have_text("¾×")
            choose_menu(page, "Playback speed", "1×")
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
                    const {top, left, width, height}=document.querySelector(selector).getBoundingClientRect();
                    return [top,left,width,height];
                })""")
                side_by_side = width > height and height <= 400
                if not side_by_side:
                    assert floor[1] + floor[2] / 2 == pytest.approx(width / 2, abs=1)
                play = page.locator("#play").bounding_box()
                play_center = play["x"] + play["width"] / 2
                assert play_center == pytest.approx(width / 2, abs=1)
                if (width <= 760 and height >= width) or (height <= 540 and width > height):
                    expect(page.locator("#previous")).to_be_hidden()
                    expect(page.locator("#next")).to_be_hidden()
                else:
                    previous = page.locator("#previous").bounding_box()
                    next_move = page.locator("#next").bounding_box()
                    assert play_center - (previous["x"] + previous["width"] / 2) == pytest.approx(
                        next_move["x"] + next_move["width"] / 2 - play_center, abs=1
                    )
                if height >= width and width <= 960:
                    page.evaluate("dancescore.seek(-1)")
                    expect(page.locator("#figure")).to_be_hidden()
                    for selector in ("#cue", "#play svg"):
                        box = page.locator(selector).bounding_box()
                        assert box["x"] + box["width"] / 2 == pytest.approx(width / 2, abs=1)
                    assert page.locator("#beat").is_hidden()
                    assert page.locator("#play .play").is_visible()
                if side_by_side:
                    assert min(movement[1], cue[1]) >= floor[1] + floor[2] - 1
                    assert cue[0] >= movement[0] + movement[3]
                elif width <= 960 or height <= 540:
                    assert min(cue[0], movement[0]) >= floor[0] + floor[3] - 1
                if 400 < height <= 540 and width > height:
                    assert cue[1] >= movement[1] + movement[2]
                    assert cue[0] == movement[0]
                elif not side_by_side:
                    assert cue[1] == movement[1]
                    assert cue[0] >= movement[0] + movement[3] - 1
                page.evaluate("dancescore.seek(5)")
                expect(page.locator("#teaching")).to_be_visible()
                assert page.locator("#teaching").bounding_box()["height"] > 8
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
            write_artifacts(compile_file(ROOT / "examples/hole-in-the-wall.dance.yaml"), tmp_path)
            page.reload()
            page.get_by_role("button", name="Source and notes").click()
            assert page.get_by_role("dialog").is_visible()
            assert "1698" in page.get_by_role("dialog").inner_text()
            assert "notes" not in dict(parse_qsl(urlsplit(page.url).query))
            page.keyboard.press("Escape")
            assert not errors
        finally:
            browser.close()


def test_floor_paths_and_one_click_gif_export(tmp_path):
    from PIL import Image
    from playwright.sync_api import expect, sync_playwright

    write_artifacts(compile_file(ROOT / "examples/orchard-lane.dance.yaml"), tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(
                viewport={"width": 390, "height": 844},
                has_touch=True,
                is_mobile=True,
                reduced_motion="reduce",
            )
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
            assert page.locator("#play #beat").count() == 1
            assert page.locator("#strip .part").count() == 4
            expect(page.locator("#scrub")).to_have_attribute("max", "32")
            page.evaluate("seek(8)")
            path = page.locator("#tracks polyline").first
            initial = path.evaluate("p=>p.points.numberOfItems")
            page.evaluate("seek(10)")
            assert path.evaluate("p=>p.points.numberOfItems") < initial
            assert path.evaluate("p=>[p.points[0].x,p.points[0].y]") == page.evaluate(
                "frameAt(time).poses[remainingPaths[0].i].slice(0,2)"
            )
            page.evaluate("seek(34)")
            assert page.locator("#options, #colors").count() == 0
            before = page.url
            # Export only the selected form. Playback and links must survive export intact.
            page.evaluate("""() => {
                const renderer=renderGif;
                renderGif=options=>renderer({...options,fps:2,width:160});
                document.querySelector('#export-gif').click();
                document.querySelector('#export-gif').click();
            }""")
            expect(page.locator("#export-status")).to_have_text("GIF export canceled.")
            with page.expect_download() as download:
                page.get_by_role("button", name="Save GIF").click()
            assert download.value.suggested_filename.endswith(".gif")
            image = Image.open(download.value.path())
            assert image.info["loop"] == 0
            duration = 0
            for i in range(image.n_frames):
                image.seek(i)
                duration += image.info["duration"]
            assert duration == pytest.approx(32 * 60 / 108 * 1000, abs=10)
            assert image.n_frames == 36
            assert page.url == before and page.evaluate("dancescore.time") == 34
        finally:
            browser.close()


def test_previous_figure_near_start_and_across_rounds(tmp_path):
    from playwright.sync_api import sync_playwright

    write_artifacts(compile_file(ROOT / "examples/practice.dance.yaml"), tmp_path)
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

    result = compile_file(ROOT / "examples/practice.dance.yaml")
    write_artifacts(result, tmp_path)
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

    result = compile_file(ROOT / "examples/la-chapelloise.dance.yaml")
    write_artifacts(result, tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(reduced_motion="reduce")
            page.goto((tmp_path / "index.html").as_uri() + "?loop=1")
            cue = page.locator("#cue")
            call_mark = page.locator("#call-mark")
            loop = page.get_by_role("button", name="Loop dance")
            for count, move in (
                (126, "Walk and turn"),
                (140, "Balance"),
                (160, "Walk and return"),
                (187, "Turn under"),
            ):
                page.evaluate("count => dancescore.seek(count)", count)
                expect(cue).to_have_text(move)
                expect(page.locator("#cue-label")).to_have_text("Next move")
                expect(call_mark).to_be_hidden()
            page.evaluate("dancescore.seek(188)")
            expect(cue).to_have_text("Walk and turn")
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
            page.evaluate("dancescore.seek(189)")
            expect(page.locator("#spoken-call")).to_be_hidden()
            page.evaluate("playing=true; draw(); playing=false")
            expect(page.locator("#cue-label")).to_have_text("Call now")
            expect(page.locator("#cue-text")).to_have_text("Walk and turn")
            expect(page.locator("#spoken-call")).to_have_text("Forward, turn, back")
            expect(page.locator("#spoken-call")).to_be_visible()
            cue.click()
            assert page.evaluate("dancescore.time") == 0
            expect(page.locator("#figure")).to_have_text("Walk and turn")
        finally:
            browser.close()


def test_overlapping_calls_prioritize_the_nearest_movement(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    source = tmp_path / "overlapping.dance.yaml"
    practice = (ROOT / "examples/practice.dance.yaml").read_text()
    source.write_text(
        practice.replace("- partner-back-to-back", "- partner-back-to-back: {lead: 12}")
    )
    write_artifacts(compile_file(source), tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(reduced_motion="reduce")
            page.goto((tmp_path / "index.html").as_uri())
            for time, prompt in [
                (5, "Circle right"),
                (6, "Circle right"),
                (8, "Partner back to back"),
            ]:
                page.evaluate("count => dancescore.seek(count)", time)
                expect(page.locator("#cue-text")).to_have_text(prompt)
            page.evaluate("dancescore.seek(5)")
            page.evaluate("playing=true; draw(); playing=false")
            expect(page.locator("#spoken-call")).to_have_text("Partner, back to back")
        finally:
            browser.close()


def test_phone_move_controls_and_scrub_tooltip(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    result = compile_file(ROOT / "examples/la-chapelloise.dance.yaml")
    write_artifacts(result, tmp_path)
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
            expect(page.locator("#previous")).to_be_hidden()
            expect(page.locator("#next")).to_be_hidden()
            expect(page.locator(".move-card button:visible")).to_have_count(1)
            expect(page.locator(".cue #teaching")).to_be_visible()
            expect(page.locator("#spoken-call")).to_be_hidden()
            assert page.evaluate("""() => {
                const panel=document.querySelector('.instructions');
                const card=document.querySelector('.move-card');
                return getComputedStyle(panel).overflowY==='clip' &&
                    card.scrollHeight===card.clientHeight &&
                    ['cue','teaching'].every(id=>getComputedStyle(document.getElementById(id)).overflowY==='visible');
            }""")
            page.evaluate("dancescore.seek(140)")
            page.get_by_role("button", name="Restart Walk and return").tap()
            assert page.evaluate("dancescore.time") == 136
            page.get_by_role("button", name="Jump to Balance").tap()
            assert page.evaluate("dancescore.time") == 144
            assert page.locator("#cue").inner_text() == "Trade sides"

            page.emulate_media(reduced_motion="no-preference")
            browser_session = page.context.new_cdp_session(page)
            bounds = page.locator("#cue").bounding_box()
            x, y = bounds["x"] + bounds["width"] / 2, bounds["y"] + bounds["height"] / 2
            browser_session.send(
                "Input.dispatchTouchEvent",
                {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]},
            )
            browser_session.send(
                "Input.dispatchTouchEvent",
                {"type": "touchMove", "touchPoints": [{"x": x, "y": y - 52}]},
            )
            expect(page.locator(".instructions")).to_have_class(re.compile("swiping"))
            assert (
                page.locator(".instructions").evaluate(
                    "el => parseFloat(el.style.getPropertyValue('--swipe-y'))"
                )
                < -12
            )
            assert page.evaluate("dancescore.time") == 144
            page.evaluate("dancescore.seek(148)")
            browser_session.send(
                "Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []}
            )
            expect(page.locator("#figure")).to_have_text("Trade sides")
            expect(page.locator(".instructions")).not_to_have_class(re.compile("swiping"))
            assert page.evaluate("dancescore.time") == 148

            bounds = page.locator("#cue").bounding_box()
            x, y = bounds["x"] + bounds["width"] / 2, bounds["y"] + bounds["height"] / 2
            for event, points in (
                ("touchStart", [{"x": x, "y": y}]),
                ("touchMove", [{"x": x, "y": y - 15}]),
                ("touchEnd", []),
            ):
                browser_session.send(
                    "Input.dispatchTouchEvent", {"type": event, "touchPoints": points}
                )
            assert page.evaluate("dancescore.time") == 148
            page.get_by_role("button", name="Jump to Balance").tap()
            assert page.evaluate("dancescore.time") == 152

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


def test_svg_animation_matches_compiled_positions(tmp_path):
    from playwright.sync_api import sync_playwright

    result = compile_file(ROOT / "examples/practice.dance.yaml")
    write_artifacts(result, tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.goto((tmp_path / "diagram.svg").as_uri())
            # Two counts into circle left is a quarter turn.
            seconds = (result.data["preroll-counts"] + 2) * 60 / result.data["tempo"]
            actual = page.evaluate(
                """seconds => {
                const svg = document.documentElement;
                svg.pauseAnimations(); svg.setCurrentTime(seconds);
                const dancer = svg.querySelector('g[transform]');
                const matrix = dancer.transform.animVal.getItem(0).matrix;
                return [matrix.e, matrix.f];
            }""",
                seconds,
            )
            assert actual == pytest.approx([80, 0], abs=0.1)
        finally:
            browser.close()


def test_focus_tracks_first_minor_set_and_waiting_couple(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    write_artifacts(compile_file(ROOT / "examples/orchard-lane.dance.yaml"), tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page()
            page.goto((tmp_path / "index.html").as_uri() + "?tick=8")
            params = dict(parse_qsl(urlsplit(page.url).query))
            assert not {"count", "tick"}.intersection(params)
            page.evaluate("seek(2)")
            focus = page.get_by_role("button", name="Focus on first set")
            labels = page.locator(".dancer-label:visible")
            floor = page.locator("#floor")

            def long_axis():
                return floor.evaluate(
                    "el=>Math.max(el.viewBox.baseVal.width, el.viewBox.baseVal.height)"
                )

            full_length = long_axis()
            assert labels.count() == 12
            focus.click()
            assert labels.all_text_contents() == ["1M", "1W", "2M", "2W"]
            view = floor.get_attribute("viewBox")
            assert long_axis() < full_length
            assert page.locator("#tracks polyline").count() == 4
            assert page.locator("#hands line").count() == 2
            assert page.evaluate("dancescore.time") == 2
            page.evaluate("dancescore.seek(34)")
            assert labels.all_text_contents() == ["1M", "1W", "2M", "2W", "4M", "4W"]
            assert floor.get_attribute("viewBox") == view
            assert page.locator("#tracks polyline").count() == 6
            assert page.locator("#hands line").count() == 2
            assert (
                page.locator("#trails line").evaluate_all(
                    "lines=>lines.filter(el=>el.style.display!=='none').length"
                )
                == 30
            )
            assert dict(parse_qsl(urlsplit(page.url).query))["focus"] == "1"
            page.reload()
            expect(focus).to_have_attribute("aria-pressed", "true")
            assert page.evaluate("dancescore.time") == -3
            assert labels.count() == 4
            page.evaluate("dancescore.seek(64)")
            assert labels.all_text_contents() == ["2M", "2W", "4M", "4W"]
            focus.click()
            assert labels.count() == 12
            assert page.evaluate("dancescore.time") == 64
            assert "focus" not in dict(parse_qsl(urlsplit(page.url).query))
            for width, height, band in [(375, 667, "left"), (390, 844, "top"), (844, 390, "left")]:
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
        finally:
            browser.close()


def test_hosted_library_url_and_local_selection():
    from playwright.sync_api import expect, sync_playwright

    site = ROOT / "build/site"
    if not (site / "index.html").exists():
        pytest.skip("Build the website first with tools/build_app.py")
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
            page.route(
                remote,
                lambda route: route.fulfill(
                    headers={"Access-Control-Allow-Origin": "*"},
                    path=ROOT / "examples/lantern-ring.dance.yaml",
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
            player.locator("#browse").click()
            search = page.get_by_role("searchbox", name="Search dances")
            search.fill("improper 6")
            expect(page.locator("#scores div:visible")).to_have_count(1)
            expect(page.locator("#scores div:visible")).to_contain_text("Orchard Lane")
            search.fill("unlisted")
            expect(page.locator("#status")).to_have_text("No matching dances.")
            for term, title in [
                ("gay gordons", "La Chapelloise"),
                ("O’Carolan’s Welcome", "March of the Three Kings"),
                ("Ding Dong", "Toss the Duchess"),
            ]:
                search.fill(term)
                expect(page.locator("#scores div:visible")).to_have_count(1)
                expect(page.locator("#scores div:visible")).to_contain_text(title)
            search.clear()
            page.get_by_role("link", name="Library Example", exact=True).click()
            expect(player.locator("h1")).to_have_text("Library Example")
            expect(page).to_have_title("Library Example")
            assert urlsplit(page.url).path == "/dancescore/custom"
            expect(player.locator("#focus")).to_be_hidden()
            player.locator("#browse").click()
            page.locator("#address").fill(remote)
            page.get_by_role("button", name="Open URL").click()
            expect(player.locator("h1")).to_have_text("Lantern Ring")
            expect(page).to_have_title("Lantern Ring")
            assert urlsplit(page.url).path == "/dancescore/"
            expect(player.locator("#focus")).to_be_hidden()
            params = dict(parse_qsl(urlsplit(page.url).query))
            assert params["url"] == remote and "score" not in params
            page.reload()
            expect(player.locator("h1")).to_have_text("Lantern Ring", timeout=20000)
            player.locator("#browse").click()
            page.locator("#address").fill("file:///tmp/secret.yaml")
            page.get_by_role("button", name="Open URL").click()
            expect(page.locator("#notice")).to_contain_text("HTTPS")
            expect(player.locator("h1")).to_have_text("Lantern Ring")
            page.set_input_files("#files", ROOT / "examples/practice.dance.yaml")
            expect(player.locator("h1")).to_have_text("Back Where We Started")
            params = dict(parse_qsl(urlsplit(page.url).query))
            assert params["dance"] == "practice.dance.yaml" and "url" not in params
        finally:
            browser.close()
