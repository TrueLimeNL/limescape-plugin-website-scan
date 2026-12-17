"""The browser part, kept in one function so it can be replaced by ``ctx.browser`` later.

The platform ships a Chromium that belongs to exactly ``playwright==1.52.0`` and does not pass
``PLAYWRIGHT_BROWSERS_PATH`` to a node, so the bundle pins that version and sets the variable.
"""

import asyncio
import json
import os
import re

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

# Runs in the page, only reads. Returns the addresses of assets (scripts, styles, images), not of links,
# and the names of a few platform markers. _bewijs.py reduces them to shapes; no values leave the node.
LEES_BEWIJS = """
() => {
  const urls = [];
  const voeg = (u) => { if (u && urls.length < 400) urls.push(u); };
  document.querySelectorAll('script[src]').forEach((el) => voeg(el.src));
  document.querySelectorAll(
    'link[href][rel~=stylesheet], link[href][rel~=preload], link[href][rel~=modulepreload], link[href][rel~=icon]',
  ).forEach((el) => voeg(el.href));
  document.querySelectorAll('img[src], source[src], video[poster]')
    .forEach((el) => voeg(el.currentSrc || el.src || el.poster));
  document.querySelectorAll('img[srcset], source[srcset]').forEach((el) => {
    const eerste = (el.getAttribute('srcset') || '').split(',')[0].trim().split(/\\s+/)[0];
    if (eerste) { try { voeg(new URL(eerste, document.baseURI).href); } catch (e) { /* not a URL */ } }
  });
  const markers = [];
  if (document.querySelector('script[data-drupal-selector="drupal-settings-json"]')) {
    markers.push('drupal-settings-json');
  }
  if (typeof window.drupalSettings !== 'undefined') markers.push('drupalSettings');
  if (document.querySelector('[class*="uskinned" i], [class*="uSkinned"]')) markers.push('uskinned');
  if (document.querySelector('[contentful-entry-id]')) markers.push('contentful-entry-id');
  return { urls, markers };
}
"""


# Selectors of known consent platforms. Their layers, overlays and scroll locks are hidden with
# CSS that is added before the page's own scripts run, so a layer that appears late is hidden too.
BEKENDE_MELDINGEN = (
    # Cookiebot
    "#CybotCookiebotDialog", "#CybotCookiebotDialogBodyUnderlay",
    # OneTrust
    "#onetrust-consent-sdk", ".onetrust-pc-dark-filter", "#onetrust-banner-sdk",
    # Usercentrics
    "#usercentrics-root", "#usercentrics-cmp-ui",
    # Didomi
    "#didomi-host", ".didomi-popup-open-ios",
    # CookieYes and CookieLawInfo
    "#cookie-law-info-bar", ".cky-consent-container", ".cky-overlay", ".cky-modal", "#cliSettingsPopup",
    # Complianz
    "#cmplz-cookiebanner-container", ".cmplz-cookiebanner", ".cmplz-soft-cookiewall",
    # consentmanager.net (renders inside a shadow root under #cmpwrapper)
    "#cmpwrapper", "#cmpbox", "#cmpbox2", ".cmpboxBG",
    # Sourcepoint (the message itself is an iframe)
    "[id^='sp_message_container']", ".sp_veil",
    # Quantcast Choice, TrustArc, Cookie Information, CookieFirst, Cookie Script, Borlabs, Iubenda, Osano
    "#qc-cmp2-container", "#truste-consent-track", ".truste_overlay", ".truste_box_overlay",
    "#cookie-information-template-wrapper", "#coiOverlay", ".cookiefirst-root", "#cookiescript_injected",
    "#cookiescript_injected_wrapper", "#cookiescript_injected_fsd", "#BorlabsCookieBox", "#iubenda-cs-banner",
    ".osano-cm-window", ".osano-cm-dialog",
    # Piwik PRO, Axeptio, Termly, Klaro, Silktide, CCM19, HubSpot, orestbida cookieconsent
    "#ppms_cm_popup_overlay", "#axeptio_overlay", "#termly-code-snippet-support", ".klaro .cookie-modal",
    ".klaro .cookie-notice", "#silktide-wrapper", ".ccm-root", "#hs-eu-cookie-confirmation", "#cc-main",
    ".cc-window", ".cc-banner", "#ccc", "#ccc-overlay", "#sp-cc", ".fc-consent-root",
    # Common names of home-made banners
    "#cookie-notice", "#cookieConsent", "#cookie-consent", "#cookiebanner", "#cookie-banner", ".cookie-banner",
    ".cookiebanner", ".cookie-consent", ".cookie-notice",
)

VERBERG_COOKIEMELDING = (
    ", ".join(BEKENDE_MELDINGEN)
    + " { display: none !important; visibility: hidden !important; }\n"
    "html, body { overflow: auto !important; }\n"
    "html.sp-message-open, html.didomi-popup-open, body.didomi-popup-open { position: static !important; }\n"
)

# Adds the CSS above as soon as the document exists, in every frame, before the page's scripts.
CSS_BIJ_START = """
(() => {
  const css = %s;
  const zet = () => {
    const stijl = document.createElement('style');
    stijl.textContent = css;
    (document.head || document.documentElement).appendChild(stijl);
  };
  if (document.documentElement) zet(); else document.addEventListener('DOMContentLoaded', zet);
})();
"""

# Finds a consent layer that is still visible (also in open shadow roots), and on request clicks the
# reject button in it, or hides it. Accept buttons are only used to recognise a layer: the scanner
# never gives consent on anyone's behalf. It never types anything and never follows a link to
# another page: only buttons and links without a real target are clicked.
COOKIEMELDING_SJABLOON = r"""
(actie) => {
  const MELDING = /cookie|toestemming|consent|gegevensverwerking|privacy-?instellingen|datenschutz|einwilligung/i;
  const WEIGER = [
    /^(alles |alle cookies |cookies )?weiger(en)?( alles| alle cookies| cookies)?$/i,
    /^alleen (de )?(strikt )?(noodzakelijke|functionele|essenti.le|standaard|verplichte|technische)( cookies)?$/i,
    /^(niet akkoord|nee,? bedankt|(nee,? )?liever niet|afwijzen|alles afwijzen|ik weiger)$/i,
    /^(alle(s)? )?(cookies )?(afwijzen|weigeren)$/i,
    /^(reject|decline|deny|refuse)( all)?( cookies)?$/i,
    /^(only|use only|accept only) (necessary|essential|required|strictly necessary)( cookies)?$/i,
    /^(necessary|essential) (cookies )?only$/i,
    /^(alle )?ablehnen$|^nur (notwendige|essenzielle)( cookies)?$|^tout refuser$|^refuser$/i,
    /^(doorgaan|ga verder|verder) zonder (te )?accepteren$|^continue without accepting$/i,
    /^(keuze|selectie|voorkeuren|instellingen) opslaan$|^opslaan$|^save( my)? (choices|preferences|settings)$/i,
  ];
  // Only to recognise a consent layer by its buttons; never clicked.
  const ACCEPTEER = [
    /^(alle(s)? )?(cookies )?accepte(er|ren)( alle(s)?)?( cookies)?$/i,
    /^(ja,? )?(ik ga )?akkoord( en (doorgaan|sluiten))?$|^(alle(s)? )?(cookies )?toestaan$/i,
    /^(accept|allow|agree)( all)?( cookies)?$|^i (accept|agree)$|^ok(e|ay)?$|^got it$/i,
    /^(alle )?akzeptieren$|^alle (cookies )?zulassen$|^tout accepter$|^accepter$/i,
    /^doorgaan$|^verder$/i,
  ];
  const stijl = (el) => getComputedStyle(el);
  const zichtbaar = (el, minB, minH) => {
    const r = el.getBoundingClientRect();
    if (r.width < minB || r.height < minH || r.bottom <= 0 || r.top >= innerHeight) return false;
    const s = stijl(el);
    return s.display !== 'none' && s.visibility !== 'hidden' && Number(s.opacity) > 0.1;
  };
  const dekkend = (el) => {
    const s = stijl(el);
    const kleur = s.backgroundColor.replace(/\s+/g, '');
    const leeg = kleur === 'transparent' || /,0\)$|\/0\)$/.test(kleur);
    return Number(s.opacity) > 0.1 && (!leeg || (s.backdropFilter && s.backdropFilter !== 'none'));
  };
  const tekst = (el) => {
    let t = el.innerText || '';
    if (el.shadowRoot) {
      for (const kind of el.shadowRoot.children) if (kind.tagName !== 'STYLE') t += ' ' + (kind.innerText || '');
    }
    return t.trim();
  };
  const knoppenIn = (el) => {
    const uit = [];
    const loop = (wortel) => {
      for (const k of wortel.querySelectorAll('button, [role=button], a, input[type=button], input[type=submit]')) {
        if (k.tagName === 'A') {
          const doel = (k.getAttribute('href') || '').trim();
          if (doel && doel !== '#' && !doel.startsWith('javascript:') && k.getAttribute('role') !== 'button') continue;
        }
        uit.push(k);
      }
      for (const n of wortel.querySelectorAll('*')) {
        // A design-system button such as <xyz-button>Weiger</xyz-button> keeps its label outside its shadow root.
        if (n.tagName.includes('-') && n.tagName.endsWith('BUTTON')) uit.push(n);
        if (n.shadowRoot) loop(n.shadowRoot);
      }
    };
    if (el.shadowRoot) loop(el.shadowRoot);
    loop(el);
    return uit;
  };
  const label = (k) => (k.innerText || k.value || k.getAttribute('aria-label') || k.textContent || '')
    .replace(/\s+/g, ' ').trim();
  const isKnop = (k) => {
    const t = label(k);
    return t.length < 60 && [...WEIGER, ...ACCEPTEER].some((p) => p.test(t));
  };
  const lagen = [];
  const achtergronden = [];
  const loop = (wortel) => {
    for (const el of wortel.querySelectorAll('*')) {
      if (el.shadowRoot) loop(el.shadowRoot);
      const s = stijl(el);
      const vast = s.position === 'fixed' || s.position === 'sticky';
      const modaal = (el.tagName === 'DIALOG' && el.open) || el.getAttribute('aria-modal') === 'true';
      if (!vast && !modaal) continue;
      if (!zichtbaar(el, 1, 1)) continue;
      const r = el.getBoundingClientRect();
      const t = tekst(el);
      if (t.length > 20 && t.length < 15000 && MELDING.test(t) && knoppenIn(el).some(isKnop)
          && r.width >= 200 && r.height >= 40) {
        lagen.push(el);
      } else if (vast && t.length < 20 && r.width >= innerWidth * 0.9 && r.height >= innerHeight * 0.9
          && Number(s.zIndex) > 0) {
        // An empty layer over the whole page that darkens or blurs it: the backdrop of a consent layer.
        const kinderen = Array.from(el.children).slice(0, 30);
        const delen = [el, ...kinderen, ...kinderen.flatMap((k) => Array.from(k.children).slice(0, 10))].filter((d) => {
          const rd = d.getBoundingClientRect();
          return rd.width >= innerWidth * 0.9 && rd.height >= innerHeight * 0.9;
        });
        if (delen.some(dekkend)) achtergronden.push(el);
      }
    }
  };
  loop(document);
  const buiten = lagen.filter((el) => !lagen.some((ander) => ander !== el && ander.contains(el)));
  const frames = Array.from(document.querySelectorAll('iframe')).filter((f) => zichtbaar(f, 200, 100)
    && /consent|cookie|cmp|privacy-mgmt|sp_message|sourcepoint|truste/i.test(f.src + ' ' + f.id + ' ' + f.title));
  const bekend = %s;
  const verborgen = Array.from(document.querySelectorAll(bekend)).filter((el) => el.isConnected);
  const kies = (patronen, plekken) => {
    for (const p of patronen) {
      for (const plek of plekken) {
        const k = knoppenIn(plek).find((k) => label(k).length < 60 && p.test(label(k)));
        if (k) return k;
      }
    }
    return null;
  };
  if (actie === 'zoek') {
    // A consent element near the top of the body that is not visible yet: its layer may still appear.
    const kandidaten = Array.from(document.body ? document.body.children : []).flatMap((el) => [el, ...el.children]);
    const wachtend = kandidaten.filter((el) => !/^(SCRIPT|STYLE|LINK|NOSCRIPT|TEMPLATE|IFRAME)$/.test(el.tagName)
      && /cookie|consent|cmp|gdpr/i.test(el.tagName + ' ' + el.id + ' ' + String(el.className))
      && !el.matches(bekend) && !el.closest(bekend)).length
      + Array.from(document.querySelectorAll('script[src]')).filter(
        (el) => /consent|cookie|cmp|gdpr|privacy-?manager/i.test(new URL(el.src, location.href).pathname)).length;
    return {lagen: buiten.length, achtergronden: achtergronden.length, frames: frames.length, bekend: verborgen.length,
      wachtend};
  }
  if (actie === 'weiger') {
    // A hidden known layer still has its buttons; a click there also removes a site's own wrapper.
    const plekken = [...buiten, ...verborgen];
    const knop = kies(WEIGER, plekken);
    if (!knop) return {geklikt: false};
    const binnen = knop.shadowRoot && knop.shadowRoot.querySelector('button, [role=button]');
    (binnen || knop).click();
    return {geklikt: true, knop: label(knop).slice(0, 40)};
  }
  if (actie === 'verberg') {
    for (const el of [...buiten, ...achtergronden, ...frames]) el.style.setProperty('display', 'none', 'important');
    for (const el of [document.documentElement, document.body]) {
      el.style.setProperty('overflow', 'auto', 'important');
    }
    return {verborgen: buiten.length + achtergronden.length + frames.length};
  }
  return null;
}
"""

COOKIEMELDING = COOKIEMELDING_SJABLOON % json.dumps(", ".join(BEKENDE_MELDINGEN))
CSS_BIJ_START = CSS_BIJ_START % json.dumps(VERBERG_COOKIEMELDING)
COOKIEFRAME = re.compile(r"consent|cookie|cmp|privacy-mgmt|sourcepoint|sp_message|truste", re.I)
COOKIE_BUDGET = 4.0
WACHT_NA_KLIK = 1.5
WACHT_OP_MELDING = 1.5
NACONTROLE = 0.4


async def _evalueer(doel, script: str, arg, *, timeout: float = 2.0):
    """Run ``script`` in a page or frame; return None instead of raising or hanging."""
    try:
        return await asyncio.wait_for(doel.evaluate(script, arg), timeout)
    except Exception:  # noqa: BLE001 - a page that navigates or hangs must not stop the scan
        return None


async def ruim_cookiemelding_op(page, *, budget: float = COOKIE_BUDGET) -> str:
    """Get a consent layer out of the screenshot and say how.

    Order: hide known platforms (already done with CSS), then click a reject button, and if that is
    not possible hide whatever is left without clicking. Never accepts: the scanner does not give
    consent on anyone's behalf. Returns ``geen``, ``verborgen``, ``geweigerd``, ``weggehaald`` or
    ``niet_gelukt``. Never raises and stays within ``budget`` seconds.
    """
    einde = asyncio.get_running_loop().time() + budget

    def over() -> float:
        return einde - asyncio.get_running_loop().time()

    def staat_er(stand) -> bool:
        return bool(stand) and bool(stand["lagen"] or stand["achtergronden"] or stand["frames"])

    stand = await _evalueer(page, COOKIEMELDING, "zoek")
    if stand is None:
        return "niet_gelukt"
    if not staat_er(stand) and stand["wachtend"] and not stand["bekend"]:
        # A consent element exists but shows nothing yet: give it a short moment to appear.
        tot = min(einde, asyncio.get_running_loop().time() + WACHT_OP_MELDING)
        while asyncio.get_running_loop().time() < tot and not staat_er(stand):
            await asyncio.sleep(0.25)
            stand = await _evalueer(page, COOKIEMELDING, "zoek", timeout=1.0) or stand
    if not staat_er(stand) and stand["bekend"]:
        # Some sites put their own wrapper or backdrop around a known platform once it has loaded.
        await asyncio.sleep(NACONTROLE)
        stand = await _evalueer(page, COOKIEMELDING, "zoek", timeout=1.0) or stand
    if not staat_er(stand):
        return "verborgen" if stand["bekend"] else "geen"

    for actie, uitkomst in (("weiger", "geweigerd"),):
        if over() <= 0.5:
            break
        geklikt = False
        for frame in [page.main_frame] + [f for f in page.frames if f != page.main_frame and COOKIEFRAME.search(f.url)]:
            antwoord = await _evalueer(frame, COOKIEMELDING, actie, timeout=min(2.0, max(over(), 0.1)))
            if antwoord and antwoord.get("geklikt"):
                geklikt = True
                break
        if not geklikt:
            continue
        # Wait until the layer is gone, at most WACHT_NA_KLIK, then try the next step.
        tot = min(einde, asyncio.get_running_loop().time() + WACHT_NA_KLIK)
        while asyncio.get_running_loop().time() < tot:
            await asyncio.sleep(0.15)
            stand = await _evalueer(page, COOKIEMELDING, "zoek", timeout=min(1.0, max(over(), 0.1)))
            if stand is not None and not staat_er(stand):
                await asyncio.sleep(0.3)
                return uitkomst

    if await _evalueer(page, COOKIEMELDING, "verberg") is None:
        return "niet_gelukt"
    return "weggehaald"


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
    kenmerk: str = "",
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
                if screenshot and verberg_cookiemelding:
                    await context.add_init_script(script=CSS_BIJ_START)
                page = await context.new_page()
                page.on("dialog", lambda dialog: dialog.dismiss())
                if kenmerk:
                    # Say honestly who is visiting: the browser's own user agent (headless included) plus
                    # the scanner's token, so a site owner can recognise and allow the scan. Never a disguise.
                    eigen = await page.evaluate("navigator.userAgent")
                    await context.set_extra_http_headers({"User-Agent": f"{eigen} {kenmerk}"})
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
                try:
                    ruw_bewijs = await page.evaluate(LEES_BEWIJS)
                except PlaywrightError:
                    ruw_bewijs = {}
                try:
                    cookies = await context.cookies()
                except PlaywrightError:
                    cookies = []
                beeld = None
                cookiemelding = None
                if screenshot:
                    try:
                        if verberg_cookiemelding:
                            begin = asyncio.get_running_loop().time()
                            aanpak = await ruim_cookiemelding_op(page)
                            cookiemelding = {
                                "aanpak": aanpak,
                                "duur_ms": int((asyncio.get_running_loop().time() - begin) * 1000),
                            }
                        # A click in a consent layer can move focus and scroll the page; the screenshot
                        # is of the top of the homepage.
                        await _evalueer(page, "() => window.scrollTo(0, 0)", None)
                        await page.wait_for_timeout(150)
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
                    "bewijs": {
                        "urls": ruw_bewijs.get("urls", []),
                        "markers": ruw_bewijs.get("markers", []),
                        "cookies": cookies,
                    },
                    "screenshot": beeld,
                    "cookiemelding": cookiemelding,
                    "geblokkeerde_verzoeken": geblokkeerd,
                }
            finally:
                await browser.close()
    except BrowserFout:
        raise
    except Exception:  # noqa: BLE001 - never pass browser internals on to the flow
        raise BrowserFout("navigation_failed", "De browser gaf een onverwachte fout.") from None
