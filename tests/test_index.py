"""Unit tests for throway/index.page() — pure render (1.51.0).

mdrender precedent: no server, no HTTP — page() is deterministic over the
stats dict. The behavior surface stays covered by the HTTP suite; these
pin the presentation contract (markers, substitution, escaping, JS/CSS
sanity — the things a string-typo would otherwise only break in the
browser).
"""
import pathlib
import re
import shutil
from pathlib import Path
import subprocess

import pytest

from throway import index, theme


STATS = {
    "files_now": 3,
    "bytes_now": 2 * 1024 * 1024 + 512,
    "pool_size": 100 * 1024 * 1024,
    "since_files": 7,
    "since_bytes": 10 * 1024 * 1024,
    "version": "9.9.9",
    "ttl_hours": 4,
    "prefix": "/throway",
    "max_mb": 5,
    "agent_description": "AGENT <COPY> & so on",
}


def test_markers_present():
    h = index.page(STATS)
    for m in (
        "dropzone.min.js", "class=logo",
        "id=tab-files", "id=tab-text", "id=tab-link", "id=tab-gallery",
        "v9.9.9", "placeholder='4h'",
        "'/throway/pics'", "'/throway/api'", "'/throway/help'",
        "https://github.com/devskale/throway",
        "Choose files or drop them here",
    ):
        assert m in h, m
    assert "noindex" not in h


def test_the_tagline_is_the_only_heading_on_top():
    h = index.page({**STATS, "ttl_hours": 7})
    assert h.count("<h1") == 1 and "<h1 class='lede'>Disposable File Sharing" in h and "Dump it" not in h
    assert h.index("</nav><h1 class='lede'>") < h.index("class='uploader'")         # right under the logo
    assert "placeholder='7h'" in h and "Files last 7 hours" in h                    # the lifetime is still on the page
    assert h.count("Disposable File Sharing, Temp URLs &amp; Agent API") >= 4       # title, cards, page


def test_comments_and_views_are_options():
    """1.99.16: what was a silent default can be seen and changed."""
    h = index.page(STATS)
    assert "id='cmtSel'" in h and "Anyone with the link can comment" in h
    js = (pathlib.Path(index.__file__).parent / "static" / "index.js").read_text(encoding="utf-8")
    assert "cmtSel.checked ? '1' : '0'" in js                # a plain 0 never left the browser
    assert "id='viewsSel'" in h and "maxlength=3" in h and "Custom link" in h


def test_the_blue_dot_is_the_mark():
    """1.99.15: in the logo of every page and where files are dropped; one frame for all tabs."""
    from throway import theme
    h = index.page(STATS)
    assert ".logo i{display:inline-block" in theme.CORE and "border-radius:50%;background:var(--brand)" in theme.CORE
    assert h.count("<span class=dot>") == 2 and h.count("class='frame'") == 1


def test_the_drop_area_is_the_only_upload_control():
    """1.90.0: choosing files uploads them; a second button only repeated it."""
    h = index.page(STATS)
    assert "before you choose files" not in h                # 1.91.0: changeable afterwards
    assert "id='up'" not in h and "role=button tabindex=0" in h and "Uploaded right away" in h
    assert "<button type='submit'>Upload</button>" in h      # the form without JavaScript stays


def test_stats_rendered():
    h = index.page(STATS)
    assert "3 files stored &#183; 2.0 MB of 100.0 MB" in h   # fmt via module formatter
    assert "class='stat'" not in h                           # 1.84.0: one line, no tiles


def test_actions_come_first():
    """1.84.0: the uploader opens the page; search, lists, status follow;
    rarely used choices sit in a collapsed block per tab."""
    h = index.page({**STATS, "latest_public": [{"kind": "file", "id": "x", "name": "n.txt", "url": "/x"}]})
    order = [h.index(m) for m in ("class='uploader'", "id='viewsSel'", "id='drop'", "id='result'",
                                  "id='homeSearchForm'", "id='latestUploads'", "class='links'", "class='status'")]
    assert order == sorted(order)
    assert h.count("class='ttl'") == 1 and h.count("id='params'") == 1 and "<details class='opts' open" not in h
    assert "latestUploads" not in index.page(STATS)          # nothing public: no empty box


def test_max_mb_substituted_not_leaked():
    """1.56.1: MAX_MB reist als data-attr, JS liest es — kein Platzhalter
    in homepage oder statischem JS."""
    h = index.page(STATS)
    assert "__MAX_MB__" not in h
    assert "data-max-mb=5" in h
    js = (Path(__file__).parent.parent / "throway" / "static" / "index.js").read_text()
    assert "__MAX_MB__" not in js
    assert "dataset.maxMb" in js


def test_agent_description_escaped():
    h = index.page(STATS)
    assert "&lt;COPY&gt;" in h
    assert "<COPY>" not in h


def test_js_constants_are_str():
    """1.56.1: JS/CSS leben in throway/static — echte Dateien, per
    /assets/ ausgeliefert; die URL-Konstanten bleiben Strings."""
    static = Path(__file__).parent.parent / "throway" / "static"
    assert (static / "index.js").stat().st_size > 1000
    assert (static / "index.css").stat().st_size > 1000
    assert isinstance(index._INDEX_JS_URL, str)
    assert isinstance(index._INDEX_CSS_URL, str)
    h = index.page(STATS)
    assert "/assets/index.js?v=" in h and "/assets/index.css?v=" in h


def test_rendered_scripts_node_check():
    """Retro 1.43.2 (b), 1.56.1 angepasst: das App-JS ist jetzt eine
    echte Datei — die muss als Ganzes durch node --check."""
    if not shutil.which("node"):
        pytest.skip("node nicht installiert")
    js_path = Path(__file__).parent.parent / "throway" / "static" / "index.js"
    r = subprocess.run(["node", "--check", str(js_path)],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"index.js parst nicht: {r.stderr[:300]}"
    h = index.page(STATS)
    h = h.replace(theme.SHARE_JS, "", 1)                      # the one Share control of all pages
    assert not re.findall(r"<script(?: nonce=[^>]*)?>(.*?)</script>", h, re.S), "inline-script zurck?"


def test_index_css_brace_balance():
    """Retro 2026-10-02: verwaiste/doppelte } legen die FOLGENDE Regel
    still weg — Release-Check-Spiegelung als Test (seit 1.56.1 auf die
    statische Datei)."""
    css = (Path(__file__).parent.parent / "throway" / "static" / "index.css").read_text()
    assert css.count("{") == css.count("}"), \
        f"unbalanced: {css.count('{')} {{ vs {css.count('}')} }}"
