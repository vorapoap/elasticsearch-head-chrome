"""Start headless Google Chrome with this repo loaded as an unpacked extension.

Branded Chrome (137 and later) ignores --load-extension, so the extension is
loaded over the DevTools protocol instead (Extensions.loadUnpacked), which
needs --enable-unsafe-extension-debugging. Playwright talks to Chrome over a
pipe, which that command requires.

Set CHROME to use another binary.
"""
import atexit
import os
import shutil
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
SCREENSHOTS = REPO / "dist" / "screenshots"


async def launch(playwright, viewport=None, extra_args=()):
    """Return (context, extension_id)."""
    profile = tempfile.mkdtemp(prefix="meh-profile-")
    ctx = await playwright.chromium.launch_persistent_context(
        profile,
        executable_path=CHROME,
        headless=True,
        viewport=viewport,
        args=["--enable-unsafe-extension-debugging", *extra_args],
        ignore_default_args=["--disable-extensions"],
    )
    # A fresh profile per launch; delete it when the browser closes, or a day of
    # test runs leaves a hundred of them in the temp folder.
    # At exit as well: on "close" Chrome may still be writing to the folder.
    ctx.on("close", lambda *_: shutil.rmtree(profile, ignore_errors=True))
    atexit.register(shutil.rmtree, profile, ignore_errors=True)
    session = await ctx.browser.new_browser_cdp_session()
    result = await session.send("Extensions.loadUnpacked", {"path": str(REPO)})
    return ctx, result["id"]


def app_url(extension_id, query=""):
    url = f"chrome-extension://{extension_id}/elasticsearch-head/index.html"
    return url + ("?" + query if query else "")
