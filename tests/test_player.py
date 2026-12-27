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
            expect(page.locator("#loading")).to_be_hidden()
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
            player.locator("#speed").select_option("0.75")
            player.locator("#loop").click()
            player.locator("#theme").select_option("dark")
            player.locator("#paths").click()
            page.frames[1].evaluate("dancescore.seek(6.26)")
            assert dict(parse_qsl(urlsplit(page.url).query)) == {
                "dance": "custom.dance.yaml",
                "speed": "0.75",
                "loop": "1",
                "paths": "0",
            }
            page.reload()
            expect(page.locator("#loading-name")).to_have_text("Library Example")
            expect(player.locator("h1")).to_have_text("Library Example", timeout=15000)
            expect(player.locator("#scrub")).to_have_value("0")
            expect(player.locator("#speed")).to_have_value("0.75")
            expect(player.locator("#loop")).to_have_attribute("aria-pressed", "true")
            expect(player.locator("#theme")).to_have_value("dark")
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
            assert page.locator("#figure").inner_text() == "Ready to begin"
            assert page.locator("#beats span").count() == 2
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
            page.evaluate("dancescore.seek(-2)")
            card = page.locator(".cue")
            badge = page.locator("#beat")
            assert card.get_attribute("data-phase") == "ready"
            digit = page.locator("#digit")

            def opacity(el):
                return el.evaluate("el => Number(getComputedStyle(el).opacity)")

            def meter_at(count):
                return page.evaluate(
                    """count => {
                    // Sample the continuous animation between user-selectable counts.
                    const saved=time;
                    const wasPlaying=playing;
                    playing=true;
                    time=count;
                    drawCue();
                    time=saved;
                    playing=wasPlaying;
                    return [...document.querySelectorAll('#beats span')].map(
                        el => Number(el.style.getPropertyValue('--fill')));
                }""",
                    count,
                )

            assert meter_at(-1.75) == [0, 0]  # Reduced motion advances on whole beats.
            expect(icon).to_be_hidden()
            expect(badge).to_be_visible()
            meter_at(6)
            assert opacity(badge) == 1
            meter_at(-1.75)
            assert (
                page.locator("#play").evaluate(
                    "el => Number(el.style.getPropertyValue('--approach'))"
                )
                == 1
            )
            meter_at(-1.05)
            assert opacity(digit) == 1
            meter_at(0.8)
            assert opacity(card) == 1
            assert page.locator("#play").get_attribute("data-phase") == "go"
            page.emulate_media(reduced_motion="no-preference")
            assert meter_at(-1.75) == [0.25, 0]
            assert card.get_attribute("data-phase") == "ready"
            assert (
                0
                < page.locator("#play").evaluate(
                    "el => Number(el.style.getPropertyValue('--approach'))"
                )
                < 1
            )
            assert page.locator("#beat").inner_text() == "2"
            meter_at(-1.05)
            assert 0 < opacity(digit) < 1
            meter_at(-0.95)
            assert digit.inner_text() == "1"
            assert 0 < opacity(digit) < 1
            assert meter_at(-0.25) == [1, 0.75]
            assert card.get_attribute("data-phase") == "set"
            assert page.locator("#beat").inner_text() == "1"
            title = page.locator("#figure")
            prompt = page.locator("#cue")
            top = title.bounding_box()["y"]
            bottom = prompt.bounding_box()["y"]
            assert top < bottom
            assert meter_at(0) == [1, 1]
            assert opacity(prompt) == 1
            assert opacity(title) == 0
            assert card.get_attribute("data-phase") == "go"
            assert page.locator("#play").evaluate(
                "el=>el.contains(document.getElementById('beat'))"
            )
            assert page.locator("#beat").inner_text() == "GO"
            assert page.locator("#cue-label").inner_text().lower() == "move now"
            meter_at(0.16)
            assert top < prompt.bounding_box()["y"] < bottom
            meter_at(0.8)
            assert opacity(title) == 1
            assert opacity(prompt) == 0
            assert title.bounding_box()["y"] == pytest.approx(top, abs=0.1)
            assert opacity(card) == pytest.approx(0.5)
            assert meter_at(1) == []
            assert opacity(card) == 0
            assert page.locator("#zoom").count() == 0
            assert card.get_attribute("data-phase") is None
            assert not page.locator("#cue-time").is_visible()
            assert page.locator("#cue-label").inner_text().lower() == "next call"
            assert page.locator("#cue").inner_text() == "Circle right"
            meter_at(1.125)
            assert opacity(card) == pytest.approx(0.5)
            meter_at(1.25)
            assert opacity(card) == 1
            assert meter_at(13) == [0, 0, 0]
            assert card.get_attribute("data-phase") == "lead"
            assert opacity(badge) == 0
            meter_at(13.16)
            assert opacity(badge) == pytest.approx(0.5)
            assert opacity(page.locator("#beats")) == pytest.approx(0.5)
            meter_at(13.4)
            assert opacity(badge) == 1
            assert prompt.evaluate("""el => {
                const call = getComputedStyle(el);
                const move = getComputedStyle(document.querySelector('#figure'));
                return Number(call.fontWeight) > Number(move.fontWeight)
                    && call.color !== move.color && move.overflowY === 'visible';
            }""")

            # Compare actual line breaks and painted type size through the growth.
            def call_layout():
                return prompt.evaluate("""el => {
                    const range = document.createRange();
                    range.selectNodeContents(el);
                    const rect = el.getBoundingClientRect();
                    const size = node => parseFloat(getComputedStyle(node).fontSize)
                        * node.getBoundingClientRect().width / node.offsetWidth;
                    return {
                      lines: [...range.getClientRects()].map(line=>line.width/rect.width),
                      size: size(el), current: size(document.querySelector('#figure')),
                      fits: el.scrollHeight <= el.clientHeight
                    };
                }""")

            meter_at(12)
            before = call_layout()
            meter_at(13.16)
            during = call_layout()
            meter_at(13.4)
            after = call_layout()
            assert before["size"] < during["size"] < after["size"]
            assert after["size"] > 1.35 * after["current"]
            assert before["lines"] == pytest.approx(after["lines"], abs=0.001)
            assert during["lines"] == pytest.approx(after["lines"], abs=0.001)
            assert after["fits"]
            assert meter_at(-2) == [0, 0]
            play.click()
            expect(play).to_have_accessible_name("Pause")
            expect(badge).to_be_visible()
            expect(icon).to_be_hidden()
            page.wait_for_timeout(150)
            assert page.evaluate("window.dancescore.time") > -2
            assert "play" not in dict(parse_qsl(urlsplit(page.url).query))
            play.click()
            expect(play).to_have_accessible_name("Play")
            expect(play.locator(".play")).to_be_visible()
            expect(badge).to_be_hidden()
            expect(page.locator("#cue-time")).to_be_visible()
            paused = page.evaluate("dancescore.time")
            assert paused == int(paused)
            assert not {"count", "tick", "play"}.intersection(
                dict(parse_qsl(urlsplit(page.url).query))
            )
            page.locator("#scrub").press("ArrowRight")
            assert page.evaluate("dancescore.time") == max(0, paused) + 1
            expect(page.locator("#scrub")).to_have_value(str(max(0, paused) + 1))
            page.evaluate("window.dancescore.seek(1)")
            assert opacity(card) == 1
            assert page.locator("#cue").inner_text() == "Circle right"
            page.evaluate("window.dancescore.seek(10)")
            assert page.locator("#cue").inner_text() == "Partner, back to back"
            page.evaluate("window.dancescore.seek(1)")
            assert page.locator("#figure").inner_text() == "Circle left"
            move_progress = page.get_by_role("progressbar", name="Current move progress")
            call_entry = page.locator("#call-entry")
            assert page.locator("#rim, #sweep, #ticks, #call-mark").count() == 0
            assert move_progress.evaluate("el => [el.value, el.max]") == [1, 8]
            assert call_entry.inner_text() == "Call in 5 counts"
            page.evaluate("dancescore.seek(5.75)")
            assert move_progress.evaluate("el => el.value") == 5
            assert call_entry.inner_text() == "Call in 1 count"
            assert page.evaluate("""() => {
                time=5.75;
                draw();
                return document.querySelector('#move-progress').value;
            }""") == pytest.approx(5.75)
            page.evaluate("dancescore.seek(6)")
            assert call_entry.is_hidden()
            assert opacity(badge) == 1
            assert page.locator("#cue-label").inner_text().lower() == "call now"
            page.evaluate("dancescore.seek(7)")
            assert call_entry.is_hidden()
            assert page.locator("#clock, #round").count() == 0
            slash = page.locator("#total-count").bounding_box()["x"]
            for time, expected in [(3.87, 4), (4, 5), (9, 10), (63.75, 64), (64, 1), (256, 64)]:
                page.evaluate("t => window.dancescore.seek(t)", time)
                expect(page.locator("#position")).to_have_text(f"{expected} / 64")
                assert page.locator("#total-count").bounding_box()["x"] == slash
                assert page.evaluate("dancescore.time") == int(time)
                assert "count" not in dict(parse_qsl(urlsplit(page.url).query))
            page.evaluate("window.dancescore.seek(32)")
            assert move_progress.evaluate("el => [el.value, el.max]") == [0, 12]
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
                "aria-valuetext", "Three changes, count 33 of 64"
            )
            page.locator("#loop").click()
            page.mouse.move(x, y)
            expect(page.locator("#preview")).to_have_text(
                "Round 1 · B1 · Three changes · 12 counts"
            )
            expect(page.locator("#scrub")).to_have_attribute(
                "aria-valuetext", "Round 1, Three changes, count 33 of 64"
            )
            page.locator("#loop").click()
            page.mouse.move(x, y)
            assert page.locator("#before").inner_text() == "Partner two hand turn"
            assert page.locator("#after").inner_text() == "Partner set"
            assert "preview" in parts.nth(4).get_attribute("class")
            assert page.evaluate("dancescore.time") == 32
            page.mouse.click(x, y)
            assert page.evaluate("dancescore.time") == 38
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
            page.select_option("#theme", "light")
            assert background() == light
            page.select_option("#theme", "light dark")
            assert background() != light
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
                    return ['.cue', '.movement', '#floor'].map(selector => {
                        const el=document.querySelector(selector);
                        const {top, left, width, height} = el.getBoundingClientRect();
                        return [top, left, width, height];
                    });
                })""")
                assert all(layout == layouts[0] for layout in layouts)
                cue, movement, floor = layouts[0]
                assert floor[1] + floor[2] / 2 == pytest.approx(width / 2, abs=1)
                play = page.locator("#play").bounding_box()
                play_center = play["x"] + play["width"] / 2
                assert play_center == pytest.approx(width / 2, abs=1)
                previous = page.locator("#previous").bounding_box()
                next_move = page.locator("#next").bounding_box()
                assert play_center - (previous["x"] + previous["width"] / 2) == pytest.approx(
                    next_move["x"] + next_move["width"] / 2 - play_center, abs=1
                )
                if height >= width and width <= 960:
                    page.evaluate("dancescore.seek(-1)")
                    for selector in ("#figure", "#cue", "#play svg"):
                        box = page.locator(selector).bounding_box()
                        assert box["x"] + box["width"] / 2 == pytest.approx(width / 2, abs=1)
                    assert page.locator("#beat").is_hidden()
                    assert page.locator("#play .play").is_visible()
                if width <= 960 or height <= 540:
                    assert min(cue[0], movement[0]) >= floor[0] + floor[3] - 1
                if height <= 540 and width > height:
                    assert cue[1] >= movement[1] + movement[2]
                    assert cue[0] == movement[0]
                else:
                    assert cue[1] == movement[1]
                    assert cue[0] == pytest.approx(movement[0] + movement[3], abs=1)
                page.evaluate("dancescore.seek(5)")
                progress_box = move_progress.bounding_box()
                figure_box = page.locator("#figure").bounding_box()
                assert progress_box["y"] >= figure_box["y"] + figure_box["height"] - 1
                assert progress_box["y"] + progress_box["height"] <= movement[0] + movement[3] + 1
                assert call_entry.is_visible()
                assert call_entry.bounding_box()["y"] < page.locator("#cue").bounding_box()["y"]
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


def test_teach_walkthrough_holds_replays_and_crosses_progression(tmp_path):
    from playwright.sync_api import expect, sync_playwright

    result = compile_file(ROOT / "examples/orchard-lane.dance.yaml")
    write_artifacts(result, tmp_path)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
            page.clock.install()
            page.goto((tmp_path / "index.html").as_uri() + "?focus=1&speed=0.75")
            teach = page.get_by_role("button", name="Teach")
            play = page.locator("#play")
            next_move = page.get_by_role("button", name="Next figure")
            previous_move = page.get_by_role("button", name="Previous figure")
            page.evaluate("dancescore.seek(2)")
            teach.click()
            expect(page.get_by_role("button", name="Exit Teach")).to_be_visible()
            expect(previous_move).to_be_disabled()
            expect(page.locator("#speed")).to_have_value("0.5")
            expect(page.locator("#figure")).to_have_text("Long lines forward and back")
            expect(page.locator("#teaching")).to_be_visible()
            expect(page.locator("#cue")).to_have_text("Partner back to back")
            expect(page.locator("#cue-time")).to_be_hidden()
            expect(play).to_have_accessible_name("Demo")
            assert page.evaluate("dancescore.time") == 0
            positions = """() => nodes.filter(({g}) => g.transform.baseVal.numberOfItems)
                .map(({g}) => {
                    const {e,f}=g.transform.baseVal.getItem(0).matrix;
                    return [e,f];
                })"""
            first_poses = page.evaluate(positions)
            assert len(first_poses) == 4
            first_set = page.locator(".dancer-label:visible").all_text_contents()
            play.click()
            page.clock.run_for(1200)
            assert 0 < page.evaluate("dancescore.time") < 8
            play.click()
            expect(play).to_have_accessible_name("Resume")
            paused = page.evaluate("dancescore.time")
            page.clock.run_for(500)
            assert page.evaluate("dancescore.time") == paused
            play.click()
            page.clock.run_for(10000)
            assert page.evaluate("dancescore.time") == 8
            expect(play).to_have_accessible_name("Replay")
            expect(page.locator("#lesson-phase")).to_have_text("Finishing positions")
            expect(page.locator("#figure")).to_have_text("Long lines forward and back")
            assert play.evaluate(f"""button => {{
                button.click();
                return [dancescore.time,({positions})()];
            }}""") == [0, first_poses]

            next_move.click()
            expect(play).to_have_accessible_name("Demo")
            expect(page.locator("#figure")).to_have_text("Partner back to back")
            previous_move.click()
            expect(page.locator("#figure")).to_have_text("Long lines forward and back")
            picker = page.get_by_role("combobox", name="Jump to a move")
            picker.select_option(label="4 · Partner set")
            expect(page.locator("#figure")).to_have_text("Partner set")
            expect(page.locator("#cue-label")).to_have_text("Next round")
            play.click()
            page.clock.run_for(6000)
            assert page.evaluate("dancescore.time") == 32
            expect(page.locator("#figure")).to_have_text("Partner set")
            next_move.click()
            assert page.evaluate("dancescore.time") == 32
            expect(page.locator("#figure")).to_have_text("Long lines forward and back")
            expect(page.locator("#progress")).to_have_text("Round 2 · A · Move 1 of 4")
            assert page.locator(".dancer-label:visible").all_text_contents() != first_set
            expect(picker).to_have_value("")
            assert page.evaluate("""() => {
                const instructions=document.querySelector('#teaching').getBoundingClientRect();
                return instructions.height>0 && instructions.bottom<=innerHeight;
            }""")
            for width, height in [(320, 568), (390, 844), (480, 268), (1280, 720)]:
                page.set_viewport_size({"width": width, "height": height})
                assert page.evaluate("""() => {
                    const center = id => {
                        const box=document.getElementById(id).getBoundingClientRect();
                        return box.left+box.width/2;
                    };
                    const text=document.querySelector('#teaching').getBoundingClientRect();
                    const area=document.querySelector('.floor').getBoundingClientRect();
                    return Math.abs(center('previous')+center('next')-2*center('play'))<1
                        && text.top>=area.top && text.bottom<=area.bottom;
                }""")
            page.get_by_role("button", name="Exit Teach").click()
            expect(teach).to_be_visible()
            expect(play).to_have_accessible_name("Play")
            expect(page.locator("#speed")).to_have_value("0.75")
            assert page.evaluate("dancescore.time") == 2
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
            page.goto((tmp_path / "index.html").as_uri() + "?count=127.75&loop=1")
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
            call_entry = page.locator("#call-entry")
            loop = page.get_by_role("button", name="Loop dance")
            for count in (126, 140, 160, 187):
                page.evaluate("count => dancescore.seek(count)", count)
                expect(cue).to_be_empty()
                expect(call_entry).to_be_hidden()
            page.evaluate("dancescore.seek(188)")
            expect(cue).to_have_text("Forward, turn, back")
            expect(call_entry).to_have_text("Call in 1 count")
            loop.click()
            expect(cue).to_be_empty()
            expect(call_entry).to_be_hidden()
            loop.click()
            expect(call_entry).to_have_text("Call in 1 count")
            page.evaluate("dancescore.seek(189)")
            expect(page.locator("#cue-label")).to_have_text("Call now")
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
                (5, "Partner, back to back"),
                (6, "Circle right"),
                (8, "Partner, back to back"),
            ]:
                page.evaluate("count => dancescore.seek(count)", time)
                expect(page.locator("#cue")).to_have_text(prompt)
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
            page.goto(base + "orchard-lane?focus=1&count=34.09&theme=dark")
            player = page.frame_locator("#player")
            expect(player.locator("h1")).to_have_text("Orchard Lane", timeout=20000)
            expect(page).to_have_title("Orchard Lane")
            assert urlsplit(page.url).path == "/dancescore/orchard-lane"
            assert "score" not in dict(parse_qsl(urlsplit(page.url).query))
            assert "theme" not in dict(parse_qsl(urlsplit(page.url).query))
            expect(player.locator("#theme")).to_have_value("light dark")
            shared = page.url
            player.locator("#theme").select_option("dark")
            assert page.url == shared
            page.reload()
            expect(page.locator('meta[property="og:title"]')).to_have_attribute(
                "content", "Orchard Lane"
            )
            expect(player.locator("h1")).to_have_text("Orchard Lane", timeout=20000)
            expect(player.locator(".dancer-label:visible")).to_have_count(4)
            expect(player.locator("#theme")).to_have_value("dark")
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
