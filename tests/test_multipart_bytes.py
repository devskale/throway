"""1.60.0 — Multipart-Uploads sind byte-genau (Datenverlust-Fund).

`_parse_multipart` lief fuer alle Multipart-Bodies durch den Fallback
(der email-Parser sieht keinen Content-Type) und stripte dort mit
`rstrip(b"\\r\\n--")` — eine ZeichenMENGE: "hello\\n" kam als "hello" an,
"a---" als "a". Jeder Datei-, Bundle- und Dir-Upload ueber Multipart
betroffen (Dropzone, curl -F, Agents). Unentdeckt, weil die Suite-
Fixtures nie mit Newline endeten.

Die Tabelle ist der Vertrag: jede Zeile muss byteweise zurueckkommen —
als Einzeldatei, im Bundle und im Dir.
"""
import json

import pytest

from conftest import Server, multipart

# (Label, Bytes) — Enden, die rstrip gefressen hat, plus Kontrolle
CASES = [
    ("nl", b"hello\n"),
    ("crlf", b"hello\r\n"),
    ("cr", b"hello\r"),
    ("dash", b"hello-"),
    ("dashes", b"a---"),
    ("dash-crlf", b"x-\r\n"),
    ("only-newline", b"\n"),
    ("mixed", b"\n--\r\n-x-\n"),
    ("binary", b"\x00\x01\xff\n\r-"),
    ("plain", b"alpha"),
]


@pytest.fixture
def srv(tmp_path):
    s = Server(tmp_path / "main")
    yield s
    s.stop()


@pytest.mark.parametrize("label,content", CASES, ids=[c[0] for c in CASES])
def test_single_file_is_byte_exact(srv, label, content):
    body, ctype = multipart([(f"{label}.bin", content, "application/octet-stream")])
    st, _, raw = srv.post("/", data=body, headers={"Content-Type": ctype})
    assert st == 200, label
    d = json.loads(raw)
    assert d["size"] == len(content), label
    st, _, got = srv.get("/" + d["id"], headers={"User-Agent": "curl/8"})
    assert got == content, (label, got)
    srv.delete("/" + d["id"])


def test_bundle_and_dir_are_byte_exact(srv):
    files = [(l + ".bin", c, "application/octet-stream") for l, c in CASES]
    body, ctype = multipart(files)
    st, _, raw = srv.post("/", data=body, headers={"Content-Type": ctype})
    d = json.loads(raw)
    assert d.get("bundle") is True
    for f in d["files"]:
        st, _, got = srv.get("/" + d["id"] + "/" + f["name"], headers={"User-Agent": "curl/8"})
        want = dict(CASES)[f["name"][:-4]]
        assert got == want, f["name"]
        assert f["size"] == len(want)
    srv.delete("/" + d["id"])
    st, _, _ = srv.post("/?dir=1&name=bytes-dir-1")
    body, ctype = multipart(files)
    st, _, raw = srv.post("/d/bytes-dir-1", data=body, headers={"Content-Type": ctype})
    assert st == 200
    for l, c in CASES:
        st, _, got = srv.get(f"/d/bytes-dir-1/{l}.bin", headers={"User-Agent": "curl/8"})
        assert got == c, l
    srv.delete("/d/bytes-dir-1")
