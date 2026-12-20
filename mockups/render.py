"""Render mockups/mockup.html to PNGs in dist/mockups/ (1280x800, 2x).
    .venv/bin/python mockups/render.py
"""
import asyncio
import os
from pathlib import Path

from playwright.async_api import async_playwright

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "dist" / "mockups"
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
SHOTS = [("overview", ""), ("indices", ""), ("console", ""), ("console", "dark"), ("overview", "dark")]


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path=CHROME, headless=True)
        pg = await b.new_page(viewport={"width": 1280, "height": 800}, device_scale_factor=2)
        for screen, theme in SHOTS:
            await pg.goto(f"{HERE.as_uri()}/mockup.html?s={screen}&theme={theme}")
            name = f"{screen}{'-dark' if theme else ''}.png"
            await pg.screenshot(path=str(OUT / name))
            print("dist/mockups/" + name)
        await b.close()


asyncio.run(main())
