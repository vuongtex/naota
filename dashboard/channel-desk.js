/* Channel desk: which nick or Page has an A.I. on duty, and where that A.I. may speak.
 * window.NaotaChannelDesk = { mount, countAttention, filterAccounts, pageSpan }
 * The ports the host app must supply are described in cach-noi.md. */
(function (root) {
  'use strict';

  const PAGE_SIZE = 20;
  const TYPING_PAUSE = 300;
  const NONE = 'none';
  const OFF = 'off';
  const BOT = 'bot:'; // prefix keeps a bot whose id is "off" apart from the two fixed choices

  const t = (key, vars) => (root.t ? root.t(key, vars) : key);
  const enc = (v) => encodeURIComponent(v == null ? '' : String(v));
  const errorText = (e) => String((e && e.message) || e || '');

  /* ---------- Plain rules, no page needed ---------- */

  const hasBot = (a) => a.bot_id != null && String(a.bot_id) !== '';
  const choiceOf = (a) => (hasBot(a) ? BOT + a.bot_id : a.no_bot ? OFF : NONE);
  const isPaused = (a) => hasBot(a) && !a.bot_enabled;
  const needsOwner = (a) => !!a.loi || choiceOf(a) === NONE;
  const countAttention = (accounts) => (accounts || []).filter(needsOwner).length;
  const placeName = (a) => a.label || a.account_key || String(a.id);

  const fold = (s) => String(s == null ? '' : s).toLowerCase().normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd');

  /** Every typed word must appear somewhere in nick, channel or bot name. */
  function filterAccounts(accounts, query, channelName) {
    const words = fold(query).split(/\s+/).filter(Boolean);
    return accounts.filter((a) => {
      const hay = fold([a.label, channelName(a.channel), a.bot_name].join(' '));
      return words.every((w) => hay.includes(w));
    });
  }

  /** What the pager shows. `total` may be null: later pages can omit it. */
  function pageSpan(page, shown, total) {
    const start = page * PAGE_SIZE;
    const to = start + shown;
    const all = total == null ? null : Math.max(total, to);
    return { from: shown ? start + 1 : 0, to, total: all, prev: page > 0,
      next: all == null ? shown === PAGE_SIZE : to < all };
  }

  function chatName(c) {
    const names = [c.title, c.customer_name, c.external_chat_id].map((v) => String(v == null ? '' : v).trim());
    return names.find(Boolean) || t('chd.noName');
  }

  /* ---------- Small page helpers ---------- */

  /** Text always goes through textContent, so no name can turn into markup. */
  function el(tag, props, ...kids) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(props || {})) {
      if (v == null || v === false) continue;
      if (k === 'text') node.textContent = v;
      else if (k === 'on') for (const [type, fn] of Object.entries(v)) node.addEventListener(type, fn);
      else if (k === 'key') node.dataset.key = v;
      else if (k === 'checked' || k === 'value') node[k] = v;
      else node.setAttribute(k, v === true ? '' : v);
    }
    node.append(...kids.filter(Boolean));
    return node;
  }

  const button = (cls, key, onClick, props, ...kids) =>
    el('button', { type: 'button', class: 'chd-btn ' + cls, key, on: { click: () => onClick() }, ...props }, ...kids);

  /** Not an h2 or h3: the host page restyles those tags (capitals, spacing, size). */
  const heading = (level, props) => el('div', { role: 'heading', 'aria-level': level, ...props });

  const label = (text) => el('span', { text });

  const findKey = (box, key) => [...box.querySelectorAll('[data-key]')].find((n) => n.dataset.key === key);

  /** Repaint without throwing the keyboard user back to the top of the page. */
  function keepFocus(box, paint) {
    const was = document.activeElement;
    const key = was && box.contains(was) ? was.dataset.key : '';
    const caret = key && was.type === 'search' ? was.selectionStart : null;
    paint();
    if (!key || was.isConnected) return;
    const now = findKey(box, key);
    if (!now) return;
    now.focus({ preventScroll: true });
    if (caret != null) now.setSelectionRange(caret, caret);
  }

  /** Own overlay instead of showModal(), which would make a dialog opened by the card inert. */
  function openDialog({ title, spoken = title, paint, onClose, backTo, wide }) {
    const opener = document.activeElement;
    let closed = false;
    let pressedOutside = false;
    const titleBar = heading(2, { class: 'chd-title is-big' });
    const closeBtn = button('is-quiet', 'dialog-close', close);
    const body = el('div', { class: 'chd-dialog-body' });
    const box = el('div', { class: wide ? 'chd-dialog is-wide' : 'chd-dialog', role: 'dialog', 'aria-modal': 'true', tabindex: '-1' },
      el('div', { class: 'chd-dialog-head' }, titleBar, closeBtn), body);
    // A drag that starts inside and ends outside is text selection, not "cancel".
    const overlay = el('div', { class: 'chd-scope chd-overlay', on: {
      pointerdown: (e) => { pressedOutside = e.target === overlay; },
      click: (e) => { if (pressedOutside && e.target === overlay) close(); },
    } }, box);

    function onKey(e) {
      if (e.key === 'Escape' && !e.isComposing) {
        e.preventDefault();
        e.stopPropagation();
        close();
      } else if (e.key === 'Tab') {
        const stops = [...box.querySelectorAll('button, select, input, textarea, a[href]')]
          .filter((n) => !n.disabled && n.getClientRects().length);
        const at = stops.indexOf(document.activeElement);
        const edge = e.shiftKey ? 0 : stops.length - 1;
        if (stops.length && (at === edge || !box.contains(document.activeElement) || (at < 0 && e.shiftKey))) {
          e.preventDefault();
          stops[e.shiftKey ? stops.length - 1 : 0].focus();
        }
      }
    }
    function repaint() {
      if (closed) return;
      keepFocus(box, () => {
        titleBar.textContent = title();
        box.setAttribute('aria-label', spoken());
        closeBtn.textContent = t('chd.close');
        paint(body);
      });
    }
    function close() {
      if (closed) return;
      closed = true;
      document.removeEventListener('keydown', onKey, true);
      // The card's button may have opened something else; leave its focus alone.
      const active = document.activeElement;
      const movedOn = active && active !== document.body && active !== opener && !overlay.contains(active);
      overlay.remove();
      onClose();
      if (movedOn) return;
      const target = opener && opener !== document.body && opener.isConnected ? opener : backTo();
      if (target) target.focus({ preventScroll: true });
    }
    document.addEventListener('keydown', onKey, true);
    document.body.append(overlay);
    repaint();
    box.focus({ preventScroll: true });
    return { close, repaint };
  }

  /* ---------- The tab ---------- */

  const mounted = new WeakMap();

  function mount(host, ports) {
    if (mounted.has(host)) mounted.get(host).destroy();

    let alive = true;
    let lang = 0;
    let side = 'list';
    let query = '';
    let selectedId = null;
    let dialog = null;
    const drafts = new Map(); // account id -> choice not saved yet
    const saving = new Set();
    const bots = { list: null, error: '', brain: undefined, turn: 0 };
    const chats = { items: [], total: null, page: 0, typed: '', q: '', loading: false, error: '',
      turn: 0, timer: 0, onDuty: '', busy: new Set() };
    let ui = {};
    let painted = {};

    const accounts = () => ports.accounts() || [];
    const find = (id) => accounts().find((a) => String(a.id) === String(id));
    const selected = () => (selectedId == null ? undefined : find(selectedId));
    const kind = (code) => ports.channel(code) || { name: code, logo: null, personal: true };
    const channelName = (code) => kind(code).name;
    const botOf = (choice) => (bots.list || []).find((b) => BOT + b.id === choice);
    // Decoration only: hidden from screen readers; the stylesheet sizes it to the line of words beside it.
    const icon = (name) => el('span', { class: 'chd-icon', 'aria-hidden': 'true' }, ports.icon(name));

    /** The unsaved choice, or null when nothing differs or the chosen bot no longer exists. */
    function draftOf(a) {
      const d = drafts.get(String(a.id));
      if (d === undefined || d === choiceOf(a)) return null;
      return d.startsWith(BOT) && bots.list && !botOf(d) ? null : d;
    }

    /** True when the data behind an area differs from what is on screen. */
    function changed(area, ...data) {
      const mark = JSON.stringify([lang, ...data]);
      if (painted[area] === mark) return false;
      painted[area] = mark;
      return true;
    }

    /* ----- Skeleton ----- */

    function build() {
      painted = {};
      const searchBox = (key, value, text, on) => el('input', { type: 'search', class: 'chd-input', key, value,
        placeholder: text, 'aria-label': text, autocomplete: 'off', on });
      ui = {
        scope: el('p', { class: 'chd-dim chd-line' }),
        all: el('input', { type: 'checkbox', key: 'all', on: { change: switchScope } }),
        attention: el('p', { class: 'chd-attention', role: 'status' }),
        list: el('div', { class: 'chd-list' }),
        place: el('div', { class: 'chd-place' }),
        bar: el('div', { class: 'chd-save', role: 'status' }),
        chatSearch: searchBox('chat-search', chats.typed, t('chd.chatSearch'), {
          input: onChatTyping,
          compositionend: onChatTyping, // some input methods settle the last word without an input event
          keydown: (e) => { if (e.key === 'Enter') onChatEnter(e.target.value); },
        }),
        chatList: el('div', { class: 'chd-chats', tabindex: '-1', role: 'group', 'aria-label': t('chd.chatsTitle') }),
        pager: el('div', { class: 'chd-pager' }),
      };
      ui.chatHead = el('div', { class: 'chd-chat-head' }, heading(3, { class: 'chd-title', text: t('chd.chatsTitle') }), ui.chatSearch);
      ui.left = el('div', { class: 'chd-left' },
        button('is-main', 'connect', () => ports.connect(), null, ports.icon('plus'), label(t('chd.connect'))),
        searchBox('search', query, t('chd.search'), { input: (e) => { query = e.target.value; paintList(); } }),
        el('label', { class: 'chd-check' }, ui.all, label(t('chd.allBrains'))),
        ui.scope, ui.attention, ui.list);
      ui.right = el('div', { class: 'chd-right' }, ui.place, ui.bar, ui.chatHead, ui.chatList, ui.pager);
      ui.root = el('div', { class: 'chd-desk' }, ui.left, ui.right);
      host.replaceChildren(el('div', { class: 'chd-scope chd-frame' }, ui.root));
      paintAll();
    }

    function paintAll() {
      ui.root.dataset.side = side;
      paintList();
      paintPlace();
      paintChats();
    }

    function focusKey(key) {
      const node = findKey(ui.root, key);
      if (node) node.focus();
    }

    /* ----- Left: nicks and Pages ----- */

    function stateOf(a) {
      const choice = choiceOf(a);
      if (choice === NONE) return { dot: 'is-need', text: t('chd.stateNone') };
      if (choice === OFF) return { dot: 'is-idle', text: t('chd.stateOff') };
      return isPaused(a) ? { dot: 'is-idle', text: t('chd.statePaused', { bot: a.bot_name }) }
        : { dot: 'is-ok', text: t('chd.stateOn', { bot: a.bot_name }) };
    }

    function paintList() {
      const all = accounts();
      const loaded = !!ports.accounts();
      const waiting = ports.waiting() || {};
      const brain = ports.brain();
      ui.all.checked = !!brain.all;
      if (!changed('list', all, loaded, waiting, brain, all.map(draftOf), query, selectedId)) return;
      ui.scope.replaceChildren(icon('brain'), label(brain.all ? t('chd.scopeAll') : t('chd.scopeOne', { brain: brain.name })));
      const need = countAttention(all);
      ui.attention.textContent = need ? t('chd.attention', { count: need }) : '';
      ui.attention.hidden = !need;

      const shown = filterAccounts(all, query, channelName);
      const groups = new Map();
      for (const a of shown) groups.set(a.channel, [...(groups.get(a.channel) || []), a]);
      const empty = !loaded ? t('chd.loading') : !all.length ? t('chd.noAccounts')
        : !shown.length ? t('chd.noMatch', { query: query.trim() }) : '';
      const nodes = empty ? [el('p', { class: 'chd-note chd-line', role: 'status' }, loaded && !all.length && icon('plug'), label(empty))]
        : [...groups].map(([code, rows]) => groupNode(code, rows, all.filter((a) => a.channel === code).length, waiting));
      keepFocus(ui.list, () => ui.list.replaceChildren(...nodes));
    }

    function groupNode(code, rows, count, waiting) {
      const info = kind(code);
      return el('section', { class: 'chd-group' },
        el('div', { class: 'chd-group-head' },
          el('span', { class: 'chd-logo' }, info.logo),
          heading(3, { class: 'chd-title', text: info.name }),
          el('span', { class: 'chd-dim', text: info.personal ? t('chd.nicks', { count }) : t('chd.accounts', { count }) }),
          count > 1 && button('is-quiet', 'bulk:' + code, () => openBulk(code), null, icon('sparkles'), label(t('chd.bulk')))),
        ...rows.map((a) => accountRow(a, waiting[a.account_key] || 0)));
    }

    function accountRow(a, wait) {
      const state = stateOf(a);
      return el('button', { type: 'button', class: 'chd-row', key: 'account:' + a.id,
        'aria-current': String(a.id) === String(selectedId) && 'true', on: { click: () => select(a.id) } },
      el('span', { class: 'chd-dot ' + (a.loi ? 'is-bad' : state.dot), 'aria-hidden': 'true' }),
      el('span', { class: 'chd-row-main' },
        el('span', { class: 'chd-name', text: placeName(a) }),
        el('span', { class: 'chd-dim', text: state.text }),
        a.loi && el('span', { class: 'chd-bad', text: t('chd.error', { error: a.loi }) }),
        draftOf(a) && el('span', { class: 'chd-dim', text: t('chd.unsaved') })),
      wait > 0 && el('span', { class: 'chd-badge', text: t('chd.waiting', { count: wait }) }));
    }

    async function switchScope(e) {
      const box = e.target;
      box.disabled = true; // two switches at once could leave the list of the wrong scope
      try {
        await ports.setAllBrains(box.checked);
        await ports.reloadAccounts();
      } catch (err) {
        ports.toast(t('chd.loadFailed', { error: errorText(err) }));
      }
      ui.all.disabled = box.disabled = false;
      if (document.activeElement === document.body) focusKey('all');
      refresh();
    }

    /* ----- Right: one nick or Page ----- */

    /** Point the right side at another place and fetch what it shows. `reuseBots`: a list already asked for this brain will do. */
    function show(id, reuseBots) {
      selectedId = id;
      clearTimeout(chats.timer);
      Object.assign(chats, { items: [], total: null, page: 0, typed: '', q: '', timer: 0 });
      ui.chatSearch.value = '';
      ui.right.scrollTop = 0;
      chats.onDuty = dutyMark();
      if (!reuseBots || !bots.turn || bots.error || ports.brain().id !== bots.brain) loadBots();
      loadChats();
    }

    /** With nothing valid selected the first row opens by itself. `side` is left alone, so a phone keeps its list in front. */
    function openFirst() {
      const list = ports.accounts();
      if (!list || selected()) return false;
      const first = filterAccounts(list, query, channelName)[0] || list[0];
      if (first) show(first.id, true);
      return !!first;
    }

    function select(id) {
      const same = String(id) === String(selectedId);
      side = 'place';
      if (!same) show(id);
      paintAll();
      // On a phone the row just pressed is gone, so the cursor must follow.
      if (!ui.left.offsetWidth) focusKey('place-name');
    }

    function goBack() {
      side = 'list';
      paintAll();
      focusKey('account:' + selectedId);
    }

    async function loadBots() {
      const brain = ports.brain().id;
      const turn = ++bots.turn;
      if (brain !== bots.brain) Object.assign(bots, { list: null, brain });
      let error = '';
      let list = bots.list;
      try {
        const out = await ports.api('GET', '/chatbots?brain=' + enc(brain));
        list = (out && out.bots) || [];
      } catch (e) {
        error = errorText(e);
      }
      if (turn !== bots.turn || !alive) return;
      Object.assign(bots, { list, error });
      paintList();
      paintPlace();
      if (dialog && dialog.usesBots) dialog.repaint();
    }

    const botOption = (b) => el('option', { value: BOT + b.id,
      text: b.enabled ? b.name : t('chd.optPaused', { bot: b.name }) });

    const botTrouble = () => el('p', { class: 'chd-note chd-bad', role: 'alert' },
      label(t('chd.botsFailed', { error: bots.error })), button('is-quiet', 'bots-retry', loadBots, null, label(t('chd.retry'))));

    function paintPlace() {
      const a = selected();
      const draft = a ? draftOf(a) : null;
      const busy = !!a && saving.has(String(a.id));
      for (const part of [ui.chatHead, ui.chatList]) part.hidden = !a;
      showPager();
      ui.bar.hidden = !draft;
      if (changed('place', a, busy, bots.list, bots.error)) {
        keepFocus(ui.place, () => ui.place.replaceChildren(...placeNodes(a, busy)));
      }
      if (a) ui.select.value = draft || choiceOf(a);
      if (!changed('bar', draft, busy, selectedId)) return;
      keepFocus(ui.bar, () => ui.bar.replaceChildren(...(draft ? [
        el('span', { class: 'chd-grow', text: busy ? t('chd.saving') : t('chd.unsaved') }),
        button('', 'cancel', () => {
          drafts.delete(String(a.id));
          paintAll();
          focusKey('bot');
        }, { disabled: busy }, label(t('chd.cancel'))),
        button('is-main', 'save', () => save(a.id), { disabled: busy }, icon('check'), label(t('chd.save'))),
      ] : [])));
    }

    function placeNodes(a, busy) {
      if (!a) return [el('p', { class: 'chd-note chd-line' }, icon('plug'), label(t('chd.pick')))];
      const info = kind(a.channel);
      const list = bots.list || [];
      // A bot of another brain must stay in the list, or Save would silently remove it.
      const stray = hasBot(a) && !botOf(choiceOf(a)) && el('option', { value: choiceOf(a),
        text: bots.list ? t('chd.optElsewhere', { bot: a.bot_name }) : a.bot_name });
      ui.select = el('select', { class: 'chd-input', key: 'bot', disabled: busy, on: { change: (e) => {
        drafts.set(String(a.id), e.target.value);
        paintAll();
      } } },
      el('option', { value: NONE, text: t('chd.stateNone') }),
      el('option', { value: OFF, text: t('chd.stateOff') }),
      stray, ...list.map(botOption));
      return [
        el('div', { class: 'chd-place-head' },
          el('div', { class: 'chd-ident' },
            button('chd-back', 'back', goBack, { 'aria-label': t('chd.back') }, ports.icon('back')),
            el('span', { class: 'chd-logo' }, info.logo),
            el('div', { class: 'chd-row-main' },
              heading(2, { class: 'chd-title is-big', key: 'place-name', tabindex: '-1', text: placeName(a) }),
              el('span', { class: 'chd-dim', text: info.name }))),
          button('', 'details', () => openDetails(a.id), null, icon('info'), label(t('chd.details')),
            a.loi && el('span', { class: 'chd-dot is-bad', role: 'img', 'aria-label': t('chd.hasError') }))),
        a.loi && el('p', { class: 'chd-bad', text: t('chd.error', { error: a.loi }) }),
        el('label', { class: 'chd-field' }, label(t('chd.onDuty')), ui.select),
        isPaused(a) && el('p', { class: 'chd-dim', text: t('chd.pausedHint', { bot: a.bot_name }) }),
        bots.error && botTrouble(),
        bots.list && !list.length && el('p', { class: 'chd-dim', text: t('chd.noBots') }),
      ].filter(Boolean);
    }

    /** Send one choice. Reports instead of throwing: a half-done save still has news for the owner. */
    async function assign(a, choice) {
      const out = { stopped: '', error: '' };
      const toBot = choice.startsWith(BOT);
      try {
        const res = await ports.api('POST', '/channels/accounts/' + enc(a.id) + '/bot',
          { bot_id: toBot ? choice.slice(BOT.length) : '' });
        out.stopped = (res && res.bot_tat) || '';
        if (!toBot || a.no_bot) {
          await ports.api('POST', '/channels/no-bot', { account_key: a.account_key, on: choice === OFF ? '1' : '0' });
        }
      } catch (e) {
        out.error = errorText(e);
      }
      return out;
    }

    /** Reload the truth; returns a sentence when the list on screen may be stale. */
    async function reload() {
      let note = '';
      try {
        await ports.reloadAccounts();
      } catch (e) {
        note = t('chd.staleList', { error: errorText(e) });
      }
      refresh();
      return note;
    }

    function save(id) {
      const a = find(id);
      const choice = a && draftOf(a);
      if (!choice) return;
      const before = { ...a };
      // Undo must also lift the "no A.I." mark this save is about to set.
      const undo = () => applyChoice({ ...before, no_bot: choice === OFF }, choiceOf(before), before.bot_name);
      applyChoice(before, choice, (botOf(choice) || {}).name, undo);
    }

    async function applyChoice(a, choice, botName, undo) {
      const id = String(a.id);
      if (saving.has(id)) return;
      saving.add(id);
      if (alive) paintAll();
      const done = await assign(a, choice);
      saving.delete(id);
      if (!done.error) drafts.delete(id);
      const stale = await reload();
      const now = find(id);
      const place = placeName(a);
      const said = [done.error ? t('chd.saveFailed', { error: done.error })
        : choice === NONE ? t('chd.savedNone', { place })
          : choice === OFF ? t('chd.savedOff', { place }) : t('chd.savedBot', { bot: botName, place })];
      if (done.stopped) said.push(t('chd.botStopped', { bot: done.stopped }));
      if (!done.error && now && choiceOf(now) === choice && isPaused(now)) said.push(t('chd.pausedHint', { bot: botName }));
      if (stale) said.push(stale);
      ports.toast(said.join(' '), done.error ? undefined : undo);
      // The Save button that held the cursor is gone.
      if (alive && undo && id === String(selectedId) && document.activeElement === document.body) focusKey('bot');
    }

    function openDetails(id) {
      const a = find(id);
      if (!a || !alive) return false;
      if (dialog) dialog.close();
      const card = el('div', { class: 'chd-card' }, ports.accountCard(a));
      // Capture phase sees the press even if the card stops it; the timer lets the button finish first.
      card.addEventListener('click', (e) => {
        if (e.target.closest('button, a[href], [role="button"], input[type="submit"]')) setTimeout(mine.close, 0);
      }, true);
      // The card prints the name itself, so the title only says what this is.
      const title = () => (kind(a.channel).personal ? t('chd.aboutNick') : t('chd.aboutAccount'));
      const mine = openDialog({
        wide: true,
        title,
        spoken: () => title() + ': ' + placeName(a),
        paint: (body) => body.replaceChildren(card, ...(hasBot(a) ? [button('', 'bot-settings', () => {
          mine.close();
          ports.openBot(a.bot_id);
        }, null, icon('settings'), label(t('chd.botSettings', { bot: a.bot_name })))] : [])),
        onClose: () => { dialog = null; },
        backTo: () => findKey(ui.root, 'details'),
      });
      dialog = mine;
      return true;
    }

    /* ----- One A.I. for many places ----- */

    function openBulk(code) {
      const places = accounts().filter((a) => a.channel === code);
      const picked = new Set(places.filter((a) => choiceOf(a) === NONE).map((a) => String(a.id)));
      let choice = '';
      let busy = false;
      let stopped = false;
      if (dialog) dialog.close();

      function placeTick(a) {
        const id = String(a.id);
        const tick = el('input', { type: 'checkbox', key: 'pick:' + id, checked: picked.has(id), disabled: busy, on: { change: () => {
          if (tick.checked) picked.add(id); else picked.delete(id);
          mine.repaint();
        } } });
        return el('label', { class: 'chd-check' }, tick, el('span', { class: 'chd-row-main' },
          el('span', { class: 'chd-name', text: placeName(a) }), el('span', { class: 'chd-dim', text: stateOf(a).text })));
      }

      function paint(body) {
        const list = bots.list;
        if (!list || !list.length) {
          body.replaceChildren(bots.error ? botTrouble()
            : el('p', { class: 'chd-note', role: 'status', text: list ? t('chd.noBots') : t('chd.loading') }));
          return;
        }
        if (!botOf(choice)) choice = BOT + list[0].id; // never blank: tick the places, press save, done
        const pick = el('select', { class: 'chd-input', key: 'bulk-bot', disabled: busy,
          on: { change: () => { choice = pick.value; mine.repaint(); } } },
        ...list.map(botOption));
        pick.value = choice;
        body.replaceChildren(
          el('p', { class: 'chd-dim', text: t('chd.bulkIntro') }),
          el('label', { class: 'chd-field' }, label(t('chd.bulkBot')), pick),
          ...places.map(placeTick),
          el('div', { class: 'chd-dialog-foot' },
            button('', 'bulk-cancel', () => mine.close(), null, label(t('chd.cancel'))),
            button('is-main', 'bulk-save', run, { disabled: busy || !picked.size },
              icon('check'), label(busy ? t('chd.saving') : t('chd.bulkSave', { count: picked.size })))));
      }

      // One at a time: the server decides "this bot has no place left" after each move.
      async function run() {
        busy = true;
        mine.repaint();
        const bot = botOf(choice).name;
        const todo = places.filter((a) => picked.has(String(a.id)));
        const off = new Set();
        let ok = 0;
        let firstError = '';
        for (const a of todo) {
          if (stopped) break; // the owner closed the dialog: send nothing more
          const done = await assign(a, choice);
          if (done.stopped) off.add(done.stopped);
          if (done.error) {
            firstError = firstError || done.error;
          } else {
            ok += 1;
            drafts.delete(String(a.id));
          }
        }
        const stale = await reload();
        mine.close();
        const said = [ok === todo.length ? t('chd.bulkDone', { bot, count: ok }) : t('chd.bulkPart', { bot, done: ok, all: todo.length })];
        if (firstError) said.push(t('chd.bulkError', { error: firstError }));
        for (const name of off) said.push(t('chd.botStopped', { bot: name }));
        if (stale) said.push(stale);
        ports.toast(said.join(' '));
      }

      const mine = openDialog({
        title: () => t('chd.bulkTitle', { channel: channelName(code) }),
        paint,
        onClose: () => {
          stopped = true;
          dialog = null;
        },
        backTo: () => findKey(ui.root, 'bulk:' + code),
      });
      mine.usesBots = true;
      dialog = mine;
      loadBots();
    }

    /* ----- Chats of the selected place ----- */

    function onChatTyping(e) {
      const same = e.target.value.trim() === chats.typed.trim();
      chats.typed = e.target.value;
      if (same && !chats.timer) return; // a settled input method or a space: these words were asked already
      chats.turn += 1; // an answer for the old words must not land any more
      clearTimeout(chats.timer);
      chats.timer = setTimeout(runChatSearch, TYPING_PAUSE);
    }

    /** Searches the words on screen, even while an input method still underlines them. */
    function onChatEnter(words) {
      if (chats.loading && !chats.timer && words.trim() === chats.q) return; // this very question is on its way
      chats.typed = words;
      runChatSearch();
    }

    function runChatSearch() {
      clearTimeout(chats.timer);
      Object.assign(chats, { timer: 0, q: chats.typed.trim(), page: 0, total: null });
      loadChats();
    }

    function turnPage(step) {
      if (chats.timer) {
        runChatSearch(); // new words are waiting: old page numbers mean nothing
        return;
      }
      chats.page += step;
      loadChats({ toTop: true });
    }

    /** `quiet` refreshes what is already shown and never replaces it with an error. */
    async function loadChats({ quiet = false, toTop = false } = {}) {
      if (selectedId == null || (quiet && (chats.loading || chats.timer))) return;
      const turn = ++chats.turn;
      if (!quiet) Object.assign(chats, { loading: true, error: '' });
      paintChats();
      try {
        const out = (await ports.api('GET', '/conversations?limit=' + PAGE_SIZE + '&offset=' + chats.page * PAGE_SIZE
          + '&account_ids=' + enc(selectedId) + '&q=' + enc(chats.q))) || {};
        if (turn !== chats.turn || !alive) return;
        const items = out.items || [];
        if (!items.length && chats.page > 0) { // the list shrank under us: step back to its last page
          chats.total = out.total == null ? null : Number(out.total);
          const last = chats.total == null ? chats.page : Math.ceil(chats.total / PAGE_SIZE) - 1;
          chats.page = Math.max(0, Math.min(chats.page - 1, last));
          chats.loading = false;
          loadChats({ toTop });
          return;
        }
        if (out.total != null) chats.total = Number(out.total);
        Object.assign(chats, { items, error: '' });
      } catch (e) {
        if (turn !== chats.turn || !alive || quiet) return;
        Object.assign(chats, { items: [], error: errorText(e) });
      }
      chats.loading = false;
      paintChats();
      if (toTop) {
        ui.chatList.focus({ preventScroll: true });
        ui.right.scrollTop += ui.chatList.getBoundingClientRect().top - ui.right.getBoundingClientRect().top;
      }
    }

    /** The one rule for the pager: no row on screen, no pager. Every painter that touches it asks here. */
    function showPager() {
      ui.pager.hidden = !selected() || !chats.items.length;
    }

    function paintChats() {
      const a = selected();
      if (!a) return;
      const { items, loading, error, q, page, total } = chats;
      if (!changed('chats', a.id, hasBot(a), items, loading, error, q, page, total, [...chats.busy])) return;
      const note = error ? t('chd.chatsFailed', { error }) : items.length ? ''
        : loading ? t('chd.loading') : q ? t('chd.noChatMatch', { query: q }) : t('chd.noChats');
      const nodes = note ? [el('p', { class: 'chd-note', role: 'status', text: note })] : items.map((c) => chatRow(c, hasBot(a)));
      if (error) nodes.push(button('', 'chats-retry', loadChats, null, label(t('chd.retry'))));
      ui.chatList.setAttribute('aria-busy', String(loading));
      keepFocus(ui.chatList, () => ui.chatList.replaceChildren(...nodes));

      const span = pageSpan(page, items.length, total);
      showPager();
      keepFocus(ui.pager, () => ui.pager.replaceChildren(...(items.length ? [
        button('', 'prev', () => turnPage(-1), { disabled: loading || !span.prev }, icon('chevron-left'), label(t('chd.prev'))),
        el('span', { class: 'chd-dim', role: 'status',
          text: loading ? t('chd.loading') : span.total == null ? t('chd.span', span) : t('chd.spanTotal', span) }),
        button('', 'next', () => turnPage(1), { disabled: loading || !span.next }, label(t('chd.next')), icon('chevron-right')),
      ] : [])));
    }

    function chatRow(c, onDuty) {
      const name = chatName(c);
      const who = ports.handler(c) || {};
      const whoDot = el('span', { class: 'chd-dot', 'aria-hidden': 'true' });
      if (who.color) whoDot.style.setProperty('--chd-dot', who.color);
      return el('div', { class: 'chd-chat' },
        el('span', { class: 'chd-avatar', 'aria-hidden': 'true' }, ports.avatar(c)),
        el('div', { class: 'chd-row-main' },
          el('span', { class: 'chd-name', text: name }),
          el('span', { class: 'chd-dim chd-who' },
            el('span', { class: 'chd-tag', text: c.chat_type === 'group' ? t('chd.group') : t('chd.direct') }),
            whoDot, label(who.text || '')),
          !!c.ai_pending && !c.ai_allowed && el('span', { class: 'chd-ask' }, label(t('chd.asked')),
            button('is-main', 'allow:' + c.id, () => pressSwitch(c, true), { 'aria-label': t('chd.allowAt', { name }) }, label(t('chd.allow'))))),
        button('is-quiet', 'chat:' + c.id, () => ports.openChat(c), { 'aria-label': t('chd.openChat', { name }) }, icon('chat'), label(t('chd.enterChat'))),
        el('button', { type: 'button', class: 'chd-switch', key: 'ai:' + c.id, role: 'switch', 'aria-checked': String(!!c.ai_allowed),
          'aria-label': t('chd.aiAt', { name }), 'aria-disabled': !onDuty && 'true', 'aria-busy': chats.busy.has(c.id) && 'true',
          on: { click: () => pressSwitch(c, !c.ai_allowed) } },
        el('span', { class: 'chd-track', 'aria-hidden': 'true' }), el('span', { class: 'chd-dim', text: t('chd.aiHere') })));
    }

    function pressSwitch(c, on) {
      const a = selected();
      if (!a) return;
      if (!hasBot(a)) {
        ports.toast(t('chd.needBot'));
        focusKey('bot');
        return;
      }
      setAllowed(c, on, () => setAllowed(c, !on));
    }

    async function setAllowed(c, on, undo) {
      if (chats.busy.has(c.id)) return;
      chats.busy.add(c.id);
      if (alive) paintChats();
      let error = '';
      try {
        await ports.api('POST', '/conversations/' + enc(c.id) + '/ai', { on: on ? '1' : '0' });
        chats.items = chats.items.map((x) => (x.id === c.id ? { ...x, ai_allowed: on, ai_pending: false } : x));
      } catch (e) {
        error = errorText(e);
      }
      chats.busy.delete(c.id);
      if (alive) paintChats();
      const name = chatName(c);
      if (error) ports.toast(t('chd.switchFailed', { name, error }));
      else ports.toast(on ? t('chd.switchedOn', { name }) : t('chd.switchedOff', { name }), undo);
      if (alive && !error) loadChats({ quiet: true }); // "who handles it" may read differently now
    }

    /* ----- Keeping up with the app ----- */

    function dutyMark() {
      const a = selected();
      return a ? choiceOf(a) + '|' + !!a.bot_enabled : '';
    }

    /** Call after the account list, waiting counts or open brain change. */
    function refresh(opts) {
      if (!alive) return;
      if (ports.accounts() && selectedId != null && !selected()) {
        selectedId = null;
        side = 'list';
        chats.turn += 1;
        clearTimeout(chats.timer);
        chats.timer = 0;
      }
      if (!openFirst() && ports.brain().id !== bots.brain) loadBots();
      paintAll();
      const mark = dutyMark();
      if (mark !== chats.onDuty || (opts && opts.chats)) loadChats({ quiet: true });
      chats.onDuty = mark;
    }

    function onLanguage() {
      lang += 1;
      keepFocus(host, build);
      if (dialog) dialog.repaint();
    }

    function destroy() {
      if (!alive) return;
      alive = false;
      clearTimeout(chats.timer);
      root.removeEventListener('naota:i18n', onLanguage);
      if (dialog) dialog.close();
      host.replaceChildren();
      mounted.delete(host);
    }

    root.addEventListener('naota:i18n', onLanguage);
    build();
    if (openFirst()) paintAll();
    else loadBots();
    const handle = { refresh, openDetails, destroy };
    mounted.set(host, handle);
    return handle;
  }

  root.NaotaChannelDesk = { mount, countAttention, filterAccounts, pageSpan };
})(typeof window !== 'undefined' ? window : globalThis);
