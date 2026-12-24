"""Test for the Health tab and for refreshes that partly fail.

    .venv/bin/python tests/health.py                       # fake cluster on 127.0.0.1:9202
    .venv/bin/python tests/health.py --es localhost:9200   # also the real one (docker compose up -d)

The fake cluster (tests/fake_es2.py) changes behaviour with GET /__mode?<name>.
With --es it creates the index "meh-health-test" with a replica that one node
cannot hold, reads the reason in the tab, and deletes the index again.
Exits 1 on any failure.
"""
import argparse
import asyncio
import base64
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent))
from chrome import SCREENSHOTS, app_url, launch  # noqa: E402

HOST = "127.0.0.1:9202"
LINK_HOST = "127.0.0.1:9203"  # its own fake cluster: the parts run at the same time
INDEX = "meh-health-test"


def get(path, host=HOST):
    with urllib.request.urlopen(f"http://{host}{path}", timeout=5) as r:
        return json.loads(r.read())


async def fake_cluster(p, checks):
    ctx, eid = await launch(p, viewport={"width": 1280, "height": 900})
    pg = await ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)[:300]))
    text = lambda sel: pg.locator(sel).inner_text()
    await pg.goto(app_url(eid, f"base_uri=http://{HOST}/"))
    await pg.wait_for_timeout(2500)
    checks["start asks for the cluster state once"] = get("/__counts").get("/_cluster/state") == 1
    checks["nothing asked for the Health tab before it is opened"] = "/_cluster/settings" not in get("/__counts")

    await pg.locator(".tab-health").click()
    await pg.wait_for_timeout(1500)
    checks["the tab opens at the top"] = await pg.evaluate("scrollY") == 0
    checks["healthy: no warnings"] = "Nothing to report" in await text(".uiHealth-warnings")
    checks["healthy: one line without a heading"] = not await pg.locator(".uiHealth-warnings").locator("xpath=../h2").is_visible()
    checks["every icon has a drawing"] = await pg.evaluate("""() => [...document.querySelectorAll('.uiApp-headerMenuItem, .uiApp-headerMenuItem A, .uiThemeToggle, .uiClusterConnect-add, .uiClusterConnect-remove')]
        .every(e => getComputedStyle(e, '::before').maskImage.startsWith('url("data:image/svg'))""")
    checks["healthy: no unassigned section"] = not await pg.locator(".uiHealth-why").is_visible()
    checks["three nodes, one master"] = await pg.locator(".uiHealth-nodes tbody tr").count() == 3 and await pg.locator(".uiHealth-master").count() == 1

    get("/__mode?trouble")
    await pg.wait_for_timeout(11500)
    warn = await text(".uiHealth-warnings")
    checks["header follows the Health tab"] = "yellow (24 of 28)" in await text(".uiHeader-status")
    checks["disk past the flood stage"] = "es-node-3: the disk is 98% full, past the flood stage" in warn
    checks["heap and CPU"] = "heap is at 88%" in warn and "CPU is at 97%" in warn
    checks["new rejections counted"] = "write thread pool has rejected" in warn and "since you opened" in warn
    why = await text(".uiHealth-why")
    checks["reason for the unassigned shard"] = "node does not match index setting" in why and "Not enough disk space." in why
    checks["cluster text is not read as HTML"] = "<b>12gb</b>" in why
    checks["the fourth shard waits for a click"] = await pg.locator(".uiHealth-why button").count() == 1
    await pg.locator(".uiHealth-why button").click()
    await pg.wait_for_timeout(500)
    checks["Explain answers"] = await pg.locator(".uiHealth-why button").count() == 0
    checks["three charts have lines"] = await pg.locator(".uiHealth-plot svg").count() == 3
    await pg.locator(".uiHealth-plot svg").first.scroll_into_view_if_needed()
    await pg.locator(".uiHealth-plot svg").first.hover()
    checks["chart tooltip"] = "per second" in await text(".uiHealth-tip >> nth=0")
    await pg.wait_for_timeout(5500)
    checks["tooltip stays when new data arrives"] = await pg.locator(".uiHealth-tip").first.is_visible()
    await pg.locator(".uiHealth summary").click()
    await pg.wait_for_timeout(300)
    checks["numbers table"] = await pg.locator(".uiHealth-numbers tbody tr").count() >= 3
    await pg.locator(".uiHealth summary").click()
    await pg.screenshot(path=str(SCREENSHOTS / "health.png"), full_page=True)
    await pg.locator(".uiThemeToggle").click()
    await pg.screenshot(path=str(SCREENSHOTS / "health-dark.png"), full_page=True)
    await pg.locator(".uiThemeToggle").click()

    await pg.locator(".uiHealth select").select_option("2000")
    await pg.wait_for_timeout(500)
    before = get("/__counts").get("/_cluster/health")
    await pg.wait_for_timeout(6500)
    checks["every 2 s: three rounds in 6.5 s"] = get("/__counts").get("/_cluster/health") - before == 3

    # another saved cluster that does not answer, with a password that must stay hidden
    await pg.evaluate("""() => { const p = app.services.Preferences.instance(); const l = p.get('app-cluster_list');
        l['http://bob:s3cret@127.0.0.1:9299/'] = {uri: 'http://bob:s3cret@127.0.0.1:9299/', name: 'gone'};
        l['http://localhost:9202/'] = {uri: 'http://localhost:9202/', name: 'second'}; p.set('app-cluster_list', l); }""")
    await pg.locator(".uiHealth-views button").nth(1).click()
    await pg.wait_for_timeout(1500)
    rows = await text(".uiHealth-clusters")
    checks["all clusters: three rows, one without answer"] = await pg.locator(".uiHealth-clusters tbody tr").count() == 3 and "No answer" in rows
    checks["all clusters: no password shown"] = "s3cret" not in await pg.evaluate("document.querySelector('.uiHealth').outerHTML")
    await pg.screenshot(path=str(SCREENSHOTS / "health-all.png"))

    await pg.locator(".tab-overview").click()
    await pg.wait_for_timeout(500)
    before = get("/__counts").get("/_cluster/health")
    await pg.wait_for_timeout(6500)
    checks["no polling while another tab is on show"] = get("/__counts").get("/_cluster/health") == before

    get("/__mode?partial")
    refresh = pg.locator(".uiRefreshButton, .uiSplitButton").last.locator("button, .uiButton").first
    await refresh.click()
    await pg.wait_for_timeout(1500)
    notice = await text(".uiPartialNotice")
    checks["overview: names what failed"] = "_nodes/stats (403)" in notice and "_stats (403)" in notice
    checks["overview: still drawn"] = await pg.locator(".uiNodesView-node, .uiNodesView tbody tr").count() >= 3
    checks["header: health still shown"] = "cluster health: green (28 of 28)" in await text(".uiHeader-status")
    await pg.screenshot(path=str(SCREENSHOTS / "overview-partial.png"))
    await pg.locator(".tab-health").click()
    await pg.locator(".uiHealth-views button").nth(0).click()
    await pg.wait_for_timeout(1500)
    checks["health tab: says there is no permission"] = "no permission" in await text(".uiHealth-notice")
    checks["health tab: does not claim all is fine"] = "Nothing to report" not in await text(".uiHealth-warnings")

    get("/__mode?down")
    await pg.locator(".tab-overview").click()
    await refresh.click()
    await pg.wait_for_timeout(1500)
    checks["everything failed: header says not connected"] = "not connected" in await text(".uiHeader-status")
    get("/__mode?ok")
    await refresh.click()
    await pg.wait_for_timeout(1500)
    checks["and it recovers"] = "cluster health: green" in await text(".uiHeader-status") and await pg.locator(".uiPartialNotice").count() == 0

    await pg.locator(".tab-health").click()
    await pg.locator(".uiHealth-views button").nth(1).click()
    await pg.wait_for_timeout(1500)
    await pg.locator(".uiHealth-clusters tr", has_text="http://localhost:9202/").locator("button").click()
    await pg.wait_for_timeout(2500)
    checks["Open switches cluster"] = await pg.locator(".uiClusterConnect-uri").input_value() == "http://localhost:9202/" and "cluster health: green" in await text(".uiHeader-status")
    before = get("/__counts").get("/_cluster/health")
    await pg.wait_for_timeout(6500)
    checks["the old page stopped polling"] = get("/__counts").get("/_cluster/health") == before

    checks["no script errors"] = errors == []
    if errors:
        print("errors:", errors)
    await ctx.close()


async def link_login(p, checks):
    """The login in an auth_user link must not follow the user to another cluster."""
    ctx, eid = await launch(p)
    pg = await ctx.new_page()
    seen = []
    pg.on("request", lambda r: seen.append(r) if r.url.startswith("http://localhost:9203/") else None)
    await pg.goto(app_url(eid, f"base_uri=http://{LINK_HOST}/&auth_user=u&auth_password=p"))
    await pg.wait_for_timeout(1500)
    await pg.evaluate("""() => { const p = app.services.Preferences.instance(); const l = p.get('app-cluster_list');
        l['http://localhost:9203/'] = {uri: 'http://localhost:9203/', name: 'second'}; p.set('app-cluster_list', l); }""")
    await pg.locator(".tab-health").click()
    await pg.locator(".uiHealth-views button").nth(1).click()
    await pg.wait_for_timeout(1000)
    await pg.locator(".uiHealth-clusters button").click()
    await pg.wait_for_timeout(2000)
    if not (len(seen) > 5 and all("authorization" not in r.headers for r in seen)):
        print("link login:", [(r.method, r.url, r.headers.get("authorization")) for r in seen])
    checks["link login is not sent to another cluster"] = len(seen) > 5 and all("authorization" not in r.headers for r in seen)
    await ctx.close()


async def real_cluster(p, host, checks):
    auth = "Basic " + base64.b64encode(b"elastic:changeme").decode()

    def call(method, path, body=None):
        req = urllib.request.Request(f"http://{host}/{path}", method=method, data=json.dumps(body).encode() if body else None,
                                     headers={"Authorization": auth, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())

    call("PUT", INDEX, {"settings": {"number_of_shards": 1, "number_of_replicas": 1}})
    try:
        ctx, eid = await launch(p, viewport={"width": 1280, "height": 900})
        pg = await ctx.new_page()
        await pg.goto(app_url(eid, f"base_uri=http://elastic:changeme@{host}/"))
        await pg.wait_for_timeout(2500)
        await pg.locator(".tab-health").click()
        await pg.wait_for_timeout(2500)
        for i in range(40):
            call("POST", f"{INDEX}/_doc", {"n": i})
        await pg.wait_for_timeout(6000)
        why = await pg.locator(".uiHealth-why").inner_text()
        checks["real: the reason for the replica"] = INDEX in why and "A copy is already on the node." in why
        node = await pg.locator(".uiHealth-nodes tbody tr").inner_text()
        checks["real: heap, disk, load and shards are filled in"] = "%" in node and "free of" in node and "CPUs" in node and "–" not in node
        checks["real: no failed request"] = await pg.locator(".uiHealth-notice").inner_text() == ""
        await pg.locator(".uiHealth summary").click()
        await pg.wait_for_timeout(300)
        rates = await pg.locator(".uiHealth-numbers tbody tr td:nth-child(2)").all_inner_texts()
        checks["real: the 40 documents show as an indexing rate"] = any(r not in ("–", "0") for r in rates)
        await pg.screenshot(path=str(SCREENSHOTS / "health-real.png"), full_page=True)
        await ctx.close()
    finally:
        call("DELETE", INDEX)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--es", help="host:port of a real cluster with the login elastic / changeme")
    args = ap.parse_args()
    fakes = [subprocess.Popen([sys.executable, str(Path(__file__).with_name("fake_es2.py")), h.split(":")[1]]) for h in (HOST, LINK_HOST)]
    checks = {}
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    try:
        for _ in range(50):
            try:
                get("/")
                get("/", LINK_HOST)
                break
            except Exception:
                time.sleep(0.2)
        async with async_playwright() as p:
            parts = [fake_cluster(p, checks), link_login(p, checks)]
            if args.es:
                parts.append(real_cluster(p, args.es, checks))
            await asyncio.gather(*parts)
    finally:
        for fake in fakes:
            fake.terminate()
    failed = [name for name, ok in checks.items() if not ok]
    for name, ok in checks.items():
        print(("ok   " if ok else "FAIL ") + name)
    print("PASS" if not failed else f"{len(failed)} failed", f"({len(checks)} checks)")
    sys.exit(1 if failed else 0)


asyncio.run(main())
