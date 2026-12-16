"""Video plays online + Range/206 (1.74.0) — behavior tests.

Contract under test:
- video/* opens INLINE (browser's native player, filename kept);
  ?download=1 is the opt-in download (attachment).
- every file serve honours ONE bytes-range: 206 + Content-Range +
  Accept-Ranges: bytes (single files, bundle files, dir files — one path).
- anything odd — malformed, reversed, several ranges, another unit, a
  start beyond the file, suffix 0, a stale If-Range — gets the full 200
  (RFC 7233 lets a server ignore Range); 304 (If-None-Match) wins.

HTTP-level against the real store.py (conftest.Server). The range cases
are data (RANGE_CASES); the tests are the engine.
"""
import pytest

from conftest import Server, multipart

CLIP = (b"VIDE" * 260)[:1000]
BROWSER = {"User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/605.1.15"}


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "play")
    yield s
    s.stop()


@pytest.fixture
def clip(srv):
    st, body = srv.jpost("/?name=clip.mp4", data=CLIP)
    assert st == 200, body
    return body["id"]


def _get(s, path, headers=None, method="GET"):
    st, hd, raw = s.request(method, path, headers=headers)
    return st, {k.lower(): v for k, v in hd.items()}, raw


# --- the range table ---------------------------------------------------------

# (label, Range value, expected status, body slice of CLIP or None = whole file)
RANGE_CASES = [
    ("open from zero", "bytes=0-", 206, (0, 1000)),
    ("window", "bytes=100-199", 206, (100, 200)),
    ("suffix", "bytes=-50", 206, (950, 1000)),
    ("end clamps to size", "bytes=900-5000", 206, (900, 1000)),
    ("single byte", "bytes=0-0", 206, (0, 1)),
    ("malformed number", "bytes=abc-", 200, None),
    ("reversed bounds", "bytes=100-50", 200, None),
    ("several ranges", "bytes=0-1,5-6", 200, None),
    ("other unit", "items=0-1", 200, None),
    ("start beyond file", "bytes=1000-", 200, None),
    ("empty suffix", "bytes=-", 200, None),
    ("suffix zero", "bytes=-0", 200, None),
]


@pytest.mark.parametrize("label,rng,want_st,slice_", RANGE_CASES, ids=[c[0] for c in RANGE_CASES])
def test_range_table(srv, clip, label, rng, want_st, slice_):
    st, hd, raw = _get(srv, f"/{clip}", headers={"Range": rng})
    assert st == want_st, (label, raw[:80])
    assert hd["accept-ranges"] == "bytes"
    assert hd["content-type"] == "video/mp4"
    assert int(hd["content-length"]) == len(raw)
    if want_st == 206:
        a, b = slice_
        assert raw == CLIP[a:b]
        assert hd["content-range"] == f"bytes {a}-{b - 1}/1000"
    else:
        assert raw == CLIP
        assert "content-range" not in hd


# --- inline vs download ------------------------------------------------------

@pytest.mark.parametrize("ua", [{}, BROWSER], ids=["agent-ua", "browser-ua"])
def test_video_opens_inline_and_keeps_its_name(srv, clip, ua):
    st, hd, raw = _get(srv, f"/{clip}", headers=ua)
    assert st == 200 and raw == CLIP
    assert hd["content-disposition"] == 'inline; filename="clip.mp4"'
    assert hd["accept-ranges"] == "bytes"


def test_download_flag_is_the_opt_in_download(srv, clip):
    st, hd, raw = _get(srv, f"/{clip}?download=1", headers=BROWSER)
    assert st == 200 and raw == CLIP
    assert hd["content-disposition"].startswith('attachment; filename="clip.mp4"')
    assert "inline" not in hd["content-disposition"]


# --- conditional requests ----------------------------------------------------

def test_if_range_stale_etag_gives_full_200(srv, clip):
    st, hd, _ = _get(srv, f"/{clip}")
    etag = hd["etag"]
    st, hd, raw = _get(srv, f"/{clip}", headers={"Range": "bytes=100-199", "If-Range": '"stale"'})
    assert st == 200 and raw == CLIP and "content-range" not in hd
    st, hd, raw = _get(srv, f"/{clip}", headers={"Range": "bytes=100-199", "If-Range": etag})
    assert st == 206 and raw == CLIP[100:200]
    assert hd["content-range"] == "bytes 100-199/1000"


def test_if_none_match_wins_over_range(srv, clip):
    _, hd, _ = _get(srv, f"/{clip}")
    st, hd2, raw = _get(srv, f"/{clip}", headers={"Range": "bytes=0-9", "If-None-Match": hd["etag"]})
    assert st == 304 and raw == b""
    assert hd2["etag"] == hd["etag"]


def test_head_with_range_sends_headers_only(srv, clip):
    st, hd, raw = _get(srv, f"/{clip}", headers={"Range": "bytes=100-199"}, method="HEAD")
    assert st == 206 and raw == b""
    assert hd["content-range"] == "bytes 100-199/1000"
    assert hd["content-length"] == "100"


# --- one path: bundle files and dir files ------------------------------------

def test_range_on_bundle_and_dir_files(srv):
    body, ctype = multipart([("a.txt", b"A" * 300, "text/plain"), ("b.mp4", b"B" * 300, "video/mp4")])
    st, ok = srv.jpost("/", data=body, headers={"Content-Type": ctype})
    assert st == 200 and ok["bundle"] is True
    st, hd, raw = _get(srv, f"/{ok['id']}/b.mp4", headers={"Range": "bytes=10-19"})
    assert st == 206 and raw == b"B" * 10
    assert hd["content-range"] == "bytes 10-19/300"
    assert hd["content-disposition"] == 'inline; filename="b.mp4"'
    body, ctype = multipart([("note.txt", b"n" * 200, "text/plain")])
    st, d = srv.jpost("/?dir=1", data=body, headers={"Content-Type": ctype})
    assert st == 200, d
    key = d["url"].rsplit("/", 1)[1]
    st, hd, raw = _get(srv, f"/d/{key}/note.txt", headers={"Range": "bytes=190-"})
    assert st == 206 and raw == b"n" * 10
    assert hd["content-range"] == "bytes 190-199/200"


# --- everything else stays as it was ----------------------------------------

def test_other_types_keep_their_disposition_and_gain_range(srv):
    st, png = srv.jpost("/?name=p.png", data=b"\x89PNG" + b"\x00" * 96)
    assert st == 200
    st, hd, _ = _get(srv, f"/{png['id']}")
    assert hd["content-disposition"] == "inline"                 # no filename, as before
    assert hd["accept-ranges"] == "bytes"
    st, bin_ = srv.jpost("/?name=b.bin", data=b"\x00\x01" * 200)
    assert st == 200
    st, hd, _ = _get(srv, f"/{bin_['id']}")
    assert hd["content-disposition"] == 'attachment; filename="b.bin"'
    st, hd, raw = _get(srv, f"/{bin_['id']}", headers={"Range": "bytes=0-3"})   # resumable download
    assert st == 206 and raw == b"\x00\x01\x00\x01"
    assert hd["content-disposition"].startswith("attachment")
    st, txt = srv.jpost("/?name=t.txt", data=b"t" * 120)
    assert st == 200
    st, hd, raw = _get(srv, f"/{txt['id']}", headers={"Range": "bytes=118-"})
    assert st == 206 and raw == b"tt"
    assert hd["content-type"] == "text/plain; charset=utf-8"


def test_empty_file_range_is_a_plain_200(srv):
    st, empty = srv.jpost("/?name=e.mp4", data=b"")
    assert st == 200
    st, hd, raw = _get(srv, f"/{empty['id']}", headers={"Range": "bytes=0-"})
    assert st == 200 and raw == b"" and hd["content-length"] == "0"
