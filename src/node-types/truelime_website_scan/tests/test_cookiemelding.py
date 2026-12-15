"""The consent-layer cleanup, in a real Chromium against local test pages (no network).

Skipped when Playwright or its Chromium is not installed.
"""

import time
from pathlib import Path

import pytest
from limescape_plugin_sdk.loader import load_node_module

NODE_DIR = Path(__file__).resolve().parents[1]
node = load_node_module(NODE_DIR, NODE_DIR.name)
browser_module = node._browser

async_api = pytest.importorskip("playwright.async_api")

ADRES = "https://consent.test/"

KNOPPEN = """
<script>
  window.klik = [];
  function weg(naam) { window.klik.push(naam); document.getElementById('laag').remove(); }
</script>
"""


@pytest.fixture
async def pagina():
    """Open HTML in a fresh Chromium with the start CSS, as ``open_pagina`` does."""
    async with async_api.async_playwright() as speler:
        try:
            browser = await speler.chromium.launch(headless=True)
        except async_api.Error:
            pytest.skip("Chromium for Playwright is not installed")
        context = await browser.new_context(viewport={"width": 1280, "height": 800})
        await context.add_init_script(script=browser_module.CSS_BIJ_START)

        async def open_html(html: str):
            page = await context.new_page()
            await page.route(ADRES, lambda route: route.fulfill(body=html, content_type="text/html"))
            await page.route("**/*", lambda route: route.abort() if route.request.url != ADRES else route.fallback())
            await page.goto(ADRES)
            return page

        yield open_html
        await browser.close()


def html(lichaam: str) -> str:
    return f"<!doctype html><html><head>{KNOPPEN}</head><body><main><h1>Welkom</h1></main>{lichaam}</body></html>"


async def test_page_without_banner_is_left_alone(pagina):
    page = await pagina(html(""))
    assert await browser_module.ruim_cookiemelding_op(page) == "geen"


async def test_known_platform_is_hidden_without_clicking(pagina):
    page = await pagina(html("""
      <div id="CybotCookiebotDialog" style="position:fixed;bottom:0;left:0;right:0;height:200px">
        Wij gebruiken cookies <button onclick="weg('weigeren')">Weigeren</button></div>"""))
    assert await browser_module.ruim_cookiemelding_op(page) == "verborgen"
    assert await page.evaluate("getComputedStyle(document.getElementById('CybotCookiebotDialog')).display") == "none"
    assert await page.evaluate("window.klik") == []


async def test_unknown_banner_is_rejected_not_accepted(pagina):
    page = await pagina(html("""
      <div id="laag" style="position:fixed;bottom:0;left:0;right:0;height:200px;background:#fff">
        Wij gebruiken cookies om de site te verbeteren.
        <button onclick="weg('accepteren')">Alles accepteren</button>
        <button onclick="weg('weigeren')">Alleen noodzakelijke cookies</button></div>"""))
    assert await browser_module.ruim_cookiemelding_op(page) == "geweigerd"
    assert await page.evaluate("window.klik") == ["weigeren"]


@pytest.mark.parametrize(
    ("weiger", "accepteer"),
    [("Alle cookies afwijzen", "Alle cookies toestaan"), ("Nee, liever niet", "Akkoord")],
)
async def test_reject_wordings_from_real_sites_are_recognised(pagina, weiger, accepteer):
    # hva.nl and umcutrecht.nl (December 2026): without these wordings the layer was not found at all.
    page = await pagina(html(f"""
      <div id="laag" style="position:fixed;top:20%;left:20%;width:600px;height:240px;background:#fff">
        Deze website gebruikt cookies.
        <button onclick="weg('details')">Details tonen en zelf aanpassen</button>
        <button onclick="weg('weigeren')">{weiger}</button>
        <button onclick="weg('accepteren')">{accepteer}</button></div>"""))
    assert await browser_module.ruim_cookiemelding_op(page) == "geweigerd"
    assert await page.evaluate("window.klik") == ["weigeren"]


async def test_banner_without_reject_button_is_hidden_never_accepted(pagina):
    # The scanner never gives consent on anyone's behalf: no reject button means hide, not accept.
    page = await pagina(html("""
      <div id="laag" style="position:fixed;top:0;left:0;right:0;height:200px;background:#fff">
        Deze website gebruikt cookies. <button onclick="weg('akkoord')">Akkoord</button></div>"""))
    assert await browser_module.ruim_cookiemelding_op(page) == "weggehaald"
    assert await page.evaluate("window.klik") == []
    assert await page.evaluate("getComputedStyle(document.getElementById('laag')).display") == "none"


async def test_banner_in_shadow_dom_with_design_system_buttons(pagina):
    page = await pagina(html("""
      <site-consent id="laag" style="position:fixed;inset:0;display:block"></site-consent>
      <script>
        customElements.define('xyz-button', class extends HTMLElement {
          constructor() {
            super();
            this.attachShadow({mode: 'open'}).innerHTML = '<button><slot></slot></button>';
            this.shadowRoot.querySelector('button').addEventListener('click', () => weg(this.textContent.trim()));
          }
        });
        document.getElementById('laag').attachShadow({mode: 'open'}).innerHTML =
          '<section>Hej! Je hebt controle over je eigen cookies.' +
          '<xyz-button>Accepteer</xyz-button><xyz-button>Weiger</xyz-button></section>';
      </script>"""))
    assert await browser_module.ruim_cookiemelding_op(page) == "geweigerd"
    assert await page.evaluate("window.klik") == ["Weiger"]


async def test_site_backdrop_around_hidden_known_platform_is_cleared_by_rejecting(pagina):
    page = await pagina(html("""
      <div id="laag" style="position:fixed;inset:0;z-index:60">
        <div style="position:absolute;inset:0;background:rgba(0,0,0,.4)"></div>
        <div id="CybotCookiebotDialog">Cookies
          <button onclick="weg('weigeren')">Weigeren</button><button onclick="weg('ok')">Accepteren</button></div>
      </div>"""))
    assert await browser_module.ruim_cookiemelding_op(page) == "geweigerd"
    assert await page.evaluate("window.klik") == ["weigeren"]


async def test_banner_that_does_not_go_away_is_hidden_and_links_are_not_followed(pagina):
    page = await pagina(html("""
      <div id="vast" style="position:fixed;bottom:0;left:0;right:0;height:200px;background:#fff">
        Wij gebruiken cookies.
        <a href="/privacy">Weigeren</a>
        <button onclick="window.klik.push('ok')">Accepteren</button></div>"""))
    assert await browser_module.ruim_cookiemelding_op(page, budget=2.5) == "weggehaald"
    assert page.url == ADRES
    assert await page.evaluate("getComputedStyle(document.getElementById('vast')).display") == "none"
    assert await page.evaluate("window.klik") == []


async def test_cleanup_stays_within_its_budget(pagina):
    page = await pagina(html("""
      <div style="position:fixed;bottom:0;left:0;right:0;height:200px;background:#fff">
        Cookies <button onclick="">Weigeren</button><button onclick="">Accepteren</button></div>"""))
    start = time.monotonic()
    await browser_module.ruim_cookiemelding_op(page, budget=1.0)
    assert time.monotonic() - start < 2.5
