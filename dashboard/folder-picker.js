/* The dialog that chooses any folder of the machine. */
(function (root, make) {
  const api = make();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaFolderPicker = api.createPicker();
})(typeof window !== 'undefined' ? window : globalThis, function () {
  'use strict';

  const START_NOTE = { brain: 'fp.start_brain', brains: 'fp.start_brains', home: 'fp.start_home', drive: 'fp.start_drive' };

  function createPicker() {
    let env = null;
    let now = null; // the open dialog

    function dong() {
      if (!now) return;
      const { modal, back } = now;
      now = null;
      modal.remove();
      if (back && back.isConnected && back.focus) back.focus();
    }

    /* o: {tieuDe, ghiChu, nhanDung, batDau, brain, demMd, chon(path) -> reason or ''} */
    function open(o) {
      if (!env) return;
      dong();
      const { h } = env;
      const me = { o: o || {}, here: '', asked: 0, back: env.doc.activeElement, typed: false };
      now = me;
      const field = h('input.fp-go', { type: 'text', autocomplete: 'off', spellcheck: 'false' });
      env.say(field, 'fp.path_ph', null, 'placeholder');
      env.say(field, 'fp.path_label', null, 'aria-label');
      const list = h('div.fm-list');
      const hint = h('div.fm-hint', { role: 'status' }, me.o.ghiChu || '');
      const use = h('button.fm-use', { type: 'button', disabled: true });
      if (me.o.nhanDung) use.textContent = me.o.nhanDung; else env.say(use, 'fp.use');
      const starts = h('button.fm-close', { type: 'button', sayTitle: 'fp.starts', onclick: () => showStarts() }, env.icon('house'));
      const close = h('button.fm-close', { type: 'button', sayTitle: 'fp.close', onclick: dong }, env.icon('x'));
      const title = h('span', null, env.svg('folder-open'), ' ', me.o.tieuDe || h('span', { say: 'fp.title' }));
      const box = h('div.thumuc-hop2', { role: 'dialog', 'aria-modal': 'true', tabindex: '-1', 'aria-label': me.o.tieuDe || env.t('fp.title') },
        h('div.fm-head', null, title, h('div.fp-nut', null, starts, close)),
        h('div.fm-path', null, field), list, h('div.fm-foot', null, hint, use));
      me.modal = h('div.hop-phu2.open', { id: 'fpModal' }, box);
      env.on(me.modal, 'click', (e) => { if (e.target === me.modal) dong(); });
      env.on(me.modal, 'keydown', (e) => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); dong(); } else if (e.key === 'Tab') trap(e); });

      function trap(e) {
        const stops = Array.from(box.querySelectorAll('button, input')).filter((x) => !x.disabled);
        const edge = e.shiftKey ? stops[0] : stops[stops.length - 1];
        if (env.doc.activeElement !== edge) return;
        e.preventDefault();
        (e.shiftKey ? stops[stops.length - 1] : stops[0]).focus();
      }
      const say = (text, bad) => { hint.textContent = text || ''; hint.classList.toggle('fm-hint-loi', Boolean(bad)); };
      const ready = () => { use.disabled = Boolean(me.busy) || !(field.value.trim() || me.here); };
      function row(name, o2) {
        const el = h('button.fm-row', { type: 'button', title: o2.title || null },
          h('span.fm-name', null, env.svg(o2.git ? 'folder-git' : o2.icon || 'folder'), ' ', name), o2.note ? h('span.fm-md', null, o2.note) : null);
        if (o2.up) el.classList.add('up');
        env.on(el, 'click', o2.go);
        return el;
      }
      const wait = () => { me.asked += 1; me.typed = false; say(env.t('common.loading')); return me.asked; };
      const mine = (n) => now === me && me.asked === n;
      // The keyboard stands on Use or the first row, never in the field by itself: on a
      // phone that would open the keys over the whole list.
      function fill(rows) {
        const at = env.doc.activeElement;
        const lost = at === env.doc.body || at === box;
        const had = list.contains(at);
        list.replaceChildren(...rows);
        const next = lost && !use.disabled ? use : rows[0] || (use.disabled ? box : use);
        if (lost || had) next.focus();
      }
      // What the owner is typing is never overwritten by an answer that arrives late.
      const setPath = (path) => { me.here = path; if (!me.typed) field.value = path; ready(); };

      async function showStarts() {
        const n = wait();
        const r = await env.http(`/browse/starts?brain=${encodeURIComponent(me.o.brain || '')}`);
        if (!mine(n)) return;
        const places = (r.ok && Array.isArray(r.body.diem) && r.body.diem) || [];
        if (!places.length) { go(''); return; }
        setPath('');
        say(me.o.ghiChu || env.t('fp.starts_note'));
        fill(places.map((p) => row(p.ten, { title: p.duong_dan, note: START_NOTE[p.ghi_chu] ? env.t(START_NOTE[p.ghi_chu]) : p.duong_dan, go: () => go(p.duong_dan) })));
      }
      async function go(path) {
        const n = wait();
        const r = await env.http(`/browse?md=${me.o.demMd ? 1 : 0}&path=${encodeURIComponent(path)}`);
        if (!mine(n)) return false;
        const b = r.body || {};
        if (!r.ok || b.error) {
          say(r.status === 0 ? env.t('app.err_net') : b.error || env.t('app.err_net'), true);
          return false;
        }
        const dirs = Array.isArray(b.dirs) ? b.dirs : [];
        say(dirs.length ? me.o.ghiChu || env.t('fp.pick') : env.t('fp.empty'));
        setPath(b.path || path);
        const rows = [];
        if (b.parent !== null && b.parent !== undefined) {
          rows.push(row(env.t('fp.up'), { up: true, icon: 'arrow-up', go: () => (b.parent === '' ? showStarts() : go(b.parent)) }));
        }
        dirs.forEach((d) => {
          const note = d.git ? env.t('fp.git') : me.o.demMd && d.md ? `${d.md} .md` : '';
          rows.push(row(d.name, { title: d.path, git: d.git, note, go: () => go(d.path) }));
        });
        fill(rows);
        return true;
      }
      // A path pasted and used right away counts, without pressing Enter first.
      async function choose() {
        const path = field.value.trim() || me.here;
        if (!path || me.busy) return;
        me.busy = true;
        ready();
        let why = '';
        try { why = typeof me.o.chon === 'function' ? await me.o.chon(path) : ''; } catch (e) { env.report('folder', e); why = env.t('app.err_net'); }
        if (now !== me) return;
        me.busy = false;
        ready();
        if (why) { say(String(why), true); use.focus(); } else dong();
      }
      env.on(field, 'input', () => { me.typed = true; ready(); });
      env.on(field, 'keydown', (e) => {
        if (e.key !== 'Enter' || e.isComposing || e.repeat) return;
        e.preventDefault();
        if (field.value.trim()) go(field.value.trim());
      });
      env.on(use, 'click', choose);
      env.doc.body.appendChild(me.modal);
      box.focus();
      if (me.o.batDau) go(me.o.batDau).then((ok) => { if (!ok && now === me && !me.typed) showStarts(); }); else showStarts();
    }

    return { start(e) { env = e; }, open, dong };
  }

  return { createPicker };
});
