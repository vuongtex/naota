/* The pinned bar at the top of the chat with Naota: reads the pins, changes them, goes to them. */
(function (root) {
  'use strict';
  const K = root.NaotaChatKit || require('./chat-kit.js');
  const P = root.NaotaPinBar || require('./pin-bar.js');

  const PAGES = 60;
  const FLASH_MS = 2000;
  const HEAD_ROOM = 12;
  const NEAR_END_PX = 80;

  function create(box) {
    const b = K.bag();
    let sid = '';
    let saved = []; // the server's list
    let shown = []; // the same, with the marks below laid over it
    // What the marks under the messages say and the list does not know yet: id -> {on, pin, until}.
    // The answer to request number `until`, or to a later one, knows better.
    const ahead = new Map();
    const seen = new Map(); // id -> the last mark seen, to tell a switch from a drawing
    const early = new WeakMap(); // the same for a message that has no id yet
    let loaded = false; // this chat's list has been read at least once
    let flying = 0;
    let used = 0; // the newest request whose answer is in `saved`
    let open = false;
    let menu = null;
    let asked = 0;
    let going = 0;
    let dropEscape = null;
    const changing = new Set();

    const sidNow = () => { const s = K.safely(K.host.chatId); return s == null || s === '' ? '' : String(s); };
    const path = () => '/sessions/' + encodeURIComponent(sid) + '/';
    const messages = () => Array.from(box.querySelectorAll('.msg'));
    const find = (mid) => messages().find((m) => m.getAttribute('data-mid') === mid) || null;

    // ---- drawing ------------------------------------------------------------------
    /** Run something that changes the height above the messages without moving what is being read. */
    function steady(change) {
      const atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < NEAR_END_PX;
      const top = box.getBoundingClientRect().top;
      const mark = atEnd ? null : messages().find((m) => m.getBoundingClientRect().bottom > top);
      const was = mark && mark.getBoundingClientRect().top;
      const changed = change();
      if (!changed) return;
      if (atEnd) box.scrollTop = box.scrollHeight;
      else if (mark) box.scrollTop += mark.getBoundingClientRect().top - was;
    }

    function draw() {
      // Until messages are there the page may still want to show its empty-chat welcome.
      const pins = messages().length ? shown : [];
      if (menu && !pins.some((p) => String(p.message_id) === menu)) menu = null;
      if (pins.length < 2) open = false;
      steady(() => P.update(box, {
        pins,
        open,
        menu,
        nameOf: (p) => (p.role === 'user' ? K.word('nnav.you') : K.safely(K.host.assistantName, '') || K.word('nnav.naota')),
      }, box));
      if ((open || menu) && !dropEscape) {
        dropEscape = K.pushEscape(() => { if (menu) menu = null; else open = false; draw(); });
      } else if (!open && !menu && dropEscape) {
        dropEscape();
        dropEscape = null;
      }
    }
    function shut() {
      if (!open && !menu) return;
      open = false;
      menu = null;
      draw();
    }

    // ---- the list ---------------------------------------------------------------------
    async function refresh() {
      follow();
      if (!sid) return;
      look();
      const turn = ++asked;
      flying++;
      const res = await K.call(path() + 'pins');
      flying--;
      if (turn <= used || sid !== sidNow()) return;
      if (!res.ok || !res.data || !Array.isArray(res.data.pins)) return; // keep what is on screen
      const gone = new Set(saved.filter((p) => p.gone).map((p) => String(p.message_id)));
      saved = res.data.pins;
      saved.forEach((p) => { if (gone.has(String(p.message_id)) && !find(String(p.message_id))) p.gone = true; });
      used = turn;
      loaded = true;
      ahead.forEach((a, mid) => { if (a.until <= turn || a.on === listed(mid)) ahead.delete(mid); });
      overlay();
    }

    const listed = (mid) => saved.some((p) => String(p.message_id) === mid);
    function overlay() {
      const added = [];
      ahead.forEach((a, mid) => { if (a.on && !listed(mid)) added.unshift(a.pin); });
      shown = added.concat(saved.filter((p) => { const a = ahead.get(String(p.message_id)); return !a || a.on; }));
      draw();
    }

    /** Notice a change of chat. True when it changed. */
    function follow() {
      const now = sidNow();
      if (now === sid) return false;
      sid = now;
      saved = [];
      shown = [];
      ahead.clear();
      seen.clear();
      loaded = false;
      open = false;
      menu = null;
      used = asked; // answers for the chat before come too late
      going++;
      draw();
      return true;
    }

    /** Note the marks of messages not met before; switched(mid, on, message) hears of every other change. */
    function look(switched) {
      messages().forEach((m) => {
        const mid = m.getAttribute('data-mid');
        const on = m.hasAttribute('data-pinned');
        if (!mid) { early.set(m, on); return; }
        if (!seen.has(mid)) seen.set(mid, early.has(m) ? early.get(m) : on);
        if (switched && seen.get(mid) !== on) { seen.set(mid, on); switched(mid, on, m); }
      });
    }
    const pinOf = (m) => ({
      message_id: m.getAttribute('data-mid'), role: m.classList.contains('tin-nguoi2') ? 'user' : 'assistant', text: m.getAttribute('data-md') || '',
    });

    /**
     * The page says marks changed. It says so when the owner switches one, and also once per pinned
     * message while drawing a chat; a drawing must not count against the list still on its way.
     */
    function readMarks() {
      if (follow()) refresh();
      look((mid, on, m) => {
        ahead.delete(mid); // so that the latest switch is the last in the map
        if (!loaded || flying || on !== listed(mid)) ahead.set(mid, { on, pin: pinOf(m), until: Infinity });
      });
      // Nothing read yet: show what is drawn, and let the first answer decide.
      if (!loaded) {
        messages().forEach((m) => {
          const mid = m.getAttribute('data-mid');
          if (mid && m.hasAttribute('data-pinned') && !ahead.has(mid)) ahead.set(mid, { on: true, pin: pinOf(m), until: asked });
        });
      }
      overlay();
    }

    async function change(mid, act) {
      if (changing.has(mid)) return;
      changing.add(mid);
      menu = null;
      draw();
      const at = sid;
      const res = await K.call(path() + 'messages/' + encodeURIComponent(mid) + '/pin', act === 'top' ? { pinned: true, top: true } : { pinned: false });
      changing.delete(mid);
      if (!res.ok || !res.data || res.data.ok === false) {
        K.say(K.word('pin.err', { err: res.status ? K.reasonOf(res) : K.word('nnav.offline') }));
        return;
      }
      if (at !== sidNow()) return;
      const pin = saved.find((p) => String(p.message_id) === mid);
      const rest = saved.filter((p) => p !== pin);
      saved = act === 'top' && pin ? [pin].concat(rest) : rest;
      ahead.delete(mid);
      used = asked; // answers on their way are older than this
      overlay();
      if (act !== 'top') K.safely(() => K.host.setPinMark(mid, false));
      refresh();
    }

    // ---- going to a pinned message --------------------------------------------------------
    async function goTo(id) {
      const mid = String(id);
      const turn = ++going;
      const at = sidNow();
      shut();
      const res = await K.pageBack({
        limit: PAGES,
        alive: () => turn === going && sidNow() === at,
        find: () => find(mid),
      });
      if (res.hit) {
        const bar = box.querySelector('.nnav-pins'); // it stays on top of the messages
        K.reveal(box, res.hit.getBoundingClientRect(), (bar ? bar.offsetHeight : 0) + HEAD_ROOM);
        K.flash(res.hit, 'pin-flash', FLASH_MS);
        return true;
      }
      if (res.why === 'end') {
        K.say(K.word('pin.gone'));
        const lost = shown.find((p) => String(p.message_id) === mid);
        if (lost) { lost.gone = true; draw(); }
      } else if (res.why === 'failed') K.say(K.word('nnav.load_failed'));
      else if (res.why === 'limit') K.say(K.word('nnav.too_far'));
      return false;
    }

    // ---- wiring ---------------------------------------------------------------------------------
    b.on(box, 'click', (e) => {
      const hit = (sel) => e.target.closest(sel);
      if (!hit('.nnav-pins')) return;
      if (hit('[data-pin-act]')) {
        const item = hit('[data-pin-act]');
        change(item.getAttribute('data-mid'), item.getAttribute('data-pin-act'));
      } else if (hit('[data-pin-menu]')) {
        const mid = hit('[data-pin-menu]').getAttribute('data-pin-menu');
        menu = menu === mid ? null : mid;
        draw();
      } else if (hit('.ghim-them') || hit('.ghim-less')) {
        open = !!hit('.ghim-them') && !open;
        menu = null;
        draw();
      } else if (hit('[data-pin-go]')) goTo(hit('[data-pin-go]').getAttribute('data-pin-go'));
      else if (menu) { menu = null; draw(); }
    });
    b.on(box, 'keydown', P.menuKeys);
    b.on(root.document, 'pointerdown', (e) => { if (!e.target.closest || !e.target.closest('.nnav-pins')) shut(); }, true);
    b.on(box, 'nt-pins', readMarks);
    b.on(box, 'nt-pins-saved', () => {
      ahead.forEach((a) => { a.until = Math.min(a.until, asked + 1); });
      refresh();
    });
    b.on(root, 'naota:i18n', draw);
    const reload = () => { if (follow()) refresh(); else { look(); draw(); } };
    if (root.MutationObserver) {
      const eye = new root.MutationObserver(reload); // the page redraws the frame, or loads another chat
      eye.observe(box, { childList: true });
      b.add(() => eye.disconnect());
    }
    K.onConnect.add(reload);
    b.add(() => K.onConnect.delete(reload));
    b.add(() => { saved = []; shown = []; ahead.clear(); used = Infinity; going++; draw(); });
    refresh();
    return { refresh, goTo, dispose: b.dispose };
  }

  let live = null;
  /** Starts by itself when the page is ready; does nothing on a page with no chat. */
  function start() {
    const box = root.document && root.document.getElementById('chatArea');
    if (box && !live) live = create(box);
    return live;
  }
  function stop() { if (live) live.dispose(); live = null; }

  const api = {
    start, stop, create,
    refresh: () => (live ? live.refresh() : Promise.resolve()),
    goTo: (mid) => (live ? live.goTo(mid) : Promise.resolve(false)),
  };
  root.NaotaChatPins = api;
  if (root.addEventListener) root.addEventListener('DOMContentLoaded', start, { once: true });
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
