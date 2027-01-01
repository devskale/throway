"""1.94.0: one look for all pages (throway/theme.py)."""
import re

import pytest

from conftest import Server, multipart
from throway import theme


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "main")
    yield s
    s.stop()


NAV = {"User-Agent": "Mozilla/5.0 (Macintosh) Chrome/130", "Accept": "text/html"}


def _lum(h):
    h = h.lstrip("#")
    h = "".join(c * 2 for c in h) if len(h) == 3 else h
    v = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


def _ratio(a, b):
    a, b = sorted((_lum(a), _lum(b)), reverse=True)
    return (a + .05) / (b + .05)


def test_text_is_readable_in_light_and_dark():
    light, dark = theme.TOKENS.split("@media")
    for block in (light, dark):
        t = dict(re.findall(r"--([\w-]+):(#[0-9a-f]+)", block))
        for ink in ("ink", "muted", "danger", "ok", "cat-1"):
            for paper in ("bg", "card"):
                assert _ratio(t[ink], t[paper]) >= 4.5, (ink, paper)
        assert _ratio(t["on"], t["accent"]) >= 4.5


def test_every_page_has_the_shared_look_and_header(srv):
    body, ctype = multipart([("n.txt", b"x", "text/plain"), ("m.md", b"# hi", "text/markdown")])
    srv.post("/?dir=1&name=look-1&tag=docs", data=body, headers={"Content-Type": ctype})
    st, b = srv.jpost("/", data=body, headers={"Content-Type": ctype, "User-Agent": "curl/8"})
    assert st == 200
    for p in ("/", "/browse", "/d", "/d/look-1", "/d/look-1/history", "/pics", "/help", "/help/files",
              "/report", "/admin", "/copy_for_agents", "/nope-look", "/d/look-1/m.md", "/d/look-1/n.txt?edit=1"):
        h = srv.get(p, headers=NAV)[2].decode()
        assert theme.TOKENS in h, p
        rest = h.replace(theme.TOKENS, "").replace(f"theme-color content='{theme.BRAND}'", "")
        assert theme.BRAND not in rest and "border-radius:999px" not in h, p     # colours only from the tokens, no pills
        if "look-1/m.md" not in p and "edit" not in p:
            assert h.count("class=logo") == 1, p


GERMAN = re.compile(r"[äöüÄÖÜß]|&(?:#228|#246|#252|auml|ouml|uuml);|\b(?:und|oder|nicht|kein|keine|noch|dein|deine|eine|einen|"
                    r"bilder|bild|galerie|galerien|kommentar|kommentare|seite|gast|neuer|fehler|fehlgeschlagen|unbekannt|"
                    r"hochgeladen|ausstehend|kopiert|teilen|verbergen|einblenden|abschicken|liken|starren)\b", re.I)


def test_gallery_pages_are_english(srv):
    """Texts, status messages in scripts and screen reader labels, with and without content."""
    _, g = srv.jpost("/pics?create=1&name=english-1&listed=1", data=b"", headers={"User-Agent": "curl/8"})
    gid, tok = g["id"], g["token"]
    pages = ["/pics", f"/pics/g/{gid}", f"/pics/g/{gid}?sort=likes", f"/pics/g/{gid}?embed=1", f"/pics/g/{gid}/{tok}"]
    form = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "text/html", **NAV}
    html = [(p, srv.get(p, headers=NAV)[2].decode()) for p in pages]
    srv.jpost(f"/pics/g/{gid}?comment=1", data=b"text=hi", headers={"Content-Type": form["Content-Type"], "Accept": "application/json"})
    html += [(p, srv.get(p, headers=NAV)[2].decode()) for p in pages]
    for name in ("english-2", "english-1"):                                  # created, exists already
        html.append((name, srv.post("/pics?create=1", data=f"name={name}".encode(), headers=form)[2].decode()))
    assert any("Guest" in h for _, h in html) and "already exists" in html[-1][1]
    for p, h in html:
        assert not GERMAN.findall(h), (p, GERMAN.findall(h)[:5])


def test_result_has_share_and_open_buttons_and_equal_areas(srv):
    """1.96.0: Share and Open under every new link, one size for the areas of all tabs."""
    js = srv.get("/assets/index.js")[2].decode()
    css = srv.get("/assets/index.css")[2].decode()
    assert "ic('link', 'Copy link')" in js and ">Share<" not in js and "ic('open', 'Open')" in js
    assert js.count("linkBox(d.url)") == 3                                          # result, two gallery results
    assert "#drop,.minidrop,#createText,#linkUrls{min-height:150px}" in css
    page = srv.get("/", headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"})[2].decode()
    assert page.index("id='galDrop'") < page.index("id='galName'") and "Anyone with the link can open, change or delete it" in page
    assert "+ '<span>Copy</span></button>" in js                                     # 1.99.11: the main button says it


def test_reset_link_opens_a_form_and_logs_in(srv):
    """1.97.0: the mailed link is for people; scripts still POST the token."""
    import hashlib
    import json
    import os
    import time
    tok = "t" * 43
    with open(os.path.join(srv.root, ".users-auth.json"), "w") as f:
        json.dump({"users": [{"email": "a@example.org", "norm": "a@example.org", "hash": "", "status": "active",
                              "created": "2027-01-01T00:00:00Z", "invite": None}], "sessions": [],
                   "tokens": [{"hash": hashlib.sha256(tok.encode()).hexdigest(), "purpose": "reset",
                               "norm": "a@example.org", "expires_ms": (time.time() + 600) * 1000}]}, f)
    url = "/api/auth/reset?token=" + tok
    for _ in range(2):                                                    # opening it does not use it up
        st, _, b = srv.get(url, headers=NAV)
        assert st == 200 and b"id=reset" in b and theme.TOKENS.encode() in b and tok.encode() not in b
    assert srv.get(url, headers={"User-Agent": "curl/8"})[0] == 400
    js = {"Content-Type": "application/json"}
    st, j = srv.jpost("/api/auth/reset", data=json.dumps({"token": tok, "passphrase": "new-secret-1"}).encode(), headers=js)
    assert st == 200 and j["user"] == "a@example.org"
    assert srv.jpost("/api/auth/login", data=b'{"email":"a@example.org","passphrase":"new-secret-1"}', headers=js)[0] == 200
    tok2 = "v" * 43
    f = os.path.join(srv.root, ".users-auth.json")
    d = json.load(open(f))
    d["users"][0]["status"] = "pending"
    d["tokens"].append({"hash": hashlib.sha256(tok2.encode()).hexdigest(), "purpose": "verify", "norm": "a@example.org",
                        "expires_ms": (time.time() + 600) * 1000})
    json.dump(d, open(f, "w"))
    os.utime(f, (time.time() + 5, time.time() + 5))
    st, hd, b = srv.get("/api/auth/verify?token=" + tok2, headers=NAV)
    assert st == 200 and b"up to 14 days" in b and "Set-Cookie" in hd
    st, _, b = srv.get("/api/auth/verify?token=nope", headers=NAV)
    assert st == 400 and b"no longer works" in b and b"class=logo" in b
    home = srv.get("/", headers=NAV)[2].decode()
    assert "id='popForgot'" in home


def test_share_is_on_every_page_with_a_link_and_copies_it(srv):
    """1.98.0: one Share control (theme.share) with the full link of what you look at."""
    from test_pics import jpeg
    body, ctype = multipart([("n.txt", b"x", "text/plain"), ("m.md", b"# hi", "text/markdown")])
    srv.post("/?dir=1&name=share-1&listed=1", data=body, headers={"Content-Type": ctype})
    _, g = srv.jpost("/pics?create=1&name=share-gal&listed=1", data=b"", headers={"User-Agent": "curl/8"})
    gid = g["id"]
    _, p = srv.jpost(f"/pics/g/{gid}?name=a.jpg", data=jpeg(), headers={"User-Agent": "curl/8"})
    base = g["url"].split("/pics/")[0]
    for path, links in (("/d/share-1", ["/d/share-1", "/d/share-1/n.txt", "/d/share-1/m.md"]), ("/d/share-1/m.md", ["/d/share-1/m.md"]),
                        ("/d", ["/d/share-1"]), ("/browse", ["/d/share-1", f"/pics/g/{gid}"]),
                        (f"/pics/g/{gid}", [f"/pics/g/{gid}"]), (f"/pics/g/{gid}/{g['token']}", [f"/pics/g/{gid}"])):
        h = srv.get(path, headers=NAV)[2].decode()
        for link in links:
            assert f"data-share='{base}{link}'" in h, (path, link)
        assert h.count("throwayCopy=") == 1, path
        assert g["token"] not in "".join(re.findall(r"data-share='[^']*'", h)), path     # never the admin link
    # one image: a page with the image as its preview, opened on the right page; the viewer shares that link
    url = f"/pics/g/{gid}?pic={p['id']}"
    h = srv.get(url, headers=NAV)[2].decode()
    assert f'og:url" content="{base}{url}"' in h and f'og:image" content="{base}/pics/i/{p["id"]}"' in h and "?pic='+LB" in h
    assert f'LB[k].i==="{p["id"]}"' in h
    assert srv.get(f"/pics/g/{gid}?pic=nope", headers=NAV)[0] == 200
    assert "sh.setAttribute" not in srv.get(f"/pics/g/{gid}/{g['token']}", headers=NAV)[2].decode()


def test_gallery_icons_have_no_circles_and_show_on_hover():
    """1.99.1: they covered the photos; touch screens have no hover and always show them."""
    from throway import pics
    css = pics._SOCIAL_CSS
    assert "backdrop-filter" not in css and "border-radius:17px" not in css
    hover = css[css.index("@media(hover:hover)"):]
    assert "opacity:0" in hover and ".grid .lk.on" in hover and ":focus-visible" in hover
    assert "opacity:0" not in css[:css.index("@media(hover:hover)")]


def test_url_copies_go_into_a_folder(tmp_path):
    """1.99.2: POST /d/<key>?url= — same rules as an upload, and no fetch without the write token."""
    from urllib.parse import quote
    s = Server(tmp_path / "u", env_extra={"THROWAWAY_ALLOW_PRIVATE_FETCH": "1"})
    agent = {"User-Agent": "curl/8"}
    try:
        _, a = s.jpost("/?name=a.txt", data=b"one", headers=agent)
        src = quote(f"{s.base}/{a['id']}?raw=1", safe="")
        _, d = s.jpost("/?dir=1", data=b"", headers=agent)
        st, r = s.jpost(f"/d/{d['id']}?url={src}", data=b"", headers=agent)
        st2, r2 = s.jpost(f"/d/{d['id']}?url={src}", data=b"", headers=agent)
        assert st == st2 == 200 and len(r["files"]) == 1 and len(r2["files"]) == 2          # never replaces by accident
        st, r3 = s.jpost(f"/d/{d['id']}?url={src}&name=mine.txt", data=b"", headers=agent)
        assert "mine.txt" in [f["name"] for f in r3["files"]]
        assert s.get(f"/d/{d['id']}/mine.txt", headers=agent)[2] == b"one"
        _, w = s.jpost("/?dir=1&write=1", data=b"", headers=agent)
        assert s.jpost(f"/d/{w['id']}?url={src}", data=b"", headers=agent)[0] == 401
        assert s.jpost(f"/d/gone-1234?url={src}", data=b"", headers=agent)[0] == 404
        for bad in ("url=ftp://x", f"url={src}&create=1", f"url={src}&link=1"):
            assert s.jpost(f"/d/{d['id']}?{bad}", data=b"", headers=agent)[0] == 400, bad
    finally:
        s.stop()
    s = Server(tmp_path / "p")
    try:
        _, d = s.jpost("/?dir=1", data=b"", headers=agent)
        st, e = s.jpost(f"/d/{d['id']}?url=" + quote(f"{s.base}/api", safe=""), data=b"", headers=agent)
        assert st == 400 and "blocked" in e["error"]
    finally:
        s.stop()


def test_register_answers_clearly_and_failed_mails_are_logged(srv, tmp_path):
    """1.99.2: the same answer for everyone on the page, the truth in the log."""
    page = srv.get("/", headers=NAV)[2].decode()
    js = srv.get("/assets/index.js")[2].decode()
    assert "id='popSent'" in page and "Check your mail" in js and "showSent(mode, mail)" in js
    log = tmp_path / "log"
    s = Server(tmp_path / "m", stdout_path=str(log), env_extra={
        "SMTP_HOST": "127.0.0.1", "SMTP_PORT": "9", "SMTP_USER": "u", "SMTP_PASS": "p", "MAIL_FROM": "x@example.org"})
    try:
        st, r = s.jpost("/api/auth/register", data=b'{"email":"who@example.org","passphrase":"long-enough-1"}',
                        headers={"Content-Type": "application/json"})
        assert st == 200 and r["ok"]
    finally:
        s.stop()
    text = log.read_text()
    assert "account mail not sent" in text and "who@example.org" not in text


def test_arrow_keys_flip_images_right_after_opening():
    """1.99.2: the viewer has the focus then, and keys on it were skipped."""
    from throway import pics
    for admin in (None, "/pics/g/x/admin"):
        js = pics._lb_script([("/a", "a", "p1", 0, False)], admin_post=admin)
        assert "e.target===lb)return" not in js
        assert js.count("'ArrowLeft'") == js.count("'ArrowRight'") == 1      # twice would skip an image


def test_viewer_offers_the_image_as_download():
    """1.99.2: next to Copy link; never on the admin page, its URLs carry the secret."""
    from throway import pics
    row = [("/pics/i/p1", "a.jpg", "p1", 0)]
    assert "'?download=1'" in pics._lb_script(row, share="https://x/pics/g/g1") and "id=lbdl hidden" in pics._LB_HTML
    assert "lbdl" not in pics._lb_script(row, admin_post="/a")


def test_public_uploads_have_a_small_preview(srv):
    """1.99.2: a picture where there is one, an icon elsewhere."""
    from conftest import multipart
    from test_pics import jpeg
    agent = {"User-Agent": "curl/8"}
    _, pic = srv.jpost("/?name=pic.jpg&listed=1", data=jpeg(), headers=agent)
    srv.jpost("/?name=note.txt&listed=1", data=b"hi", headers=agent)
    body, ctype = multipart([("a.txt", b"x", "text/plain"), ("my pic.jpg", jpeg(), "image/jpeg")])
    srv.post("/?dir=1&name=prev-dir&listed=1", data=body, headers={**agent, "Content-Type": ctype})
    for path in ("/", "/browse"):
        page = srv.get(path, headers=NAV)[2].decode()
        assert f"/{pic['id']}?thumb=1'" in page, path
        assert "/d/prev-dir/my%20pic.jpg?thumb=1'" in page and page.count("<span class=thumb") == 1, path
    assert ".thumb{width:44px" in srv.get("/assets/index.css")[2].decode()
    assert srv.get("/d/prev-dir/my%20pic.jpg?thumb=1", headers=NAV)[1]["Content-Type"] == "image/webp"


def test_refined_typography_and_calm_borders():
    """1.99.3: proportional homepage headline, antialiased type, calm --line borders."""
    from pathlib import Path
    from throway import mdrender, pics
    css = (Path(__file__).parent.parent / "throway" / "static" / "index.css").read_text()
    assert "-webkit-font-smoothing:antialiased" in theme.CORE
    assert "border:1px solid var(--line)" in theme.SMALL
    assert "h1.lede{color:var(--muted);font-size:1rem" in css and "4.3rem" not in css
    assert "border:1.5px dashed var(--line)" in css and "border:1.5px dashed var(--line)" in pics._GALLERY_CSS
    assert "border-bottom:1px solid var(--line)" in mdrender._CSS



def test_notes_and_text_open_as_a_page_with_edit(srv):
    """1.99.5: people find Edit on any text; scripts, ?raw=1 and subresources get the file."""
    agent = {"User-Agent": "curl/8"}
    data = b"x = '<b>'\n  y  # __init__\n"
    for name in ("a.txt", "a.json", "a.py"):
        _, d = srv.jpost(f"/?name={name}", data=data, headers=agent)
        st, h, body = srv.get("/" + d["id"], headers=NAV)
        page = body.decode()
        assert h["Content-Type"].startswith("text/html") and 'id="mdEditBtn"' in page and "Copy link" in page, name
        assert "x = &#x27;&lt;b&gt;&#x27;\n  y  # __init__" in page
        for path, who in (("", agent), ("?raw=1", NAV), ("", {**NAV, "Accept": "*/*"})):
            assert srv.get(f"/{d['id']}{path}", headers=who)[2] == data, (name, path)
    _, d = srv.jpost("/?name=bad.txt", data=b"\xff\xfe\x00x", headers=agent)
    assert srv.get("/" + d["id"], headers=NAV)[2] == b"\xff\xfe\x00x"                       # not UTF-8: as it is
    _, d = srv.jpost("/?name=p.html", data=b"<p>hi", headers=agent)
    assert b"mdEditBtn" not in srv.get("/" + d["id"], headers=NAV)[2]
    page = srv.get("/", headers=NAV)[2].decode()
    assert ">Note</button>" in page and ">Text</button>" not in page


def test_link_lists_can_be_edited_on_the_page():
    """1.99.5: only a heading and links, one per line; anything else stays a normal page."""
    from throway import mdrender as m
    text = "# Trip\n\n- [Big <one>](https://example.com/a)\n- https://example.org/x_y\n"
    title, items = m.link_list(text)
    assert title == "Trip" and [i[1:] for i in items] == [("Big <one>", "https://example.com/a"), (None, "https://example.org/x_y")]
    for other in ("# Trip\n", "text\n- https://a.de\n", "- https://a.de\n- milk\n", "- [x](javascript:alert(1))\n",
                  "- https://a.de\n# late\n", '- https://a.de/"onclick=1\n', ""):
        assert m.link_list(other) is None, other
    page = m.render(text, raw_url="/x?raw=1", edit_url="/x?edit=1", list_edit=True)
    assert "Big &lt;one&gt;" in page and page.count("class=lrm") >= 2 and "class=ladd" in page
    ro = m.render(text, raw_url="/x?raw=1")
    assert "<ul class=links>" in ro and "class=ladd" not in ro and "class=lrm" not in ro


def test_protected_link_lists_have_no_buttons(srv):
    agent = {"User-Agent": "curl/8"}
    for flag, want in (("", True), ("&write=1", False)):
        _, d = srv.jpost(f"/?dir=1{flag}", data=b"", headers=agent)
        key = {"X-Throway-Write": d["write_token"]} if flag else {}
        st, _, body = srv.put(f"/d/{d['id']}/links.md", data=b"# L\n\n- https://example.com/\n", headers={**agent, **key})
        assert st in (200, 201), body
        page = srv.get(f"/d/{d['id']}/links.md", headers=NAV)[2].decode()
        assert "<ul class=links>" in page and ("class=ladd" in page) is want


def test_every_upload_opens_as_a_page_with_the_same_bar(srv):
    """1.99.6: people get the bar and comments, everything that embeds or scripts gets the file."""
    from test_pics import jpeg
    agent, img = {"User-Agent": "curl/8"}, jpeg()
    clip = b"\0" * 64
    for name, data, tag in (("a.jpg", img, "<img class=media"), ("a.mp4", clip, "<video class=media"), ("a.mp3", clip, "<audio class=media")):
        _, d = srv.jpost(f"/?name={name}", data=data, headers=agent)
        url = "/" + d["id"]
        st, h, body = srv.get(url, headers=NAV)
        page = body.decode()
        assert st == 200 and h["Content-Type"].startswith("text/html") and tag in page and "comments.js" in page, name
        assert "aria-label='Download'" in page and "aria-label='Copy link'" in page and f'src="/throway{url}?raw=1"' in page
        for path, who in (("", agent), ("?raw=1", NAV), ("?download=1", NAV), ("", {**NAV, "Accept": "image/avif,image/webp,*/*"}),
                          ("", {**NAV, "Sec-Fetch-Dest": "iframe"})):
            assert srv.get(url + path, headers=who)[2] == data, (name, path)
        assert srv.get(url, headers={**NAV, "Range": "bytes=0-3"})[0] == 206
    srv.jpost(f"{url}?comments=0", data=b"", headers=agent)
    assert b"comments.js" not in srv.get(url, headers=NAV)[2]
    _, d = srv.jpost("/?name=x%3Cb%3E.jpg", data=img, headers=agent)
    assert b"<b>" not in srv.get("/" + d["id"], headers=NAV)[2]


def test_markdown_raw_link_has_the_prefix(srv):
    """1.99.6: behind nginx the path comes without /throway, Raw and Copy text led nowhere."""
    _, d = srv.jpost("/?name=n.md", data=b"# Hi", headers={"User-Agent": "curl/8"})
    assert f'href="/throway/{d["id"]}?raw=1"' in srv.get("/" + d["id"], headers=NAV)[2].decode()


def test_html_page_gets_the_bar_but_shared_links_do_not(tmp_path):
    s = Server(tmp_path / "h", env_extra={"THROWAWAY_RETAIN_TOKEN": "tok", "THROWAWAY_HTML_RENDER_AUTH": "0"})
    try:
        own = {"User-Agent": "curl/8"}
        _, link = s.jpost("/?url=https%3A%2F%2Fexample.com%2F&link=1", data=b"", headers=own)
        assert b"throway-bar" not in s.get("/" + link["id"], headers=NAV)[2]
        _, d = s.jpost("/?name=p.html", data=b"<title>x</title><body class=a><p>hi</p></body>",
                       headers={**own, "Authorization": "Bearer tok"})
        page = s.get("/" + d["id"], headers=NAV)[2].decode()
        assert page.startswith("<title>x</title><body class=a><") and "throway-bar" in page and "comments.js" in page
        assert "?edit=1" not in page                                        # kept for good: only with the token
    finally:
        s.stop()


def test_result_is_two_lines_and_the_rest_opens_on_click(srv):
    """1.99.6: link, Copy link and Open in one row; options and QR code stay closed."""
    js = srv.get("/assets/index.js")[2].decode()
    assert "var optsOpen = false" in js and 'data-show=".opts"' in js and 'data-show=".qr"' in js
    assert "<div class=ready>" in js and "class=under" in js and 'phone" hidden' in js


def test_icon_controls_keep_their_names(srv):
    """1.99.7: an icon-only control needs a name for hover and screen readers."""
    import re
    agent = {"User-Agent": "curl/8"}
    _, d = srv.jpost("/?name=n.md", data=b"# Hi", headers=agent)
    srv.jpost("/?dir=1&name=icon-dir&listed=1", data=b"", headers=agent)
    srv.put("/d/icon-dir/a.txt", data=b"x", headers=agent)
    for path in ("/" + d["id"], "/d/icon-dir", "/browse"):
        page = srv.get(path, headers=NAV)[2].decode()
        found = re.findall(r"<(?:a|button)\b([^>]*)><svg class=ic", page)
        assert found, path
        assert all("aria-label=" in a and "title=" in a for a in found), path


def test_bar_leads_back(srv):
    """1.99.7: to the folder a file lives in, else home."""
    agent = {"User-Agent": "curl/8"}
    _, d = srv.jpost("/?name=n.md", data=b"# Hi", headers=agent)
    srv.jpost("/?dir=1&name=back-dir", data=b"", headers=agent)
    srv.put("/d/back-dir/a.md", data=b"# x", headers=agent)
    for path, goal in (("/" + d["id"], "/throway/"), ("/d/back-dir/a.md", "/throway/d/back-dir?listing=1")):
        assert f'id="mdBackBtn" href="{goal}"' in srv.get(path, headers=NAV)[2].decode(), path
