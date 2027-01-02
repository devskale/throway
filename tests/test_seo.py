"""SEO & Google Search findability tests (1.79.8).

Guarantees:
- Search/web crawlers (Googlebot/2.1, Bingbot, DuckDuckBot, OAI-SearchBot,
  PerplexityBot, etc.) receive full HTML with canonical, meta description,
  OG/Twitter cards, JSON-LD structured data, and Vary: User-Agent on /,
  /help, and /help/<topic> (while curl/scripts keep receiving plain text/JSON).
- /sitemap.xml is valid XML, indexable (no X-Robots-Tag), lists ONLY static
  documentation/product URLs, and NEVER leaks user uploads, dirs, or pics.
- /robots.txt allows static pages, disallows user content, and points at Sitemap.
- User content remains strictly X-Robots-Tag: noindex, nofollow for all crawlers.
"""
import json
import pathlib
import re
import xml.etree.ElementTree as ET

import pytest

from conftest import Server

CRAWLERS = (
    "Googlebot/2.1 (+http://www.google.com/bot.html)",
    "Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)",
    "bingbot/2.0",
    "DuckDuckBot/1.1",
    "OAI-SearchBot/1.0",
    "PerplexityBot/1.0",
)


@pytest.fixture(scope="module")
def srv(tmp_path_factory):
    s = Server(
        str(tmp_path_factory.mktemp("seo")),
        env_extra={"THROWAWAY_PUBLIC_BASE": "https://skale.dev/throway"},
    )
    yield s
    s.stop()


def _hdr(headers, name):
    low = name.lower()
    for k, v in headers.items():
        if k.lower() == low:
            return v
    return None


@pytest.mark.parametrize("ua", CRAWLERS)
def test_search_crawlers_receive_html_seo_and_vary(srv, ua):
    for path in ("/", "/help", "/help/files"):
        st, hd, raw = srv.get(path, headers={"User-Agent": ua})
        assert st == 200, (ua, path)
        assert "text/html" in (_hdr(hd, "Content-Type") or ""), (ua, path)
        assert "user-agent" in (_hdr(hd, "Vary") or "").lower(), (ua, path)
        assert _hdr(hd, "X-Robots-Tag") is None, (ua, path)
        html = raw.decode("utf-8")
        assert "<meta name=description " in html
        assert "<link rel=canonical " in html
        assert 'property="og:title"' in html or "property=og:title" in html
        assert "application/ld+json" in html


def test_curl_agent_still_gets_plain_text_and_json_with_vary(srv):
    st, hd, raw = srv.get("/", headers={"User-Agent": "curl/8.7.1"})
    assert st == 200
    assert "text/plain" in (_hdr(hd, "Content-Type") or "")
    assert "user-agent" in (_hdr(hd, "Vary") or "").lower()
    assert b"USAGE" in raw

    st2, hd2, raw2 = srv.get("/help", headers={"User-Agent": "curl/8.7.1"})
    assert st2 == 200 and "application/json" in (_hdr(hd2, "Content-Type") or "")
    assert "user-agent" in (_hdr(hd2, "Vary") or "").lower()
    assert json.loads(raw2)["help"]


def test_homepage_jsonld_and_meta_quality(srv):
    st, _, raw = srv.get("/", headers={"User-Agent": "Googlebot/2.1"})
    assert st == 200
    html = raw.decode("utf-8")
    m = re.search(r"<script type='application/ld\+json'>(.*?)</script>", html, re.S)
    assert m, "missing homepage JSON-LD"
    doc = json.loads(m.group(1))
    types = {n["@type"] for n in doc["@graph"]}
    assert types == {"WebApplication", "FAQPage"}
    assert "href='https://skale.dev/throway/'" in html
    assert "rel=sitemap" in html
    assert "<title>throway (skale.dev) — " in html
    assert "throway by skale.dev:" in html


def test_help_topic_has_h1_canonical_breadcrumbs_and_jsonld(srv):
    st, _, raw = srv.get("/help/markdown", headers={"User-Agent": "Googlebot/2.1"})
    assert st == 200
    html = raw.decode("utf-8")
    assert "<h1>Markdown (.md)</h1>" in html
    assert "href='https://skale.dev/throway/help/markdown'" in html
    m = re.search(r"<script type='application/ld\+json'>(.*?)</script>", html, re.S)
    assert m, "missing help topic JSON-LD"
    doc = json.loads(m.group(1))
    types = {n["@type"] for n in doc["@graph"]}
    assert types == {"TechArticle", "BreadcrumbList"}


def test_sitemap_and_robots_list_only_static_pages_never_user_uploads(srv):
    # Create a public upload & dir — neither must EVER appear in sitemap.xml
    st, f = srv.jpost("/?name=user-leak.txt&listed=1", data=b"hi", headers={"User-Agent": "curl/8.0"})
    assert st == 200
    st, _ = srv.jpost("/?dir=1&name=user-leak-dir&listed=1", headers={"User-Agent": "curl/8.0"})
    assert st == 200

    st, hd, raw = srv.get("/sitemap.xml", headers={"User-Agent": "Googlebot/2.1"})
    assert st == 200
    assert "application/xml" in (_hdr(hd, "Content-Type") or "")
    assert _hdr(hd, "X-Robots-Tag") is None
    root = ET.fromstring(raw)
    locs = [el.text for el in root.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
    assert "https://skale.dev/throway/" in locs
    assert "https://skale.dev/throway/help" in locs
    assert "https://skale.dev/throway/help/files" in locs
    assert "https://skale.dev/throway/help/markdown" in locs
    assert "https://skale.dev/throway/write_for_agents" not in locs
    assert all(f["id"] not in u and "user-leak" not in u for u in locs)

    # robots.txt
    st_r, hd_r, raw_r = srv.get("/robots.txt", headers={"User-Agent": "Googlebot/2.1"})
    assert st_r == 200 and _hdr(hd_r, "X-Robots-Tag") is None
    txt = raw_r.decode("utf-8")
    assert "Sitemap: https://skale.dev/throway/sitemap.xml" in txt
    assert "Disallow: /throway/" in txt

    # User upload STILL strictly noindex for Googlebot
    st_u, hd_u, _ = srv.get(f"/{f['id']}", headers={"User-Agent": "Googlebot/2.1"})
    assert st_u == 200 and _hdr(hd_u, "X-Robots-Tag") == "noindex, nofollow"


def test_faq_is_readable_on_the_page_and_sitemap_dates_the_homepage(srv, tmp_path):
    """1.99.4: structured answers nobody can read on the page do not count."""
    import html as h
    page = srv.get("/", headers={"User-Agent": "Googlebot/2.1"})[2].decode()
    doc = json.loads(re.search(r"<script type='application/ld\+json'>(.*?)</script>", page, re.S)[1])
    faq = next(n for n in doc["@graph"] if n["@type"] == "FAQPage")["mainEntity"]
    seen = h.unescape(page[page.index("<section class='faq'>"):])
    assert len(faq) >= 4
    for q in faq:
        assert f"<h3>{q['name']}</h3>" in seen and q["acceptedAnswer"]["text"] in seen
    ns = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    assert b"lastmod" not in srv.get("/sitemap.xml")[2]                 # no notes, no made-up date
    s = Server(tmp_path / "dated")
    try:
        (tmp_path / "dated" / "app" / "RELEASES.md").write_bytes(pathlib.Path(__file__).parent.parent.joinpath("RELEASES.md").read_bytes())
        urls = list(ET.fromstring(s.get("/sitemap.xml")[2]).iter(ns + "url"))
    finally:
        s.stop()
    dated = {u.find(ns + "loc").text: u.find(ns + "lastmod").text for u in urls if u.find(ns + "lastmod") is not None}
    assert list(dated) == ["https://skale.dev/throway/"]
    assert re.fullmatch(r"20\d\d-\d\d-\d\d", dated["https://skale.dev/throway/"])
