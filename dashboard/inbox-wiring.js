/* Connects the customer inbox (inbox-*.js) with the rest of the app: words, icons, the period picker, dictation, the
 * photo viewer, pins, long press. The side panel is connected in inbox-side-wiring.js. No screen code lives here. */
(function (root) {
  'use strict';
  const I = root.NaotaInbox;
  const has = (name) => root[name] || null;

  // ---- words, icons, logos
  const icon = (name, opts) => (root.ic ? root.ic(name, opts) : '');
  const hasIcon = (name) => !!(root.Icons && root.Icons.has && root.Icons.has(name));

  /* A channel names its own mark; "fbcomment" and the like are marks without a channel. */
  function logo(id, size) {
    if (!root.Icons || !root.Icons.kenh) return '';
    const channel = I.channel(id);
    const px = typeof size === 'number' ? size + 'px' : size || '13px';
    return root.Icons.kenh(channel ? channel.logo : id, { size: px });
  }

  function hint(words) {
    const tip = has('NaotaInfo');
    if (!tip) return { button: '', block: '<div class="chuthich-than">' + I.esc(words) + '</div>' };
    return { button: tip.btn(I.t('info.more')), block: tip.body(I.esc(words)) };
  }

  // ---- brains: the app's own picker is the only list whose keys can be opened
  function brains() {
    const picker = document.getElementById('graphSource');
    const out = new Map();
    for (const option of picker ? picker.options : []) {
      const id = option.value.startsWith('path:') ? option.value.slice(5) : 'brain';
      const bare = option.dataset.brainLabel || option.dataset.brainName || option.textContent.trim().replace(/\s*·\s*\d+\+?$/, '');
      if (!out.has(id)) out.set(id, { id, name: bare || id });
    }
    return [...out.values()];
  }
  function currentBrain() {
    try { return (root.currentBrainPath && root.currentBrainPath()) || 'brain'; } catch (_) { return 'brain'; }
  }

  // ---- period picker
  const period = () => has('NaotaPeriod');
  const dates = {
    open(button, when, done) {
      if (!period()) return;
      period().open({
        anchor: () => (button.isConnected ? button : document.querySelector('.hthu-fm-cal')),
        value: when, allowAll: true, onApply: done,
      });
    },
    close() { if (period()) period().close(); },
    // The picker judges the click itself, and remembers it after its own panel is gone.
    owns: (target) => !!(period() && root.event && root.event.target === target && period().owns(root.event)),
    presets: () => (period() ? period().presets() : []),
    label: (when) => (period() ? period().label(when) : ''),
    range: (when) => (period() ? period().dates(when) : null),
    valid: (day) => !!(period() && period().clean({ from: day, to: day })),
  };

  // ---- boxes and columns
  function editLine(box) {
    const editor = has('NaotaTextEdit');
    if (!editor || !editor.open) return;
    editor.open({
      title: box.title, value: box.value, max: box.max, placeholder: box.placeholder, hint: box.note, saveLabel: box.saveLabel,
      singleLine: true,
      save: (text) => box.save(text).then(() => '', (err) => err.message),
    });
  }

  function resizer(o) {
    const tool = has('NaotaColResize');
    if (!tool) return;
    const inner = o.frame.querySelector('.hthoai-than') || o.frame;
    const setup = {
      host: o.frame, varName: o.cssVar, key: o.storageKey, min: o.min, max: o.max, edge: 'right', label: 'ht.resize_list',
      keep: o.keepFree, total: () => inner.clientWidth,
      snap: { below: tool.FOLD_AT(o.min), to: o.folded, onSnap: (on) => o.onFold(!!on) },
    };
    tool.apply(setup);
    tool.attach(o.column, setup);
  }

  const nameCard = {
    show(row, card) {
      const tool = has('NaotaColResize');
      if (!tool) return;
      tool.miniTip.show(row, {
        ava: '<span class="hthoai-muc-anhdd2">' + I.esc(card.initial) + '</span>', name: card.name, time: card.time, sub: card.last,
        stText: card.unread, st: card.unread ? 'need' : '',
      });
    },
    hide() { const tool = has('NaotaColResize'); if (tool) tool.miniTip.hide(); },
  };

  // ---- Enter, dictation
  const typing = new WeakMap(); // reply box -> its watcher, which knows a word is being composed
  const rule = () => root.NaotaEnterKey;
  const enter = {
    watch(box) { if (!typing.has(box)) typing.set(box, rule().watch(box)); },
    sends: (e) => rule().shouldSend(e, typing.get(e.target)),
    touch: () => rule().isTouchFirst(),
  };

  const SAID_MAX = 300;
  const brief = (words) => { const s = String(words || '').replace(/\s+/g, ' ').trim(); return s.length > SAID_MAX ? s.slice(0, SAID_MAX) + '...' : s; };
  /* context: a list or a function giving a list, of texts or {text}. */
  const listener = (o) => {
    const D = root.NaotaDictate;
    const recent = () => (typeof o.context === 'function' ? o.context() : o.context || []).map((m) => brief(m && m.text !== undefined ? m.text : m)).filter(Boolean);
    const session = D.create({
      context: recent,
      onText: o.onText,
      onState: (state) => o.onState(state === 'transcribing' ? 'converting' : state),
      onError: (code) => o.onError(code, code === 'nothing' && D.nothingKey ? D.nothingKey() : undefined),
    });
    return { start: () => session.start(), stop: () => session.stop(), cancel: () => session.cancel() };
  };
  const dictation = root.NaotaDictate ? {
    create: listener,
    join: (typed, spoken) => root.NaotaDictate.joinText(typed, spoken),
    isPhone: () => !!(root.NaotaDictate.isPhoneUA && root.NaotaDictate.isPhoneUA()),
  } : null;

  // ---- pins and long press
  const PIN_KINDS = { image: 'image', file: 'file', audio: 'voice' };
  const pinBar = {
    render: (host, bar) => root.NaotaPinBar.update(host, {
      pins: bar.pins, open: bar.open, menu: bar.menu || null, nameOf: bar.nameOf,
      read(pin) {
        const got = bar.contentOf(pin), kind = PIN_KINDS[got.kind];
        return { kind: kind || 'text', text: kind && kind !== 'image' ? got.name : got.text };
      },
    }),
    keys: (e) => root.NaotaPinBar.menuKeys(e),
  };
  function holdCard(box, find) {
    const describe = (node) => {
      const hit = find(node);
      return hit && {
        message: node, bubble: node.querySelector('.hthoai-bubble') || node, reactions: null, actions: hit.items,
        find: (mid) => box.querySelector('.hthoai-tin[data-mid="' + mid + '"]'),
      };
    };
    const target = (node) => { const hit = node.closest && find(node); return hit ? hit.target : null; };
    root.NaotaMessageGestures.attach(box, { hold: root.NaotaHoldSheet.holder(target, describe) });
  }
  // Boxes of the app that close themselves on Escape: name editor, picture viewer, (i) popup.
  const APP_BOXES = '.hopchu-bao, .nt-lb, .chuthich-noi, .nmsg-hold-shell';
  // Looked at before anyone hears the key: such a box may be gone by the time the inbox asks.
  let boxAtKey = false;
  root.addEventListener('keydown', () => { boxAtKey = !!document.querySelector(APP_BOXES); }, true);

  const rules = () => has('NaotaReplyPolicy');
  I.wiring = { brains, currentBrain, dictation, hint };
  I.use({
    t: (key, vars) => root.t(key, vars),
    lang: () => (root.NaotaI18n && root.NaotaI18n.locale()) || undefined,
    icon, hasIcon, logo,
    learnLogos: (channels) => { if (root.Icons && root.Icons.learnChannels) root.Icons.learnChannels(channels); },
    info: hint,
    dates, editLine, resizer, nameCard,
    brain: { current: currentBrain, list: brains },
    goPage() { const nav = root.Alpine && root.Alpine.store('nav'); if (nav && nav.go) nav.go('conversations'); },
    live: () => !!(root.NaotaWsOpen && root.NaotaWsOpen()),
    markdown: (text) => (root.mdToHtml ? root.mdToHtml(text, '') : I.esc(text)),
    silence: { label: (code) => (rules() ? rules().codeLabel(code) : ''), openRules: (bot) => { if (rules()) rules().openPanel(bot); } },
    openImage: (link) => { if (root.NaotaLightbox) root.NaotaLightbox.openFrom(link); else root.open(link.href, '_blank', 'noopener'); },
    pinBar, holdCard, enter, dictation,
    appBox: () => boxAtKey,
    isIos: () => !!(root.NaotaDictate && root.NaotaDictate.isIOS && root.NaotaDictate.isIOS()),
    partFile: (tab) => ({ bot: 'chatbots.js', kenh: 'channel-desk.js', thongke: 'shop-stats-tab.js' })[tab],
  });
})(typeof window === 'undefined' ? globalThis : window);
