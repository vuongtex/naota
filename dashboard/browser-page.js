/* The Browse page: a real browser that runs where NAOTA runs, shown here.
   The page only draws the last `state` it was told and sends back what the owner does.
   window.NaotaBrowser.render(box) and window.NaotaBrowser.leave() are all the app needs. */
(function () {
  'use strict';

  const NARROW = 860; // imposed
  const MODE_KEY = 'naota.browser.mode', OPEN_KEY = 'naota.browser.open'; // imposed
  const CALM = 100; // ms without a resize before the server hears of the new frame: the longest wait nobody notices
  const HINT = 5000; // ms, imposed
  const ASKED_MOST = 60; // numbered requests remembered: 30 tabs, each opened once and sent somewhere once

  const { t, el, say, sayAgain, words, icon, setIcon, put, button, iconButton } = window.NaotaBrowserKit;
  const boxes = window.NaotaBrowserBoxes;
  let running = null;

  const stored = (work) => { try { return work(); } catch (_) { return null; } }; // storage may be switched off
  const setValue = (input, text) => { if (input.value !== text) input.value = text; };
  const composing = (e) => e.isComposing || e.keyCode === 229;
  /** Text that is nobody's translation: names, answers of the server. */
  const putPlain = (node, text) => { node.nbWords = []; put(node, text); };

  function hostOf(url) {
    const found = /^[a-z][a-z\d+.-]*:\/\/([^/?#]+)/i.exec(url);
    return found ? found[1].replace(/^.*@/, '') : url;
  }

  /** Only `https://` is left out, and only then the slash that ends a bare site. */
  function pretty(url) {
    const short = url.replace(/^https:\/\//i, '');
    return short !== url && /^[^/?#]+\/$/.test(short) ? short.slice(0, -1) : short;
  }

  /** What the Logins page left for us. Read once, then gone. */
  function takeOrder() {
    return stored(() => {
      const text = sessionStorage.getItem(OPEN_KEY);
      sessionStorage.removeItem(OPEN_KEY);
      const order = JSON.parse(text);
      return order && (typeof order.url === 'string' || typeof order.login_id === 'string')
        ? { type: 'sign_in', url: String(order.url || ''), login_id: String(order.login_id || ''), fresh: order.fresh === true } : null;
    });
  }

  function start(holder) {
    const brain = (window.currentBrainPath && window.currentBrainPath()) || 'brain';
    const offs = [], timers = {};
    const listen = (target, type, run, options) => { target.addEventListener(type, run, options); offs.push(() => target.removeEventListener(type, run, options)); };
    const after = (name, ms, run) => { clearTimeout(timers[name]); timers[name] = setTimeout(run, ms); };

    let wire = null, status = 'connecting', state = null;
    let firstState = true, willing = true, powerAsked = false, order = takeOrder();
    let chosen = stored(() => localStorage.getItem(MODE_KEY));
    if (chosen !== 'desktop' && chosen !== 'mobile') chosen = null;
    let count = 0;
    const asked = new Map(); // number -> what it was about
    const typed = new Map(); // tab -> text in its start page
    let coming = [], ahead = null; // new tabs on their way; the one shown before it exists
    let draft = null, editing = false; // the address bar's own text
    let typable = false, raised = false, freshFile = false, copying = null, downloads = null, updatePanel = null;
    let frame = 0, over = false, lastView = '', hinted = false, startKey = null, coverRun = null;

    const narrow = () => window.innerWidth <= NARROW;
    const mode = () => chosen || (narrow() ? 'mobile' : 'desktop');
    const on = () => status === 'open' && !!state && state.power === 'on';
    /** Switched off or failed: the tabs are kept, but none is shown. */
    const resting = () => !state || state.power === 'off' || state.power === 'failed';
    const shownTabs = () => (resting() ? [] : state.tabs);
    const current = () => shownTabs().find((tab) => tab.id === state.active) || null;
    const send = (message) => (on() ? wire.send(message) : false);

    function numbered(about, message) {
      count += 1;
      asked.set(count, about);
      if (asked.size > ASKED_MOST) asked.delete(asked.keys().next().value);
      return send({ ...message, n: count });
    }

    // --- the parts, built once ---
    const history = (act) => { const tab = current(); if (tab) send({ type: 'history', tab: tab.id, act }); };
    const typing = { type: 'text', inputMode: 'url', autocomplete: 'off', autocapitalize: 'off', spellcheck: false, enterkeyhint: 'go' };

    const back = iconButton('button.nb-icon', 'arrow-left', 'brw.back', () => history('back'));
    const forward = iconButton('button.nb-icon', 'arrow-right', 'brw.forward', () => history('forward'));
    const reload = iconButton('button.nb-icon', 'rotate-cw', 'brw.reload', () => history(current() && current().loading ? 'stop' : 'reload'));
    const lock = icon('search'), bar = say(el('input.nb-bar', typing), 'brw.addr_ph', null, 'aria-label'), address = el('div.nb-address', {}, lock, bar);
    const key = button('button.nb-key', 'key-round', null, openSave), keyName = el('span.nb-label');
    key.append(keyName);
    const files = iconButton('button.nb-icon', 'download', 'brw.downloads', openDownloads);
    const tabNumber = el('span.nb-square'), tabCount = say(button('button.nb-icon.nb-count', null, null, openTabs), 'brw.tabs', null, 'title');
    tabCount.append(tabNumber);
    const keyboard = iconButton('button.nb-icon.nb-ready', 'keyboard', 'brw.keyboard', toggleKeyboard);
    const menu = iconButton('button.nb-icon', 'ellipsis', 'brw.more', openMenu);
    const tools = el('div.nb-tools', { role: 'toolbar' }, back, forward, reload, address, key, files, tabCount, keyboard, menu);

    const strip = el('div.nb-strip'), add = iconButton('button.nb-icon.nb-add', 'plus', 'brw.new_tab', newTab);
    const tabs = say(el('div.nb-tabs', { role: 'navigation' }, strip, add), 'brw.tabs', null, 'aria-label');

    const canvas = el('canvas.nb-canvas'), surface = el('div.nb-surface', {}, canvas);
    const field = say(el('textarea.nb-field', { autocomplete: 'off', autocapitalize: 'off', autocorrect: 'off', spellcheck: false, rows: 1 }), 'nb.field', null, 'aria-label');
    const startInput = say(say(el('input.nb-big', typing), 'brw.home_ph', null, 'aria-label'), 'brw.home_ph', null, 'placeholder');
    const startGo = iconButton('button.nb-go', 'arrow-right', 'brw.home_go', submitStart);
    const startPage = el('div.nb-start', { hidden: true }, el('div.nb-disc', {}, icon('globe')), el('div.nb-start-row', {}, icon('search'), startInput, startGo));
    const coverIcon = icon('globe'), coverTitle = el('strong'), coverText = el('div.nb-cover-text'), coverMark = icon('power'), coverLabel = el('span.nb-label');
    const coverButton = el('button.nb-button.nb-main', {}, coverMark, coverLabel);
    const cover = el('div.nb-cover', { hidden: true, role: 'status' }, el('div.nb-card', {}, el('div.nb-disc', {}, coverIcon), coverTitle, coverText, coverButton));
    const progress = el('div.nb-progress', { hidden: true }), zoomed = el('span'), percent = el('button.nb-percent', { hidden: true }, icon('search'), zoomed, words('brw.zoom_reset'));
    const hint = words('brw.pinch_hint', null, 'div.nb-hint');
    hint.hidden = true;
    const stage = el('div.nb-stage', {}, surface, field, startPage, cover, progress, percent, hint);
    const root = el('div.nb', {}, tools, tabs, stage);
    holder.replaceChildren(root);

    const toasts = boxes.toasts(root), toast = toasts.show;
    const panels = boxes.panels(root, narrow);
    const dialog = boxes.pageDialog(stage, (answer) => send({ type: 'answer', ...answer }));
    const logins = () => window.NaotaNav.go('logins');

    const picture = window.NaotaBrowserPicture.create(surface, canvas, {
      active: () => (on() ? state.active : 0),
      seen: (number) => { if (wire) wire.send({ type: 'seen', number }); },
      changed: () => draw(),
    });
    const hands = window.NaotaBrowserHands.create(surface, field, {
      picture,
      send,
      copy,
      touchPage: () => mode() === 'mobile',
      ready: () => on() && !startShown(),
      leave: () => bar.focus(),
      tooLong: () => toast(t('nb.too_long'), { error: true }),
    });

    // --- the line ---
    const heard = new Map([['state', gotState], ['refused', gotRefusal], ['copied', gotCopy], ['field', gotField], ['file', gotFile],
      ['notice', ({ text }) => { if (text) toast(String(text), { error: true }); }]]);
    wire = window.NaotaBrowserWire.open({
      address() {
        // Coming back by itself must not wake what the owner has switched off.
        const rest = !willing && state && state.power === 'off' && state.why === 'owner';
        willing = false;
        return `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/browser?brain=${encodeURIComponent(brain)}&wake=${rest ? 0 : 1}`;
      },
      opened() {
        firstState = true;
        lastView = '';
        tellView();
        if (document.visibilityState === 'hidden') tellWatching();
      },
      status(name) {
        status = name;
        if (name !== 'open') { powerAsked = false; dialog.again(); }
        draw();
      },
      picture: (buffer) => picture.receive(buffer),
      message: (message) => { const act = heard.get(message.type); if (act) act(message); },
    });

    function gotState(next) {
      if (!Array.isArray(next.tabs)) return;
      if (!state || state.power !== next.power) powerAsked = false;
      if (!state || state.active !== next.active) typable = false;
      state = next;
      for (const wanted of [...coming]) {
        const tab = state.tabs.find((one) => one.ref && one.ref === wanted.ref);
        if (tab) {
          coming = coming.filter((one) => one !== wanted);
          if (ahead === wanted) ahead = null;
          typed.set(tab.id, wanted.text);
          if (wanted.go) go(tab.id, wanted.text);
        } else if (firstState || state.power !== 'on') { // the request died with the old line; the words stay
          wanted.lost = true;
          wanted.go = false;
        }
      }
      firstState = false;
      for (const id of [...typed.keys()]) {
        const tab = state.tabs.find((one) => one.id === id);
        if (!tab || tab.url) typed.delete(id);
      }
      if (draft && !editing) {
        const owner = state.tabs.find((one) => one.id === draft.tab);
        draft.moved = draft.moved || !!(owner && owner.loading);
        if (!owner || owner.url !== draft.url || (draft.sent && draft.moved && !owner.loading)) draft = null;
      }
      if (order && send(order)) order = null;
      draw();
    }

    function gotRefusal({ n, text }) {
      const what = asked.get(n) || {};
      asked.delete(n);
      if (what.wanted) {
        coming = coming.filter((one) => one !== what.wanted);
        if (ahead === what.wanted) ahead = null;
      } else if (what.bar && !editing) {
        const tab = state && state.tabs.find((one) => one.id === what.tab);
        if (tab) draft = { tab: tab.id, text: what.text, url: tab.url };
      }
      if (text) toast(String(text), { error: true });
      draw();
    }

    function gotField({ editable }) {
      typable = editable === true;
      if (!typable && raised) { raised = false; if (hands.typing()) hands.rest(); }
      draw();
    }

    function gotFile(file) {
      const name = String(file.name || '');
      if (file.state === 'saved') {
        toast(t('brw.dl_done', { name }), { label: t('brw.open'), run: () => window.NaotaOpenFiles(file.path) });
        if (downloads) downloads.refresh(); else freshFile = true;
        draw();
      } else if (file.state === 'too_big') toast(t('brw.dl_too_big', { mb: file.limit_mb }), { error: true });
      else if (file.state === 'cancelled') toast(t('brw.dl_cancelled', { name }), { error: true });
      else toast(file.text ? String(file.text) : t('nb.file_failed', { name }), { error: true });
    }

    // --- going places ---
    function go(tab, text, fromBar) { return numbered({ tab, text, bar: !!fromBar }, { type: 'go', tab, text }); }

    function request(wanted) {
      wanted.lost = false;
      numbered({ wanted }, { type: 'open_tab', ref: wanted.ref });
    }

    const canAdd = () => on() && state.tabs.length + coming.filter((one) => !one.lost).length < state.max_tabs;

    /** The start page of the new tab is shown before the tab exists, so what is typed right away has a home. */
    function newTab() {
      if (!canAdd()) return;
      const wanted = { ref: `p${Math.random().toString(36).slice(2)}`, text: '', go: false, lost: false };
      coming.push(wanted);
      ahead = wanted;
      panels.close();
      request(wanted);
      drawNow(); // at once: a phone raises its keyboard only inside the tap
      startInput.focus({ preventScroll: true });
    }

    function goAhead(text) {
      ahead.text = text;
      ahead.go = true;
      if (ahead.lost) request(ahead);
    }

    function show(id) { ahead = null; panels.close(); send({ type: 'show_tab', tab: id }); draw(); }
    function shut(id) { send({ type: 'close_tab', tab: id }); }

    function submitStart() {
      const text = startInput.value.trim();
      if (!text) return;
      if (!on()) toast(t('brw.net_error'), { error: true });
      else if (ahead) goAhead(text);
      else go(state.active, text);
    }

    startInput.addEventListener('input', () => {
      if (ahead) ahead.text = startInput.value;
      else if (current()) typed.set(current().id, startInput.value);
    });
    startInput.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !composing(e)) { e.preventDefault(); submitStart(); } });

    let entered = false;
    bar.addEventListener('focus', () => {
      const tab = current();
      editing = entered = true;
      setValue(bar, draft && tab && draft.tab === tab.id ? draft.text : (tab && !ahead && tab.url) || '');
      bar.select();
    });
    bar.addEventListener('mouseup', (e) => {
      // The press that brought us here put the cursor down: select again, unless some text was dragged over.
      if (entered && bar.selectionStart === bar.selectionEnd) { e.preventDefault(); bar.select(); }
      entered = false;
    });
    bar.addEventListener('input', () => {
      const tab = current();
      entered = false;
      draft = { tab: tab ? tab.id : 0, text: bar.value, url: tab ? tab.url : '' };
    });
    bar.addEventListener('blur', () => { editing = false; draw(); });
    bar.addEventListener('keydown', (e) => {
      if (composing(e)) return;
      if (e.key === 'Escape') { e.stopPropagation(); draft = null; leaveBar(); return; }
      if (e.key !== 'Enter') return;
      e.preventDefault();
      const text = bar.value.trim(), tab = current();
      if (!text || !tab) return;
      if (!on()) { toast(t('brw.net_error'), { error: true }); return; }
      if (startShown()) { setValue(startInput, text); typed.set(tab.id, text); }
      if (ahead) { draft = null; goAhead(text); }
      else { draft = { tab: tab.id, text, url: tab.url, sent: true }; go(tab.id, text, true); }
      leaveBar();
    });
    function leaveBar() { bar.blur(); if (!narrow() && !startShown()) hands.type(); }

    // --- copying ---
    function copy(cut) {
      if (copying && copying.fail) copying.fail(new Error('asked again'));
      const job = {}, clip = navigator.clipboard;
      if (clip && clip.write && window.ClipboardItem) {
        // Safari allows writing only inside the press, so start now and fill in later.
        const text = new Promise((fill, fail) => { job.fill = fill; job.fail = fail; });
        const quiet = (promise) => { promise.catch(() => {}); return promise; };
        quiet(text);
        try {
          job.written = quiet(clip.write([new ClipboardItem({ 'text/plain': quiet(text.then((s) => new Blob([s], { type: 'text/plain' }))) })]));
        } catch (_) { job.written = null; }
      }
      copying = job;
      send({ type: 'copy', cut: !!cut });
    }

    async function gotCopy(message) {
      const text = String(message.text || ''), job = copying || {}, clip = navigator.clipboard;
      const worked = (promise) => promise.then(() => true, () => false);
      copying = null;
      if (!text) {
        if (job.fail) job.fail(new Error('nothing selected'));
        toast(t('brw.copy_empty'), { error: true });
        return;
      }
      let done = false;
      if (job.written) { job.fill(text); done = await worked(job.written); }
      if (!done && clip && clip.writeText) done = await worked(clip.writeText(text));
      if (running !== me) return;
      if (done) { toast(t('brw.copied')); return; }
      panels.close();
      boxes.fillCopy(panels.open('copy', menu, 'brw.copy_title', { centre: true, lent: true }), text, () => panels.close(true));
      panels.settle();
    }

    // --- panels ---
    const app = {
      state: () => state,
      tabs: shownTabs,
      tab: current,
      on,
      fresh: () => freshFile,
      add: newTab,
      downloads: () => openDownloads(),
      history: (act) => { panels.close(); history(act); },
      copy: () => { panels.close(); copy(false); },
      powerOff: () => { panels.close(); send({ type: 'power', on: false }); },
      setMode: (next) => { panels.close(true); setMode(next); },
      narrow, mode, show, shut, canAdd, paint, logins,
    };

    function openPanel(name, anchor, label, fill, { closed, lent } = {}) {
      const box = panels.open(name, anchor, label, { lent, closed() { updatePanel = null; if (closed) closed(); } });
      if (!box) return;
      fill(box);
      if (updatePanel) updatePanel();
      panels.settle([...box.querySelectorAll('button')].find((node) => !node.disabled && !node.closest('[hidden]')));
    }
    function openMenu() { openPanel('menu', menu, 'brw.more', (box) => { updatePanel = boxes.fillMenu(box, app); }); }
    function openTabs() { if (state) openPanel('tabs', tabCount, 'brw.tabs', (box) => { updatePanel = boxes.fillTabs(box, app); }); }
    function openSave() {
      const tab = current();
      if (!tab || !tab.site) return;
      openPanel('save', key, 'brw.save_login', (box) => boxes.fillSave(box, {
        close: () => panels.close(true),
        settle: () => panels.arrange(),
        pretty,
        failed: (text) => toast(text, { error: true }),
        saved(live) {
          if (live) panels.close(true);
          toast(t('brw.saved'), { label: t('brw.view_btn'), run: logins });
        },
      }, tab.id));
    }
    function openDownloads() {
      if (!window.NaotaBrowserDownloads) { toast(t('nb.downloads_missing'), { error: true }); return; }
      openPanel('downloads', narrow() ? menu : files, 'brw.downloads', (box) => {
        const inside = el('div');
        box.append(inside);
        freshFile = false;
        downloads = window.NaotaBrowserDownloads.open(inside, { brain, narrow, toast, close: () => panels.close(true), view: (kind) => panels.centre(kind === 'clean', kind === 'clean' ? 'brw.clean_title' : 'brw.downloads') });
      }, { lent: narrow(), closed() { if (downloads) downloads.close(); downloads = null; } });
      draw();
    }

    // --- a phone's keyboard comes and goes by this button only ---
    keyboard.addEventListener('mousedown', (e) => e.preventDefault()); // pressing it must not take the keyboard away first
    function toggleKeyboard() {
      if (startShown()) startInput.focus({ preventScroll: true });
      else if (hands.typing()) { raised = false; hands.rest(); }
      else if (on()) { raised = true; hands.type(); }
    }

    // --- frame and theme ---
    function setMode(next) {
      chosen = next;
      stored(() => localStorage.setItem(MODE_KEY, next));
      picture.reset();
      tellView();
      draw();
    }

    function dark() {
      const [r, g, b] = (getComputedStyle(root).backgroundColor.match(/[\d.]+/g) || [255, 255, 255]).map(Number);
      return r * 0.299 + g * 0.587 + b * 0.114 < 128;
    }

    function tellView() {
      const w = stage.clientWidth, h = stage.clientHeight;
      if (!w || !h || !wire) return;
      const view = { type: 'view', w, h, dpr: window.devicePixelRatio || 1, narrow: narrow(), mode: mode(), theme: dark() ? 'dark' : 'light' };
      const text = JSON.stringify(view);
      if (text !== lastView && wire.send(view)) lastView = text;
    }

    function tellWatching() { wire.send({ type: 'watching', on: document.visibilityState !== 'hidden' }); }

    function resized() {
      picture.layout();
      panels.arrange();
      draw();
      after('view', CALM, tellView);
    }

    listen(window, 'resize', resized);
    if (window.ResizeObserver) {
      const watcher = new ResizeObserver(resized);
      watcher.observe(stage);
      offs.push(() => watcher.disconnect());
    }
    listen(window, 'naota-theme-change', () => after('theme', 0, tellView)); // once the new colours are in place
    listen(window, 'naota:i18n', () => { sayAgain(); if (downloads) downloads.again(); draw(); });
    listen(window, 'online', () => wire.hurry());
    listen(document, 'visibilitychange', () => { tellWatching(); if (document.visibilityState !== 'hidden') wire.hurry(); });
    // A ring around what has the keyboard is for people who came by Tab, not for a mouse or a finger.
    listen(window, 'keydown', (e) => { if (e.key === 'Tab' && e.target !== field) root.classList.add('nb-keys'); }, true);
    listen(root, 'pointerdown', () => root.classList.remove('nb-keys'), true);
    for (const type of ['focus', 'blur']) listen(field, type, () => draw());
    listen(root, 'keydown', (e) => {
      if (e.key !== 'Escape' || !panels.name() || dialog.open()) return;
      e.preventDefault();
      panels.close(true);
    });
    percent.addEventListener('click', () => picture.reset());
    coverButton.addEventListener('click', () => { if (coverRun) coverRun(); });

    // --- drawing: change only what differs ---
    function draw() { if (!frame && !over) frame = requestAnimationFrame(drawNow); }

    function startShown() {
      if (!state || state.power !== 'on' || (status !== 'open' && status !== 'lost')) return false;
      const tab = current();
      return !!ahead || (!!tab && tab.ours && !tab.url && !tab.loading && !tab.broken);
    }

    function paint(row, tab) {
      const name = tab.title || (tab.url ? hostOf(tab.url) : t('brw.new_tab'));
      put(row.name, name);
      if (row.address) put(row.address, pretty(tab.url));
      put(row.open, tab.url ? `${name}\n${tab.url}` : name, 'title');
      setIcon(row.mark, tab.broken ? 'triangle-alert' : tab.loading ? 'loader-circle' : 'globe');
      row.mark.classList.toggle('nb-spin', !!tab.loading && !tab.broken);
      const now = tab.id === state.active && !ahead;
      row.node.classList.toggle('nb-now', now);
      row.node.classList.toggle('nb-asleep', !!tab.asleep && !row.address); // only the strip pales them
      put(row.open, now ? 'page' : 'false', 'aria-current');
    }

    const drawStrip = boxes.rows(strip, (id) => {
      const mark = icon('globe'), name = el('span.nb-name'), open = el('button.nb-tab-open', { on: { click: () => show(id) } }, mark, name);
      const node = el('div.nb-tab', {
        on: {
          mousedown: (e) => { if (e.button === 1) e.preventDefault(); },
          auxclick: (e) => { if (e.button === 1) { e.preventDefault(); shut(id); } },
        },
      }, open, iconButton('button.nb-tab-shut', 'x', 'brw.close_tab', () => shut(id)));
      return { node, mark, name, open };
    }, paint);

    function drawNow() {
      if (frame) cancelAnimationFrame(frame);
      frame = 0;
      const small = narrow(), live = on(), tab = current(), shown = startShown();
      const loading = !!tab && tab.loading && !ahead;
      drawTools(tab, live, small, loading, shown);
      drawStrip(shownTabs());
      if (updatePanel && state) updatePanel();
      drawStart(shown, small);
      dialog.show(live || (status === 'lost' && state && state.power === 'on') ? state.dialog : null);
      const about = coverNow(tab, shown);
      drawCover(about);
      progress.hidden = !(live && loading && !shown);
      const drawn = !!tab && !shown && picture.showing() === tab.id && (live || status === 'taken');
      surface.classList.toggle('nb-empty', !drawn);

      const enlarged = drawn && picture.zoom() > 1;
      percent.hidden = !enlarged;
      if (enlarged) put(zoomed, `${Math.round(picture.zoom() * 100)}% · `);
      const hinting = drawn && small && mode() === 'desktop' && !enlarged;
      if (hinting && !hinted) {
        hinted = true;
        hint.hidden = false;
        after('hint', HINT, () => { hint.hidden = true; });
      } else if (!hinting) hint.hidden = true;
    }

    function drawTools(tab, live, small, loading, shown) {
      root.classList.toggle('nb-narrow', small);
      for (const node of [forward, reload, files]) node.hidden = small;
      tabs.hidden = small || !live;
      tabCount.hidden = !small;
      keyboard.hidden = !small && !(window.matchMedia && window.matchMedia('(pointer: coarse)').matches);
      if (key.parentNode !== (small ? address : tools)) { if (small) address.append(key); else tools.insertBefore(key, files); }

      back.disabled = !live || !tab || !tab.back || !!ahead;
      forward.disabled = !live || !tab || !tab.forward || !!ahead;
      reload.disabled = !live || !tab || !!ahead;
      setIcon(reload.children[0], loading ? 'x' : 'rotate-cw');
      for (const where of ['aria-label', 'title']) say(reload, loading ? 'brw.stop' : 'brw.reload', null, where);

      const url = tab && !ahead ? tab.url : '';
      if (!live && editing) bar.blur(); // a field switched off under the cursor would never say so
      bar.disabled = keyboard.disabled = !live;
      say(bar, small ? 'brw.addr_ph_short' : 'brw.addr_ph', null, 'placeholder');
      if (!editing) setValue(bar, draft && tab && draft.tab === tab.id && !ahead ? draft.text : pretty(url));
      setIcon(lock, /^https:/i.test(url) ? 'lock' : /^http:/i.test(url) ? 'globe' : 'search');

      const login = tab && tab.login;
      key.hidden = !(live && url && tab.site);
      key.classList.toggle('nb-held', !!login);
      if (login) putPlain(keyName, String(login.name)); else say(keyName, 'brw.save_login');
      for (const where of ['aria-label', 'title']) say(key, login ? 'brw.saved_as' : 'brw.save_login', { name: login ? login.name : '' }, where);

      files.classList.toggle('nb-dot', freshFile);
      menu.classList.toggle('nb-dot', freshFile && small);
      keyboard.classList.toggle('nb-dot', live && typable && !hands.typing());
      add.disabled = !canAdd();
      put(tabNumber, String(shownTabs().length));
      put(tabCount, `${t('brw.tabs')} ${shownTabs().length}/${state ? state.max_tabs : 0}`, 'aria-label');
    }

    function drawStart(shown, small) {
      const focused = startInput === document.activeElement;
      startPage.hidden = !shown;
      const next = shown ? ahead || state.active : null;
      if (next === startKey) return;
      startKey = next;
      if (!shown) {
        if (focused) { if (small) startInput.blur(); else hands.type(); }
        return;
      }
      setValue(startInput, (ahead ? ahead.text : typed.get(next)) || '');
      const now = document.activeElement, busy = now && now !== field && /^(INPUT|TEXTAREA)$/.test(now.tagName);
      if (!small && !busy && !panels.name() && !state.dialog) startInput.focus({ preventScroll: true });
    }

    /** What to say instead of a picture, or null. */
    function coverNow(tab, shown) {
      const spin = { icon: 'loader-circle', spin: true }, warn = { icon: 'triangle-alert', title: 'brw.error_t' };
      if (status === 'denied') return { ...warn, text: 'brw.signin_needed' };
      if (status === 'taken') return { icon: 'monitor-smartphone', title: 'brw.other_t', text: 'brw.other_p', key: 'brw.use_here', run: () => { willing = true; wire.retry(); } };
      if (status === 'lost') return { ...spin, title: 'brw.reconnecting' };
      if (status === 'connecting' || !state || state.power === 'starting') return { ...spin, title: 'brw.starting' };
      if (state.power === 'off') {
        const text = { idle: 'brw.off_idle', crashed: 'brw.off_crash' }[state.why] || 'brw.off_manual';
        return { icon: 'power', title: 'brw.off_t', text, vars: { min: state.idle_min }, mark: 'power', key: 'brw.turn_on', run: powerOn };
      }
      if (state.power === 'failed') {
        const none = { icon: 'globe', title: 'brw.missing_t' };
        const way = { missing: { ...none, mark: 'download', key: 'brw.missing_btn', run: () => window.NaotaNav.go('plugins') }, no_libs: none, disabled: warn }[state.code]
          || { ...warn, mark: 'rotate-cw', key: 'brw.retry', run: powerOn };
        return { ...way, plain: String(state.text || '') };
      }
      if (shown || !tab) return null;
      if (tab.broken) return { icon: 'triangle-alert', title: 'brw.crashed_t', mark: 'rotate-cw', key: 'brw.reload', run: () => history('reload') };
      return picture.showing() ? null : { ...spin, title: 'common.loading' }; // only before the very first picture
    }

    function powerOn() { if (!powerAsked && status === 'open') powerAsked = wire.send({ type: 'power', on: true }); }

    function drawCover(about) {
      cover.hidden = !about;
      if (!about) return;
      cover.classList.toggle('nb-taken', status === 'taken');
      setIcon(coverIcon, about.icon);
      coverIcon.classList.toggle('nb-spin', !!about.spin);
      say(coverTitle, about.title);
      coverText.hidden = !(about.text || about.plain);
      if (about.text) say(coverText, about.text, about.vars); else putPlain(coverText, about.plain || '');
      coverButton.hidden = !about.key;
      coverRun = about.run || null;
      if (!about.key) return;
      say(coverLabel, about.key);
      coverMark.hidden = !about.mark;
      if (about.mark) setIcon(coverMark, about.mark);
    }

    const me = {
      holder,
      root,
      stop() {
        over = true;
        if (frame) cancelAnimationFrame(frame);
        offs.forEach((off) => off());
        Object.values(timers).forEach(clearTimeout);
        panels.close();
        toasts.close();
        hands.close();
        picture.close();
        wire.close();
        root.remove();
      },
    };
    drawNow();
    return me;
  }

  window.NaotaBrowser = {
    render(holder) {
      if (running && running.holder === holder && running.root.isConnected) return;
      window.NaotaBrowser.leave();
      running = start(holder);
    },
    leave() {
      const last = running;
      running = null;
      if (last) last.stop();
    },
  };
})();
