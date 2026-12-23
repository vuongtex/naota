// Draft order of one conversation: filled in by the assistant, corrected and approved by the owner,
// then pushed to the sales software. Nothing here ever writes to the customer.
(function (root) {
  'use strict';
  const kit = root.InboxKit || require('./inbox_kit.js');
  const { esc, convPath } = kit;

  const FIELDS = [['name', 80], ['phone', 20], ['address', 300], ['note', 300]];
  const ITEM_MAX = 160;
  const ITEMS = 20;
  const QTY_MAX = 9999;
  const text = (v) => (v === null || v === undefined ? '' : String(v));

  function quantity(v) {
    const n = parseInt(v, 10);
    return n >= 1 ? Math.min(n, QTY_MAX) : 1;
  }

  // ctx: {k, ports, conv(), got(id, body), paint(), root(), reread(id), isOpen(id)}
  function createOrder(ctx) {
    const { k } = ctx;
    const { t, T, ic, btn } = k;
    const edits = new Map(); // conv id -> {sig, fields: {name: text}, items: null | [...]}
    const running = new Map(); // conv id -> action
    const previews = new Map(); // conv id -> {sig, tool, tools, rows, missing}
    const held = new Set(); // conv ids whose last push went wrong and were not read back yet
    let serial = 0;
    const marks = new Map(); // conv id -> number of the preview wanted last

    const sheetOf = (conv) => {
      const d = conv && conv.metadata && conv.metadata.order_draft;
      return d && Array.isArray(d.items) && d.items.length ? d : null;
    };
    const sigOf = (d) => `${d.status || ''}|${d.made_at || ''}`;
    const orderId = (d) => (d.pos && d.pos.order_id) || '';

    function editOf(conv, d, make) {
      const id = String(conv.id);
      let ed = edits.get(id);
      if (ed && ed.sig !== sigOf(d)) { edits.delete(id); ed = null; }
      if (!ed && make) edits.set(id, ed = { sig: sigOf(d), fields: {}, items: null });
      return ed;
    }

    // The sheet as it stands in the boxes, each value next to what the server had there.
    function shown(conv, d) {
      const ed = editOf(conv, d);
      return {
        fields: FIELDS.map(([f, max]) => {
          const old = (d.fields && d.fields[f]) || {};
          const typed = ed && ed.fields[f] !== undefined;
          return { f, max, old, value: typed ? ed.fields[f] : text(old.value) };
        }),
        items: (ed && ed.items) || d.items.map((o, i) => ({ uid: 's' + i, name: text(o.name), qty: text(o.qty || 1), old: o })),
      };
    }

    function collect(view) {
      const out = {};
      for (const x of view.fields) out[x.f] = x.value.trim();
      out.items = view.items.map((x) => ({ name: x.name.trim(), qty: quantity(x.qty) })).filter((x) => x.name);
      return out;
    }

    const original = (d) => JSON.stringify(collect({
      fields: FIELDS.map(([f]) => ({ f, value: text(((d.fields && d.fields[f]) || {}).value) })),
      items: d.items.map((o) => ({ name: text(o.name), qty: text(o.qty || 1) })),
    }));
    const dirty = (conv, d) => !!editOf(conv, d) && JSON.stringify(collect(shown(conv, d))) !== original(d);

    // A quote may only stand under the very value the customer said.
    function origin(old, touched) {
      let words = '';
      if (touched || (old && old.edited)) words = T('ib.od_edited');
      else if (old && old.from_contact) words = T('ib.od_from_contact');
      else if (old && old.quote) {
        words = T(old.who === 'customer' ? 'ib.od_said_customer' : 'ib.od_said_shop') + ` <q>${esc(old.quote)}</q>`;
      }
      return words ? `<p class="hthu-nhac od-src">${words}</p>` : '';
    }

    function fieldHtml(x) {
      const id = 'ibOd_' + x.f;
      const at = `id="${id}" data-od="${x.f}" maxlength="${x.max}"`;
      const box = x.f === 'name' || x.f === 'phone'
        ? `<input ${x.f === 'phone' ? 'type="tel" inputmode="tel"' : 'type="text"'} ${at} autocomplete="off" value="${esc(x.value)}">`
        : `<textarea rows="2" ${at}>\n${esc(x.value)}</textarea>`;
      return `<div class="hthu-fld" data-key="od-${x.f}"><label for="${id}">${T('ib.od_f_' + x.f)}</label>${box}`
        + origin(x.old, x.value.trim() !== text(x.old.value).trim()) + '</div>';
    }

    function itemHtml(x) {
      const touched = x.old ? x.name.trim() !== text(x.old.name).trim() || quantity(x.qty) !== quantity(x.old.qty) : !!x.name.trim();
      const at = `data-uid="${x.uid}"`;
      return `<li data-key="od-${x.uid}"><div class="od-item"><input type="text" class="od-name" maxlength="${ITEM_MAX}" ${at} aria-label="${T('ib.od_item')}" value="${esc(x.name)}">`
        + `<input type="number" class="od-qty" inputmode="numeric" min="1" max="${QTY_MAX}" ${at} aria-label="${T('ib.od_qty')}" value="${esc(x.qty)}">`
        + btn('s-btn-ghost hthu-rule-x od-rm', { icon: 'x', label: t('ib.od_item_rm'), attrs: at }) + '</div>' + origin(x.old, touched) + '</li>';
    }

    function posHtml(conv, d, changed) {
      if (orderId(d)) return `<p class="od-ok">${ic('check')} ${T('ib.od_pos_done', { id: orderId(d) })}</p>`;
      if (d.status !== 'approved' || changed) return '';
      const id = String(conv.id);
      const run = running.get(id);
      const last = d.pos_try || {};
      let out = '';
      if (last.result === 'unsure') out = `<p class="od-warn">${T('ib.od_pos_unsure')}</p>`;
      else if (last.result === 'refused') out = `<p class="od-warn">${T('ib.od_pos_refused', { detail: text(last.detail) })}</p>`;
      if (held.has(id)) return out;
      const pv = previews.get(id);
      if (!pv || pv.sig !== sigOf(d) + d.approved_at) {
        return out + '<div class="od-acts" data-key="od-step1">'
          + btn('s-btn od-pos', { icon: 'send', text: t('ib.od_pos'), off: !!run, busy: run === 'pos_preview' }) + '</div>';
      }
      const tools = (pv.tools || []).map((x) => (x && typeof x === 'object' ? { v: text(x.id), n: text(x.name || x.label || x.id) } : { v: text(x), n: text(x) }));
      const missing = pv.missing || [];
      const name = (tools.find((x) => x.v === text(pv.tool)) || { n: pv.tool }).n;
      out += '<div class="od-pos-box">';
      if (tools.length > 1) {
        out += `<div class="hthu-fld"><label for="ibOdTool">${T('ib.od_pos_tool')}</label><select id="ibOdTool" class="od-pos-tool"${run ? ' disabled' : ''}>`
          + tools.map((x) => `<option value="${esc(x.v)}"${x.v === text(pv.want) ? ' selected' : ''}>${esc(x.n)}</option>`).join('') + '</select></div>';
      }
      out += `<p class="hthu-nhac">${T('ib.od_pos_head', { tool: name })}</p><ul class="od-pos-rows">`
        + (pv.rows || []).map((r) => `<li><span class="od-pos-k">${esc(r.key)}</span> ${esc(r.value)}</li>`).join('') + '</ul>'
        + (missing.length ? `<p class="od-warn">${T('ib.od_pos_missing', { fields: missing.join(', ') })}</p>` : '')
        + '<div class="od-acts">'
        + (missing.length ? '' : btn('s-btn od-pos-send', { icon: 'send', text: t('ib.od_pos_send'), off: !!run, busy: run === 'pos_push' }))
        + btn('s-btn-ghost od-pos-cancel', { text: t('ib.od_pos_cancel'), off: run === 'pos_push' }) + '</div></div>';
      return out;
    }

    function html(conv) {
      const d = sheetOf(conv);
      const run = running.get(String(conv.id));
      const hint = k.info('order', t('ib.od_info'));
      const make = (cls, label) => btn(cls + ' od-make', {
        icon: 'sparkles', busy: run === 'make', off: !!run, text: t(run === 'make' ? 'ib.od_making' : label),
      });
      let out = `<div class="hthu-sec ib-od" data-key="order"><h4>${ic('file-text')} <span>${T('ib.od_title')}</span> ${hint.button}</h4>${hint.panel}`;
      if (!d) return out + make('s-btn', 'ib.od_make') + '</div>';
      const view = shown(conv, d);
      const changed = dirty(conv, d);
      const settled = d.status === 'approved' || d.status === 'pushed';
      out += settled ? `<p class="od-ok">${ic('check')} ${T('ib.od_approved', { time: k.time(d.approved_at) })}</p>`
        : `<p class="hthu-nhac">${T(d.auto ? 'ib.od_made_auto' : 'ib.od_made', { time: k.time(d.made_at) })}</p>`;
      out += posHtml(conv, d, changed) + view.fields.map(fieldHtml).join('')
        + `<div class="hthu-fld" data-key="od-items"><label>${T('ib.od_items')}</label><ul class="od-items">${view.items.map(itemHtml).join('')}</ul>`
        + btn('hthu-lk od-add', { icon: 'plus', text: t('ib.od_item_add'), off: view.items.length >= ITEMS }) + '</div>'
        + '<div class="od-acts" data-key="od-last">'
        + (!orderId(d) && (!settled || changed) ? btn('s-btn od-approve', { icon: 'check', text: t('ib.od_approve'), off: !!run, busy: run === 'approve' }) : '')
        + btn('s-btn-ghost od-copy', { text: t('ib.od_copy') }) + make('s-btn-ghost', 'ib.od_remake')
        + btn('s-btn-ghost od-drop', { icon: 'trash-2', label: t('ib.od_drop'), off: !!run, busy: run === 'discard' });
      return out + '</div></div>';
    }

    // One action per sheet at a time; the owner may walk to another conversation meanwhile.
    async function act(conv, action, form, after) {
      const id = String(conv.id);
      if (running.has(id)) return;
      running.set(id, action);
      ctx.paint();
      try {
        const r = await k.post(convPath(conv.id, '/order-draft'), { action, ...form });
        after(r || {});
      } catch (e) {
        k.toast(k.why(e));
        if (action === 'pos_push') {
          previews.delete(id);
          held.add(id);
          readBack(id);
        } else if (action === 'pos_preview') previews.delete(id);
      } finally {
        running.delete(id);
        ctx.paint();
      }
    }

    // A failed push may still have made the order: no second offer until the truth is read.
    async function readBack(id) {
      if (await ctx.reread(id)) { held.delete(id); ctx.paint(); }
    }

    const say = (id, words) => { if (ctx.isOpen(id)) k.toast(words); };

    function approve(conv, d) {
      const sent = JSON.stringify(collect(shown(conv, d)));
      act(conv, 'approve', { fields: sent }, (r) => {
        const id = String(conv.id);
        const ed = edits.get(id);
        const now = r.conversation && sheetOf(r.conversation);
        // Words typed while the answer was on its way stay, as a change to the approved sheet.
        if (ed && now && JSON.stringify(collect(shown(conv, d))) !== sent) ed.sig = sigOf(now);
        else edits.delete(id);
        previews.delete(id);
        ctx.got(conv.id, r);
        say(conv.id, t('ib.od_t_approved'));
      });
    }

    function preview(conv, d, tool) {
      const id = String(conv.id);
      const mark = (marks.get(id) || 0) + 1;
      marks.set(id, mark);
      const old = previews.get(id);
      if (old) old.want = tool;
      act(conv, 'pos_preview', { tool }, (r) => {
        if (mark !== marks.get(id)) return;
        previews.set(id, { ...r, want: r.tool, sig: sigOf(d) + d.approved_at });
      });
    }

    async function copy(conv, d) {
      const view = shown(conv, d);
      const lines = view.fields.filter((x) => x.value.trim()).map((x) => `${t('ib.od_f_' + x.f)}: ${x.value.trim()}`)
        .concat(collect(view).items.map((x) => `- ${x.name} x ${x.qty}`));
      k.toast(t((await k.copy(lines.join('\n'))) ? 'ib.od_copied' : 'ib.od_copy_fail'));
    }

    function itemsForEdit(conv, d) {
      const now = shown(conv, d).items;
      const ed = editOf(conv, d, true);
      if (!ed.items) ed.items = now.map((x) => ({ ...x }));
      return ed.items;
    }

    return {
      html,
      // Called whenever the conversation was refreshed from outside.
      refreshed(conv) { if (conv && held.has(String(conv.id)) && !running.has(String(conv.id))) readBack(String(conv.id)); },
      click(b, conv) {
        const is = (c) => b.classList.contains(c);
        const d = sheetOf(conv);
        if (is('od-make')) {
          act(conv, 'make', {}, (r) => {
            edits.delete(String(conv.id));
            ctx.got(conv.id, r);
            say(conv.id, r.dropped ? t('ib.od_t_made_drop', { n: r.dropped }) : t('ib.od_t_made'));
          });
        } else if (!d) return false;
        else if (is('od-add')) {
          const uid = 'a' + (++serial);
          itemsForEdit(conv, d).push({ uid, name: '', qty: '1', old: null });
          ctx.paint();
          kit.focusEnd(ctx.root().querySelector(`.od-name[data-uid="${uid}"]`));
        } else if (is('od-rm')) {
          const list = itemsForEdit(conv, d);
          list.splice(list.findIndex((x) => x.uid === b.getAttribute('data-uid')), 1);
          ctx.paint();
          ctx.root().querySelector('.od-add').focus();
        } else if (is('od-approve')) approve(conv, d);
        else if (is('od-copy')) copy(conv, d);
        else if (is('od-drop')) {
          act(conv, 'discard', {}, (r) => {
            edits.delete(String(conv.id));
            if (!r.conversation) r = { conversation: { ...conv, metadata: { ...conv.metadata, order_draft: null } } };
            ctx.got(conv.id, r);
            say(conv.id, t('ib.od_t_dropped'));
          });
        } else if (is('od-pos')) preview(conv, d, '');
        else if (is('od-pos-cancel')) {
          marks.delete(String(conv.id));
          previews.delete(String(conv.id));
          ctx.paint();
        } else if (is('od-pos-send')) {
          const pv = previews.get(String(conv.id));
          if (pv) {
            act(conv, 'pos_push', { tool: pv.tool }, (r) => {
              previews.delete(String(conv.id));
              ctx.got(conv.id, r);
              k.toast(t('ib.od_t_pushed', { id: r.order_id }));
            });
          }
        } else return false;
        return true;
      },
      input(el, conv) {
        const d = sheetOf(conv);
        const uid = el.getAttribute('data-uid');
        const f = el.getAttribute('data-od');
        if (!d || !(uid || f)) return false;
        if (f) editOf(conv, d, true).fields[f] = el.value;
        else itemsForEdit(conv, d).find((x) => x.uid === uid)[el.classList.contains('od-qty') ? 'qty' : 'name'] = el.value;
        ctx.paint();
        return true;
      },
      change(el, conv) {
        if (!el.classList.contains('od-pos-tool')) return false;
        preview(conv, sheetOf(conv), el.value);
        return true;
      },
    };
  }

  const api = { createOrder, quantity };
  root.InboxOrder = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
