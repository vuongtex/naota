// Key form described by the server: the page draws the boxes it is told about, loads the lists,
// and hands back one JSON string. Used when adding and when editing an account.
(function (root) {
  'use strict';
  const kit = root.InboxKit || require('./inbox_kit.js');
  const { esc, same, patch } = kit;

  const KEY_BYTES = 32; // shown as 64 hexadecimal characters
  const str = (v) => (v === null || v === undefined ? '' : String(v));
  const capital = (s) => s.charAt(0).toUpperCase() + s.slice(1);

  // o: {el, channel, channels, account | null, onParams(), goConnections()}
  function createTokenForm(k, ports, o) {
    const { t, T, btn } = k;
    const life = kit.scope();
    const fields = o.channel.token_form.fields || [];
    const params = Object.values(o.channel.token_form.webhook_params || {});
    const states = {};
    let alive = true;
    let touched = false; // the owner did something: only then a saved key is replaced
    let typed = false; // the owner wrote in a box: an arriving list must not choose over it
    let ack = '';

    const byKey = (key) => fields.find((f) => f.key === key);
    const value = (key) => (states[key] ? states[key].value.trim() : '');
    const isList = (f) => f.type === 'select';
    const roots = (f) => (f.options && f.options.from) || [];
    const hidden = (f) => !!(f.hidden_when && value(f.hidden_when));

    function initial(f) {
      const a = o.account;
      if (!a || !f.initial || f.type === 'password') return '';
      return f.initial === 'external_id' ? str(a.external_id) : str((a.meta || {})[f.initial.replace(/^meta\./, '')]);
    }

    for (const f of fields) {
      const v = initial(f);
      states[f.key] = { value: v, saved: v, rows: [], own: false, note: '', shown: false, seq: 0 };
    }

    // ---- networks already served by a built-in channel ----
    const rowOf = (f, v) => states[f.key].rows.find((r) => v !== '' && same(r[f.options.value], v));
    const networkOf = (f, row) => (f.options.network && row ? str(row[f.options.network]).trim().toLowerCase() : '');
    const servedBy = (net) => (net ? (o.channels || []).find((c) => !c.pack && !same(c.id, o.channel.id)
      && (c.networks || []).some((n) => str(n).toLowerCase() === net)) : null);

    function clash() {
      for (const f of fields) {
        if (!isList(f) || !f.options || hidden(f)) continue;
        const s = states[f.key];
        if (s.saved && same(s.value, s.saved)) continue; // it was accepted when it was first connected
        const net = networkOf(f, rowOf(f, s.value));
        const channel = servedBy(net);
        if (channel) return { f, net, channel };
      }
      return null;
    }

    // ---- drawing ----
    function rowText(f, row) {
      const words = f.options.label ? f.options.label.replace(/\{([^{}]+)\}/g, (_, name) => str(row[name])) : str(row[f.options.value]);
      const other = servedBy(networkOf(f, row));
      return words + (other ? ' · ' + t('ht.dup_option', { channel: other.nhan }) : '');
    }

    function inputHtml(f, s, id) {
      const secret = f.type === 'password';
      return `<input id="${id}" type="text"${secret ? ` data-secret="${s.shown ? 'shown' : ''}"` : ''} autocomplete="off" autocapitalize="off" spellcheck="false" value="${esc(s.value)}">`;
    }

    function selectHtml(f, s, id) {
      const op = f.options || {};
      const on = rowOf(f, s.value);
      return `<select id="${id}"><option value="">${esc(op.empty || t('ht.form_choose'))}</option>`
        + s.rows.map((r) => `<option value="${esc(r[op.value])}"${r === on ? ' selected' : ''}>${esc(rowText(f, r))}</option>`).join('') + '</select>'
        + (roots(f).length ? btn('s-btn-ghost', { text: op.button || t('ht.form_load'), attrs: 'data-load="1"' }) : '')
        + (op.open_connections ? btn('s-btn-ghost', { icon: 'plug', text: t('ht.mo_ket_noi'), attrs: 'data-conn="1"' }) : '');
    }

    function clashHtml(c) {
      const net = capital(c.net);
      return `<div class="hthoai-dup" role="alert"><div class="hthoai-dup-tde">${T('ht.dup_title', { network: net, channel: c.channel.nhan })}</div><div>${T('ht.dup_body')}</div>`
        + `<label class="hthoai-dup-nhan4"><input type="checkbox" data-ack="${esc(c.net)}"${ack === c.net ? ' checked' : ''}> ${T('ht.dup_ack', { network: net })}</label></div>`;
    }

    function fieldHtml(f, c) {
      const s = states[f.key];
      const id = 'htF_' + esc(f.key);
      const hint = f.hint ? k.info('form-' + o.channel.id + '-' + f.key, str(f.hint)) : null;
      const note = (words) => `<div class="bot-nhac" role="status"${words ? '' : ' hidden'}>${esc(words)}</div>`;
      let part;
      if (isList(f)) part = `<div class="bot-hang">${selectHtml(f, s, id)}</div>${note(s.note)}`;
      else if (f.generate) {
        part = `<div class="bot-hang">${inputHtml(f, s, id)}${btn('s-btn-ghost', { text: t('ht.form_generate'), attrs: 'data-gen="1"' })}`
          + btn('s-btn-ghost', { text: t('ht.form_copy'), attrs: 'data-copy="1"' }) + `</div>${note(s.note)}`;
      } else part = inputHtml(f, s, id);
      return `<div class="hthoai-ftk" data-k="${esc(f.key)}" data-key="${esc(f.key)}"${hidden(f) ? ' hidden' : ''}><label for="${id}">${esc(f.label)}</label>`
        + (hint ? hint.button + hint.panel : '') + part + (c && c.f === f ? clashHtml(c) : '') + '</div>';
    }

    const paint = kit.painter(() => (alive ? o.el : null), () => {
      const c = clash();
      if (!c || ack !== c.net) ack = '';
      patch(o.el, fields.map((f) => fieldHtml(f, c)).join(''));
    });

    // ---- values and what hangs on them ----
    // `byOwner` false: a list answered. Lists that depend on a changed box are stale at once.
    function set(key, v, seen) {
      const s = states[key];
      const been = seen || new Set();
      if (!s || been.has(key) || s.value === v) return;
      been.add(key);
      s.value = v;
      if (params.includes(key) && o.onParams) o.onParams();
      for (const f of fields) if (f.key !== key && v.trim() && f.hidden_when === key) set(f.key, '', been);
      for (const f of fields) {
        if (!isList(f) || !roots(f).includes(key)) continue;
        const child = states[f.key];
        child.seq++;
        child.rows = [];
        child.note = '';
        child.own = false;
        set(f.key, '', been);
        if (isList(byKey(key))) load(f, false);
      }
    }

    function choose(f, v) {
      set(f.key, v);
      const row = rowOf(f, v);
      for (const [to, from] of Object.entries((row && f.options.fill) || {})) if (str(row[from]) !== '') set(to, str(row[from]));
    }

    async function load(f, pressed) {
      const s = states[f.key];
      const op = f.options || {};
      const seq = ++s.seq;
      s.rows = [];
      s.note = '';
      const form = {};
      for (const r of roots(f)) if (value(r)) form[r] = value(r);
      if (!op.url || (roots(f).length && !Object.keys(form).length)) { paint(); return; }
      s.note = t('ht.form_loading');
      paint();
      let rows = null;
      let words = '';
      try {
        const r = await (roots(f).length ? k.post(op.url, form) : ports.api(op.url)); // a key never goes in the address
        rows = Array.isArray(r[op.list]) ? r[op.list] : [];
      } catch (e) { words = k.why(e); }
      if (!alive || seq !== s.seq) return;
      s.note = rows && !rows.length ? t('ht.form_empty') : words;
      if (rows) {
        s.rows = rows;
        // A saved choice comes back even after its key was pasted again; one that is gone
        // from the list is not replaced by a guess.
        const wish = s.value || (s.own ? '' : s.saved);
        if (wish && rowOf(f, wish)) { if (!s.value) set(f.key, wish); } else if (s.value) set(f.key, '');
        if (!s.value && !o.account && op.auto_single && rows.length === 1 && (pressed || !typed) && !hidden(f)
          && !servedBy(networkOf(f, rows[0]))) choose(f, str(rows[0][op.value]));
        // A saved choice in a parent list opens the lists below it.
        for (const c of fields) if (s.value && isList(c) && roots(c).includes(f.key) && !states[c.key].rows.length && !states[c.key].note) load(c, false);
      } else if (s.value !== s.saved) set(f.key, ''); // nothing invisible may be sent
      paint();
    }

    function generate(f) {
      const s = states[f.key];
      touched = true;
      typed = true;
      s.shown = true;
      set(f.key, [...ports.randomBytes(KEY_BYTES)].map((b) => b.toString(16).padStart(2, '0')).join(''));
      s.note = t('ht.form_generated');
      paint();
    }

    async function copy(f) {
      const s = states[f.key];
      if (!s.value) s.note = t('ht.form_nothing_to_copy');
      else if (await k.copy(s.value)) s.note = t('ht.form_copied');
      else {
        s.shown = true;
        s.note = t('ht.form_copy_by_hand');
        paint();
        const x = alive && o.el.querySelector(`[data-k="${f.key}"] input`);
        if (x) { x.focus(); x.select(); }
        return;
      }
      paint();
    }

    const fieldAt = (node) => { const w = node.closest('.hthoai-ftk'); return w && byKey(w.getAttribute('data-k')); };

    life.on(o.el, 'click', (e) => {
      const b = e.target.closest('button');
      const f = b && fieldAt(b);
      if (!f) return;
      if (b.hasAttribute('data-load')) load(f, true);
      else if (b.hasAttribute('data-conn')) o.goConnections();
      else if (b.hasAttribute('data-gen')) generate(f);
      else if (b.hasAttribute('data-copy')) copy(f);
    });
    life.on(o.el, 'input', (e) => {
      const f = fieldAt(e.target);
      if (!f || isList(f) || e.target.type === 'checkbox') return;
      touched = true;
      typed = true;
      set(f.key, e.target.value);
      paint();
    });
    life.on(o.el, 'change', (e) => {
      const f = fieldAt(e.target);
      if (!f) return;
      if (e.target.hasAttribute('data-ack')) ack = e.target.checked ? e.target.getAttribute('data-ack') : '';
      else if (isList(f)) {
        touched = true;
        states[f.key].own = true;
        choose(f, e.target.value);
      }
      paint();
    });

    paint();
    // A list whose parent holds a saved value can load right away.
    for (const f of fields) if (isList(f) && (!roots(f).length || roots(f).some((r) => value(r) && !isList(byKey(r) || {})))) load(f, false);

    return {
      // The key as one JSON string; empty when nothing was filled in, or nothing was changed.
      key(all) {
        if (o.account && !touched && !all) return '';
        const out = {};
        for (const f of fields) if (f.send && !hidden(f) && value(f.key)) out[f.key] = value(f.key);
        return Object.keys(out).length ? JSON.stringify(out) : '';
      },
      // A sentence to show, or '' when the form may be saved.
      problem() {
        if (o.account && !touched) return '';
        const missing = fields.filter((f) => !hidden(f) && !value(f.key) && (f.required || (f.required_unless && !value(f.required_unless))));
        if (missing.length) return t('ht.form_missing', { fields: missing.map((f) => f.label).join(', ') });
        const c = clash();
        return c && ack !== c.net ? t('ht.dup_need_ack') : '';
      },
      ack() { const c = clash(); return c && ack === c.net ? c.net : ''; },
      value,
      dispose() { alive = false; life.dispose(); for (const key of Object.keys(states)) delete states[key]; },
    };
  }

  const api = { createTokenForm };
  root.ChannelTokenForm = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
