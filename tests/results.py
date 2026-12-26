"""Test for the result tables on the Structured Query and Browser tabs.

    .venv/bin/python tests/results.py                       # fake cluster on 127.0.0.1:9206
    .venv/bin/python tests/results.py --es localhost:9200   # also the real Elasticsearch (run seed_es.py first)

The tables must show the fields of each document, whatever the cluster says
about document types: none (Elasticsearch 8, OpenSearch 2), a real type
(Elasticsearch 6), or "_doc" for an index made with another type name
(Elasticsearch 7). Exits 1 on any failure.
"""
import argparse
import asyncio
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chrome import app_url, launch  # noqa: E402

HOST = "127.0.0.1:9206"
FIELDS = ["order_id", "customer", "total", "status"]
HEADERS = "root => [...document.querySelectorAll(root + ' th')].map(e => e.textContent.replace(/[▲▼]/g, '').trim()).filter(Boolean)"
visible = lambda pg, root: pg.evaluate(HEADERS, root)


async def check(ctx, eid, name, base, typed, checks):
    pg = await ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)[:200]))
    await pg.goto(app_url(eid, f"base_uri={base}"))
    await pg.wait_for_timeout(2500)

    await pg.locator(".tab-query").click()
    orders = pg.locator(".uiIndexSelector select")
    await orders.locator("option", has_text="orders").first.wait_for(state="attached")
    await orders.select_option(await orders.evaluate("e => [...e.options].find(o => /^orders/.test(o.textContent)).value"))
    await pg.wait_for_timeout(1000)
    fields = await pg.locator(".uiFilterBrowser .field").first.evaluate("e => [...e.options].map(o => o.textContent)")
    checks[f"{name}: the filter list offers the fields"] = all(any(o.endswith(f) for o in fields) for f in FIELDS)
    await pg.locator(".uiFilterBrowser-search").click()
    await pg.wait_for_timeout(1500)
    columns = await visible(pg, ".uiStructuredQuery-out")
    text = await pg.locator(".uiStructuredQuery-out").inner_text()
    checks[f"{name}: Structured Query has a column per field"] = all(f in columns for f in FIELDS)
    checks[f"{name}: Structured Query shows the values"] = all(v in text for v in ("Somchai", "1290.5", "cancelled"))
    checks[f"{name}: _type column only when there are types"] = ("_type" in columns) == typed

    await pg.locator(".tab-browser").click()
    await pg.wait_for_timeout(2000)
    columns = await visible(pg, ".uiBrowser-table")
    checks[f"{name}: Browser has a column per field"] = all(f in columns for f in FIELDS)
    checks[f"{name}: Browser shows the values"] = "Somchai" in await pg.locator(".uiBrowser-table").inner_text()
    checks[f"{name}: no page errors"] = not errors
    if errors:
        print(name, errors)
    await pg.close()


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--es", help="host:port of a real Elasticsearch, elastic / changeme")
    es = ap.parse_args().es
    fake = subprocess.Popen([sys.executable, str(Path(__file__).with_name("fake_es2.py")), "9206"])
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
            for mode, typed in (("ok", False), ("nostate", False), ("typed", True), ("renamed", True)):
                urllib.request.urlopen(f"http://{HOST}/__mode?{mode}", timeout=5)
                await check(ctx, eid, mode, f"http://{HOST}/", typed, checks)
            if es:
                await check(ctx, eid, "real", f"http://elastic:changeme@{es}/", False, checks)
            await ctx.close()
    finally:
        fake.terminate()
    for name, ok in checks.items():
        print("PASS" if ok else "FAIL", name)
    print(f"{sum(checks.values())} of {len(checks)} checks pass")
    sys.exit(0 if checks and all(checks.values()) else 1)


asyncio.run(main())
