"""Evidence about the platform behind a page: names and shapes only, never values.

The node does not decide what CMS a site runs on. It hands over a small, bounded set of traces
(cookie names, a few response headers, the shape of asset paths, hosts of assets, robots.txt
features) and the consumer judges them with its own rules. Anything that could carry a value
(cookie values, header values other than a short allowlist, query values, full URLs) is dropped here.
"""

import re
from urllib.parse import parse_qsl, urlsplit

VERSIE = 1
MAX_COOKIES = 40
MAX_PADEN = 60
# One busy folder (hundreds of /media/<id>/ images) must not push the other shapes out of the list.
MAX_PER_MAP = 6
MAX_HOSTS = 30
MAX_NAAM = 80

# Header values worth passing on: they name software, not a visitor or a session.
HEADER_WAARDEN = ("server", "x-powered-by", "x-generator", "x-aspnet-version", "x-aspnetmvc-version")
# Headers of which only the presence is passed on.
HEADER_AANWEZIG = (
    "x-drupal-cache", "x-drupal-dynamic-cache", "x-umbraco-version", "x-sitecore-cm", "x-aem-instance",
    "x-nextjs-cache", "x-wp-total", "x-pingback", "x-kentico-version",
)
ROBOTS_KENMERKEN = {
    "umbraco": re.compile(r"^\s*(dis)?allow:\s*/umbraco", re.I | re.M),
    "sitecore": re.compile(r"^\s*(dis)?allow:\s*/sitecore", re.I | re.M),
    "episerver": re.compile(r"^\s*(dis)?allow:\s*/(episerver|util)\b", re.I | re.M),
    "wp-admin": re.compile(r"^\s*(dis)?allow:\s*/wp-admin", re.I | re.M),
    "cmspages": re.compile(r"^\s*(dis)?allow:\s*/(cmspages|cmsscripts|getmedia)\b", re.I | re.M),
    "drupal-core": re.compile(r"^\s*(dis)?allow:\s*/core/", re.I | re.M),
}
GUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.I)
TOEGESTAAN = re.compile(r"[^A-Za-z0-9 ._#%~+@\-/?=&():;,]")


def _schoon(tekst: str, lengte: int = MAX_NAAM) -> str:
    return TOEGESTAAN.sub("", tekst)[:lengte]


def cookienamen(cookies) -> list[str]:
    """Distinct cookie names, in order of first appearance. Values are never read."""
    namen: list[str] = []
    for cookie in cookies or []:
        naam = _schoon(str(cookie.get("name", ""))) if isinstance(cookie, dict) else ""
        if naam and naam not in namen:
            namen.append(naam)
    return namen[:MAX_COOKIES]


def headers(headers_in: dict | None) -> dict:
    """The allowlisted headers: short values for software names, ``""`` for presence-only headers."""
    uit: dict[str, str] = {}
    laag = {str(k).lower(): str(v) for k, v in (headers_in or {}).items()}
    for naam in HEADER_WAARDEN:
        if naam in laag and laag[naam].strip():
            uit[naam] = _schoon(laag[naam], 100)
    for naam in HEADER_AANWEZIG:
        if naam in laag:
            uit[naam] = ""
    # Only whether the Link header points at the WordPress REST API; the rest of it is not passed on.
    if re.search(r'rel="?https://api\.w\.org/', laag.get("link", ""), re.I):
        uit["link-api-w-org"] = ""
    return uit


def pad_kenmerk(url: str) -> tuple[str, str] | None:
    """``(host, shape)``: the first three directory segments, a ``/`` after them, and the query *names*.

    ``https://x.nl/media/ab12cd34/foto.jpg?rmode=crop&w=3`` becomes ``/media/ab12cd34/?rmode&w``.
    The file name is dropped; a GUID segment becomes ``{guid}``.
    """
    try:
        delen = urlsplit(url)
    except ValueError:
        return None
    if delen.scheme not in ("http", "https") or not delen.hostname:
        return None
    segmenten = [s for s in delen.path.split("/") if s]
    mappen = segmenten if delen.path.endswith("/") else segmenten[:-1]
    kop = ["{guid}" if GUID.match(s) else _schoon(s, 40) for s in mappen[:3]]
    pad = "/" + "".join(f"{s}/" for s in kop)
    namen = sorted({_schoon(k, 20) for k, _ in parse_qsl(delen.query, keep_blank_values=True)} - {""})
    if namen:
        pad += "?" + "&".join(namen[:6])
    return delen.hostname.lower()[:100], pad[:MAX_NAAM]


def paden_en_hosts(urls) -> tuple[list[str], list[str]]:
    paden: list[str] = []
    hosts: list[str] = []
    for url in urls or []:
        kenmerk = pad_kenmerk(str(url))
        if kenmerk is None:
            continue
        host, pad = kenmerk
        eerste = pad.split("/")[1] if "/" in pad[1:] or len(pad) > 1 else ""
        if pad not in paden and len(paden) < MAX_PADEN and sum(p.split("/")[1] == eerste for p in paden) < MAX_PER_MAP:
            paden.append(pad)
        if host not in hosts and len(hosts) < MAX_HOSTS:
            hosts.append(host)
    return paden, hosts


def robots_kenmerken(robots: str | None) -> list[str]:
    if not robots:
        return []
    return [naam for naam, patroon in ROBOTS_KENMERKEN.items() if patroon.search(robots)]


def maak(*, generator: str, response_headers, cookies, urls, markers, robots: str | None) -> dict:
    paden, hosts = paden_en_hosts(urls)
    return {
        "versie": VERSIE,
        "generator": _schoon(generator or "", 300),
        "headers": headers(response_headers),
        "cookies": cookienamen(cookies),
        "paden": paden,
        "hosts": hosts,
        "markers": [m for m in (_schoon(str(m), 40) for m in (markers or [])) if m][:10],
        "robots": robots_kenmerken(robots),
    }
