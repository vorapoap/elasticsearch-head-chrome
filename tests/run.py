"""End-to-end login test: loads the extension in headless Chrome and connects
to a cluster that requires Basic elastic:changeme.

    .venv/bin/python tests/run.py               # starts tests/fake_es.py on :9201
    .venv/bin/python tests/run.py --es localhost:9200   # real cluster (docker compose up -d)

Three cases:
  url     base_uri=http://elastic:changeme@HOST/      (the 0.4.4 fix)
  params  base_uri=http://HOST/&auth_user=...&auth_password=...
  none    base_uri=http://HOST/                       (must fail: proves the check bites)

For each case it checks that every request to HOST carries the right
Authorization header, that no request URL holds the password, that the
cluster loads (status line shows the health), and that the status line
never showed the password. Exits 1 on any failure.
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

USER, PASSWORD = "elastic", "changeme"
GOOD = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()

# Records every text the status line ever shows, not only the last one.
WATCH_STATUS = """
window.__statusSeen = [];
new MutationObserver(() => {
  const el = document.querySelector('.uiHeader-status');
  if (el && el.innerText && window.__statusSeen.at(-1) !== el.innerText) window.__statusSeen.push(el.innerText);
}).observe(document, {subtree: true, childList: true, characterData: true});
"""


def wait_for(host, timeout=60):
    end = time.time() + timeout
    while time.time() < end:
        try:
            urllib.request.urlopen(f"http://{host}/", timeout=2)
            return
        except urllib.error.HTTPError:
            return  # 401 still means it is up
        except Exception:
            time.sleep(0.5)
    raise SystemExit(f"{host} did not answer within {timeout}s")


async def run_case(ctx, eid, host, name, query, expect_auth):
    page = await ctx.new_page()
    await page.add_init_script(WATCH_STATUS)
    seen = []
    # Only requests to the cluster itself; the extension page's own URL
    # carries the host (and maybe the password) in its query string.
    page.on("request", lambda r: seen.append(r) if r.url.startswith(f"http://{host}/") else None)
    page.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
    await page.goto(app_url(eid, query))
    await page.wait_for_timeout(5000)

    statuses = await page.evaluate("window.__statusSeen")
    final = await page.evaluate("(document.querySelector('.uiHeader-status')||{}).innerText || ''")
    # r.headers, not all_headers(): against a real cluster an unauthenticated
    # request gets a Basic challenge that headless Chrome leaves pending, and
    # all_headers() would wait for a response that never comes.
    headers = [r.headers.get("authorization") for r in seen]
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    await page.screenshot(path=str(SCREENSHOTS / f"test-{name}.png"))
    await page.close()

    checks = {
        "requests sent": len(seen) > 0,
        "password not in any request URL": all(PASSWORD not in r.url for r in seen),
        "password never shown in status line": all(PASSWORD not in s for s in statuses + [final]),
    }
    if expect_auth:
        checks["every request has Basic elastic:changeme"] = bool(headers) and all(h == GOOD for h in headers)
        checks["cluster loaded (status shows health)"] = "cluster health" in final.lower()
    else:
        checks["no Authorization header sent"] = all(h is None for h in headers)
        checks["cluster did not load"] = "cluster health" not in final.lower()
    return {"case": name, "requests": len(seen), "final_status": final, "status_history": statuses, "checks": checks}


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--es", help="host:port of a running cluster; default starts tests/fake_es.py on 127.0.0.1:9201")
    args = ap.parse_args()

    fake = None
    host = args.es
    if not host:
        host = "127.0.0.1:9201"
        log = SCREENSHOTS.parent / "fake_es.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        fake = subprocess.Popen([sys.executable, str(Path(__file__).with_name("fake_es.py")), "9201", str(log)])
    try:
        wait_for(host)
        cases = [
            ("url", f"base_uri=http://{USER}:{PASSWORD}@{host}/", True),
            ("params", f"base_uri=http://{host}/&auth_user={USER}&auth_password={PASSWORD}", True),
            ("none", f"base_uri=http://{host}/", False),
        ]
        results = []
        async with async_playwright() as p:
            for name, query, expect in cases:
                # A fresh browser per case: auth_user is applied with $.ajaxSetup and
                # the cluster list is kept in storage, so cases must not share state.
                ctx, eid = await launch(p)
                try:
                    results.append(await run_case(ctx, eid, host, name, query, expect))
                finally:
                    await ctx.close()
    finally:
        if fake:
            fake.terminate()

    print(json.dumps(results, indent=1))
    failed = [(r["case"], c) for r in results for c, ok in r["checks"].items() if not ok]
    for case, check in failed:
        print(f"FAIL {case}: {check}")
    print("PASS" if not failed else f"{len(failed)} check(s) failed", f"against {host}")
    sys.exit(1 if failed else 0)


asyncio.run(main())
