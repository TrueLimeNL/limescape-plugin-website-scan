from pathlib import Path

import pytest
from limescape_plugin_sdk.loader import load_node_module

NODE_DIR = Path(__file__).resolve().parents[1]
node = load_node_module(NODE_DIR, NODE_DIR.name)
adres = node._adres


def test_bare_host_gets_https_and_a_path():
    assert adres.normaliseer("  Example.org ") == ("https://example.org/", "example.org")


def test_fragment_is_dropped_and_query_kept():
    assert adres.normaliseer("http://example.org/a?b=1#c")[0] == "http://example.org/a?b=1"


@pytest.mark.parametrize(
    "waarde,code",
    [
        ("", "invalid_url"),
        (None, "invalid_url"),
        ("ftp://example.org/", "invalid_url"),
        ("file:///etc/passwd", "invalid_url"),
        ("javascript://example.org/%0aalert(1)", "invalid_url"),
        ("https://user:pw@example.org/", "invalid_url"),
        ("https://exa mple.org/", "invalid_url"),
        ("https://example.org:8443/", "blocked"),
        ("http://localhost/", "blocked"),
        ("http://intranet/", "blocked"),
    ],
)
def test_refused_addresses(waarde, code):
    with pytest.raises(adres.AdresFout) as fout:
        adres.normaliseer(waarde)
    assert fout.value.code == code


@pytest.mark.parametrize(
    "ip",
    ["127.0.0.1", "10.0.0.5", "172.16.3.4", "192.168.1.1", "169.254.169.254", "100.64.0.1", "0.0.0.0",  # noqa: S104
     "::1", "fd00::1", "fe80::1", "::ffff:10.0.0.1", "224.0.0.1", "geen-ip"],
)
def test_private_and_special_addresses_are_not_public(ip):
    assert adres.is_publiek_ip(ip) is False


@pytest.mark.parametrize("ip", ["93.184.215.14", "2606:2800:21f:cb07:6820:80da:af6b:8b2c", "::ffff:93.184.215.14"])
def test_public_addresses(ip):
    assert adres.is_publiek_ip(ip) is True


async def test_ip_literal_to_private_network_is_blocked():
    url, host = adres.normaliseer("http://169.254.169.254/latest/meta-data")
    with pytest.raises(adres.AdresFout) as fout:
        await adres.publieke_adressen(host)
    assert fout.value.code == "blocked"


async def test_host_with_one_private_address_is_blocked(monkeypatch):
    async def beide(host):
        return ["93.184.215.14", "10.0.0.7"]

    monkeypatch.setattr(adres, "adressen", beide)
    with pytest.raises(adres.AdresFout) as fout:
        await adres.publieke_adressen("rebind.example.org")
    assert fout.value.code == "blocked"


async def test_gate_blocks_private_hosts_ports_and_schemes(monkeypatch):
    async def opzoeken(host):
        return {"intern.example.org": ["10.1.2.3"], "cdn.example.org": ["93.184.215.14"]}.get(host, [])

    monkeypatch.setattr(adres, "adressen", opzoeken)
    poort = adres.Poort()
    assert await poort.toegestaan("https://cdn.example.org/app.js") is True
    assert await poort.toegestaan("data:image/png;base64,AAAA") is True
    assert await poort.toegestaan("https://intern.example.org/admin") is False
    assert await poort.toegestaan("http://169.254.169.254/metadata") is False
    assert await poort.toegestaan("https://cdn.example.org:8080/x") is False
    assert await poort.toegestaan("file:///etc/passwd") is False
    assert await poort.toegestaan("https://bestaat-niet.example.org/") is False
