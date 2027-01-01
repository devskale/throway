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
    assert ">Share</button>" in js and ">Open</a>" in js
    assert js.count("linkBox(d.url)") == 3                                          # result, two gallery results
    assert "#drop,.minidrop,#createText{min-height:230px}" in css
    page = srv.get("/", headers={"User-Agent": "Mozilla/5.0", "Accept": "text/html"})[2].decode()
    assert page.index("id='galDrop'") < page.index("id='galName'") and "video and audio open right" in page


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
