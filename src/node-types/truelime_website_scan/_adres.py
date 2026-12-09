"""Address rules: only public http(s) addresses on port 80 and 443.

The checks run before the browser starts and again for every request the page makes.
"""

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit, urlunsplit

MAX_URL = 2000
POORTEN = {None, 80, 443}


class AdresFout(Exception):
    """An address the node refuses. ``code`` is ``invalid_url`` or ``blocked``."""

    def __init__(self, code: str, melding: str) -> None:
        super().__init__(melding)
        self.code = code
        self.melding = melding


def normaliseer(waarde) -> tuple[str, str]:
    """``(url, host)`` for a http(s) address; a bare host name gets ``https://``."""
    if not isinstance(waarde, str) or not waarde.strip():
        raise AdresFout("invalid_url", "Geef een webadres op.")
    tekst = waarde.strip()
    if len(tekst) > MAX_URL or any(teken.isspace() or ord(teken) < 32 for teken in tekst):
        raise AdresFout("invalid_url", "Het webadres is ongeldig.")
    if "://" not in tekst:
        tekst = "https://" + tekst
    try:
        delen = urlsplit(tekst)
        poort = delen.port
    except ValueError:
        raise AdresFout("invalid_url", "Het webadres is ongeldig.") from None
    if delen.scheme not in ("http", "https"):
        raise AdresFout("invalid_url", "Alleen http- en https-adressen zijn toegestaan.")
    if delen.username is not None or delen.password is not None:
        raise AdresFout("invalid_url", "Een webadres met inloggegevens is niet toegestaan.")
    host = (delen.hostname or "").rstrip(".").lower()
    if not host:
        raise AdresFout("invalid_url", "Het webadres heeft geen hostnaam.")
    if poort not in POORTEN:
        raise AdresFout("blocked", "Alleen poort 80 en 443 zijn toegestaan.")
    if not _is_ip(host) and "." not in host:
        raise AdresFout("blocked", "Dit adres is niet publiek bereikbaar.")
    netloc = f"[{host}]" if ":" in host else host
    if poort is not None:
        netloc += f":{poort}"
    return urlunsplit((delen.scheme, netloc, delen.path or "/", delen.query, "")), host


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def is_publiek_ip(adres: str) -> bool:
    try:
        ip = ipaddress.ip_address(adres.split("%", 1)[0])
    except ValueError:
        return False
    if ip.version == 6 and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return ip.is_global and not ip.is_multicast


async def adressen(host: str) -> list[str]:
    """The addresses a host name resolves to (empty when it does not resolve)."""
    if _is_ip(host):
        return [host]
    loop = asyncio.get_running_loop()
    try:
        info = await loop.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        return []
    return list(dict.fromkeys(str(item[4][0]) for item in info))


async def publieke_adressen(host: str) -> list[str]:
    """All addresses of the host, or ``AdresFout`` when one of them is not public."""
    gevonden = await adressen(host)
    if not gevonden:
        raise AdresFout("navigation_failed", "De hostnaam bestaat niet of is niet bereikbaar.")
    if not all(is_publiek_ip(adres) for adres in gevonden):
        raise AdresFout("blocked", "Dit adres is niet publiek bereikbaar.")
    return gevonden


class Poort:
    """Decides per request whether its address is public; answers are cached for one execution."""

    def __init__(self) -> None:
        self._bekend: dict[str, bool] = {}

    async def toegestaan(self, url: str) -> bool:
        try:
            delen = urlsplit(url)
            poort = delen.port
        except ValueError:
            return False
        if delen.scheme in ("data", "blob", "about"):
            return True
        if delen.scheme not in ("http", "https", "ws", "wss") or poort not in POORTEN:
            return False
        host = (delen.hostname or "").rstrip(".").lower()
        if not host:
            return False
        if host not in self._bekend:
            gevonden = await adressen(host)
            self._bekend[host] = bool(gevonden) and all(is_publiek_ip(adres) for adres in gevonden)
        return self._bekend[host]
