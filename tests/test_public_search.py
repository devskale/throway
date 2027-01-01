"""Unified public search (1.77.0) — behavior tests for GET /browse and GET /d.

Contract under test:
- GET /browse searches ALL live listed=1 objects at once: single files,
  bundles, dirs, and pics galleries. Unlisted objects and hidden gallery
  images never appear or leak.
- Multi-term AND ?q= (unquote_plus: '+' and '%20'), #tag syntax, inner
  filename search (matched_files) across dirs, bundles, and galleries.
- Relevance ranking when ?q= is set (default) + deterministic explicit
  ?sort=relevance|created|name|size|expires&order=asc|desc.
- ?type=all|file|dir|bundle|gallery|image|video|audio|text|pdf|other and
  repeatable ?tag= (AND) with facet counts computed before ?type=.
- Backwards-compatible JSON keys (files, total) alongside items, dirs,
  galleries, counts, query.
- Web UI: search bar, sort controls, type and sort menus with counts, clickable
  #tags, escape-first <mark> highlights (XSS-safe), valid JS (node --check).
- GET /d: unquote_plus multi-term ?q=, ?tag= (AND), web search/sort form,
  and link to unified /browse.
- X-Robots-Tag: noindex, nofollow on /browse and /d.
"""
from pathlib import Path
import json
import re
import shutil
import subprocess
import urllib.parse as u

import pytest

from conftest import Server, multipart

AGENT = {"User-Agent": "curl/8.0"}
BROWSER = {"User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/605.1.15"}


def _tiny_png(rgb=(255, 0, 0)):
    """Minimal valid 1x1 PNG bytes with selectable RGB pixel."""
    import struct
    import zlib

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    raw = zlib.compress(b"\x00" + bytes(rgb))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", raw) + chunk(b"IEND", b"")


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "search", env_extra={"THROWAWAY_RETAIN_TOKEN": "srchtok"})
    yield s
    s.stop()


def _browse(s, qs="", headers=AGENT):
    st, hdrs, raw = s.get(f"/browse{'?' + qs if qs else ''}", headers=headers)
    return st, hdrs, raw


def _jbrowse(s, qs=""):
    st, _, raw = _browse(s, qs, headers=AGENT)
    assert st == 200, raw
    return json.loads(raw)


def _seed_all_kinds(srv):
    """Create one listed + one unlisted object of each kind."""
    # Single files
    f_pub = srv.jpost("/?name=RELEASES.md&listed=1&tag=docs&tag=release",
                      data=b"# 1.77.0\n", headers={"Content-Type": "text/markdown"})[1]
    f_img = srv.jpost("/?name=sunset.png&listed=1&tag=photo",
                      data=_tiny_png(), headers={"Content-Type": "image/png"})[1]
    f_priv = srv.jpost("/?name=secret-release.md&tag=docs",
                       data=b"secret", headers={"Content-Type": "text/markdown"})[1]

    # Bundles
    b_data, b_ct = multipart([
        ("index.html", b"<h1>site</h1>", "text/html"),
        ("release-notes.txt", b"notes", "text/plain"),
    ])
    bun_pub = srv.jpost("/?listed=1&tag=web", data=b_data, headers={"Content-Type": b_ct})[1]
    bun_priv = srv.jpost("/", data=b_data, headers={"Content-Type": b_ct})[1]

    # Dirs
    d_body, d_ct = multipart([("roadmap-release.md", b"plan", "text/markdown")])
    d_pub = srv.jpost("/?dir=1&name=docs-hub&listed=1&tag=docs&tag=team",
                      data=d_body, headers={"Content-Type": d_ct})[1]
    d_priv = srv.jpost("/?dir=1&name=secret-hub&tag=docs",
                       data=d_body, headers={"Content-Type": d_ct})[1]

    # Pics galleries (public + private, plus a hidden image inside the public gallery)
    g_pub = srv.jpost("/pics?create=1&name=summer-trip&listed=1", data=b"")[1]
    g_priv = srv.jpost("/pics?create=1&name=private-trip", data=b"")[1]
    img_vis = srv.jpost(f"/pics/g/{g_pub['id']}?name=beach-sunset.png",
                        data=_tiny_png((255, 128, 0)), headers={"Content-Type": "image/png"})[1]
    img_hid = srv.jpost(f"/pics/g/{g_pub['id']}?name=hidden-secret.png",
                        data=_tiny_png((0, 0, 255)), headers={"Content-Type": "image/png"})[1]
    assert img_vis["id"] != img_hid["id"]
    # Hide the second image via gallery admin
    st, _, _ = srv.post(
        f"/pics/g/{g_pub['id']}/{g_pub['token']}",
        data=u.urlencode({"id": img_hid["id"], "action": "hide"}).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert st in (200, 302, 303)

    return {
        "f_pub": f_pub, "f_img": f_img, "f_priv": f_priv,
        "bun_pub": bun_pub, "bun_priv": bun_priv,
        "d_pub": d_pub, "d_priv": d_priv,
        "g_pub": g_pub, "g_priv": g_priv,
        "img_vis": img_vis, "img_hid": img_hid,
    }


def test_unified_search_lists_all_public_kinds_and_hides_private(srv):
    s = _seed_all_kinds(srv)
    data = _jbrowse(srv)
    ids = {e["id"] for e in data["items"]}
    assert ids == {s["f_pub"]["id"], s["f_img"]["id"], s["bun_pub"]["id"], s["d_pub"]["id"], s["g_pub"]["id"]}
    assert data["total"] == 5
    assert data["counts"] == {"all": 5, "file": 2, "bundle": 1, "dir": 1, "gallery": 1}

    # Backwards-compatible split lists
    assert {e["id"] for e in data["files"]} == {s["f_pub"]["id"], s["f_img"]["id"], s["bun_pub"]["id"]}
    assert {e["id"] for e in data["dirs"]} == {s["d_pub"]["id"]}
    assert {e["id"] for e in data["galleries"]} == {s["g_pub"]["id"]}

    # Privacy invariant: private items and hidden gallery image never leak
    raw = json.dumps(data)
    for secret_id in (s["f_priv"]["id"], s["bun_priv"]["id"], s["d_priv"]["id"], s["g_priv"]["id"]):
        assert secret_id not in ids
        assert secret_id not in raw
    assert "hidden-secret" not in raw
    assert data["galleries"][0]["images"] == 1


def test_multi_term_and_inner_filename_search_across_all_kinds(srv):
    s = _seed_all_kinds(srv)
    # Single term 'release' matches file (RELEASES.md), bundle (release-notes.txt), dir (roadmap-release.md)
    r = _jbrowse(srv, "q=release")
    ids = {e["id"] for e in r["items"]}
    assert ids == {s["f_pub"]["id"], s["bun_pub"]["id"], s["d_pub"]["id"]}
    by_id = {e["id"]: e for e in r["items"]}
    assert by_id[s["d_pub"]["id"]]["matched_files"] == ["roadmap-release.md"]
    assert by_id[s["bun_pub"]["id"]]["matched_files"] == ["release-notes.txt"]
    # Relevance: RELEASES.md (name starts with 'release') ranks above inner-file matches
    assert r["items"][0]["id"] == s["f_pub"]["id"]
    assert r["query"]["sort"] == "relevance"

    # Multi-term AND with '+' (HTML form encoding) and '%20'
    r2 = _jbrowse(srv, "q=release+docs")
    assert {e["id"] for e in r2["items"]} == {s["f_pub"]["id"], s["d_pub"]["id"]}
    r3 = _jbrowse(srv, "q=" + u.quote("docs roadmap"))
    assert [e["id"] for e in r3["items"]] == [s["d_pub"]["id"]]

    # #tag syntax inside ?q=
    r4 = _jbrowse(srv, "q=" + u.quote("#team"))
    assert [e["id"] for e in r4["items"]] == [s["d_pub"]["id"]]

    # Gallery inner visible photo name matches; hidden photo name does NOT match
    r5 = _jbrowse(srv, "q=beach")
    assert [e["id"] for e in r5["items"]] == [s["g_pub"]["id"]]
    assert r5["items"][0]["matched_files"] == ["beach-sunset.png"]
    assert _jbrowse(srv, "q=hidden-secret")["total"] == 0


def test_type_tag_and_sort_filters_with_facet_counts(srv):
    s = _seed_all_kinds(srv)
    # Searching 'sunset' matches both sunset.png (file) and summer-trip (gallery via beach-sunset.png)
    both = _jbrowse(srv, "q=sunset")
    assert both["counts"] == {"all": 2, "file": 1, "bundle": 0, "dir": 0, "gallery": 1}

    # Filtering to type=gallery narrows items, while counts still shows facets for q=sunset
    only_gal = _jbrowse(srv, "q=sunset&type=gallery")
    assert [e["id"] for e in only_gal["items"]] == [s["g_pub"]["id"]]
    assert only_gal["counts"]["file"] == 1 and only_gal["counts"]["gallery"] == 1

    # Other type chips
    assert [e["id"] for e in _jbrowse(srv, "type=dir")["items"]] == [s["d_pub"]["id"]]
    assert [e["id"] for e in _jbrowse(srv, "type=bundle")["items"]] == [s["bun_pub"]["id"]]
    assert {e["id"] for e in _jbrowse(srv, "type=file")["items"]} == {s["f_pub"]["id"], s["f_img"]["id"]}
    assert [e["id"] for e in _jbrowse(srv, "type=image")["items"]] == [s["f_img"]["id"]]
    assert [e["id"] for e in _jbrowse(srv, "type=text")["items"]] == [s["f_pub"]["id"]]

    # Repeatable tag filter (AND) across files + dirs
    assert {e["id"] for e in _jbrowse(srv, "tag=docs")["items"]} == {s["f_pub"]["id"], s["d_pub"]["id"]}
    assert [e["id"] for e in _jbrowse(srv, "tag=docs&tag=team")["items"]] == [s["d_pub"]["id"]]

    # Explicit sort=name&order=asc
    names = [e["name"].lower() for e in _jbrowse(srv, "sort=name&order=asc")["items"]]
    assert names == sorted(names)


def test_web_ui_escape_first_highlight_noindex_and_valid_js(srv):
    srv.jpost("/?name=ev<b>il.txt&listed=1&tag=sec", data=b"hi")
    st, hdrs, raw = _browse(srv, "q=b", headers=BROWSER)
    assert st == 200
    low_hdrs = {k.lower(): v for k, v in hdrs.items()}
    assert "noindex" in low_hdrs.get("x-robots-tag", "").lower()

    page = raw.decode("utf-8")
    assert "id='searchForm'" in page and "id='qInput'" in page and "id='sortSel'" in page
    # Escape-first highlight: raw <b> must never appear, <mark>b</mark> sits safely between &lt; and &gt;
    assert "ev<b>il.txt" not in page
    assert "ev&lt;<mark>b</mark>&gt;il.txt" in page
    # Clickable tag link present
    assert "#sec" in page and "tag=sec" in page

    # Validate inline JS parses cleanly with node --check (when node is available)
    if shutil.which("node"):
        scripts = re.findall(r"<script(?: nonce=[^>]*)?>(.*?)</script>", page, re.S)
        assert scripts, "expected inline progressive-enhancement script on /browse"
        for js in scripts:
            res = subprocess.run(["node", "--check"], input=js.encode("utf-8"),
                                 capture_output=True, timeout=10)
            assert res.returncode == 0, res.stderr.decode("utf-8", "replace")


def test_dirs_listing_search_tags_unquote_and_web_form(srv):
    d1_body, d1_ct = multipart([("quarterly-plan.md", b"q", "text/markdown")])
    srv.jpost("/?dir=1&name=alpha-team&listed=1&tag=ops&tag=q4",
              data=d1_body, headers={"Content-Type": d1_ct})
    srv.jpost("/?dir=1&name=beta-team&listed=1&tag=ops", data=b"")
    srv.jpost("/?dir=1&name=hidden-team&tag=ops&tag=q4", data=b"")

    # Multi-term + unquote_plus + inner filename match on /d
    st, hdrs, raw = srv.get("/d?q=alpha+quarterly", headers=AGENT)
    assert st == 200
    assert "noindex" in {k.lower(): v for k, v in hdrs.items()}.get("x-robots-tag", "").lower()
    j = json.loads(raw)
    assert [d["name"] for d in j["dirs"]] == ["alpha-team"]

    # Repeatable ?tag= AND filter on /d
    j2 = json.loads(srv.get("/d?tag=ops&tag=q4", headers=AGENT)[2])
    assert [d["name"] for d in j2["dirs"]] == ["alpha-team"]

    # Web HTML on /d has search form, clickable tags, and link to unified /browse
    st, _, html = srv.get("/d?q=alpha", headers=BROWSER)
    assert st == 200
    h = html.decode("utf-8")
    assert "name='q'" in h and "value='alpha'" in h
    assert "/browse" in h and "#ops" in h
    assert "hidden-team" not in h


def test_full_text_content_search_snippets_and_privacy(srv):
    """Full-text search finds terms inside listed text files, dirs & bundles,
    returns escaped Google-style snippets, and never reads unlisted bodies."""
    f_doc = srv.jpost(
        "/?name=guide.md&listed=1&tag=docs",
        data=b"Intro paragraph.\nSafeBrowsingWatchdog guards <script>alert(1)</script> hosts cleanly.\n",
        headers={"Content-Type": "text/markdown"},
    )[1]
    srv.jpost(
        "/?name=private-doc.md",
        data=b"SafeBrowsingWatchdog secret-body-only-token\n",
        headers={"Content-Type": "text/markdown"},
    )
    d_body, d_ct = multipart([("notes.txt", b"Agenda: discuss QuantumRingBuffer rollout\n", "text/plain")])
    d_pub = srv.jpost("/?dir=1&name=meeting-notes&listed=1", data=d_body, headers={"Content-Type": d_ct})[1]

    # Single-file full-text search returns snippet; unlisted file never appears
    r = _jbrowse(srv, "q=SafeBrowsingWatchdog")
    assert [e["id"] for e in r["items"]] == [f_doc["id"]]
    assert "SafeBrowsingWatchdog" in r["items"][0]["snippet"]
    assert _jbrowse(srv, "q=secret-body-only-token")["total"] == 0

    # Dir inner-file full-text search populates matched_files AND snippet
    r2 = _jbrowse(srv, "q=QuantumRingBuffer")
    assert [e["id"] for e in r2["items"]] == [d_pub["id"]]
    assert r2["items"][0]["matched_files"] == ["notes.txt"]
    assert "QuantumRingBuffer" in r2["items"][0]["snippet"]

    # HTML snippet escapes <script> before <mark> highlighting (XSS invariant)
    st, _, raw = _browse(srv, "q=SafeBrowsingWatchdog", headers=BROWSER)
    assert st == 200
    page = raw.decode("utf-8")
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "<mark>SafeBrowsingWatchdog</mark>" in page


def test_views_tracking_sort_and_homepage_discovery(srv):
    """Access counts increment only on real GET reads of listed=1 objects,
    power GET /browse?sort=views and the homepage search + latest/most-accessed cards."""
    f1 = srv.jpost("/?name=first-doc.md&listed=1", data=b"# One\n",
                   headers={"Content-Type": "text/markdown"})[1]
    f2 = srv.jpost("/?name=second<b>doc.txt&listed=1", data=b"two",
                   headers={"Content-Type": "text/plain"})[1]
    priv = srv.jpost("/?name=private-never-shown.txt", data=b"secret")[1]
    d1 = srv.jpost("/?dir=1&name=popular-dir&listed=1", data=b"")[1]

    # Access f1 once, d1 three times, private twice; HEAD on f2 must not count
    assert srv.get(f"/{f1['id']}", headers=AGENT)[0] == 200
    for _ in range(3):
        assert srv.get(f"/d/{d1['id']}", headers=AGENT)[0] == 200
    for _ in range(2):
        assert srv.get(f"/{priv['id']}", headers=AGENT)[0] == 200
    assert srv.request("HEAD", f"/{f2['id']}", headers=AGENT)[0] == 200

    # /browse?sort=views ranks popular-dir (3) > first-doc.md (1) > second<b>doc.txt (0)
    by_views = _jbrowse(srv, "sort=views&order=desc")
    ids = [e["id"] for e in by_views["items"]]
    assert ids[:2] == [d1["id"], f1["id"]]
    views_by_id = {e["id"]: e["views"] for e in by_views["items"]}
    assert views_by_id[d1["id"]] == 3
    assert views_by_id[f1["id"]] == 1
    assert views_by_id[f2["id"]] == 0
    assert priv["id"] not in views_by_id

    # Private ID never written to .views.meta
    views_file = Path(srv.root) / ".views.meta"
    assert views_file.exists()
    assert priv["id"] not in views_file.read_text(encoding="utf-8")

    # Homepage (browser UA): search + latest uploads; popular items one link away (1.84.0)
    st, _, raw = srv.get("/", headers=BROWSER)
    assert st == 200
    html = raw.decode("utf-8")
    assert "id='homeSearchForm'" in html and "id='homeSearch'" in html
    assert "id='latestUploads'" in html and "/browse?sort=views'" in html
    assert "popular-dir" in html and "first-doc.md" in html
    assert "second&lt;b&gt;doc.txt" in html and "second<b>doc.txt" not in html
    assert "private-never-shown" not in html


def test_lists_are_plain_text_and_menus_not_pills(srv):
    """1.92.0: filters are two menus; kind, tags and Report are words in one line."""
    s = _seed_all_kinds(srv)
    page = _browse(srv, "tag=docs", headers=BROWSER)[2].decode()
    dirs = srv.get("/d?tag=docs", headers=BROWSER)[2].decode()
    for html in (page, dirs):
        assert "999px" not in html and "class='chip" not in html and "badge" not in html
        assert "Tagged #docs (<a href=" in html and "<time datetime=" in html
    assert re.search(r"<option value='dir'>Folders \(1\)</option>", page) and "id='typeSel'" in page
    assert "Folder · " in page and "aria-label='Report'" in page and s["d_pub"]["url"] in dirs
    only = _browse(srv, "type=dir&sort=name", headers=BROWSER)[2].decode()
    assert "<option value='dir' selected>" in only and "<option value='name' selected>" in only


def test_pages_sorted_by_name_start_at_a_but_json_keeps_its_default(srv):
    for n in ("bbb", "aaa", "ccc"):
        srv.jpost(f"/?name={n}.txt&listed=1", data=b"x")
        srv.jpost(f"/?dir=1&name=dir-{n}&listed=1", data=b"")
    for path, a, c in (("/browse?sort=name", "aaa.txt", "ccc.txt"), ("/d?sort=name", "dir-aaa", "dir-ccc")):
        page = srv.get(path, headers=BROWSER)[2].decode()
        assert page.index(f">{a}<") < page.index(f">{c}<")
        desc = srv.get(path + "&order=desc", headers=BROWSER)[2].decode()
        assert desc.index(f">{a}<") > desc.index(f">{c}<")
    names = [e["name"] for e in _jbrowse(srv, "sort=name&type=file")["items"]]
    assert names == sorted(names, reverse=True)
