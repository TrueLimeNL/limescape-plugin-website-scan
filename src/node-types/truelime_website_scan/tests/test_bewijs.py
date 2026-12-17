from pathlib import Path

from limescape_plugin_sdk.loader import load_node_module

NODE_DIR = Path(__file__).resolve().parents[1]
node = load_node_module(NODE_DIR, NODE_DIR.name)
bewijs = node._bewijs


def test_cookie_names_only_and_distinct():
    cookies = [
        {"name": "UMB_SESSION", "value": "geheim"},
        {"name": "UMB_SESSION", "value": "ander"},
        {"name": "CurrentContact", "value": "abc"},
        {"value": "zonder naam"},
    ]
    assert bewijs.cookienamen(cookies) == ["UMB_SESSION", "CurrentContact"]
    assert "geheim" not in str(bewijs.cookienamen(cookies))


def test_cookie_names_are_capped():
    cookies = [{"name": f"c{i}"} for i in range(100)]
    assert len(bewijs.cookienamen(cookies)) == bewijs.MAX_COOKIES


def test_headers_keep_software_names_and_presence_only():
    uit = bewijs.headers({
        "Server": "Microsoft-IIS/10.0",
        "X-Powered-By": "ASP.NET",
        "X-Drupal-Cache": "HIT secret-looking",
        "Set-Cookie": "sid=abc",
        "Authorization": "Bearer x",
        "Link": '<https://x.nl/wp-json/>; rel="https://api.w.org/"',
    })
    assert uit == {
        "server": "Microsoft-IIS/10.0", "x-powered-by": "ASP.NET", "x-drupal-cache": "", "link-api-w-org": "",
    }


def test_link_header_without_wp_api_is_not_passed_on():
    assert bewijs.headers({"link": "<https://x.nl/font.woff2>; rel=preload"}) == {}


def test_path_shapes_drop_file_names_and_query_values():
    media = bewijs.pad_kenmerk("https://x.nl/media/ab12cd34/foto.jpg?rmode=crop&width=300")
    assert media == ("x.nl", "/media/ab12cd34/?rmode&width")
    guid = "3f2504e0-4f89-11d3-9a0c-0305e82c3301"
    asset = bewijs.pad_kenmerk(f"https://x.nl/getContentAsset/{guid}/{guid}/n.png")
    assert asset[1] == "/getContentAsset/{guid}/{guid}/"
    assert bewijs.pad_kenmerk("https://x.nl/sites/default/files/styles/a/b.jpg") == ("x.nl", "/sites/default/files/")
    assert bewijs.pad_kenmerk("https://x.nl/favicon.ico") == ("x.nl", "/")
    assert bewijs.pad_kenmerk("javascript:alert(1)") is None
    assert bewijs.pad_kenmerk("data:image/png;base64,AAAA") is None


def test_secrets_in_urls_do_not_survive():
    kenmerk = bewijs.pad_kenmerk("https://user:pw@x.nl/a/b/c.js?token=SECRET&sid=1")
    assert "SECRET" not in str(kenmerk) and "pw" not in str(kenmerk)
    assert kenmerk[1] == "/a/b/?sid&token"


def test_paths_and_hosts_are_distinct_and_capped():
    urls = [f"https://cdn{i}.nl/p{i}/x.js" for i in range(200)] + ["https://cdn0.nl/p0/y.js"]
    paden, hosts = bewijs.paden_en_hosts(urls)
    assert len(paden) == bewijs.MAX_PADEN and len(hosts) == bewijs.MAX_HOSTS
    assert len(set(paden)) == len(paden)


def test_robots_features():
    robots = "User-agent: *\nDisallow: /umbraco/\nDisallow: /wp-admin/\nAllow: /core/*.css\n"
    assert bewijs.robots_kenmerken(robots) == ["umbraco", "wp-admin", "drupal-core"]
    assert bewijs.robots_kenmerken(None) == []


def test_maak_has_stable_shape():
    uit = bewijs.maak(
        generator="Drupal 11", response_headers={}, cookies=[], urls=[], markers=["uskinned"], robots=None,
    )
    assert uit == {
        "versie": 1, "generator": "Drupal 11", "headers": {}, "cookies": [], "paden": [], "hosts": [],
        "markers": ["uskinned"], "robots": [],
    }


def test_one_busy_folder_does_not_crowd_out_other_shapes():
    urls = [f"https://x.nl/media/id{i:05d}/a.jpg" for i in range(100)] + ["https://x.nl/umbraco/lib/x.js"]
    paden, _ = bewijs.paden_en_hosts(urls)
    assert "/umbraco/lib/" in paden
    assert sum(p.startswith("/media/") for p in paden) == bewijs.MAX_PER_MAP
