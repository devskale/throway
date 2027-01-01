"""throway/theme.py — the look of every page of ours (1.94.0). The guide: docs/UX.md.

One source for colours, type, buttons, lists and the site header. Rules:
ink on paper, blue only as the brand mark and for "something is happening";
lines instead of boxes, words instead of pills, one filled button per page.
Pages add only what is special to them. A filled button is always
background:var(--accent) with color:var(--on) — white text would vanish in the
dark theme, where --accent is light."""
import html as _html
import json as _json

from throway import pagecsp

BRAND = "#2563eb"
SLOGAN = "Disposable File Sharing, Temp URLs & Agent API"      # 1.99.12: how throway describes itself, everywhere; also on static/og.png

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
    "color:var(--ink);line-height:1.55;min-height:100vh;-webkit-text-size-adjust:100%;"
    "-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}"
    "main{max-width:760px;margin:0 auto;padding:1.4rem 1.5rem 4rem}"
    "a{color:inherit;text-decoration-color:var(--muted);text-underline-offset:3px;transition:color .15s,text-decoration-color .15s}"
    "a:hover{text-decoration-color:currentColor}"
    ":focus-visible{outline:2px solid var(--brand);outline-offset:2px}"
    "::selection{background:var(--brand);color:var(--on)}"
    "nav.site{display:flex;align-items:center;gap:1.3rem;min-height:44px;margin:0 0 2.1rem;font-size:.95rem}"
    "nav.site a{color:var(--muted);text-decoration:none;display:inline-flex;align-items:center;min-height:44px;transition:color .15s}"
    "nav.site a:hover{color:var(--ink)}"
    "nav.site a.logo{color:var(--ink);font-size:1.5rem;font-weight:760;letter-spacing:-.045em;margin-right:auto}"
    ".logo i{display:inline-block;width:.3em;height:.3em;margin-left:.09em;border-radius:50%;background:var(--brand);color:transparent;overflow:hidden;line-height:0}"
    "@media(max-width:560px){main{padding:.8rem 1rem 3rem}nav.site{margin-bottom:1.5rem;gap:1rem}}"
    "@media(prefers-reduced-motion:reduce){*{transition:none !important}}"
)

# the small button next to a filled one: Copy link, Open
SMALL = (
    "button.btn.small,a.btn.small{display:inline-flex;align-items:center;justify-content:center;min-height:40px;"
    "padding:.35rem 1rem;font-size:.95rem;background:none;color:var(--ink);border:1px solid var(--line)}"
    "button.btn.small:hover,a.btn.small:hover{border-color:var(--ink);background:var(--card);opacity:1}"
)

# ordinary pages: headings, lists as lines, buttons
BASE = TOKENS + CORE + (
    "h1{font-size:clamp(1.5rem,3.6vw,1.95rem);font-weight:650;letter-spacing:-.025em;line-height:1.18;margin:0 0 .45rem;overflow-wrap:anywhere}"
    "h2{font-size:1.08rem;font-weight:620;letter-spacing:-.015em;margin:2rem 0 .55rem}"
    "ul{list-style:none;padding:0;margin:0;border-top:1px solid var(--line)}ul:empty{display:none}"
    "li{border-bottom:1px solid var(--line);padding:.62rem 0;display:flex;justify-content:space-between;align-items:center;gap:.8rem}"
    "li a{text-decoration:none;font-weight:560;min-height:44px;display:flex;align-items:center;flex:1;overflow:hidden;overflow-wrap:anywhere}"
    "li a:hover{text-decoration:underline}"
    "li .sz,li .meta{color:var(--muted);font-size:.85rem;white-space:nowrap}"
    ".thumb{width:44px;height:44px;object-fit:cover;border-radius:var(--r);flex:none;background:var(--card2)}"
    "span.thumb{display:flex;align-items:center;justify-content:center;color:var(--muted);border:1px solid var(--line)}"
    "span.thumb svg{width:22px;height:22px;fill:none;stroke:currentColor;stroke-width:1.5;stroke-linecap:round;stroke-linejoin:round}"
    "a.btn,button.btn{display:inline-flex;align-items:center;justify-content:center;min-height:44px;background:var(--accent);color:var(--on);"
    "border:0;border-radius:var(--r);padding:.5rem 1.15rem;font:560 .95rem system-ui,-apple-system,sans-serif;text-decoration:none;cursor:pointer;"
    "transition:opacity .15s,border-color .15s,background .15s,color .15s}"
    "a.btn:hover,button.btn:hover{opacity:.85}"
    + SMALL +
    "a.back{display:inline-flex;align-items:center;min-height:44px;margin-top:1rem;color:var(--muted);text-decoration:none;font-size:.85rem}"
    "a.back:hover{color:var(--ink)}"
    "p.lead,p.sub{color:var(--muted);font-size:.95rem;line-height:1.55;margin:0 0 1.4rem}"
    ".agenthint{margin-top:2.2rem}"
    ".agenthint summary{cursor:pointer;color:var(--muted);font-size:.85rem;user-select:none}"
    ".agenthint pre{background:var(--card);border:1px solid var(--line);border-radius:var(--r);padding:.8rem 1rem;font:75%/1.6 var(--mono);overflow-x:auto}"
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


# Lucide (lucide.dev), ISC License, Copyright (c) 2026 Lucide Icons and Contributors
_ICONS = {
    "preview": "<path d='M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 1-19.876 0'/><circle cx='12' cy='12' r='3'/>",
    "bold": "<path d='M6 12h9a4 4 0 0 1 0 8H7a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h7a4 4 0 0 1 0 8'/>",
    "italic": "<line x1='19' x2='10' y1='4' y2='4'/><line x1='14' x2='5' y1='20' y2='20'/><line x1='15' x2='9' y1='4' y2='20'/>",
    "list": "<path d='M3 5h.01'/><path d='M3 12h.01'/><path d='M3 19h.01'/><path d='M8 5h13'/><path d='M8 12h13'/><path d='M8 19h13'/>",
    "back": "<path d='m12 19-7-7 7-7'/><path d='M19 12H5'/>",
    "edit": "<path d='M21.174 6.812a1 1 0 0 0-3.986-3.987L3.842 16.174a2 2 0 0 0-.5.83l-1.321 4.352a.5.5 0 0 0 .623.622l4.353-1.32a2 2 0 0 0 .83-.497z'/><path d='m15 5 4 4'/>",
    "history": "<path d='M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8'/><path d='M3 3v5h5'/><path d='M12 7v5l4 2'/>",
    "raw": "<path d='m16 18 6-6-6-6'/><path d='m8 6-6 6 6 6'/>",
    "copy": "<rect width='14' height='14' x='8' y='8' rx='2' ry='2'/><path d='M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2'/>",
    "link": "<path d='m11 6 1.5-1.5a5 5 0 0 1 8.415 3.51A5 5 0 0 1 19.5 11.5L18 13'/><path d='m13 18-1.5 1.5a5 5 0 0 1-8.415-3.51A5 5 0 0 1 4.5 12.5L6 11'/><path d='m9 15 6-6'/>",
    "download": "<path d='M12 15V3'/><path d='M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4'/><path d='m7 10 5 5 5-5'/>",
    "delete": "<path d='M10 11v6'/><path d='M14 11v6'/><path d='M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6'/><path d='M3 6h18'/><path d='M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2'/>",
    "options": "<path d='M14 17H5'/><path d='M19 7h-9'/><circle cx='17' cy='17' r='3'/><circle cx='7' cy='7' r='3'/>",
    "qr": "<rect width='5' height='5' x='3' y='3' rx='1'/><rect width='5' height='5' x='16' y='3' rx='1'/><rect width='5' height='5' x='3' y='16' rx='1'/><path d='M21 16h-3a2 2 0 0 0-2 2v3'/><path d='M21 21v.01'/><path d='M12 7v3a2 2 0 0 1-2 2H7'/><path d='M3 12h.01'/><path d='M12 3h.01'/><path d='M12 16v.01'/><path d='M16 12h1'/><path d='M21 12v.01'/><path d='M12 21v-1'/>",
    "open": "<path d='M15 3h6v6'/><path d='M10 14 21 3'/><path d='M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6'/>",
    "up": "<path d='m5 12 7-7 7 7'/><path d='M12 19V5'/>",
    "check": "<path d='M20 6 9 17l-5-5'/>",
    "remove": "<path d='M18 6 6 18'/><path d='m6 6 12 12'/>",
    "report": "<path d='M4 22V4a1 1 0 0 1 .4-.8A6 6 0 0 1 8 2c3 0 5 2 7.333 2q2 0 3.067-.8A1 1 0 0 1 20 4v10a1 1 0 0 1-.4.8A6 6 0 0 1 16 16c-3 0-5-2-8-2a6 6 0 0 0-4 1.528'/>",
    "newfile": "<path d='M6 22a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h8a2.4 2.4 0 0 1 1.704.706l3.588 3.588A2.4 2.4 0 0 1 20 8v12a2 2 0 0 1-2 2z'/><path d='M14 2v5a1 1 0 0 0 1 1h5'/><path d='M9 15h6'/><path d='M12 18v-6'/>",
    "rename": "<path d='M12 20h-1a2 2 0 0 1-2-2 2 2 0 0 1-2 2H6'/><path d='M13 8h7a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2h-7'/><path d='M5 16H4a2 2 0 0 1-2-2v-4a2 2 0 0 1 2-2h1'/><path d='M6 4h1a2 2 0 0 1 2 2 2 2 0 0 1 2-2h1'/><path d='M9 6v12'/>",
}


def icon(name, size=20):
    """An icon for a control (1.99.7). The control itself carries the words: see label()."""
    return (f"<svg class=ic viewBox='0 0 24 24' width={size} height={size} fill=none stroke=currentColor stroke-width=1.75 "
            f"stroke-linecap=round stroke-linejoin=round aria-hidden=true>{_ICONS[name]}</svg>")


def label(text):
    """What an icon-only control says on hover and to a screen reader."""
    t = _html.escape(text, quote=True)
    return f"title='{t}' aria-label='{t}'"


def icons():
    """All icons as a dict, for pages that build controls in script."""
    return {k: icon(k) for k in _ICONS}


def share(url, cls="btn small", text="Copy link", size=20):
    """1.98.0: the one control to pass a link on. It copies the link and says so; a page
    that uses it also needs SHARE_JS once."""
    return f"<button type=button class='{cls}' data-share='{_html.escape(url, quote=True)}' {label(text)}>{icon('link', size)}</button>"


# In an embedded gallery the clipboard API is blocked, the old way still works.
SHARE_JS = pagecsp.SCRIPT + (
    "window.throwayCopy=function(u,done,box){"
    "function plain(){var a=document.createElement('textarea'),f=document.activeElement;a.value=u;a.style.cssText='position:fixed;top:0;opacity:0';"
    "(box||document.body).appendChild(a);a.select();var ok=false;try{ok=document.execCommand('copy');}catch(x){}"
    "a.remove();if(f&&f.focus)f.focus({preventScroll:true});if(ok)done();else prompt('Copy this link',u);}"
    "if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(u).then(done,plain);else plain();};"
    # the icon turns into a check mark, and back
    "window.throwayDone=function(b,say){if(!b._old)b._old=[b.innerHTML,b.title];var z=b.querySelector('svg').getAttribute('width');"
    "var w=b.querySelector('span');b.innerHTML=" + _json.dumps(icon("check")).replace("</", "<\\/") + "+(w?'<span>Copied<\\/span>':'');b.firstChild.setAttribute('width',z);b.firstChild.setAttribute('height',z);"
    "function name(t){b.title=t;b.setAttribute('aria-label',t);}name(say);clearTimeout(b._t);"
    "b._t=setTimeout(function(){b.innerHTML=b._old[0];name(b._old[1]);b._old=null;},1800);};"
    "document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('[data-share]');if(!b)return;"
    "e.preventDefault();throwayCopy(b.getAttribute('data-share'),function(){throwayDone(b,'Link copied');},b.closest('[role=dialog]'));});</script>")
