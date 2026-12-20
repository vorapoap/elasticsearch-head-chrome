"""Test for the header controls: text size (A- / A+) and dark mode.

    .venv/bin/python tests/ui.py

Starts tests/fake_es2.py on 127.0.0.1:9202 and drives headless Chrome.
Checks that a smaller size really shows more, that menus still open under
their button at another size, and that both choices survive a reload.
Exits 1 on any failure.
"""
import asyncio
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chrome import SCREENSHOTS, app_url, launch  # noqa: E402

HOST = "127.0.0.1:9202"
# index columns whose right edge is inside the window
VISIBLE = "[...document.querySelectorAll('.uiNodesView thead th h3')].filter(h => h.closest('th').getBoundingClientRect().right <= window.innerWidth).length"


async def main():
    fake = subprocess.Popen([sys.executable, str(Path(__file__).with_name("fake_es2.py")), "9202"])
    checks = {}
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen(f"http://{HOST}/", timeout=1)
                break
            except Exception:
                time.sleep(0.2)
        async with async_playwright() as p:
            ctx, eid = await launch(p, viewport={"width": 1280, "height": 800})
            pg = await ctx.new_page()
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)[:200]))
            url = app_url(eid, f"base_uri=http://{HOST}/")
            await pg.goto(url)
            await pg.wait_for_timeout(2500)
            label = lambda: pg.evaluate("document.documentElement.getAttribute('data-zoom') + '%'")
            zoom = lambda: pg.evaluate("document.documentElement.style.getPropertyValue('--fs')")

            checks["starts at 100%"] = await label() == "100%" and await zoom() == "1"
            at100 = await pg.evaluate(VISIBLE)
            body100 = await pg.evaluate("getComputedStyle(document.body).fontSize")

            await pg.locator(".uiTextSize-smaller").click()
            await pg.locator(".uiTextSize-smaller").click()
            checks["two steps smaller is 80%"] = await label() == "80%" and await zoom() == "0.8"
            at80 = await pg.evaluate(VISIBLE)
            body80 = await pg.evaluate("getComputedStyle(document.body).fontSize")
            checks[f"text is smaller ({body100} -> {body80})"] = body100 == "14px" and body80 == "11.2px"
            checks[f"80% shows more index columns ({at100} -> {at80})"] = at80 > at100

            # a menu still opens right under its button when the page is scaled
            button = pg.locator(".uiNodesView thead .uiMenuButton").first
            await button.click()
            await pg.wait_for_timeout(300)
            b = await button.bounding_box()
            m = await pg.locator(".uiMenuPanel").last.bounding_box()
            checks["menu opens under its button at 80%"] = m is not None and abs(m["x"] - b["x"]) < 12 and 0 <= m["y"] - (b["y"] + b["height"]) < 12
            SCREENSHOTS.mkdir(parents=True, exist_ok=True)
            await pg.screenshot(path=str(SCREENSHOTS / "size-80.png"))
            await pg.mouse.click(1000, 700)

            await pg.reload()
            await pg.wait_for_timeout(2000)
            checks["80% survives a reload"] = await label() == "80%" and await zoom() == "0.8"

            for _ in range(10):
                await pg.locator(".uiTextSize-smaller").click()
            checks["stops at 70%"] = await label() == "70%"
            for _ in range(10):
                await pg.locator(".uiTextSize-larger").click()
            checks["stops at 150%"] = await label() == "150%"
            await pg.screenshot(path=str(SCREENSHOTS / "size-150.png"))
            for _ in range(3):
                await pg.locator(".uiTextSize-smaller").click()
            checks["three steps down from 150% is 100%"] = await label() == "100%" and await zoom() == "1"
            checks["tooltip tells the current size"] = "(100%)" in (await pg.locator(".uiTextSize-smaller").get_attribute("title"))
            checks["only the two A buttons"] = await pg.locator(".uiTextSize BUTTON").count() == 2

            theme = lambda: pg.evaluate("document.documentElement.getAttribute('data-theme')")
            checks["starts light"] = await theme() == "light"
            await pg.locator(".uiThemeToggle").click()
            checks["moon button turns dark on"] = await theme() == "dark"
            await pg.reload()
            await pg.wait_for_timeout(1500)
            checks["dark survives a reload"] = await theme() == "dark"
            await pg.locator(".uiThemeToggle").click()
            checks["and back to light"] = await theme() == "light"

            # the Refresh menu sits at the right edge: it must open inside the window
            await pg.locator(".uiSplitButton .uiMenuButton").click()
            await pg.wait_for_timeout(300)
            m = await pg.locator(".uiMenuPanel").last.bounding_box()
            checks["Refresh menu opens inside the window"] = m is not None and m["x"] >= 0 and m["x"] + m["width"] <= 1280 and m["width"] > 100
            checks["Refresh menu lists its four choices"] = await pg.locator(".uiMenuPanel").last.locator("li").count() == 4
            await pg.screenshot(path=str(SCREENSHOTS / "refresh-menu.png"))
            await pg.mouse.click(600, 700)
            # index and node menus are icon buttons with the name as tooltip
            first = pg.locator(".uiNodesView thead .uiButton-icon").first
            checks["index Info is an icon with a tooltip"] = await first.get_attribute("title") == "Info" and (await first.bounding_box())["width"] < 40

            checks["no script errors"] = errors == []
            if errors:
                print("errors:", errors)
            await ctx.close()
    finally:
        fake.terminate()

    failed = [name for name, ok in checks.items() if not ok]
    for name, ok in checks.items():
        print(("ok   " if ok else "FAIL ") + name)
    print("PASS" if not failed else f"{len(failed)} failed", f"({len(checks)} checks)")
    sys.exit(1 if failed else 0)


asyncio.run(main())
