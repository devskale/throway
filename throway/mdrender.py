"""throway/mdrender.py — minimal Markdown-to-HTML renderer for browser
views of .md files (issue: throway-md-render-browser).

Self-contained: stdlib only, no JS, no external CSS. Output is fully
HTML-escaped before inline formatting is applied, link schemes are
restricted (http/https/mailto/relative/anchor), and code spans are
tokenized so inline formatting never fires inside them.

Scope (what the firmenindex reports need — deliberately not full GFM):
headings, paragraphs, bullet/ordered lists (nested), GFM tables, fenced
code blocks, block quotes, horizontal rules, links + bare autolinks,
bold/italic, inline code.

Interface: render(text, title=None, raw_url=None, og=None) -> full HTML
page. og=None keeps the raw-doc page; an og dict (url=canonical, optional
title/image overrides) embeds social-card meta (og:*/twitter:*, built by
throway.og) so shared doc links preview on X/Slack/Discord.
"""

import html as _html
import json as _json
import os as _os
import re

from throway import og as _og, pagecsp


def _env_bool(name, default):
    raw = _os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() not in ("0", "false", "no", "off")


MD_EDIT_BAR = _env_bool("THROWAWAY_MD_EDIT_BAR", True)

_CSS = (
    ":root{--bg:#fff;--card:#fafafa;--ink:#111827;--muted:#6b7280;--line:#e5e7eb;--accent:#2563eb}"
    "@media(prefers-color-scheme:dark){:root{--bg:#0b1220;--card:#111a2b;--ink:#e5e7eb;--muted:#9ca3af;--line:#273449;--accent:#60a5fa}html{color-scheme:dark}}"
    "*{box-sizing:border-box}"
    "body{margin:0;font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;"
    "background:var(--bg);color:var(--ink);line-height:1.6;-webkit-text-size-adjust:100%}"
    "main{max-width:760px;margin:0 auto;padding:2rem 1.5rem 4rem}"
    "nav.mdbar{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;justify-content:flex-end;"
    "margin:0 0 1.25rem;padding-bottom:.65rem;border-bottom:1px solid var(--line);font-size:.84rem}"
    "nav.mdbar .mdbtn{display:inline-flex;align-items:center;gap:.3rem;padding:.28rem .72rem;"
    "border-radius:999px;border:1px solid var(--line);background:var(--card);color:var(--ink);"
    "text-decoration:none;cursor:pointer;font:500 .83rem system-ui,sans-serif}"
    "nav.mdbar .mdbtn:hover{border-color:var(--accent);color:var(--accent)}"
    "nav.mdbar .mdbtn.primary{background:var(--accent);border-color:var(--accent);color:#fff;font-weight:600}"
    "nav.mdbar .mdbtn.primary:hover{filter:brightness(1.08);color:#fff}"
    "@media print{nav.mdbar,p.raw{display:none}}"
    "h1,h2,h3,h4,h5,h6{line-height:1.25;margin:1.5em 0 .5em}"
    "h1{font-size:1.7rem;margin-top:0}"
    "h2{font-size:1.35rem}h3{font-size:1.15rem}"
    "p{margin:.8em 0}"
    "code{background:var(--card);border:1px solid var(--line);border-radius:4px;"
    "padding:.08rem .35rem;font-size:.9em;font-family:ui-monospace,SFMono-Regular,Menlo,monospace}"
    "pre{background:var(--card);border:1px solid var(--line);border-radius:8px;"
    "padding:.8rem 1rem;overflow-x:auto}"
    "pre code{border:0;padding:0;background:none}"
    "blockquote{border-left:3px solid var(--line);margin:1em 0;padding:.2em 1em;color:var(--muted)}"
    "table{border-collapse:collapse;margin:1em 0;width:100%;font-size:.92rem;display:block;overflow-x:auto}"
    "th,td{border:1px solid var(--line);padding:.45rem .6rem;text-align:left;vertical-align:top}"
    "th{background:var(--card)}"
    "a{color:var(--accent)}"
    "hr{border:0;border-top:1px solid var(--line);margin:2em 0}"
    "ul,ol{padding-left:1.4rem;margin:.8em 0}"
    "li{margin:.25em 0}"
    "p.raw{margin-top:2.5rem;font-size:.85rem}"
    "p.raw a{color:var(--muted)}"
    "@media(max-width:560px){main{padding:1.5rem 1rem 3rem}}"
)

_FENCE_RE = re.compile(r"^```(\w*)\s*$")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_HR_RE = re.compile(r"^(-{3,}|\*{3,}|_{3,})\s*$")
_LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
_CLOSE_RE = re.compile(r"[)\s]")
_URL_RE = re.compile(r"^(https?://|mailto:|#|/)", re.I)
_STASH_RE = re.compile(r"\x00(\d+)\x00")
_MAX_INDENT = 100                       # list nesting: 50 levels are plenty


def _quote(url):
    """Attribute-safe form of text that is already &<>-escaped."""
    return url.replace('"', "&quot;").replace("'", "&#x27;")


def _links(s, stash):
    """[text](url) -> anchor. A scanner, not a pattern: `[[[[…` and `[a]([a](…`
    make the obvious regex quadratic. Unknown schemes stay literal."""
    out, done, floor, close = [], 0, 0, None
    while (mid := s.find("](", floor)) >= 0:
        start = s.rfind("[", floor, mid)
        floor = mid + 1
        if close is None or close < mid + 2:
            m = _CLOSE_RE.search(s, mid + 2)
            close = m.start() if m else len(s)
        if start < 0 or start + 1 == mid or close >= len(s) or s[close] != ")":
            continue
        url = s[mid + 2:close]
        # \x00 = a stashed code span; it must never end up inside an attribute
        if "\x00" in url or not _URL_RE.match(url):
            continue
        out += [s[done:start], stash('<a href="%s">' % _quote(url)),
                s[start + 1:mid], stash("</a>")]
        done = floor = close + 1
    return "".join(out) + s[done:]


def _inline(s):
    """Inline formatting on an escaped string: code spans, links, autolinks,
    bold, italic. Finished tags are stashed behind placeholders, so nothing
    after them can reach into a code span or an href."""
    s = _html.escape(s.replace("\x00", ""), quote=False)
    done = []

    def stash(tag):
        done.append(tag)
        return "\x00%d\x00" % (len(done) - 1)

    s = re.sub(r"`([^`]+)`", lambda m: stash("<code>%s</code>" % m.group(1)), s)
    s = _links(s, stash)
    s = re.sub(r"(?<![\"'=\w])(https?://[^\s<>\"'\x00]+[^\s<>\"'\x00.,;:!?])",
               lambda m: stash('<a href="%s">' % _quote(m.group(1)))
               + stash(m.group(1) + "</a>"), s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!\*)\*([^*\s][^*]*?)\*(?!\*)", r"<em>\1</em>", s)
    s = re.sub(r"(?<!_)__([^_]+)__(?!_)", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<!_)_([^_\s][^_]*?)_(?!_)", r"<em>\1</em>", s)
    return _STASH_RE.sub(lambda m: done[int(m.group(1))], s)


def _is_table_start(line, nxt):
    return ("|" in line and nxt is not None and "|" in nxt
            and "-" in nxt and set(nxt.strip()) <= set("|-: "))


def _blocks(lines):
    """Parse lines into block-level HTML. Returns (html, first_h1)."""
    out = []
    first_h1 = None
    i, n = 0, len(lines)

    def _nxt(k):
        return lines[k] if k < n else None

    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        m = _FENCE_RE.match(stripped)
        if m:
            buf = []
            i += 1
            while i < n and not _FENCE_RE.match(lines[i].strip()):
                buf.append(lines[i])
                i += 1
            i += 1                              # closing fence (or EOF)
            out.append("<pre><code>%s</code></pre>" % _html.escape("\n".join(buf)))
            continue
        m = _HEADING_RE.match(stripped)
        if m:
            lvl = len(m.group(1))
            txt = m.group(2).strip()
            if lvl == 1 and first_h1 is None:
                first_h1 = txt
            out.append("<h%d>%s</h%d>" % (lvl, _inline(txt), lvl))
            i += 1
            continue
        if _HR_RE.match(stripped):
            out.append("<hr>")
            i += 1
            continue
        if stripped.startswith(">"):
            buf = []
            while i < n and lines[i].strip().startswith(">"):
                buf.append(lines[i].strip()[1:].strip())
                i += 1
            out.append("<blockquote><p>%s</p></blockquote>"
                       % _inline(" ".join(b for b in buf if b)))
            continue
        if _is_table_start(stripped, _nxt(i + 1)):
            header = [c.strip() for c in stripped.strip("|").split("|")]
            i += 2
            rows = []
            while i < n and lines[i].strip() and "|" in lines[i]:
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1

            def _tr(cells, tag):
                cells = cells[:len(header)]
                gap = len(header) - len(cells)      # one wide cell: output stays linear
                return "<tr>" + "".join(
                    "<%s>%s</%s>" % (tag, _inline(c), tag) for c in cells) + (
                    "<%s colspan=%d></%s>" % (tag, gap, tag) if gap else "") + "</tr>"

            out.append("<table><thead>%s</thead><tbody>%s</tbody></table>"
                       % (_tr(header, "th"), "".join(_tr(r, "td") for r in rows)))
            continue
        m = _LIST_RE.match(line)
        if m:
            items = []                          # (indent, ordered, text)
            while i < n:
                mm = _LIST_RE.match(lines[i])
                if mm:
                    items.append((min(len(mm.group(1).replace("\t", "  ")), _MAX_INDENT),
                                  bool(re.match(r"\d", mm.group(2))),
                                  [mm.group(3)]))
                    i += 1
                elif (lines[i].strip()
                      and lines[i][:1] in (" ", "\t") and items):
                    items[-1][2].append(lines[i].strip())
                    i += 1
                elif not lines[i].strip():
                    if i + 1 < n and _LIST_RE.match(lines[i + 1]):
                        i += 1
                        continue
                    break
                else:
                    break

            def build(pos, indent):
                ordered = items[pos][1]
                tag = "ol" if ordered else "ul"
                acc = ["<%s>" % tag]
                while pos < len(items):
                    ind, o, txt = items[pos]
                    if ind < indent - 1:
                        break
                    if ind >= indent + 2:
                        sub, pos = build(pos, ind)
                        acc[-1:] = [sub, "</li>"]     # into the open item
                        continue
                    if o != ordered:
                        break                       # list type changes → close
                    acc += ["<li>" + _inline(" ".join(txt)), "</li>"]
                    pos += 1
                acc.append("</%s>" % tag)
                return "".join(acc), pos

            pos = 0
            parts = []
            while pos < len(items):
                part_html, pos = build(pos, items[pos][0])
                parts.append(part_html)
            out.append("".join(parts))
            continue
        # paragraph: accumulate until a blank line or the next block start
        buf = [stripped]
        i += 1
        while (i < n and lines[i].strip()
               and not _FENCE_RE.match(lines[i].strip())
               and not _HEADING_RE.match(lines[i].strip())
               and not _HR_RE.match(lines[i].strip())
               and not lines[i].strip().startswith(">")
               and not _LIST_RE.match(lines[i])
               and not _is_table_start(lines[i].strip(), _nxt(i + 1))):
            buf.append(lines[i].strip())
            i += 1
        out.append("<p>%s</p>" % "<br>".join(_inline(b) for b in buf))
    return "".join(out), first_h1


def fragment(text):
    """1.64.0: nur der gerenderte Body — fuer POST /render (Editor-Preview,
    Pipelines). Derselbe Renderer mit denselben Escaping-/Scheme-Guards wie
    die .md-Seite, nur ohne <html>-Rahmen."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return _blocks(lines)[0]


def render(text, title=None, raw_url=None, og=None, edit_url=None,
           history_url=None, comments_html="", csp_nonce=None):
    """Render markdown text as a full, self-contained HTML page.
    title: filename (page <title> fallback if no `# ` heading exists).
    raw_url: if given, links to the raw markdown source.
    edit_url: if given, shows a prominent Edit button (+ 'e' shortcut) in the top bar.
    history_url: if given, links to the edit history in the top bar.
    comments_html: optional <meta>/<script> snippet to enable pin comments.
    csp_nonce: nonce of the caller's own CSP; without one pagecsp.seal() fills it in.
    og: dict (url=canonical URL, optional title/image overrides)."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    body, first_h1 = _blocks(lines)
    page_title = _html.escape(first_h1 or title or "markdown")
    card = ""
    if og is not None:
        card = _og.meta(title=(og.get("title") or (first_h1 or title
                                                   or "markdown")),
                        description=_og.md_brief(text),
                        url=og.get("url"),
                        image=og.get("image"))
    bar = ""
    bar_js = ""
    if MD_EDIT_BAR and (edit_url or history_url or raw_url):
        btns = []
        if edit_url:
            btns.append('<a class="mdbtn primary" id="mdEditBtn" href="%s" title="Edit markdown (press e)">&#9998; Edit</a>'
                        % _html.escape(edit_url, quote=True))
        if history_url:
            btns.append('<a class="mdbtn" href="%s">History</a>'
                        % _html.escape(history_url, quote=True))
        if raw_url:
            btns.append('<a class="mdbtn" href="%s">Raw</a>'
                        % _html.escape(raw_url, quote=True))
            btns.append('<button type="button" class="mdbtn" id="mdCopyBtn">Copy MD</button>')
        bar = '<nav class="mdbar" aria-label="Document actions">%s</nav>' % "".join(btns)
        cfg = _json.dumps({"edit": edit_url or "", "raw": raw_url or ""}).replace("<", "\\u003c")
        script_open = ('<script nonce="%s">' % _html.escape(csp_nonce, quote=True)
                       if csp_nonce else pagecsp.SCRIPT)
        bar_js = (
            f"{script_open}(function(){{"
            f"var C={cfg};"
            "if(C.edit){document.addEventListener('keydown',function(ev){"
            "if(ev.key==='e'&&!ev.metaKey&&!ev.ctrlKey&&!ev.altKey){"
            "var a=document.activeElement,t=a&&a.tagName;"
            "if(t==='INPUT'||t==='TEXTAREA'||t==='SELECT'||(a&&a.isContentEditable))return;"
            "ev.preventDefault();location.href=C.edit;"
            "}});}"
            "var cb=document.getElementById('mdCopyBtn');"
            "if(cb&&C.raw){cb.addEventListener('click',function(){"
            "fetch(C.raw,{headers:{'Accept':'text/plain'}}).then(function(r){return r.text();})"
            ".then(function(txt){return navigator.clipboard.writeText(txt);})"
            ".then(function(){cb.textContent='Copied \\u2713';setTimeout(function(){cb.textContent='Copy MD';},1500);})"
            ".catch(function(){cb.textContent='Copy failed';});"
            "});}"
            "})();</script>"
        )
    raw = ""
    if raw_url:
        raw = ('<p class=raw>raw: <a href="%s">markdown</a></p>'
               % _html.escape(raw_url, quote=True))
    return ("<!doctype html><html lang=en><head><meta charset=utf-8>"
            "<meta name=viewport content='width=device-width,initial-scale=1'>"
            + _og.icon_links() +
            "%s<title>%s</title><style>%s</style></head><body><main>"
            "%s%s%s</main>%s%s</body></html>"
            % (card, page_title, _CSS, bar, body, raw, bar_js, comments_html or ""))
