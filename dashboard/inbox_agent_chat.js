// Assistant face of the panel beside a conversation: puts a side talk on the page and handles presses.
// The customer never sees anything of this, except a card the owner chooses to send.
(function (root) {
  'use strict';
  const kit = root.InboxKit || require('./inbox_kit.js');
  const { createTalks } = root.InboxAgentTalk || require('./inbox_agent_talk.js');
  const { createView } = root.InboxAgentView || require('./inbox_agent_view.js');
  const { createModes } = root.InboxAgentModes || require('./inbox_agent_modes.js');
  const { createVoice } = root.InboxAgentVoice || require('./inbox_agent_voice.js');
  const { same, patch, convPath } = kit;

  const BOX_MAX = 200;
  const NEAR_END = 24;
  const TYPING_OFF_MS = 300;
  const KEYBOARD_MS = 120;
  const TICK_MS = 1000;

  function createAgentChat(ports) {
    const k = kit.create(ports);
    const { t, T, ic } = k;
    let el = null;
    let talk = null;
    let life = null;
    let follow = true; // keep the end of the list in view
    let lastTop = 0;
    let typingOff = null;
    let sizing = false;
    const closed = () => ({ open: false, q: '', list: null, err: '' });
    let picker = closed();

    const find = (sel) => (el ? el.querySelector(sel) : null);
    const box = () => find('.hthu-cin textarea');
    const list = () => find('.trolyc-cactin');

    const visible = () => {
      const seen = list();
      return !!(seen && el.isConnected && !el.closest('[hidden]') && (!seen.getClientRects || seen.getClientRects().length));
    };
    const showing = (x) => !!(talk && x && same(talk.id, x.id) && visible());

    const talks = createTalks(k, ports, {
      changed: (x) => { if (x === talk) paint(); },
      heard: (x, what) => voice.heard(x, what),
      showing,
      current: (x) => x === talk,
    });
    const view = createView(k, ports);
    const modes = createModes(k, ports, { paint: () => paint(), root: () => el, reload: (x) => talks.load(x) });
    const voice = createVoice(k, ports, {
      paint: () => paint(),
      showing,
      say: (x, text) => talks.submit(x, text, [], true),
      focusBox: () => kit.focusEnd(box()),
    });

    // ---- drawing: each part is patched alone, and only where it changed ----
    const locked = () => !talk.loaded || !talk.agent;

    function frame(v) {
      const part = (cls, attrs) => `<div class="${cls}" data-own="1"${attrs || ''}></div>`;
      return part('trolyc-dau') + part('trolyc-chon', picker.open ? '' : ' hidden')
        + part('trolyc-cactin', ' aria-live="polite" tabindex="0"')
        + part('ag-chips', ` role="group" aria-label="${T('ib.ag_quick')}"`)
        + part('goi-thanh trolyc-callbar', ` role="status" data-state="${v ? v.state : ''}"${v ? '' : ' hidden'}`)
        + part('trolyc-goi-heard', v && v.heard ? '' : ' hidden') + part('trolyc-compose')
        + `<div class="trolyc-chan">${ic('lock')} <span>${T('ib.ag_foot')}</span></div>`;
    }

    const paint = kit.painter(() => (talk ? el : null), () => {
      const v = voice.view(talk);
      const off = locked();
      patch(el, frame(v));
      patch(find('.trolyc-dau'), view.header(talk, picker.open));
      patch(find('.trolyc-chon'), view.chooser(talk, picker));
      patch(list(), view.messages(talk));
      patch(find('.ag-chips'), view.chips(off || talk.picking || !!talk.run));
      patch(find('.trolyc-callbar'), v ? v.html : '');
      patch(find('.trolyc-goi-heard'), v ? kit.esc(v.heard) : '');
      patch(find('.trolyc-compose'), view.composer(talk, off, voice.dictating(talk),
        `<div class="trolyc-modes"${off ? ' hidden' : ''}>${off ? '' : modes.html(talk, voice.inCall())}</div>`));
      if (!off) modes.mounted(talk);
      grow();
      stay();
    });

    // ---- scrolling ----
    const editing = () => { const a = el && el.ownerDocument.activeElement; return !!(a && a.classList && a.classList.contains('trolyc-sua') && el.contains(a)); };

    function stay() {
      const l = list();
      if (!l || !follow || editing()) return;
      l.scrollTop = l.scrollHeight;
      lastTop = l.scrollTop;
    }

    // Only the owner moving up lets go of the end; a list that got shorter does not.
    function scrolled() {
      const l = list();
      if (l.scrollHeight - l.scrollTop - l.clientHeight <= NEAR_END) follow = true;
      else if (l.scrollTop < lastTop) follow = false;
      lastTop = l.scrollTop;
    }

    // ---- boxes that grow with their text, where CSS cannot do it: one measure per frame at most ----
    function grow() {
      const css = root.CSS;
      if ((css && css.supports && css.supports('field-sizing', 'content')) || sizing) return;
      sizing = true;
      (root.requestAnimationFrame || ((f) => setTimeout(f, 16)))(() => {
        sizing = false;
        if (!el) return;
        for (const x of el.querySelectorAll('.hthu-cin textarea, .trolyc-sua')) {
          x.style.height = 'auto';
          x.style.height = (x.classList.contains('trolyc-sua') ? x.scrollHeight : Math.min(x.scrollHeight, BOX_MAX)) + 'px';
        }
        stay();
      });
    }

    // ---- assistant picker ----
    async function openPicker() {
      picker = { ...closed(), open: true };
      const mine = picker;
      paint();
      find('.ag-pick-q').focus();
      try {
        const q = '/agents?prompt=0&brain=' + encodeURIComponent(talk.agent.brain || '');
        mine.list = (await ports.api(q)).agents || [];
      } catch (e) { mine.err = k.why(e); }
      if (picker === mine) paint();
    }

    function closePicker(back) {
      picker = closed();
      paint();
      const b = back && find('.trolyc-swap');
      if (b) b.focus();
    }

    async function choose(slug) {
      const x = talk;
      const to = slug && !same(slug, x.agent.bot_partner) ? slug : '';
      if (!(await talks.pick(x, to))) return;
      const name = x.agent ? x.agent.name : '';
      k.toast(t(to ? 'ib.ag_pick_done' : 'ib.ag_pick_back_done', { name }));
      if (x === talk) { follow = true; closePicker(true); }
    }

    // ---- sending ----
    function send() {
      if (!talks.sendBox(talk)) return;
      if (voice.dictating(talk)) voice.stopDictation(true);
      follow = true;
      paint();
      box().focus();
    }

    function mainPress() {
      const b = view.mainButton(talk, locked());
      if (b.off) return;
      if (b.stop) talks.stop(talk); else send();
    }

    function quick(n) {
      if (n === '4') {
        talk.draft = (talk.draft.trim() ? talk.draft + '\n' : '') + t('ib.ag_q4_fill');
        paint();
        kit.focusEnd(box());
      } else if (talks.submit(talk, t(`ib.ag_q${n}_t`), [])) { follow = true; paint(); }
    }

    // ---- cards ----
    function cardAt(node) {
      const holder = node.closest('[data-card]');
      const id = holder && holder.getAttribute('data-card');
      for (const m of id ? talk.messages : []) {
        for (let i = 0; i < m.parts.length; i++) if (m.uid + '-' + i === id) return { id, holder, part: m.parts[i] };
      }
      return null;
    }

    async function sendCard(c) {
      const x = talk;
      const text = c.holder.querySelector('textarea').value.trim();
      if (x.sending || !text || !c.part.key) return;
      x.sending = c.id;
      x.edits.set(c.id, text);
      paint();
      const open = k.isPublic(ports.conv && ports.conv(x.id));
      try {
        const r = await k.post(convPath(x.id, '/agent-chat/send'), { text, key: c.part.key });
        x.edits.delete(c.id);
        talks.applyCard(x, c.part.key, { state: 'sent', sent_text: r.sent_text || text, sent_at: r.sent_at || Date.now() / 1000 });
        if (ports.sentToCustomer) ports.sentToCustomer(x.id);
        if (open) k.toast(t('ib.ag_sent_pub'));
        else if (r.bot_on_duty) k.toast(t('ib.ag_sent_on_duty'), { undo: () => pauseBot(x), undoLabel: t('ib.ag_pause_bot') });
        else k.toast(t(r.tiep_quan ? 'ib.ag_sent_took' : 'ib.ag_sent'));
      } catch (e) {
        k.toast(t('ib.ag_err', { err: k.why(e) }));
        x.sending = '';
        await talks.load(x);
      }
      x.sending = '';
      if (x === talk) paint();
    }

    async function pauseBot(x) {
      try {
        await k.post(convPath(x.id, '/mode'), { mode: 'human' });
        k.toast(t('ib.ag_bot_paused'));
        if (ports.sentToCustomer) ports.sentToCustomer(x.id);
      } catch (e) { k.toast(t('ib.ag_err', { err: k.why(e) })); }
    }

    async function rule(c, action) {
      const x = talk;
      if (x.rules.has(c.id)) return;
      const where = action === 'save' ? (x.scopes.get(c.id) || 'all') : (c.part.where || 'all');
      x.rules.add(c.id);
      paint();
      try {
        const r = await k.post(convPath(x.id, '/agent-chat/rule'), { text: c.part.text, action, where });
        const now = r.where || where;
        talks.applyCard(x, r.key || c.part.key, { state: r.state || '', where: now });
        if (r.state === 'saved') k.toast(now === 'one' ? t('ib.ag_saved_one') : t('ib.ag_saved_all', { name: x.agent.name }));
        if ((action === 'save' && now === 'one') || action === 'undo') { if (ports.profileChanged) ports.profileChanged(x.id); }
      } catch (e) { k.toast(t('ib.ag_err', { err: k.why(e) })); }
      x.rules.delete(c.id);
      if (x === talk) paint();
    }

    // ---- events ----
    function onClick(e) {
      if (!talk) return;
      if (modes.click(e, talk)) return;
      const b = e.target.closest('button');
      if (!b || b.disabled) return;
      const is = (c) => b.classList.contains(c);
      if (voice.press(b)) return;
      if (is('trolyc-swap')) { if (picker.open) closePicker(true); else openPicker(); } else if (is('ag-pick-x')) closePicker(true);
      else if (is('ag-pick-hit')) choose(b.getAttribute('data-slug'));
      else if (is('trolyc-ws')) ports.openWorkspace(talk.agent.slug, talk.session);
      else if (is('ag-qc')) quick(b.getAttribute('data-q'));
      else if (is('trolyc-gui')) mainPress();
      else if (is('ag-plus')) find('.ag-plus-in').click();
      else if (is('ib-file-x')) { talks.dropFile(talk, Number(b.getAttribute('data-i'))); box().focus(); } else if (is('ag-mic')) voice.dictate(talk);
      else if (is('trolyc-goi')) voice.start(talk);
      else {
        const c = cardAt(b);
        if (!c) return;
        if (is('trolyc-sendc')) sendCard(c);
        else if (is('ag-copy')) k.copy(c.holder.querySelector('textarea').value).then((ok) => { if (ok) k.toast(t('ib.ag_copied')); });
        else if (is('trolyc-luu')) rule(c, 'save');
        else if (is('ag-drop')) rule(c, 'drop');
        else if (is('ag-undo')) rule(c, 'undo');
      }
    }

    function onInput(e) {
      const x = e.target;
      if (!talk || modes.input(x)) return;
      if (x === box()) {
        const before = view.mainButton(talk, false).label;
        talk.draft = x.value;
        voice.typed(talk);
        if (view.mainButton(talk, false).label !== before) paint(); else grow();
      } else if (x.classList.contains('ag-pick-q')) { picker.q = x.value; paint(); } else if (x.classList.contains('trolyc-sua')) {
        const c = cardAt(x);
        if (!c) return;
        talk.edits.set(c.id, x.value);
        c.holder.querySelector('.trolyc-sendc').disabled = !!talk.sending || !c.part.key || !x.value.trim();
        grow();
      }
    }

    function onChange(e) {
      const x = e.target;
      if (x.classList.contains('ag-plus-in')) {
        const files = [...x.files];
        x.value = ''; // the same file may be chosen again
        talks.addFiles(talk, files);
      } else if (x.type === 'radio') {
        const c = cardAt(x);
        if (c) { talk.scopes.set(c.id, x.value); paint(); }
      }
    }

    function onKey(e) {
      if (!talk || modes.key(e)) return;
      const x = e.target;
      if (picker.open && e.key === 'Escape' && !kit.isComposing(e) && x.closest('.trolyc-chon, .trolyc-swap')) {
        e.preventDefault();
        e.stopPropagation();
        closePicker(true);
      } else if (x.classList.contains('ag-pick-q') && kit.isEnter(e)) {
        e.preventDefault();
        const first = find('.ag-pick-hit');
        if (first) choose(first.getAttribute('data-slug'));
      } else if (x === box()) {
        const go = ports.enterSends ? ports.enterSends(e) : kit.isEnter(e) && !e.shiftKey;
        if (!go) return;
        e.preventDefault();
        if (!e.repeat && (talk.draft.trim() || talk.files.length)) mainPress();
      }
    }

    function onPaste(e) {
      if (e.target !== box() || !e.clipboardData) return;
      if ([...(e.clipboardData.types || [])].includes('text/plain')) return; // words stay words
      const images = [...(e.clipboardData.files || [])].filter((f) => /^image\//.test(f.type));
      if (!images.length) return;
      e.preventDefault();
      talks.addFiles(talk, images);
    }

    function onFocus(e) {
      if (e.target === box()) {
        if (typingOff) typingOff();
        typingOff = null;
        el.classList.add('is-typing');
      } else if (e.target.classList.contains('trolyc-sua')) {
        const vv = root.visualViewport;
        const card = e.target.closest('[data-card]');
        if (!vv) return;
        const watch = kit.scope();
        let settle = null;
        watch.on(vv, 'resize', () => {
          if (settle) settle();
          settle = watch.after(KEYBOARD_MS, () => { const row = card.querySelector('.trolyc-lam'); if (row) row.scrollIntoView({ block: 'nearest' }); });
        });
        const off = life.add(() => watch.dispose());
        watch.on(e.target, 'focusout', off);
      }
    }

    // Taken off late: the layout must not jump away from under a finger going for Send.
    function onBlur(e) {
      if (!e.target.closest('.hthu-cin') || e.target.nodeName !== 'TEXTAREA' || !life) return;
      const host = el;
      if (typingOff) typingOff();
      typingOff = life.after(TYPING_OFF_MS, () => { typingOff = null; host.classList.remove('is-typing'); });
    }

    function tick() {
      if (!talk || !talk.run) return;
      const n = find('.ag-work small');
      if (n) n.textContent = t('ib.aiw_secs', { n: view.secondsOf(talk.run) });
    }

    function bind(next) {
      if (life) life.dispose();
      if (el) el.classList.remove('is-typing');
      typingOff = null;
      el = next;
      life = kit.scope();
      life.on(el, 'click', onClick);
      life.on(el, 'input', onInput);
      life.on(el, 'change', onChange);
      life.on(el, 'keydown', onKey);
      life.on(el, 'paste', onPaste);
      life.on(el, 'focusin', onFocus);
      life.on(el, 'focusout', onBlur);
      life.on(el, 'scroll', (e) => { if (e.target === list()) scrolled(); }, true);
      life.on(el.ownerDocument, 'pointerdown', (e) => modes.pressed(e.target));
      life.every(TICK_MS, tick);
      if (el.ownerDocument.defaultView) life.on(el.ownerDocument.defaultView, 'pagehide', () => voice.hangUp());
      if (root.ResizeObserver) {
        const seen = new root.ResizeObserver(stay);
        life.add(() => seen.disconnect());
        life.watchSize = () => { if (list()) seen.observe(list()); };
      }
    }

    function attach(next, id) {
      const x = talks.get(id);
      const moved = next !== el;
      if (x !== talk) {
        modes.close(false);
        picker = closed();
        follow = true;
        voice.left(x);
      }
      if (moved) bind(next);
      talk = x;
      talk.botSeen = botNow();
      el.setAttribute('data-conv', id);
      paint();
      if (life.watchSize) life.watchSize();
      modes.loadProviders();
      return talks.load(talk); // names and faces may have changed on another page
    }

    function botNow() {
      const c = ports.conv && ports.conv(talk.id);
      return c ? String(c.bot_id || '') : talk.botSeen;
    }

    function convChanged() {
      if (!talk) return;
      const bot = botNow();
      const other = bot !== talk.botSeen;
      talk.botSeen = bot;
      if (talk.loadErr || other) talks.load(talk);
      paint();
    }

    // What Escape would do inside the top open layer, for a host that catches the key elsewhere.
    function escape() {
      if (!talk || !visible()) return false;
      if (modes.escape()) return true;
      if (!picker.open) return false;
      closePicker(true);
      return true;
    }

    return {
      attach, convChanged, escape,
      isShowing: (id) => showing({ id }),
      // A call survives a short absence: the panel may only be redrawn. It ends by itself otherwise.
      detach() {
        voice.left(null);
        modes.close(false);
        if (life) life.dispose();
        if (el) el.classList.remove('is-typing');
        life = null;
        el = null;
        talk = null;
      },
      // The main call must call this before it opens the microphone.
      endCall: () => voice.hangUp(),
    };
  }

  const api = { createAgentChat };
  root.InboxAgentChat = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
