"""Measure how the website scan handles cookie banners on real sites (manual check, needs network).

Usage: python scripts/cookiemeting.py <output-dir> <url> [<url> ...]

Calls ``_browser.open_pagina`` the way the node does, saves one JPEG per site and prints one JSON
line per site with the total time and what happened to the banner. Judge the images yourself.
"""

import asyncio
import importlib.util
import json
import sys
import time
import types
from pathlib import Path

NODE = Path(__file__).resolve().parents[1] / "src" / "node-types" / "truelime_website_scan"


def laad(naam: str):
    if "scan" not in sys.modules:
        pakket = types.ModuleType("scan")
        pakket.__path__ = [str(NODE)]
        sys.modules["scan"] = pakket
    spec = importlib.util.spec_from_file_location(f"scan.{naam}", NODE / f"{naam}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[f"scan.{naam}"] = module
    spec.loader.exec_module(module)
    return module


async def main() -> None:
    uit = Path(sys.argv[1])
    uit.mkdir(parents=True, exist_ok=True)
    adres = laad("_adres")
    browser = laad("_browser")
    for ruw in sys.argv[2:]:
        url, host = adres.normaliseer(ruw)
        gevonden = await adres.publieke_adressen(host)
        ipv4 = [a for a in gevonden if ":" not in a]
        start = time.monotonic()
        regel = {"url": url}
        try:
            r = await browser.open_pagina(
                url, host=host, host_adres=(ipv4 or gevonden)[0], breedte=1280, hoogte=800, timeout=30.0,
                max_tekst=2000, screenshot=True, verberg_cookiemelding=True,
            )
            regel["cookiemelding"] = r["cookiemelding"]
            if r["screenshot"]:
                (uit / f"{host.removeprefix('www.').split('.')[0]}.jpg").write_bytes(r["screenshot"])
        except browser.BrowserFout as fout:
            regel["fout"] = fout.code
        regel["duur_s"] = round(time.monotonic() - start, 1)
        print(json.dumps(regel), flush=True)


asyncio.run(main())
