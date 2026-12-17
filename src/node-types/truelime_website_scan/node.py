"""Website scan: content, a screenshot and a few checks of one public web page.

The node only reads. It never follows instructions found in a page: everything it returns is data
for a later step, which must treat it as untrusted text.
"""

import base64
import re
import time
from typing import Any
from urllib.parse import urlsplit

from limescape_plugin_sdk import NodeContext, NodeInput

from . import _adres, _bewijs, _browser

AI_CRAWLERS = ("GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "PerplexityBot", "Google-Extended", "CCBot")
BEVEILIGINGSHEADERS = ("strict-transport-security", "content-security-policy", "x-content-type-options")
MAX_ROBOTS = 200_000
VERSIE_RE = re.compile(r"\d+(?:\.\d+){0,3}")


def _param(inp: NodeInput, naam: str, standaard: Any = None):
    waarde = inp.input_data.get(naam)
    return waarde if waarde not in (None, "") else inp.param(naam, standaard)


def _getal(inp: NodeInput, naam: str, standaard: int, laag: int, hoog: int) -> int:
    try:
        waarde = int(_param(inp, naam, standaard))
    except (TypeError, ValueError):
        return standaard
    return max(laag, min(hoog, waarde))


def _kenmerk(waarde) -> str:
    """An optional token appended to the browser's user agent, e.g. ``TrueLimeWebsiteScan/0.2 (+https://...)``.

    Only printable ASCII without line breaks, at most 120 characters: it ends up in an HTTP header.
    """
    if not isinstance(waarde, str):
        return ""
    schoon = "".join(teken for teken in waarde if 32 <= ord(teken) < 127).strip()
    return schoon[:120]


def _ja(waarde) -> bool:
    if isinstance(waarde, bool):
        return waarde
    return str(waarde if waarde is not None else "").strip().lower() in ("true", "1", "ja", "yes")


def _fout(url: str, code: str, melding: str, start: float) -> dict:
    return {
        "ok": False,
        "url": url,
        "eind_url": None,
        "status_code": None,
        "fout": {"code": code, "melding": melding},
        "pagina": None,
        "controles": None,
        "screenshot": None,
        "cookiemelding": None,
        "duur_ms": int((time.monotonic() - start) * 1000),
    }


def geblokkeerde_crawlers(robots: str) -> list[str]:
    """AI crawlers that robots.txt keeps out of the whole site (``Disallow: /``)."""
    groepen: list[tuple[list[str], list[str]]] = []
    agents: list[str] = []
    regels: list[str] = []
    for regel in robots.splitlines():
        sleutel, _, waarde = regel.split("#", 1)[0].partition(":")
        sleutel, waarde = sleutel.strip().lower(), waarde.strip()
        if sleutel == "user-agent":
            if regels:
                groepen.append((agents, regels))
                agents, regels = [], []
            agents.append(waarde.lower())
        elif sleutel in ("disallow", "allow") and agents:
            regels.append(f"{sleutel}:{waarde}")
    if agents:
        groepen.append((agents, regels))
    dicht = []
    for crawler in AI_CRAWLERS:
        eigen = [r for a, r in groepen if crawler.lower() in a]
        gekozen = eigen or [r for a, r in groepen if "*" in a]
        if any("disallow:/" in r and "allow:/" not in r for r in gekozen):
            dicht.append(crawler)
    return dicht


async def _tekstbestand(ctx: NodeContext, url: str) -> str | None:
    """The text of a small text file on the site, or None when it is missing or not text."""
    try:
        antwoord = await ctx.http.request("GET", url, headers={"User-Agent": "truelime-website-scan"}, timeout=10)
    except Exception:  # noqa: BLE001 - a failed check is reported as unknown, not as an error
        return None
    soort = (antwoord.header("content-type") or "").lower()
    if antwoord.status != 200 or "html" in soort:
        return None
    return antwoord.text[:MAX_ROBOTS]


async def _controles(ctx: NodeContext, url: str, resultaat: dict, doe_bestanden: bool) -> tuple[dict, str | None]:
    delen = urlsplit(resultaat["eind_url"] or url)
    basis = f"{delen.scheme}://{delen.netloc}"
    headers = resultaat["headers"]
    generator = resultaat["pagina"].get("generator") or ""
    versie = VERSIE_RE.search(generator)
    controles: dict[str, Any] = {
        "https": delen.scheme == "https",
        "beveiligingsheaders": {naam: naam in headers for naam in BEVEILIGINGSHEADERS},
        "cms": generator or None,
        "cms_versie": versie.group(0) if versie else None,
        "robots_txt": None,
        "llms_txt": None,
    }
    robots = None
    if doe_bestanden:
        robots = await _tekstbestand(ctx, basis + "/robots.txt")
        controles["robots_txt"] = {
            "aanwezig": robots is not None,
            "ai_crawlers_geblokkeerd": geblokkeerde_crawlers(robots) if robots else [],
            "sitemap_genoemd": bool(robots) and "sitemap:" in robots.lower(),
        }
        controles["llms_txt"] = {"aanwezig": await _tekstbestand(ctx, basis + "/llms.txt") is not None}
    return controles, robots


async def execute(ctx: NodeContext, inp: NodeInput):
    start = time.monotonic()
    ruw = _param(inp, "url")
    toon = ruw.strip()[:200] if isinstance(ruw, str) else ""
    try:
        url, host = _adres.normaliseer(ruw)
        gevonden = await _adres.publieke_adressen(host)
    except _adres.AdresFout as fout:
        ctx.trace.event("website_scan", {"status": fout.code})
        yield {inp.output_key: _fout(toon, fout.code, fout.melding, start)}
        return

    breedte = _getal(inp, "viewport_width", 1280, 320, 1920)
    hoogte = _getal(inp, "viewport_height", 800, 320, 1600)
    ipv4 = [adres for adres in gevonden if ":" not in adres]
    try:
        resultaat = await _browser.open_pagina(
            url,
            host=host,
            host_adres=(ipv4 or gevonden)[0],
            breedte=breedte,
            hoogte=hoogte,
            timeout=float(_getal(inp, "timeout", 30, 5, 60)),
            max_tekst=_getal(inp, "max_text", 12000, 500, 50000),
            screenshot=_ja(_param(inp, "screenshot", True)),
            verberg_cookiemelding=_ja(_param(inp, "hide_cookie_banner", True)),
            kenmerk=_kenmerk(_param(inp, "scanner_id", "")),
        )
    except _browser.BrowserFout as fout:
        ctx.trace.event("website_scan", {"status": fout.code})
        yield {inp.output_key: _fout(url, fout.code, fout.melding, start)}
        return

    status = resultaat["status"]
    beeld = resultaat["screenshot"]
    controles, robots = await _controles(ctx, url, resultaat, _ja(_param(inp, "checks", True)))
    ruw = resultaat.get("bewijs") or {}
    uitvoer = {
        "ok": status is None or 200 <= status < 400,
        "url": url,
        "eind_url": resultaat["eind_url"],
        "status_code": status,
        "fout": None,
        "volledig_geladen": resultaat["volledig_geladen"],
        "pagina": resultaat["pagina"],
        "controles": controles,
        # Traces of the platform (names and shapes, no values). Deliberately outside `pagina` and
        # `controles`: those two go to the agent's prompt, this is for the consumer's own rules.
        "cms_bewijs": _bewijs.maak(
            generator=resultaat["pagina"].get("generator") or "",
            response_headers=resultaat["headers"],
            cookies=ruw.get("cookies"),
            urls=ruw.get("urls"),
            markers=ruw.get("markers"),
            robots=robots,
        ),
        "screenshot": None,
        "cookiemelding": resultaat.get("cookiemelding"),
        "geblokkeerde_verzoeken": resultaat["geblokkeerde_verzoeken"],
    }
    if beeld:
        uitvoer["screenshot"] = {
            "content_type": "image/jpeg",
            "breedte": breedte,
            "hoogte": hoogte,
            "base64": base64.b64encode(beeld).decode("ascii"),
        }
    uitvoer["duur_ms"] = int((time.monotonic() - start) * 1000)
    ctx.trace.event("website_scan", {"status": "success", "status_code": status})
    yield {inp.output_key: uitvoer}
