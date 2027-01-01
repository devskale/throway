/* throway comments client (since 1.69.0) — the pinned review layer as a module.
 *
 * One tag makes any page in a dir commentable:
 *     <script src="/throway/assets/comments.js" defer></script>
 * The script finds its endpoint from the page's own address (/d/<key>/…), loads
 * its stylesheet (assets/comments.css) and builds the UI when that has arrived.
 * Outside a dir (file://, a single upload) it does nothing.
 *
 * UX: the page stays a page — click, select and copy work as always. Holding
 * Cmd (Mac) or Ctrl turns the cursor into the marker: a click drops a pin and
 * opens a small composer right there (Enter sends, Esc discards), a drag marks
 * an area. The + button does the same without a key; with text selected it
 * comments that text. The dock is only the list. No name field —
 * a name is opt-in behind one small button. Agents read the comments back
 * with GET /d/<key>/comments and ack with PATCH (see /help/comments).
 *
 * Anchoring follows the W3C Web Annotation model in spirit — an element plus a
 * geometry — packed into the server's free-form `target` string (throway
 * /help/comments, ≤120 chars from [A-Za-z0-9 #_.:[]=~*>'"()%-]):
 *     <block-id>                         whole block (v1 targets, still valid)
 *     <block-id>[ <rel-selector>] xywh=x%,y%          a point, in percent of the host's box
 *     <block-id>[ <rel-selector>] xywh=x%,y%,w%,h%      an area
 * The host is the smallest element under the point (a paragraph, a heading, a
 * cell), addressed by a short CSS path from the block (p:nth-of-type(2)>code) —
 * W3C "refinement of selection". The page may reflow around it; the pin stays.
 * Percent keeps pins resolution-independent; the block id is the author's
 * stable `data-cmt` slug. Anchors are never certain (Hypothesis, "Robust
 * Anchoring"): a comment whose block vanished stays listed instead of vanishing.
 *
 * Contract: GET/POST /d/<key>/comments · PATCH/DELETE /d/<key>/comments/<id>.
 * Text is immutable on the server — the dock offers done / reopen / delete,
 * never an edit. ES5 on purpose: no build step, runs in every browser. */
(function boot() {
  'use strict';
  if (!document.body) { document.addEventListener('DOMContentLoaded', boot); return; }   // a tag in <head> without defer

  var MAX_TEXT = 2000, MAX_AUTHOR = 40, POLL_MS = 15000;
  var DRAG_MIN = 6, BOX_MIN = 14, QUOTE_MAX = 160;
  var TARGET_RE = /^[A-Za-z0-9 #_.:\[\]=~*>,'"()%-]{1,120}$/;
  var CANDIDATES = 'section, article, figure, table, pre, blockquote, .card, .band, li';
  var BLOCKISH = CANDIDATES + ', div, p, h1, h2, h3, h4, h5, tr, ul, ol, dl, main, header, footer, nav, aside';
  var INTERACTIVE = '#cmt-dock, #cmt-bar, #cmt-pop, #cmt-armed, a, button, input, textarea, select, label, summary, [contenteditable]';
  var OVERLAY = '#cmt-dock, #cmt-bar, #cmt-pop, #cmt-armed, .cmt-pin, .cmt-area, .cmt-draw';

  // ── where am I? ────────────────────────────────────────────────────────
  // 1.79.0: prefer explicit <meta name="throway:comments-api"> (works for
  // single files /<id>/comments as well as dirs /d/<key>/comments); fall back
  // to deriving /d/<key>/comments from location.pathname for manual embeds.
  if (!/^https?:$/.test(location.protocol) || document.getElementById('cmt-toggle')) return;
  var optOut = document.querySelector('meta[name="throway:comments"]');
  if (optOut && String(optOut.getAttribute('content') || '').toLowerCase() === 'off') return;
  var metaApi = document.querySelector('meta[name="throway:comments-api"]');
  var API = metaApi ? String(metaApi.getAttribute('content') || '').trim() : '';
  var BASE = '';
  if (API) {
    var sc = document.querySelector('script[src*="assets/comments.js"]');
    if (sc) {
      var src = sc.getAttribute('src') || '';
      var ai = src.indexOf('/assets/comments.js');
      if (ai >= 0) BASE = src.slice(0, ai);
    }
  } else {
    var loc = /\/d\/([^/?#]+)(?:\/[^/?#]*)?$/.exec(location.pathname);
    if (!loc) return;
    BASE = location.pathname.slice(0, loc.index);
    API = BASE + '/d/' + loc[1] + '/comments';
  }
  // The stylesheet lives next to this script; the UI is built once it is there
  // (or failed — an unstyled layer still works) so nothing flashes unstyled.
  if (document.getElementById('cmt-css')) return;   // a second tag
  var sheet = document.createElement('link');
  sheet.id = 'cmt-css';
  sheet.rel = 'stylesheet';
  sheet.href = BASE + '/assets/comments.css';
  sheet.onload = sheet.onerror = start;
  document.head.appendChild(sheet);

  function start() {
  sheet.onload = sheet.onerror = null;
  var COARSE = !!(window.matchMedia && window.matchMedia('(hover: none), (pointer: coarse)').matches);

  var MAC = /Mac|iP(hone|ad|od)/.test(navigator.platform || '');
  var KEY = MAC ? '\u2318' : 'Ctrl';
  function mod(e) { return MAC ? e.metaKey : e.ctrlKey; }   // the comment key (Ctrl-click on a Mac is the context menu)

  // ── helpers ────────────────────────────────────────────────────────────
  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }
  function btn(label, fn, cls) {
    var b = el('button', cls, label);
    b.type = 'button';
    b.onclick = fn;
    return b;
  }
  function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }
  function slug(s) {
    return String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40);
  }
  function selText() {
    try { return String(window.getSelection && window.getSelection()).replace(/\s+/g, ' ').trim().slice(0, QUOTE_MAX); }
    catch (e) { return ''; }
  }

  // ── targets: "<id>[ xywh=x%,y%[,w%,h%]]" ───────────────────────────────
  function parseTarget(t) {
    var s = String(t || ''), i = s.lastIndexOf(' xywh='), geo = null, head, parts;
    if (i > 0) geo = s.slice(i + 6).split(',').map(function (v) { return parseFloat(v); });
    head = i > 0 ? s.slice(0, i) : s;
    parts = head.split(' ');
    return { id: parts.shift(), rel: parts.join(' '), geo: geo && geo.length >= 2 ? geo : null };
  }
  function encodeTarget(id, rel, geo) {
    var head = rel ? id + ' ' + rel : id;
    return geo ? head + ' xywh=' + geo.map(function (v) { return Math.round(v * 10) / 10 + '%'; }).join(',') : head;
  }
  function relPath(block, host) {   // a short CSS path from the block down to its host: p:nth-of-type(2)>code
    if (!host || host === block || !block.contains(host)) return '';
    var parts = [], e = host;
    while (e && e !== block && parts.join('>').length < 44) {
      var n = 1, c = 0, sib = e;
      while ((sib = sib.previousElementSibling)) { if (sib.tagName === e.tagName) n++; }
      sib = e;
      while ((sib = sib.nextElementSibling)) { if (sib.tagName === e.tagName) c++; }
      parts.unshift(e.tagName.toLowerCase() + (n + c > 1 ? ':nth-of-type(' + n + ')' : ''));
      e = e.parentElement;
    }
    return e === block ? parts.join('>') : '';
  }
  function blockOf(id) {   // the block a target names: data-cmt first, then any CSS selector
    var b = null;
    try { b = $('[data-cmt="' + String(id).replace(/(["\\])/g, '\\$1') + '"]'); } catch (e) { b = null; }
    if (!b && id === 'page') return pageAnchor();
    if (!b) { b = autoBlock(id); if (b) return enroll(b); }   // an id this client gave a block in an earlier visit
    if (!b && TARGET_RE.test(id)) { try { b = $(id); } catch (e2) { b = null; } }
    return b;
  }
  function resolve(t) {   // → { block, host, geo }: the stable block, the element the geometry is relative to
    var p = parseTarget(t), b = blockOf(p.id), h = b;
    if (b && p.rel) { try { h = b.querySelector(p.rel) || b; } catch (e) { h = b; } }
    return b ? { block: b, host: h, geo: p.geo, id: p.id, rel: p.rel } : null;
  }
  var LEAFISH = 'p, h1, h2, h3, h4, h5, h6, li, td, th, dt, dd, pre, figcaption, caption, code, img, svg, blockquote, .val';
  function hostForPoint(elm, block) {   // the smallest text-level element under the point, inside the block
    var h = elm && elm.closest ? elm.closest(LEAFISH) : null;
    if (h && !block.contains(h)) h = null;
    if (!h && elm && elm !== block && block.contains(elm) && elm.children.length === 0) h = elm;
    return h || block;
  }
  function textOf(e) {   // the page's own text, without the numbers of our pins
    var c = e.cloneNode(true);
    $$('.cmt-pin', c).forEach(function (p) { p.remove(); });
    return (c.textContent || '').replace(/\s+/g, ' ').trim();
  }
  function labelOf(t) {
    var a = resolve(t);
    if (!a) return '';
    if (a.block === document.body) return document.title || 'page';
    var h = a.block.querySelector('h1,h2,h3,h4,th,caption,.kicker,.val');
    return textOf(h || a.block).slice(0, 60) || a.id;
  }
  function zone(x, y) {
    var h = x < 33 ? 'left' : (x > 66 ? 'right' : 'centre');
    var v = y < 33 ? 'top' : (y > 66 ? 'bottom' : 'middle');
    return v + ' ' + h;
  }
  function coveredBy(a) {   // what a frame covers: the innermost annotated blocks inside it
    var r = a.host.getBoundingClientRect(), found = [];
    if (!a.geo || a.geo.length !== 4 || !r.width || !r.height) return found;
    var x1 = r.left + a.geo[0] / 100 * r.width, y1 = r.top + a.geo[1] / 100 * r.height;
    var x2 = x1 + a.geo[2] / 100 * r.width, y2 = y1 + a.geo[3] / 100 * r.height;
    var fw = x2 - x1, fh = y2 - y1;
    $$('[data-cmt]', a.host).forEach(function (b) {
      var q = b.getBoundingClientRect();
      if (!q.width || !q.height) return;
      var w = Math.min(q.right, x2) - Math.max(q.left, x1), h = Math.min(q.bottom, y2) - Math.max(q.top, y1);
      if (w > 0 && h > 0 && (w * h) / (q.width * q.height) >= 0.6 && (w * h) / (fw * fh) <= 1.0001) found.push(b);
    });
    return found.filter(function (b) {   // a card inside an annotated section: keep the card
      return !found.some(function (o) { return o !== b && b.contains(o); });
    });
  }
  function whereOf(t) {   // "Card „Uptime" · „99.62 %" — middle right" / "Section — area: „20 s", „200 · 40 · 200""
    var a = resolve(t), own = '', tail = '';
    if (!a) return 'block not on this page: ' + parseTarget(t).id;
    if (a.geo && a.geo.length === 4) {
      var names = coveredBy(a).map(function (b) { return '"' + labelOf(b.getAttribute('data-cmt')) + '"'; });
      tail = ' — area' + (names.length ? ': ' + names.slice(0, 3).join(', ') + (names.length > 3 ? ' +' + (names.length - 3) : '') : '');
    } else if (a.geo) {
      own = a.host !== a.block ? ' · "' + textOf(a.host).slice(0, 40) + '"' : '';
      tail = ' — ' + zone(a.geo[0], a.geo[1]);
    }
    return labelOf(t) + own + tail;
  }

  // ── anchors ────────────────────────────────────────────────────────────
  var used = {};
  $$('[data-cmt]').forEach(function (b) { used[b.getAttribute('data-cmt')] = 1; });
  // Blocks the author did not mark get an id from the client. It must be the SAME id on
  // every visit (a pin has to find its block again after a reload), so it is derived from
  // the page alone — element id → heading slug → tag + position — and numbered in document
  // order, never in the order somebody happened to click.
  var auto = null;
  function autoBase(b) {
    var tag = b.tagName.toLowerCase(), h = b.querySelector('h1,h2,h3,h4,.kicker,.val'), id = b.id;
    // a heading names only the block that owns it — not every wrapper around that block
    if (!id && h && h.parentElement.closest(BLOCKISH) === b) id = slug(h.textContent);
    if (!id && !b.children.length) id = slug(b.textContent);
    if (id && !TARGET_RE.test(id)) id = slug(id);
    return id || (tag + '-' + ($$(tag).indexOf(b) + 1));
  }
  function autoIndex() {
    if (auto) return auto;
    var seen = {};
    auto = { ids: [], els: [] };
    $$(BLOCKISH).forEach(function (b) {
      if ((b.hasAttribute('data-cmt') && !b.hasAttribute('data-cmt-auto')) || b.closest(OVERLAY)) return;
      var base = autoBase(b), k = (seen[base] = (seen[base] || 0) + 1), id = k > 1 ? base + '-' + k : base;
      while (used[id]) id += '-x';   // never shadow an id the author set
      auto.ids.push(id);
      auto.els.push(b);
    });
    return auto;
  }
  function autoBlock(id) { var i = autoIndex().ids.indexOf(id); return i < 0 ? null : auto.els[i]; }
  function enroll(b) {   // give an unmarked block its stable id (NOT the response adopt() below)
    if (b.hasAttribute('data-cmt')) return b;
    var i = autoIndex().els.indexOf(b);
    b.setAttribute('data-cmt', i < 0 ? autoBase(b) : auto.ids[i]);
    b.setAttribute('data-cmt-auto', '');
    return b;
  }
  function annotate() {   // fallback for pages built without data-cmt (hand-set ids stay the plan)
    if ($$('[data-cmt]').length) return;
    $$(CANDIDATES).forEach(function (b) {
      if (b.closest('nav, header, footer') || b.offsetHeight < 28) return;
      enroll(b);
    });
  }
  function anchorFor(elm) {   // nearest annotated ancestor — or annotate the nearest block-like one
    var a = elm && elm.closest && elm.closest('[data-cmt]');
    if (a && a !== document.body) return a;   // the page anchor is the last resort, not the nearest block
    var b = elm;
    while (b && b !== document.body && !(b.matches && b.matches(BLOCKISH))) b = b.parentElement;
    if (!b || b === document.body || b === document.documentElement) return pageAnchor();
    return enroll(b);
  }
  function pageAnchor() {
    var p = $('[data-cmt="page"]');
    if (!p) { p = document.body; p.setAttribute('data-cmt', 'page'); }
    return p;
  }
  function elementAt(x, y) {   // the page's own element under a point (never our overlay)
    var all = document.elementsFromPoint ? document.elementsFromPoint(x, y) : [], i, best = null, area = Infinity;
    for (i = 0; i < all.length; i++) {
      if (!all[i].closest || !all[i].closest(OVERLAY)) return all[i];
    }
    $$('[data-cmt]').forEach(function (b) {   // outside the viewport: the smallest block whose box contains the point
      var r = b.getBoundingClientRect();
      if (x >= r.left && x <= r.right && y >= r.top && y <= r.bottom && r.width * r.height < area) { best = b; area = r.width * r.height; }
    });
    return best;
  }
  function anchorForBox(b) {   // → { block, host }: the nearest element containing the whole frame, inside an annotated block
    var cx = (b.x1 + b.x2) / 2, cy = (b.y1 + b.y2) / 2, elm = elementAt(cx, cy), a = null, block;
    while (elm && elm !== document.documentElement && elm !== document.body) {
      var r = elm.getBoundingClientRect();
      if (r.left <= b.x1 + 1 && r.top <= b.y1 + 1 && r.right >= b.x2 - 1 && r.bottom >= b.y2 - 1) { a = elm; break; }
      elm = elm.parentElement;
    }
    a = a || elementAt(cx, cy);
    block = anchorFor(a);   // annotates the nearest block-like ancestor when needed
    return { block: block, host: a && a !== block && block.contains(a) ? a : block };
  }
  function pct(a, clientX, clientY) {   // a point in percent of the anchor's box
    var r = a.getBoundingClientRect();
    if (!r.width || !r.height) return [0, 0];
    return [clamp((clientX - r.left) / r.width * 100, 0, 100), clamp((clientY - r.top) / r.height * 100, 0, 100)];
  }

  // ── state ──────────────────────────────────────────────────────────────
  var list = [], etag = null, busy = false, readOnly = false;
  var queue = [], pins = [], draft = null, lastSel = '', showResolved = false;
  var author = '';
  try { author = localStorage.getItem('cmt-author') || ''; } catch (e) {}

  // ── UI (built once; user-generated text only ever goes in via textContent) ──
  var toggle = el('button'), badge = el('span', 'cmt-badge', '0');
  toggle.id = 'cmt-toggle';
  toggle.type = 'button';
  toggle.title = 'Comments on this page';
  toggle.appendChild(el('span', null, 'Comments'));
  toggle.appendChild(badge);
  var dock = el('aside');
  dock.id = 'cmt-dock';
  dock.setAttribute('aria-label', 'Comments');
  var count = el('span', 'cmt-count', '');
  var as = btn('', function () {   // a name is opt-in: one prompt, remembered — never a field in the composer
    var v = window.prompt('Name shown with your comments (optional)', author);
    if (v == null) return;
    author = v.trim().slice(0, MAX_AUTHOR);
    try { localStorage.setItem('cmt-author', author); } catch (e) {}
    asLabel();
  }, 'cmt-as');
  as.title = 'Name shown with your comments (optional)';
  function asLabel() { as.textContent = author || 'Name'; }
  asLabel();
  var addTitle = COARSE ? 'Add a comment' : 'Add a comment (' + KEY + '-click)';
  var add = btn('+', addComment, 'cmt-add'), plus = btn('+', addComment);
  plus.id = 'cmt-new';
  add.title = plus.title = addTitle;
  add.setAttribute('aria-label', 'Add a comment');
  plus.setAttribute('aria-label', 'Add a comment');
  add.onmousedown = plus.onmousedown = function (e) { e.preventDefault(); };   // keeps the selected text selected
  var frameBtn = btn('▭', function () { arm('frame'); }, 'cmt-frame');
  frameBtn.title = 'Frame an area without dragging: tap the first corner, then the opposite one';
  frameBtn.hidden = !COARSE;   // with a mouse a drag marks the area
  var close = btn('×', closeDock, 'cmt-x');
  close.title = 'Close (Esc)';
  var head = el('div', 'cmt-head');
  head.appendChild(el('b', null, 'Comments'));
  head.appendChild(count);
  head.appendChild(as);
  head.appendChild(add);
  head.appendChild(frameBtn);
  head.appendChild(close);
  var listEl = el('div', 'cmt-list');
  var dstatus = el('div', 'cmt-status');
  dock.appendChild(head);
  dock.appendChild(listEl);
  dock.appendChild(dstatus);
  // the composer: a small popover at the pin — text, Enter, done
  var pop = el('form');
  pop.id = 'cmt-pop';
  var text = el('textarea', 'cmt-text');
  text.maxLength = MAX_TEXT;
  text.required = true;
  text.rows = 2;
  text.setAttribute('placeholder', COARSE ? 'Comment' : 'Comment — Enter sends');
  text.setAttribute('aria-label', 'Comment');
  var send = btn('↵', submit, 'cmt-send');
  send.title = 'Send (Enter)';
  var status = el('div', 'cmt-status');
  var row = el('div', 'cmt-row');
  row.appendChild(status);
  row.appendChild(send);
  pop.appendChild(text);
  pop.appendChild(row);
  pop.onsubmit = function (e) { e.preventDefault(); submit(); };
  text.addEventListener('keydown', function (e) {   // Enter sends, Shift+Enter breaks the line (touch keyboards: the button)
    if (e.key !== 'Enter' || e.shiftKey || e.isComposing || COARSE) return;
    e.preventDefault();
    submit();
  });
  var armed = el('div');
  armed.id = 'cmt-armed';
  var armedMsg = el('span', 'cmt-armed-msg', '');
  armed.appendChild(armedMsg);
  armed.appendChild(btn('Cancel', function (e) { e.stopPropagation(); arm(false); }, 'cmt-armed-x'));
  var bar = el('div');
  bar.id = 'cmt-bar';
  bar.appendChild(toggle);
  bar.appendChild(plus);
  document.body.appendChild(bar);
  document.body.appendChild(dock);
  document.body.appendChild(pop);
  document.body.appendChild(armed);

  function say(msg, isErr) {
    status.textContent = dstatus.textContent = msg;
    status.className = dstatus.className = 'cmt-status' + (isErr ? ' err' : '');
  }
  function openCount() {
    var n = 0;
    for (var i = 0; i < list.length; i++) { if (list[i].status !== 'done') n++; }
    return n;
  }
  function openDock() {
    dock.classList.add('show');
    document.body.classList.add('cmt-open');
  }
  function closeDock() {
    dock.classList.remove('show');
    document.body.classList.remove('cmt-open');
    arm(false);
  }
  var armedMode = 'point', corner = null;
  function arm(mode) {   // placement mode: a full-screen layer takes one gesture (touch, keyboard, or by choice)
    armedMode = mode === 'frame' ? 'frame' : 'point';
    if (mode) armedMsg.textContent = armedMode === 'frame'
      ? 'Tap the first corner, then the opposite one. Esc cancels.'
      : (COARSE ? 'Tap' : 'Click') + ' a spot, or drag over an area';
    corner = null;
    if (draw) { draw.remove(); draw = null; }
    armed.classList.toggle('show', !!mode);
    hidePlus();
    if (mode) { dock.classList.remove('show'); document.body.classList.remove('cmt-open'); }
  }
  function setDraw(x1, y1, x2, y2) {   // the preview rectangle while a frame is being placed
    if (!draw) { draw = el('div', 'cmt-draw'); document.body.appendChild(draw); }
    draw.style.left = Math.min(x1, x2) + 'px';
    draw.style.top = Math.min(y1, y2) + 'px';
    draw.style.width = Math.abs(x2 - x1) + 'px';
    draw.style.height = Math.abs(y2 - y1) + 'px';
  }
  function finishFrame(c, x, y) {   // two taps (or one drag) → an area draft
    var x1 = Math.min(c.x, x), y1 = Math.min(c.y, y), x2 = Math.max(c.x, x), y2 = Math.max(c.y, y);
    arm(false);
    if (x2 - x1 >= BOX_MIN && y2 - y1 >= BOX_MIN) newBox({ x1: x1, y1: y1, x2: x2, y2: y2 });
  }

  // ── placing a comment ──────────────────────────────────────────────────
  function startDraft(block, host, geo, quote) {
    var target = encodeTarget(block.getAttribute('data-cmt'), relPath(block, host), geo);
    if (target.length > 120) target = encodeTarget(block.getAttribute('data-cmt'), '', geo);   // contract: ≤ 120 chars
    draft = { anchor: block, host: host, geo: geo, target: target };
    if (quote && !text.value) text.value = draft.quote = '> ' + quote + '\n\n';
    say('');
    renderPins();
    placePop();
    text.focus();   // synchronously, inside the user's gesture: a mobile keyboard opens only then
  }
  function placePop() {   // the composer hangs just below its pin (or its frame); above when the viewport ends
    pop.classList.toggle('show', !!draft);
    if (!draft) return;
    var r = draft.host.getBoundingClientRect(), g = draft.geo || [50, 50];
    var x = r.left + g[0] / 100 * r.width, y0 = r.top + g[1] / 100 * r.height;
    var y = y0 + (g.length === 4 ? g[3] / 100 * r.height : 0);
    var w = pop.offsetWidth, h = pop.offsetHeight, top = y + 10;
    if (top + h > window.innerHeight - 8) top = Math.max(8, y0 - h - 30);
    pop.style.left = clamp(x + 10, 8, Math.max(8, window.innerWidth - w - 8)) + 'px';
    pop.style.top = top + 'px';
  }
  function cancelDraft() {
    if (!draft) return;
    draft = null;
    text.value = '';
    say('');
    renderPins();
    placePop();
  }
  function addComment() {   // the + button: the selected text if there is one, else the next spot
    var s = window.getSelection && window.getSelection(), q = selText(), r = null;
    if (q && s.rangeCount && !(s.anchorNode.parentElement || document.body).closest(OVERLAY)) {
      r = s.getRangeAt(0).getClientRects();
      r = r[r.length - 1];
    }
    if (!r || r.bottom < 0 || r.top > window.innerHeight) { arm('point'); return; }
    closeDock();
    lastSel = q;
    newPoint(r.right - 1, r.top + r.height / 2);
  }
  function newPoint(x, y) {
    var elm = elementAt(x, y), a = anchorFor(elm), host = hostForPoint(elm, a);
    startDraft(a, host, pct(host, x, y), lastSel);
    lastSel = '';
  }
  function newBox(b) {
    var a = anchorForBox(b), p1 = pct(a.host, b.x1, b.y1), p2 = pct(a.host, b.x2, b.y2);
    startDraft(a.block, a.host, [p1[0], p1[1], Math.abs(p2[0] - p1[0]), Math.abs(p2[1] - p1[1])], '');
  }

  // ── pins, frames, list ─────────────────────────────────────────────────
  function place(node, a, geo) {   // a pin on its tip (point) or a frame's corner (area)
    if (!geo) { node.classList.add('corner'); return; }
    var x = geo[0], y = geo.length === 4 ? geo[1] : geo[1];
    node.classList.add('at');
    if (y < 9) node.classList.add('low');
    node.style.left = x + '%';
    node.style.top = y + '%';
  }
  function renderPins() {
    var i, j;
    for (i = 0; i < pins.length; i++) { pins[i].node.remove(); if (pins[i].host !== document.body) pins[i].host.classList.remove('cmt-block'); }
    pins = [];
    var groups = [];
    function group(t) {
      for (j = 0; j < groups.length; j++) { if (groups[j].t === t) return groups[j]; }
      g = { t: t, cs: [], num: 0 };
      groups.push(g);
      return g;
    }
    var g;
    for (i = 0; i < list.length; i++) { g = group(list[i].target); g.cs.push(list[i]); g.num = g.num || (i + 1); }
    if (draft) { g = group(draft.target); g.draft = true; }
    var seen = {};
    groups.forEach(function (gr) {
      var a = draft && gr.draft ? { block: draft.anchor, host: draft.host, geo: draft.geo } : resolve(gr.t);
      var holder;   // where the pin/frame node hangs: the host (a <table> cannot host a button)
      if (!a) return;   // orphan: stays in the list, never silently dropped
      if (a.host !== document.body && getComputedStyle(a.host).position === 'static') a.host.classList.add('cmt-block');
      holder = a.host.tagName === 'TABLE' ? ($('caption', a.host) || $('th, td', a.host) || a.host) : a.host;
      var isDone = gr.cs.length > 0 && gr.cs.every(function (c) { return c.status === 'done'; });
      if (a.geo && a.geo.length === 4) {   // the frame of an area comment
        var f = el('div', 'cmt-area' + (gr.draft ? ' draft' : isDone ? ' done' : ''));
        f.style.left = a.geo[0] + '%'; f.style.top = a.geo[1] + '%';
        f.style.width = a.geo[2] + '%'; f.style.height = a.geo[3] + '%';
        holder.appendChild(f);
        pins.push({ node: f, host: a.host, frame: gr.t });
        gr.frame = f;
      }
      var pin = btn(gr.draft ? '+' : gr.num + (gr.cs.length > 1 ? '+' : ''), function (e) {
        e.stopPropagation();
        openDock();
        locate(gr.t);
      }, 'cmt-pin' + (gr.draft ? ' draft' : isDone ? ' done' : ''));
      pin.title = gr.cs.length ? gr.cs.map(function (c) { return (c.author || 'Anonymous') + ': ' + c.text.slice(0, 50); }).join('\n') : 'New comment';
      place(pin, a.host, a.geo);
      // pins on the same spot fan out instead of stacking
      var key = a.geo ? Math.round(a.geo[0]) + ',' + Math.round(a.geo[1]) : 'c';
      if (!a.geo || a.geo.length === 4) key += ',' + gr.t;
      var n = (seen[key] = (seen[key] || 0) + 1) - 1;
      if (n && a.geo && a.geo.length === 2) pin.style.marginLeft = (n * 22) + 'px';
      holder.appendChild(pin);
      gr.pin = pin;
      pins.push({ node: pin, host: a.host, target: gr.t });
    });
    groups.forEach(function (gr) {   // keep the grouping reachable for the list
      gr.cs.forEach(function (c) { c.__g = gr; });
    });
    if (draft) draft.__g = groups.filter(function (gr) { return gr.draft; })[0];
  }
  function item(c, missing) {
    var d = el('div', 'cmt-item' + (c.status === 'done' ? ' done' : ''));
    var who = el('div', 'cmt-who');
    var left = el('span');
    left.appendChild(el('span', 'cmt-num', String(c.__n)));
    left.appendChild(document.createTextNode(c.author || 'Anonymous'));
    who.appendChild(left);
    who.appendChild(el('time', null, String(c.created || '').slice(0, 16).replace('T', ' ')));
    d.appendChild(who);
    d.appendChild(el('div', 'cmt-on' + (missing ? ' missing' : ''), (missing ? '⚠ ' : '@ ') + whereOf(c.target)));
    var tx = el('div', 'cmt-txt');
    var m = /^> ([^\n]*)(?:\n\n([\s\S]*))?$/.exec(c.text);   // a quoted selection reads as a quote
    if (m) { tx.appendChild(el('span', 'cmt-quote', m[1])); tx.appendChild(document.createTextNode(m[2])); }
    else tx.textContent = c.text;
    d.appendChild(tx);
    var act = el('div', 'cmt-act');
    act.appendChild(btn('Locate', function () { locate(c.target); }));
    if (!readOnly) {
      act.appendChild(btn(c.status === 'done' ? 'Reopen' : 'Done',
        function () { change(c, c.status === 'done' ? 'open' : 'done'); }));
      act.appendChild(btn('Delete', function () { remove(c); }));
    }
    d.appendChild(act);
    return d;
  }
  function render() {
    list.forEach(function (c, i) { c.__n = i + 1; });
    renderPins();
    while (listEl.firstChild) listEl.removeChild(listEl.firstChild);
    if (!list.length && !queue.length && !draft) {
      var empty = el('div', 'cmt-empty');
      empty.appendChild(document.createTextNode('No comments yet. '));
      empty.appendChild(el('b', null, COARSE ? 'Tap +' : KEY + '-click'));
      empty.appendChild(document.createTextNode(COARSE ? ' to add one.' : ' a spot to add one, ' + KEY + '-drag for an area.'));
      listEl.appendChild(empty);
    }
    var resolved = el('div', 'cmt-resolved-list');
    list.forEach(function (c) {
      var it = item(c, !resolve(c.target));
      (c.status === 'done' ? resolved : listEl).appendChild(it);
    });
    if (resolved.childNodes.length) {   // resolved ones leave the surface, stay reachable
      var head = el('div', 'cmt-resolved'), toggle = btn((showResolved ? '▾ ' : '▸ ') + 'Resolved (' + resolved.childNodes.length + ')', function () {
        showResolved = !showResolved;
        resolved.classList.toggle('show', showResolved);
        toggle.textContent = (showResolved ? '▾ ' : '▸ ') + 'Resolved (' + resolved.childNodes.length + ')';
      });
      head.appendChild(toggle);
      if (showResolved) resolved.classList.add('show');
      listEl.appendChild(head);
      listEl.appendChild(resolved);
    }
    queue.forEach(function (q) {
      var d = el('div', 'cmt-item queued');
      q.label = el('div', 'cmt-on', '');
      d.appendChild(q.label);
      d.appendChild(el('div', 'cmt-txt', q.c.text));
      var act = el('div', 'cmt-act');
      act.appendChild(btn('Send now', function () { q.due = 0; tick(); }));
      act.appendChild(btn('Discard', function () {
        queue.splice(queue.indexOf(q), 1);
        render();
      }));
      d.appendChild(act);
      listEl.appendChild(d);
    });
    if (readOnly) listEl.appendChild(el('div', 'cmt-empty', 'Write-protected page — the agent resolves comments.'));
    badge.textContent = String(openCount());
    count.textContent = list.length ? openCount() + ' open · ' + (list.length - openCount()) + ' done' : '';
    send.disabled = busy;
    send.textContent = busy ? '…' : '↵';
    placePop();
    tick();
  }
  function locate(t) {
    var a = draft && draft.target === t ? { block: draft.anchor, host: draft.host, geo: draft.geo } : resolve(t);
    $$('.cmt-current').forEach(function (x) { x.classList.remove('cmt-current'); });
    if (!a) return;
    var mark = null, i;   // the frame of an area, else the pin, else the block (v1 targets)
    for (i = 0; i < pins.length; i++) { if (pins[i].frame === t) mark = pins[i].node; }
    if (!mark) { for (i = 0; i < pins.length; i++) { if (pins[i].target === t) mark = pins[i].node; } }
    if (!mark && !a.geo) mark = a.block;
    if (mark) { mark.classList.add('cmt-current'); mark.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'smooth' }); }
    else (a.host || a.block).scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'smooth' });
  }

  // ── network ────────────────────────────────────────────────────────────
  function call(method, url, body) {
    var h = { 'Accept': 'application/json' };
    if (body) h['Content-Type'] = 'application/json';
    if (etag) h[method === 'GET' ? 'If-None-Match' : 'If-Match'] = etag;
    return fetch(url, {
      method: method, headers: h, cache: 'no-store',
      body: body ? JSON.stringify(body) : undefined
    }).then(function (r) {
      return r.json().catch(function () { return null; }).then(function (j) { return { r: r, j: j }; });
    });
  }
  function adopt(x) {
    if (x.j && x.j.comments) list = x.j.comments;
    etag = x.r.headers.get('ETag') || etag;
    render();
  }
  function errMsg(x) {
    var j = x.j || {};
    return j.error ? (j.error + (j.hint ? ' — ' + j.hint : '')) : ('HTTP ' + x.r.status);
  }
  function refresh() { return call('GET', API).then(adopt); }

  // A lost race (412) costs one reload and one retry — nothing else.
  function mutate(method, c, body, retried) {
    return call(method, API + '/' + c.id, body).then(function (x) {
      if (x.r.ok) { adopt(x); return; }
      if (x.r.status === 412 && !retried) { return refresh().then(function () { return mutate(method, c, body, true); }); }
      if (x.r.status === 401) readOnly = true;
      throw new Error(errMsg(x));
    });
  }
  function settle(p) {
    return p.catch(function (e) { say(e.message, true); }).then(function () { busy = false; render(); });
  }
  function change(c, st) {
    busy = true;
    say('');
    render();
    settle(mutate('PATCH', c, { status: st }));
  }
  function remove(c) {
    if (!window.confirm('Delete this comment?')) return;
    busy = true;
    render();
    settle(mutate('DELETE', c));
  }
  function submit() {
    var t = text.value.trim();
    if (!t || busy) return;
    if (!draft) return;
    var c = { target: draft.target, text: t, author: author, placed: draft };   // the draft this comment came from
    text.value = '';
    post(c, false);
  }
  function post(c, retried) {
    busy = true;
    say('');
    render();
    call('POST', API, c).then(function (x) {
      if (x.r.status === 201) {   // the real pin replaces ITS draft — a newer draft stays
        if (c.placed && c.placed === draft) draft = null;
        adopt(x);
        return;
      }
      if (x.r.status === 412 && !retried) { return refresh().then(function () { return post(c, true); }); }
      if (x.r.status === 429) {   // cooldown: queue it, retry after Retry-After — the text is never lost
        var wait = parseInt(x.r.headers.get('Retry-After') || '', 10);
        if (!(wait > 0)) wait = 20;
        queue.push({ c: c, due: Date.now() + wait * 1000, left: wait });
        if (c.placed && c.placed === draft) draft = null;   // it waits in the list, the page is free for the next pin
        openDock();
        say('Cooldown — one comment per ' + wait + ' s. Queued, sends automatically.');
        return;
      }
      if (x.r.status === 401) readOnly = true;
      throw new Error(errMsg(x));
    }).catch(function (e) {
      var queued = false;
      queue.forEach(function (q) { if (q.c === c) queued = true; });
      if (!queued && !text.value) text.value = c.text;   // nothing is lost: back into the composer
      say('Not sent: ' + e.message, true);
    }).then(function () { busy = false; render(); });
  }

  // ── queue ticker (1 s) + poll (15 s, ETag-conditional) ─────────────────
  function tick() {
    if (!queue.length) return;
    var now = Date.now(), due = null;
    queue.forEach(function (q) {
      q.left = Math.max(0, Math.ceil((q.due - now) / 1000));
      if (q.label) q.label.textContent = '@ ' + whereOf(q.c.target) + ' — cooldown, sends in ' + q.left + ' s';
      if (!due && q.due <= now) due = q;
    });
    if (due && !busy) {
      queue.splice(queue.indexOf(due), 1);
      post(due.c, false);
    }
  }
  function load(first) {
    call('GET', API).then(function (x) {
      if (x.r.status === 304) return;
      if (x.r.ok) { adopt(x); return; }
      if (x.r.status === 404) say('This share has expired — its comments are gone.', true);
      else throw new Error(errMsg(x));
    }).catch(function (e) {
      if (first) say('Could not load comments (offline?): ' + e.message, true);
    });
  }
  setInterval(function () { if (!document.hidden && !busy) load(false); }, POLL_MS);
  setInterval(tick, 1000);

  // ── the gestures, all with the comment key held: click = point · drag = area ──
  var under = null, down = null, draw = null, dragEnd = null;   // dragEnd: where a frame ended — its phantom click is swallowed
  var hovered = null;
  function hoverBlock(t) {   // outline the annotated block under the cursor — read-only, never enrols one
    var b = t && t.closest ? t.closest('[data-cmt]') : null;
    if (b === document.body) b = null;
    if (b === hovered) return;
    if (hovered) hovered.classList.remove('cmt-hover');
    hovered = b;
    if (hovered) hovered.classList.add('cmt-hover');
  }
  function hidePlus() { document.documentElement.classList.remove('cmt-can'); }   // back to the page's own cursor
  function cancelDrag() {   // back to a clean page: no frame, selection and cursor restored
    down = null;
    if (draw) { draw.remove(); draw = null; }
    document.body.classList.remove('cmt-drawing');
  }
  function showPlus(on) {
    if (COARSE || draw) return;
    if (!on || !under || (under.closest && under.closest(INTERACTIVE))) { hidePlus(); hoverBlock(null); return; }
    hoverBlock(under);
    document.documentElement.classList.add('cmt-can');   // the cursor itself is the marker — its tip is where the pin lands
  }
  document.addEventListener('pointermove', function (e) { under = e.target; showPlus(mod(e)); }, true);
  document.addEventListener('keydown', function (e) { if (e.key === (MAC ? 'Meta' : 'Control')) showPlus(true); });
  document.addEventListener('keyup', function (e) { if (e.key === (MAC ? 'Meta' : 'Control')) showPlus(false); });
  document.addEventListener('pointerleave', hidePlus, true);
  window.addEventListener('blur', function () { showPlus(false); });

  document.addEventListener('pointerdown', function (e) {
    var t = e.target;
    if (draft && !mod(e) && t && t.closest && !t.closest(OVERLAY) && (!text.value.trim() || text.value === draft.quote)) cancelDraft();   // a click beside an empty composer closes it
    if (COARSE || e.pointerType === 'touch' || e.button !== 0 || !mod(e)) return;   // without the key the page is just a page
    if (!t || (t.closest && t.closest(INTERACTIVE))) return;
    down = { x: e.clientX, y: e.clientY, t: Date.now() };
    lastSel = selText();   // read before this click collapses the selection
  }, true);
  document.addEventListener('pointermove', function (e) {
    if (!down) return;
    if (down && !e.buttons) {   // the button is gone but no pointerup arrived — treat this as the release
      endDrag(e);
      return;
    }
    if (!draw && Math.abs(e.clientX - down.x) + Math.abs(e.clientY - down.y) >= DRAG_MIN) {
      draw = el('div', 'cmt-draw');
      document.body.appendChild(draw);
      document.body.classList.add('cmt-drawing');
      hidePlus();
      lastSel = '';
      try { window.getSelection().removeAllRanges(); } catch (err) {}
      try { e.target.setPointerCapture && e.target.setPointerCapture(e.pointerId); } catch (err2) {}   // the release reaches us, wherever it lands
    }
    if (draw) {
      draw.style.left = Math.min(down.x, e.clientX) + 'px';
      draw.style.top = Math.min(down.y, e.clientY) + 'px';
      draw.style.width = Math.abs(e.clientX - down.x) + 'px';
      draw.style.height = Math.abs(e.clientY - down.y) + 'px';
    }
  }, true);
  function endDrag(e) {
    if (!down) return;
    var d = down, box = null;
    down = null;
    if (draw) {
      document.body.classList.remove('cmt-drawing');
      draw.remove();
      draw = null;
      var x1 = Math.min(d.x, e.clientX), y1 = Math.min(d.y, e.clientY);
      var x2 = Math.max(d.x, e.clientX), y2 = Math.max(d.y, e.clientY);
      if (x2 - x1 >= BOX_MIN && y2 - y1 >= BOX_MIN) box = { x1: x1, y1: y1, x2: x2, y2: y2 };
    }
    dragEnd = box ? { x: e.clientX, y: e.clientY, t: Date.now() } : null;   // Chrome still fires a click here; Firefox and Safari do not
    if (box) newBox(box);
  }
  document.addEventListener('pointerup', endDrag, true);
  document.addEventListener('pointercancel', cancelDrag, true);
  window.addEventListener('blur', cancelDrag);
  document.addEventListener('click', function (e) {   // a click with the comment key places (or moves) the draft pin
    // the phantom click a finished frame leaves behind (same spot, same instant) is not a comment —
    // any other click passes, whatever the browser fired after the drag
    if (dragEnd && Date.now() - dragEnd.t < 400 && Math.abs(e.clientX - dragEnd.x) < 8 && Math.abs(e.clientY - dragEnd.y) < 8) {
      dragEnd = null;
      e.stopPropagation();
      e.preventDefault();
      return;
    }
    if (COARSE || !mod(e)) return;
    var t = e.target;
    if (!t || (t.closest && t.closest(INTERACTIVE))) return;
    var x = e.clientX, y = e.clientY;
    if (!x && !y && t.getBoundingClientRect) {   // synthetic click: the centre of what was clicked
      var r = t.getBoundingClientRect();
      x = r.left + r.width / 2;
      y = r.top + r.height / 2;
    }
    newPoint(x, y);
  }, true);

  // armed placement (touch / keyboard / by choice): one gesture on a full-screen layer.
  // 'point': tap = point, drag = frame. 'frame' (WCAG 2.5.7 — no dragging needed): tap corner 1, tap corner 2.
  var adown = null;
  armed.addEventListener('pointerdown', function (e) {
    if (e.target.closest && e.target.closest('button')) return;   // Cancel is a button, not a spot
    e.preventDefault();
    if (armedMode === 'frame') {
      if (corner) { finishFrame(corner, e.clientX, e.clientY); return; }   // the second corner
      corner = { x: e.clientX, y: e.clientY };
      return;
    }
    adown = { x: e.clientX, y: e.clientY };
  });
  armed.addEventListener('pointermove', function (e) {
    if (corner) { setDraw(corner.x, corner.y, e.clientX, e.clientY); return; }   // preview follows the pointer
    if (!adown) return;
    if (!draw && Math.abs(e.clientX - adown.x) + Math.abs(e.clientY - adown.y) >= DRAG_MIN) setDraw(adown.x, adown.y, e.clientX, e.clientY);
    else if (draw) setDraw(adown.x, adown.y, e.clientX, e.clientY);
  });
  armed.addEventListener('pointerup', function (e) {
    if (corner) {   // a drag in frame mode completes at once; a plain tap waits for the second corner
      if (Math.abs(e.clientX - corner.x) >= BOX_MIN && Math.abs(e.clientY - corner.y) >= BOX_MIN) finishFrame(corner, e.clientX, e.clientY);
      return;
    }
    var d = adown;
    adown = null;
    arm(false);
    if (!d) return;
    if (draw) {
      var x1 = Math.min(d.x, e.clientX), y1 = Math.min(d.y, e.clientY);
      var x2 = Math.max(d.x, e.clientX), y2 = Math.max(d.y, e.clientY);
      if (x2 - x1 >= BOX_MIN && y2 - y1 >= BOX_MIN) { newBox({ x1: x1, y1: y1, x2: x2, y2: y2 }); return; }
    }
    newPoint(e.clientX, e.clientY);
  });

  // ── wiring ─────────────────────────────────────────────────────────────
  toggle.onclick = function () {
    if (dock.classList.contains('show')) closeDock(); else openDock();
  };
  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape') return;
    if (armed.classList.contains('show')) { arm(false); return; }
    cancelDraft();
    closeDock();
  });
  window.addEventListener('scroll', placePop, true);
  window.addEventListener('resize', placePop);
  frameBtn.onclick = function () { arm('frame'); };

  annotate();
  render();
  load(true);
  }   // start
})();
