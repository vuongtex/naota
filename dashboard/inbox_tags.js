// Tags of one conversation: the row of chips and the box that ticks, creates, edits and deletes tags.
(function (root) {
  'use strict';
  const kit = root.InboxKit || require('./inbox_kit.js');
  const { esc, same, gate, convPath } = kit;

  const COLORS = ['gray', 'red', 'orange', 'yellow', 'green', 'teal', 'blue', 'purple', 'pink'];
  const NAME_MAX = 40;
  const HEAD_MAX = 3;
  const color = (c) => (COLORS.includes(c) ? c : 'gray');

  // ports.headTagsOwned: the host draws the tags of the chat header itself.
  // ctx: {k, ports, conv(), setTags(id, tags), paint(), root()}
  function createTags(ctx) {
    const { k, ports } = ctx;
    const { t, T, ic, btn } = k;
    const works = gate();
    let open = false;
    let err = '';
    let fresh = { name: '', color: 'green' };
    let edit = null; // {id, name, color}
    let ticks = Promise.resolve();

    const all = () => ports.tags() || [];
    const mine = (conv) => (conv && conv.tags) || [];
    const byId = (id) => all().find((g) => same(g.id, id));
    const find = (sel) => { const r = ctx.root(); return r && r.querySelector(sel); };
    const focusOn = (sel) => { const el = find(sel); if (el) kit.focusEnd(el); };

    function swatches(chosen) {
      return `<span class="ht-sws" role="group" aria-label="${T('ht.tag_colors')}">` + COLORS.map((c, i) => btn(
        'hthoai-cong' + (c === chosen ? ' on' : ''),
        { text: '', label: t('ht.tag_color', { n: i + 1 }), attrs: `data-c="${c}" aria-pressed="${c === chosen}"` },
      )).join('') + '</span>';
    }

    function line(g, has) {
      if (edit && same(edit.id, g.id)) {
        const busy = works.has('edit');
        return `<div class="hthoai-tagpop-sua" data-id="${esc(g.id)}" data-key="tag-edit">`
          + `<input class="ht-tagpop-ename" maxlength="${NAME_MAX}" aria-label="${T('ht.tag_name')}" value="${esc(edit.name)}">`
          + swatches(edit.color) + '<span class="hthoai-tagpop-eacts">'
          + btn('s-btn ht-tag-save', { text: t('common.save'), off: busy })
          + btn('s-btn-ghost ht-tag-cancel', { text: t('common.cancel') })
          + btn('s-btn-ghost hthoai-nhan-xoa2', { icon: 'trash-2', text: t('common.delete'), off: busy })
          + '</span></div>';
      }
      const id = `data-id="${esc(g.id)}"`;
      return `<div class="hthoai-tagpop-hang" data-key="tag-${esc(g.id)}">`
        + `<button type="button" class="hthoai-nhan-chon${has ? ' on' : ''}" ${id} aria-pressed="${has}"${works.has('t' + g.id) ? ' disabled' : ''}>`
        + `<span class="hthoai-nhan-kiem">${has ? ic('check') : ''}</span>${ports.tagHtml(g)}</button>`
        + btn('s-btn-ghost hthoai-nhan-sua', { icon: 'pencil', label: t('ht.tag_edit', { name: g.name }), attrs: id }) + '</div>';
    }

    function box(conv) {
      const has = new Set(mine(conv).map((g) => String(g.id)));
      const hint = k.info('tags', t('ht.tag_info'));
      const list = all();
      return `<div class="hthoai-tagpop" role="dialog" aria-label="${T('ht.tag_title')}">`
        + `<div class="hthoai-tagpop-dauh"><b>${T('ht.tag_title')}</b>${hint.button}`
        + btn('hthoai-nhan-dong', { icon: 'x', label: t('common.close') }) + '</div>' + hint.panel
        + (list.length ? '<div class="hthoai-tagpop-ds">' + list.map((g) => line(g, has.has(String(g.id)))).join('') + '</div>'
          : `<div class="hthoai-tagpop-khong">${T('ht.tag_none')}</div>`)
        + `<div class="hthoai-tagpop-moi"><input class="ht-tagpop-nname" maxlength="${NAME_MAX}" placeholder="${T('ht.tag_new_ph')}"`
        + ` aria-label="${T('ht.tag_new_ph')}" value="${esc(fresh.name)}">` + swatches(fresh.color)
        + btn('s-btn hthoai-nhan-tao', { icon: 'plus', text: t('ht.tag_add'), off: works.has('new') }) + '</div>'
        + (err ? `<div class="hthoai-tagpop-loi" role="alert">${ic('triangle-alert')} <span>${esc(err)}</span></div>` : '')
        + '</div>';
    }

    function html(conv) {
      return '<div class="hthoai-tagrow">' + mine(conv).map((g) => `<span class="hthoai-nhan hthoai-nhan-bat2" data-c="${color(g.color)}"`
        + ` title="${esc(g.name)}" data-key="chip-${esc(g.id)}"><span class="hthoai-nhan-ten">${esc(g.name)}</span>`
        + btn('hthoai-nhan-x', {
          icon: 'x', label: t('ht.tag_remove', { name: g.name }), attrs: `data-id="${esc(g.id)}"`, off: works.has('t' + g.id),
        }) + '</span>').join('')
        + btn('hthoai-nhan-them2' + (open ? ' on' : ''), { icon: 'tag', text: t('ht.tag_btn'), span: true, attrs: `aria-expanded="${open}"` })
        + (open ? box(conv) : '') + '</div>';
    }

    // The chat header shows the first few tags; it is patched here so the chat need not redraw.
    function paintHead(conv) {
      if (ports.headTagsOwned) return;
      const frame = ports.chatFrame && ports.chatFrame();
      const spot = frame && frame.querySelector('.hthu-htags');
      if (!spot) return;
      for (const n of [...spot.querySelectorAll('.hthoai-nhan, .hthoai-nhan-them')]) n.remove();
      const add = spot.querySelector('.hthu-htag-them2');
      const chips = ports.tagsHtml(mine(conv), HEAD_MAX);
      if (add) add.insertAdjacentHTML('beforebegin', chips);
      else spot.insertAdjacentHTML('beforeend', chips);
    }

    function fail(e) {
      const words = k.why(e);
      if (open) err = words;
      else k.toast(words);
    }

    // Answers carry the whole list of the conversation, so presses are sent one after the other.
    function setTag(conv, id, on) {
      const send = async () => {
        const had = mine(conv).some((g) => same(g.id, id));
        const r = await k.post(convPath(conv.id, '/tags'), { tag_id: id, on: on ? '1' : '0' });
        const tags = r.tags || [];
        const has = tags.some((g) => same(g.id, id));
        if (had !== has) {
          ports.onTagList(all().map((g) => (same(g.id, id) ? { ...g, count: Math.max(0, (g.count || 0) + (has ? 1 : -1)) } : g)));
        }
        ctx.setTags(conv.id, tags);
      };
      return works.run('t' + id, () => {
        ctx.paint();
        const p = ticks.then(send);
        ticks = p.catch(() => {});
        return p;
      });
    }

    async function toggle(id, on) {
      const conv = ctx.conv();
      err = '';
      try { await setTag(conv, id, on); } catch (e) { fail(e); }
      ctx.paint();
    }

    function create() {
      const name = fresh.name.trim();
      if (!name) { err = t('ht.tag_need_name'); ctx.paint(); focusOn('.ht-tagpop-nname'); return undefined; }
      const conv = ctx.conv();
      return works.run('new', async () => {
        err = '';
        ctx.paint();
        try {
          const r = await k.post('/conversations/tags', { name, color: fresh.color });
          ports.onTagList(r.tags || []);
          fresh.name = '';
          await setTag(conv, r.tag.id, true);
        } catch (e) { fail(e); }
      }).then(() => { ctx.paint(); if (open) focusOn('.ht-tagpop-nname'); });
    }

    // A renamed, recoloured or deleted tag must show at once on the open conversation.
    function applyList(list) {
      ports.onTagList(list);
      const conv = ctx.conv();
      if (!conv) return;
      const now = mine(conv).map((g) => list.find((x) => same(x.id, g.id))).filter(Boolean)
        .map((g) => ({ id: g.id, name: g.name, color: g.color }));
      ctx.setTags(conv.id, now);
    }

    function save() {
      const name = edit.name.trim();
      if (!name) { err = t('ht.tag_need_name'); ctx.paint(); focusOn('.ht-tagpop-ename'); return undefined; }
      const { id, color: c } = edit;
      return change(id, () => k.post('/conversations/tags/' + encodeURIComponent(id), { name, color: c }));
    }

    async function remove() {
      const { id } = edit;
      if (works.has('ask')) return;
      const g = byId(id) || edit;
      const yes = await works.run('ask', () => k.ask(t('ht.tag_del_confirm', { name: g.name, n: g.count || 0 })));
      if (yes) await change(id, () => ports.api('/conversations/tags/' + encodeURIComponent(id), { method: 'DELETE' }));
    }

    function change(id, send) {
      return works.run('edit', async () => {
        err = '';
        ctx.paint();
        let done = false;
        try {
          applyList((await send()).tags || []);
          if (edit && same(edit.id, id)) edit = null;
          done = true;
        } catch (e) { fail(e); }
        return done;
      }).then((done) => {
        ctx.paint();
        if (done && open) focusOn(byId(id) ? `.hthoai-nhan-sua[data-id="${id}"]` : '.ht-tagpop-nname');
      });
    }

    function show(o) {
      open = true;
      err = '';
      ctx.paint();
      if (o && o.focusNew) focusOn('.ht-tagpop-nname');
    }

    function close(back) {
      if (!open) return;
      open = false;
      err = '';
      edit = null;
      ctx.paint();
      if (back) focusOn('.hthoai-nhan-them2');
    }

    function escape() {
      if (!open) return false;
      close(true);
      return true;
    }

    return {
      html, show, close, escape, paintHead,
      reset() { open = false; err = ''; edit = null; fresh = { name: '', color: 'green' }; },
      click(b) {
        const id = b.getAttribute('data-id');
        const is = (c) => b.classList.contains(c);
        if (is('hthoai-nhan-x')) toggle(id, false);
        else if (is('hthoai-nhan-them2')) { if (open) close(true); else show(); }
        else if (is('hthoai-nhan-dong')) close(true);
        else if (is('hthoai-nhan-chon')) toggle(id, b.getAttribute('aria-pressed') !== 'true');
        else if (is('hthoai-nhan-sua')) {
          const g = byId(id);
          if (g) { edit = { id: g.id, name: g.name, color: color(g.color) }; err = ''; ctx.paint(); focusOn('.ht-tagpop-ename'); }
        } else if (is('hthoai-cong')) {
          (b.closest('.hthoai-tagpop-sua') ? edit : fresh).color = color(b.getAttribute('data-c'));
          ctx.paint();
        } else if (is('hthoai-nhan-tao')) create();
        else if (is('ht-tag-save')) save();
        else if (is('ht-tag-cancel')) {
          const was = edit.id;
          edit = null;
          err = '';
          ctx.paint();
          focusOn(`.hthoai-nhan-sua[data-id="${was}"]`);
        } else if (is('hthoai-nhan-xoa2')) remove();
        else return false;
        return true;
      },
      input(el) {
        if (el.classList.contains('ht-tagpop-nname')) fresh.name = el.value;
        else if (el.classList.contains('ht-tagpop-ename') && edit) edit.name = el.value;
        else return false;
        return true;
      },
      key(e) {
        if (!open || !e.target.closest('.hthoai-tagrow')) return false;
        if (e.key === 'Escape' && !kit.isComposing(e)) { e.preventDefault(); e.stopPropagation(); return escape(); }
        if (!kit.isEnter(e)) return false;
        const cl = e.target.classList;
        if (cl.contains('ht-tagpop-nname')) { e.preventDefault(); create(); } else if (cl.contains('ht-tagpop-ename')) { e.preventDefault(); save(); } else return false;
        return true;
      },
      // Runs on press, before any click handler can replace what was pressed.
      pressed(target) { if (open && !(target.closest && target.closest('.hthoai-tagrow'))) close(false); },
    };
  }

  const api = { createTags, COLORS, tagColor: color };
  root.InboxTags = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
