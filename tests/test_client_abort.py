"""Client aborts mid-stream are not server errors (1.74.1).

Retro 1.74.0: three seconds after the deploy a browser reset a video
transfer mid-body and the handler thread printed a ~20-line traceback
into the journal — the same journal health checks grep for "error".
Inline video makes aborts routine (seek, tab closed, download cancelled);
a central handle_error keeps those quiet and everything else loud.

Behavior-level: real server, real RST mid-body, the server's own log is
the oracle (delta before/after the aborted requests).
"""
import socket
import struct
import time

from conftest import Server

BODY = 5 * 1024 * 1024 - 1          # the per-file maximum: cannot fit the socket buffers


def _rst_get(port, fid):
    """GET that reads only the status line and then resets the connection
    (SO_LINGER 0 -> RST, what a seek / closed tab / cancelled download
    looks like to the server)."""
    sk = socket.create_connection(("127.0.0.1", port), timeout=10)
    sk.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 8192)      # keep the server writing
    sk.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
    sk.sendall(f"GET /{fid} HTTP/1.1\r\nHost: t\r\nConnection: close\r\n\r\n".encode())
    head = b""
    while b"\r\n" not in head:
        d = sk.recv(1024)
        if not d:
            break
        head += d
    sk.close()
    return head


def test_aborted_transfer_leaves_no_traceback(tmp_path):
    s = Server(tmp_path / "abort")
    log = tmp_path / "abort" / "server.log"
    try:
        st, body = s.jpost("/?name=big.mp4", data=b"V" * BODY)
        assert st == 200, body
        fid = body["id"]
        before = log.read_text(errors="replace")
        for _ in range(4):
            head = _rst_get(s.port, fid)
            assert b" 200 " in head.split(b"\r\n")[0], head[:80]
        time.sleep(0.8)                         # handler threads hit the reset here
        delta = log.read_text(errors="replace")[len(before):]
        assert "Traceback" not in delta, delta[-800:]
        assert "ConnectionResetError" not in delta and "BrokenPipeError" not in delta, delta[-800:]
        assert s.get(f"/{fid}")[0] == 200       # the server is unimpressed
    finally:
        s.stop()
