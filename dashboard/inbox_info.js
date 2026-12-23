// Info face of the panel beside a conversation: who the customer is, notes, private rules,
// draft order, assistant settings, channel. Also the one notice line above the reply box.
(function (root) {
  'use strict';
  const kit = root.InboxKit || require('./inbox_kit.js');
  const { createTags } = root.InboxTags || require('./inbox_tags.js');
  const { createOrder } = root.InboxOrder || require('./inbox_order.js');
  const { esc, same, convPath, patch } = kit;

  const NOTE_MAX = 4000;
  const CONTACT_MAX = 120;
  const WAITS = [0, 5, 10, 30, 60];
  const WHEN = ['mention', 'auto', 'always'];
  const WHO = [['off', 'ib.i_off'], ['ai', 'ib.m_ai'], ['draft', 'ib.m_draft'], ['human', 'ib.m_human']];

  const str = (v) => (v === null || v === undefined ? '' : String(v));

  // Old conversations kept phone and email in the single `contact` box.
  function contactOf(conv) {
    const c = str(conv.contact).trim();
    const mail = c.includes('@');
    return { phone: mail ? '' : c, email: str(conv.email).trim() || (mail ? c : '') };
  }

  // The notice line of the reply box, shared by several parts of the inbox.
  // With `tell(words, isError)` the host shows the line itself: nothing is kept or drawn here.
  function createNotice(k, frameOf, tell) {
    let now = null;
    const html = () => (now ? `<div class="hthu-ghi${now.err ? ' err' : ''}" role="status">`
      + `${k.ic(now.err ? 'triangle-alert' : 'info')} <span>${esc(now.words)}</span></div>` : '');
    return {
      html,
      show(words, err) {
        if (tell) { tell(str(words), !!err); return; }
        now = words ? { words, err: !!err } : null;
        const frame = frameOf();
        const box = frame && frame.querySelector('.hthoai-compose');
        if (!box) return;
        for (const n of [...box.querySelectorAll('.hthu-ghi')]) n.remove();
        if (now) box.insertAdjacentHTML('afterbegin', html());
      },
    };
  }

  function createInfoPanel(ports) {
    const k = kit.create(ports);
    const { t, T, ic, btn } = k;
    const works = kit.gate();
    const notes = new Map(); // conv id -> {text, base, again}
    let frame = null;
    let conv = null;
    let life = null;
    let edits = {}; // 'phone' | 'email' -> {v, busy}
    let picks = {}; // setting -> value on its way to the server

    const chatFrame = () => (ports.chatFrame ? ports.chatFrame() : null);
    const notice = createNotice(k, chatFrame, ports.notice && ((words, err) => ports.notice(words, err)));
    const isOpen = (id) => !!(frame && conv && same(conv.id, id));
    const isGroup = () => conv.chat_type === 'group';
    const allowed = () => conv.ai_allowed !== false && conv.ai_allowed !== 0;
    const facing = () => !!(frame && conv && (!ports.panelFace || ports.panelFace() === 'info'));
    const paint = kit.painter(
      () => (facing() ? frame : null),
      () => patch(frame, body(), frame.firstElementChild),
    );
    const reread = (id) => Promise.resolve().then(() => ports.reload(id)).then((ok) => ok !== false, () => false);

    const ctx = {
      k, ports, paint, reread, isOpen,
      conv: () => conv,
      root: () => frame,
      // Show what the server stored, never what was typed.
      got(id, r) {
        if (!r || !r.conversation) { reread(id); return; }
        if (conv && same(conv.id, id)) conv = r.conversation;
        if (ports.gotConv) ports.gotConv(r.conversation);
      },
      setTags(id, list) {
        if (conv && same(conv.id, id)) { conv = { ...conv, tags: list }; tags.paintHead(conv); }
        ports.onTags(id, list);
        paint();
      },
    };
    const tags = createTags(ctx);
    const order = createOrder(ctx);

    // ---- drawing ----
    const head = (pic, words, more) => `<h4>${ic(pic)} ${more ? `<span>${words}</span> ${more}` : words}</h4>`;

    function contactLine(f) {
      const now = contactOf(conv)[f];
      const ed = edits[f];
      if (!ed && isGroup() && !now) return '';
      const label = t(f === 'phone' ? 'ib.i_phone_edit' : 'ib.i_email_edit');
      const sign = f === 'phone' ? ic('phone') : '<span class="hthu-at" aria-hidden="true">@</span>';
      let inner;
      if (ed) {
        const type = f === 'phone' ? 'tel' : 'email';
        inner = `<input class="hthu-ct-vao" type="${type}" inputmode="${type}" autocomplete="off" maxlength="${CONTACT_MAX}"`
          + ` aria-label="${esc(label)}" placeholder="${T(f === 'phone' ? 'ib.i_phone_ph' : 'ib.i_email_ph')}" value="${esc(ed.v)}"${ed.busy ? ' disabled' : ''}>`
          + btn('s-btn-ghost hthu-ct-on', { icon: 'check', busy: ed.busy, off: ed.busy, label: t('common.save') });
      } else {
        inner = `<span class="hthu-ct-v" title="${esc(now)}">` + (now ? esc(now)
          : `<span class="hthu-nhat">${T(f === 'phone' ? 'ib.i_no_phone' : 'ib.i_no_email')}</span>`) + '</span>'
          + btn('s-btn-ghost hthu-ct-sua', { icon: 'pencil', label });
      }
      return `<div class="hthu-dong hthu-ct${ed ? ' is-edit' : ''}" data-f="${f}" data-key="ct-${f}">${sign} ${inner}</div>`;
    }

    // Someone's profile must never show up in a group or under a public comment.
    const isProfile = () => !!conv.profile_chat && !isGroup() && !k.isPublic(conv);

    function noteBox() {
      const own = notes.get(String(conv.id));
      const prof = isProfile();
      const [ph, label] = prof ? ['ib.i_profile_ph', 'ib.i_profile']
        : isGroup() ? ['ib.i_note_group_ph', 'ib.i_note_group'] : ['ib.i_note_ph', 'ib.i_note'];
      return `<textarea class="ib-notebox"${prof ? ' data-profile="1"' : ''} rows="${prof ? 8 : 3}" maxlength="${NOTE_MAX}"`
        + ` data-key="note-${esc(conv.id)}" placeholder="${T(ph)}" aria-label="${T(label)}">\n${esc(own ? own.text : str(conv.note))}</textarea>`;
    }

    function customer() {
      const name = str(conv.title || conv.customer_name || conv.external_chat_id);
      return `<div class="hthu-sec" data-key="who"><div class="hthu-kh">${ports.customerHtml(conv)}<span><b title="${esc(name)}">${esc(name)}</b>`
        + `<small>${ports.channelLogo(conv)} ${esc(ports.accountName(conv) || ports.channelName(conv))}</small></span>`
        + btn('s-btn-ghost hthu-rename', { icon: 'pencil', label: t('ht.rm_rename') }) + '</div>'
        + contactLine('phone') + contactLine('email') + tags.html(conv) + (isProfile() ? '' : noteBox()) + '</div>';
    }

    function profile() {
      const hint = k.info('profile', t('ib.i_profile_info'));
      return `<div class="hthu-sec ib-prof" data-key="profile">${head('brain', T('ib.i_profile'), hint.button)}${hint.panel}${noteBox()}`
        + (conv.profile_at ? `<p class="hthu-nhac hthu-prof-at">${T('ib.i_profile_at', { time: k.time(conv.profile_at) })}</p>` : '') + '</div>';
    }

    const ruleText = (r) => str(r && typeof r === 'object' ? r.text : r);

    function rules() {
      const list = ((conv.metadata && conv.metadata.taught_rules) || []).map(ruleText).filter((r) => r.trim());
      if (!list.length) return '';
      return `<div class="hthu-sec ib-rules" data-key="rules">${head('lightbulb', T('ib.i_rules'))}<ul class="hthu-rule-ds">`
        + list.map((r) => `<li data-key="${esc(r)}"><span>${esc(r)}</span>` + btn('s-btn-ghost hthu-rule-x', {
          icon: 'x', label: t('ib.i_rule_rm'), attrs: `data-rule="${esc(r)}"`, off: works.has(`rule ${conv.id} ${r}`),
        }) + '</li>').join('') + '</ul></div>';
    }

    function setting(name, label, now, options, after) {
      const id = 'ibSet_' + name;
      const value = picks[name] === undefined ? now : picks[name];
      return `<div class="hthu-fld" data-key="${id}"><label for="${id}">${T(label)}</label><select id="${id}" data-set="${name}"${picks[name] === undefined ? '' : ' disabled'}>`
        + options.map(([v, words]) => `<option value="${esc(v)}"${same(v, value) ? ' selected' : ''}>${esc(words)}</option>`).join('')
        + '</select></div>' + (after || '');
    }

    const whenWords = (m) => (WHEN.includes(m) ? t('ib.i_when_' + m) : str(m));
    const now = {
      who: (c) => (c.ai_allowed === false || c.ai_allowed === 0 ? 'off' : (['ai', 'draft', 'human'].includes(c.mode) ? c.mode : 'ai')),
      when: (c) => (WHEN.includes(c.reply_when_own) ? c.reply_when_own : ''),
      yield: (c) => str(c.yield_min),
    };

    function assistant() {
      const top = `<div class="hthu-sec" data-key="ai">${head('sparkles', T('ib.i_ai'))}`;
      if (!conv.bot_id) {
        return `${top}<p class="hthu-nhat">${T('ib.i_nobot')}</p>` + btn('s-btn ib-make-bot', { icon: 'plus', text: t('ib.make_bot') }) + '</div>';
      }
      const bot = conv.bot_name || t('ht.bot');
      let out = top + setting('who', 'ib.i_who', now.who(conv), WHO.map(([v, key]) => [v, t(key)]));
      if (allowed()) {
        if (isGroup()) {
          out += setting('when', 'ib.i_when', now.when(conv), [
            ['', t('ib.i_when_bot', { mode: whenWords(conv.reply_when_bot || conv.reply_when) })], ...WHEN.map((m) => [m, whenWords(m)]),
          ]);
        }
        const wait = now.yield(conv);
        const waits = wait === '' || WAITS.some((n) => same(n, wait)) ? WAITS : [...WAITS, wait];
        out += setting('yield', 'ib.i_yield', wait, [
          ['', t('ib.i_yield_def')], ...waits.map((n) => [n, same(n, 0) ? t('ib.i_yield_0') : t('ib.i_yield_n', { n })]),
        ], `<p class="hthu-nhac">${T('ib.i_botwide', { bot })}</p>`);
      }
      return out + btn('hthu-lk ib-open-bot', { icon: 'settings', text: t('ib.i_open_bot', { bot }) }) + '</div>';
    }

    function channel() {
      const account = ports.accountName(conv);
      return `<div class="hthu-sec" data-key="channel">${head('plug', T('ib.i_channel'))}<div class="hthu-dong">${ports.channelLogo(conv)} `
        + `<span>${esc(ports.channelName(conv))}${account ? ' · ' + esc(account) : ''}</span></div></div>`;
    }

    // The rows come from the list menu; here they are plain buttons, reachable with Tab.
    function lastRows() {
      const rows = (ports.actionRowsHtml && ports.actionRowsHtml(conv)) || '';
      if (!rows) return '';
      const tpl = frame.ownerDocument.createElement('template');
      tpl.innerHTML = rows;
      for (const n of tpl.content.querySelectorAll('[role],[tabindex]')) {
        if (/^menu/.test(n.getAttribute('role') || '')) n.removeAttribute('role');
        n.removeAttribute('tabindex');
      }
      return `<div class="hthu-sec hthu-lam" data-key="last">${tpl.innerHTML}</div>`;
    }

    const body = () => customer() + (isProfile() ? profile() : '') + rules()
      + (isGroup() || k.isPublic(conv) ? '' : order.html(conv)) + assistant() + channel() + lastRows();

    // ---- phone and email ----
    const inLine = (f, sel) => frame && frame.querySelector(`.hthu-ct[data-f="${f}"] ${sel}`);

    async function saveContact(f, left) {
      const ed = edits[f];
      if (!ed || ed.busy) return;
      const { id } = conv;
      const value = ed.v.trim();
      if (value !== contactOf(conv)[f]) {
        ed.busy = true;
        paint();
        try {
          ctx.got(id, await k.post(convPath(id, '/contact'), { field: f, value }));
          k.toast(t(f === 'phone' ? 'ib.t_phone' : 'ib.t_email'));
        } catch (e) {
          ed.busy = false;
          k.toast(k.why(e));
          if (edits[f] !== ed) return;
          paint();
          const act = frame && frame.ownerDocument.activeElement;
          const typing = act && act !== frame.ownerDocument.body && /^(INPUT|TEXTAREA|SELECT)$/.test(act.nodeName);
          if (!typing) kit.focusEnd(inLine(f, 'input'));
          return;
        }
      }
      if (edits[f] !== ed) return;
      delete edits[f];
      paint();
      const pen = !left && inLine(f, '.hthu-ct-sua');
      if (pen) pen.focus();
    }

    function dropContact(f) {
      delete edits[f];
      paint();
      const pen = inLine(f, '.hthu-ct-sua');
      if (pen) pen.focus();
    }

    // ---- note and profile ----
    async function saveNote(c) {
      const id = String(c.id);
      const own = notes.get(id);
      if (!own) return;
      if (works.has('note ' + id)) { own.again = true; return; }
      if (own.text === own.base) { notes.delete(id); return; }
      const sent = own.text;
      const prof = conv && same(conv.id, id) ? isProfile() : !!c.profile_chat;
      let ok = false;
      await works.run('note ' + id, async () => {
        try {
          const r = await k.post(convPath(id, '/note'), { note: sent });
          ok = true;
          own.base = sent;
          if (own.text === sent) notes.delete(id);
          ctx.got(id, r);
          k.toast(t(prof ? 'ib.t_profile' : 'ib.t_note'));
        } catch (e) { k.toast(t('ht.act_fail', { err: k.why(e) })); }
      });
      const more = own.again;
      own.again = false;
      paint();
      if (ok && more && notes.has(id)) saveNote(c);
    }

    // ---- assistant settings ----
    async function change(name, value, undone) {
      const c = conv;
      const was = now[name](c);
      if (picks[name] !== undefined || same(value, was)) return;
      await store(c, name, value, undone ? null : was);
    }

    async function store(c, name, value, was) {
      if (isOpen(c.id)) picks[name] = value;
      const mineNow = picks;
      paint();
      try {
        if (name === 'who') await ports.changeWho(c, value);
        else {
          const r = name === 'when' ? await k.post(convPath(c.id, '/reply-when'), { value })
            : await k.post('/chatbots/' + encodeURIComponent(c.bot_id) + '/update', { nhuong_tay_phut: value });
          if (isOpen(c.id)) conv = { ...conv, ...(name === 'when' ? { reply_when_own: value } : { yield_min: value === '' ? null : Number(value) }) };
          const words = t(name === 'yield' ? 'ib.t_yield' : (value ? 'ib.t_when_group' : 'ib.t_when_follow'));
          k.toast(words, was === null ? undefined : { undo: () => store(c, name, was, null) });
          ctx.got(c.id, r);
        }
      } catch (e) {
        const words = t('ht.act_fail', { err: k.why(e) });
        if (isOpen(c.id)) notice.show(words, true);
        else k.toast(words);
      }
      delete mineNow[name];
      paint();
    }

    async function dropRule(text) {
      const { id } = conv;
      await works.run(`rule ${id} ${text}`, async () => {
        paint();
        try {
          await k.post(convPath(id, '/agent-chat/rule'), { text, action: 'undo' });
          k.toast(t('ib.t_rule_rm'));
        } catch (e) { k.toast(t('ht.act_fail', { err: k.why(e) })); }
        await reread(id);
      });
      paint();
    }

    // ---- ways to the bot tab ----
    async function makeBot(c) {
      const doc = root.document || (frame && frame.ownerDocument);
      const acc = (ports.accounts() || []).find((a) => same(a.account_key, c.channel_account_id));
      await ports.openBotTab();
      k.emit(doc, 'naota:chatbot-new', { account_id: acc ? acc.id : '' });
    }

    async function openBot(c) {
      const doc = frame.ownerDocument;
      await ports.openBotTab();
      k.emit(doc, 'naota:chatbot-open', { bot_id: c.bot_id });
    }

    // ---- events ----
    function onClick(e) {
      const b = e.target.closest('button');
      if (!b || !conv || b.disabled) return;
      const is = (c) => b.classList.contains(c);
      const line = b.closest('.hthu-ct');
      if (is('hthu-ct-sua')) {
        const f = line.getAttribute('data-f');
        edits[f] = { v: contactOf(conv)[f], busy: false };
        paint();
        kit.focusEnd(inLine(f, 'input'));
      } else if (is('hthu-ct-on')) saveContact(line.getAttribute('data-f'));
      else if (is('hthu-rename')) ports.renameBox(conv);
      else if (b.hasAttribute('data-rule')) dropRule(b.getAttribute('data-rule'));
      else if (is('ib-make-bot')) makeBot(conv);
      else if (is('ib-open-bot')) openBot(conv);
      else if (is('hthoai-xoa-it')) { const c = conv; works.run('last', () => ports.doAction(c, b.getAttribute('data-act'))); } else if (!tags.click(b)) order.click(b, conv);
    }

    function onInput(e) {
      const el = e.target;
      if (!conv) return;
      if (el.classList.contains('ib-notebox')) {
        const id = String(conv.id);
        const own = notes.get(id);
        if (own) own.text = el.value;
        else notes.set(id, { text: el.value, base: str(conv.note), again: false });
      } else if (el.classList.contains('hthu-ct-vao')) {
        const ed = edits[el.closest('.hthu-ct').getAttribute('data-f')];
        if (ed) ed.v = el.value;
      } else if (!tags.input(el)) order.input(el, conv);
    }

    function onKey(e) {
      if (!conv || tags.key(e) || !e.target.classList.contains('hthu-ct-vao')) return;
      const f = e.target.closest('.hthu-ct').getAttribute('data-f');
      if (kit.isEnter(e)) { e.preventDefault(); saveContact(f); } else if (e.key === 'Escape' && !kit.isComposing(e)) {
        e.preventDefault();
        e.stopPropagation();
        dropContact(f);
      }
    }

    // What Escape would do inside the top open layer, for a host that catches the key elsewhere.
    // A box being saved is locked and takes no keys, so it does not count.
    function escape() {
      if (!facing()) return false;
      if (tags.escape()) return true;
      const open = Object.keys(edits).filter((f) => !edits[f].busy);
      if (!open.length) return false;
      const at = frame.ownerDocument.activeElement;
      dropContact(open.find((f) => inLine(f, 'input') === at) || open[open.length - 1]);
      return true;
    }

    function onLeave(e) {
      if (!conv) return;
      const line = e.target.closest('.hthu-ct');
      if (e.target.classList.contains('ib-notebox')) saveNote(conv);
      else if (line && e.target.classList.contains('hthu-ct-vao')) saveContact(line.getAttribute('data-f'), true);
    }

    function leave() {
      const old = conv;
      edits = {};
      picks = {};
      tags.reset();
      conv = null; // the blur caused by taking the boxes away must not save twice
      if (old) saveNote(old);
    }

    function show(next) {
      if (conv && next && !same(conv.id, next.id)) leave();
      conv = next || null;
      paint();
    }

    function bind(el) {
      if (life) life.dispose();
      frame = el;
      life = kit.scope();
      life.on(el, 'click', onClick);
      life.on(el, 'input', onInput);
      life.on(el, 'keydown', onKey);
      life.on(el, 'focusout', onLeave);
      life.on(el, 'change', (e) => {
        const name = e.target.getAttribute('data-set');
        if (name) change(name, e.target.value);
        else if (conv) order.change(e.target, conv);
      });
      // Keep the caret in the box while its own tick is pressed: one save, not two.
      life.on(el, 'mousedown', (e) => { if (e.target.closest('.hthu-ct-on')) e.preventDefault(); });
      life.on(el.ownerDocument, 'pointerdown', (e) => tags.pressed(e.target));
    }

    return {
      attach(el, c) {
        if (el !== frame) bind(el);
        show(c);
      },
      // The conversation changed (new message, another device). Safe to call as often as needed.
      update(c) { show(c); order.refreshed(conv); },
      detach() {
        if (life) life.dispose();
        life = null;
        leave();
        frame = null;
      },
      openTags: (o) => { if (conv) tags.show(o); },
      // Tags were changed from the list menu or another device.
      tagsChanged(id, list) {
        if (conv && list && same(conv.id, id)) conv = { ...conv, tags: list };
        if (conv) tags.paintHead(conv);
        paint();
      },
      notice, makeBot, escape,
    };
  }

  const api = { createInfoPanel, createNotice, contactOf };
  root.InboxInfo = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
