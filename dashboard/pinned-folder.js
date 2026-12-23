/* The folder a chat works in: the panel that chooses it and the chip that shows it. */
(function (root, make) {
  const node = typeof require === 'function';
  const api = make(node ? require('./chat-base.js') : root.NaotaChatBase, node ? require('./chat-blocks.js') : root.NaotaChatBlocks);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaPinnedFolder = api.createFolder();
})(typeof window !== 'undefined' ? window : globalThis, function (base, blocks) {
  'use strict';

  const HINT = 18; // imposed: letters of the name next to the menu entry
  const MACHINE = new Set(['node_modules', '__pycache__']);
  const offered = (d) => d.type === 'dir' && !d.name.startsWith('.') && !MACHINE.has(d.name);
  const plain = (path) => String(path || '').replace(/\\/g, '/').replace(/\/+$/, '');
  // Relative paths, and a brain known only as "brain", count as inside.
  function isInside(path, root) {
    if (!base.isAbsolute(path) || !base.isAbsolute(root)) return true;
    return `${base.brainKey(path)}/`.startsWith(`${base.brainKey(root)}/`);
  }
  const parentOf = (path) => path.replace(/[\\/]+$/, '').replace(/[\\/]?[^\\/]*$/, '');

  function createFolder() {
    let cx = null;
    let env = null;
    let state = null; // {folder: {name, path, exists}, in_brain, extra_folders} of the chat on screen
    let pending = null; // chosen while the chat is still empty: {path, state}
    let shownFor; // chat the chip belongs to
    let asked = 0;
    let told = 'null'; // the folder the last event spoke of
    let claimed = null; // {sid, pending}: given to a new chat whose first message is on its way

    const brain = () => env.host('brain.current') || '';
    const sidNow = () => cx.room.cur.sid;
    const current = () => { const s = pending ? pending.state : state; return s && s.folder ? { ...s.folder, in_brain: s.in_brain, extra_folders: s.extra_folders || [] } : null; };

    function changed() {
      chip();
      const news = { sid: sidNow() || null, folder: current() };
      if (JSON.stringify(news.folder) === told) return;
      told = JSON.stringify(news.folder);
      env.emit('naota:pinned-folder-changed', news);
    }

    // ---- talking to the server --------------------------------------------------
    function accept(body) { return { folder: body.folder || null, in_brain: body.in_brain !== false, extra_folders: Array.isArray(body.extra_folders) ? body.extra_folders : [] }; }
    // Returns [state, reason]
    async function send(sid, path) {
      const r = await env.http(`/coding/session/${encodeURIComponent(sid)}/pin`, { form: { path, brain: brain() } });
      if (r.ok && r.body.ok !== false) return [accept(r.body), ''];
      return [null, (r.body && r.body.error) || env.t('cp.pin_failed')];
    }
    async function refresh() {
      const sid = sidNow() || null;
      asked += 1;
      const mine = asked;
      if (sid !== shownFor) { shownFor = sid; if (state) { state = null; changed(); } }
      if (!sid) { chip(); return; }
      const r = await env.http(`/coding/session/${encodeURIComponent(sid)}?brain=${encodeURIComponent(brain())}`);
      if (mine !== asked || sid !== (sidNow() || null) || !r.ok) return;
      state = accept(r.body);
      changed();
    }
    // '' when it worked, otherwise the reason in the owner's words.
    async function pin(path) {
      const sid = sidNow();
      if (!sid) {
        pending = path ? { path, state: { folder: { name: blocks.baseName(path), path, exists: true }, in_brain: isInside(path, brain()), extra_folders: [] } } : null;
        changed();
        return '';
      }
      asked += 1;
      const [next, why] = await send(sid, path);
      if (why) return why;
      if (sidNow() === sid) { asked += 1; state = next; changed(); }
      return '';
    }
    /* The first message is about to go: attach what was chosen. null when nothing waits. */
    function claimPending(sid) {
      if (!pending) return null;
      const { path } = pending;
      claimed = { sid, pending };
      state = pending.state;
      shownFor = sid;
      pending = null;
      asked += 1;
      return send(sid, path).then(([next, why]) => {
        if (why) cx.tray.note(why);
        if (sidNow() !== sid) return;
        state = next;
        changed();
      });
    }

    // ---- the panel ------------------------------------------------------------------
    /* host: {brain(), current(), pin(path) -> reason or '', focus()}; a group chat
       brings its own. Returns (frame, {close}). */
    function panelFor(host) {
      return (frame, { close }) => {
        const { h } = env;
        const { row, empty, divider, search } = cx.menu.kit;
        const results = h('div.cp-results');
        const error = h('div.hopc-ghim-loi', { role: 'status' });
        let home = ''; // root of the brain, once the server has told it
        let turn = 0;
        let busy = false;
        const here = () => frame.isConnected;

        async function choose(path) {
          if (busy) return;
          busy = true;
          error.textContent = '';
          let why;
          try { why = await host.pin(path); } catch (e) { env.report('pin', e); why = env.t('cp.pin_failed'); }
          busy = false;
          if (!here()) return;
          if (why) { error.textContent = String(why); return; }
          close();
          host.focus();
        }
        function line(name, path, o) {
          const main = row({ label: name, hint: o.hint, icon: 'folder', run: () => choose(path) });
          const wrap = h('div.hopc-hang', null, main);
          if (o.enter) {
            const say = env.t('cp.pin_open', { name });
            wrap.appendChild(h('button.hopc-vao', { type: 'button', title: say, 'aria-label': say, onclick: o.enter }, '›'));
          }
          return wrap;
        }
        function put(rows, moved) {
          results.replaceChildren(...rows);
          if (moved) { const b = results.querySelector('button'); if (b) b.focus(); }
        }
        async function ask(url) {
          turn += 1;
          const mine = turn;
          results.replaceChildren(empty('cp.loading'));
          const r = await env.http(url);
          if (r.ok && r.body.home) home = String(r.body.home); // also from an answer that is late
          return mine === turn && here() ? r : null;
        }
        const b = () => encodeURIComponent(host.brain() || '');
        // The server's paths start with the root, a full path or just its name: leave it out.
        const underHome = (path) => Boolean(home) && `${base.brainKey(path)}/`.startsWith(`${base.brainKey(home)}/`);
        const shortOf = (path) => (underHome(path) ? plain(path).slice(plain(home).length + 1) : path);

        async function browse(path, moved) {
          // No `path` at the top: an empty one would open the root of the disk.
          const r = await ask(`/files/list?subdirs=1&brain=${b()}${path ? `&path=${encodeURIComponent(path)}` : ''}`);
          if (!r) return;
          const at = (r.ok && r.body.path) || path;
          const join = (name) => (at ? `${at.replace(/[\\/]+$/, '')}/${name}` : name);
          const dirs = r.ok && Array.isArray(r.body.items) ? r.body.items.filter(offered) : [];
          const rows = dirs.map((d) => {
            const full = d.path || join(d.name);
            return line(d.name, full, { enter: d.dirs ? () => browse(full, true) : null });
          });
          if (path) {
            // Never climb out of the brain: right below its root the way back is the top.
            const up = parentOf(shortOf(path)) ? parentOf(path) : '';
            const backTo = row({ label: `‹ ${up ? blocks.baseName(up) : env.t('cp.pin_top')}`, run: () => browse(up, true) });
            backTo.classList.add('hopc-lui');
            backTo.setAttribute('data-back', '1');
            const thisOne = row({ key: 'cp.pin_here', vars: { name: blocks.baseName(path) }, icon: 'folder', run: () => choose(path) });
            thisOne.classList.add('hopc-ghim-here');
            put([backTo, thisOne, ...(rows.length ? rows : [empty('cp.pin_no_sub')])], moved);
          } else put(rows.length ? rows : [empty('cp.pin_empty')], moved);
        }
        async function find(q) {
          if (!q) { browse(''); return; }
          const r = await ask(`/files/search?mode=name&only_dirs=true&limit=30&brain=${b()}&q=${encodeURIComponent(q)}`);
          if (!r) return;
          const dirs = r.ok && Array.isArray(r.body.items) ? r.body.items.filter((d) => offered({ ...d, type: 'dir' })).slice(0, 30) : [];
          put(dirs.length ? dirs.map((d) => line(d.name, d.path, { hint: shortOf(d.path) === d.name ? '' : shortOf(d.path) })) : [empty('cp.pin_empty')]);
        }

        const top = [];
        const now = host.current();
        if (now) {
          const cur = row({ label: now.name, icon: 'folder', hint: env.t('cp.pin_current') });
          cur.classList.add('hopc-ghim-current');
          cur.setAttribute('title', now.path || now.name);
          top.push(cur, row({ key: 'cp.pin_unpin', run: () => choose('') }), divider());
        }
        const outside = row({ key: 'cp.pin_browse', icon: 'folder', run: () => {
          close();
          cx.picker.open({ tieuDe: env.t('cp.pin_folder'), nhanDung: env.t('cp.pin_folder'), batDau: now && now.exists !== false && base.isAbsolute(now.path) ? now.path : '', brain: host.brain(), chon: async (path) => { const why = await host.pin(path); if (!why) host.focus(); return why; } });
        } });
        frame.append(...top, search('cp.pin_search_ph', find), results, divider(), outside, error);
        browse('');
      };
    }
    const chatHost = { brain, current, pin: (path) => pin(path), focus: () => cx.box.focus() };

    // ---- the chip ---------------------------------------------------------------------------
    function chip() {
      const tray = env.doc.getElementById('hopcCanh2');
      if (!tray) return;
      let el = env.doc.getElementById('pinChip');
      const f = current();
      if (!f) { if (el) el.remove(); } else {
        const { h } = env;
        const extra = f.extra_folders.length;
        const limit = env.media(base.NARROW) ? 28 : 44;
        const why = [f.path];
        if (f.exists === false) why.push(env.t('cp.pin_gone'));
        else if (f.in_brain === false) why.push(env.t('cp.pin_outside'));
        if (extra) why.push(env.t('cp.pin_extra', { names: f.extra_folders.join(', ') }));
        const title = why.filter(Boolean).join('\n');
        const next = h('span.hopc-ghim', { id: 'pinChip' },
          h('button.hopc-ghim-mo', { type: 'button', title, 'aria-label': `${f.name}. ${title}`, onclick: () => cx.menu.openItem('folder') },
            env.svg('folder', 'hopc-hinh'), h('span', null, base.cut(f.name, limit)), extra ? h('span.hopc-ghim-them', null, `+${extra}`) : null),
          h('button.hopc-ghim-x', { type: 'button', sayTitle: 'cp.pin_unpin', onclick: unpin }, env.svg('x', 'hopc-hinh')));
        if (f.exists === false) next.classList.add('hopc-ghim-gone');
        if (el) el.replaceWith(next); else tray.insertBefore(next, tray.firstChild);
        el = next;
        if (tray.firstChild !== el) tray.insertBefore(el, tray.firstChild);
      }
      // The repository chip next to it does the same sum from what is really there.
      const chips = Array.from(tray.children).filter((x) => !x.hidden).length;
      tray.hidden = chips === 0;
      tray.classList.toggle('is-two', chips > 1);
    }
    async function unpin() {
      const why = await pin('');
      if (why) cx.tray.note(why);
    }

    function start(context) {
      cx = context;
      env = cx.env;
      shownFor = undefined;
      env.on(env.win, 'naota:sessions-changed', (e) => {
        const sid = sidNow() || null;
        if (sid && pending && sid !== shownFor) pending = null; // an existing chat was opened
        if (sid !== shownFor || (e.detail && e.detail.reason === 'open')) refresh();
      });
      env.on(env.win, 'naota:i18n', chip);
      env.on(env.win, 'resize', chip);
      refresh();
    }

    return {
      start, claimPending, current, refresh, pin, panelFor,
      panel: (frame, o) => panelFor(chatHost)(frame, o),
      name: () => { const f = current(); return f ? base.cut(f.name, HINT) : ''; },
      // That first message came back to the box: the chat is empty again, the choice stays.
      unclaim(sid) { if (claimed && claimed.sid === sid) { pending = claimed.pending; state = null; claimed = null; shownFor = null; changed(); } },
      dropPending() { if (pending) { pending = null; changed(); } },
    };
  }

  return { createFolder };
});
