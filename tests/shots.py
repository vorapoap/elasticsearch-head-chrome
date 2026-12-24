"""Store screenshots, 1280x800, of the fake "prod-search" cluster.

    .venv/bin/python tests/shots.py

Starts tests/fake_es2.py on 127.0.0.1:9206. The page connects to
http://es-prod.internal:9200/ so the address bar in the shots looks real;
those requests are answered from the fake cluster by a Playwright route, so
port 9200 stays free for the docker cluster. Writes six shots,
dist/screenshots/store_*.png: overview, JSON editor, dark mode, indices,
structured query and health. Copy them to store-assets/ when a release changes the look.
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

QUERY = """{
  "query": {
    "bool": {
      "must": [
        { "term": { "status": "shipped" } },
        { "range": { "total": { "gte": 400 }}}
      ]
    }
  },
  "size": 20
}"""
SHOWN = "http://es-prod.internal:9200"
REAL = "http://127.0.0.1:9206"


async def forward(route):
    url = route.request.url.replace(SHOWN, REAL, 1)
    await route.fulfill(response=await route.fetch(url=url))


async def main():
    fake = subprocess.Popen([sys.executable, str(Path(__file__).with_name("fake_es2.py")), "9206"])
    try:
        for _ in range(50):
            try:
                urllib.request.urlopen(REAL + "/", timeout=1)
                break
            except Exception:
                time.sleep(0.2)
        SCREENSHOTS.mkdir(parents=True, exist_ok=True)
        async with async_playwright() as p:
            for theme in ("light", "dark"):
                ctx, eid = await launch(p, viewport={"width": 1280, "height": 800})
                await ctx.route(SHOWN + "/**", forward)
                pg = await ctx.new_page()
                await pg.add_init_script(f"try{{localStorage.setItem('meh-theme','{theme}')}}catch(e){{}}")
                await pg.goto(app_url(eid, f"base_uri={SHOWN}/"))
                await pg.wait_for_timeout(3000)
                if theme == "dark":
                    await pg.screenshot(path=str(SCREENSHOTS / "store_3_dark.png"))
                    await ctx.close()
                    continue
                await pg.screenshot(path=str(SCREENSHOTS / "store_1_overview.png"))

                await pg.locator(".tab-health").click()
                await pg.wait_for_timeout(32000)  # enough readings for a line in the charts
                await pg.screenshot(path=str(SCREENSHOTS / "store_6_health.png"))

                await pg.locator(".tab-request").click()
                await pg.wait_for_timeout(800)
                await pg.locator("input[name=path]").fill("orders/_search")
                await pg.locator("textarea.jsonEditor-input").fill(QUERY)
                await pg.locator(".uiAnyRequest-send").click()
                await pg.wait_for_timeout(1500)
                await pg.screenshot(path=str(SCREENSHOTS / "store_2_json_editor.png"))

                await pg.locator(".tab-indices").click()
                await pg.wait_for_timeout(1500)
                await pg.screenshot(path=str(SCREENSHOTS / "store_4_indices.png"))

                await pg.locator(".tab-query").click()
                await pg.wait_for_timeout(1500)
                await pg.locator(".uiIndexSelector select").select_option(index=5)
                await pg.wait_for_timeout(800)
                await pg.locator(".uiFilterBrowser-search").click()
                await pg.wait_for_timeout(1500)
                await pg.screenshot(path=str(SCREENSHOTS / "store_5_structured_query.png"))
                await ctx.close()
    finally:
        fake.terminate()
    for f in sorted(SCREENSHOTS.glob("store_*.png")):
        print(f.relative_to(SCREENSHOTS.parent.parent))


asyncio.run(main())
