"""The browser part, kept in one function so it can be replaced by ``ctx.browser`` later.

The platform ships a Chromium that belongs to exactly ``playwright==1.52.0`` and does not pass
``PLAYWRIGHT_BROWSERS_PATH`` to a node, so the bundle pins that version and sets the variable.
"""

import os

from ._adres import Poort

PLATFORM_BROWSERS = "/ms-playwright"
MAX_SCREENSHOT_BYTES = 2 * 1024 * 1024

# Runs in the page. It only reads; the result is capped again in Python.
LEES_PAGINA = """
(max) => {
  const kort = (t, n) => (t || '').replace(/\\s+/g, ' ').trim().slice(0, n);
  const lijst = (sel, n, len) => Array.from(document.querySelectorAll(sel))
    .map((el) => kort(el.innerText || el.textContent, len)).filter(Boolean).slice(0, n);
  const meta = (naam) => {
    const el = document.querySelector('meta[name="' + naam + '" i]');
    return el ? kort(el.getAttribute('content'), 300) : '';
  };
  const hoofd = document.querySelector('main') || document.body;
  const beelden = Array.from(document.images);
  return {
    titel: kort(document.title, 300),
    taal: kort(document.documentElement.getAttribute('lang'), 20),
    beschrijving: meta('description'),
    generator: meta('generator'),
    h1: lijst('h1', 5, 200),
    h2: lijst('h2', 20, 200),
    menu: lijst('nav a', 40, 80),
    tekst: hoofd
      ? (hoofd.innerText || '').replace(/[ \\t]+/g, ' ').replace(/\\n{3,}/g, '\\n\\n').trim().slice(0, max)
      : '',
    zoekfunctie: !!document.querySelector(
      'input[type=search], [role=search], form[action*=zoek i], form[action*=search i], input[name=q], input[name=s]'),
    afbeeldingen: beelden.length,
    afbeeldingen_zonder_alt: beelden.filter((img) => !img.hasAttribute('alt')).length,
    heeft_main: !!document.querySelector('main'),
    json_ld: document.querySelectorAll('script[type="application/ld+json"]').length,
  };
}
"""


# Known consent layers are hidden for the screenshot. Nothing is clicked, so no consent is given.
VERBERG_COOKIEMELDING = """
#CybotCookiebotDialog, #CybotCookiebotDialogBodyUnderlay, #onetrust-consent-sdk, .onetrust-pc-dark-filter,
#cookiescript_injected, #cookiescript_injected_wrapper, #cookiescript_injected_fsd, #usercentrics-root,
#usercentrics-cmp-ui, #didomi-host, .didomi-popup-open-ios, #cookie-law-info-bar, .cky-consent-container,
.cky-overlay, #cmplz-cookiebanner-container, .cmplz-cookiebanner, #truste-consent-track, .cc-window, .cc-banner,
#cookie-notice, #cookieConsent, #cookie-consent, #cookiebanner, #cookie-banner, .cookie-banner, .cookiebanner,
.cookie-consent, .cookie-notice, #iubenda-cs-banner, .osano-cm-window, #sp-cc, .fc-consent-root,
#hs-eu-cookie-confirmation, #ccc, #ccc-overlay, .klaro .cookie-modal, .klaro .cookie-notice
{ display: none !important; visibility: hidden !important; }
html, body { overflow: auto !important; }
"""


class BrowserFout(Exception):
    """A failed browser call. ``code`` follows the codes of the proposed ``ctx.browser``."""

    def __init__(self, code: str, melding: str) -> None:
        super().__init__(melding)
        self.code = code
        self.melding = melding


async def open_pagina(
    url: str,
    *,
    host: str,
    host_adres: str,
    breedte: int,
    hoogte: int,
    timeout: float,
    max_tekst: int,
    screenshot: bool,
    verberg_cookiemelding: bool = True,
) -> dict:
    """Open ``url`` in a fresh Chromium and return status, content and an optional JPEG screenshot.

    ``host_adres`` is the address the host was checked against. Chromium is pinned to it, so the
    page cannot be moved to another address between the check and the visit.
    """
    try:
        from playwright.async_api import Error as PlaywrightError
        from playwright.async_api import TimeoutError as PlaywrightTimeout
        from playwright.async_api import async_playwright
    except ImportError:
        raise BrowserFout("browser_unavailable", "Playwright is niet beschikbaar in deze omgeving.") from None

    if "PLAYWRIGHT_BROWSERS_PATH" not in os.environ and os.path.isdir(PLATFORM_BROWSERS):
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = PLATFORM_BROWSERS

    poort = Poort()
    vast = f"[{host_adres}]" if ":" in host_adres else host_adres
    geblokkeerd = 0

    async def bewaak(route):
        nonlocal geblokkeerd
        if await poort.toegestaan(route.request.url):
            await route.continue_()
        else:
            geblokkeerd += 1
            await route.abort("blockedbyclient")

    try:
        async with async_playwright() as speler:
            try:
                browser = await speler.chromium.launch(
                    headless=True,
                    args=["--disable-dev-shm-usage", f"--host-resolver-rules=MAP {host} {vast}"]
                )
            except PlaywrightError:
                raise BrowserFout("browser_unavailable", "Chromium kon niet worden gestart.") from None
            try:
                context = await browser.new_context(
                    viewport={"width": breedte, "height": hoogte},
                    locale="nl-NL",
                    accept_downloads=False,
                    service_workers="block",
                )
                context.set_default_timeout(timeout * 1000)
                await context.route("**/*", bewaak)
                # A routed WebSocket that is never connected to its server stays inside the browser.
                await context.route_web_socket("**/*", lambda ws: None)
                page = await context.new_page()
                page.on("dialog", lambda dialog: dialog.dismiss())
                op_tijd = True
                try:
                    antwoord = await page.goto(url, wait_until="load", timeout=timeout * 1000)
                except PlaywrightTimeout:
                    # A page that keeps loading still has content worth reading.
                    antwoord, op_tijd = None, False
                    if page.url in ("", "about:blank"):
                        raise BrowserFout("timeout", "De pagina reageerde niet op tijd.") from None
                except PlaywrightError:
                    raise BrowserFout("navigation_failed", "De pagina kon niet worden geopend.") from None
                if not await poort.toegestaan(page.url):
                    raise BrowserFout("blocked", "De pagina verwijst door naar een niet-publiek adres.")
                await page.wait_for_timeout(800)
                try:
                    pagina = await page.evaluate(LEES_PAGINA, max_tekst)
                except PlaywrightError:
                    raise BrowserFout("navigation_failed", "De pagina kon niet worden gelezen.") from None
                beeld = None
                if screenshot:
                    try:
                        if verberg_cookiemelding:
                            await page.add_style_tag(content=VERBERG_COOKIEMELDING)
                            await page.wait_for_timeout(200)
                        beeld = await page.screenshot(type="jpeg", quality=70, full_page=False, timeout=15000)
                    except PlaywrightError:
                        beeld = None
                    if beeld is not None and len(beeld) > MAX_SCREENSHOT_BYTES:
                        beeld = None
                return {
                    "status": antwoord.status if antwoord is not None else None,
                    "eind_url": page.url,
                    "volledig_geladen": op_tijd,
                    "headers": dict(antwoord.headers) if antwoord is not None else {},
                    "pagina": pagina,
                    "screenshot": beeld,
                    "geblokkeerde_verzoeken": geblokkeerd,
                }
            finally:
                await browser.close()
    except BrowserFout:
        raise
    except Exception:  # noqa: BLE001 - never pass browser internals on to the flow
        raise BrowserFout("navigation_failed", "De browser gaf een onverwachte fout.") from None
