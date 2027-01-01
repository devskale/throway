(function () {
  'use strict';
  /* 1.60.0: JS aktiv -> No-JS-Fallback-Formular ausblenden (CSS: html.js .plain) */
  document.documentElement.classList.add('js');

  /* Works under any mount point: '' at root, '/throway' behind the proxy. */
  var PREFIX = location.pathname.replace(/\/+$/, '');
  var CFG = document.querySelector('main').dataset;      /* the settings, from throway/config.py */
  var MAX_MB = +(document.querySelector('main') && document.querySelector('main').dataset.maxMb) || 5;
  /* 1.75.0: audiobooks (audio/*) may exceed the ordinary cap — the server's
     audio cap comes from the page (data-max-audio-mb); every other file keeps MAX_MB. */
  var MAX_AUDIO_MB = +(document.querySelector('main') && document.querySelector('main').dataset.maxAudioMb) || MAX_MB;
  var AUDIO_NAME = /\.(mp3|m4a|m4b|aac|ogg|oga|opus|flac|wav)$/i;
  function isAudioFile(file) { return /^audio\//i.test(file.type || '') || AUDIO_NAME.test(file.name || ''); }

  function $(id) { return document.getElementById(id); }
  /* 1.99.8: one line of options for all tabs, see index._params */
  var statusEl = $('status'), resultEl = $('result'), dirMode = $('dirMode'), ttlSel = $('ttlSel'), viewsSel = $('viewsSel'),
      pubSel = $('pubSel'), shareSel = $('shareSel'), cmtSel = $('cmtSel'), createName = $('createName'), createOpen = $('createOpen'),
      createBtn = $('create'), createText = $('createText'), paramLine = $('params');
  var viewsSet = false;                /* a private note is gone after one view unless you say otherwise */
  viewsSel.addEventListener('input', function () { viewsSet = true; });
  var cmtSet = false;                  /* on for private links, off for public ones unless you say otherwise */
  cmtSel.addEventListener('change', function () { cmtSet = true; });
  function paramsState() {
    if (!cmtSet) cmtSel.checked = !pubSel.checked;
    var at = currentTab === 'text' && createOpen.checked ? 'open' : currentTab;
    if (!viewsSet) viewsSel.value = at === 'text' && CFG.noteOnce === '1' ? '1' : '';
    [].forEach.call(paramLine.querySelectorAll('[data-for]'), function (f) { f.hidden = f.getAttribute('data-for').split(' ').indexOf(at) < 0; });
    if (at === 'files' && (dirMode.checked || shareSel.value.trim()) || at === 'open' && shareSel.value.trim()) viewsSel.closest('[data-for]').hidden = true;   /* files only */
    ttlSel.placeholder = at === 'files' && (dirMode.checked || shareSel.value.trim()) || at === 'open' && shareSel.value.trim() ? CFG.dirTtl : CFG.ttl;
    if (ever && CFG.forever === '1') { if (pubSel.checked) $('ttls').appendChild(ever); else { ever.remove(); if (/^forever$/i.test(ttlSel.value.trim())) ttlSel.value = ''; } }
    $('noteHint').textContent = createOpen.checked ? 'Anyone with the link can read and edit it. # makes a heading, - a list.'
      : 'Encrypted in your browser. Only the full link opens it.';
  }
  /* the options of the open tab as query flags */
  function params(q) {
    var use = function (el) { return !el.closest('[data-for]').hidden; }, ttl = ttlSel.value.trim();
    if (use(ttlSel) && ttl) q.ttl = ttl.toLowerCase();
    if (use(viewsSel) && viewsSel.value.trim()) q.views = viewsSel.value.trim();
    if (use(pubSel) && pubSel.checked) q.listed = 1;
    if (use(shareSel) && shareSel.value.trim()) q.share = shareSel.value.trim();
    if (use(dirMode) && dirMode.checked) q.dir = 1;
    if (use(cmtSel) && cmtSet) q.comments = cmtSel.checked ? '1' : '0';   /* text: qs() drops a plain 0 */
    return q;
  }
  createOpen.addEventListener('change', paramsState);
  dirMode.addEventListener('change', paramsState);
  shareSel.addEventListener('input', paramsState);
  /* only public uploads can stay: offer it when Public is ticked, take it back when not */
  var ever = document.createElement('option'); ever.textContent = 'forever';
  pubSel.addEventListener('change', paramsState);

  /* --- upload type tabs (segmented control) ---
     SOTA rules applied: unmistakable active state (pill + weight), instant
     switch with a stable frame, per-tab state preserved (panels only hide),
     roving-focus keyboard nav, active tab reflected in the URL hash. */
  var tabBtns = [].slice.call(document.querySelectorAll('.tabs [role=tab]'));
  var currentTab = 'files';
  function selectTab(name, focus) {
    currentTab = name;
    tabBtns.forEach(function (t) {
      var on = t.dataset.mode === name;
      t.setAttribute('aria-selected', on ? 'true' : 'false');
      t.tabIndex = on ? 0 : -1;
      var p = document.getElementById(t.getAttribute('aria-controls'));
      if (p) p.hidden = !on;
      if (on && focus) t.focus();
    });
    paramsState();
    try { history.replaceState(null, '', '#' + name); } catch (e) { /* noop */ }
  }
  tabBtns.forEach(function (t) {
    t.addEventListener('click', function () { selectTab(t.dataset.mode); });
    t.addEventListener('keydown', function (e) {
      var i = tabBtns.indexOf(t), n = tabBtns.length, j = null;
      if (e.key === 'ArrowRight' || e.key === 'ArrowDown') j = (i + 1) % n;
      if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') j = (i - 1 + n) % n;
      if (e.key === 'Home') j = 0;
      if (e.key === 'End') j = n - 1;
      if (j !== null) { e.preventDefault(); selectTab(tabBtns[j].dataset.mode, true); }
    });
  });
  selectTab(/^#(files|text|link|gallery)$/.test(location.hash) ? location.hash.slice(1) : 'files');

  /* --- link tab (1.99.2): one address = a short link or a copy, several =
     a list page or a folder with the copies --- */
  var linkUrls = $('linkUrls'), linkName = $('linkName'), linkGo = $('linkGo'), linkHint = $('linkHint');
  var MAX_LINKS = +CFG.links, MAX_COPIES = +CFG.copies;
  function linkCopy() { return document.querySelector('[name=linkMode]:checked').value === 'copy'; }
  /* "Title | address", an address, or several in one line; example.com works, too */
  function parseLinks(text) {
    var out = { links: [], bad: '' };
    function address(s) {
      if (!/^https?:\/\//i.test(s)) {
        if (!/^[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}(:\d+)?([\/?#]|$)/i.test(s)) return null;
        s = 'https://' + s;
      }
      try { return new URL(s).hostname ? new URL(s).href : null; } catch (e) { return null; }
    }
    text.split(/\r?\n/).forEach(function (line) {
      line = line.trim();
      if (!line) return;
      var at = line.lastIndexOf('|'), title = '', words = [line];
      if (at > 0 && address(line.slice(at + 1).trim())) { title = line.slice(0, at).trim(); words = [line.slice(at + 1).trim()]; }
      else words = line.split(/\s+/);
      words.forEach(function (w) {
        var u = address(w);
        if (u) out.links.push({ url: u, title: title });
        else out.bad = out.bad || line;
      });
    });
    return out;
  }
  function linkState() {
    var many = parseLinks(linkUrls.value).links.length > 1, copy = linkCopy();
    linkName.hidden = copy && many;
    linkName.placeholder = copy ? 'File name, optional' : 'Title, optional';
    linkName.setAttribute('aria-label', linkName.placeholder);
    linkHint.textContent = copy
      ? (many ? 'A folder with a copy of each address' : 'A copy of this page or file') + ', without what it links to. Up to ' + MAX_MB + ' MB each.'
      : many ? 'One page with up to ' + MAX_LINKS + ' links. Anyone with the link can edit it.' : 'Shows where it leads before it opens. More lines make a list.';
  }
  linkUrls.addEventListener('input', linkState);
  [].forEach.call(document.querySelectorAll('[name=linkMode]'), function (r) { r.addEventListener('change', linkState); });
  linkState();
  function postJson(path, body) {
    return fetch(PREFIX + path, { method: 'POST', body: body, headers: { 'Accept': 'application/json' } })
      .then(function (r) { return r.json().catch(function () { return { error: 'HTTP ' + r.status }; }); })
      .then(function (d) { if (!d || d.error || !d.url) throw new Error((d && d.error) || 'failed'); return d; });
  }
  function listText(links, title) {
    var plain = function (s) { return s.replace(/[\[\]`*_<>\\]/g, ' ').replace(/\s+/g, ' ').trim(); };
    return '# ' + (plain(title) || 'Links') + '\n\n' + links.map(function (l) {
      var u = l.url.replace(/\(/g, '%28').replace(/\)/g, '%29'), t = plain(l.title);
      return '- ' + (t ? '[' + t + '](' + u + ')' : u);
    }).join('\n') + '\n';
  }
  function copyAll(links) {
    var dir, last, failed = [];
    var q = params({ dir: 1 });
    delete q.views;                                  /* a folder has no view limit */
    return postJson('/' + qs(q)).then(function (d) {
      dir = d.id;
      return links.reduce(function (p, l, i) {          /* one after the other, easy on both sides */
        return p.then(function () {
          setStatus('Saving ' + (i + 1) + ' of ' + links.length + '\u2026');
          return postJson('/d/' + dir + qs({ url: l.url })).then(function (r) { last = r; }, function (e) { failed.push(l.url + ' (' + e.message + ')'); });
        });
      }, Promise.resolve());
    }).then(function () {
      if (last) return { d: last, note: failed.length ? 'Not saved: ' + failed.join(', ') : '' };
      return fetch(PREFIX + '/d/' + dir, { method: 'DELETE' }).catch(function () {}).then(function () { throw new Error(failed[0]); });
    });
  }
  linkGo.addEventListener('click', function () {
    var p = parseLinks(linkUrls.value), links = p.links, copy = linkCopy(), name = linkName.value.trim();
    if (p.bad) { setStatus('Not a web address: ' + p.bad.slice(0, 80), true); return; }
    if (!links.length) { setStatus('Enter a web address', true); linkUrls.focus(); return; }
    var max = copy ? MAX_COPIES : MAX_LINKS;
    if (links.length > max) { setStatus('At most ' + max + ' addresses at once, these are ' + links.length, true); return; }
    resultEl.style.display = 'none';
    setStatus(copy ? 'Saving\u2026' : 'Creating\u2026');
    linkGo.disabled = true;
    var one = { url: links[0].url, name: name || (copy ? '' : links[0].title) };
    if (!copy) one.link = 1;
    (links.length === 1 ? postJson('/' + qs(params(one))).then(function (d) { if (!copy) d.link = links[0].url; return { d: d }; })
      : copy ? copyAll(links)
      : postJson('/' + qs(params({ name: (name.replace(/[\\\/?%*:|"<>&]+/g, ' ').replace(/\s+/g, ' ').trim() || 'links') + '.md' })), listText(links, name)).then(function (d) { d.links = links.length; return { d: d }; }))
      .then(function (r) {
        showResult(r.d); setStatus(r.note || '', !!r.note);
        linkUrls.value = ''; linkName.value = ''; linkState();
      }, function (e) { setStatus('Error: ' + e.message, true); })
      .then(function () { linkGo.disabled = false; });
  });

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function setStatus(msg, isErr) {
    statusEl.textContent = msg || '';
    statusEl.className = isErr ? 'err' : '';
  }
  function asObj(r) {
    if (r && typeof r === 'object') return r;
    try { return JSON.parse(r); } catch (e) { return { error: String(r) }; }
  }

  /* --- result box --- */
  function row(label, html) {
    return '<div class=row><span class=lbl>' + esc(label) + '</span>' + html + '</div>';
  }
  function filesBlock(files) {
    return '<div class=files>' + files.map(function (f) {
      return '<div><a href="' + esc(f.url) + '" target=_blank>' + esc(f.name) + '</a> ' + fmtSize(f.size) + '</div>';
    }).join('') + '</div>';
  }
  function fmtSize(n) {
    return n < 1000 ? n + ' B' : n < 1e6 ? Math.round(n / 1000) + ' kB' : (n / 1e6).toFixed(1) + ' MB';
  }
  function fmtWhen(iso) {
    if (!iso) return 'retained \u221e';
    try { return new Date(iso).toLocaleString([], { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }); } catch (e) { return iso; }
  }
  function copyBtns(root) {
    /* 1.60.0: Feedback wie in der Galerie ("copied") — vorher stumm. */
    [].forEach.call(root.querySelectorAll('[data-copy]'), function (b) {
      b.addEventListener('click', function () {
        var inp = this.previousElementSibling;
        var done = function () { b.textContent = 'Copied'; setTimeout(function () { b.textContent = 'Copy'; }, 1500); };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(inp.value).then(done, function () { inp.select(); done(); });
        } else { inp.select(); done(); }
      });
    });
  }
  /* 1.99.7: an icon (theme.icon) with its name on hover and for screen readers */
  var ICONS = JSON.parse(document.getElementById('icons').textContent);
  function ic(name, text) { return ' title="' + text + '" aria-label="' + text + '">' + ICONS[name]; }
  /* the finished link: Copy link copies it (theme.SHARE_JS), Open shows it */
  function linkBox(url) {
    return '<div class=ready><div class=urlbox><input readonly aria-label="Link" value="' + esc(url) + '"></div>'
      + '<button type=button class="btn share" data-share="' + esc(url) + '"' + ic('link', 'Copy link') + '<span>Copy</span></button><a class="btn small" href="' + esc(url) + '" target=_blank' + ic('open', 'Open') + '</a></div>';
  }
  /* 1.91.0: the options stay changeable after the upload. Most keep the link;
     a folder or a new link name moves the object, and the old link ends. */
  var optsOpen = false;
  function optionsHtml(d) {
    var ever = d.persistence && d.persistence.retention === 'forever';
    if (!d.expires_at && !ever) return '';        /* retained: needs the token */
    var off = d.views_left ? ' disabled' : '';
    var box = function (key, text, title, on) {
      return '<label class=mode title="' + title + '"><input type=checkbox data-opt=' + key + ((on === undefined ? d[key] : on) ? ' checked' : '') + '>' + text + '</label>';
    };
    return '<div class="optline opts"' + (optsOpen ? '' : ' hidden') + '>'
      + '<label class=field title="Counted from now: 15m, 4h, 3d">Keep <input class=ttl data-opt=ttl list=ttls maxlength=7 placeholder="' + (ever ? 'forever' : esc(leftShort(d.expires_at))) + '" autocomplete=off autocapitalize=off></label>'
      + (d.dir || d.bundle ? '' : '<label class=field title="Deleted after this many more views. Empty: no limit">Views <input class="ttl num" data-opt=views inputmode=numeric maxlength=' + $('viewsSel').maxLength + ' placeholder="\u221e" value="' + (d.views_left || '') + '" autocomplete=off></label>')
      + (d.secret ? '' : box('listed', 'Public', 'Anyone can find it under Public uploads')
      + (d.link || d.comments_enabled === undefined ? '' : box('comments', 'Comments', 'Anyone with the link can comment', d.comments_enabled))
      + '<label class=field title="The old link stops working">Custom link <input data-opt=move maxlength=32 autocapitalize=off placeholder="my-files" value="' + esc(d.dir && d.name || '') + '"' + off + '></label>'
      + '<button type=button data-opt=go' + off + '>Change link</button>'
      + (d.dir ? '' : '<button type=button data-opt=folder title="You can add files later. The link changes."' + off + '>Make folder</button>'))
      + '</div>';
  }
  function leftShort(iso) {
    var m = Math.max(1, Math.round((new Date(iso) - Date.now()) / 6e4));
    return m < 120 ? m + 'm' : m < 2880 ? Math.round(m / 60) + 'h' : Math.round(m / 1440) + 'd';
  }
  /* 1.99.6: "in 4 hours" in the line below the link, the exact time is in the options */
  function endsIn(iso) {
    var m = Math.round((new Date(iso) - Date.now()) / 6e4);
    if (m < 60) return 'expires in ' + Math.max(m, 1) + (m > 1 ? ' minutes' : ' minute');
    var h = Math.round((new Date(iso) - Date.now()) / 36e5), n = h < 48 ? Math.max(h, 1) : Math.round(h / 24);
    return 'expires in ' + n + (h < 48 ? ' hour' : ' day') + (n === 1 ? '' : 's');
  }
  function bindOptions(d) {
    var box = resultEl.querySelector('.opts');
    if (!box) return;
    var el = function (k) { return box.querySelector('[data-opt=' + k + ']'); };
    function send(q, key) {
      var moved = 'move' in q;
      [].forEach.call(box.querySelectorAll('input,select,button'), function (c) { c.disabled = true; });
      setStatus('Saving\u2026');
      fetch(PREFIX + (d.dir ? '/d/' : '/') + encodeURIComponent(d.id) + '?' + key + '=' + encodeURIComponent(q[key]),
            { method: 'POST', headers: { 'Accept': 'application/json' } })
        .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
        .then(function (x) {
          if (!x.ok) throw x.j.error || 'could not save';
          if (!moved) {                           /* absent flags mean "off" */
            if (key !== 'comments') { d.once = d.listed = false; d.views_left = 0; }
            var hash = d.secret ? d.url.slice(d.url.indexOf('#')) : '';     /* the key stays in the link */
            for (var k in x.j) d[k] = x.j[k];
            d.url += hash;
          }
          return moved ? x.j : d;
        })
        .then(function (next) {
          if (d.link && !next.dir) next.link = d.link;
          showResult(next);
          setStatus(moved ? 'Saved. This is the new link, the old one no longer works.' : 'Saved.');
        })
        .catch(function (e) { 
          showResult(d);
          if (moved && q.move !== 1) resultEl.querySelector('[data-opt=move]').value = q.move;   /* keep what was typed */
          setStatus('Error: ' + (e.message || e), true);
        })
        .then(function () {
          var f = resultEl.querySelector('[data-opt=' + key + ']');
          if (f && !f.disabled) f.focus({ preventScroll: true });
        });
    }
    if (el('comments')) el('comments').addEventListener('change', function () { send({ comments: this.checked ? 1 : 0 }, 'comments'); });
    if (el('listed')) el('listed').addEventListener('change', function () { send({ listed: this.checked ? 1 : 0 }, 'listed'); });
    if (el('views')) el('views').addEventListener('change', function () { send({ views: this.value.trim() || 0 }, 'views'); });
    el('ttl').addEventListener('change', function () { if (this.value.trim()) send({ ttl: this.value.trim() }, 'ttl'); });
    if (!el('move')) return;
    var rename = function () {
      var v = el('move').value.trim();
      if (!v || v === d.name && d.dir) { setStatus('Enter the new end of the link, for example my-files', true); return; }
      if (v === '1') { setStatus('Error: name must be 5-32 chars', true); return; }
      send({ move: v }, 'move');
    };
    el('go').addEventListener('click', rename);
    el('move').addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); rename(); } });
    if (el('folder')) el('folder').addEventListener('click', function () { send({ move: 1 }, 'move'); });
  }
  function showResult(d) {
    var ends = (d.views_left ? d.views_left + (d.views_left === 1 ? ' view' : ' views') + ' \u00b7 ' : '') + (d.expires_at ? endsIn(d.expires_at) : 'no end date');
    var html = '<h3 class=vh>Your link is ready</h3>' +
      linkBox(d.url), facts, more = '';
    if (d.dir || d.bundle) {
      facts = (d.dir ? 'Folder' : 'Bundle') + ' \u00b7 ' + d.files.length + ' file' + (d.files.length === 1 ? '' : 's') + ' \u00b7 ' + ends;
      more = filesBlock(d.files);
    } else {
      facts = d.link ? 'Goes to ' + esc(d.link.replace(/^https?:\/\/|\/$/g, '')) + ' \u00b7 ' + ends
        : d.links ? 'List of ' + d.links + ' links \u00b7 ' + ends
        : d.secret ? 'Private note \u00b7 ' + ends
        : esc(d.name) + ' \u00b7 ' + fmtSize(d.size) + ' \u00b7 ' + ends;
      /* 1.75.0: Hoerbuch/Clip direkt anhoeren — der naechste Klick ist Play */
      if (/^audio\//.test(d.content_type)) {
        more = '<audio controls preload=none src="' + esc(d.url) + '" style="width:100%;margin:.4rem 0"></audio>';
      } else if (/^video\//.test(d.content_type)) {
        more = '<video controls preload=none src="' + esc(d.url) + '" style="width:100%;max-height:320px;margin:.4rem 0"></video>';
      }
    }
    var acts = '';
    if (!d.dir && !d.bundle && d.editable && !d.link) acts += '<a href="' + esc(d.url) + '?edit=1" target=_blank' + ic('edit', 'Edit') + '</a>';
    /* 1.63.0: QR der URL — Desktop-Nutzer scannen sich den Link aufs Handy.
       Kommt aus dem qrcodejs-CDN (progressive enhancement: fehlt das Skript,
       gibt es einfach keinen QR). Seit 1.99.6 auf Klick. */
    var qr = (window.QRCode && !d.bundle) ? '<div class=qr id=qr title="scan to open on your phone" hidden></div>' : '';
    var opts = optionsHtml(d);
    if (opts) acts += '<button type=button data-show=".opts" aria-expanded=' + optsOpen + ic('options', 'Options') + '</button>';
    if (qr) acts += '<button type=button data-show=".qr" aria-expanded=false' + ic('qr', 'QR code') + '</button>';
    acts += '<button type=button data-del' + ic('delete', 'Delete') + '</button>';
    html += '<div class=under><p class=facts>' + facts + '</p><div class=acts>' + acts + '</div></div>' + more + opts + qr;
    resultEl.innerHTML = html;
    resultEl.style.display = 'block';
    var qrel = document.getElementById('qr');
    if (qrel && window.QRCode) {
      try { new QRCode(qrel, { text: d.url, width: 148, height: 148, correctLevel: QRCode.CorrectLevel.M }); }
      catch (e) { qrel.remove(); }
    }
    [].forEach.call(resultEl.querySelectorAll('[data-show]'), function (b) {
      b.addEventListener('click', function () {
        var box = resultEl.querySelector(b.getAttribute('data-show')), on = b.getAttribute('aria-expanded') !== 'true';
        b.setAttribute('aria-expanded', on);
        box.hidden = !on; if (box.classList.contains('opts')) optsOpen = on;
      });
    });
    copyBtns(resultEl);
    bindOptions(d);
    var del = resultEl.querySelector('[data-del]');
    if (del) del.addEventListener('click', function () {
      if (!confirm('Delete this ' + (d.dir ? 'folder and all its files' : d.bundle ? 'bundle' : 'file') + '?')) return;
      fetch(d.url, { method: 'DELETE', headers: { 'Accept': 'application/json' } })
        .then(function (r) { return r.ok ? null : r.json().catch(function () { return {}; }); })
        .then(function (j) {
          if (j) setStatus('Error: ' + (j.error || 'delete failed') + (j.hint ? ' — ' + j.hint : ''), true);
          else { resultEl.style.display = 'none'; setStatus('Deleted.'); }
        })
        .catch(function (e) { setStatus('Error: ' + e, true); });
    });
  }

  /* --- dropzone --- */
  Dropzone.autoDiscover = false;
  var dz = new Dropzone('#drop', {
    url: PREFIX + '/',
    autoProcessQueue: false,
    uploadMultiple: true,      /* one POST for the whole queue -> file | bundle | dir */
    parallelUploads: 100,
    paramName: 'f',
    maxFilesize: MAX_AUDIO_MB,   /* 1.75.0: the largest cap; accept() keeps non-audio at MAX_MB */
    accept: function (file, done) {
      if (file.size > MAX_MB * 1024 * 1024 && !isAudioFile(file)) {
        return done('Too big: ' + fmtSize(file.size) + '. Up to ' + MAX_MB + ' MB per file.');
      }
      done();
    },
    createImageThumbnails: false,
    clickable: true,
    previewTemplate: [
      '<div class="dz-preview dz-file-preview">',
      '  <span class="dz-filename" data-dz-name></span>',
      '  <span class="dz-size" data-dz-size></span>',
      '  <span class="dz-progress"><i data-dz-uploadprogress></i></span>',
      '  <span class="dz-error-msg" data-dz-errormessage></span>',
      '  <a class="dz-remove" href="javascript:undefined" data-dz-remove>remove</a>',
      '</div>'
    ].join('')
  });

  function qs(obj) {
    var p = [];
    for (var k in obj) if (obj[k]) p.push(encodeURIComponent(k) + '=' + encodeURIComponent(obj[k]));
    return p.length ? '?' + p.join('&') : '';
  }

  /* 1.90.0: choosing files is the upload, there is no second button. Files of
     one drop arrive one by one (folders even later), so wait for the last one:
     one drop = one link. */
  var flushTimer = null, uploading = false;
  function rejected() { return dz.files.filter(function (f) { return !f.accepted && f.status === Dropzone.ERROR; }); }
  function scheduleUpload() { clearTimeout(flushTimer); flushTimer = setTimeout(upload, 250); }
  function upload() {
    flushTimer = null;
    if (uploading || !dz.getQueuedFiles().length) return;
    var bad = rejected();
    if (bad.length) {                       /* never leave a file out silently */
      setStatus('Not uploaded: ' + bad[0].name + ' is too large. Remove it to upload the rest.', true);
      return;
    }
    var q = {};
    params(q);
    dz.options.url = PREFIX + '/' + qs(q);
    resultEl.style.display = 'none';
    dz.processQueue();
  }
  function failed(msg) {
    setStatus('Error: ' + msg, true);
    var again = dz.files.filter(function (f) { return f.accepted && f.status === Dropzone.ERROR; });
    if (!again.length) return;
    var b = document.createElement('button');
    b.type = 'button'; b.className = 'btn retry'; b.textContent = 'Try again';
    b.addEventListener('click', function () {
      again.forEach(function (f) {
        if (dz.files.indexOf(f) < 0) return;
        f.status = Dropzone.QUEUED;
        f.previewElement.classList.remove('dz-error', 'dz-complete');
      });
      setStatus(''); upload();
    });
    statusEl.appendChild(b);
  }
  dz.on('addedfile', function (file) {
    if (!flushTimer && !uploading) {        /* a new drop replaces what failed before */
      dz.files.filter(function (f) { return f !== file && f.status === Dropzone.ERROR; })
        .forEach(function (f) { dz.removeFile(f); });
      setStatus('');
    }
    scheduleUpload();
  });
  dz.on('removedfile', function () {
    if (!uploading && dz.getQueuedFiles().length) { setStatus(''); scheduleUpload(); }
  });
  $('drop').addEventListener('keydown', function (e) {
    if (e.target === this && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); dz.hiddenFileInput.click(); }
  });

  /* 1.99.7: a note is encrypted here; the key goes behind the # of the link and nowhere else */
  /* 1.99.8: the form can be set from the address: ?tab=note&ttl=15m&views=1&edit=1&public=1&name=x */
  (function () {
    var p = new URLSearchParams(location.search), tab = { files: 'tab-files', note: 'tab-text', link: 'tab-link', photos: 'tab-gallery' }[p.get('tab')];
    var on = function (k) { return p.get(k) === '1'; };
    if (p.get('ttl')) ttlSel.value = p.get('ttl').slice(0, 6);
    if (p.has('views') || p.has('once')) { viewsSel.value = p.has('views') ? p.get('views').slice(0, viewsSel.maxLength) : on('once') ? '1' : ''; viewsSet = true; }
    pubSel.checked = on('public'); dirMode.checked = on('folder');
    createOpen.checked = on('edit');
    if (p.has('comments')) { cmtSel.checked = on('comments'); cmtSet = true; }
    if (p.get('name')) shareSel.value = p.get('name').slice(0, 32);
    paramsState();
    if (tab) $(tab).click();
  })();
  function b64(a) { return btoa(String.fromCharCode.apply(null, a)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, ''); }
  function createSecret(text) {
    if (!(window.crypto && crypto.subtle)) { setStatus('This browser cannot encrypt. Tick "Anyone can edit" for an open note.', true); return; }
    var key = crypto.getRandomValues(new Uint8Array(16)), iv = crypto.getRandomValues(new Uint8Array(12)), q = params({ secret: 1 });
    resultEl.style.display = 'none'; setStatus('Creating…'); createBtn.disabled = true;
    crypto.subtle.importKey('raw', key, 'AES-GCM', false, ['encrypt'])
      .then(function (k) { return crypto.subtle.encrypt({ name: 'AES-GCM', iv: iv }, k, new TextEncoder().encode(text)); })
      .then(function (c) { return fetch(PREFIX + '/' + qs(q), { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: new Blob([iv, c]) }); })
      .then(function (r) { return r.json().catch(function () { return { error: 'HTTP ' + r.status }; }); })
      .then(function (d) {
        createBtn.disabled = false;
        if (!d.url || !d.secret) { setStatus('Error: ' + (d.error || 'create failed'), true); return; }
        d.url += '#' + b64(key); setStatus(''); showResult(d); createText.value = '';
      })
      .catch(function (e) { createBtn.disabled = false; setStatus('Error: ' + e, true); });
  }

  createBtn.addEventListener('click', function () {
    var text = createText.value;
    if (!text.trim()) { setStatus('Write something first', true); return; }
    if (!createOpen.checked) { createSecret(text); return; }
    var q = {};
    /* 1.99.5: a note is a page with Edit; only a name with an ending makes it something else */
    q.name = createName.value.trim() || 'note';
    if (!/\.[a-z0-9]{1,8}$/i.test(q.name)) q.name += '.md';
    params(q);
    resultEl.style.display = 'none';
    setStatus('Creating…');
    createBtn.disabled = true;
    fetch(PREFIX + '/' + qs(q), { method: 'POST', body: text })
      .then(function (r) { return r.json().catch(function () { return { error: 'HTTP ' + r.status }; }); })
      .then(function (d) {
        createBtn.disabled = false;
        if (d && d.url) { setStatus(''); showResult(d); createText.value = ''; createName.value = ''; }
        else setStatus('Error: ' + ((d && d.error) || 'create failed'), true);
      })
      .catch(function (e) { createBtn.disabled = false; setStatus('Error: ' + e, true); });
  });

  /* --- gallery tab: create-or-get + client-side downscale + per-file rows --- */
  var galName = $('galName'), galListed = pubSel, galFile = $('galFile'),
      galDrop = $('galDrop'), galRows = $('galRows'), galResult = $('galResult');
  var gal = { gid: null, queue: [], busy: false };

  galDrop.addEventListener('click', function () { galFile.click(); });
  ['dragover', 'dragenter'].forEach(function (ev) {
    galDrop.addEventListener(ev, function (e) { e.preventDefault(); galDrop.classList.add('hover'); });
  });
  ['dragleave', 'drop'].forEach(function (ev) {
    galDrop.addEventListener(ev, function (e) { e.preventDefault(); galDrop.classList.remove('hover'); });
  });
  galDrop.addEventListener('drop', function (e) {
    e.preventDefault(); galDrop.classList.remove('hover');
    var fl = e.dataTransfer.files, n = 0;
    for (var i = 0; i < fl.length; i++) {
      if (fl[i].type && fl[i].type.indexOf('image/') !== 0) continue;
      gal.queue.push(fl[i]); galRow(fl[i].name, 'queued'); n++;
    }
    if (n) { pumpGallery(); return; }
    var u = (e.dataTransfer.getData('text/uri-list') || e.dataTransfer.getData('text/plain') || '').trim();
    if (/^https?:\/\//i.test(u)) {
      var r0 = galRow(u.slice(0, 60), 'loading from url\u2026');
      if (!gal.gid) {
        /* gallery not created yet: create empty first, then import */
        var q0 = 'create=1';
        if (galName.value.trim()) q0 += '&name=' + encodeURIComponent(galName.value.trim());
        if (galListed.checked) q0 += '&listed=1';
        fetch(PREFIX + '/pics?' + q0, { method: 'POST', headers: { 'Accept': 'application/json' } })
          .then(function (r) { return r.json(); })
          .then(function (d) {
            if (d && d.id && d.token) { gal.gid = d.id; showGalCreated(d); importUrl(r0, u); }
            else { galSt(r0, 'error: could not create gallery', 'err'); }
          });
      } else importUrl(r0, u);
    }
  });
  function importUrl(row, u) {
    fetch(PREFIX + '/pics/g/' + gal.gid + '?url=' + encodeURIComponent(u),
          { method: 'POST', headers: { 'Accept': 'application/json' } })
      .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
      .then(function (x) {
        if (x.ok && x.d.id) galSt(row, 'done \u2713', 'ok');
        else galSt(row, 'error: ' + ((x.d && x.d.error) || 'unknown'), 'err');
      })
      .catch(function (e) { galSt(row, 'error: ' + e, 'err'); });
  }
  galFile.addEventListener('change', function () { queueImages(this.files); this.value = ''; });

  /* Create an empty gallery now — no images needed yet (name reserves the
     key create-or-get; admin link is shown exactly once). */
  $('galCreate').addEventListener('click', function () {
    var q = 'create=1';
    if (galName.value.trim()) q += '&name=' + encodeURIComponent(galName.value.trim());
    if (galListed.checked) q += '&listed=1';
    this.disabled = true;
    var btn = this;
    fetch(PREFIX + '/pics?' + q, { method: 'POST', headers: { 'Accept': 'application/json' } })
      .then(function (r) { return r.json().catch(function () { return {}; }); })
      .then(function (d) {
        btn.disabled = false;
        if (d && d.id && d.token) {                 /* freshly created */
          gal.gid = d.id;
          showGalCreated(d);
        } else if (d && d.id && d.existed) {        /* create-or-get hit */
          galResult.style.display = 'block';
          galResult.innerHTML = '<h3>Gallery exists</h3>'
            + row('Gallery', linkBox(d.url))
            + '<div class=hint>This name is taken — the admin link was shown only at creation.</div>';
          [].forEach.call(galResult.querySelectorAll('[data-copy]'), function (b) {
            b.addEventListener('click', function () {
              navigator.clipboard.writeText(this.previousElementSibling.value);
              this.textContent = 'Copied';
            });
          });
        } else {
          setStatus('Error: ' + ((d && d.error) || 'create failed'), true);
        }
      })
      .catch(function (e) { btn.disabled = false; setStatus('Error: ' + e, true); });
  });

  function galRow(name, st, cls) {
    var d = document.createElement('div');
    d.className = 'grow';
    d.innerHTML = '<span class=n>' + esc(name) + '</span><span class="st ' + (cls || '') + '">' + esc(st) + '</span>';
    galRows.appendChild(d);
    return d;
  }
  function galSt(row, st, cls) {
    var s = row.querySelector('.st');
    s.textContent = st;
    s.className = 'st ' + (cls || '');
  }
  function galRetry(row, f) {
    var b = document.createElement('button');
    b.type = 'button'; b.textContent = 'Try again';
    b.addEventListener('click', function () {
      b.remove();
      gal.queue.push(f);
      if (!gal.busy) pumpGallery();
    });
    row.appendChild(b);
  }

  function queueImages(list) {
    var added = 0;
    for (var i = 0; i < list.length; i++) {
      var f = list[i];
      if (f.type && f.type.indexOf('image/') !== 0) {
        galRow(f.name, 'skipped — not an image', 'err');
        continue;
      }
      gal.queue.push(f);
      galRow(f.name, 'queued');
      added++;
    }
    if (added) pumpGallery();
  }

  /* Downscale in the browser BEFORE upload (saves phone-photo bandwidth
     ~10-20x). EXIF orientation kept via createImageBitmap with an <img>
     fallback. GIFs pass through untouched (animation survives). */
  function shrink(f) {
    return new Promise(function (res) {
      if (!f.type || f.type === 'image/gif' || f.type.indexOf('image/') !== 0) return res(f);
      var done = function (bmp) {
        try {
          var M = 2048, TARGET = 1048576;   /* HQ: 2048px, q0.90, cap ~1MB */
          var w = bmp.width, h = bmp.height;
          if (Math.max(w, h) <= M && f.size <= TARGET) return res(f);
          var s = Math.min(1, M / Math.max(w, h));
          w = Math.round(w * s); h = Math.round(h * s);
          var c = document.createElement('canvas');
          c.width = w; c.height = h;
          c.getContext('2d').drawImage(bmp, 0, 0, w, h);
          var q = 0.90;
          var finish = function (b) {
            if (!b) return res(f);
            var out = new File([b], f.name.replace(/\.[^.]+$/, '') + '.webp',
                               { type: b.type || 'image/webp', lastModified: Date.now() });
            res(out.size < f.size ? out : f);
          };
          var attempt = function (b) {
            if (b && b.size <= TARGET) return finish(b);
            if (q <= 0.70) return finish(b);
            q -= 0.05;
            c.toBlob(attempt, 'image/webp', q);
          };
          c.toBlob(attempt, 'image/webp', q);
        } catch (e) { res(f); }
      };
      if (window.createImageBitmap) {
        createImageBitmap(f, { imageOrientation: 'from-image' }).then(done,
          function () {
            var img = new Image();
            var url = URL.createObjectURL(f);
            img.onload = function () { URL.revokeObjectURL(url); done(img); };
            img.onerror = function () { URL.revokeObjectURL(url); res(f); };
            img.src = url;
          });
      } else {
        var img = new Image();
        var url = URL.createObjectURL(f);
        img.onload = function () { URL.revokeObjectURL(url); done(img); };
        img.onerror = function () { URL.revokeObjectURL(url); res(f); };
        img.src = url;
      }
    });
  }

  function showGalCreated(d) {
    galResult.style.display = 'block';
    galResult.innerHTML = '<h3>Gallery created \u2713</h3>'
      + row('Gallery', linkBox(d.url))
      + row('Admin link', '<div class=urlbox><input readonly value="' + esc(d.admin_url) + '"><button class=btn data-copy>Copy</button></div>')
      + '<div class=hint>Copy the admin link now — it is shown only once (hide / delete / reorder live there).</div>';
    [].forEach.call(galResult.querySelectorAll('[data-copy]'), function (b) {
      b.addEventListener('click', function () {
        navigator.clipboard.writeText(this.previousElementSibling.value);
        this.textContent = 'Copied';
      });
    });
  }

  function pumpGallery() {
    if (gal.busy) return;
    gal.busy = true;
    var dups = 0;
    (async function () {
      while (gal.queue.length) {
        var f = gal.queue.shift();
        var r0 = galRow(f.name, 'resizing…');
        try {
          var out = await shrink(f);
          if (!gal.gid) {
            galSt(r0, 'creating gallery…');
            var q = 'create=1';
            if (galName.value.trim()) q += '&name=' + encodeURIComponent(galName.value.trim());
            if (galListed.checked) q += '&listed=1';
            var r = await fetch(PREFIX + '/pics?' + q, { method: 'POST', headers: { 'Accept': 'application/json' } });
            var d = await r.json().catch(function () { return {}; });
            if (!d.id) throw new Error(d.error || 'create failed');
            gal.gid = d.id;
            showGalCreated(d);
          }
          galSt(r0, 'uploading…');
          var ok = false;
          for (var a = 0; a < 3; a++) {
            var r2 = await fetch(PREFIX + '/pics/g/' + gal.gid + '?name=' + encodeURIComponent(out.name),
                                 { method: 'POST', body: out });
            if (r2.ok) {
              var dj = await r2.json().catch(function () { return {}; });
              if (dj.duplicate) { dups++; galSt(r0, 'duplicate \u2014 skipped', ''); }
              ok = true; break;
            }
            if (r2.status === 429) { galSt(r0, 'rate-limited, waiting…'); await sleep(61000); continue; }
            await sleep(1500);
          }
          if (ok && !dups) galSt(r0, 'done ✓', 'ok');
          else { galSt(r0, 'failed', 'err'); galRetry(r0, f); }
        } catch (e) {
          galSt(r0, 'failed — ' + (e && e.message ? e.message : 'error'), 'err');
          galRetry(r0, f);
        }
      }
      gal.busy = false;
    })();
  }

  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }

  dz.on('sendingmultiple', function () {
    uploading = true;
    setStatus('Uploading\u2026');
  });
  dz.on('successmultiple', function (files, resp) {
    uploading = false;
    var d = asObj(resp);
    files.forEach(function (f) { dz.removeFile(f); });
    if (d && d.url) { setStatus(''); showResult(d); resultEl.scrollIntoView({ block: 'nearest', behavior: 'smooth' }); }
    else { setStatus('Error: ' + ((d && d.error) || 'upload failed'), true); }
    if (dz.getQueuedFiles().length) scheduleUpload();   /* added meanwhile */
  });
  dz.on('errormultiple', function (files, resp) {
    if (!files[0].accepted) return;         /* refused before sending: 'error' says so */
    uploading = false;
    var d = asObj(resp);
    failed((d && d.error) || 'upload failed');
  });
  dz.on('error', function (file, msg) {
    if (!file.accepted) setStatus('Error: ' + file.name + ': ' + msg, true);
  });

  /* --- paste-to-upload (Ctrl+V) --- */
  /* Listens on the whole page. Images go to the gallery queue when the
     gallery tab is active, otherwise into the files dropzone. Pastes
     inside inputs/textareas are never hijacked. */
  function handlePaste(e) {
    var items = (e.clipboardData || window.clipboardData);
    if (!items || !items.items) return;
    var t = e.target;
    var inField = t && (t.tagName === 'INPUT' || t.tagName === 'TEXTAREA');
    var added = 0;
    for (var i = 0; i < items.items.length; i++) {
      var it = items.items[i];
      if (it.kind !== 'file') continue;
      var f = it.getAsFile();
      if (!f) continue;
      if (f.type && f.type.indexOf('image/') !== 0) continue;  /* only images */
      var base = (f.name || 'pasted').replace(/\.[^.]+$/, '');
      var ext = (f.type || 'image/png').split('/')[1] || 'png';
      var name = base + '-' + Date.now() + '.' + ext;
      if (currentTab === 'gallery') {
        gal.queue.push(f);
        galRow(name, 'queued');
        added++;
        continue;
      }
      if (inField) continue;   /* never steal pastes inside form fields */
      var blob = new Blob([f], { type: f.type });
      blob.name = name;
      blob.lastModified = Date.now();
      /* Dropzone expects a File; wrap the blob with a name so it's accepted. */
      try {
        blob = new File([f], name, { type: f.type, lastModified: Date.now() });
      } catch (err) { /* older browsers: keep the named blob */ }
      dz.addFile(blob);
      added++;
    }
    if (added) {
      e.preventDefault();
      if (currentTab === 'gallery') pumpGallery();
      return;
    }
    /* pasted a URL as text while the gallery tab is active: import it */
    if (currentTab === 'gallery' && !inField) {
      var txt = (e.clipboardData || window.clipboardData || {}).getData ?
        (e.clipboardData || window.clipboardData).getData('text/plain') : '';
      txt = (txt || '').trim();
      if (/^https?:\/\//i.test(txt)) {
        e.preventDefault();
        var row = galRow(txt.slice(0, 60), 'loading from url\u2026');
        var go = function () {
          fetch(PREFIX + '/pics/g/' + gal.gid + '?url=' + encodeURIComponent(txt),
                { method: 'POST', headers: { 'Accept': 'application/json' } })
            .then(function (r) { return r.json().then(function (d) { return { ok: r.ok, d: d }; }); })
            .then(function (x) {
              if (x.ok) galSt(row, 'done ✓ (' + ((x.d.imported != null) ? x.d.imported + ' images' : '1 image') + ')', 'ok');
              else galSt(row, 'error: ' + ((x.d && x.d.error) || 'unknown'), 'err');
            })
            .catch(function (er) { galSt(row, 'error: ' + er, 'err'); });
        };
        if (gal.gid) { go(); }
        else {
          var q0 = 'create=1';
          if (galName.value.trim()) q0 += '&name=' + encodeURIComponent(galName.value.trim());
          if (galListed.checked) q0 += '&listed=1';
          fetch(PREFIX + '/pics?' + q0, { method: 'POST', headers: { 'Accept': 'application/json' } })
            .then(function (r) { return r.json(); })
            .then(function (d) {
              if (d && d.id && d.token) { gal.gid = d.id; showGalCreated(d); go(); }
              else galSt(row, 'error: could not create gallery', 'err');
            });
        }
      }
    }
  }
  document.addEventListener('paste', handlePaste);

  /* ── Konto (1.56.1): Header-Pill/Avatar-Chip + Popover ─────────── */
  function applyAuth(user) {
    var pill = $('hauthAnon'), chip = $('hauthUser');
    if (user) {
      pill.hidden = true; chip.hidden = false;
      $('hWho').textContent = user;
      $('hAvatar').textContent = (user[0] || '?').toUpperCase();
      $('mWho').textContent = user;
      $('mAvatar').textContent = (user[0] || '?').toUpperCase();
    } else {
      pill.hidden = false; chip.hidden = true;
    }
    if (!user) closePop();
  }
  function authMsg(t, ok) {
    var m = $('acctMsg'); m.textContent = t;
    m.style.color = ok === false ? 'var(--danger)' : 'var(--muted)';
  }
  function api(path, body) {
    return fetch(PREFIX + '/api/auth/' + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {})
    }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); });
  }
  var popMode = 'login';
  function openPop(mode) {
    popMode = mode;
    var menu = mode === 'menu';
    $('chipMenu').hidden = !menu;
    $('popForm').hidden = menu;
    $('popSent').hidden = true;
    if (menu) {
      $('popTitle').textContent = 'Account';
    } else {
      var words = {                         /* title, button, switch, hint */
        login: ['Log in', 'Log in', 'No account? Register', ''],
        reg: ['Register for free', 'Send verify mail', 'Have an account? Log in', 'We mail you a link, valid for 30 minutes. Then your links can live up to 14 days.'],
        reset: ['Forgot passphrase', 'Send reset mail', 'Back to log in', 'We mail you a link to set a new passphrase, valid for 30 minutes.']
      }[mode];
      $('popTitle').textContent = words[0];
      $('popGo').textContent = words[1];
      $('popSwitch').textContent = words[2];
      authMsg(words[3]);
      $('acctPass').hidden = mode === 'reset';
      $('acctPass').autocomplete = mode === 'reg' ? 'new-password' : 'current-password';
      $('popForgot').hidden = mode !== 'login';
    }
    var p = $('authPop'); p.hidden = false;
    if (!menu) $('acctEmail').focus();
  }
  /* 1.99.2: the form goes, a clear answer comes. The server never says whether
     an address has an account, so the hint covers that case. */
  var sentMode = '';
  function showSent(mode, mail) {
    sentMode = mode;
    $('popForm').hidden = true; $('popSent').hidden = false;
    $('popTitle').textContent = 'Check your mail';
    $('sentLead').textContent = mode === 'reg' ? 'We sent a mail to' : 'If there is an account, we sent a mail to';
    $('sentTo').textContent = mail;
    $('sentWhat').textContent = mode === 'reg' ? 'to finish your registration' : 'to set a new passphrase';
    $('sentMsg').textContent = mode === 'reg' ? 'Not in your inbox? Look in the spam folder. If you already have an account, no mail comes: just log in.'
      : 'Not in your inbox? Look in the spam folder, or register if you have no account yet.';
    $('acctPass').value = '';
    $('sentOk').focus();
  }
  function closePop() { var p = $('authPop'); if (p) p.hidden = true; }
  function initAuth() {
    fetch(PREFIX + '/api/auth/whoami')
      .then(function (r) { return r.json(); })
      .then(function (d) { applyAuth(d.user); })
      .catch(function () { applyAuth(null); });
    $('hLogin').onclick = function () { openPop('login'); };
    $('hReg').onclick = function () { openPop('reg'); };
    $('popSwitch').onclick = function () { openPop(popMode === 'login' ? 'reg' : 'login'); };
    $('popForgot').onclick = function () { openPop('reset'); };
    $('popGo').onclick = function () {
      var mode = popMode, mail = $('acctEmail').value.trim();
      if (!mail) { authMsg('Enter your email address.', false); $('acctEmail').focus(); return; }
      $('popGo').disabled = true;
      api({ reg: 'register', reset: 'reset-request', login: 'login' }[mode],
          mode === 'reset' ? { email: mail } : { email: mail, passphrase: $('acctPass').value })
        .then(function (r) {
          if (mode !== popMode) return;
          if (r.ok && mode === 'login') { applyAuth(r.j.user); authMsg(''); closePop(); }
          else if (r.ok) showSent(mode, mail);
          else if (r.j.error === 'invalid credentials') authMsg('Wrong email or passphrase, or there is no account for this address yet.', false);
          else authMsg(r.j.error || 'failed', false);
        })
        .catch(function () { authMsg('No connection. Try again.', false); })
        .then(function () { $('popGo').disabled = false; });
    };
    $('sentOk').onclick = closePop;
    $('sentAgain').onclick = function () {
      var b = this; b.disabled = true;
      api(sentMode === 'reg' ? 'resend' : 'reset-request', { email: $('sentTo').textContent })
        .then(function (r) { $('sentMsg').textContent = r.ok ? 'Sent again. It can take a minute.' : r.j.error || 'failed'; },
              function () { $('sentMsg').textContent = 'No connection. Try again.'; })
        .then(function () { b.disabled = false; });
    };
    /* the link opens in another tab: coming back here, you are logged in */
    document.addEventListener('visibilitychange', function () {
      if (document.hidden || $('hauthAnon').hidden) return;
      fetch(PREFIX + '/api/auth/whoami').then(function (r) { return r.json(); })
        .then(function (d) { if (d.user) { applyAuth(d.user); closePop(); } }).catch(function () {});
    });
    $('popClose').onclick = closePop;
    $('acctPass').addEventListener('keydown', function (e) {
      if (e.key === 'Enter') $('popGo').click();
    });
    $('acctEmail').addEventListener('keydown', function (e) {
      if (e.key !== 'Enter') return;
      if (popMode === 'reset') $('popGo').click(); else $('acctPass').focus();
    });
    $('hauthUser').onclick = function (e) {
      e.stopPropagation();
      var p = $('authPop');
      if (p.hidden) openPop('menu'); else closePop();
    };
    $('hLogout').onclick = function () {
      api('logout', {}).then(function () { applyAuth(null); });
    };
    document.addEventListener('click', function (e) {
      var p = $('authPop');
      if (p.hidden) return;
      if (!p.contains(e.target) && e.target.id !== 'hLogin' && e.target.id !== 'hReg') closePop();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape') closePop();
    });
  }
  initAuth();

  /* homepage search: '/' shortcut, clean empty submit */
  (function initHomeSearch() {
    var form = $('homeSearchForm'), inp = $('homeSearch');
    if (!form || !inp) return;
    form.addEventListener('submit', function (ev) {
      if (!inp.value.trim()) {
        ev.preventDefault();
        location.href = form.getAttribute('action') || (PREFIX + '/browse');
      }
    });
    inp.addEventListener('keydown', function (ev) {
      if (ev.key === 'Escape') {
        if (inp.value) inp.value = '';
        else inp.blur();
      }
    });
    document.addEventListener('keydown', function (ev) {
      if (ev.key !== '/' || ev.metaKey || ev.ctrlKey || ev.altKey) return;
      var a = document.activeElement, t = a && a.tagName;
      if (t === 'INPUT' || t === 'TEXTAREA' || t === 'SELECT' || (a && a.isContentEditable)) return;
      ev.preventDefault();
      inp.focus();
      inp.select();
    });
  })();
})();
