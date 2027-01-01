"""throway/theme.py — the look of every page of ours (1.94.0).

One source for colours, type, buttons, lists and the site header. Rules:
ink on paper, blue only as the brand mark and for "something is happening";
lines instead of boxes, words instead of pills, one filled button per page.
Pages add only what is special to them. A filled button is always
background:var(--accent) with color:var(--on) — white text would vanish in the
dark theme, where --accent is light."""
import html as _html

from throway import pagecsp

BRAND = "#2563eb"

TOKENS = (
    ":root{--bg:#fff;--card:#f7f7f5;--card2:#eeeeeb;--ink:#141414;--muted:#62625d;--line:#dcdcd7;"
    "--accent:#141414;--on:#fff;--brand:" + BRAND + ";--danger:#b42318;--ok:#15703c;--r:6px;"
    "--mono:ui-monospace,SFMono-Regular,Menlo,monospace;"
    "--paper:var(--bg);--cat-1:#1d4ed8;--radius:6px}"                       # read by comments.css
    "@media (prefers-color-scheme: dark){:root{--bg:#121211;--card:#1b1b1a;--card2:#272725;--ink:#f2f2ef;"
    "--muted:#a5a59e;--line:#373734;--accent:#f2f2ef;--on:#141414;--brand:#60a5fa;--danger:#ff8f80;--ok:#6fcf97;--cat-1:#60a5fa}"
    "html{color-scheme:dark}}"
)

# type, links, focus, header — also for pages that bring their own layout
CORE = (
    "*{box-sizing:border-box}"
    "body{margin:0;font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;background:var(--bg);"
    "color:var(--ink);line-height:1.55;min-height:100vh;-webkit-text-size-adjust:100%}"
    "main{max-width:760px;margin:0 auto;padding:1.4rem 1.5rem 4rem}"
    "a{color:inherit;text-decoration-color:var(--muted);text-underline-offset:3px}"
    "a:hover{text-decoration-color:currentColor}"
    ":focus-visible{outline:2px solid var(--brand);outline-offset:2px}"
    "::selection{background:var(--brand);color:var(--on)}"
    "nav.site{display:flex;align-items:center;gap:1.3rem;min-height:44px;margin:0 0 2.6rem;font-size:.95rem}"
    "nav.site a{color:var(--muted);text-decoration:none;display:inline-flex;align-items:center;min-height:44px}"
    "nav.site a:hover{color:var(--ink)}"
    "nav.site a.logo{color:var(--ink);font-size:1.2rem;font-weight:750;letter-spacing:-.03em;margin-right:auto}"
    ".logo i{color:var(--brand);font-style:normal}"
    "@media(max-width:560px){main{padding:.8rem 1rem 3rem}nav.site{margin-bottom:1.6rem;gap:1rem}}"
)

# the small button next to a filled one: Copy link, Open
SMALL = (
    "button.btn.small,a.btn.small{display:inline-flex;align-items:center;justify-content:center;min-height:40px;"
    "padding:.35rem 1rem;font-size:.92rem;background:none;color:var(--ink);border:1px solid var(--muted)}"
)

# ordinary pages: headings, lists as lines, buttons
BASE = TOKENS + CORE + (
    "h1{font-size:clamp(1.7rem,5vw,2.3rem);font-weight:750;letter-spacing:-.035em;line-height:1.12;margin:0 0 .5rem;overflow-wrap:anywhere}"
    "h2{font-size:1.15rem;letter-spacing:-.015em;margin:2.2rem 0 .6rem}"
    "ul{list-style:none;padding:0;margin:0;border-top:1px solid var(--line)}ul:empty{display:none}"
    "li{border-bottom:1px solid var(--line);padding:.55rem 0;display:flex;justify-content:space-between;align-items:center;gap:.8rem}"
    "li a{text-decoration:none;font-weight:600;min-height:44px;display:flex;align-items:center;flex:1;overflow:hidden;overflow-wrap:anywhere}"
    "li a:hover{text-decoration:underline}"
    "li .sz,li .meta{color:var(--muted);font-size:.85rem;white-space:nowrap}"
    ".thumb{width:44px;height:44px;object-fit:cover;border-radius:4px;flex:none;background:var(--card2)}"
    "span.thumb{display:flex;align-items:center;justify-content:center;color:var(--muted)}"
    "span.thumb svg{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}"
    "a.btn,button.btn{display:inline-flex;align-items:center;justify-content:center;min-height:44px;background:var(--accent);color:var(--on);"
    "border:0;border-radius:var(--r);padding:.5rem 1.15rem;font:600 .95rem system-ui,-apple-system,sans-serif;text-decoration:none;cursor:pointer}"
    "a.btn:hover,button.btn:hover{opacity:.85}"
    + SMALL +
    "a.back{display:inline-flex;align-items:center;min-height:44px;margin-top:1rem;color:var(--muted);text-decoration:none;font-size:.9rem}"
    "a.back:hover{color:var(--ink)}"
    "p.lead,p.sub{color:var(--muted);margin:0 0 1.4rem}"
    ".agenthint{margin-top:2.2rem}"
    ".agenthint summary{cursor:pointer;color:var(--muted);font-size:.85rem;user-select:none}"
    ".agenthint pre{background:var(--card);border-radius:var(--r);padding:.8rem 1rem;font:75%/1.6 var(--mono);overflow-x:auto}"
)


def header(prefix, extra=""):
    """The line on top of every page: home, and the two places to go from there."""
    p = _html.escape(prefix, quote=True)
    return (f"<nav class=site aria-label='throway'><a class=logo href='{p}/'><span>throway<i>.</i></span></a>"
            f"<a href='{p}/browse'>Public</a><a href='{p}/help'>Help</a>{extra}</nav>")


_KIND_ICONS = {
    "image": "<rect x='3' y='4' width='18' height='16' rx='2'/><circle cx='9' cy='10' r='1.6'/><path d='m4 18 5-4 3 2 4-4 4 4'/>",
    "folder": "<path d='M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2.5h8.5A1.5 1.5 0 0 1 21 9v8.5a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5z'/>",
    "video": "<rect x='3' y='5' width='18' height='14' rx='2'/><path d='m10.5 9 4.5 3-4.5 3z'/>",
    "audio": "<path d='M9 18V6l10-2v12'/><circle cx='6.5' cy='18' r='2.5'/><circle cx='16.5' cy='16' r='2.5'/>",
    "text": "<path d='M5 6h14M5 10h14M5 14h14M5 18h8'/>",
    "file": "<path d='M6 3h8l5 5v13H6z'/><path d='M14 3v5h5'/>",
}
_KIND_ICONS.update(gallery=_KIND_ICONS["image"], dir=_KIND_ICONS["folder"], bundle=_KIND_ICONS["folder"])


def preview(family, thumb=None):
    """The small square in front of an entry (1.99.2): its picture, else a
    line icon for what it is. Decorative, the name is next to it."""
    if thumb:
        return f"<img class=thumb src='{_html.escape(thumb, quote=True)}' alt='' loading=lazy decoding=async width=44 height=44>"
    return (f"<span class=thumb aria-hidden=true><svg viewBox='0 0 24 24'>{_KIND_ICONS.get(family, _KIND_ICONS['file'])}</svg></span>")


def share(url, cls="btn small", label="Copy link"):
    """1.98.0: the one control to pass a link on. It copies the link and says so; a page
    that uses it also needs SHARE_JS once."""
    return f"<button type=button class='{cls}' data-share='{_html.escape(url, quote=True)}'>{label}</button>"


# In an embedded gallery the clipboard API is blocked, the old way still works.
SHARE_JS = pagecsp.SCRIPT + (
    "window.throwayCopy=function(u,done,box){"
    "function plain(){var a=document.createElement('textarea'),f=document.activeElement;a.value=u;a.style.cssText='position:fixed;top:0;opacity:0';"
    "(box||document.body).appendChild(a);a.select();var ok=false;try{ok=document.execCommand('copy');}catch(x){}"
    "a.remove();if(f&&f.focus)f.focus({preventScroll:true});if(ok)done();else prompt('Copy this link',u);}"
    "if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(u).then(done,plain);else plain();};"
    "document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('[data-share]');if(!b)return;"
    "e.preventDefault();var old=b.getAttribute('data-label')||b.textContent;b.setAttribute('data-label',old);"
    "throwayCopy(b.getAttribute('data-share'),function(){b.textContent='Link copied';clearTimeout(b._t);"
    "b._t=setTimeout(function(){b.textContent=old;},1800);},b.closest('[role=dialog]'));});</script>")
