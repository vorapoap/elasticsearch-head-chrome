"""End-to-end login test: loads the extension in headless Chrome and connects
to a cluster that requires Basic elastic:changeme.

    .venv/bin/python tests/run.py               # starts tests/fake_es.py on :9201
    .venv/bin/python tests/run.py --es localhost:9200   # real cluster (docker compose up -d)

Five cases:
  url          base_uri=http://elastic:changeme@HOST/      (the 0.4.4 fix)
  params       base_uri=http://HOST/&auth_user=...&auth_password=...
  none         base_uri=http://HOST/      -> "login needed" + connect form, then
                                             logging in through the form loads the cluster
  badlogin     wrong password in the URL  -> "not accepted" form
  unreachable  nothing listens there      -> "Add your first cluster" form

For the cases with a login it checks that every request to HOST carries the
right Authorization header, that no request URL holds the password, that the
cluster loads (status line shows the health), and that the status line never
showed the password. For the others it checks that the form appears and that
only the one login probe went out (a plain request without a login would make
Chrome show its own sign-in box). Exits 1 on any failure.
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


async def run_case(ctx, eid, host, name, query, expect):
    page = await ctx.new_page()
    await page.add_init_script(WATCH_STATUS)
    seen = []
    # Only requests to the cluster itself; the extension page's own URL
    # carries the host (and maybe the password) in its query string.
    page.on("request", lambda r: seen.append(r) if r.url.startswith(f"http://{host}/") else None)
    page.on("dialog", lambda d: asyncio.ensure_future(d.dismiss()))
    await page.goto(app_url(eid, query))
    await page.wait_for_timeout(5000)

    async def snapshot():
        return {
            "final": await page.evaluate("(document.querySelector('.uiHeader-status')||{}).innerText || ''"),
            "card": await page.evaluate("(document.querySelector('.uiConnectCard h2')||{}).innerText || ''"),
        }

    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    first = await snapshot()
    # r.headers, not all_headers(): a request left pending by a Basic challenge
    # never gets a response, and all_headers() would wait for it forever.
    headers = [r.headers.get("authorization") for r in seen]
    await page.screenshot(path=str(SCREENSHOTS / f"test-{name}.png"))
    checks = {"password not in any request URL": all(PASSWORD not in r.url for r in seen)}

    if expect == "loads":
        checks["requests sent"] = len(seen) > 0
        checks["every request has Basic elastic:changeme"] = bool(headers) and all(h == GOOD for h in headers)
        checks["cluster loaded (status shows health)"] = "cluster health: " in first["final"] and "not connected" not in first["final"]
        checks["no connect form"] = first["card"] == ""
    else:
        title = {"login": "needs a login", "badlogin": "not accepted", "unreachable": "first cluster"}[expect]
        checks[f"connect form says '{title}'"] = title in first["card"]
        checks["only the login probe was sent"] = len(seen) == 1
        if expect != "unreachable":
            checks["status line says login needed"] = "login needed" in first["final"]
        if expect == "login":
            # Log in through the form; the page reloads the app in place.
            before = len(seen)
            await page.fill(".uiConnectCard [name=username]", USER)
            await page.fill(".uiConnectCard [name=password]", PASSWORD)
            await page.click(".uiConnectCard-submit")
            await page.wait_for_timeout(5000)
            after = await snapshot()
            later = [r.headers.get("authorization") for r in seen[before:]]
            await page.screenshot(path=str(SCREENSHOTS / f"test-{name}-after-login.png"))
            checks["after form login: cluster loaded"] = "cluster health: " in after["final"] and "not connected" not in after["final"]
            checks["after form login: every request has the header"] = bool(later) and all(h == GOOD for h in later)
            checks["after form login: form gone"] = after["card"] == ""
            first["after_login"] = after

    statuses = await page.evaluate("window.__statusSeen")
    checks["password never shown in status line"] = all(PASSWORD not in x for x in statuses + [first["final"]])
    await page.close()
    return {"case": name, "requests": len(seen), **first, "status_history": statuses, "checks": checks}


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
        dead = "127.0.0.1:9299"  # nothing listens here
        cases = [
            ("url", host, f"base_uri=http://{USER}:{PASSWORD}@{host}/", "loads"),
            ("params", host, f"base_uri=http://{host}/&auth_user={USER}&auth_password={PASSWORD}", "loads"),
            ("none", host, f"base_uri=http://{host}/", "login"),
            ("badlogin", host, f"base_uri=http://{USER}:wrong@{host}/", "badlogin"),
            ("unreachable", dead, f"base_uri=http://{dead}/", "unreachable"),
        ]
        results = []
        async with async_playwright() as p:
            for name, case_host, query, expect in cases:
                # A fresh browser per case: auth_user is applied with $.ajaxSetup and
                # the cluster list is kept in storage, so cases must not share state.
                ctx, eid = await launch(p)
                try:
                    results.append(await run_case(ctx, eid, case_host, name, query, expect))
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
