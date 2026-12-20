"""Test for the JSON editor on the Any Request tab (elasticsearch-head/json-editor.js).

    .venv/bin/python tests/editor.py

Starts tests/fake_es2.py on 127.0.0.1:9202, opens the tab in headless Chrome
and types into the editor like a person would. Exits 1 on any failure.
"""
import asyncio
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
TA = "textarea.jsonEditor-input"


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
            await pg.goto(app_url(eid, f"base_uri=http://{HOST}/"))
            await pg.wait_for_timeout(2500)
            await pg.locator(".tab-request").click()
            await pg.wait_for_timeout(800)

            value = lambda: pg.locator(TA).input_value()
            status = lambda: pg.locator(".uiAnyRequest-jsonErr").inner_text()

            # 1. the saved one-line query is shown indented, coloured, with line numbers
            v = await value()
            checks["default query shown indented"] = v == json.dumps({"query": {"match_all": {}}}, indent=2)
            checks["keys are coloured"] = await pg.locator(".jsonEditor-highlight .jsonEditor-key").count() == 2
            checks["line numbers match the lines"] = await pg.locator(".jsonEditor-gutter div").count() == len(v.split("\n"))
            checks["coloured text equals the typed text"] = (await pg.locator(".jsonEditor-highlight").inner_text()).rstrip("\n") == v
            checks["status says valid"] = "Valid JSON" in await status()

            # 2. typing: brackets and quotes close themselves, Enter indents
            await pg.locator(TA).click()
            await pg.keyboard.press("ControlOrMeta+a")
            await pg.keyboard.press("Backspace")
            await pg.keyboard.type("{")
            checks["{ closes itself"] = await value() == "{}"
            await pg.keyboard.press("Enter")
            checks["Enter between braces opens an indented line"] = await value() == "{\n  \n}"
            await pg.keyboard.type('"size": 5,')
            await pg.keyboard.press("Enter")
            await pg.keyboard.type('"query": {"match_all": {')
            v = await value()
            checks["typed text is valid JSON"] = json.loads(v) == {"size": 5, "query": {"match_all": {}}}
            checks["no doubled quotes or brackets"] = v == '{\n  "size": 5,\n  "query": {"match_all": {}}\n}'
            checks["number is coloured"] = await pg.locator(".jsonEditor-highlight .jsonEditor-number").count() == 1

            # 3. undo still works (edits go through insertText)
            await pg.keyboard.press("ControlOrMeta+z")
            checks["undo changes the text"] = await value() != v
            await pg.keyboard.press("ControlOrMeta+Shift+z")
            checks["redo restores it"] = await value() == v

            # 4. Tab indents
            await pg.keyboard.press("ControlOrMeta+a")
            await pg.keyboard.press("Backspace")
            await pg.keyboard.press("Tab")
            checks["Tab inserts two spaces"] = await value() == "  "

            # 5. a mistake names its line and marks it
            await pg.locator(TA).fill('{\n  "size": 5,\n  "query": oops\n}')
            await pg.wait_for_timeout(200)
            s = await status()
            checks["error names line 3"] = "Line 3" in s
            checks["error line is marked in the gutter"] = (await pg.locator(".jsonEditor-errorLine").inner_text()) == "3"
            SCREENSHOTS.mkdir(parents=True, exist_ok=True)
            await pg.screenshot(path=str(SCREENSHOTS / "editor-error.png"))
            sent = []
            pg.on("request", lambda r: sent.append(r) if r.url.startswith(f"http://{HOST}/") and r.method == "POST" else None)
            await pg.locator(TA).press("ControlOrMeta+Enter")
            await pg.wait_for_timeout(600)
            checks["invalid JSON is not sent"] = len(sent) == 0

            # 6. Format, then Ctrl/Cmd+Enter sends and the answer appears
            await pg.locator(TA).fill('{"query":{"match_all":{}},"size":3}')
            await pg.get_by_role("button", name="Format").click()
            checks["Format indents"] = await value() == json.dumps({"query": {"match_all": {}}, "size": 3}, indent=2)
            await pg.locator(TA).press("ControlOrMeta+Enter")
            await pg.wait_for_timeout(1500)
            checks["Ctrl/Cmd+Enter sends one POST"] = len(sent) == 1 and sent[0].url.endswith("/_search")
            checks["sent body is the query"] = bool(sent) and json.loads(sent[0].post_data or "{}") == {"query": {"match_all": {}}, "size": 3}
            checks["response is shown"] = "Somchai" in await pg.locator(".uiAnyRequest-out").inner_text()
            await pg.screenshot(path=str(SCREENSHOTS / "editor.png"))

            # 7. a history entry loads indented
            await pg.locator(".uiSidebarSection-head").first.click()
            await pg.locator(".uiAnyRequest-history li").first.click()
            await pg.wait_for_timeout(300)
            checks["history entry loads indented"] = "\n" in await value()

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
