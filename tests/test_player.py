"""Run with DANCESCORE_BROWSER_TESTS=1 after playwright install chromium."""

import os
from pathlib import Path

import pytest

from dancescore.compiler import compile_file
from dancescore.outputs import write_artifacts

pytestmark = pytest.mark.skipif(
    not os.getenv("DANCESCORE_BROWSER_TESTS"), reason="opt-in headless browser check"
)
ROOT = Path(__file__).resolve().parents[1]


def test_player_playback_scrubbing_and_mobile(tmp_path):
    from playwright.sync_api import sync_playwright

    result = compile_file(ROOT / "examples/progression.dance.yaml")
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
            assert page.locator("h1").inner_text() == "A Change of Neighbours"
            assert page.locator("#cue").inner_text() == "Circle left"
            assert page.locator("#figure").inner_text() == "Ready to begin"
            page.locator("#play").click()
            page.wait_for_timeout(150)
            assert page.evaluate("window.dancescore.time") > -4
            page.locator("#play").click()
            page.evaluate("window.dancescore.seek(1)")
            assert page.locator("#figure").inner_text() == "circle left"
            page.evaluate("window.dancescore.seek(32)")
            assert page.locator("#figure").inner_text() == "three changes"
            page.locator("#next").click()
            assert page.evaluate("window.dancescore.time") == 44
            page.locator("#restart").click()
            assert page.evaluate("window.dancescore.time") == -4
            page.evaluate("window.dancescore.seek(36)")
            (ROOT / "build").mkdir(exist_ok=True)
            page.screenshot(path=str(ROOT / "build/preview-desktop.png"), full_page=True)
            page.set_viewport_size({"width": 390, "height": 844})
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.screenshot(path=str(ROOT / "build/preview-mobile.png"), full_page=True)
            assert not errors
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
            # Four counts lead-in, followed by two counts of circle left: a quarter turn.
            seconds = 6 * 60 / result.data["tempo"]
            actual = page.evaluate(
                """seconds => {
                const svg = document.documentElement;
                svg.pauseAnimations(); svg.setCurrentTime(seconds);
                const dancer = [...svg.children].find(e => e.tagName === 'g');
                const matrix = dancer.transform.animVal.getItem(0).matrix;
                return [matrix.e, matrix.f];
            }""",
                seconds,
            )
            assert actual == pytest.approx([80, 0], abs=0.1)
        finally:
            browser.close()
