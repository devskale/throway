"""secretnote — notes only the link can open (1.99.7).

Narrow interface:
  - reject(qp, ...) -> reason why this upload cannot be a private note, or None
  - serve(kit_or_handler parts) -> (body, content type, headers) for GET /<id>

The browser encrypts the note (AES-128-GCM, 12 random bytes of nonce in front
of the ciphertext) and puts the key behind the # of the link. Browsers never
send that part, so the store holds bytes it cannot read. Opening the link
fetches them with ?raw=1 and decrypts them on the page. Without ?raw=1 nobody
gets the bytes, so link previews and scanners cannot use up a note that opens
once.
"""
import html as _html
import json

from throway import og, pagecsp, theme, views

CTYPE, NAME = "application/octet-stream", "note"
MIN_BYTES = 12 + 16              # nonce and tag of an empty note


def reject(size, multipart=False, **other):
    """other: the options that do not go together with a private note."""
    clash = [k for k, on in other.items() if on]
    if clash:
        return "secret=1 cannot be combined with " + ", ".join(clash)
    if multipart or size < MIN_BYTES:
        return "secret=1 takes the encrypted bytes as the raw body (12 bytes nonce + AES-GCM ciphertext)"
    return None


def describe(url, limit, expires_at):
    """What a script gets without ?raw=1."""
    return json.dumps({
        "secret": True, "once": limit == 1, **({"views_left": limit} if limit else {}), "expires_at": expires_at, "raw": url + "?raw=1",
        "how": "AES-128-GCM. Key: base64url behind the # of the link, never sent to the server. "
               "raw = 12 bytes nonce + ciphertext. " + ("Fetching raw deletes the note." if limit == 1 else "Fetching raw uses one view." if limit else "")})


def card(url):
    return og.page("Private note", "Only the full link opens it.", url)


_JS = r"""(function(){
var C=%s,$=function(i){return document.getElementById(i);},key=location.hash.slice(1),msg=$('msg'),go=$('go');
function say(t,bad){msg.textContent=t;msg.className=bad?'bad':'';}
function bytes(s){s=atob(s.replace(/-/g,'+').replace(/_/g,'/'));var a=new Uint8Array(s.length);for(var i=0;i<s.length;i++)a[i]=s.charCodeAt(i);return a;}
function left(){var m=Math.max(1,Math.round((C.expires*1000-Date.now())/6e4)),h=Math.round(m/60);
return m<60?m+(m===1?' minute':' minutes'):h<48?h+(h===1?' hour':' hours'):Math.round(h/24)+' days';}
if(!/^[\w-]{22}$/.test(key)){go.hidden=true;say('The link is incomplete. Copy all of it, including the part after #.',true);return;}
if(!(window.crypto&&crypto.subtle)){go.hidden=true;say('This browser cannot decrypt the note.',true);return;}
function show(){go.disabled=true;say('');
fetch(location.pathname+'?raw=1',{cache:'no-store'}).then(function(r){
if(r.status===404||r.status===410)throw 'This note is gone.';if(!r.ok)throw 'Could not load the note. Try again.';C.rest=+r.headers.get('X-Views-Left');return r.arrayBuffer();})
.then(function(b){return crypto.subtle.importKey('raw',bytes(key),'AES-GCM',false,['decrypt']).then(function(k){
return crypto.subtle.decrypt({name:'AES-GCM',iv:b.slice(0,12)},k,b.slice(12));}).catch(function(){throw 'The link is damaged, so the note cannot be decrypted.';});})
.then(function(p){var n=$('note');n.textContent=new TextDecoder().decode(p);n.hidden=false;go.hidden=true;$('lead').hidden=true;$('copy').hidden=false;
if(C.views&&!C.rest)say('Deleted from the server. Copy it if you still need it.');else{say((C.rest?'Opens '+C.rest+' more time'+(C.rest>1?'s':'')+'. ':'')+'Expires in '+left());
var t=C.expires*1000-Date.now();if(t<2e9)setTimeout(function(){n.remove();$('copy').hidden=true;say('This note is gone.');},t);}})
.catch(function(e){go.disabled=false;go.hidden=!/Try again/.test(e)&&typeof e==='string';say(typeof e==='string'?e:'No connection. Try again.',true);});}
go.onclick=show;$('copy').onclick=function(){throwayCopy($('note').textContent,function(){throwayDone($('copy'),'Copied');});};
if(!C.views)show();
window.onhashchange=function(){location.reload();};
})();"""


def page(prefix, limit, expires, nonce):
    cfg = json.dumps({"views": limit, "expires": expires or 0})
    lead = views.words(limit) if limit else ""
    return ("<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<meta name=robots content=noindex><title>Private note</title>{og.icon_links()}<style>{theme.BASE}"
            ".nhead{display:flex;align-items:center;justify-content:space-between;min-height:44px}.nhead h1{margin:0}"
            "#copy{margin-right:-12px;min-width:44px;min-height:44px;border:0;background:none;color:var(--muted);cursor:pointer}#copy:hover{color:var(--ink)}"
            "#note{white-space:pre-wrap;overflow-wrap:anywhere;font:1rem/1.6 var(--mono);margin:.8rem 0;padding:1rem;background:var(--card);border:1px solid var(--line);border-radius:var(--r)}"
            "#lead{color:var(--muted);margin:.3rem 0 1.2rem}#msg{color:var(--muted);font-size:.85rem}#msg.bad{color:var(--danger)}[hidden]{display:none!important}"
            f"</style></head><body><main>{theme.header(_html.escape(prefix))}"
            f"<div class=nhead><h1>Private note</h1><button type=button id=copy hidden {theme.label('Copy text')}>{theme.icon('copy')}</button></div>"
            f"<p id=lead{'' if lead else ' hidden'}>{lead}</p><pre id=note hidden tabindex=0></pre>"
            f"<button type=button class=btn id=go{'' if limit else ' hidden'}>Show note</button><p id=msg role=status></p>"
            "<noscript><p>Decrypting needs JavaScript.</p></noscript></main>"
            + theme.SHARE_JS.replace(pagecsp.SCRIPT, f"<script nonce=\"{nonce}\">")
            + f"<script nonce=\"{nonce}\">{_JS % cfg}</script></body></html>")
