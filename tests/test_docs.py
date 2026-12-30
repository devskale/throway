"""Code = Doku (1.80.0): was in API.md, README.md, AGENTS.md und den
HELP-Topics steht, muss es in der /api-Spec geben — und umgekehrt."""
import os
import re
import shlex

import pytest

import store
from throway import contract

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SPEC = store.Handler.api_spec()
BASE = store.PUBLIC_BASE
# Routen, die bewusst keine API-Endpunkte sind (Seiten, Crawler, Discovery)
STATIC = {"/", "/api", "/help", "/help/<topic>", "/sitemap.xml", "/robots.txt",
          "/admin", "/browse", "/d", "/pics", "/releases", "/write_for_agents"}


def _read(name):
    with open(os.path.join(REPO, name), encoding="utf-8") as f:
        return f.read()


def _sources():
    lim = contract.limits()
    out = {n: _read(n) for n in ("API.md", "README.md", "AGENTS.md")}
    for topic, h in store.HELP.items():
        out[f"help/{topic}"] = contract.substitute(h["body"], lim)
    return out


def _curls(text):
    """Alle curl-Aufrufe, Fortsetzungszeilen zusammengezogen."""
    text = re.sub(r"\\\n\s*", " ", text)
    for line in text.splitlines():
        m = re.search(r"(?:^|[\s`(|])(curl\s+(?=.*(?:\$BASE|\$B/|https?://|<base>)).*)", line)
        if not m:
            continue
        cmd = m.group(1).split("`")[0]
        try:
            yield line.strip(), shlex.split(cmd, comments=True)
        except ValueError:
            yield line.strip(), cmd.split("  #")[0].replace('"', " ").replace("'", " ").split()


def _request(args):
    """(Methode, Pfad, Query-Keys) so, wie curl den Aufruf senden wuerde."""
    method = url = None
    implied = "GET"
    i = 1
    while i < len(args):
        a = args[i]
        if a in ("-X", "--request"):
            method = args[i + 1]
            i += 1
        elif a.startswith("-X") and len(a) > 2:
            method = a[2:]
        elif re.fullmatch(r"-[a-zA-Z]*T|--upload-file", a):
            implied = "PUT"
            i += 1
        elif a.startswith("--data") or a in ("-d", "-F", "--form", "--form-string", "--json"):
            implied = "POST"
            i += 0 if "=" in a and a.startswith("--") else 1
        elif a in ("-H", "-A", "-o", "-w", "-b", "-c", "-m", "-u", "-e", "-r", "-D"):
            i += 1
        elif re.fullmatch(r"-[a-zA-Z]*I[a-zA-Z]*|--head", a):
            implied = "HEAD"
        elif re.match(r"\$BASE|\$B/|https?://|<base>", a) and url is None:
            url = a
        i += 1
    if url is None:
        return None
    url = url.replace("${BASE}", BASE).replace("$BASE", BASE).replace("$B/", BASE + "/").replace("<base>", BASE)
    if not url.startswith(BASE):
        return None                                   # fremder Dienst
    path, _, query = url[len(BASE):].partition("?")
    keys = [kv.split("=")[0] for kv in re.split(r"[&]", query) if "=" in kv]
    return method or implied, path or "/", keys


def _routes():
    for ep in SPEC["endpoints"].values():
        for url in ep["url"][len(BASE):].rstrip(")").split(" (or "):    # "/d/<key>/x (or /<id>/x)"
            path = re.split(r"[?\[]", url)[0] or "/"
            rx = "".join("[^/]+" if t.startswith("<") else re.escape(t)
                         for t in re.split(r"(<[^>]+>)", path) if t)
            for m in ep["method"].split("/"):
                yield m, re.compile(rx + "/?$")
    for p in STATIC:
        yield "GET", re.compile(re.sub(r"<[^>]+>", "[^/]+", p) + "$")


ROUTES = list(_routes())
CASES = [(src, line, _request(a)) for src, text in _sources().items() for line, a in _curls(text)]
CASES = [c for c in CASES if c[2]]


def test_examples_are_actually_found():
    assert len(CASES) > 60, "Extraktion kaputt — sonst waere der Test unten wertlos"


def test_every_documented_curl_hits_a_spec_endpoint():
    bad = []
    for src, line, (method, path, _) in CASES:
        m = "GET" if method == "HEAD" else method
        if not any(m == rm and rx.match(path) for rm, rx in ROUTES):
            bad.append(f"{src}: {method} {path}   <- {line[:140]}")
    assert not bad, "Doku-Beispiele ohne passenden Endpunkt:\n" + "\n".join(bad)


def test_every_documented_flag_is_in_the_spec():
    known = set(re.findall(r"[?&\[]&?([a-z_]+)=", str(SPEC["endpoints"])))
    bad = [f"{src}: {k}=   <- {line[:140]}" for src, line, (_, _, keys) in CASES
           for k in keys if re.fullmatch(r"[a-z_]+", k) and k not in known]
    assert not bad, "Doku-Flags, die /api nicht kennt:\n" + "\n".join(bad)


def test_auth_routes_in_code_are_in_the_spec():
    code = set(re.findall(r'path == "(/api/auth/[a-z-]+)"', _read("store.py")))
    spec = {e["url"][len(BASE):] for e in SPEC["endpoints"].values()}
    assert code and not code - spec, code - spec


@pytest.mark.parametrize("name", ["API.md", "README.md"])
def test_internal_links_resolve(name):
    text = _read(name)
    prose = re.sub(r"```.*?```", "", text, flags=re.S)
    slug = lambda h: re.sub(r"[^\w\- \ufe0f]", "", h.strip().lower()).replace(" ", "-")   # noqa: E731
    anchors = {slug(h) for h in re.findall(r"^#{1,6} (.+)$", prose, re.M)}
    dead = sorted({a for a in re.findall(r"\]\(#([^)]+)\)", prose) if a not in anchors})
    assert not dead, dead


def test_curl_upload_with_put_would_be_caught():
    """Der Fehler von 1.79.10: curl -T sendet PUT, `/` nimmt nur POST."""
    method, path, _ = _request(shlex.split('curl -T x.html "$BASE/?name=x.html"'))
    assert (method, path) == ("PUT", "/")
    assert not any(method == rm and rx.match(path) for rm, rx in ROUTES)
