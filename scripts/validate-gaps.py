#!/usr/bin/env python3
"""Luecken-Batterie: alles, was /api verspricht, aber keine Suite, kein
validate-live und keine Matrix abdeckt — entstanden beim Test-Inventur-
Diff (Runde 5, 1.45.8: once=1&share= war ein stiller Vertragsbruch).

Deckt: ttl=-Clamps (Upload min/max, Dir-TTL), once+share-400,
download=1-Disposition, Zip-INHALTE (Dir-Zip + Bundle-zu-Agent erstmals
entpackt, nicht nur Status geprueft), /d-Filter+sort, Leer-Upload,
PATCH-404, Idempotenz via ?idem=.

Selbststaendig: spawnt eigenen store.py (Port 8152, hohes Rate-Limit),
raeumt via atexit auf. Exit 0 = alles PASS.

    python scripts/validate-gaps.py [--port N]
"""
import atexit
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORT = 8152
if "--port" in sys.argv:
    PORT = int(sys.argv[sys.argv.index("--port") + 1])
BASE = f"http://127.0.0.1:{PORT}"
UA = {"User-Agent": "curl/8.0"}
results = []


def check(name, cond, detail=""):
    results.append(cond)
    print(("PASS " if cond else "FAIL ") + name, "" if cond else detail)


def call(path, data=None, headers=None, method=None, raw=False):
    r = urllib.request.Request(BASE + path, data=data, method=method)
    for k, v in {**UA, **(headers or {})}.items():
        r.add_header(k, v)
    resp = urllib.request.urlopen(r)
    body = resp.read()
    return (resp, body) if raw else json.loads(body)


def dir_expires_in(j):
    from datetime import datetime
    dt = datetime.strptime(j["expires_at"], "%Y-%m-%dT%H:%M:%SZ")
    ct = datetime.strptime(j["created_at"], "%Y-%m-%dT%H:%M:%SZ")
    return int((dt - ct).total_seconds())


def err(path, data=None, headers=None):
    """(code, json) eines erwarteten Fehlers; (None, None) wenn er durchging."""
    try:
        call(path, data, headers)
        return None, None
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def _session(users_file, email="gaps@x.io"):
    """Account-Session in-process (wie die Suite): registrieren, verifizieren,
    Token ausstellen — derselbe Users-Store wie der Server."""
    sys.path.insert(0, HERE)
    import throway.authreg as a
    a.set_users_file_for_test(users_file)
    a.register_user(email, "passphrase123", ip="7.7.7.7")
    a.verify_registration(a._mint_token("verify", email))
    return a.issue_session(email)


def main():
    root = tempfile.mkdtemp(prefix="tx-gaps-")
    env = dict(os.environ, THROWAWAY_ROOT=root, STORE_PORT=str(PORT),
               THROWAWAY_RATE_LIMIT="500", REGISTRATION_MODE="open",
               THROWAWAY_USERS_FILE=os.path.join(root, "users.json"))
    proc = subprocess.Popen([sys.executable, os.path.join(HERE, "store.py")],
                            env=env, stdout=open(root + "/log", "wb"),
                            stderr=subprocess.STDOUT)
    atexit.register(lambda: (proc.terminate(), shutil.rmtree(root, ignore_errors=True)))
    time.sleep(1.2)

    # 1) ttl= clamps: anonym bis zur Kappe (4h File / 7d Dir), darueber 403 mit
    #    Hint; eine Account-Session schaltet bis 14d frei (Contract seit 1.55.0)
    api = call("/api")
    file_max, dir_max = 14 * 86400, api["dir_ttl_seconds"]["max"]
    j = call("/?name=t.txt&ttl=1h", b"x")
    check("ttl=1h -> clamp min 4h", j["expires_in"] == 14400, j["expires_in"])
    code, ej = err("/?name=t.txt&ttl=24h", b"x")
    check("anonym ttl=24h -> 403 + hint", code == 403 and "hint" in ej, (code, ej))
    code, ej = err("/?name=t.txt&ttl=30d", b"x")
    check("anonym ttl=30d -> 403", code == 403, (code, ej))
    j = call("/?dir=1&name=gaps-dir-a&ttl=2d", b"")
    e = dir_expires_in(j)
    check("Dir ttl=2d -> 172800", e == 172800, (e, sorted(j)))
    code, ej = err("/?dir=1&name=gaps-dir-b&ttl=100d", b"")
    check("anonym Dir ttl=100d -> 403", code == 403, (code, ej))
    tok = _session(os.path.join(root, "users.json"))
    j = call("/?name=t.txt&ttl=30d", b"x", headers={"X-Throway-Session": tok})
    check("Session ttl=30d -> clamp 14d", j["expires_in"] == file_max, j["expires_in"])
    j = call("/?dir=1&name=gaps-dir-c&ttl=100d", b"", headers={"X-Throway-Session": tok})
    e = dir_expires_in(j)
    check("Session Dir ttl=100d -> clamp max", e == dir_max, (e, dir_max))

    # 2) once=1 + share -> 400 (1.45.8: war still akzeptiert, once ignoriert)
    try:
        call("/?once=1&share=oncekey", b"x")
        check("once+share abgelehnt", False, "ging durch")
    except urllib.error.HTTPError as e:
        check("once+share abgelehnt", e.code in (400, 404), e.code)

    # 3) ?download=1 -> Attachment-Disposition
    _, body = call("/?name=d.bin", b"\x00\x01", raw=True)
    fid = json.loads(body)["id"]
    resp, _ = call(f"/{fid}?download=1", raw=True)
    cd = resp.headers.get("Content-Disposition", "")
    check("download=1 -> attachment", "attachment" in cd, cd)

    # 4) Zip-Inhalte wirklich entpackbar UND korrekt
    call("/?dir=1&name=zips-dir", b"")
    MP = (b"--z\r\nContent-Disposition: form-data; name=\"f\"; filename=\"a.txt\"\r\n"
          b"Content-Type: text/plain\r\n\r\nINHALT-A\r\n--z\r\n"
          b"Content-Disposition: form-data; name=\"f\"; filename=\"b.txt\"\r\n"
          b"Content-Type: text/plain\r\n\r\nINHALT-B\r\n--z--\r\n")
    r = urllib.request.Request(BASE + "/d/zips-dir", data=MP, method="POST")
    r.add_header("User-Agent", "curl/8.0")
    r.add_header("Content-Type", "multipart/form-data; boundary=z")
    urllib.request.urlopen(r).read()
    r = urllib.request.Request(BASE + "/d/zips-dir?zip=1")
    r.add_header("User-Agent", "curl/8.0")
    zf = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(r).read()))
    names = sorted(zf.namelist())
    check("Dir-Zip enthaelt a+b", names == ["a.txt", "b.txt"], names)
    check("Dir-Zip Inhalt korrekt",
          zf.read("a.txt") == b"INHALT-A" and zf.read("b.txt") == b"INHALT-B")

    r = urllib.request.Request(BASE + "/", data=MP, method="POST")
    r.add_header("User-Agent", "curl/8.0")
    r.add_header("Content-Type", "multipart/form-data; boundary=z")
    bid = json.loads(urllib.request.urlopen(r).read())["id"]
    r = urllib.request.Request(BASE + f"/{bid}")
    r.add_header("User-Agent", "curl/8.0")
    zf2 = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(r).read()))
    check("Bundle-Antwort ist valides Zip mit 2 Files",
          sorted(zf2.namelist()) == ["a.txt", "b.txt"], zf2.namelist())

    # 5) GET /d Filter + sort
    call("/?dir=1&name=filter-a", b"")
    call("/?dir=1&name=filter-b&listed=1&tag=q1", b"")
    j = call("/d?q=filter-b")
    check("/d?q= filtert", j["total"] == 1 and j["dirs"][0]["name"] == "filter-b", j.get("total"))
    j = call("/d?sort=name&order=asc")
    names = [d["name"] for d in j["dirs"]]
    check("/d sort=name asc", names == sorted(names), names)

    # 6) Leer-Upload (0 Bytes)
    j = call("/?name=leer.txt", b"")
    check("Leerdatei 200, size 0", j["size"] == 0, j)
    _, body = call(f"/{j['id']}", raw=True)
    check("Leerdatei lesbar, 0 bytes", body == b"")

    # 7) PATCH auf fehlender Datei -> 404
    try:
        call("/deadbeef0000000f", b"x", method="PATCH")
        check("PATCH fehlt -> 404", False, "ging")
    except urllib.error.HTTPError as e:
        check("PATCH fehlt -> 404", e.code == 404, e.code)

    # 8) Idempotenz via ?idem= Query
    a = call("/?name=i1.txt&idem=kw1", b"data1")
    b2 = call("/?name=i1.txt&idem=kw1", b"data1")
    check("idem= Query: gleiche id",
          a["id"] == b2["id"] and b2.get("idempotent_replay") is True,
          (a["id"], b2["id"]))

    # 9) 1.74.0: Video spielt online (inline) + Range/206 auf jedem File-Serve.
    #    Malformed / mehrere Ranges / fremde Unit / Start jenseits der Datei /
    #    If-Range veraltet -> der volle 200 (kein 416; RFC 7233: MAY ignore).
    BR = {"User-Agent": "Mozilla/5.0 (Macintosh) AppleWebKit/605.1.15"}
    clip = (b"VIDE" * 260)[:1000]
    vid = call("/?name=gap-clip.mp4", clip)["id"]
    resp, body = call(f"/{vid}", headers=BR, raw=True)
    cd = resp.headers.get("Content-Disposition", "")
    check("Video inline (nativer Player, Name bleibt)",
          resp.status == 200 and cd.startswith("inline; filename=") and body == clip, cd)
    check("Accept-Ranges: bytes", resp.headers.get("Accept-Ranges") == "bytes")
    resp, _ = call(f"/{vid}?download=1", headers=BR, raw=True)
    check("Video ?download=1 -> attachment", "attachment" in resp.headers.get("Content-Disposition", ""))
    resp, body = call(f"/{vid}", headers={**BR, "Range": "bytes=100-199"}, raw=True)
    check("Range -> 206 + Content-Range",
          resp.status == 206 and body == clip[100:200]
          and resp.headers.get("Content-Range") == "bytes 100-199/1000",
          (resp.status, resp.headers.get("Content-Range")))
    resp, body = call(f"/{vid}", headers={**BR, "Range": "bytes=-50"}, raw=True)
    check("Suffix-Range -> letzte 50 Bytes", resp.status == 206 and body == clip[-50:], resp.status)
    for bad in ("bytes=100-50", "bytes=0-1,5-6", "items=0-1", "bytes=1000-"):
        resp, body = call(f"/{vid}", headers={**BR, "Range": bad}, raw=True)
        check(f"Range {bad!r} ignoriert -> voller 200", resp.status == 200 and body == clip, resp.status)
    resp, _ = call(f"/{vid}", headers={**BR, "Range": "bytes=100-199", "If-Range": '"stale"'}, raw=True)
    check("If-Range veraltet -> voller 200", resp.status == 200, resp.status)

    # 10) 1.75.0: Audio (Hörbücher) — .m4b ist audio/mp4 und spielt inline; die
    #     Audio-Kappe (64 MB) liegt ueber der ordinary (5 MB); beide Ringe sehen
    #     sich nicht (Video bleibt 5 MB).
    BUCH = b"M4B" * 1000
    buch = call("/?name=gap-buch.m4b", BUCH)
    resp, _ = call(f"/{buch['id']}", headers=BR, raw=True)
    check(".m4b -> audio/mp4, inline mit Name",
          buch["content_type"] == "audio/mp4"
          and resp.headers.get("Content-Disposition", "").startswith("inline; filename="),
          (buch["content_type"], resp.headers.get("Content-Disposition")))
    resp, body = call(f"/{buch['id']}", headers={**BR, "Range": "bytes=1000-1999"}, raw=True)
    check("Audio Range -> 206", resp.status == 206 and len(body) == 1000
          and resp.headers.get("Content-Range") == f"bytes 1000-1999/{len(BUCH)}", resp.headers.get("Content-Range"))
    big = (b"AUDI" * (6 * 1024 * 1024 // 4 + 1))[:6 * 1024 * 1024]      # 6 MB: over 5 MB, under 64 MB
    aud = call("/?name=gap-big.mp3", big)
    check("Audio 6 MB passt (Kappe 64 MB, Slot)", aud["size"] == len(big), aud.get("size"))
    #    Der 413-Fruehcheck liest den Body nicht -> roh senden (wie test_413_message);
    #    urllib wuerde beim 6-MB-Body auf eine geschlossene Verbindung einen Broken pipe werfen.
    import socket
    sk = socket.create_connection(("127.0.0.1", PORT), timeout=10)
    sk.sendall(b"POST /?name=gap-big.mp4 HTTP/1.1\r\nHost: t\r\nContent-Length: "
               + str(len(big)).encode() + b"\r\nConnection: close\r\n\r\n" + b"V" * 1024)
    sk.settimeout(5)
    resp = b""
    try:
        while True:
            d = sk.recv(4096)
            if not d:
                break
            resp += d
    except socket.timeout:
        pass
    sk.close()
    check("Video 6 MB -> 413 (bleibt 5 MB), 1 Statuszeile",
          resp.startswith(b"HTTP/1.1 413") and resp.count(b"HTTP/1.1") == 1, resp[:80])

    # 11) 1.76.0: Default unauffindbar — /browse fuehrt NUR listed=1; Flip hin/zurueck;
    #     Muell-Flag ist 400 und speichert nichts.
    secret = call("/?name=gap-secret.txt", b"s")
    resp, body = call("/browse", headers=UA, raw=True)
    check("anonymer Upload NICHT in /browse", secret["id"].encode() not in body, body[:120])
    pub = call("/?name=gap-public.txt&listed=1", b"p")
    resp, body = call("/browse", headers=UA, raw=True)
    check("listed=1 in /browse", pub["id"].encode() in body and pub.get("listed") is True, pub.get("listed"))
    flipped = call(f"/{secret['id']}?listed=1", b"")
    check("Flip listed=1 -> gelistet", flipped.get("listed") is True)
    back = call(f"/{secret['id']}?listed=0", b"")
    resp, body = call("/browse", headers=UA, raw=True)
    check("Flip listed=0 -> weg", back.get("listed") is False and secret["id"].encode() not in body)
    try:
        call("/?name=gap-junk.txt&listed=maybe", b"j")
        check("listed=maybe -> 400", False, "ging durch")
    except urllib.error.HTTPError as e:
        check("listed=maybe -> 400", e.code == 400, e.code)

    proc.terminate()
    fails = [x for x in results if not x]
    print(f"\n{len(results) - len(fails)}/{len(results)} PASS")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
