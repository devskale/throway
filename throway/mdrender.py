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

from throway import og as _og, pagecsp, theme


def _env_bool(name, default):
    raw = _os.environ.get(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() not in ("0", "false", "no", "off")


MD_EDIT_BAR = _env_bool("THROWAWAY_MD_EDIT_BAR", True)

_CSS = theme.TOKENS + theme.CORE + (
    "body{line-height:1.65}main{padding-bottom:4rem}"
    "nav.mdbar{display:flex;flex-wrap:wrap;gap:0 1.3rem;align-items:center;justify-content:flex-end;margin:0 0 1.8rem;"
    "padding-bottom:.3rem;border-bottom:1px solid var(--line);font-size:.94rem}"
    "nav.mdbar .mdbtn{display:inline-flex;align-items:center;min-height:44px;padding:0;border:0;background:none;"
    "color:var(--muted);text-decoration:none;cursor:pointer;font:inherit;transition:color .15s}"
    "nav.mdbar .mdbtn:hover,nav.mdbar .mdbtn.primary{color:var(--ink)}nav.mdbar .mdbtn.primary{font-weight:600}"
    "nav.mdbar .mdbtn:hover{text-decoration:underline;text-underline-offset:3px}"
    "@media print{nav.mdbar,p.raw{display:none}}"
    "h1,h2,h3,h4,h5,h6{line-height:1.25;margin:1.5em 0 .5em}"
    "h1{font-size:clamp(1.55rem,3.6vw,2rem);font-weight:650;letter-spacing:-.025em;line-height:1.2;margin-top:0}h2,h3{letter-spacing:-.015em}"
    "h2{font-size:1.25rem;font-weight:620}h3{font-size:1.06rem;font-weight:600}"
    "p{margin:.8em 0}"
    "code{background:var(--card2);border-radius:4px;"
    "padding:.08rem .35rem;font-size:.9em;font-family:ui-monospace,SFMono-Regular,Menlo,monospace}"
    "pre{background:var(--card);border:1px solid var(--line);border-radius:var(--r);"
    "padding:.85rem 1rem;overflow-x:auto}"
    "pre code{border:0;padding:0;background:none}"
    "blockquote{border-left:3px solid var(--ink);margin:1em 0;padding:.2em 1em;color:var(--muted)}"
    "table{border-collapse:collapse;margin:1em 0;width:100%;font-size:.92rem;display:block;overflow-x:auto}"
    "th,td{border:1px solid var(--line);padding:.45rem .6rem;text-align:left;vertical-align:top}"
    "th{background:var(--card)}"
    "hr{border:0;border-top:1px solid var(--line);margin:2em 0}"
    "ul,ol{padding-left:1.4rem;margin:.8em 0}"
    "li{margin:.25em 0}"
    "a{overflow-wrap:anywhere}"
    "ul.links{list-style:none;padding:0;margin:1.2rem 0 0;border-top:1px solid var(--line)}"
    "ul.links li{display:flex;align-items:center;gap:.9rem;min-height:52px;margin:0;border-bottom:1px solid var(--line)}"
    "ul.links a{flex:1;min-width:0;padding:.6rem 0;font-weight:560;text-decoration:none}ul.links a:hover{text-decoration:underline}"
    "ul.links .host{color:var(--muted);font-size:.84rem;max-width:40%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}"
    "ul.links li>button,.lmsg button,.ladd .no{border:0;background:none;color:var(--muted);font:inherit;font-size:.88rem;min-height:44px;padding:0;cursor:pointer}"
    "ul.links li>button:hover,.lmsg button,.ladd .no:hover{color:var(--ink);text-decoration:underline;text-underline-offset:3px}"
    "ul.links li>.lrm{font-size:1.25rem;min-width:32px;text-decoration:none}"
    ".ladd{display:flex;flex-wrap:wrap;gap:.5rem;margin:1rem 0 0;width:100%}li .ladd{margin:.5rem 0}"
    ".ladd input{flex:2 1 220px;min-width:0;min-height:44px;padding:0 .8rem;border:1px solid var(--line);border-radius:var(--r);background:var(--bg);color:var(--ink);font:inherit;font-size:16px;box-sizing:border-box}"
    ".ladd input[name=t]{flex:1 1 150px}"
    ".ladd button:not(.no){min-height:44px;padding:0 1.1rem;border:0;border-radius:var(--r);background:var(--accent);color:var(--on);font:inherit;font-weight:600;cursor:pointer}"
    ".lmsg{min-height:1.5em;color:var(--muted);font-size:.9rem;margin:.5rem 0}.lmsg.bad{color:var(--danger)}"
    "@media print{.ladd,ul.links button{display:none}}"
    "body.view main{max-width:min(1100px,94vw)}p.facts{color:var(--muted);font-size:.9rem;margin:0 0 1rem}"
    "figure{margin:0}.media{display:block;max-width:100%;border-radius:var(--r)}"
    "img.media,video.media{max-height:78vh;height:auto;margin:0 auto;background:var(--card)}audio.media{width:100%;max-width:640px}"
    "h1.file{font-size:1.06rem;font-weight:600;letter-spacing:0;overflow-wrap:anywhere}"
    "pre.txt{background:none;border:0;padding:0;margin:0;overflow:visible;white-space:pre-wrap;overflow-wrap:anywhere;"
    "font:.9rem/1.6 ui-monospace,SFMono-Regular,Menlo,monospace;tab-size:4}"
    "p.raw{margin-top:2.5rem;font-size:.85rem}"
    "p.raw a{color:var(--muted)}"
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


LINKS_MAX = 250
_LINK_ITEM_RE = re.compile(r"^[-*+] +(?:\[([^\[\]]+)\]\((https?://[^\s()]+)\)|(https?://[^\s<>\"']+))\s*$")


def link_list(text):
    """(title, [(line, title, url)]) when the text is nothing but a heading and
    links, one per line; else None. The file stays plain markdown (1.99.5)."""
    title, items = None, []
    for line in text.replace("\r\n", "\n").split("\n"):
        if not line.strip():
            continue
        m = _LINK_ITEM_RE.match(line)
        if m:
            items.append((line, m[1], m[2] or m[3]))
        elif line.startswith("# ") and title is None and not items:
            title = line[2:].strip()
        else:
            return None
    return (title, items) if items else None


def _links_html(title, items, editable):
    def row(line, name, url):
        e = lambda s: _html.escape(s, quote=True)                     # noqa: E731
        short = re.sub(r"^https?://(www\.)?|/$", "", url)
        host = short.split("/")[0].split("?")[0]
        return (f'<li data-line="{e(line)}" data-url="{e(url)}" data-title="{e(name or "")}">'
                f'<a href="{e(url)}" rel="noopener noreferrer nofollow">{e(name or short)}</a>'
                + (f"<span class=host>{e(host)}</span>" if name else "")
                + (f'<button type=button class=led>Edit</button><button type=button class=lrm aria-label="Remove {e(name or short)}" title=Remove>&#215;</button>'
                   if editable else "") + "</li>")
    return (f"<h1>{_inline(title or 'Links')}</h1><ul class=links>" + "".join(row(*i) for i in items) + "</ul>"
            + ("<form class=ladd><input name=u inputmode=url autocapitalize=off autocomplete=off spellcheck=false placeholder='Add a link' aria-label='Web address'>"
               "<input name=t placeholder='Title, optional' aria-label='Title, optional' maxlength=120><button>Add</button></form>"
               "<p class=lmsg role=status></p>" if editable else ""))


# Every change reads the file, changes its one line and writes it back with
# If-Match, so two people can work on a list at once. The server draws the rows.
_LINKS_JS = r"""(function(){
var ul=document.querySelector('ul.links'),form=document.querySelector('form.ladd'),msg=document.querySelector('.lmsg'),P=location.pathname,MAX=%d;
if(!form)return;
function say(t,bad){msg.textContent=t||'';msg.classList.toggle('bad',!!bad);}
function addr(s){s=s.trim();if(!/^https?:\/\//i.test(s)){if(!/^[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}(:\d+)?([\/?#]|$)/i.test(s))return null;s='https://'+s;}
try{return new URL(s).href.replace(/\(/g,'%%28').replace(/\)/g,'%%29').replace(/'/g,'%%27');}catch(e){return null;}}
function line(u,t){t=t.replace(/[\[\]`*_<>\\]/g,' ').replace(/\s+/g,' ').trim();return t?'- ['+t+']('+u+')':'- '+u;}
function change(fn,n){return fetch(P+'?raw=1',{cache:'no-store'}).then(function(r){if(!r.ok)throw Error(r.status===404?'This list no longer exists.':'Could not read the list.');
var tag=r.headers.get('ETag');return r.text().then(function(t){var L=t.replace(/\r\n/g,'\n').replace(/\n+$/,'').split('\n');fn(L);
return fetch(P,{method:'PUT',headers:tag?{'If-Match':tag}:{},body:L.join('\n')+'\n'});});})
.then(function(r){if(r.status===412&&(n||0)<4)return change(fn,(n||0)+1);if(!r.ok)return r.json().catch(function(){return{};}).then(function(j){throw Error(j.error||'Could not save.');});return draw();});}
function draw(){return fetch(P,{cache:'no-store',headers:{'Accept':'text/html'}}).then(function(r){return r.text();}).then(function(h){
var n=new DOMParser().parseFromString(h,'text/html').querySelector('ul.links');ul.innerHTML=n?n.innerHTML:'';});}
function find(L,l){var i=L.indexOf(l);if(i<0){draw();throw Error('Someone else just changed this link. The list is up to date now.');}return i;}
function run(p,ok){say('Saving\u2026');return p.then(function(){say(ok);return true;},function(e){say(e.message,true);return false;});}
form.addEventListener('submit',function(e){e.preventDefault();var w=form.u.value.trim().split(/\s+/),bad=w.filter(function(x){return!addr(x);})[0];
if(!form.u.value.trim()){form.u.focus();return;}if(bad){say('Not a web address: '+bad.slice(0,80),true);return;}
var add=w.map(function(x){return line(addr(x),w.length===1?form.t.value:'');}),b=form.querySelector('button');b.disabled=true;
run(change(function(L){var have=L.filter(function(l){return/^[-*+] /.test(l);}).length;if(have+add.length>MAX)throw Error('A list holds up to '+MAX+' links.');
L.push.apply(L,add);}),'').then(function(ok){b.disabled=false;if(ok){form.reset();}form.u.focus();});});
ul.addEventListener('click',function(e){var b=e.target.closest('button'),li=e.target.closest('li');if(!b||!li)return;var old=li.getAttribute('data-line');
if(b.className==='lrm'){var at;b.disabled=true;run(change(function(L){at=find(L,old);L.splice(at,1);}),'Removed. ').then(function(ok){if(!ok){b.disabled=false;return;}
var u=document.createElement('button');u.type='button';u.textContent='Undo';msg.appendChild(u);u.focus({preventScroll:true});
u.onclick=function(){u.disabled=true;run(change(function(L){L.splice(Math.min(at,L.length),0,old);}),'');};});}
if(b.className==='led'){var f=document.createElement('form');f.className='ladd';
f.innerHTML='<input name=u inputmode=url autocapitalize=off autocomplete=off spellcheck=false aria-label="Web address"><input name=t placeholder="Title, optional" aria-label="Title, optional" maxlength=120><button>Save</button><button type=button class=no>Cancel</button>';
f.u.value=li.getAttribute('data-url');f.t.value=li.getAttribute('data-title');var kids=[].slice.call(li.childNodes);li.textContent='';li.appendChild(f);f.t.focus();
var back=function(){li.textContent='';kids.forEach(function(k){li.appendChild(k);});li.querySelector('.led').focus();say('');};
f.querySelector('.no').onclick=back;f.onkeydown=function(k){if(k.key==='Escape')back();};
f.onsubmit=function(s){s.preventDefault();var u=addr(f.u.value);if(!u){say('Not a web address',true);return;}var neu=line(u,f.t.value);if(neu===old){back();return;}
run(change(function(L){L[find(L,old)]=neu;}),'');};}});
})();""" % LINKS_MAX


def fragment(text):
    """1.64.0: nur der gerenderte Body — fuer POST /render (Editor-Preview,
    Pipelines). Derselbe Renderer mit denselben Escaping-/Scheme-Guards wie
    die .md-Seite, nur ohne <html>-Rahmen."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return _blocks(lines)[0]


def _bar(link, edit_url=None, history_url=None, raw_url=None, copy_text=False, download_url=None, files_url=None):
    """The one bar on top of every upload that opens as a page (1.99.6)."""
    def a(url, label, more=""):
        return f'<a class="mdbtn{more} href="{_html.escape(url, quote=True)}">{label}</a>' if url else ""
    return ('<nav class="mdbar" aria-label="Document actions">'
            + a(edit_url, "Edit", ' primary" title="Edit (press e)" id="mdEditBtn"')
            + a(files_url, "Files", '"') + a(history_url, "History", '"') + a(raw_url, "Raw", '"')
            + ('<button type="button" class="mdbtn" id="mdCopyBtn">Copy text</button>' if copy_text and raw_url else "")
            + a(download_url, "Download", '" download')
            + (theme.share(link, "mdbtn") if link else "") + "</nav>")


def media_page(kind, name, facts, src, link, download_url, csp_nonce, files_url=None, card="", comments_html=""):
    """An image, video or audio file with the bar and comments (1.99.6).
    src is the bare file; kind is image, video or audio."""
    e = lambda t: _html.escape(t, quote=True)                         # noqa: E731
    player = {"image": f'<img class=media src="{e(src)}" alt="{e(name)}">',
              "video": f'<video class=media controls playsinline preload=metadata src="{e(src)}"></video>',
              "audio": f'<audio class=media controls preload=metadata src="{e(src)}"></audio>'}[kind]
    share = theme.SHARE_JS.replace(pagecsp.SCRIPT, f'<script nonce="{e(csp_nonce)}">')
    return ("<!doctype html><html lang=en><head><meta charset=utf-8>"
            "<meta name=viewport content='width=device-width,initial-scale=1'>"
            f"{_og.icon_links()}{card}<title>{e(name)}</title><style>{_CSS}</style></head><body class=view><main>"
            + _bar(link, raw_url=src if kind == "image" else None, download_url=download_url, files_url=files_url)
            + f"<h1 class=file>{e(name)}</h1><p class=facts>{e(facts)}</p><figure data-cmt={kind}>{player}</figure></main>{share}{comments_html}</body></html>")


def html_bar(link, **urls):
    """The bar for an uploaded HTML page. It sits in front of <body> in a shadow
    root: neither side's styles reach the other, the page keeps its layout."""
    css = ("nav{display:flex;flex-wrap:wrap;justify-content:flex-end;gap:0 1.2rem;padding:0 1rem;background:#fff;color:#62625d;"
           "border-bottom:1px solid #dcdcd7;font:15px/1.4 system-ui,-apple-system,'Segoe UI',Roboto,sans-serif}"
           "a,button{display:inline-flex;align-items:center;min-height:44px;padding:0;border:0;background:none;color:inherit;font:inherit;"
           "text-decoration:none;cursor:pointer}a:hover,button:hover{color:#141414;text-decoration:underline;text-underline-offset:3px}"
           ".primary{color:#141414;font-weight:600}"
           "@media(prefers-color-scheme:dark){nav{background:#121211;color:#a5a59e;border-color:#373734}a:hover,button:hover,.primary{color:#f2f2ef}}"
           "@media print{nav{display:none}}")
    doc = _json.dumps(f"<style>{css}</style>{_bar(link, **urls)}").replace("<", "\\u003c")
    return (theme.SHARE_JS + "<script>(function(){var h=document.createElement('div');h.id='throway-bar';h.style.cssText='all:initial;display:block';"
            f"var r=h.attachShadow({{mode:'open'}});r.innerHTML={doc};document.documentElement.insertBefore(h,document.body);"
            "var b=r.querySelector('[data-share]');b.onclick=function(){throwayCopy(b.getAttribute('data-share'),function(){"
            "b.textContent='Link copied';setTimeout(function(){b.textContent='Copy link';},1800);});};})();</script>").encode()


def render(text, title=None, raw_url=None, og=None, edit_url=None,
           history_url=None, comments_html="", csp_nonce=None, plain=False, list_edit=False):
    """Render markdown text as a full, self-contained HTML page.
    title: filename (page <title> fallback if no `# ` heading exists).
    raw_url: if given, links to the raw markdown source.
    edit_url: if given, shows a prominent Edit button (+ 'e' shortcut) in the top bar.
    history_url: if given, links to the edit history in the top bar.
    comments_html: optional <meta>/<script> snippet to enable pin comments.
    csp_nonce: nonce of the caller's own CSP; without one pagecsp.seal() fills it in.
    og: dict (url=canonical URL, optional title/image overrides).
    plain: 1.99.5, text that is not markdown: the same page, every character as it is.
    list_edit: a list of links gets add, edit and remove right on the page."""
    links = None if plain else link_list(text)
    if plain:
        body, first_h1 = f"<h1 class=file>{_html.escape(title or 'Text')}</h1><pre class=txt>{_html.escape(text)}</pre>", None
    elif links:
        body, first_h1 = _links_html(*links, list_edit), links[0]
    else:
        body, first_h1 = _blocks(text.replace("\r\n", "\n").replace("\r", "\n").split("\n"))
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
        bar = _bar(og and og.get("url"), edit_url=edit_url, history_url=history_url, raw_url=raw_url, copy_text=True)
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
            ".then(function(){cb.textContent='Copied';setTimeout(function(){cb.textContent='Copy text';},1500);})"
            ".catch(function(){cb.textContent='Copy failed';});"
            "});}"
            "})();</script>"
            + (f"{script_open}{_LINKS_JS}</script>" if links and list_edit else "")
        ) + theme.SHARE_JS.replace(pagecsp.SCRIPT, script_open)
    raw = ""
    if raw_url and not plain and not links:
        raw = ('<p class=raw>raw: <a href="%s">markdown</a></p>'
               % _html.escape(raw_url, quote=True))
    return ("<!doctype html><html lang=en><head><meta charset=utf-8>"
            "<meta name=viewport content='width=device-width,initial-scale=1'>"
            + _og.icon_links() +
            "%s<title>%s</title><style>%s</style></head><body><main>"
            "%s%s%s</main>%s%s</body></html>"
            % (card, page_title, _CSS, bar, body, raw, bar_js, comments_html or ""))
