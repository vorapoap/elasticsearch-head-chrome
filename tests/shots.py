"""Store screenshots, 1280x800, of the fake "prod-search" cluster.

    .venv/bin/python tests/shots.py

Starts tests/fake_es2.py on 127.0.0.1:9202. The page connects to
http://es-prod.internal:9200/ so the address bar in the shots looks real;
those requests are answered from the fake cluster by a Playwright route, so
port 9200 stays free for the docker cluster. Writes dist/screenshots/edge_*.png.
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

SHOWN = "http://es-prod.internal:9200"
REAL = "http://127.0.0.1:9202"


async def forward(route):
    url = route.request.url.replace(SHOWN, REAL, 1)
    await route.fulfill(response=await route.fetch(url=url))


async def main():
    fake = subprocess.Popen([sys.executable, str(Path(__file__).with_name("fake_es2.py")), "9202"])
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen(REAL + "/", timeout=1)
                break
            except Exception:
                time.sleep(0.2)
        SCREENSHOTS.mkdir(parents=True, exist_ok=True)
        async with async_playwright() as p:
            ctx, eid = await launch(p, viewport={"width": 1280, "height": 800})
            await ctx.route(SHOWN + "/**", forward)
            pg = await ctx.new_page()
            await pg.goto(app_url(eid, f"base_uri={SHOWN}/"))
            await pg.wait_for_timeout(3000)
            await pg.screenshot(path=str(SCREENSHOTS / "edge_1_overview.png"))
            for label, fn in [("Indices", "edge_2_indices.png"), ("Any Request", "edge_3_anyrequest.png")]:
                try:
                    await pg.get_by_text(label, exact=False).first.click()
                    await pg.wait_for_timeout(1500)
                    if label == "Any Request":
                        await pg.locator("input[type=checkbox]").first.check()
                        await pg.get_by_role("button", name="Request").first.click()
                        await pg.wait_for_timeout(1500)
                    await pg.screenshot(path=str(SCREENSHOTS / fn))
                except Exception as e:
                    print(label, e)
            await ctx.close()
    finally:
        fake.terminate()
    for f in sorted(SCREENSHOTS.glob("edge_*.png")):
        print(f.relative_to(SCREENSHOTS.parent.parent))


asyncio.run(main())
