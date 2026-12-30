#!/usr/bin/env python3
"""API.md-Gen-Regionen aus dem Code fuettern (1.53.0, erweitert 1.80.0).

Code = Doku: Prosa bleibt handgeschrieben, aber die Regionen zwischen
<!-- gen:NAME --> ... <!-- /gen:NAME --> kommen aus dem Code —
limits aus contract.limits(), endpoints aus Handler.api_spec() (derselben
Spec, die /api ausliefert), topics aus HELP_ORDER.
Laeuft automatisch im pre-commit-Hook (scripts/hooks/pre-commit). `--check` beendet mit 1, wenn die Datei nicht frisch ist
(release-check-Guard + test_contract).

Hinweis: setzt THROWAWAY_ROOT auf ein Tempdir, falls ungesetzt — die
Limits lesen nur Env-Konfig, nie das Daten-Root."""
import os
import sys
import tempfile

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("THROWAWAY_ROOT", tempfile.mkdtemp(prefix="gen-api-md-"))
sys.path.insert(0, _HERE)

import store                                    # noqa: E402,F401 (Seiteneffekt: Env/Defaults)
from throway import contract                    # noqa: E402

API_MD = os.path.join(_HERE, "API.md")


def limits_table(lim):
    t, mx, dd = lim["TTL_HOURS"], lim["TTL_MAX_D"], lim["DIR_DEFAULT_D"]
    return "\n".join([
        "| Limit | Value |",
        "|---|---|",
        f"| URL lifetime | {t} hours ({t * 3600}s) default — single files & bundles |",
        f"| Single-file lifetime | default {t}h; `ttl=` override clamped to [4h, {mx}d] (max {mx} days) |",
        f"| Dir lifetime | fixed, default {dd} days (**max {mx} days**: `ttl=` clamp [4h, {mx}d]) |",
        f"| Dir history | last {lim['HISTORY_LIMIT']} edits per dir |",
        f"| Max file size | {lim['MAX_FILE_MB']} MB — audio files (audiobooks) up to {lim['AUDIO_MAX_FILE_MB']} MB |",
        f"| Pool size | {lim['POOL_MB']} MB (oldest files evicted first) |",
        f"| Video pool | {lim['VIDEO_POOL_H']} ring buffer for `video/*` single files — round robin: the oldest upload is evicted first when full, retained videos never; bundle parts and dir files stay in the throwaway pool; links play inline in the browser (Range/206, since 1.74.0) (see [Videos](#videos--ring-buffer-since-1730)) |",
        f"| Audio pool | own {lim['AUDIO_POOL_H']} ring buffer for `audio/*` single files (mp3, m4a/m4b, ogg, flac, wav …) — {lim['AUDIO_MAX_FILE_MB']} MB per file, same round robin; links play inline in the native audio player (since 1.75.0; see [Audio](#audio--audiobooks-since-1750)) |",
        f"| Rate limit | {lim['RATE_LIMIT']} req/min per IP |",
        "| Retention | token-gated (server-side `THROWAWAY_RETAIN_TOKEN`): token uploads **never expire**, exempt from pool eviction; public read, token-gated write (see [Retention](#retention--indefinite-objects-token-gated-since-1440)) |",
        f"| pics gallery | own {lim['PICS_GB']} GB pool (full → 507 reject, never evicts), fixed {lim['PICS_DAYS']}-day lifetime, {lim['PICS_MAX_FILE_MB']} MB max/image; ≤ {lim['PICS_EDGE']} px stored byte-identical (JPEG metadata stripped losslessly), larger downscaled to {lim['PICS_EDGE']} px WebP q{lim['PICS_QUALITY']} (≤ 1 MB) |",
    ])


def endpoints_table(spec):
    base, out = spec["base_url"], []
    order = {"core": 0, "account": 1, "pics": 2, "meta": 3}
    out += ["| Key | Method | Path | Help |", "|---|---|---|---|"]
    for key, ep in sorted(spec["endpoints"].items(), key=lambda kv: order[kv[1]["ns"]]):
        path = ep["url"].replace(base, "", 1).replace("|", "\\|")
        topic = ep["help"].rsplit("/", 1)[1]
        out.append(f"| `{key}` | {ep['method']} | `{path}` | [`{topic}`]({ep['help']}) |")
    return "\n".join(out)


def topics_list():
    return "Topics: " + ", ".join(f"`{t}`" for t in store.HELP_ORDER) + "."


def regenerate(text):
    regions = {
        "limits": limits_table(contract.limits()),
        "endpoints": endpoints_table(store.Handler.api_spec()),
        "topics": topics_list(),
    }
    for name, body in regions.items():
        a, z = f"<!-- gen:{name} -->", f"<!-- /gen:{name} -->"
        i, j = text.find(a), text.find(z)
        if i == -1 or j < i:
            raise SystemExit(f"API.md: gen-Marker fehlen/verdreht — {a} einbauen")
        text = text[:i + len(a)] + "\n" + body + "\n" + text[j:]
    return text


def main():
    text = open(API_MD, encoding="utf-8").read()
    fresh = regenerate(text)
    if "--check" in sys.argv:
        if fresh != text:
            raise SystemExit("API.md veraltet: scripts/gen-api-md.py laufen lassen und committen")
        print("api-md: OK (frisch)")
        return
    if fresh != text:
        tmp = API_MD + ".part"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(fresh)
        os.replace(tmp, API_MD)
        print("API.md aktualisiert (gen-Regionen)")


if __name__ == "__main__":
    main()
