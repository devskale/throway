"""warnpage — warning in front of anonymous HTML + report page (1.82.0).

Narrow interface:
  - gate(kit, kind, obj_id, meta, name, once=False) -> True when the warning
    page was sent instead of the content
  - PREVIEW_HEADERS for the blurred preview behind the warning (1.89.0)
  - report_page(kit) -> GET /report, a form for any throway link
  - resolve(root, prefix, url) -> (kind, id) or None

Anonymous HTML is somebody else's page on the operator's domain. A browser
navigation sees this page first. It opens the upload after AUTO_SECONDS of
visible countdown or on "Continue" (1.88.0), and remembers that for one object
and seven days in a cookie. The warning is a page of its own, so the uploaded
page cannot hide it — and the link alone cannot skip it: there is no query
flag for "seen", only the cookie, which this origin sets. once=1 links wait
for the click: opening them deletes them.
Behind the warning the upload itself lies in a frame and gets sharper as the
time runs down. That frame runs no scripts and takes no clicks; its address
(?preview=1) answers only to a frame of this origin, see kit.previewing().
Agents, fetch(), downloads and social-card crawlers never see it.
"""
import hashlib
import html as _html
import json
import os
import secrets
from urllib.parse import quote, unquote, urlparse

from throway import config, guard, og, theme

COOKIE_DAYS = config.WARN_DAYS
AUTO_SECONDS = config.WARN_SECONDS


def cookie_name(kind, obj_id):
    digest = hashlib.sha256(f"{kind}:{obj_id}".encode("utf-8")).hexdigest()[:16]
    return f"throway_seen_{digest}"


def _seen(kit, name):
    for part in (kit.header("Cookie") or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == name and v == "1":
            return True
    return False


# Answer to the blurred preview behind the warning: no scripts at all, and only
# our own page may frame it.
PREVIEW_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "sandbox; form-action 'none'; frame-ancestors 'self'",
}


def _headers(nonce):
    return {
        "Cache-Control": "no-store",
        "Vary": "User-Agent, Accept, Cookie",
        "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": (
            "default-src 'none'; style-src 'unsafe-inline'; "
            f"script-src 'nonce-{nonce}'; connect-src 'self'; img-src 'self'; form-action 'self'; "
            "frame-src 'self'; "
            "frame-ancestors 'none'; base-uri 'none'"),
    }


_CSS = (".box{max-width:34rem}#pv~main .box{margin:2.5rem auto}"
        ".box .file{font-family:ui-monospace,monospace;overflow-wrap:anywhere}"
        ".row{display:flex;flex-wrap:wrap;gap:.6rem;align-items:center;margin:1.2rem 0}"
        ".box button{padding:.6rem 1.1rem;border:0;border-radius:var(--r);background:var(--accent);"
        "color:var(--on);font:inherit;font-weight:600;cursor:pointer}"
        ".box label{display:block;margin:.8rem 0 .25rem;font-weight:600}"
        ".box input,.box textarea{width:100%;box-sizing:border-box;padding:.55rem .7rem;"
        "border:1px solid var(--line);border-radius:var(--r);background:var(--bg);color:var(--ink);font:inherit}"
        ".note{color:var(--muted);font-size:.88rem}"
        "#pv{position:fixed;inset:0;width:100%;height:100%;border:0;background:#fff;"
        "filter:blur(24px);pointer-events:none}"
        "#pv~main .box{position:relative;padding:1.4rem 1.6rem;border:1px solid var(--line);"
        "border-radius:var(--r);background:var(--bg);box-shadow:0 12px 40px rgba(0,0,0,.18)}"
        "#pv~main .box h1{font-size:1.5rem}"
        ".box{transition:opacity .3s}.box.out{opacity:0}"
        ".bar{height:4px;border-radius:2px;background:var(--line);overflow:hidden}"
        ".bar i{display:block;height:100%;background:var(--brand);transform-origin:left}"
        ".box #stop{padding:0;border:0;background:none;color:inherit;font-weight:400;text-decoration:underline}"
        "@media(prefers-reduced-motion:reduce){.box{transition:none}}")


# The clock runs only while the tab is visible: nobody misses the warning.
_GATE_JS = """(function(){
var AUTO=%(auto)d,left=AUTO*1000,last=0,on=AUTO>0,done=false;
var $=function(i){return document.getElementById(i)},go=$('go'),msg=$('msg'),pv=$('pv');
if(matchMedia('(prefers-reduced-motion:reduce)').matches)pv=null;
function stop(){on=false;if($('auto'))$('auto').hidden=true;}
function open(){if(done)return;on=false;document.cookie=%(seen)s;
if(document.cookie.indexOf(%(name)s)<0){msg.textContent='Your browser blocks cookies, so the choice cannot be saved. Add ?download=1 to the address to download the file.';return;}
done=true;if(pv){pv.style.transition='filter .28s';pv.style.filter='none';}
document.querySelector('.box').classList.add('out');setTimeout(function(){location.reload();},280);}
function tick(t){if(!on)return;if(last&&!document.hidden)left-=Math.min(t-last,100);last=t;
if(left<=0){open();return;}
if(pv)pv.style.filter='blur('+(24*left/(AUTO*1000)).toFixed(1)+'px)';
$('fill').style.transform='scaleX('+left/(AUTO*1000)+')';$('sec').textContent=Math.ceil(left/1000);requestAnimationFrame(tick);}
go.addEventListener('click',open);$('rep').addEventListener('click',stop);
if(on){$('auto').hidden=false;$('stop').addEventListener('click',stop);requestAnimationFrame(tick);}
})();"""


def _doc(kit, title, body, behind=""):
    return ("<!doctype html><html lang=en><head><meta charset=utf-8>"
            f"{kit.meta_mobile}<meta name=robots content=noindex>"
            f"<title>{_html.escape(title)}</title><style>{kit.base_css}{_CSS}</style></head>"
            f"<body>{behind}<main>{'' if behind else theme.header(kit.prefix)}<div class=box>{body}</div></main></body></html>")


def gate(kit, kind, obj_id, meta, name, once=False):
    """Send the warning page when a browser opens anonymous HTML for the
    first time. Returns True when the request was handled here."""
    if (not guard.needs_warning(meta) or not kit.browser_nav()
            or og.is_crawler(kit.header("User-Agent") or "")):
        return False
    cookie = cookie_name(kind, obj_id)
    if _seen(kit, cookie) or (kit.previewing() and not once):
        return False
    nonce = secrets.token_urlsafe(16)
    path = kit.prefix + (f"/d/{quote(obj_id)}" if kind == "dir" else f"/{quote(obj_id)}")
    label = _html.escape((name or obj_id)[:80])
    where = f"; path={kit.prefix or '/'}; samesite=lax" + ("; secure" if kit.is_https() else "")
    auto = 0 if once else AUTO_SECONDS
    script = _GATE_JS % {
        "auto": auto, "name": json.dumps(cookie),
        "seen": json.dumps(f"{cookie}=1; max-age={COOKIE_DAYS * 86400}{where}")}
    # Browsers without Sec-Fetch headers would get the warning in the frame, too
    preview = ""
    if not once and kit.header("Sec-Fetch-Dest"):
        src = _html.escape("?" + (kit.query + "&" if kit.query else "") + "preview=1", quote=True)
        preview = f"<iframe id=pv src='{src}' sandbox='' tabindex=-1 aria-hidden=true title=''></iframe>"
    host = _html.escape(urlparse(kit.public_base).netloc or "this site")
    body = (
        "<h1>Uploaded by an anonymous user</h1>"
        f"<p>The page <span class=file>{label}</span> was not made or checked by {host}. "
        "Do not enter passwords, payment details or other personal data.</p>"
        + ("<p>This link works only once: it is deleted when you continue.</p>" if once == 1
           else f"<p>This link opens {once} more times. Continuing uses one.</p>" if once else "")
        + "<div class=row><button type=button id=go>Continue to the page</button>"
        f"<a id=rep href='{kit.prefix}/report?url={quote(path, safe='')}'>Report abuse</a></div>"
        + (f"<div id=auto hidden><div class=bar id=bar><i id=fill></i></div>"
           f"<p class=note>Opens in <span id=sec>{auto}</span> s. "
           "<button type=button id=stop>Stop</button></p></div>" if auto else "")
        + f"<p class=note id=msg>You will not be asked again for this link for {COOKIE_DAYS} days.</p>"
        "<noscript><p class=note>Continuing needs JavaScript. You can also add "
        "<code>?download=1</code> to the address to download the file.</p></noscript>"
        f"<script nonce='{nonce}'>{script}</script>")
    kit.send(200, _doc(kit, "Anonymous upload — throway", body, preview), "text/html; charset=utf-8",
             _headers(nonce))
    return True


def report_page(kit):
    """GET /report[?url=] — report any throway link, listed or not."""
    nonce = secrets.token_urlsafe(16)
    url = unquote(kit.query_param("url") or "")[:500]
    if url.startswith("/"):
        url = kit.public_base[:len(kit.public_base) - len(kit.prefix)] + url
    body = (
        "<h1>Report abuse</h1>"
        "<p>Phishing, malware, illegal or infringing content. Every report is reviewed.</p>"
        f"<form id=rep method=post action='{kit.prefix}/browse/flag'>"
        f"<label for=url>Link</label><input id=url name=url required maxlength=500 value='{_html.escape(url)}'>"
        "<label for=reason>What is wrong with it?</label>"
        "<textarea id=reason name=reason rows=4 maxlength=200 required></textarea>"
        "<div class=row><button type=submit>Send report</button></div></form>"
        "<p class=note id=msg role=status>Anonymous. Your IP address is stored only as a hash.</p>"
        f"<script nonce='{nonce}'>document.getElementById('rep').addEventListener('submit',function(ev){{"
        "ev.preventDefault();var f=ev.target,m=document.getElementById('msg'),b=f.querySelector('button');"
        "b.disabled=true;fetch(f.action,{method:'POST',headers:{'Content-Type':'application/json',"
        "'Accept':'application/json'},body:JSON.stringify({url:f.url.value,reason:f.reason.value})})"
        ".then(function(r){return r.json().then(function(j){"
        "if(r.ok){f.remove();m.textContent='Report received. Thank you.';}"
        "else{b.disabled=false;m.textContent=r.status===404?"
        "'Nothing found at this link. It may have expired already.':(j.error||'The report was not accepted.');}"
        "});}).catch(function(){b.disabled=false;m.textContent='No connection. Please try again.';});"
        "});</script>")
    return kit.send(200, _doc(kit, "Report abuse — throway", body), "text/html; charset=utf-8",
                    _headers(nonce))


def resolve(root, prefix, url):
    """Map a throway link (absolute or path) to (kind, id), else None."""
    path = urlparse((url or "").strip()).path
    if prefix and (path == prefix or path.startswith(prefix + "/")):
        path = path[len(prefix):]
    parts = [unquote(p) for p in path.split("/") if p]
    if not parts:
        return None
    if parts[0] == "d":
        return ("dir", parts[1]) if len(parts) > 1 else None
    if parts[0] == "pics":
        return ("gallery", parts[2]) if len(parts) > 2 and parts[1] == "g" else None
    fid = parts[0]
    if fid != os.path.basename(fid) or fid.startswith("."):
        return None
    return ("bundle" if os.path.isdir(os.path.join(root, fid)) else "file"), fid
