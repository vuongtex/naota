/* The tray above the words: quoted text, the note being edited, files to send.
   Also every way a file gets in: button, paste, drop. */
(function (root, make) {
  const node = typeof require === 'function';
  const api = make(node ? require('./chat-base.js') : root.NaotaChatBase, node ? require('./chat-blocks.js') : root.NaotaChatBlocks);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaAttachTray = api;
})(typeof window !== 'undefined' ? window : globalThis, function (base, blocks) {
  'use strict';

  const PINNED = 'naota.pinnedNote';
  const REDRAW = 250; // imposed: progress redraws at most four times a second
  const MB = 1048576;

  /* The line under a file's name: [key, vars] or plain text. Never says 100% before
     the server has the file. */
  function progressLine(p) {
    if (p.phase === 'saving') return ['app.att_saving'];
    if (p.phase === 'retrying') return ['app.att_retrying', { n: p.attempt }];
    if (!p.sent || !p.total) return ['app.att_uploading'];
    const pct = Math.min(99, Math.floor((p.sent / p.total) * 100));
    if (p.total < MB) return ['app.att_progress', { pct }];
    const mb = (n) => (n / MB).toFixed(1).replace(/\.0$/, '');
    return ['app.att_progress_mb', { pct, done: mb(p.sent), total: mb(p.total) }];
  }
  const received = (r) => r.answered && r.status >= 200 && r.status < 300;
  function failureLine(r, t) {
    if (r.answered) {
      if (received(r) && r.body && typeof r.body === 'object') {
        const why = r.body.error || '';
        return why ? { text: `${t('app.err_low')}: ${why}` } : { key: 'app.att_upload_err' };
      }
      return received(r) ? { key: 'app.att_upload_err' } : { key: 'app.att_server_err', vars: { code: r.status } };
    }
    if (r.failure === 'stalled') return { key: 'app.att_stalled' };
    if (r.failure === 'silent') return { key: 'app.att_server_slow' };
    if (r.failure === 'browser') return { key: 'app.att_client_err', vars: { msg: base.cut(String(r.reason || ''), 80) } };
    return { key: 'app.err_net_low' };
  }

  function createTray(cx) {
    const { env } = cx;
    const { doc, win, host, h } = env;
    const bar = () => doc.getElementById('attachBar');
    let items = []; // {name, kind, size, state: up|done|bad, line, file, blob, url, staged, ...}
    let quote = null;
    let pinned = null; // {name, rel, abs, brain}
    let hint = '';
    let timer = null;
    let drawnAt = -Infinity;

    // ---- state others ask for ---------------------------------------------------
    const done = () => items.filter((x) => x.state === 'done');
    const asFile = ({ name, kind, url, staged, size, sources, attachments }) => ({ name, kind, url, staged, size, sources, attachments });
    function drop(item) {
      items = items.filter((x) => x !== item);
      item.gone = true;
      if (item.blob) { win.URL.revokeObjectURL(item.blob); item.blob = null; }
    }
    function changed() { draw(); cx.intake.filesChanged(); }

    // ---- sending a file up -----------------------------------------------------------
    function upload(file) {
      if (!file) return;
      hint = '';
      const kind = String(file.type || '').startsWith('image/') || blocks.fileFromPath(file.name || '').kind === 'image' ? 'image' : 'file';
      const item = { name: file.name || 'file', kind, size: file.size, file, state: 'up' };
      items.push(item);
      if (kind === 'image') { try { item.blob = win.URL.createObjectURL(file); } catch (e) { /* no preview */ } }
      go(item);
      cx.box.sync();
    }
    async function go(item) {
      const attempt = {};
      item.attempt = attempt; // answers of an earlier try are ignored
      const mine = () => !item.gone && item.attempt === attempt;
      if (item.file.size === 0) { fail(item, { key: 'app.att_empty' }); return; }
      item.state = 'up';
      item.line = { key: 'app.att_uploading' };
      changed();
      const file = await item.file;
      const r = (await host('upload.send', {
        file, name: item.name, brain: host('brain.current') || '',
        onUpdate(p) {
          if (!mine() || item.state !== 'up') return;
          const [key, vars] = progressLine(p || {});
          const calm = p && p.phase === 'sending' && item.line.key !== 'app.att_uploading';
          item.line = { key, vars };
          if (calm) drawSoon(); else draw();
        },
      })) || { answered: false, failure: 'offline' };
      if (!mine()) return;
      const b = r.body;
      if (!received(r) || !b || typeof b !== 'object' || !b.ok || !b.staged) { fail(item, failureLine(r, env.t)); return; }
      Object.assign(item, { state: 'done', name: b.name || item.name, kind: b.kind === 'image' ? 'image' : 'file', size: b.size == null ? item.size : b.size, url: b.url || '', staged: b.staged, sources: b.sources, attachments: b.attachments, line: null });
      changed();
    }
    function fail(item, line) { item.state = 'bad'; item.line = line; changed(); }

    // ---- drawing ------------------------------------------------------------------------
    function drawSoon() {
      if (timer) return;
      timer = env.later(() => { timer = null; draw(); }, Math.max(0, drawnAt + REDRAW - env.now()));
    }
    const under = (line, item) => {
      const el = h('span.the-phu');
      if (!line) el.textContent = env.sizeText(item.size);
      else if (line.key) env.say(el, line.key, line.vars); else el.textContent = line.text;
      if (line && line.text) el.setAttribute('title', line.text);
      return el;
    };
    const closer = (key, onclick) => h('button.the-x', { type: 'button', sayTitle: key, onclick }, env.icon('x'));
    const key = (fn) => (e) => { if ((e.key === 'Enter' || e.key === ' ') && !e.repeat && e.target === e.currentTarget) { e.preventDefault(); fn(); } };

    function fileCard(item) {
      const card = h('div.dinh-the');
      if (item.state === 'up') card.classList.add('uploading');
      if (item.state === 'bad') card.classList.add('loi');
      const src = item.state === 'done' ? item.url || item.blob : item.blob;
      if (item.kind === 'image' && src) {
        card.appendChild(h('a.nt-img-link.the-anhnho', { href: src, 'data-img-ten': item.name, target: '_blank', rel: 'noopener', sayTitle: 'chat.att_zoom' }, h('img', { src, alt: item.name })));
      } else card.appendChild(h('div.the-hinh', null, env.icon(item.state === 'up' ? 'loader' : 'file-text', item.state === 'up' ? 'ic-spin' : '')));
      card.appendChild(h('div.the-tin2', null, h('span.the-ten', { title: item.name }, item.name), under(item.line, item)));
      if (item.state === 'bad' && item.file && item.file.size !== 0) {
        card.appendChild(h('button.the-lai', { type: 'button', sayTitle: 'app.att_retry', onclick: () => go(item) }, env.icon('rotate-cw')));
      }
      card.appendChild(closer('chat.att_remove', () => { drop(item); hint = ''; changed(); }));
      return card;
    }
    function quoteCard() {
      const text = host('msg.quotePreview', quote) || base.cut(String(quote.text || '').replace(/\s+/g, ' ').trim(), 120);
      return h('div.dinh-the.quote-chip', null, h('div.the-hinh', null, env.icon('quote')),
        h('div.the-tin2', null, h('span.the-ten', { title: quote.text }, text), h('span.the-phu', { say: 'app.quote_meta' })),
        closer('app.quote_remove', () => setQuote(null)));
    }
    function pinnedCard() {
      const back = () => reopen();
      const card = h('div.dinh-the.pinned', { role: 'button', tabindex: '0', title: `${pinned.abs}\n${env.t('app.pin_title')}`, onclick: back, onkeydown: key(back) },
        h('div.the-hinh', null, env.icon('file-text')),
        h('div.the-tin2', null, h('span.the-ten', null, pinned.name), h('span.the-phu', { say: 'app.pin_meta' })),
        h('span.the-sua', null, env.icon('pen-line')));
      card.appendChild(closer('app.unpin_file', (e) => { e.stopPropagation(); clearPinned(); }));
      return card;
    }
    function draw() {
      drawnAt = env.now();
      env.cancel(timer);
      timer = null;
      const box = bar();
      if (!box) return;
      const cards = [];
      if (quote) cards.push(quoteCard());
      if (pinned) cards.push(pinnedCard());
      cards.push(...items.map(fileCard));
      if (hint) cards.push(h('div.dinh-ghi', { role: 'status' }, hint));
      // Redrawing must not throw away the button the keyboard stands on.
      const focused = Array.from(box.querySelectorAll('button')).indexOf(doc.activeElement);
      box.replaceChildren(...cards);
      if (focused >= 0) { const b = box.querySelectorAll('button')[focused]; if (b) b.focus(); }
      box.classList.toggle('co-cacmuc', cards.length > 0);
    }

    function note(text) { hint = text || ''; draw(); }
    function setQuote(q) { quote = q || null; draw(); }

    // ---- the note being edited --------------------------------------------------------------
    function setPinned(p) {
      if (!p || !p.abs) return;
      pinned = { name: p.name || blocks.baseName(p.abs), rel: p.rel || '', abs: p.abs, brain: host('brain.current') || '' };
      env.save(PINNED, pinned);
      draw();
    }
    function clearPinned() { pinned = null; env.forget(PINNED); draw(); }
    function reopen() {
      const { rel, name } = pinned;
      if (typeof win.NaotaOpenNoteAt === 'function' && win.NaotaOpenNoteAt(rel, name)) return;
      if (typeof win.NaotaEditFile === 'function') win.NaotaEditFile(rel);
      else if (typeof win.NaotaOpenFiles === 'function') win.NaotaOpenFiles(rel);
    }
    function loadPinned() {
      const p = env.load(PINNED);
      const now = host('brain.current');
      if (p && typeof p === 'object' && p.abs && p.name && (!p.brain || !now || base.brainKey(p.brain) === base.brainKey(now))) pinned = p;
    }

    // ---- ways in ---------------------------------------------------------------------------------
    // The chat takes files only while it is on screen.
    function chatVisible() {
      const page = host('page.current');
      return !page || page === 'home' || page === 'chat' || doc.body.classList.contains('on-chat');
    }
    const elsewhere = (e) => Boolean(e.target && e.target.closest && e.target.closest('[data-localdrop]'));
    const hasFiles = (dt) => Boolean(dt && Array.from(dt.types || []).includes('Files'));

    /* iPhone lets a page read a dropped file only during the event itself, so the
       bytes are asked for right here and kept in a file of our own. */
    function hold(file, name) {
      if (!file || typeof file.arrayBuffer !== 'function') return { ready: Promise.resolve(file) };
      let bytes;
      try { bytes = file.arrayBuffer(); } catch (e) { return { ready: Promise.resolve(file) }; }
      const type = file.type || 'application/octet-stream';
      const ready = bytes.then((b) => (b && b.byteLength
        ? new win.File([b], name, { type, lastModified: file.lastModified }) : file), () => file);
      return { ready };
    }
    // `unnamed`: what a picture without a name is called, by the way it came in.
    function takeNow(files, unnamed) {
      Array.from(files).forEach((file) => {
        const name = file.name || (String(file.type).startsWith('image/') ? unnamed : 'file');
        // A thenable with the look of a file: go() waits for the bytes.
        const { ready } = hold(file, name);
        const held = { name, type: file.type, size: file.size, then: (a, b) => ready.then(a, b) };
        let preview = null;
        try { preview = win.URL.createObjectURL(file); } catch (e) { /* no preview */ }
        hint = '';
        const kind = String(file.type || '').startsWith('image/') ? 'image' : blocks.fileFromPath(name).kind;
        const item = { name, kind, size: file.size, file: held, state: 'up', blob: kind === 'image' ? preview : null };
        if (kind !== 'image' && preview) win.URL.revokeObjectURL(preview);
        items.push(item);
        ready.then((f) => { item.file = f; });
        go(item);
      });
      cx.box.sync();
    }

    function paste(e) {
      if (e.defaultPrevented || !chatVisible()) return;
      const input = doc.getElementById('chatInput');
      const into = e.target === input;
      const other = !into && e.target && e.target.closest && e.target.closest('input, textarea, [contenteditable]');
      if (other || elsewhere(e)) return;
      const data = e.clipboardData;
      if (!data) return;
      const text = data.getData ? data.getData('text/plain') : '';
      const names = Array.from(data.files || []).map((f) => f.name);
      // A copied file may bring its own name as text; a copied table brings a picture of itself.
      const realText = text && !text.split(/\r?\n/).every((l) => !l.trim() || names.includes(l.trim()));
      if (names.length && !(realText && into)) { e.preventDefault(); takeNow(data.files, 'paste.png'); return; }
      if (!into || !text) return;
      const { sid } = cx.room.cur;
      const asked = host('paste.ask', { text, box: input, attach: (file) => upload(file), isCurrent: () => cx.room.cur.sid === sid });
      if (asked) e.preventDefault();
    }
    let depth = 0;
    const overlay = (on) => { const o = doc.getElementById('dropOverlay'); if (o) o.classList.toggle('show', on); if (!on) depth = 0; };
    function dragStart(e) {
      if (!hasFiles(e.dataTransfer)) return;
      depth += 1;
      overlay(chatVisible() && !elsewhere(e));
    }
    function dragOver(e) {
      if (!hasFiles(e.dataTransfer)) return;
      e.preventDefault(); // otherwise the browser opens the file over the app
      if (elsewhere(e)) overlay(false);
    }
    function dragLeave(e) {
      depth -= 1;
      if (depth <= 0 || !e.relatedTarget) overlay(false);
    }
    function dropped(e) {
      overlay(false);
      if (!hasFiles(e.dataTransfer)) return;
      const taken = e.defaultPrevented;
      e.preventDefault(); // or the browser opens the file over the app
      if (!taken && !elsewhere(e) && chatVisible()) takeNow(e.dataTransfer.files, 'anh-keo-tha.png');
    }
    const usable = () => {
      const input = doc.getElementById('chatInput');
      const plus = doc.getElementById('plusBtn');
      return Boolean(input && chatVisible() && !input.disabled && !(plus && plus.disabled));
    };
    function pick() { const f = doc.getElementById('fileInput'); if (f) f.click(); }
    function shortcut(e) {
      if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey || String(e.key).toLowerCase() !== 'u') return;
      const at = doc.activeElement;
      const typing = at && at.id !== 'chatInput' && at.closest && at.closest('input, textarea, select, [contenteditable]');
      if (typing || !usable()) return;
      e.preventDefault();
      pick();
    }

    function addBrainFile(f) {
      if (!f || !f.path || items.some((x) => x.staged === f.path)) return;
      hint = '';
      items.push({ name: f.name || blocks.baseName(f.path), kind: f.kind === 'image' ? 'image' : 'file', size: f.size, url: f.url || '', staged: f.path, state: 'done' });
      changed();
    }

    function start() {
      const input = doc.getElementById('fileInput');
      env.on(input, 'change', () => {
        const files = Array.from(input.files || []);
        files.forEach(upload);
        input.value = ''; // the same file can be chosen again
      });
      env.on(doc, 'paste', paste);
      env.on(doc, 'keydown', shortcut);
      env.on(win, 'dragenter', dragStart);
      env.on(win, 'dragover', dragOver);
      env.on(win, 'dragleave', dragLeave);
      env.on(win, 'dragend', () => overlay(false));
      // While it travels down, before anyone can stop it: the overlay must always go.
      env.on(win, 'drop', () => overlay(false), true);
      env.on(win, 'drop', dropped);
      loadPinned();
      draw();
    }

    return {
      start, draw, note, setQuote, upload, addBrainFile, pick,
      quote: () => quote,
      files: () => done().map(asFile),
      count: () => items.length,
      failed: () => items.some((x) => x.state === 'bad'),
      uploading: () => items.some((x) => x.state === 'up'),
      // Files for one message leave the tray with it.
      take() { const out = done(); const files = out.map(asFile); out.forEach(drop); hint = ''; draw(); return files; },
      restore(files) {
        (files || []).forEach((f) => { if (f.staged && !items.some((x) => x.staged === f.staged)) items.push({ ...f, state: 'done' }); });
        draw();
      },
      pinned: { get: () => (pinned ? { ...pinned } : null), set: setPinned, clear: clearPinned },
      forget() { items.slice().forEach(drop); quote = null; clearPinned(); },
    };
  }

  return { createTray, progressLine, failureLine };
});
