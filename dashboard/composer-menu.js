/* The plus menu of the chat box. Other files may register entries as soon as this
   one is loaded; it starts working after start(). */
(function (root, make) {
  const node = typeof require === 'function';
  const api = make(node ? require('./chat-blocks.js') : root.NaotaChatBlocks);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaComposerMenu = api.createMenu();
})(typeof window !== 'undefined' ? window : globalThis, function (blocks) {
  'use strict';

  const TYPE_WAIT = 200; // wait for a pause in typing before searching
  // Six pictures are the page's own. Ours: a command, which it has not, and a plug that
  // stands upright, prongs up, as the owners know it.
  const PAGE_ICONS = { clip: 'paperclip', folder: 'folder', file: 'file-text', users: 'users', chevron: 'chevron-right', back: 'chevron-left' };
  const own = (lines) => `<svg class="hopc-hinh" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${lines}</svg>`;
  const SLASH = own('<rect x="3.5" y="3.5" width="17" height="17" rx="3"/><path d="m14 8-4 8"/>');
  const PLUG = own('<path d="M8.5 2.5v5"/><path d="M15.5 2.5v5"/><path d="M5.5 7.5h13v3.5a6.5 6.5 0 0 1-13 0z"/><path d="M12 17.5v4"/>');

  function createMenu() {
    const entries = new Map();
    let cx = null;
    let env = null;
    let menu = null;
    let button = null;
    let visit = 0; // each screen of the menu; a late answer for an older one is dropped

    // Asked for when used: the page's pictures may load after this file.
    const pageIcon = (name, cls) => (env ? env.ic(name, { cls }) : typeof globalThis.ic === 'function' ? globalThis.ic(name, { cls }) : '');
    const icon = { slash: SLASH, plug: PLUG };
    Object.entries(PAGE_ICONS).forEach(([name, page]) => {
      Object.defineProperty(icon, name, { enumerable: true, get: () => pageIcon(page, name === 'chevron' ? 'hopc-mui' : 'hopc-hinh') });
    });
    // One of ours, ready-made SVG of another part, or a name from the page's set.
    const picture = (what) => icon[what] || (/^\s*</.test(what) ? what : pageIcon(what, 'hopc-hinh'));

    const isOpen = () => Boolean(menu && !menu.hidden);
    const list = () => Array.from(entries.values()).sort((a, b) => (a.order || 0) - (b.order || 0));
    function register(entry) { if (entry && entry.id) entries.set(entry.id, entry); }

    // A part may be broken; the rest of the menu goes on.
    function ask(entry, what, ...args) {
      if (typeof entry[what] !== 'function') return entry[what];
      try { return entry[what](...args); } catch (e) { env.report(`menu ${entry.id}`, e); return undefined; }
    }

    // ---- pieces, also used by the folder panel ------------------------------------
    function row(o) {
      const { h } = env;
      const words = h('span.hopc-mi-nhan2');
      if (o.key) env.say(words, o.key, o.vars); else { words.textContent = o.label || ''; words.setAttribute('title', o.label || ''); }
      const el = h('button.hopc-mi', { type: 'button', role: 'menuitem' });
      if (o.dot) el.appendChild(h(`span.hopc-cham.chamhop-${o.dot}`, { 'aria-hidden': 'true' }));
      if (o.icon) env.put(el, picture(o.icon));
      el.appendChild(words);
      const hint = h('span.hopc-mi-nhac', { title: o.hint || null }, o.hint || '');
      if (o.warn) hint.classList.add('hopc-canh');
      if (o.hint) el.appendChild(hint);
      if (o.deeper) env.put(el, icon.chevron);
      if (o.run) env.on(el, 'click', o.run); else el.disabled = true;
      return el;
    }
    const empty = (key) => env.h('div.hopc-trong', { say: key });
    const divider = () => env.h('div.hopc-ngan', { role: 'separator' });
    /* A search field: `find(words)` runs after a pause, never while a syllable is
       still being composed. */
    function search(placeholder, find) {
      const el = env.h('input.hopc-tim', { type: 'search', autocomplete: 'off' });
      env.say(el, placeholder, null, 'placeholder');
      env.say(el, placeholder, null, 'aria-label');
      let timer = null;
      const soon = () => { env.cancel(timer); timer = env.later(() => find(el.value.trim()), TYPE_WAIT); };
      env.on(el, 'input', (e) => { if (!e.isComposing) soon(); });
      env.on(el, 'compositionend', soon);
      return el;
    }

    // ---- open, close -----------------------------------------------------------------
    function close(o) {
      if (!isOpen()) return;
      visit += 1;
      menu.hidden = true;
      menu.classList.remove('open');
      menu.replaceChildren();
      button.setAttribute('aria-expanded', 'false');
      if (o && o.focus) button.focus();
    }
    function reveal() {
      const mb = env.doc.getElementById('mbPop');
      // Opened by a class or by `hidden`: undo whichever it uses, so it can open again.
      if (mb && (mb.classList.contains('open') || mb.classList.contains('show'))) mb.classList.remove('open', 'show');
      else if (mb) mb.hidden = true;
      env.host('misc.closeModelMenus');
      const effBtn = env.doc.getElementById('effBtn');
      if (effBtn && effBtn.getAttribute('aria-expanded') === 'true') effBtn.click();
      menu.hidden = false;
      menu.classList.add('open');
      button.setAttribute('aria-expanded', 'true');
    }
    function screen(...kids) {
      visit += 1;
      menu.replaceChildren(...kids);
      const first = menu.querySelector('input.hopc-tim') || menu.querySelector('button.hopc-mi:not([disabled])');
      if (first) first.focus();
      return visit;
    }
    function open(focusId) {
      if (!menu) return;
      reveal();
      const rows = list().map((entry) => {
        const el = row({
          key: entry.label, icon: entry.icon, hint: String(ask(entry, 'hint') || ''), warn: Boolean(ask(entry, 'warn')),
          deeper: Boolean(entry.submenu || entry.panel), run: () => choose(entry),
        });
        el.setAttribute('data-id', entry.id);
        return el;
      });
      screen(...rows);
      const back = rows.find((r) => r.getAttribute('data-id') === focusId);
      if (back) back.focus();
      list().forEach((entry, i) => { if (entry.refresh) ask(entry, 'refresh', (hint, warn) => rehint(rows[i], hint, warn)); });
    }
    function rehint(el, hint, warn) {
      if (!isOpen() || el.parentNode !== menu) return;
      let s = el.querySelector('.hopc-mi-nhac');
      if (!hint) { if (s) s.remove(); return; }
      if (!s) { s = env.h('span.hopc-mi-nhac'); el.insertBefore(s, el.querySelector('.hopc-mui')); }
      s.textContent = hint;
      s.classList.toggle('hopc-canh', Boolean(warn));
    }
    function backRow(entry) {
      const el = env.h('button.hopc-mi.hopc-lui', { type: 'button', role: 'menuitem', 'data-back': '1', onclick: () => open(entry.id) });
      env.put(el, icon.back);
      el.appendChild(env.h('span.hopc-mi-nhan2', { say: entry.label }));
      return el;
    }
    function choose(entry) {
      if (entry.panel) {
        const frame = env.h('div.cp-panel');
        screen(backRow(entry), ...(entry.bare ? [] : [divider()]), frame);
        ask(entry, 'panel', frame, { close: () => close(), back: () => open(entry.id), brain: env.host('brain.current') || '' });
        const field = frame.querySelector('input.hopc-tim');
        if (field) field.focus();
        return;
      }
      if (entry.submenu) { deeper(entry); return; }
      close();
      ask(entry, 'run');
    }
    async function deeper(entry) {
      const mine = screen(backRow(entry), divider(), empty('cp.loading'));
      let rows;
      try { rows = await entry.submenu(); } catch (e) { env.report(`menu ${entry.id}`, e); }
      if (mine !== visit || !isOpen()) return;
      const made = (Array.isArray(rows) ? rows : []).map((r) => (r.sep ? divider()
        : row({ ...r, run: r.run ? () => { close(); ask({ id: entry.id, run: r.run }, 'run'); } : null })));
      if (!(rows || []).some((r) => !r.sep)) made.splice(0, made.length, row({ key: entry.emptyKey || 'cp.empty' }));
      screen(backRow(entry), divider(), ...made);
    }

    // ---- keyboard --------------------------------------------------------------------------
    function keydown(e) {
      if (!isOpen()) return;
      const field = e.target.closest && e.target.closest('input');
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close({ focus: true }); return; }
      if (e.key === 'ArrowLeft' && !field) {
        const b = Array.from(menu.querySelectorAll('[data-back]')).pop(); // the deepest one
        if (b) { e.preventDefault(); b.click(); }
        return;
      }
      if (e.key === 'Enter' && e.repeat) { e.preventDefault(); return; }
      if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
      e.preventDefault();
      const stops = Array.from(menu.querySelectorAll('button, input')).filter((x) => !x.disabled && !x.hidden);
      if (!stops.length) return;
      const at = stops.indexOf(env.doc.activeElement);
      const step = e.key === 'ArrowDown' ? 1 : -1;
      stops[(at + step + stops.length) % stops.length].focus();
    }

    // ---- our own entries ------------------------------------------------------------------------
    const rowsOf = (body, field) => (Array.isArray(body) ? body : body[field]) || [];

    function brainFiles(frame, { close: shut, brain }) {
      const results = env.h('div.cp-results');
      let asked = 0;
      async function find(q) {
        asked += 1;
        const mine = asked;
        if (!q) { results.replaceChildren(); return; }
        const r = await env.http(`/files/search?mode=name&limit=20&brain=${encodeURIComponent(brain)}&q=${encodeURIComponent(q)}`);
        if (mine !== asked || !frame.isConnected) return;
        const items = r.ok && Array.isArray(r.body.items) ? r.body.items.filter((x) => x.type !== 'dir').slice(0, 20) : [];
        if (!items.length) { results.replaceChildren(empty('cp.brain_empty')); return; }
        results.replaceChildren(...items.map((x) => row({ label: x.name, hint: x.path, icon: 'file', run: () => { shut(); attach(x, brain); } })));
      }
      frame.append(search('cp.brain_search_ph', find), results);
    }
    async function attach(x, brain) {
      const where = `brain=${encodeURIComponent(brain)}&path=${encodeURIComponent(x.path)}`;
      const r = await env.http(`/files/resolve?${where}`);
      if (!r.ok || !r.body.ok || !r.body.path) { cx.tray.note(env.t('cp.brain_failed')); return; }
      const kind = blocks.fileFromPath(r.body.name || x.name).kind;
      cx.tray.addBrainFile({ path: r.body.path, name: r.body.name || x.name, size: r.body.size, kind, url: kind === 'image' ? `/files/raw?${where}` : '' });
      cx.box.focus();
    }

    const starting = (s) => Boolean(s && s.kind === 'starting');
    const toConnections = () => env.host('nav.go', 'connections');
    async function connections() {
      const [c, hl] = await Promise.all([env.http('/connect/catalog'), env.http('/connect/health')]);
      const catalog = (c.ok && c.body.catalog) || [];
      const health = (hl.ok && hl.body.health) || {};
      return ((c.ok && c.body.connections) || []).map((x) => {
        const s = health[x.id];
        const kind = catalog.find((k) => k.id === x.connector_id);
        const dot = !s || starting(s) ? 'unknown' : s.ok ? 'ok' : 'bad';
        return { label: x.label || (kind && kind.name) || x.name || x.id, dot, hint: dot === 'bad' ? s.message || '' : '', run: toConnections };
      });
    }
    async function partners() {
      const b = encodeURIComponent(env.host('brain.current') || '');
      const [a, w] = await Promise.all([env.http(`/agents?prompt=0&brain=${b}`), env.http(`/workflows?brain=${b}`)]);
      const agents = (a.ok && rowsOf(a.body, 'agents')) || [];
      const flows = ((w.ok && rowsOf(w.body, 'workflows')) || []).filter((x) => x.status === 'active');
      const put = (kind, x) => () => cx.box.insert(`/${kind}-${x.slug} `);
      return agents.map((x) => ({ label: x.name || x.slug, hint: x.role || '', run: put('agent', x) }))
        .concat(flows.map((x) => ({ label: x.name || x.slug, hint: env.t('cp.workflow'), run: put('workflow', x) })));
    }
    const isMac = () => /Mac|iPhone|iPad/.test((env.win.navigator && (env.win.navigator.platform || env.win.navigator.userAgent)) || '');
    function builtIn() {
      return [
        { id: 'attach', order: 10, icon: 'clip', label: 'cp.attach', hint: () => (isMac() ? 'Cmd+U' : 'Ctrl+U'), run: () => cx.tray.pick() },
        { id: 'folder', order: 20, icon: 'folder', label: 'cp.pin_folder', hint: () => cx.folder.name(), panel: (frame, o) => cx.folder.panel(frame, o) },
        { id: 'brain-file', order: 30, icon: 'file', label: 'cp.brain_file', bare: true, panel: brainFiles },
        { id: 'commands', order: 40, icon: 'slash', label: 'cp.commands', hint: () => '/', run: () => cx.box.insert('/') },
        {
          id: 'connections', order: 50, icon: 'plug', label: 'cp.connections',
          async refresh(tell) {
            const bad = (await connections()).filter((x) => x.dot === 'bad').length;
            tell(bad ? env.t('cp.conn_bad', { n: bad }) : '');
          },
          async submenu() {
            const rows = await connections();
            return rows.concat(rows.length ? { sep: true } : [], { label: env.t('cp.conn_open'), run: toConnections });
          },
        },
        { id: 'partners', order: 60, icon: 'users', label: 'cp.partners', emptyKey: 'cp.partners_none', submenu: partners },
      ];
    }

    function start(context) {
      cx = context;
      env = cx.env;
      menu = env.doc.getElementById('plusMenu');
      button = env.doc.getElementById('plusBtn');
      builtIn().forEach((entry) => { if (!entries.has(entry.id)) entries.set(entry.id, entry); });
      if (!menu || !button) { menu = null; return; }
      menu.hidden = true;
      button.setAttribute('aria-expanded', 'false');
      env.on(button, 'click', () => { if (isOpen()) close(); else open(); });
      env.on(menu, 'keydown', keydown);
      env.on(button, 'keydown', (e) => { if (e.key === 'Escape') close(); });
      // Capture: a row that redraws the menu is gone before the click bubbles up here.
      env.on(env.doc, 'click', (e) => { if (isOpen() && !menu.contains(e.target) && !button.contains(e.target)) close(); }, true);
    }

    const self = {
      register, open: () => open(), close, isOpen, icon, start,
      openItem(id) {
        const entry = entries.get(id);
        if (!entry || !menu) return;
        reveal();
        choose(entry);
      },
      kit: { row, empty, divider, search },
    };
    Object.defineProperty(self, 'list', { get: list, enumerable: true });
    return self;
  }

  return { createMenu };
});
