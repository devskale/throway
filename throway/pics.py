"""pics — event galleries for throway (see RFQ.md + 1.20.0 in RELEASES.md).

Multi-gallery model (since 1.20.0): anyone can create a gallery and becomes
its admin via a per-gallery secret token. One env token
(THROWAWAY_PICS_ADMIN_TOKEN) acts as superadmin across all galleries
(operator moderation duty).

Layout (all inside ROOT/pics/ — one namespace, one 20 GB pool, fixed
90-day lifetime, reject-when-full, never evicted):

    ROOT/pics/<pid>            image bytes (+ <pid>.meta, <pid>.thumb)
    ROOT/pics/g/<gid>.json     gallery meta: {id, token, name, listed, ip,
                               created, expires}
    ROOT/pics/g/<gid>.likes.json     image like counters (+ visitor fps)
    ROOT/pics/g/<gid>.comments.json  guestbook comments (+ their likes)

Interface (the whole surface store.py needs to know):

    get(kit, rest, query)      dispatch GET  /pics/…
    post(kit, rest, qp)        dispatch POST /pics/…

`kit` is the request kit store.py builds per request (see _RequestKit in
store.py, 1.49.0/1.50.0): sending, request context, shared helpers and
config — never the Handler itself. `root` for the storage helpers comes
from kit.root; the engine hooks (sweep, set_thumb_maker, warm_existing)
keep their explicit root parameter.
    sweep(root, now)           delete expired images + galleries
    api_endpoints()            entries for the /api contract
    HELP_TOPICS                entries for /help
    NS                         the namespace dir name ("pics")

Routes:

    POST /pics?create=1[&name=][&listed=1]     create gallery
    GET  /pics                                 gallery index (listed only)
    GET  /pics/g/<gid>                         public gallery (+ upload box)
    POST /pics/g/<gid>?name=                   upload (raw / multipart batch)
    GET  /pics/g/<gid>/<secret>                admin page
    GET  /pics/g/<gid>/<secret>/json           admin listing incl. hidden
    POST /pics/g/<gid>/<secret>                actions: hide|unhide|delete|up|down
    GET  /pics/g/<gid>/<secret>/i/<pid>        admin view of hidden images
    GET  /pics/i/<pid>                         public image (?thumb=1)
    POST /pics/i/<pid>?like=1                  toggle image like (pseudonymous)
    POST /pics/g/<gid>?comment=1               add comment (form/JSON: name, text)
    POST /pics/g/<gid>?clike=<cid>             toggle comment like
    GET  /pics/g/<gid>?likes=1                 cheap counts (poll for live ranking)
    GET  /pics/g/<gid>[&sort=likes]            gallery view (sort=likes: ranking)

Hidden images: 404 for everyone except via the owning gallery's admin route.
Everything below the interface line is implementation; tests drive it
through HTTP.
"""
import hashlib
import hmac
import io
import json
import os
import queue
import re
import secrets
import threading
import time

from throway import dirs as _dirs, og, pagecsp, slugid, theme
from throway import storage as _storage

# --- config (own env family, like THROWAWAY_*) ----------------------------

NS = "pics"
PICS_TTL = int(os.environ.get("THROWAWAY_PICS_TTL", "") or 90 * 24 * 3600)
PICS_POOL = int(os.environ.get("THROWAWAY_PICS_POOL_BYTES", "") or 20 * 1024**3)
PICS_MAX_FILE = int(os.environ.get("THROWAWAY_PICS_MAX_FILE_BYTES", "") or 30 * 1024**2)
PICS_RETRY_AFTER = 300          # 507 Retry-After — eine Quelle, help + _err nutzen sie (CR 1.48.2)
PICS_EDGE = int(os.environ.get("THROWAWAY_PICS_EDGE_PX", "") or 2048)
# 1.39.2: erlaubte srcset-Thumb-Breiten (?thumb=N). Der Default (thumb=1)
# bleibt store.THUMB_PX (96px); grid-zellen liefern 3 Kandidaten.
THUMB_WIDTHS = (160, 320, 640)
# sizes entspricht dem echten Grid: minmax(120px,1fr) mit gap 6px
# (embed) bzw. 10px (admin/gallery) — daher je Viewportbreite die
# tatsaechliche Spaltenzahl, nicht eine geratene vw-Quote. Chrome waehlt
# bei nicht statisch aufloesbarem Layout vorsichtig die groesste Kandidat-
# URL; eine zu kleine Quote erzwingt genau das (verifiziert).
#   ~<420px: 2 Spalten (46vw)  |  ~420-900: 3 (30vw)  |  >900: 5-7 (17vw)
_SIZES = "(max-width:420px) 46vw, (max-width:900px) 30vw, 17vw"
PICS_QUALITY = int(os.environ.get("THROWAWAY_PICS_QUALITY", "") or 90)
PICS_QUALITY_FLOOR = int(os.environ.get("THROWAWAY_PICS_QUALITY_FLOOR", "") or 65)
PICS_TARGET = int(os.environ.get("THROWAWAY_PICS_TARGET_BYTES", "") or 1024 * 1024)  # HQ cap
PICS_MAX_PIXELS = int(os.environ.get("THROWAWAY_PICS_MAX_PIXELS", "") or 50_000_000)
PICS_ADMIN_TOKEN = os.environ.get("THROWAWAY_PICS_ADMIN_TOKEN", "")  # superadmin
PICS_PAGE = 60          # gallery thumbs per page
PICS_ADMIN_PAGE = 48    # admin thumbs per page
PICS_JSON_CAP = 2000    # max images in agent JSON listings
PICS_MAX_COMMENTS = int(os.environ.get("THROWAWAY_PICS_MAX_COMMENTS", "") or 500)
PICS_COMMENT_COOLDOWN = int(os.environ.get("THROWAWAY_PICS_COMMENT_COOLDOWN", "") or 20)
PICS_COMMENT_MAX_LEN = 500            # chars after strip
PICS_NAME_MAX_LEN = 40                # display name cap
PICS_LIKE_FP_CAP = 500                # visitor fingerprints kept per object

# HEIC/HEIF/AVIF brand codes — decode support depends on pillow-heif
try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except Exception:                                # pragma: no cover
    pillow_heif = None

HEIC_BRANDS = (b"heic", b"heix", b"hevc", b"heim", b"heis",
               b"mif1", b"msf1", b"avif")

_HEX = re.compile(r"^[0-9a-f]{4,32}$")
# object ids (pids, unnamed gids): slug-slug-slug (1.67.0) or legacy hex
# (pre-1.67.0 objects, bis sie ablaufen) — comment-cids bleiben hex.
# Ein Muster fuer beide; path-safety bleibt: nur [a-z-]/[0-9a-f], kein
# Traversal. Gallery keys: dir-style memorable names (create-or-get,
# 5-32 chars [a-z0-9-], >=1 letter, not reserved — store._valid_name).
_ID = re.compile(r"^(?:[0-9a-f]{4,32}|[a-z]{3,11}(?:-[a-z]{3,11}){2})$")
# 1.75.2: bis 35 Zeichen — vor dem Fix (slugid.MAX_LEN) erzeugte Galerien
# hatten bis zu 35 Zeichen lang Ids und waren unerreichbar; laenger als 35
# konnte kein Slug je sein. Neue Ids bleiben <= 32.
_GID = re.compile(r"^[a-z0-9][a-z0-9-]{3,34}$")


def _valid_gid(gid):
    if not _GID.match(gid or ""):
        return False
    # a name needs a letter; a random hex-16 id may have none (1.87.10)
    return bool(re.search(r"[a-z]", gid)) or slugid.is_opaque_id(gid)


class PicError(Exception):
    """A rejected upload: (http_code, message)."""
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code, self.msg = code, msg


# --- domain: image pipeline (pure, no fs) ---------------------------------

def looks_heic(data):
    return len(data) >= 12 and data[4:8] == b"ftyp" and data[8:12] in HEIC_BRANDS


def strip_jpeg_exif(data):
    """Losslessly remove metadata segments (APP1 = EXIF/XMP incl. GPS,
    APP13 = Photoshop/IPTC, COM = comments) from a JPEG. Pixels stay
    byte-identical — only metadata chunks are cut out of the container.
    JFIF (APP0) and ICC colour profile (APP2) are kept. Returns the input
    unchanged on any structural surprise (play safe over clever)."""
    if data[:2] != b"\xff\xd8" or data[-2:] != b"\xff\xd9":
        return data
    out = bytearray(b"\xff\xd8")
    i, n = 2, len(data)
    try:
        while i + 4 <= n:
            if data[i] != 0xFF:
                return data
            marker = data[i + 1]
            if marker == 0xFF:                       # padding
                i += 1
                continue
            if marker == 0xD9:                       # EOI
                out += data[i:i + 2]
                return bytes(out)
            if marker == 0xDA:                       # SOS: entropy data follows
                out += data[i:]
                return bytes(out)
            if 0xD0 <= marker <= 0xD7 or marker == 0x01:   # standalone
                out += data[i:i + 2]
                i += 2
                continue
            seg_len = int.from_bytes(data[i + 2:i + 4], "big")
            if seg_len < 2 or i + 2 + seg_len > n:
                return data
            if marker not in (0xE1, 0xED, 0xFE):     # drop EXIF/XMP/PS/COM
                out += data[i:i + 2 + seg_len]
            i += 2 + seg_len
    except Exception:
        return data
    return data


_KEEP_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
_PNG_SIG = b"\x89PNG\r\n\x1a\n"
_PNG_DROP_CHUNKS = frozenset((b"eXIf", b"tEXt", b"zTXt", b"iTXt"))


def strip_png_metadata(data):
    """Losslessly remove EXIF/text metadata chunks (eXIf, tEXt, zTXt, iTXt)
    from a PNG while preserving pixels (IDAT) and color profile chunks.
    Returns the input unchanged on any structural surprise."""
    if not data.startswith(_PNG_SIG):
        return data
    out = bytearray(_PNG_SIG)
    i, n = 8, len(data)
    try:
        while i + 12 <= n:
            clen = int.from_bytes(data[i:i + 4], "big")
            ctype = data[i + 4:i + 8]
            end = i + 12 + clen
            if end > n:
                return data
            if ctype not in _PNG_DROP_CHUNKS:
                out += data[i:end]
            i = end
            if ctype == b"IEND":
                return bytes(out)
    except Exception:
        return data
    return data


def strip_webp_metadata(data):
    """Losslessly remove EXIF and XMP metadata chunks from a WebP RIFF
    container and clear their presence bits in VP8X. Pixels stay byte-
    identical. Returns the input unchanged on any structural surprise."""
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return data
    chunks = []
    i, n = 12, len(data)
    dropped = False
    try:
        while i + 8 <= n:
            fourcc = data[i:i + 4]
            clen = int.from_bytes(data[i + 4:i + 8], "little")
            pad = clen & 1
            end = i + 8 + clen + pad
            if end > n:
                return data
            if fourcc in (b"EXIF", b"XMP "):
                dropped = True
            else:
                chunks.append((fourcc, bytearray(data[i:end])))
            i = end
    except Exception:
        return data
    if not dropped:
        return data
    body = bytearray(b"WEBP")
    for fourcc, raw in chunks:
        if fourcc == b"VP8X" and len(raw) >= 12:
            raw[8] &= ~0x0C  # clear EXIF (0x08) and XMP (0x04) flags
        body += raw
    return b"RIFF" + len(body).to_bytes(4, "little") + bytes(body)


def process_image(data):
    """Validate + recompress one image (RFQ FR-5, 1.26.0). Returns
    (bytes, ctype, w, h).

    Rule (Johann): **nur komprimieren, wenn die Pixel zu gross sind.**
      * max(w, h) <= PICS_EDGE (2048px) and the format is web-friendly
        (JPEG/PNG/WebP) -> the ORIGINAL bytes are kept byte-identical.
        For JPEGs, EXIF/GPS/Photoshop/comment segments are removed
        losslessly (container surgery, zero pixel change) so event
        photos never leak coordinates.
      * larger images are downscaled to PICS_EDGE and encoded as WebP,
        starting at PICS_QUALITY (90) and stepping the quality down in
        5-point steps only while the result exceeds PICS_TARGET
        (default 1 MB), floor PICS_QUALITY_FLOOR. Alpha is preserved.
    GIFs always pass through untouched (animation survives). HEIC/AVIF
    must always transcode (browsers cannot display them); the re-encode
    drops their metadata. Raises PicError on anything else.
    """
    if not data:
        raise PicError(400, "empty body")
    from PIL import Image, ImageOps   # lazy: throway must start without Pillow
    Image.MAX_IMAGE_PIXELS = PICS_MAX_PIXELS
    if data[:3] == b"GIF":
        try:
            with Image.open(io.BytesIO(data)) as im:
                w, h = im.size
        except Exception:
            w = h = 0
        return data, "image/gif", w, h
    if looks_heic(data) and pillow_heif is None:
        raise PicError(400, "HEIC/AVIF upload not supported on this server "
                            "(missing pillow-heif)")
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        raise PicError(400, "not a decodable image (jpeg/png/webp/gif/heic)")
    try:
        w, h = im.size
        fmt = im.format
        if fmt in _KEEP_FORMATS and max(w, h) <= PICS_EDGE:
            im.close()
            if fmt == "JPEG":
                data = strip_jpeg_exif(data)     # lossless metadata strip
            elif fmt == "PNG":
                data = strip_png_metadata(data)
            elif fmt == "WEBP":
                data = strip_webp_metadata(data)
            return data, _KEEP_FORMATS[fmt], w, h
        im = ImageOps.exif_transpose(im)
        if im.mode in ("P", "PA", "LA", "RGBA"):
            im = im.convert("RGBA")              # keep transparency in WebP
        elif im.mode != "RGB":
            im = im.convert("RGB")
        if max(im.size) > PICS_EDGE:
            im.thumbnail((PICS_EDGE, PICS_EDGE))
        w, h = im.size
        best = None
        q = PICS_QUALITY
        while True:
            buf = io.BytesIO()
            im.save(buf, "WEBP", quality=q, method=4)
            out = buf.getvalue()
            if best is None or len(out) < len(best):
                best = out
            if len(out) <= PICS_TARGET or q <= PICS_QUALITY_FLOOR:
                break
            q = max(PICS_QUALITY_FLOOR, q - 5)
        return best, "image/webp", w, h
    except PicError:
        raise
    except Exception:
        raise PicError(400, "not a decodable image (jpeg/png/webp/gif/heic)")
    finally:
        try:
            im.close()
        except Exception:
            pass


# --- domain: image storage (meta sidecars like throway) ---------------------

def _dir(root):
    return os.path.join(root, NS)


def _path(root, pid):
    return os.path.join(root, NS, pid)


def _meta_path(root, pid):
    return _path(root, pid) + ".meta"


def load_meta(root, pid):
    # P6: mit with — json.load(open(..)) leakt das Handle bis zum GC
    try:
        with open(_meta_path(root, pid), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def save_meta(root, pid, meta):
    _storage.atomic_json(_meta_path(root, pid), meta)


def pics_size(root):
    """Bytes used by stored images (excl. .meta/.thumb sidecars)."""
    total, d = 0, _dir(root)
    try:
        names = os.listdir(d)
    except OSError:
        return 0
    for f in names:
        if _ID.match(f):
            try:
                total += os.path.getsize(os.path.join(d, f))
            except OSError:
                pass
    return total


def remove_pic(root, pid):
    """Delete one image + all its sidecars. Idempotent."""
    fp = _path(root, pid)
    for p in (fp, _meta_path(root, pid), fp + ".thumb",
              *(f"{fp}.thumb{w}" for w in THUMB_WIDTHS)):      # 1.87.8: srcset widths too
        try:
            os.remove(p)
        except OSError:
            pass


SWEEP_INTERVAL = float(os.environ.get("THROWAWAY_PICS_SWEEP_INTERVAL", "") or 30)
_last_sweep = 0.0          # monotonic; pro Prozess gedrosselter Auto-Sweep


def sweep(root, now=None):
    """Delete expired images AND expired galleries (fixed PICS_TTL).
    1.40.1: gedrosselt — vorher lief dieser Full-Scan (listdir + je Bild
    ein .meta-Read) bei JEDEM Bild- und Galerie-Request; auf der HDD
    bedeutet das O(Pool)-Random-Reads pro geliefertem Thumb — messbar
    als TTFB-Ausreißer bis Sekunden unter Last. Bei 90 Tagen TTL ist
    eine Genauigkeit von SWEEP_INTERVAL Sekunden mehr als genug.
    Aufrufer mit explizitem now= (Periodikum, Tests) umgehen die Drossel."""
    global _last_sweep
    if now is None:
        if time.monotonic() - _last_sweep < SWEEP_INTERVAL:
            return
        _last_sweep = time.monotonic()
    now = now if now is not None else time.time()
    d = _dir(root)
    try:
        names = os.listdir(d)
    except OSError:
        return
    for f in names:
        if not _ID.match(f):
            # 1.87.8: thumbs whose image is gone (left behind before 1.87.8,
            # or finished by the warmer during the delete)
            base, _, width = f.partition(".thumb")
            if _ID.match(base) and (width.isdigit() or f == base + ".thumb") \
                    and not os.path.exists(_path(root, base)):
                remove_pic(root, base)
            continue
        m = load_meta(root, f)
        expires = (m or {}).get("expires")
        if expires is None:
            try:
                expires = os.path.getmtime(_path(root, f)) + PICS_TTL
            except OSError:
                continue
        if expires < now:
            remove_pic(root, f)
    gallery_sweep(root, now)


def all_pics(root, gid=None):
    """All live images as [(pid, meta)] — optionally scoped to one gallery.
    Sweeps expired ones first."""
    sweep(root)
    d, out = _dir(root), []
    try:
        names = os.listdir(d)
    except OSError:
        return []
    for f in names:
        if not _ID.match(f):
            continue
        m = load_meta(root, f)
        if m and (gid is None or m.get("gid") == gid):
            out.append((f, m))
    return out


def _sorted_visible(items, likes=None, stars=None):
    vis = [(pid, m) for pid, m in items if not m.get("hidden")]
    rank = {pid: i for i, pid in enumerate(stars or [])}
    if likes is None:
        base = lambda t: (t[1].get("order", 0), -t[1].get("created", 0))
    else:          # &sort=likes — most liked first, curated order ties
        base = lambda t: (-likes.get(t[0], 0), t[1].get("order", 0),
                          -t[1].get("created", 0))
    vis.sort(key=lambda t: (rank.get(t[0], len(rank)),) + base(t))
    return vis


def _parse_stars(query):
    """?stars=<id>,<id> — nur bekannte ID-Formen (slug|legacy hex),
    dedupe, keep link order."""
    out = []
    if "stars=" in query:
        for kv in query.split("&"):
            if kv.startswith("stars="):
                for pid in kv[6:].split(","):
                    pid = pid.strip()
                    if _ID.match(pid) and pid not in out:
                        out.append(pid)
    return out


# --- thumb warmer (1.40.0) -----------------------------------------------
# Cold-Generation war der letzte Langsam-Faktor beim Galerie-Laden: der
# ERSTE Besucher zahlte ~0,3-0,5 s CPU (Pillow decode/resize/encode) fuer
# jede (Bild, Breite)-Kombination — bei 102 Bildern fuellten sich die
# letzten Grid-Zellen langsamer als die ersten. Der Warmer erzeugt alle
# Whitelist-Breiten VOR dem ersten Request: nach jedem Upload/Import und
# beim Serverstart (Bestand nachreichen, idempotent). Ein Daemon-Worker
# mit FIFO-Queue, best effort: Fehler werden verworfen, Requests haben
# Vorrang (Pillow gibt die GIL her, sleeps halten CPU/IO zivil).

_warm_q = queue.Queue()
_warm_started = False
_make_thumb_cb = None      # von store.py registriert (DI — kein store-Import:
                           # store hat modul-level Side-Effects, ein zweiter
                           # Import wäre ein zweiter Store)


def set_thumb_maker(fn):
    """store.py (bzw. Tests) registriert hier seine _make_thumb-Funktion."""
    global _make_thumb_cb
    _make_thumb_cb = fn


def _warm_worker():
    while True:
        root, pid = _warm_q.get()
        try:
            fp = _path(root, pid)
            if not os.path.isfile(fp):
                continue                 # inzwischen abgelaufen/gelöscht
            for w in THUMB_WIDTHS:
                tp = f"{fp}.thumb{w}"
                if os.path.isfile(tp):
                    continue             # schon da (Request hat gewonnen)
                try:
                    if _make_thumb_cb:
                        _make_thumb_cb(fp, tp, w)
                except Exception:
                    pass                 # best effort — Request fällt auf
                time.sleep(0.05)         # Generierung zurück, nie vollständig
        finally:
            _warm_q.task_done()


def _warm_kick(root, pid):
    global _warm_started
    if not _warm_started:
        _warm_started = True
        threading.Thread(target=_warm_worker, daemon=True,
                         name="pics-thumb-warmer").start()
    _warm_q.put((root, pid))


def warm_existing(root):
    """Serverstart: fehlende Thumbs des Bestands nachreichen (idempotent —
    nur (Bild, Breite)-Paare ohne Datei auf der Platte landen in der Queue;
    nach dem ersten vollen Warm-Lauf sind Neustarts daher No-Ops).
    Setzt voraus, dass set_thumb_maker() gerufen wurde (macht store.py main)."""
    d = _dir(root)
    if not os.path.isdir(d):
        return
    for f in os.listdir(d):
        if not f.endswith(".meta"):
            continue
        pid = f[:-5]
        if _ID.match(pid) and os.path.isfile(_path(root, pid)):
            _warm_kick(root, pid)


def store_pic(root, data, name, ip, gid, dedupe=True, bump=None, slug=True):
    """Process and store one upload into gallery gid. Returns (pid, meta,
    duplicate). With dedupe, an identical image (sha256 of the stored
    bytes) already in THIS gallery is returned instead of stored twice —
    idempotent uploads for event walls and re-imports."""
    g = load_gallery(root, gid)
    if not g:
        raise PicError(404, "gallery not found")
    out, ctype, w, h = process_image(data)
    used = pics_size(root)
    if used + len(out) > PICS_POOL:
        raise PicError(507, "gallery pool full — admin must delete images "
                            f"or wait for expiry (used {_fmt(used)} of {_fmt(PICS_POOL)})")
    sha = hashlib.sha256(out).hexdigest()
    if dedupe:
        for pid_e, m_e in all_pics(root, gid):
            if m_e.get("sha256") == sha:
                return pid_e, m_e, True        # idempotent: existing wins
    pid = slugid.new_id(exists=lambda k: os.path.exists(_path(root, k)), slug=slug)
    d = _dir(root)
    os.makedirs(d, exist_ok=True)
    tmp = os.path.join(d, pid + ".part")
    with open(tmp, "wb") as f:
        f.write(out)
    os.replace(tmp, _path(root, pid))          # atomic: no half-written pic
    now = time.time()
    items = [t for t in all_pics(root, gid)]
    order = min([m.get("order", 0) for _, m in items] or [1]) - 1  # newest first
    meta = {
        "created": now, "expires": now + PICS_TTL, "ip": ip, "gid": gid,
        "name": (name or pid)[:128], "orig_size": len(data), "size": len(out),
        "ctype": ctype, "w": w, "h": h, "hidden": False, "order": order,
        "sha256": sha,
    }
    save_meta(root, pid, meta)
    touch_gallery(root, gid, now)              # sliding gallery lifetime
    try:                                        # count into the shared stats
        if bump:                                # kit.bump_stats (request paths)
            bump(1, len(out))
    except Exception:
        pass                                    # stats are cosmetic — never fail an upload
    _warm_kick(root, pid)                       # 1.40.0: Thumbs vorwärmen
    return pid, meta, False


@_storage.locked("pics")
def moderate(root, pid, action, gid=None):
    """hide | unhide | delete — scoped to one gallery when gid is given."""
    if not _ID.match(pid or ""):
        return False
    m = load_meta(root, pid)
    if not m or not os.path.isfile(_path(root, pid)):
        return False
    if gid is not None and m.get("gid") != gid:
        return False                            # foreign gallery's image
    if action == "delete":
        remove_pic(root, pid)
        return True
    if action == "hide":
        m["hidden"] = True
    elif action == "unhide":
        m["hidden"] = False
    else:
        return False
    save_meta(root, pid, m)
    return True


@_storage.locked("pics")
def reorder(root, pid, delta, gid=None):
    """Move one visible image up (-1) / down (+1), then renumber 0..n-1."""
    vis = _sorted_visible(all_pics(root, gid))
    ids = [p for p, _ in vis]
    if pid not in ids:
        return False
    i = ids.index(pid)
    j = i + delta
    if j < 0 or j >= len(ids):
        return False
    ids[i], ids[j] = ids[j], ids[i]
    for n, p in enumerate(ids):
        m = load_meta(root, p)
        if m:
            m["order"] = n
            save_meta(root, p, m)
    return True


# --- domain: galleries ------------------------------------------------------

# files in g/ that are engagement sidecars, never gallery metas
def _moderation():
    from throway import moderation      # moderation importiert pics — hier lazy
    return moderation


_SIDECAR_SUFFIXES = (".likes.json", ".comments.json")


def g_dir(root):
    return os.path.join(root, NS, "g")


def g_meta_path(root, gid):
    return os.path.join(g_dir(root), gid + ".json")


def load_gallery(root, gid):
    """Gallery meta or None (also None when expired — sweeps it)."""
    if not _valid_gid(gid):
        return None
    try:
        with open(g_meta_path(root, gid), "r", encoding="utf-8") as f:
            g = json.load(f)
    except Exception:
        return None
    if g.get("expires", 0) < time.time():
        remove_gallery(root, gid)
        return None
    return g


def save_gallery(root, g):
    os.makedirs(g_dir(root), exist_ok=True)
    _storage.atomic_json(g_meta_path(root, g["id"]), g)


@_storage.locked("pics")
def remove_gallery(root, gid):
    for p in (g_meta_path(root, gid),
              _likes_path(root, gid), _likes_path(root, gid) + ".part",
              _comments_path(root, gid), _comments_path(root, gid) + ".part"):
        try:
            os.remove(p)
        except OSError:
            pass


@_storage.locked("pics")
def create_gallery(root, name, listed, ip, slug=True):
    """Create (or get, for key-shaped names) a gallery with its own admin
    token. Mirrors dirs: a valid dir-style name ([a-z0-9-], 5-32, >=1
    letter, not reserved) becomes the gallery's key under /pics/g/<name>
    (create-or-get, idempotent); anything else is a display name on a
    fresh slug id (1.67.0). Returns (gid, meta, existed). The token is only
    meaningful for the creator: an existing named gallery is returned
    WITHOUT its token (never leak it to someone who just knows the name)."""
    now = time.time()
    if name and _GID.match(name) and _dirs.valid_name(name)[0]:
        existing = load_gallery(root, name)
        if existing:
            return name, existing, True
        gid = name
    else:
        gid = slugid.new_id(exists=lambda k: os.path.exists(g_meta_path(root, k)),
                           slug=slug)
    g = {
        "id": gid, "token": secrets.token_hex(24),
        "name": (name or "")[:80], "listed": bool(listed), "ip": ip,
        "created": now, "expires": now + PICS_TTL,   # slides on upload
    }
    save_gallery(root, g)
    return gid, g, False


# --- domain: likes & comments (sidecars per gallery) ------------------------

def _likes_path(root, gid):
    return os.path.join(g_dir(root), gid + ".likes.json")


def _comments_path(root, gid):
    return os.path.join(g_dir(root), gid + ".comments.json")


def load_likes(root, gid):
    """Image like counters + visitor fingerprints, one sidecar per gallery."""
    try:
        with open(_likes_path(root, gid), "r", encoding="utf-8") as f:
            lk = json.load(f)
    except Exception:
        return {"v": 1, "imgs": {}}
    if not isinstance(lk.get("imgs"), dict):
        return {"v": 1, "imgs": {}}
    return lk


def save_likes(root, gid, lk):
    os.makedirs(g_dir(root), exist_ok=True)
    _storage.atomic_json(_likes_path(root, gid), lk)


def load_comments(root, gid):
    try:
        with open(_comments_path(root, gid), "r", encoding="utf-8") as f:
            cl = json.load(f)
    except Exception:
        return {"v": 1, "list": []}
    if not isinstance(cl.get("list"), list):
        return {"v": 1, "list": []}
    return cl


def save_comments(root, gid, cl):
    os.makedirs(g_dir(root), exist_ok=True)
    _storage.atomic_json(_comments_path(root, gid), cl)


def likes_map(root, gid):
    """{pid: n} for one gallery (public counters only)."""
    return {p: e.get("n", 0) for p, e in load_likes(root, gid)["imgs"].items()}


def _fp(g, ip, ua):
    """Pseudonymous visitor fingerprint — keyed by the gallery's own secret
    token, never exposed in any response."""
    basis = "|".join((g.get("id", ""), g.get("token", ""), ip or "",
                      (ua or "")[:120]))
    return hashlib.sha256(basis.encode()).hexdigest()[:16]


def _toggle_obj_like(entry, fp):
    """Flip one like on an {n, fp} entry; returns (likes, liked) after."""
    fps = entry.get("fp") or []
    if fp in fps:
        fps.remove(fp)
        entry["n"] = max(0, entry.get("n", 0) - 1)
        liked = False
    else:
        fps.append(fp)
        entry["n"] = entry.get("n", 0) + 1
        liked = True
    entry["fp"] = fps[-PICS_LIKE_FP_CAP:]      # keep the newest for dedup
    return entry["n"], liked


@_storage.locked("pics")
def toggle_image_like(root, pid, ip, ua):
    """Like/unlike one image (toggle per visitor fingerprint). Same
    visibility rules as _serve: hidden/expired/gone -> None."""
    if not _ID.match(pid or ""):
        return None
    sweep(root)
    m = load_meta(root, pid)
    if not m or not os.path.isfile(_path(root, pid)):
        return None
    if m.get("expires", 0) < time.time():
        remove_pic(root, pid)
        return None
    if m.get("hidden"):
        return None
    gid = m.get("gid")
    g = load_gallery(root, gid) if gid else None
    if not g:
        return None
    lk = load_likes(root, gid)
    entry = lk["imgs"].setdefault(pid, {"n": 0, "fp": []})
    n, liked = _toggle_obj_like(entry, _fp(g, ip, ua))
    save_likes(root, gid, lk)
    return n, liked


@_storage.locked("pics")
def toggle_comment_like(root, gid, cid, ip, ua):
    g = load_gallery(root, gid)
    if not g or not _HEX.match(cid or ""):  # cids bleiben hex (kein Slug)
        return None
    cl = load_comments(root, gid)
    for c in cl["list"]:
        if c.get("id") == cid:
            n, liked = _toggle_obj_like(c, _fp(g, ip, ua))
            save_comments(root, gid, cl)
            return n, liked
    return None


_cmt_last = {}                       # ip -> ts (spam cooldown, RAM only)


@_storage.locked("pics")
def add_comment(root, gid, name, text, ip):
    """Append a guestbook comment. Returns (comment, None) on success or
    (None, (http_code, message)). The cooldown lives in process RAM — a
    restart simply clears it, nothing personal is persisted with the
    comment (no IP, no fingerprint)."""
    g = load_gallery(root, gid)
    if not g:
        return None, (404, "gallery not found")
    name = " ".join((name or "").split())[:PICS_NAME_MAX_LEN]
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(ln.strip() for ln in text.split("\n")).strip()
    text = text[:PICS_COMMENT_MAX_LEN]
    if not text:
        return None, (400, "comment text required")
    now = time.time()
    if now - _cmt_last.get(ip or "", 0) < PICS_COMMENT_COOLDOWN:
        return None, (429, f"one comment per {PICS_COMMENT_COOLDOWN}s per "
                           "visitor — gleich nochmal versuchen")
    cl = load_comments(root, gid)
    if len(cl["list"]) >= PICS_MAX_COMMENTS:
        return None, (400, f"comment limit reached ({PICS_MAX_COMMENTS})")
    c = {"id": secrets.token_hex(4), "name": name or "Guest", "text": text,
         "ts": now, "n": 0, "fp": []}
    cl["list"].append(c)
    save_comments(root, gid, cl)
    _cmt_last[ip or ""] = now
    return c, None


@_storage.locked("pics")
def del_comment(root, gid, cid):
    cl = load_comments(root, gid)
    keep = [c for c in cl["list"] if c.get("id") != cid]
    if len(keep) == len(cl["list"]):
        return False
    cl["list"] = keep
    save_comments(root, gid, cl)
    return True


def public_comment(c):
    return {"id": c["id"], "name": c.get("name", "Guest"),
            "text": c.get("text", ""), "ts": c.get("ts"),
            "likes": c.get("n", 0)}


@_storage.locked("pics")
def touch_gallery(root, gid, now=None):
    """Slide the gallery lifetime forward on uploads."""
    g = load_gallery(root, gid)
    if not g:
        return
    g["expires"] = (now or time.time()) + PICS_TTL
    save_gallery(root, g)


def gallery_sweep(root, now=None):
    """Remove expired gallery metas (their images expired with them)."""
    now = now if now is not None else time.time()
    d = g_dir(root)
    try:
        names = os.listdir(d)
    except OSError:
        return
    for f in names:
        if not f.endswith(".json") or f.endswith(_SIDECAR_SUFFIXES):
            continue    # likes/comments sidecars are not gallery metas
        try:
            with open(os.path.join(d, f), "r", encoding="utf-8") as f:
                g = json.load(f)
            if g.get("expires", 0) < now:
                os.remove(os.path.join(d, f))
        except Exception:
            pass


def all_galleries(root, listed_only=False):
    """Live galleries as [(gid, g)], newest first. Sweeps first."""
    gallery_sweep(root)
    d, out = g_dir(root), []
    try:
        names = os.listdir(d)
    except OSError:
        return []
    for f in names:
        if not f.endswith(".json") or f.endswith(_SIDECAR_SUFFIXES):
            continue
        gid = f[:-len(".json")]
        g = load_gallery(root, gid)
        if g and (not listed_only or g.get("listed")):
            out.append((gid, g))
    out.sort(key=lambda t: -t[1].get("created", 0))
    return out


def gallery_admin_ok(root, gid, secret):
    """Gallery meta if secret is this gallery's token OR the superadmin
    token; None otherwise (constant-time compares, no user enumeration)."""
    g = load_gallery(root, gid)
    if not g or not secret:
        return None
    s = secret.encode()
    if hmac.compare_digest(s, g["token"].encode()):
        return g
    if PICS_ADMIN_TOKEN and hmac.compare_digest(s, PICS_ADMIN_TOKEN.encode()):
        return g
    return None


# --- presentation helpers ---------------------------------------------------

def _fmt(n):
    for unit in ("B", "kB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit != "MB" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def _iso(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def public_meta(kit, pid, m, likes=0):
    base = kit.public_base
    iso = _iso(m["expires"])
    return {
        "id": pid,
        "gid": m.get("gid"),
        "url": f"{base}/pics/i/{pid}",
        "thumb": f"{base}/pics/i/{pid}?thumb=1",
        "name": m.get("name", pid),
        "likes": likes,
        "size": m.get("size"),
        "orig_size": m.get("orig_size"),
        "width": m.get("w"), "height": m.get("h"),
        "content_type": m.get("ctype", "image/webp"),
        "expires_in": int(m.get("expires", 0) - time.time()),
        "expires_at": iso,
        "persistence": {"type": "pics", "expires_at": iso,
                        "extendable_by": "none", "max_age": PICS_TTL},
    }


def gallery_public_meta(kit, gid, g, count):
    return {
        "id": gid,
        "url": f"{kit.public_base}/pics/g/{gid}",
        "name": g.get("name") or gid,
        "listed": bool(g.get("listed")),
        "images": count,
        "created_at": _iso(g.get("created", 0)),
        "expires_at": _iso(g.get("expires", 0)),
        "persistence": {"type": "pics-gallery", "expires_at": _iso(g.get("expires", 0)),
                        "extendable_by": "activity", "max_age": PICS_TTL},
    }


# --- HTML pages (pure functions over data) ---------------------------------

_GALLERY_CSS = (
    ".ghead{display:flex;justify-content:space-between;align-items:center;gap:1rem;margin-bottom:.4rem}.ghead h1{margin:0;min-width:0}.ghead .btn{flex:none}"
    ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:8px;margin:1rem 0}"
    ".grid a{display:block;background:var(--card2);border-radius:var(--r);overflow:hidden}"
    ".grid img{width:100%;aspect-ratio:1;object-fit:cover;display:block}"
    ".pgn{display:flex;align-items:center;gap:.8rem;margin:1.2rem 0;flex-wrap:wrap}"
    ".drop{border:1.5px dashed var(--line);border-radius:calc(var(--r) + 2px);padding:2rem 1rem;text-align:center;"
    "cursor:pointer;background:var(--card);display:block;transition:border-color .15s,background .15s;margin:0 0 1rem;position:relative}"
    ".drop:hover{border-color:var(--muted);background:var(--card2)}"
    ".drop.hover{border-color:var(--brand);border-style:solid;background:var(--card2)}"
    ".drop:focus-within{outline:2px solid var(--brand);outline-offset:2px}"
    ".drop svg{width:32px;height:32px;color:var(--muted);display:block;margin:0 auto .4rem}"
    ".drop .big{font-weight:600;font-size:1.05rem;letter-spacing:-.015em}"
    ".drop .sub{color:var(--muted);font-size:.83rem;margin-top:.2rem}"
    ".drop .meta{margin-top:.45rem}"
    ".srinput{position:absolute;width:1px;height:1px;opacity:0;overflow:hidden;clip:rect(0 0 0 0)}"
    ".meta{color:var(--muted);font-size:.85rem}"
    ".stbar{display:flex;align-items:center;gap:.8rem;flex-wrap:wrap;margin:0 0 .8rem}"
    ".starHint{color:var(--muted);font-size:.85rem;margin:0}"
    ".shareSet{display:inline-flex;align-items:center;gap:.4rem;background:var(--accent);color:var(--on);"
    "border:0;border-radius:var(--r);font-weight:600;font-size:.85rem;padding:.45rem .9rem;"
    "cursor:pointer;min-height:36px}"
    ".shareSet .cnt{font-weight:700}"
    ".shareSet[hidden]{display:none}"
    ".shareSet svg{width:15px;height:15px;fill:currentColor;stroke:currentColor;stroke-width:1.5}"
    "details.embedbox{margin:.8rem 0 0;font-size:.85rem}"
    "details.embedbox summary{cursor:pointer;color:var(--muted)}"
    "details.embedbox input{width:100%;margin-top:.4rem;background:var(--card);"
    "border:1px solid var(--line);border-radius:var(--r);padding:.45rem .6rem;"
    "font:.75rem ui-monospace,monospace;color:var(--ink)}"
    "form.cnew{margin:1.4rem 0 0;display:flex;gap:.6rem;flex-wrap:wrap;align-items:center}"
    "form.cnew input[type=text]{flex:1 1 220px;min-width:0;background:var(--bg);color:var(--ink);min-height:44px;border:1px solid var(--line);"
    "border-radius:var(--r);padding:.4rem .8rem;font-size:1rem}"
    "form.cnew label{display:flex;gap:.4rem;align-items:center;color:var(--muted);font-size:.9rem}"
    "button{min-height:44px;background:var(--accent);color:var(--on);border:0;border-radius:var(--r);"
    "font-weight:560;padding:.5rem 1.2rem;cursor:pointer;transition:opacity .15s}"
    "button:hover{opacity:.85}"
    ".gl{border-bottom:1px solid var(--line);padding:.8rem 0;display:flex;justify-content:space-between;"
    "align-items:center;gap:.6rem;flex-wrap:wrap}"
    ".gl a{color:var(--ink);font-weight:560;text-decoration:none;overflow-wrap:anywhere}"
    ".gl .meta{white-space:nowrap}"
    ".secret{background:var(--card);border-left:3px solid var(--brand);"
    "padding:1rem;margin:1rem 0;overflow-wrap:anywhere}"
    ".secret code{background:var(--card);padding:.1rem .4rem;border-radius:4px}"
)

_UP_JS = (
    "var q=[],done=0,fail=0,busy=false;"
    "var inp=document.getElementById('f'),st=document.getElementById('upstat'),"
    "dzEl=document.getElementById('upDrop');"
    "function upd(){st.textContent=(done||fail||q.length)"
    "? done+' uploaded'+(dupcount?', '+dupcount+' duplicates skipped':'')+(fail?', '+fail+' failed':'')+(q.length?', '+q.length+' waiting':'')"
    ": '';}"
    "function sleep(ms){return new Promise(function(r){setTimeout(r,ms);});}"
    "inp.addEventListener('change',function(){"
    "var n=this.files.length;if(!n)return;"
    "for(var i=0;i<n;i++)q.push(this.files[i]);this.value='';"
    "st.textContent=n+' selected \u2014 uploading\u2026';upd();pump();});"
    "['dragover','dragenter'].forEach(function(ev){"
    "dzEl.addEventListener(ev,function(e){e.preventDefault();dzEl.classList.add('hover');});});"
    "['dragleave','dragend'].forEach(function(ev){"
    "dzEl.addEventListener(ev,function(e){e.preventDefault();dzEl.classList.remove('hover');});});"
    "dzEl.addEventListener('drop',function(e){e.preventDefault();dzEl.classList.remove('hover');"
    "var fl=e.dataTransfer.files,n=0;"
    "for(var i=0;i<fl.length;i++){if(fl[i].type&&fl[i].type.indexOf('image/')!==0)continue;"
    "q.push(fl[i]);n++;}"
    "if(n){st.textContent=n+' selected \u2014 uploading\u2026';pump();return;}"
    "var u=(e.dataTransfer.getData('text/uri-list')||e.dataTransfer.getData('text/plain')||'').trim();"
    "if(/^https?:\\/\\//i.test(u)){importUrl(u);}});"
    "document.addEventListener('paste',function(e){"
    "var t=e.target;"
    "if(t&&(t.tagName==='INPUT'||t.tagName==='TEXTAREA'))return;"
    "var txt=e.clipboardData?e.clipboardData.getData('text/plain'):'';"
    "txt=(txt||'').trim();"
    "if(/^https?:\\/\\//i.test(txt)){e.preventDefault();importUrl(txt);}"
    "});"
    "function importUrl(u){"
    "st.textContent='loading image from link\u2026';"
    "fetch('__P__/pics/g/__GID__?url='+encodeURIComponent(u),"
    "{method:'POST',headers:{'Accept':'application/json'}})"
    ".then(function(r){return r.json().then(function(d){return {ok:r.ok,d:d};});})"
    ".then(function(x){"
    "if(x.ok&&(x.d.id||x.d.imported!=null)){"
    "st.textContent='imported \u2713 '+(x.d.imported!=null?x.d.imported+' images':'1 image');"
    "setTimeout(function(){location.reload();},700);}"
    "else st.textContent='import failed: '+((x.d&&x.d.error)||'unknown error');})"
    ".catch(function(e){st.textContent='import failed: '+e;});}"
    "var dupcount=0;"
    "async function one(f){"
    "for(var a=0;a<3;a++){"
    "var r=await fetch('__P__/pics/g/__GID__?name='+encodeURIComponent(f.name),"
    "{method:'POST',body:f});"
    "if(r.ok){var d=await r.json().catch(function(){return {};});"
    "if(d.duplicate){dupcount++;}return true;}"
    "if(r.status===429){await sleep(61000);continue;}"
    "await sleep(1500);}"
    "return false;}"
    "async function pump(){if(busy)return;busy=true;"
    "while(q.length){var f=q.shift();if(await one(f))done++;else fail++;upd();}"
    "busy=false;if(done&&!fail){location.reload();}}"
)


def _page(kit, title, body, extra_css="", head=""):
    return ("<!doctype html><html lang=en><head><meta charset=utf-8>"
            + kit.meta_mobile
            + f"<title>{kit.html_escape(title)}</title>{head}"
            + f"<style>{kit.base_css}{extra_css}</style></head><body><main>"
            + theme.header(kit.prefix) + body + "</main></body></html>")


def index_html(kit, gals, created=None):
    """Gallery index: create form + listed galleries."""
    e = kit.html_escape
    rows = "".join(
        f"<div class=gl><a href='{kit.prefix}/pics/g/{gid}'>{e(g.get('name') or gid)}</a>"
        f"<span class=meta>{n} image{'' if n == 1 else 's'}</span></div>"
        for gid, g, n in gals)
    created_html = ""
    if created:
        gid, g = created
        pub = f"{kit.public_base}/pics/g/{gid}"
        adm = f"{pub}/{g['token']}"
        created_html = (
            "<div class=secret><b>Gallery created</b><br>"
            f"Public link:<br><code>{e(pub)}</code><br><br>"
            "<b>Your admin link (shown only once, save it now):</b><br>"
            f"<code>{e(adm)}</code><br><br>"
            "<span class=meta>Use the admin link to hide, delete and reorder images. "
            "It is not shown again. If you lose it, it is gone.</span></div>")
    days = max(1, PICS_TTL // 86400)
    return _page(kit, "pics — galleries",
                 "<h1>Galleries</h1>"
                 + f"<p class=meta>Create your own photo gallery. Images expire after {days} days, "
                 + f"max {_fmt(PICS_MAX_FILE)} per image. You get an admin link to "
                 + "hide, delete and sort them.</p>"
                 + "<form class=cnew method=post action='" + kit.prefix + "/pics?create=1'>"
                 + "<input type=text name=name placeholder='Gallery name, e.g. Summer party'>"
                 + "<label><input type=checkbox name=listed value=1> List publicly</label>"
                 + "<button>Create gallery</button></form>"
                 + created_html
                 + f"<h2>Public galleries</h2>{rows or '<p class=meta>No public galleries yet.</p>'}"
                 + kit.agent_hint(
                     f"curl -X POST '{kit.public_base}/pics?create=1&name=party'  # new gallery (JSON incl. admin token)",
                     f"curl -A curl {kit.public_base}/pics                        # this index as JSON",
                 ),
                 _GALLERY_CSS)


_HEART_SVG = ("<svg viewBox='0 0 24 24' aria-hidden='true'>"
               "<path d='M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 "
               "5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 "
               "5.5 0 0 0 0-7.78z'/></svg>")

_STAR_SVG = ("<svg viewBox='0 0 24 24' aria-hidden='true'>"
             "<path d='M12 17.27L18.18 21l-1.64-7.03L22 9.24l-7.19-.61L12 2 "
             "9.19 8.63 2 9.24l5.46 4.73L5.82 21z'/></svg>")

_LB_CSS = (
    # 1.38.2: top/left/right + explicit height instead of inset:0 — in an
    # auto-height iframe inset:0 spans the WHOLE iframe height (thousands of
    # px). The height is driven by _lb_script (host viewport, else fallback).
    "#lb{position:fixed;top:0;left:0;right:0;height:100vh;background:rgba(17,24,39,.93);"
    "display:flex;flex-direction:column;"
    "align-items:center;justify-content:center;z-index:50;padding:2.5rem 3.2rem 1rem}"
    "#lb[hidden]{display:none}"
    # 1.38.2: % not vh — vh is the iframe's full height inside an embed
    "#lb img{max-width:100%;max-height:80%;object-fit:contain;border-radius:6px}"
    "#lb .lbx{position:absolute;top:.5rem;right:.7rem;background:none;border:0;color:#e5e7eb;"
    "font-size:1.5rem;cursor:pointer;min-height:44px;min-width:44px}"
    "#lb .lbnav{position:absolute;top:50%;transform:translateY(-50%);background:rgba(255,255,255,.08);"
    "border:0;color:#e5e7eb;font-size:1.9rem;cursor:pointer;border-radius:10px;min-height:56px;min-width:48px}"
    "#lb .lbprev{left:.4rem}"
    "#lb .lbnext{right:.4rem}"
    "#lb .lbnav:hover,#lb .lbx:hover{background:rgba(255,255,255,.22)}"
    "#lb .lbcap{color:#e5e7eb;font-size:.85rem;margin-top:.6rem;text-align:center;max-width:92vw;"
    "overflow:hidden;text-overflow:ellipsis;white-space:nowrap}"
    "@media(max-width:560px){#lb{padding:1rem 2.8rem .8rem}}"
    "#lb .lblk,#lb .lbsst{display:inline-flex;align-items:center;justify-content:center;gap:6px;margin-top:.55rem;min-height:44px;min-width:44px;"
    "background:none;color:#fff;border:0;padding:0 .4rem;font:600 14px/1 system-ui,-apple-system,sans-serif;cursor:pointer}"
    "#lb .lblk svg,#lb .lbsst svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:2}"
    "#lb .lblk.on svg{fill:#f43f5e;stroke:#f43f5e}"
    "#lb .lbsst.on svg{fill:#f59e0b;stroke:#f59e0b}"
    "#lb .lbacts{display:flex;gap:.9rem;align-items:center;justify-content:center}"
    "#lb .lbshare{display:inline-flex;align-items:center;background:none;border:0;color:#fff;min-height:44px;margin-top:.55rem;padding:0 .3rem;cursor:pointer;"
    "font:600 15px/1 system-ui,-apple-system,sans-serif;text-decoration:underline;text-underline-offset:4px}"
    "#lb .lbshare[hidden]{display:none}"
)

# 1.39.1 a11y (W3C ARIA APG Dialog-Modal): aria-modal=true, tabindex=-1
# (programmatisch fokussierbar, nicht im Tab-Fluss), Caption als
# aria-live=polite (Position "3 von 24" wird vorgelesen). Die Fokusfalle
# + Fokus-Rueckgabe liegen in _lb_script.
_LB_HTML = (
    "<div id=lb hidden role=dialog aria-modal=true aria-label='image viewer' tabindex=-1>"
    "<button type=button class=lbx id=lbx aria-label='close'>&#10005;</button>"
    "<button type=button class='lbnav lbprev' id=lbprev aria-label='previous'>&#8249;</button>"
    "<img id=lbimg alt=''>"
    "<button type=button class='lbnav lbnext' id=lbnext aria-label='next'>&#8250;</button>"
    "<div class=lbcap id=lbcap aria-live=polite></div>"
    "<div class=lbacts><button type=button class='lblk lk' id=lblk hidden aria-pressed=false aria-label='Like image'>" + _HEART_SVG + "<span class=n></span></button>"
    "<button type=button class='lbsst st' id=lbsst hidden aria-pressed=false aria-label='Star image'>" + _STAR_SVG + "</button>"
    "<button type=button class=lbshare id=lbshare hidden data-share=''>Copy link</button>"
    "<a class=lbshare id=lbdl hidden download>Download</a></div>"
    "</div>"
)


def _lb_items(imgs):
    """Lightbox-Array als JSON — geteilt von _lb_script (gebacken) und dem
    Embed-Infinite-Scroll (#lbdata), damit nachgeladene Seiten die Liste
    erweitern koennen (1.38.4, "N / 24"-Bug)."""
    items = []
    for entry in imgs:
        it = {"u": entry[0], "n": entry[1]}
        if len(entry) > 2 and entry[2]:
            it["i"] = entry[2]
        if len(entry) > 3 and isinstance(entry[3], int):
            it["l"] = entry[3]                  # public: like count
        if len(entry) > 4:
            it["h"] = bool(entry[4])            # admin: hidden flag
        items.append(it)
    return json.dumps(items).replace("</", "<\\/")


def _lb_script(imgs, admin_post=None, share=None, start=None):
    """Lightbox JS with the (page-local) image list baked in.
    imgs = [(url, name)] | [(url, name, pid, likes)] (public) or
    [(url, name, pid, likes, hidden)] (admin). Flip via on-screen buttons,
    arrow keys, or touch swipe; esc / backdrop click closes. Without JS the
    thumbs stay plain links (progressive enhancement).

    admin_post: when given (the gallery admin action URL), SPACE toggles
    the current image between visible (+) and hidden (\u2212): admins flip
    through with < > and curate without leaving the viewer. The card
    behind dims live; the caption shows the new state.

    public: a heart button (#lblk, class lk) mirrors the grid like state;
    it is kept in sync by the page's social script via window.__tyLbSync,
    which open() calls on every image change. Clicks bubble to the
    document-level delegation of the social script.

    share: the public gallery URL (1.98.0); Share copies <share>?pic=<id>, a
    page with a preview card, which opens the viewer at that image. Never given
    on the admin page: its image URLs carry the admin secret. start: that id."""
    data = _lb_items(imgs)
    admin_js = ""
    if admin_post:
        admin_js = (
            "var AP=" + json.dumps(admin_post) + ";"
            "var _lk=document.getElementById('lblk');if(_lk)_lk.hidden=true;"
            "function lbState(){return LB[lbi].h?'\u2212 hidden':'\u002b visible';}"
            "function lbCap(){lbcap.textContent=(lbi+1)+' / '+LB.length+' \u2014 '+(LB[lbi].n||'')+'  ['+lbState()+']';}"
            "lb.addEventListener('keydown',function(e){"
            "if(e.key===' '&&lbi>=0){e.preventDefault();"
            "var act=LB[lbi].h?'unhide':'hide',id=LB[lbi].i;"
            "fetch(AP,{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},"
            "body:'id='+encodeURIComponent(id)+'&action='+act+'&p=1'})"
            ".then(function(r){if(!r.ok)throw 0;LB[lbi].h=!LB[lbi].h;lbCap();"
            "var card=document.querySelectorAll('.grid .card')[lbi];"
            "if(card)card.style.opacity=LB[lbi].h?'.45':'';})"
            ".catch(function(){});}"
            "});"
            "lb.tabIndex=0;"
            "lb.addEventListener('focus',function(){},true);"
            "document.addEventListener('focusin',function(){if(!lb.hidden&&lbi>=0)lb.focus();});"
        )
    return (
        pagecsp.SCRIPT + "(function(){"
        "var LB=" + data + ";"
        # 1.38.4: Infinite-Scroll extends the list from #lbdata payloads
        "window.__tyLbAdd=function(add){if(!add)return;"
        "for(var k=0;k<add.length;k++)LB.push(add[k]);};"
        "var lb=document.getElementById('lb'),lbimg=document.getElementById('lbimg'),"
        "lbcap=document.getElementById('lbcap'),lbi=-1;"
        # 1.38.2: size the lightbox to the VISIBLE area, not the frame. A host
        # can post its real viewport (throway:pics:viewport); without one we
        # cap at screen.height — innerHeight inside an auto-height iframe is
        # the whole content height and would put every control off-screen.
        "var VH=0,VOFF=0;"
        "function lbH(){var h=innerHeight;"
        "if(VH>0)h=VH;else h=Math.min(h,screen.height||h);"
        "return Math.max(200,h);}"
        # 1.38.4: top follows the visible window (host posts its scroll
        # offset) — deep-scrolled hosts no longer open the lightbox
        # thousands of px above the screen.
        "function lbFit(){lb.style.height=lbH()+'px';"
        "lb.style.top=Math.max(0,Math.min(VOFF,Math.max(0,innerHeight-lbH())))+'px';}"
        "window.addEventListener('message',function(e){"
        "if(e.data&&e.data.type==='throway:pics:viewport'&&e.data.height>0){"
        "VH=e.data.height;VOFF=Math.max(0,e.data.offset||0);lbFit();}});"
        # handshake: tell the host the listener is live — its first viewport
        # post (setTimeout 250) can otherwise race a slow-loading embed and
        # get lost with no retry.
        "try{parent.postMessage({type:'throway:pics:ready'},'*');}catch(e){}"
        "window.addEventListener('resize',lbFit);"
        "window.addEventListener('orientationchange',lbFit);"
        "function open(i){if(!LB.length)return;lbi=(i%LB.length+LB.length)%LB.length;"
        "lbFit();lb.hidden=false;document.body.style.overflow='hidden';"
        "lbimg.src=LB[lbi].u;"
        # 1.39.1: alt = Bildname (leeres alt waere bei einem Foto-Viewer falsch)
        "lbimg.alt=LB[lbi].n||'';"
        + ("lbCap();" if admin_post else
           "lbcap.textContent=(lbi+1)+' / '+LB.length+' \u2014 '+(LB[lbi].n||'');"
           "if(window.__tyLbSync)window.__tyLbSync(LB,lbi);") +
        ("var sh=document.getElementById('lbshare');sh.hidden=!LB[lbi].i;sh.textContent='Copy link';"
         "sh.setAttribute('data-share'," + json.dumps(share) + "+'?pic='+LB[lbi].i);"
         "var dl=document.getElementById('lbdl');dl.hidden=!LB[lbi].i;dl.href=LB[lbi].u+'?download=1';dl.download=LB[lbi].n||'';" if share else "") +
        "[lbi+1,lbi-1].forEach(function(j){var k=(j%LB.length+LB.length)%LB.length;"
        "var im=new Image();im.src=LB[k].u;});"
        + ("lb.focus();" if admin_post else "") + "}"
        # 1.39.1 a11y (W3C APG): Fokus wandert beim Oeffnen in den Dialog
        # und kehrt beim Schliessen zum ausloesenden Thumbnail zurueck.
        "var opener=null;"
        "function close(){lb.hidden=true;document.body.style.overflow='';lbimg.src='';lbi=-1;"
        "var lk=document.getElementById('lblk');if(lk)lk.hidden=true;"
        "var sst=document.getElementById('lbsst');if(sst)sst.hidden=true;"
        "if(opener&&opener.focus){try{opener.focus();}catch(e){}}opener=null;"
        "if(/[?&]pic=/.test(location.search))history.replaceState(null,'',location.pathname);}"
        # 1.39.0: naechste Seite an der Grenze nachladen (lazy load darf
        # das Weiterblaettern nicht abwruergen) — wartet kurz auf __tyMore.
        "function nav(d){if(lbi<0)return;var t=lbi+d;"
        "if(t>=LB.length&&window.__tyHasMore&&window.__tyHasMore()&&window.__tyMore){"
        "window.__tyMore();"
        "var w=setInterval(function(){if(LB.length>t){clearInterval(w);open(t);}},150);"
        "setTimeout(function(){clearInterval(w);},8000);return;}"
        "open(t);}"
        # 1.38.4: DELEGATED handling — thumbs appended by infinite scroll
        # get no per-anchor listener, so clicking them navigated the iframe
        # to the raw image (gallery died). Live index lookup covers all.
        "document.addEventListener('click',function(e){"
        "var a=e.target&&e.target.closest?e.target.closest('.grid a'):null;"
        "if(!a)return;"
        "if(e.target.closest&&e.target.closest('.lk,.st'))return;"      # 1.99.1: the star opened the viewer, too
        "var as=document.querySelectorAll('.grid a');"
        "for(var i=0;i<as.length;i++){if(as[i]===a){e.preventDefault();opener=a;open(i);lb.focus();return;}}"
        "},false);"
        # 1.39.1: Fokusfalle — Tab/Shift-Tab bleiben im Dialog (W3C APG).
        # Escape liegt hier, seit open() den Fokus auf lb setzt (der
        # dokumentweite Handler ueberspringt dann Ziele innerhalb von lb).
        "lb.addEventListener('keydown',function(e){"
        "if(e.key==='Escape'){close();return;}"
        "if(e.key!=='Tab')return;"
        # Sichtbarkeit ueber Box-Groesse: das Like-Clear hat display:inline-flex
        # und damit sichtbar, auch wenn hidden gesetzt ist.
        "var f=[].slice.call(lb.querySelectorAll('button,a[href]'))"
        ".filter(function(b){return b.offsetWidth>0||b.offsetHeight>0;});"
        "if(!f.length)return;var first=f[0],last=f[f.length-1];"
        "if(e.shiftKey&&(document.activeElement===first||document.activeElement===lb)){"
        "e.preventDefault();last.focus();}"
        "else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus();}"
        "});"
        "document.getElementById('lbx').addEventListener('click',close);"
        "document.getElementById('lbprev').addEventListener('click',function(e){e.stopPropagation();nav(-1);});"
        "document.getElementById('lbnext').addEventListener('click',function(e){e.stopPropagation();nav(1);});"
        "lb.addEventListener('click',function(e){if(e.target===lb)close();});"
        # 1.99.2: the one place for the arrows, wherever the focus is. It used
        # to skip the viewer itself, which has the focus right after opening.
        # Alt/Cmd + arrow stay the browser's own (back, forward).
        "document.addEventListener('keydown',function(e){"
        "if(lbi<0||e.altKey||e.ctrlKey||e.metaKey||e.shiftKey)return;"
        "if(e.key==='Escape')close();"
        "else if(e.key==='ArrowLeft'){e.preventDefault();nav(-1);}"
        "else if(e.key==='ArrowRight'){e.preventDefault();nav(1);}});"
        + admin_js +
        "var tx=null;"
        "lb.addEventListener('touchstart',function(e){tx=e.touches[0].clientX;},{passive:true});"
        "lb.addEventListener('touchend',function(e){if(tx===null)return;"
        "var dx=e.changedTouches[0].clientX-tx;if(Math.abs(dx)>40)nav(dx<0?1:-1);tx=null;},{passive:true});"
        + ("setTimeout(function(){for(var k=0;k<LB.length;k++)if(LB[k].i===" + json.dumps(start)
           + "){open(k);lb.focus();return;}},0);" if start else "") +
        "})();</script>"
    )


_SOCIAL_CSS = (
    ".grid a{position:relative}"
    # 1.99.1: plain icons, no circles. The tap area stays 34px, a shadow keeps
    # them readable on any photo.
    ".lk,.clk,.st{display:inline-flex;align-items:center;justify-content:center;gap:4px;border:0;"
    "min-height:34px;min-width:34px;padding:4px 6px;font:600 12px/1.1 system-ui,-apple-system,sans-serif;"
    "background:none;color:#fff;cursor:pointer}"
    ".lk svg,.clk svg,.st svg{width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:2}"
    ".lk.on svg,.clk.on svg{fill:#f43f5e;stroke:#f43f5e}"
    ".st.on svg{fill:#f59e0b;stroke:#f59e0b}"
    ".grid .lk,.grid .st{position:absolute;bottom:0;filter:drop-shadow(0 0 2px rgba(0,0,0,.75))}"
    ".grid .lk{left:0}.grid .st{right:0}"
    # with a mouse they appear on the photo you point at; chosen ones and
    # like counts stay, and touch screens always show them
    "@media(hover:hover){.grid .lk,.grid .st{opacity:0;transition:opacity .15s}"
    ".grid a:hover .lk,.grid a:hover .st,.grid a:focus-visible .lk,.grid a:focus-visible .st,.grid button:focus-visible,"
    ".grid .lk.on,.grid .st.on,.grid .lk:has(.n:not(:empty)){opacity:1}}"
    ".grid a.starred,.grid a[data-star]{outline:2px solid #f59e0b;outline-offset:-2px}"
    "@media(prefers-reduced-motion:no-preference){"
    "@keyframes typop{0%{transform:scale(1)}40%{transform:scale(1.28)}100%{transform:scale(1)}}"
    ".lk.on svg,.clk.on svg,.st.on svg{animation:typop .35s}}"
    ".lk .n:empty,.clk .n:empty{display:none}"
    ".ccmts{max-width:760px;margin:1.1rem auto;padding:1rem 1.1rem;background:#fff;"
    "color:#111827;border-radius:12px;box-shadow:0 1px 10px rgba(0,0,0,.25)}"
    ".ccmts .ch2{font-size:1.05rem;margin:0 0 .6rem}"
    ".ccmts .cnum{color:#6b7280;font-weight:600;font-size:.85rem}"
    ".cform{display:flex;flex-direction:column;gap:.5rem}"
    ".cform input,.cform textarea{border:1px solid #d1d5db;border-radius:8px;"
    "padding:.55rem .7rem;font:inherit;width:100%;box-sizing:border-box;"
    "background:#fff;color:#111827}"
    ".cform textarea{min-height:72px;resize:vertical}"
    ".cform button{align-self:flex-end;min-height:44px;background:#141414;color:#fff;"
    "border:0;border-radius:6px;font-weight:600;padding:.5rem 1.2rem;cursor:pointer}"
    ".cstat{color:#b91c1c;font-size:.85rem;margin:.3rem 0 0}"
    ".clist{margin-top:.8rem}"
    ".cmt{border-top:1px solid #f0f0f2;padding:.65rem 0}"
    ".cmt:first-child{border-top:0}"
    ".cmt .ch{display:flex;align-items:center;gap:.6rem;flex-wrap:wrap}"
    ".cmt .ch b{font-size:.92rem}"
    ".cmt .ts{color:#6b7280;font-size:.78rem;margin-right:auto}"
    ".clk{color:#374151}"
    ".cmtx{margin:.35rem 0 0;font-size:.95rem;overflow-wrap:anywhere}"
    ".cfp{color:#6b7280;font-size:.78rem;margin:.8rem 0 0}"
)

# 1.94.0: on our own pages the guestbook follows the theme; the embed keeps
# its white card, because it sits on a foreign page of unknown colour
_SOCIAL_PAGE_CSS = _SOCIAL_CSS + (
    ".ccmts{max-width:none;margin:2.4rem 0 0;padding:1.4rem 0 0;background:none;color:inherit;"
    "border-radius:0;box-shadow:none;border-top:1px solid var(--line)}"
    ".ccmts .cnum,.cmt .ts,.cfp{color:var(--muted)}"
    ".cform input,.cform textarea{background:var(--bg);color:var(--ink);border-color:var(--line);border-radius:var(--r)}"
    ".cform button{background:var(--accent);color:var(--on)}"
    ".cmt{border-color:var(--line)}.cstat{color:var(--danger)}"
    ".clk{color:var(--ink)}")

_EMBED_CSS = (
    "*{box-sizing:border-box}"
    "html{scrollbar-width:none}"            # auto-height: kein Scrollen nötig -
    "::-webkit-scrollbar{display:none}"     # nur die helle Leiste im Dunkel-Host verstecken
    "body{margin:0;font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;"
    "background:transparent;color:#111827;line-height:1.5}"
    "main{padding:.6rem}"
    ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:6px}"
    ".grid a{display:block;background:#f4f4f5;border-radius:6px;overflow:hidden}"
    ".grid img{width:100%;aspect-ratio:1;object-fit:cover;display:block}"
    ".pgn{display:flex;align-items:center;justify-content:center;gap:.7rem;margin:.6rem 0 0;"
    "font-size:.8rem;color:#6b7280}"
    ".pgn a{color:#141414}"
    ".stbar{display:flex;align-items:center;gap:.8rem;flex-wrap:wrap;margin:0 0 .8rem}"
    ".starHint{color:#6b7280;font-size:.85rem;margin:0}"
    ".shareSet{display:inline-flex;align-items:center;gap:.4rem;background:#f59e0b;color:#fff;"
    "border:0;border-radius:999px;font-weight:600;font-size:.85rem;padding:.45rem .9rem;"
    "cursor:pointer;min-height:36px}"
    ".shareSet .cnt{font-weight:700}"
    ".shareSet[hidden]{display:none}"
    ".shareSet svg{width:15px;height:15px;fill:#fff;stroke:#fff;stroke-width:1.5}"
) + _LB_CSS + _SOCIAL_CSS


EMBED_PAGE = 24   # initial images per embed page; more load on scroll


_SOCIAL_JS = (
    pagecsp.SCRIPT + "(function(){"
    "var P='__P__',GID='__GID__',SORT=__SORT__,HASOWN=Object.prototype.hasOwnProperty;"
    "function qsa(s){return [].slice.call(document.querySelectorAll(s))}"
    "function mine(){try{return JSON.parse(localStorage.getItem('ty_likes_'+GID))||{}}"
    "catch(e){return{}}}"
    "function setMine(id,v){var m=mine();if(v)m[id]=1;else delete m[id];"
    "try{localStorage.setItem('ty_likes_'+GID,JSON.stringify(m))}catch(e){}}"
    "var RECEIVED={},_rs=__STARS__;for(var _i=0;_i<_rs.length;_i++)RECEIVED[_rs[_i]]=1;"
    "var DESEL={};"
    "function starmine(){try{return JSON.parse(localStorage.getItem('ty_stars_'+GID))||{}}"
    "catch(e){return{}}}"
    "function setStar(id,v){var m=starmine();if(v)m[id]=1;else delete m[id];"
    "try{localStorage.setItem('ty_stars_'+GID,JSON.stringify(m))}catch(e){}}"
    "function paintStar(b,pid){if(!b)return;"
    "var on=!!(starmine()[pid]||RECEIVED[pid])&&!DESEL[pid];"
    "b.classList.toggle('on',on);"
    "b.setAttribute('aria-pressed',on?'true':'false');"
    "var a=b.closest('a');if(a){a.classList.toggle('starred',on);"
    "if(on)a.setAttribute('data-star','');else a.removeAttribute('data-star');}}"
    "function starCount(){var m=starmine(),n=0;for(var k in m)if(m[k])n++;return n;}"
    "function updateShare(){var b=document.getElementById('shareSet');if(!b)return;"
    "var n=starCount(),c=b.querySelector('.cnt');"
    "if(c){c.setAttribute('data-n',n);c.textContent=n>0?'('+n+')':'';}"
    "b.hidden=n<1;}"
    "function shareSet(){var m=starmine(),p=[];for(var k in m)if(m[k])p.push(k);"
    "if(!p.length)return;"
    "var u=location.href.split('?')[0]+'?stars='+p.join(',');"
    "throwayCopy(u,function(){"
    "var h=document.getElementById('starHint');if(h){var o=h.getAttribute('data-o')||h.textContent;h.setAttribute('data-o',o);"
    "h.textContent='Link copied';setTimeout(function(){h.textContent=o;},2000);}});}"
    "function paintBtn(b,on){b.classList.toggle('on',on);"
    "b.setAttribute('aria-pressed',on?'true':'false')}"
    "function setN(b,n){var s=b.querySelector('.n');if(!s)return;"
    "s.setAttribute('data-n',n);s.textContent=n>0?n:''}"
    "function paintAll(){"
    "qsa('.lk').forEach(function(b){var pid=b.getAttribute('data-pid');"
    "if(pid)paintBtn(b,!!mine()[pid])});"
    "qsa('.clk').forEach(function(b){var cid=b.getAttribute('data-cid');"
    "if(cid)paintBtn(b,!!mine()[cid])});"
    "qsa('.st').forEach(function(b){var pid=b.getAttribute('data-pid');"
    "if(pid)paintStar(b,pid)});}"
    "function likePid(pid){if(!pid)return;"
    "fetch(P+'/pics/i/'+pid+'?like=1',{method:'POST',headers:{'Accept':'application/json'}})"
    ".then(function(r){return r.json()})"
    ".then(function(d){if(!d||d.id===undefined)return;"
    "setMine(pid,d.liked);"
    "qsa('.lk[data-pid=\"'+pid+'\"]').forEach(function(b){setN(b,d.likes);paintBtn(b,d.liked)});"
    "resort();})"
    ".catch(function(){});}"
    "function clike(cid){if(!cid)return;"
    "fetch(P+'/pics/g/'+GID+'?clike='+encodeURIComponent(cid),"
    "{method:'POST',headers:{'Accept':'application/json'}})"
    ".then(function(r){return r.json()})"
    ".then(function(d){if(!d||d.id===undefined)return;"
    "setMine(cid,d.liked);"
    "qsa('.clk[data-cid=\"'+cid+'\"]').forEach(function(b){setN(b,d.likes);paintBtn(b,d.liked)});})"
    ".catch(function(){});}"
    "document.addEventListener('click',function(e){"
    "if(!e.target||!e.target.closest)return;"
    "var lk=e.target.closest('.lk');"
    "if(lk){e.preventDefault();e.stopPropagation();likePid(lk.getAttribute('data-pid'));return;}"
    "var st=e.target.closest('.st');"
    "if(st){e.preventDefault();e.stopPropagation();"
    "var spid=st.getAttribute('data-pid');if(!spid)return;"
    "var inMine=!!starmine()[spid];var son=!inMine;setStar(spid,son);"
    "if(son)delete DESEL[spid];else if(RECEIVED[spid])DESEL[spid]=1;"
    "paintStar(st,spid);"
    "var lbst=document.getElementById('lbsst');if(lbst)paintStar(lbst,spid);"
    "updateShare();return;}"
    "var clk=e.target.closest('.clk');"
    "if(clk){e.preventDefault();e.stopPropagation();clike(clk.getAttribute('data-cid'));}});"
    "function cellN(a){var s=a.querySelector('.lk .n');if(!s)return 0;"
    "return parseInt(s.getAttribute('data-n')||'0',10)||0}"
    "function sortCells(){var grid=document.querySelector('.grid');if(!grid)return;"
    "var cs=[].slice.call(grid.children);"
    "cs.sort(function(a,b){return cellN(b)-cellN(a)});"
    "cs.forEach(function(c){grid.appendChild(c)});}"
    "function resort(){"
    "if(!SORT)return;"
    "var grid=document.querySelector('.grid');"
    "if(!grid||!grid.children.length)return;"
    "var rm=window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches;"
    "var cs=[].slice.call(grid.children),pos=new Map();"
    "if(!rm){cs.forEach(function(c){pos.set(c,c.getBoundingClientRect())})}"
    "sortCells();"
    "if(rm)return;"
    "requestAnimationFrame(function(){cs.forEach(function(c){"
    "var p0=pos.get(c);if(!p0)return;var p1=c.getBoundingClientRect();"
    "var dx=p0.left-p1.left,dy=p0.top-p1.top;"
    "if(dx||dy){c.style.transition='none';c.style.transform='translate('+dx+'px,'+dy+'px)';"
    "requestAnimationFrame(function(){"
    "c.style.transition='transform .5s cubic-bezier(.22,.9,.26,1)';c.style.transform='';});}})})"
    "}"
    "function fmtTs(ts){if(!ts)return'';var d=new Date(ts*1000);"
    "function p(n){return (n<10?'0':'')+n}"
    "return d.getDate()+' '+'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ')[d.getMonth()]+' '+p(d.getHours())+':'+p(d.getMinutes())}"
    "var HEART=\"" + _HEART_SVG.replace("</", "<\\/") + "\";"
    "function cmtNode(c){"
    "var d=document.createElement('div');d.className='cmt';d.setAttribute('data-cid',c.id);"
    "var h=document.createElement('div');h.className='ch';"
    "var b=document.createElement('b');b.textContent=c.name||'Guest';"
    "var ts=document.createElement('span');ts.className='ts';ts.textContent=fmtTs(c.ts);"
    "var bt=document.createElement('button');bt.type='button';bt.className='clk';"
    "bt.setAttribute('data-cid',c.id);bt.setAttribute('aria-pressed','false');"
    "bt.setAttribute('aria-label','Like comment');bt.innerHTML=HEART;"
    "var sp=document.createElement('span');sp.className='n';bt.appendChild(sp);"
    "h.appendChild(b);h.appendChild(ts);h.appendChild(bt);"
    "var p=document.createElement('p');p.className='cmtx';p.textContent=c.text;"
    "d.appendChild(h);d.appendChild(p);return d;}"
    "var cf=document.getElementById('cform');"
    "if(cf){cf.addEventListener('submit',function(e){"
    "e.preventDefault();"
    "var fd=new FormData(cf),body=new URLSearchParams();"
    "body.set('name',fd.get('name')||'');body.set('text',fd.get('text')||'');"
    "var bt=cf.querySelector('button');if(bt)bt.disabled=true;"
    "fetch(P+'/pics/g/'+GID+'?comment=1',{method:'POST',"
    "headers:{'Accept':'application/json',"
    "'Content-Type':'application/x-www-form-urlencoded'},"
    "body:body.toString()})"
    ".then(function(r){return r.json().then(function(d){return{ok:r.ok,d:d}})})"
    ".then(function(x){"
    "if(bt)bt.disabled=false;"
    "if(x.ok&&x.d&&x.d.id){"
    "var list=document.querySelector('.clist');"
    "if(list){var em=list.querySelector('.cempty');if(em)em.remove();"
    "list.insertBefore(cmtNode(x.d),list.firstChild);}"
    "cf.reset();"
    "qsa('.cnum').forEach(function(s){"
    "var n=(parseInt(s.getAttribute('data-n')||'0',10)||0)+1;"
    "s.setAttribute('data-n',n);s.textContent=n;});"
    "cstat('');}"
    "else cstat((x.d&&x.d.error)||'could not be saved');})"
    ".catch(function(){if(bt)bt.disabled=false;cstat('Network error');});});}"
    "function cstat(t){var s=document.getElementById('cstat');"
    "if(!s){s=document.createElement('p');s.id='cstat';s.className='cstat';"
    "var f=document.getElementById('cform');if(!f)return;"
    "f.parentNode.insertBefore(s,f.nextSibling);}"
    "s.textContent=t;}"
    "window.__tyLbSync=function(LB,i){"
    "var lb=document.getElementById('lblk'),it=LB&&LB[i];"
    "if(!lb)return;"
    "if(!it||!it.i){lb.hidden=true;"
    "var sst0=document.getElementById('lbsst');if(sst0)sst0.hidden=true;return;}"
    "lb.hidden=false;lb.setAttribute('data-pid',it.i);"
    "setN(lb,it.l||0);paintBtn(lb,!!mine()[it.i]);"
    "var sst=document.getElementById('lbsst');if(sst){sst.hidden=false;"
    "sst.setAttribute('data-pid',it.i);paintStar(sst,it.i);}};"
    "function poll(){"
    "if(document.hidden)return;"
    "fetch(P+'/pics/g/'+GID+'?likes=1',{headers:{'Accept':'application/json'}})"
    ".then(function(r){return r.json()})"
    ".then(function(d){if(!d)return;"
    "var L=d.likes||{};"
    "qsa('.lk').forEach(function(b){var pid=b.getAttribute('data-pid');"
    "if(pid&&HASOWN.call(L,pid))setN(b,L[pid]);"
    "if(pid)paintBtn(b,!!mine()[pid]);});"
    "var C=d.cl||{};"
    "qsa('.clk').forEach(function(b){var cid=b.getAttribute('data-cid');"
    "if(cid&&HASOWN.call(C,cid))setN(b,C[cid]);"
    "if(cid)paintBtn(b,!!mine()[cid]);});"
    "if(d.comments!=null)qsa('.cnum').forEach(function(s){"
    "if(String(s.getAttribute('data-n')||'0')!==String(d.comments)){"
    "s.setAttribute('data-n',d.comments);s.textContent=d.comments;}});"
    "resort();})"
    ".catch(function(){});}"
    "var ss=document.getElementById('shareSet');if(ss)ss.addEventListener('click',shareSet);"
    "updateShare();"
    "paintAll();"
    "setInterval(poll,30000);setTimeout(poll,2000);"
    "})();</script>"
)


def _star_bar(kit, sort_likes):
    """Motivation hint + live 'Copy link to set' button (hidden until >=1 star)."""
    hint = ("&#9733; The most liked images come first. Star your "
            "favourites and share them as a set." if sort_likes else
            "&#9733; Star your favourite photos and share them as a set.")
    return ("<div class=stbar>"
            f"<p class=starHint id=starHint>{hint}</p>"
            "<button type=button id=shareSet class=shareSet hidden>"
            + _STAR_SVG +
            " Copy link to set <span class=cnt data-n=0></span>"
            "</button></div>")


def _social_js(kit, gid, sort_likes=False, stars=None):
    return (_SOCIAL_JS.replace("__P__", kit.prefix)
            .replace("__GID__", gid)
            .replace("__SORT__", "true" if sort_likes else "false")
            .replace("__STARS__", json.dumps(stars or [])))


def _thumb_cell(kit, pid, m, likes=0, star=False):
    """One grid cell: thumb + like button + star button (delegated clicks,
    no-JS = link). 1.39.1 a11y: the anchor gets a real accessible name (the
    thumb img is decorative, alt=''), otherwise screen readers announce a
    nameless link."""
    n = f"<span class=n data-n={likes}>{likes or ''}</span>"
    name = kit.html_escape(m.get("name") or pid)
    # 1.39.2: srcset/sizes — der Browser waehlt die passende Kandidatin
    # (HiDPI telefoniert sonst das 96px-Default und verpixelt es hoch).
    src = f"{kit.prefix}/pics/i/{pid}"
    # 96w (=THUMB_PX) explizit als Kandidat: sonst greift der Browser fuer
    # kleine Anzeigegroessen auf src zurueck (Default) und liefert 96px
    # auch dort, wo 160w noetig waere.
    srcset = " ".join(f"{src}?thumb={w} {w}w" for w in THUMB_WIDTHS)
    # 1.39.2: src = 640w (groesster Kandidat), srcset daneben.
    #   * Chrome + loading=lazy nimmt beim Erst-Load src und wertet srcset
    #     erst bei Re-Layout neu — ohne src laedt gar nichts. Also muss src
    #     existieren und scharf sein: 96px (?thumb=1) waere bei 3x-DPI
    #     pixelig, 640px WebP kostet aber nur ~<1 KB/Bild (gemessen:
    #     24 Bilder = 16 KB) — der Schaerfetest ist billiger als die Bytes.
    #   * srcset-faehige Browser OHNE den Chrome-lazy-src-Bug (Safari,
    #     Firefox) waehlen daraus die zur Anzeigegroesse passende Kandidatin.
    #   * <noscript>: ohne JS greift der Default (?thumb=1).
    star_attr = " data-star" if star else ""
    st = (f"<button type=button class=st data-pid={pid} aria-pressed=false "
          f"aria-label='Star image'>{_STAR_SVG}</button>")
    return (f"<a href='{src}' data-pid={pid} aria-label='{name} – open large'{star_attr}>"
            f"<img loading=lazy decoding=async alt='' "
            f"src='{src}?thumb={THUMB_WIDTHS[-1]}' srcset='{srcset}' sizes='{_SIZES}'>"
            f"<noscript><img decoding=async alt='' "
            f"src='{src}?thumb={THUMB_WIDTHS[0]}'></noscript>"
            + st +
            f"<button type=button class=lk data-pid={pid} aria-pressed=false "
            f"aria-label='Like image'>{_HEART_SVG}{n}</button></a>")


def _cmt_date(ts):
    try:
        t = time.localtime(ts)
        return f"{t.tm_mday} {time.strftime('%b %H:%M', t)}"
    except Exception:
        return ""


def _comments_html(kit, gid, cmts):
    """Guestbook section: form + newest-first list. Solid white card so it
    reads on any host page (embeds live on dark sites)."""
    e = kit.html_escape
    rows = []
    for c in reversed(cmts):
        n = c.get("n", 0)
        rows.append(
            "<div class=cmt data-cid=" + c["id"] + ">"
            "<div class=ch><b>" + e(c.get("name", "Guest")) + "</b>"
            "<span class=ts>" + e(_cmt_date(c.get("ts"))) + "</span>"
            "<button type=button class=clk data-cid=" + c["id"] +
            " aria-pressed=false aria-label='Like comment'>" + _HEART_SVG +
            "<span class=n data-n=" + str(n) + ">" + (str(n) if n else "") +
            "</span></button></div>"
            "<p class=cmtx>" + e(c.get("text", "")).replace("\n", "<br>") + "</p>"
            "</div>")
    return (
        "<section id=comments class=ccmts aria-label=Comments>"
        "<h2 class=ch2>Comments <span class=cnum data-n=" + str(len(cmts)) +
        ">" + str(len(cmts)) + "</span></h2>"
        "<form id=cform class=cform method=post action='" + kit.prefix +
        "/pics/g/" + gid + "?comment=1'>"
        "<input type=text name=name maxlength=" + str(PICS_NAME_MAX_LEN) +
        " placeholder='Your name (optional)' autocomplete=name>"
        "<textarea name=text required maxlength=" + str(PICS_COMMENT_MAX_LEN) +
        " rows=3 placeholder='Say thanks, share a memory &hellip;'>"
        "</textarea>"
        "<button type=submit>Send</button></form>"
        "<div class=clist>" + ("".join(rows) or
        "<p class=cempty>No comments yet. Write the first one.</p>") +
        "</div>"
        "<p class=cfp>No account needed. Your name and comment stay online as long "
        "as the gallery. Be kind.</p>"
        "</section>")


def _admin_comments_html(kit, root, gid, secret, page):
    """Moderation list on the admin page: delete button per comment."""
    e = kit.html_escape
    cmts = load_comments(root, gid)["list"]
    if not cmts:
        return "<h2>Comments (0)</h2><p class=meta>none yet</p>"
    rows = "".join(
        "<div class=cmt><div class=ch><b>" + e(c.get("name", "Guest")) + "</b>"
        "<span class=ts>" + e(_cmt_date(c.get("ts"))) + "</span>"
        "<span class=meta>" + str(c.get("n", 0)) + " &#9829;</span>"
        "<form class=ops method=post action='" + kit.prefix + "/pics/g/" +
        gid + "/" + secret + "'>"
        "<input type=hidden name=id value=" + c["id"] + ">"
        "<input type=hidden name=action value=cdel>"
        "<input type=hidden name=p value=" + str(page) + ">"
        "<button class=danger>delete</button></form></div>"
        "<p class=cmtx>" + e(c.get("text", "")).replace("\n", "<br>") + "</p></div>"
        for c in reversed(cmts))
    return ("<h2>Comments (" + str(len(cmts)) + ")</h2>"
            "<div class=clist>" + rows + "</div>")


def embed_html(kit, gid, g, items, page, pages, total,
               likes=None, comments=None, sort_likes=False, stars=None):
    """Minimal, chrome-less gallery view for <iframe> embedding: grid with
    like buttons, guestbook comments, the lightbox and a scroll sentinel —
    no header, no uploader, transparent background so the host page shines
    through.

    Smart bits: (1) infinite scroll — interval polling fetches the next
    embed page and appends its grid (paging links stay as the no-JS
    fallback); (2) auto-height — the page reports its content height to
    the embedding parent via postMessage; (3) social — likes toggle
    instantly (optimistic, pseudonymous), with sort=likes liked images
    FLIP-climb and a 30 s poll keeps counts fresh without reload."""
    likes = likes or {}
    stars = stars or []
    star_set = set(stars)
    sq = "&sort=likes" if sort_likes else ""
    cells = "".join(_thumb_cell(kit, pid, m, likes.get(pid, 0),
                                 star=(pid in star_set))
                    for pid, m in items)
    pgn = []
    if page > 1:
        pgn.append(f"<a href='?embed=1{sq}&p={page-1}'>&#8249;</a>")
    pgn.append(f"<span>{page} / {pages}</span>")
    if page < pages:
        pgn.append(f"<a href='?embed=1{sq}&p={page+1}'>&#8250;</a>")
    lb_imgs = [(f"{kit.prefix}/pics/i/{pid}", m.get("name", pid), pid,
                likes.get(pid, 0)) for pid, m in items]
    # 1.38.4: items as JSON payload — the infinite-scroll fetch of the next
    # page carries its own #lbdata; more() hands it to window.__tyLbAdd.
    lbdata = ('<script type=application/json id=lbdata>'
              + _lb_items(lb_imgs) + '</script>')
    inf = (
        "<div id=sent></div>" + pagecsp.SCRIPT + "(function(){"
        "var page=" + str(page) + ",pages=" + str(pages) + ",busy=false,"
        "SQ=" + json.dumps(sq) + ","
        "grid=document.querySelector('.grid'),sent=document.getElementById('sent');"
        "var post=function(){try{parent.postMessage({type:'throway:pics:height',"
        "height:Math.max(280,document.body.scrollHeight)},'*');}catch(e){}};"
        "function more(){"
        "if(busy||page>=pages){if(page>=pages&&sent)sent.remove();return;}"
        "busy=true;if(sent)sent.textContent='\u2026';"
        "fetch('?embed=1'+SQ+'&p='+(page+1)).then(function(r){return r.text();})"
        ".then(function(html){"
        "var doc=new DOMParser().parseFromString(html,'text/html');"
        "var g=doc.querySelector('.grid');"
        "if(!g||!g.children.length){if(sent)sent.remove();busy=false;return;}"
        "while(g.firstChild)grid.appendChild(g.firstChild);"
        "var ld=doc.getElementById('lbdata');"
        "if(ld&&window.__tyLbAdd){try{window.__tyLbAdd(JSON.parse(ld.textContent));}catch(e){}}"
        "page++;busy=false;if(sent)sent.textContent='';post();"
        "if(page>=pages&&sent)sent.remove();"
        "}).catch(function(){busy=false;});}"
        # 1.39.0: smart lazy-load — im Auto-Height-iframe ist innerHeight
        # die GESAMTE Inhaltshoehe (lud alles sofort nach). Massgeblich ist
        # der sichtbare Ausschnitt des Hosts (Handshake, 1.38.4): laden,
        # wenn der Sentinel dem sichtbaren Fenster nahe kommt.
        "var visTop=0,visH=0,t0=Date.now();"
        "window.addEventListener('message',function(e){var d=e.data;"
        "if(d&&d.type==='throway:pics:viewport'&&d.height>0){"
        "visH=d.height;visTop=Math.max(0,d.offset||0);tick();}});"
        "window.__tyMore=more;"
        "window.__tyHasMore=function(){return !!sent&&!!sent.parentNode;};"
        "function tick(){"
        "if(!sent||!sent.parentNode){clearInterval(iv);return;}"
        # Grace: dem Handshake 1.5 s Zeit lassen, sonst faengt der Fallback
        # (innerHeight = ganze iframe-Hoehe) schon beim ersten Tick an und
        # laedt alles — genau der Race, der den Smart-Load leerlaufen liess.
        "if(!visH&&Date.now()-t0<1500)return;"
        "var lim=visH?visTop+visH+900:innerHeight+500;"
        "if(sent.getBoundingClientRect().top<lim)more();}"
        "var iv=setInterval(tick,400);setTimeout(tick,150);"        "if('ResizeObserver' in window)new ResizeObserver(post).observe(document.body);"
        "window.addEventListener('load',post);setTimeout(post,300);"
        "})();</script>"
    )
    return ("<!doctype html><html lang=en><head><meta charset=utf-8>"
            + kit.meta_mobile
            + f"<title>{kit.html_escape(g.get('name') or gid)}</title>"
            + f"<style>{_EMBED_CSS}</style></head><body><main>"
            + _star_bar(kit, sort_likes)
            + f"<div class=grid>{cells}</div>"
            + f"<div class=pgn>{''.join(pgn)}</div>"
            + lbdata
            + _LB_HTML
            + theme.SHARE_JS
            + _lb_script(lb_imgs, share=f"{kit.public_base}/pics/g/{gid}")
            + _comments_html(kit, gid, comments or [])
            + _social_js(kit, gid, sort_likes, stars)
            + inf
            + "</main></body></html>")

def _embed_snippet(kit, gid, title):
    """Copy-paste embed for a gallery: auto-height + (1.38.2) the host tells
    the iframe its visible viewport, so the lightbox inside the auto-height
    iframe can size itself to the screen instead of the frame."""
    return (
        f'<iframe id="ty-{gid}" src="{kit.public_base}/pics/g/{gid}?embed=1&sort=likes" '
        f'style="width:100%;height:640px;border:0;border-radius:8px" '
        f'loading="lazy" title="{title}"></iframe>'
        f'<script>(function(){{'
        f'var f=document.getElementById("ty-{gid}"),lastH=0,lastO=-1;'
        f'function vp(){{var h=window.innerHeight,'
        f'o=Math.max(0,Math.round(-f.getBoundingClientRect().top));'
        f'if(h===lastH&&o===lastO)return;lastH=h;lastO=o;try{{'
        f'f.contentWindow.postMessage({{type:"throway:pics:viewport",height:h,offset:o}},"*");'
        f'}}catch(e){{}}}}'
        f'window.addEventListener("message",function(e){{'
        f'if(e.data&&e.data.type==="throway:pics:height"){{f.style.height=e.data.height+"px";vp();}}'
        f'if(e.data&&e.data.type==="throway:pics:ready"){{lastH=0;lastO=-1;vp();}}}});'
        f'window.addEventListener("resize",vp);window.addEventListener("scroll",vp,true);'
        f'setTimeout(vp,250);}})();</script>')


def _card(kit, gid, g, pid, m, total, pic):
    """Link preview for X, Slack & co. (1.98.0): the shared image, or the first."""
    title = g.get("name") or gid
    count = f"{total} photo{'' if total == 1 else 's'}"
    image = None
    if pid:
        image = f"{kit.public_base}/pics/i/{pid}"
        if (m.get("size") or PICS_MAX_FILE) > 4_000_000 or m.get("ctype") not in ("image/jpeg", "image/png", "image/webp"):
            image += f"?thumb={THUMB_WIDTHS[-1]}"           # X takes no more than 5 MB
    return og.meta(title=title, description=f"Photo from a gallery with {count}" if pic else count,
                   url=f"{kit.public_base}/pics/g/{gid}" + (f"?pic={pic}" if pic else ""), image=image)


def gallery_html(kit, gid, g, items, page, pages, total,
                 likes=None, comments=None, sort_likes=False, stars=None, pic=None, cover=None):
    """One public gallery: grid (with like buttons), uploader, guestbook
    comments, pagination. sort=likes ranks by likes — liked images
    FLIP-climb in the browser."""
    e = kit.html_escape
    likes = likes or {}
    stars = stars or []
    star_set = set(stars)
    sp = "&sort=likes" if sort_likes else ""
    title = g.get("name") or gid
    pub = f"{kit.public_base}/pics/g/{gid}"
    cells = "".join(_thumb_cell(kit, pid, m, likes.get(pid, 0),
                                 star=(pid in star_set))
                    for pid, m in items)
    pgn = []
    if page > 1:
        pgn.append(f"<a class=btn href='?p={page-1}{sp}'>&#8249; newer</a>")
    pgn.append(f"<span class=meta>Page {page} of {pages}</span>")
    if page < pages:
        pgn.append(f"<a class=btn href='?p={page+1}{sp}'>older &#8250;</a>")
    days = max(1, PICS_TTL // 86400)
    js = _UP_JS.replace("__P__", kit.prefix).replace("__GID__", gid)
    lb_imgs = [(f"{kit.prefix}/pics/i/{pid}", m.get("name", pid), pid,
                likes.get(pid, 0)) for pid, m in items]
    _DROP_ICON = ("<svg viewBox='0 0 24 24' fill='none' stroke='currentColor' stroke-width='1.6' "
                  "stroke-linecap='round' stroke-linejoin='round' aria-hidden='true'>"
                  "<rect x='3' y='3' width='18' height='18' rx='2'/>"
                  "<circle cx='8.5' cy='8.5' r='1.5'/>"
                  "<path d='M21 15l-5-5L5 21'/></svg>")
    sort_note = ("sorted by <b>likes</b>, most liked first" if sort_likes else
                 "curated order, <a href='?sort=likes'>sort by likes</a>")
    return _page(kit, f"pics — {title}",
                 f"<div class=ghead><h1>{e(title)}</h1>{theme.share(pub)}</div>"
                 + f"<p class=meta>{total} image{'' if total == 1 else 's'} &#183; {sort_note} &#183; images expire after {days} days"
                 + f" &#183; max {_fmt(PICS_MAX_FILE)} per image &#183; "
                 + f"<a href='{kit.prefix}/pics'>all galleries</a></p>"
                 + "<label class=drop id=upDrop for=f>"
                 + "<input id=f type=file accept='image/*' multiple class=srinput>"
                 + _DROP_ICON
                 + "<div class=big>Choose images — or drop them here</div>"
                 + "<div class=sub>JPG &#183; PNG &#183; WebP &#183; GIF &#183; HEIC — many at once (1000+), max "
                 + _fmt(PICS_MAX_FILE) + " per image. You can also drop or paste an image link, e.g. from Google Photos</div>"
                 + "<div class=meta id=upstat></div>"
                 + "</label>"
                 + _star_bar(kit, sort_likes)
                 + f"<div class=grid>{cells}</div>"
                 + f"<div class=pgn>{''.join(pgn)}</div>"
                 + _comments_html(kit, gid, comments or [])
                 + "<details class=embedbox><summary>Embed this gallery</summary>"
                 + "<p class=meta>Fits its height and loads more while scrolling. Copy both lines:</p>"
                 + "<input readonly id=embedcode value='"
                 + e(_embed_snippet(kit, gid, g.get("name") or gid))
                 + "'></details>"
                 + kit.agent_hint(
                     f"curl {kit.public_base}/pics/g/{gid}?name=photo.jpg --data-binary @photo.jpg  # upload",
                     f"curl -A curl {kit.public_base}/pics/g/{gid}                        # listing as JSON",
                 )
                 + f"{pagecsp.SCRIPT}{js};document.getElementById('embedcode').onclick=function(){{this.select()}};</script>"
                 + _LB_HTML
                 + theme.SHARE_JS
                 + _lb_script(lb_imgs, share=pub, start=pic)
                 + _social_js(kit, gid, sort_likes, stars),
                 _GALLERY_CSS + _LB_CSS + _SOCIAL_PAGE_CSS,
                 head=_card(kit, gid, g, *(cover or (None, {})), total, pic))


_ADMIN_CSS = (
    ".ghead{display:flex;justify-content:space-between;align-items:center;gap:1rem;margin-bottom:.4rem}.ghead h1{margin:0;min-width:0}.ghead .btn{flex:none}"
    ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin:1rem 0}"
    ".card{background:var(--card);border:1px solid var(--line);border-radius:8px;"
    "padding:.4rem;display:flex;flex-direction:column;gap:.35rem}"
    ".card img{width:100%;aspect-ratio:1;object-fit:cover;border-radius:6px;background:var(--card2)}"
    ".ops{display:flex;gap:.3rem;flex-wrap:wrap}"
    ".ops button{min-height:36px;font-size:.8rem;padding:.2rem .55rem;border:1px solid var(--line);"
    "border-radius:var(--r);background:var(--bg);color:var(--ink);cursor:pointer}"
    ".ops button:hover{border-color:var(--accent)}"
    ".ops .danger{color:var(--danger)}"
    ".bar{background:var(--card2);border-radius:6px;height:10px;overflow:hidden;margin:.3rem 0 .6rem}"
    ".bar i{display:block;height:100%;background:var(--accent)}"
    "h2{font-size:1.05rem;margin-top:2rem}"
    ".hidden-sec .card{opacity:.6}"
    ".pgn{display:flex;align-items:center;gap:.8rem;margin:1.2rem 0}"
)


def _admin_card(kit, gid, secret, pid, page, ops):
    btns = "".join(
        f"<button name=action value={a}>{lab}</button>" for a, lab in ops)
    return (
        f"<div class=card><a href='{kit.prefix}/pics/g/{gid}/{secret}/i/{pid}'>"
        f"<img loading=lazy decoding=async alt='' "
        f"src='{kit.prefix}/pics/g/{gid}/{secret}/i/{pid}?thumb=1'></a>"
        f"<form class=ops method=post action='{kit.prefix}/pics/g/{gid}/{secret}'>"
        f"<input type=hidden name=id value='{pid}'>"
        f"<input type=hidden name=p value='{page}'>{btns}</form></div>"
    )


def admin_html(kit, gid, g, secret, vis, hid, page, pages, used):
    """Admin page of ONE gallery: pool bar, ops grid, hidden section."""
    e = kit.html_escape
    title = g.get("name") or gid
    pct = min(100.0, used * 100.0 / PICS_POOL)
    cards = "".join(_admin_card(kit, gid, secret, pid, page,
                                [("up", "&#8593;"), ("down", "&#8595;"),
                                 ("hide", "hide"), ("delete", "delete")])
                    for pid, m in vis)
    hcards = "".join(_admin_card(kit, gid, secret, pid, page,
                                 [("unhide", "show"), ("delete", "delete")])
                     for pid, m in hid)
    lb_imgs = [(f"{kit.prefix}/pics/g/{gid}/{secret}/i/{pid}", m.get("name", pid),
                pid, bool(m.get("hidden")))
               for pid, m in list(vis) + list(hid)]
    pgn = []
    if page > 1:
        pgn.append(f"<a class=btn href='?p={page-1}'>&#8249;</a>")
    pgn.append(f"<span class=meta>Page {page} of {pages}</span>")
    if page < pages:
        pgn.append(f"<a class=btn href='?p={page+1}'>&#8250;</a>")
    return _page(kit, "pics — admin",
                 f"<div class=ghead><h1>{e(title)} &#183; admin</h1>{theme.share(f'{kit.public_base}/pics/g/{gid}', label='Copy gallery link')}</div>"
                 + f"<p class=meta>{_fmt(used)} of {_fmt(PICS_POOL)} used (shared by all galleries)</p>"
                 + f"<div class=bar><i style='width:{pct:.1f}%'></i></div>"
                 + f"<h2>Visible ({len(vis)}{('…' if page < pages else '')})</h2>"
                 + f"<div class=grid>{cards}</div>"
                 + f"<div class=pgn>{''.join(pgn)}</div>"
                 + f"<h2 class=hidden-sec>Hidden ({len(hid)})</h2>"
                 + f"<div class='grid hidden-sec'>{hcards}</div>"
                 + _admin_comments_html(kit, kit.root, gid, secret, page)
                 + f"<a class=back href='{kit.prefix}/pics/g/{gid}'>&#8592; Back to gallery</a>"
                 + _LB_HTML
                 + theme.SHARE_JS
                 + _lb_script(lb_imgs,
                              admin_post=f"{kit.prefix}/pics/g/{gid}/{secret}"),
                 _ADMIN_CSS + _LB_CSS + _SOCIAL_PAGE_CSS)


# --- HTTP adapters (thin glue over the domain) ------------------------------

def get(kit, rest, query):
    """Dispatch GET /pics/… — rest is the path parts after /pics."""
    from urllib.parse import unquote
    root = kit.root
    if not rest or rest == [""] or rest == ["create"]:
        return _get_index(kit, root, query)
    if rest[0] == "i" and len(rest) == 2 and rest[1]:
        return _serve(kit, root, unquote(rest[1]), admin=False, query=query)
    if rest[0] == "g":
        if len(rest) == 2 and rest[1]:
            return _get_gallery(kit, root, unquote(rest[1]), query)
        if len(rest) >= 3:
            gid, secret = unquote(rest[1]), unquote(rest[2])
            if not gallery_admin_ok(root, gid, secret):
                return kit.send(404, "not found\n")
            tail = rest[3:]
            if not tail:
                return _get_admin(kit, root, gid, secret, query)
            if tail == ["json"]:
                return _admin_json(kit, root, gid)
            if len(tail) == 2 and tail[0] == "i" and tail[1]:
                return _serve(kit, root, unquote(tail[1]), admin=True,
                              query=query, gid=gid)
    return kit.err(404, "not found")

def post(kit, rest, qp):
    """Dispatch POST /pics/… — create / upload / admin actions."""
    from urllib.parse import unquote
    root = kit.root
    if rest and rest[0] == "i" and len(rest) == 2 and rest[1] and "like" in (qp or {}):
        return _like_image(kit, root, unquote(rest[1]))
    if not rest or rest == [""]:
        if "create=1" in (qp or {}) or "create" in (qp or {}):
            return _create(kit, root, qp)
        return kit.send(400, json.dumps(
            {"code": "bad_request", "error": "nothing to do — use ?create=1 to create a gallery, "
                      "or POST /pics/g/<gid> to upload"}), "application/json")
    if rest == ["create"]:
        return _create(kit, root, qp)
    if rest[0] == "g":
        if len(rest) == 2 and rest[1]:
            if "clike" in (qp or {}):
                return _comment_like(kit, root, unquote(rest[1]), qp)
            if "comment" in (qp or {}):
                return _comment_create(kit, root, unquote(rest[1]))
            if "url" in (qp or {}):
                return _url_import(kit, root, unquote(rest[1]), qp)
            return _upload(kit, root, unquote(rest[1]), qp)
        if len(rest) == 3:
            gid, secret = unquote(rest[1]), unquote(rest[2])
            if not gallery_admin_ok(root, gid, secret):
                return kit.send(404, "not found\n")
            return _admin_action(kit, root, gid, secret)
    return kit.send(404, "not found\n")


def _page_of(query, default=1):
    try:
        return max(1, int(dict(kv.split("=", 1) for kv in query.split("&") if "=" in kv)
                          .get("p", default)))
    except Exception:
        return default


def _form_value(body_qp, key, default=""):
    return (body_qp.get(key) or [default])[0]


def _read_form(kit):
    """Parse an urlencoded form body (admin actions, create fallback)."""
    from urllib.parse import parse_qs
    body = kit.read_body()
    return parse_qs((body or b"").decode("utf-8", "replace"))


# --- GET views ---------------------------------------------------------------

def _get_index(kit, root, query):
    from throway import moderation
    gals = [(gid, g) for gid, g in all_galleries(root, listed_only=True)
            if not moderation.is_hidden(root, "gallery", gid)]
    if kit.is_agent() and "html=1" not in query:
        out = []
        for gid, g in gals[:PICS_JSON_CAP]:
            n = len([1 for _, m in all_pics(root, gid) if not m.get("hidden")])
            out.append(gallery_public_meta(kit, gid, g, n))
        return kit.send(200, json.dumps({
            "galleries": out,
            "create": {"method": "POST",
                       "url": f"{kit.public_base}/pics?create=1",
                       "note": "optional &name=<display name> &listed=1; "
                               "response includes the one-time admin token"},
        }, indent=2), "application/json")
    gals_html = []
    for gid, g in gals[:200]:
        n = len([1 for _, m in all_pics(root, gid) if not m.get("hidden")])
        gals_html.append((gid, g, n))
    kit.send(200, _moderation().with_admin_bar(kit, index_html(kit, gals_html)), "text/html")


def _create(kit, root, qp):
    """POST /pics?create=1 — new gallery. Parameters come from the query
    string (agents, curl) or an urlencoded form body (browser form);
    query wins, body fills in the rest."""
    qp = qp or {}
    ok, slug = kit.want_slug(qp)
    if not ok:
        return kit.err(400, slug)
    from urllib.parse import unquote
    name = unquote((qp.get("name") or [""])[0]).strip()
    listed = bool((qp.get("listed") or [""])[0])
    if not name and "name" not in qp and kit.header("Content-Type", "").startswith(
            "application/x-www-form-urlencoded"):
        form = _read_form(kit)
        name = _form_value(form, "name").strip()
        listed = listed or bool(_form_value(form, "listed"))
    key = (kit.safe_name(name) or "")[:80] or None
    gid, g, existed = create_gallery(root, key, listed, kit.client_ip(), slug=slug)
    pub = f"{kit.public_base}/pics/g/{gid}"
    wants_json = (kit.is_agent()
                  or "application/json" in (kit.header("Accept") or ""))
    if existed:
        # create-or-get on an existing named gallery: public info only —
        # the admin token stays with whoever created it
        if wants_json:
            return kit.send(200, json.dumps({
                "id": gid, "url": pub, "name": g.get("name") or gid,
                "existed": True,
                "note": "gallery already exists — the admin token was shown "
                        "only at creation and is not re-issued",
            }, indent=2), "application/json")
        return kit.send(200, _page(kit, "pics — gallery exists",
            "<h1>This gallery already exists</h1>"
            + f"<p><a class=btn href='{kit.prefix}/pics/g/{gid}'>Open gallery</a></p>"
            + "<p class=meta>The admin link was shown only when it was created.",
            _GALLERY_CSS), "text/html")
    adm = f"{pub}/{g['token']}"
    if wants_json:
        return kit.send(200, json.dumps({
            "id": gid, "url": pub, "admin_url": adm, "token": g["token"],
            "name": g["name"], "listed": g["listed"],
            "expires_at": _iso(g["expires"]),
            "note": "the admin token is shown exactly once — store it now",
        }, indent=2), "application/json")
    # browser: one-time page that shows the admin link
    kit.send(200, index_html(kit, [], created=(gid, g)), "text/html")


def _get_gallery(kit, root, gid, query):
    g = load_gallery(root, gid)
    if not g:
        return kit.err(404, "gallery not found")
    if "likes=1" in query:                      # cheap counters for polling
        lk = load_likes(root, gid)
        cl = load_comments(root, gid)
        return kit.send(200, json.dumps({
            "likes": {p: e.get("n", 0) for p, e in lk["imgs"].items()
                      if e.get("n")},
            "cl": {c["id"]: c.get("n", 0) for c in cl["list"] if c.get("n")},
            "comments": len(cl["list"]),
        }), "application/json")
    if g.get("listed"):
        kit.record_view("gallery", gid)
    sort_likes = "sort=likes" in query
    stars = _parse_stars(query)
    lm = likes_map(root, gid)
    items = _sorted_visible(all_pics(root, gid), likes=lm if sort_likes else None,
                            stars=stars)
    cmts = load_comments(root, gid)["list"]
    if kit.is_agent() and "html=1" not in query:
        return kit.send(200, json.dumps({
            "gallery": gallery_public_meta(kit, gid, g, len(items)),
            "selected": stars,
            "images": [public_meta(kit, pid, m, lm.get(pid, 0))
                       for pid, m in items[:PICS_JSON_CAP]],
            "comments": [public_comment(c) for c in reversed(cmts)],
            "social": {
                "like_image": {
                    "method": "POST",
                    "url": f"{kit.public_base}/pics/i/<id>?like=1",
                    "note": "toggle per visitor (pseudonymous fingerprint); "
                            "response {id, likes, liked}"},
                "likes_poll": {
                    "method": "GET",
                    "url": f"{kit.public_base}/pics/g/<gid>?likes=1",
                    "note": "cheap counts for live ranking: "
                            "{likes: {id: n}, cl: {cid: n}, comments: m}"},
                "comment": {
                    "method": "POST",
                    "url": f"{kit.public_base}/pics/g/<gid>?comment=1",
                    "body": f"urlencoded form (or JSON): name (<={PICS_NAME_MAX_LEN} chars, "
                            f"optional), text (<={PICS_COMMENT_MAX_LEN} chars); "
                            f"cooldown {PICS_COMMENT_COOLDOWN}s per visitor, "
                            f"max {PICS_MAX_COMMENTS} per gallery"},
                "comment_like": {
                    "method": "POST",
                    "url": f"{kit.public_base}/pics/g/<gid>?clike=<cid>",
                    "note": "toggle — same fingerprint model as image likes"},
                "sort": "&sort=likes orders images by likes (ties keep the "
                        "curated order); browsers FLIP-climb live on sort pages",
            },
            "pool": {"used": pics_size(root), "bytes": PICS_POOL},
            "limits": {"max_file_bytes": PICS_MAX_FILE, "ttl_seconds": PICS_TTL,
                       "edge_px": PICS_EDGE},
            "upload": {"method": "POST",
                       "url": f"{kit.public_base}/pics/g/{gid}?name=<filename>"},
        }, indent=2), "application/json")
    if "embed=1" in query:
        total = len(items)
        pages = max(1, (total + EMBED_PAGE - 1) // EMBED_PAGE)
        page = min(_page_of(query), pages)
        chunk = items[(page - 1) * EMBED_PAGE: page * EMBED_PAGE]
        return kit.send(200, embed_html(kit, gid, g, chunk, page, pages, total,
                                       likes=lm, comments=cmts,
                                       sort_likes=sort_likes, stars=stars), "text/html")
    total = len(items)
    pages = max(1, (total + PICS_PAGE - 1) // PICS_PAGE)
    page = min(_page_of(query), pages)
    # 1.98.0: ?pic=<id> is the link to one image — the page it is on, viewer open
    want = next((kv[4:] for kv in query.split("&") if kv.startswith("pic=")), "")
    at = next((i for i, (pid, _) in enumerate(items) if pid == want), None)
    if at is not None:
        page = at // PICS_PAGE + 1
    chunk = items[(page - 1) * PICS_PAGE: page * PICS_PAGE]
    html = gallery_html(kit, gid, g, chunk, page, pages, total, likes=lm, comments=cmts,
                        sort_likes=sort_likes, stars=stars, pic=want if at is not None else None,
                        cover=items[at or 0] if items else None)
    kit.send(200, _moderation().with_admin_bar(kit, html), "text/html")


def _get_admin(kit, root, gid, secret, query):
    items = all_pics(root, gid)
    vis = _sorted_visible(items)
    hid = sorted([t for t in items if t[1].get("hidden")],
                 key=lambda t: -t[1].get("created", 0))[:500]
    g = load_gallery(root, gid)
    if kit.is_agent():
        return _admin_json(kit, root, gid)
    pages = max(1, (len(vis) + PICS_ADMIN_PAGE - 1) // PICS_ADMIN_PAGE)
    page = min(_page_of(query), pages)
    chunk = vis[(page - 1) * PICS_ADMIN_PAGE: page * PICS_ADMIN_PAGE]
    kit.send(200, admin_html(kit, gid, g, secret, chunk, hid, page, pages,
                            pics_size(root)), "text/html")


def _admin_json(kit, root, gid):
    items = all_pics(root, gid)
    vis = _sorted_visible(items)
    hid = [t for t in items if t[1].get("hidden")]
    g = load_gallery(root, gid)
    lm = likes_map(root, gid)
    kit.send(200, json.dumps({
        "gallery": gallery_public_meta(kit, gid, g, len(vis)) if g else None,
        "admin": True,
        "visible": [public_meta(kit, pid, m, lm.get(pid, 0))
                    for pid, m in vis[:PICS_JSON_CAP]],
        "hidden": [public_meta(kit, pid, m, lm.get(pid, 0))
                   for pid, m in hid[:PICS_JSON_CAP]],
        "comments": [public_comment(c)
                     for c in reversed(load_comments(root, gid)["list"])],
        "pool": {"used": pics_size(root), "bytes": PICS_POOL},
    }, indent=2), "application/json")


def _serve(kit, root, pid, admin, query, gid=None):
    """Serve one image (or its thumb). Hidden -> 404 unless admin."""
    if not _ID.match(pid or ""):
        return kit.send(404, "not found\n")
    sweep(root)
    fp = _path(root, pid)
    m = load_meta(root, pid)
    if not os.path.isfile(fp) or not m:
        return kit.send(404, "not found\n")
    if m.get("expires", 0) < time.time():
        remove_pic(root, pid)
        return kit.send(404, "not found\n")
    if m.get("hidden") and not admin:
        return kit.send(404, "not found\n")
    if admin and gid is not None and m.get("gid") != gid:
        return kit.send(404, "not found\n")     # admin of another gallery
    ctype = m.get("ctype") or "image/webp"
    # 1.39.2: ?thumb[=N] — N = gewuenschte longest edge (srcset-Kandidaten),
    # ?thumb=1 bleibt der Default (THUMB_PX). Whitelist, kein beliebiges px.
    if "thumb" in query:
        _mv = re.search(r"(?:^|&)thumb=(\d*)", query)
        _px = int(_mv.group(1)) if (_mv and _mv.group(1)) else None
        if _px is not None and _px not in THUMB_WIDTHS:
            _px = None
        return kit.serve_thumb(fp, ctype, _px)
    # image ids are immutable until expiry -> browsers may cache a day
    kit.serve_file(fp, ctype, m.get("name"), "download=1" in query, pid,
                  cache=None if "download=1" in query else "public, max-age=86400")


# --- POST actions ------------------------------------------------------------

_LH3_RE = re.compile(r"https://lh3\.googleusercontent\.com/[\w\-./%?=&]+")
_LH3_SIZE_RE = re.compile(r"=(?:w|s)\d+(?:-h\d+)?[^=]*$")


_LH3_SIZE_RE2 = re.compile(r"=(?:w|s)(\d+)", re.I)


def _lh3_is_avatar_or_icon(u):
    """/ogw/ and /a/ are profile/avatar paths (the user icon in share
    pages); tiny w/s params (<=128px) are UI icons, not photos."""
    if "/ogw/" in u or re.search(r"googleusercontent\.com/a/", u):
        return True
    m = _LH3_SIZE_RE2.search(u)
    return bool(m and int(m.group(1)) <= 128)


def _scrape_lh3(html_text, cap=100):
    """Photo URLs from a Google Photos share page (server-rendered data
    blobs, no JS needed). The page carries SEVERAL size variants of every
    photo (96px thumbs, og-cover, full) plus the owner avatar — we keep
    exactly ONE variant per photo (the largest / param-less full version)
    and drop avatars and UI icons, so imports contain only real images."""
    best = {}                                  # base-path -> (rank, url)
    order = []                                 # stable output order
    for m in _LH3_RE.findall(html_text):
        u = m.rstrip(".,;:)")
        if not u or u.endswith("/") or _lh3_is_avatar_or_icon(u):
            continue
        base = u.split("=")[0]
        sm = _LH3_SIZE_RE2.search(u)
        rank = 10 ** 9 if not sm else int(sm.group(1))   # param-less = full
        if base not in best:
            order.append(base)
            best[base] = (rank, u)
        elif rank > best[base][0]:
            best[base] = (rank, u)
    return [best[b][1] for b in order][:cap]


def _lh3_hq(url):
    """Raise an lh3 URL's size bound to our 2048px budget. w/h are bounding
    box params (aspect preserved); the auth tail after them stays intact."""
    if _LH3_SIZE_RE.search(url):
        return _LH3_SIZE_RE.sub("=w2048-h2048-k-no", url)
    return url + "=w2048-h2048-k-no"


def _url_import(kit, root, gid, qp):
    """POST /pics/g/<gid>?url=<url> — fetch a remote image server-side into
    the gallery (stage 1 of the google-photos-import plan). Same SSRF rules
    as the throway url import (public hosts only, redirect-checked), images
    only, capped at PICS_MAX_FILE, then through the normal pics pipeline
    (pixel rule, GPS strip, pool)."""
    ok, slug = kit.want_slug(qp)
    if not ok:
        return kit.err(400, slug)
    from urllib.parse import unquote
    raw = unquote((qp.get("url") or [""])[0]).strip()
    if not raw:
        return kit.err(400, "url required")
    g = load_gallery(root, gid)
    if not g:
        return kit.err(404, "gallery not found")
    try:
        data, name, ctype = kit.fetch_remote(raw, max_bytes=PICS_MAX_FILE)
    except kit.FetchError as ex:
        code = getattr(ex, "code", None) or ex.args[0] if ex.args else 502
        msg = getattr(ex, "msg", None) or (ex.args[0] if ex.args else "fetch failed")
        return kit.err(code if isinstance(code, int) else 502, f"fetch failed: {msg}")
    if not (ctype or "").startswith("image/"):
        # a PAGE, not an image: Google Photos share links land here — scrape
        # the embedded lh3 image URLs and import the whole album
        if (ctype or "").startswith("text/html"):
            urls = _scrape_lh3(data.decode("utf-8", "replace"))
            if not urls:
                return kit.err(400, "page contains no importable images (only direct "
                              "image URLs or Google Photos share links work)")
            imported, errors, dup_count = [], [], 0
            for u in urls:
                try:
                    idata, iname, ict = kit.fetch_remote(_lh3_hq(u),
                                                            max_bytes=PICS_MAX_FILE)
                    if not (ict or "").startswith("image/"):
                        errors.append(f"{u[-24:]}: not an image")
                        continue
                    pid, m, dup = store_pic(root, idata, iname or "image", kit.client_ip(), gid,
                                            bump=kit.bump_stats, slug=slug)
                    if dup:
                        dup_count += 1
                    else:
                        imported.append(public_meta(kit, pid, m))
                except kit.FetchError as ex:
                    errors.append(f"{u[-24:]}: {getattr(ex, 'msg', 'fetch failed')}")
                except PicError as ex:
                    errors.append(f"{u[-24:]}: {ex.msg}")
            return kit.send(200, json.dumps({
                "gallery": kit.public_base + "/pics/g/" + gid,
                "imported": len(imported), "duplicates": dup_count,
                "failed": len(errors),
                "images": imported[:20], "errors": errors[:10],
            }, indent=2), "application/json")
        return kit.err(400, f"not an image (content-type {ctype or 'unknown'})")
    try:
        pid, m, dup = store_pic(root, data, name or "image", kit.client_ip(), gid,
                                 bump=kit.bump_stats, slug=slug)
    except PicError as ex:
        # 1.41.2/P1: code + ggf. Retry-After (507 Pool voll -> wartet nicht
        # von selbst, aber der Admin kann freigeben; Hinweis an den Agenten)
        return kit.err(ex.code, ex.msg, retry_after=PICS_RETRY_AFTER if ex.code == 507 else None)
    resp = dict(public_meta(kit, pid, m))
    if dup:
        resp["duplicate"] = True
    kit.send(200, json.dumps(resp, indent=2), "application/json")


def _upload(kit, root, gid, qp):
    """Public upload into one gallery: raw body (agents, JS queue) or
    multipart (browser form / batch)."""
    ok, slug = kit.want_slug(qp)
    if not ok:
        return kit.err(400, slug)
    from urllib.parse import unquote
    ip = kit.client_ip()
    g = load_gallery(root, gid)
    if not g:
        return kit.err(404, "gallery not found")
    name = unquote((qp.get("name") or [""])[0] or "").strip() or "image"
    ctype = kit.header("Content-Type", "")
    if ctype.startswith("multipart/form-data"):
        length = kit.content_length()
        if length is False:
            return
        if length is None:
            return kit.err(411, "length required")
        if length > 200 * 1024 * 1024:
            return kit.err(413, "batch too large")
        payload = kit.read_body()
        if payload is None:
            return kit.err(400, "bad body")
        files = [t for t in kit.parse_multipart(payload, ctype) if t[0]]
        if not files:
            return kit.err(400, "no file part")
        added, errors, dups = [], [], []
        for n, d, _c in files:
            try:
                pid, m, dup = store_pic(root, d, (kit.safe_name(n) or "")[:128], ip, gid,
                                        bump=kit.bump_stats, slug=slug)
                if dup:
                    dups.append(public_meta(kit, pid, m))
                else:
                    added.append(public_meta(kit, pid, m))
            except PicError as ex:
                errors.append(f"{(kit.safe_name(n) or "file")[:64]}: {ex.msg}")
        if kit.is_agent():
            code = 200 if not errors else (507 if all(
                "pool" in e for e in errors) and not added else 207)
            return kit.send(code, json.dumps(
                {"added": added, "duplicates": len(dups), "errors": errors},
                indent=2), "application/json")
        return kit.send(303, b"", extra={"Location": f"{kit.prefix}/pics/g/{gid}"})
    # raw body: one image per request (JS queue + agents)
    length = kit.content_length()
    if length is False:
        return
    if length is None:
        return kit.err(411, "length required")
    if length > PICS_MAX_FILE:
        # drain the body so keep-alive stays usable for browsers
        left = length
        while left > 0:
            chunk = kit.read_raw(min(1024 * 1024, left))
            if not chunk:
                break
            left -= len(chunk)
        return kit.err(413, f"too large (max {_fmt(PICS_MAX_FILE)})")
    data = kit.read_raw(length)
    try:
        pid, m, dup = store_pic(root, data, (kit.safe_name(name) or "")[:128], ip, gid,
                                 bump=kit.bump_stats, slug=slug)
    except PicError as ex:
        # 1.41.2/P1: code + ggf. Retry-After (507 Pool voll -> wartet nicht
        # von selbst, aber der Admin kann freigeben; Hinweis an den Agenten)
        return kit.err(ex.code, ex.msg, retry_after=PICS_RETRY_AFTER if ex.code == 507 else None)
    resp = dict(public_meta(kit, pid, m))
    if dup:
        resp["duplicate"] = True
    kit.send(200, json.dumps(resp, indent=2), "application/json")


def _admin_action(kit, root, gid, secret):
    """POST /pics/g/<gid>/<secret> with urlencoded form: id, action, p."""
    form = _read_form(kit)
    pid = _form_value(form, "id")
    action = _form_value(form, "action")
    page = _form_value(form, "p", "1")
    if action in ("up", "down"):
        reorder(root, pid, -1 if action == "up" else 1, gid=gid)
    elif action == "cdel":
        del_comment(root, gid, pid)            # pid holds the comment id here
    elif action in ("hide", "unhide", "delete"):
        moderate(root, pid, action, gid=gid)
    else:
        return kit.send(400, "unknown action\n")
    kit.send(303, b"", extra={
        "Location": f"{kit.prefix}/pics/g/{gid}/{secret}?p={page}"})


def _like_image(kit, root, pid):
    """POST /pics/i/<pid>?like=1 — toggle, JSON {id, likes, liked}."""
    res = toggle_image_like(root, pid, kit.client_ip(),
                            kit.header("User-Agent", ""))
    if res is None:
        return kit.err(404, "image not found")
    n, liked = res
    kit.send(200, json.dumps({"id": pid, "likes": n, "liked": liked}),
            "application/json")


def _comment_like(kit, root, gid, qp):
    """POST /pics/g/<gid>?clike=<cid> — toggle, JSON {id, likes, liked}."""
    from urllib.parse import unquote
    cid = unquote((qp.get("clike") or [""])[0]).strip()
    res = toggle_comment_like(root, gid, cid, kit.client_ip(),
                              kit.header("User-Agent", ""))
    if res is None:
        return kit.err(404, "comment not found")
    n, liked = res
    kit.send(200, json.dumps({"id": cid, "likes": n, "liked": liked}),
            "application/json")


def _comment_create(kit, root, gid):
    """POST /pics/g/<gid>?comment=1 — urlencoded form (browser) or JSON."""
    ctype = kit.header("Content-Type", "")
    if ctype.startswith("application/json"):
        length = kit.content_length()
        if length is False:
            return
        if length and length > 64 * 1024:
            return kit.err(413, "comment body too large")
        try:
            doc = json.loads(
                kit.read_raw(length or 0).decode("utf-8", "replace") or "{}")
        except Exception:
            doc = {}
        name, text = str(doc.get("name", "")), str(doc.get("text", ""))
    else:
        form = _read_form(kit)
        name, text = _form_value(form, "name"), _form_value(form, "text")
    c, err = add_comment(root, gid, name, text, kit.client_ip())
    if err:
        return kit.err(err[0], err[1])
    if (kit.is_agent()
            or "application/json" in (kit.header("Accept") or "")):
        return kit.send(200, json.dumps(public_comment(c), indent=2),
                       "application/json")
    kit.send(303, b"",
            extra={"Location": f"{kit.prefix}/pics/g/{gid}#comments"})


# --- self-service surfaces (merged into store's /api and /help) -------------

def api_endpoints(store_base):
    """Entries for the /api contract. store_base = PUBLIC_BASE."""
    return {
        "pics_create": {
            "method": "POST",
            "url": store_base + "/pics?create=1[&name=<name>][&listed=1]",
            "note": "create a gallery: you become its admin via a per-gallery "
                    "token (returned once — store it!). A dir-style name "
                    "(5-32 chars [a-z0-9-], >=1 letter, not reserved) becomes "
                    "the gallery's key at /pics/g/<name> (create-or-get, "
                    "idempotent; an existing named gallery is returned WITHOUT "
                    "its token). Anything else is a display name on a fresh id (slug via "
                    "?slug=1). Unlisted by default; &listed=1 puts it in GET /pics.",
            "response": {"id": "str", "url": "str", "admin_url": "str",
                         "token": "str", "existed?": "bool",
                         "expires_at": "str"},
        },
        "pics_index": {
            "method": "GET",
            "url": store_base + "/pics",
            "note": "gallery index: JSON for agents (listed galleries only), "
                    "HTML with create form for browsers",
        },
        "pics_gallery": {
            "method": "GET",
            "url": store_base + "/pics/g/<gid>",
            "note": "one gallery: HTML grid for browsers (paginated ?p=N), "
                    "JSON for agents (images[], selected[], pool, limits, "
                    "upload how-to). Hidden images never appear. ?embed=1 "
                    "renders a minimal, chrome-less view (transparent bg, no "
                    "uploader) for <iframe> embedding. ?stars=<pid1>,<pid2> "
                    "(since 1.43.0) sorts starred pids first in link order, "
                    "then the rest (unknown/hidden/expired pids are silently "
                    "skipped); agent JSON mirrors them as selected[]. ?pic=<pid> "
                    "(since 1.98.0) is the link to one image: the page opens the "
                    "viewer there and link previews show that image.",
        },
        "pics_upload": {
            "method": "POST",
            "url": store_base + "/pics/g/<gid>?name=<filename>",
            "body": "raw image bytes (or multipart/form-data for batches)",
            "note": f"free upload into a gallery, public instantly (pic ids: &slug=1). Images at or "
                    f"under {PICS_EDGE}px are stored byte-identical (JPEG metadata "
                    f"stripped losslessly); only larger images are downscaled to "
                    f"{PICS_EDGE}px WebP starting at q{PICS_QUALITY}, quality stepped "
                    f"down only while the result exceeds ~{PICS_TARGET // 1024} kB "
                    f"(alpha preserved; GIFs pass through). Fixed lifetime "
                    f"{PICS_TTL // 86400}d (slides the gallery's lifetime), "
                    f"shared pool {PICS_POOL // 1024**3} GB — full pool rejects "
                    f"with 507, never evicts. Max {PICS_MAX_FILE // 1024**2} MB "
                    f"per upload. Accepts jpeg/png/webp/gif"
                    + ("/heic." if pillow_heif else " (heic needs pillow-heif on the server)."),
        },
        "pics_import_url": {
            "method": "POST",
            "url": store_base + "/pics/g/<gid>?url=<image-url>",
            "note": "server-side import of a remote image into a gallery "
                    "(drag a picture from another site into the dropzone, or "
                    "call directly). Public http(s) hosts only, images only, "
                    "max 30 MB — then the normal pics pipeline applies "
                    "(pixel rule, EXIF/GPS strip, pool).",
            "response": "same JSON as pics_upload",
        },
        "pics_image": {
            "method": "GET",
            "url": store_base + "/pics/i/<id>",
            "note": "serve one image inline; ?thumb=1 (or ?thumb=160|320|640) for a small cached WebP "
                    "preview. Hidden or expired images -> 404.",
        },
        "pics_like": {
            "method": "POST",
            "url": store_base + "/pics/i/<id>?like=1",
            "note": "toggle an image like. One like per visitor "
                    "(pseudonymous fingerprint from IP+UA, keyed by the "
                    "gallery's secret — the same visitor toggles off). "
                    "Hidden/expired images -> 404.",
            "response": {"id": "str", "likes": "int", "liked": "bool"},
        },
        "pics_likes_json": {
            "method": "GET",
            "url": store_base + "/pics/g/<gid>?likes=1",
            "note": "cheap counters for polling / live ranking: image likes, "
                    "comment likes, comment count — no image payloads.",
            "response": {"likes": {"<id>": "int"}, "cl": {"<cid>": "int"},
                         "comments": "int"},
        },
        "pics_comment": {
            "method": "POST",
            "url": store_base + "/pics/g/<gid>?comment=1",
            "body": "urlencoded form (or JSON): name (<=40 chars, optional — "
                    "defaults to Guest), text (<=500 chars)",
            "note": f"guestbook comment, no login. Cooldown "
                    f"{PICS_COMMENT_COOLDOWN}s per visitor, max "
                    f"{PICS_MAX_COMMENTS} per gallery (env-tunable). Browsers "
                    f"posting the form get redirected back to #comments; JSON "
                    f"clients get the created comment.",
            "response": {"id": "str", "name": "str", "text": "str",
                         "ts": "float", "likes": "int"},
        },
        "pics_comment_like": {
            "method": "POST",
            "url": store_base + "/pics/g/<gid>?clike=<cid>",
            "note": "toggle a comment like — same fingerprint model as "
                    "pics_like.",
            "response": {"id": "str", "likes": "int", "liked": "bool"},
        },
        "pics_admin": {
            "method": "GET/POST",
            "url": store_base + "/pics/g/<gid>/<secret>",
            "note": "admin of ONE gallery: the per-gallery token from creation "
                    "(path segment, never a query param) or the server-wide "
                    "superadmin token (env THROWAWAY_PICS_ADMIN_TOKEN). GET: "
                    "admin page (/json for listing incl. hidden). POST form "
                    "(id, action): hide | unhide | delete | up | down | "
                    "cdel (delete a comment). Wrong "
                    "secret -> 404.",
        },
        "pics_admin_json": {
            "method": "GET",
            "url": store_base + "/pics/g/<gid>/<secret>/json",
            "note": "the admin listing as JSON, incl. hidden images",
        },
    }


HELP_TOPICS = {
    "pics": {
        "title": "Pics — event galleries",
        "summary": "Per-user image galleries: create, free upload, per-gallery admin token",
        "body": """WHAT IT IS
Image galleries inside throway, under {PUBLIC_BASE}/pics, for event
photos: anyone can create a gallery and becomes its admin via a
per-gallery secret token. Visitors upload freely, everyone views.

CREATE (like dirs: create-or-get for dir-style names)
   POST {PUBLIC_BASE}/pics?create=1&name=hochzeit-2026
   -> JSON: id, url (public), admin_url, token (shown exactly once!)
   A name like "hochzeit-2026" ([a-z0-9-], 5-32 chars) becomes the
   gallery's key: {PUBLIC_BASE}/pics/g/hochzeit-2026 (create-or-get,
   idempotent). Re-creating an existing named gallery returns it WITHOUT
   the token. Any other name is a display name on a fresh id — browsers
   get adjective-scene-animal (swift-river-otter), agents hex-16;
   ?slug=1 opts in (pic ids follow the same rule, 1.68.0).

The gallery admin link is {PUBLIC_BASE}/pics/g/<gid>/<token>. With it
you can hide, unhide, delete and reorder images. Galleries are unlisted
by default; &listed=1 puts them in the public index at GET /pics.

UPLOAD (public, no auth)
   POST {PUBLIC_BASE}/pics/g/<gid>?name=photo.jpg    (raw bytes)
   POST {PUBLIC_BASE}/pics/g/<gid>                   (multipart, batch)
   POST {PUBLIC_BASE}/pics/g/<gid>?url=<image-url>   (server-side import —
        drag a picture from another site onto the dropzone, e.g. straight
        from a Google Photos tab; public hosts, images only, max 30 MB)

Images at or under {PICS_EDGE}px are stored byte-identical (JPEG
metadata stripped losslessly, pixels untouched). Only larger images
are downscaled to {PICS_EDGE}px WebP q{PICS_QUALITY}, stepped down
only while the result exceeds ~1 MB (alpha preserved; GIFs pass
through). Fixed lifetime: {PICS_DAYS}
days per image — an upload also slides the gallery's lifetime. Own
pool: {PICS_GB} GB shared across galleries. Full pool REJECTS uploads
(507) — existing images are never evicted.

VIEW
   GET {PUBLIC_BASE}/pics              index (listed galleries)
   GET {PUBLIC_BASE}/pics/g/<gid>      one gallery
   GET {PUBLIC_BASE}/pics/g/<gid>?embed=1   minimal view for <iframe> embedding
        lightbox sizes itself to the host viewport (postMessage
        handshake: host -> throway:pics:viewport, iframe acks
        throway:pics:ready); fallback caps at screen.height
   GET {PUBLIC_BASE}/pics/i/<id>       one image (?thumb=1 for a small
        cached WebP preview; ?thumb=160|320|640 serve that exact longest
        edge — the grid uses them as srcset candidates)

LIKES & COMMENTS (guestbook, no login; since 1.38.0)
   POST {PUBLIC_BASE}/pics/i/<pid>?like=1        toggle image like
        -> {{id, likes, liked}}; one like per visitor (pseudonymous
        fingerprint from IP+UA, keyed by the gallery's secret token —
        same visitor, same button: toggles off)
   POST {PUBLIC_BASE}/pics/g/<gid>?comment=1     add a comment
        body: urlencoded form or JSON {{name, text}} — name <= 40 chars
        (optional, defaults to "Guest"), text <= 500 chars;
        20 s cooldown per visitor, max 500 per gallery
   POST {PUBLIC_BASE}/pics/g/<gid>?clike=<cid>   toggle comment like
   GET  {PUBLIC_BASE}/pics/g/<gid>?likes=1       cheap counters for
        polling: {{likes: {{pid: n}}, cl: {{cid: n}}, comments: m}}
   GET  {PUBLIC_BASE}/pics/g/<gid>?sort=likes    images ranked by likes
        (ties keep the curated order; ?embed=1 keeps it). In browsers
        liked images FLIP-climb live and a 30 s poll keeps counts fresh.
Comments render newest first; the gallery admin (or the superadmin
token) deletes them (admin action cdel). Nothing personal is persisted
with a comment — no IP, no fingerprint.

STARS & SHARE-SET (private selection, since 1.43.0)
   Starring is a client-side selection (localStorage ty_stars_<gid>),
   separate from public likes: guests pick favourite photos and share
   them as a set. No server state, no counters, no rate limits.
   GET {PUBLIC_BASE}/pics/g/<gid>?stars=<pid1>,<pid2>,<pid3>
        the shared link: starred pids first (in link order), then the
        rest in the regular order (?sort=likes still applies to the
        rest). Unknown/hidden/expired pids are silently skipped — the
        link never 404s. Browser pages mark starred cells with a filled
        star. Agent JSON mirrors them as "selected": [pid, ...].
   Browsers: a "Copy link to set" button (visible once >= 1 star is
   picked) builds the ?stars= link from localStorage and copies it.
   Stars persist across reloads.

LINK TO ONE IMAGE (since 1.98.0)
   GET {PUBLIC_BASE}/pics/g/<gid>?pic=<pid>
        the gallery with the viewer open at that image; previews on X,
        Slack & co. show the image. "Copy link" in the viewer copies it.

ADMIN (per-gallery token or the server superadmin token, as path segment)
   GET  {PUBLIC_BASE}/pics/g/<gid>/<secret>          admin page
   GET  {PUBLIC_BASE}/pics/g/<gid>/<secret>/json     listing incl. hidden
   POST {PUBLIC_BASE}/pics/g/<gid>/<secret>          form: id, action=hide|unhide|delete|up|down

Hidden images: 404 for everyone but the admin. Deleted images: gone
for good (bytes + meta).""",
    },
}
