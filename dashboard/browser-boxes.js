/* What opens over the Browse page: the toast, panels, the web page's own dialogs,
   the menu, the tab list, the box that saves a login, and hand copying.
   Nothing here is rebuilt when the browser's state changes, so nothing typed is lost. */
(function () {
  'use strict';

  const NAME_MOST = 80; // imposed
  const TOAST = 4000, TOAST_WITH_BUTTON = 7000; // ms, imposed
  const EDGE = 12, UNDER = 6; // imposed: distance from the page's edge, and from the button above
  const { t, el, say, put, words, icon, setIcon, info, once, button, iconButton, head, fold, warning, ask, holdFocus } = window.NaotaBrowserKit;
  const composing = (e) => e.isComposing || e.keyCode === 229;

  // --- the toast: one at a time ---

  function toasts(root) {
    const place = el('div.nb-toasts', { role: 'status', 'aria-live': 'polite' });
    let timer = 0;
    root.append(place);
    const drop = () => { clearTimeout(timer); place.replaceChildren(); };
    return {
      show(text, { error, label, run } = {}) {
        drop();
        place.append(el(error ? 'div.nb-toast.nb-bad' : 'div.nb-toast', {}, icon(error ? 'triangle-alert' : 'circle-check'), el('span.nb-said', { textContent: text }),
          label && el('button.nb-button.nb-small', { textContent: label, on: { click: () => { drop(); run(); } } })));
        timer = setTimeout(drop, label ? TOAST_WITH_BUTTON : TOAST);
      },
      close: drop,
    };
  }

  // --- panels: one at a time ---

  /** Hangs under its button on a wide screen, is pulled from the bottom on a narrow one, or lies in the middle. */
  function panels(root, narrow) {
    let now = null;
    function arrange() {
      if (!now) return;
      const { box, anchor, scrim } = now, kind = now.centre ? 'centre' : narrow() ? 'sheet' : 'under';
      box.className = `nb-panel nb-${kind}`;
      scrim.className = kind === 'under' ? 'nb-scrim' : 'nb-scrim nb-shade';
      box.style.right = box.style.top = '';
      if (kind !== 'under') return;
      const frame = root.getBoundingClientRect(), from = anchor.getBoundingClientRect(), width = box.getBoundingClientRect().width;
      box.style.right = `${Math.max(EDGE, Math.min(frame.right - from.right, frame.width - width - EDGE))}px`;
      box.style.top = `${from.bottom - frame.top + UNDER}px`;
    }
    function close(back) {
      if (!now) return;
      const { box, scrim, anchor, closed } = now;
      now = null;
      box.remove();
      scrim.remove();
      anchor.setAttribute('aria-expanded', 'false');
      if (closed) closed();
      if (back && !anchor.hidden) anchor.focus();
    }
    return {
      close,
      arrange,
      name: () => (now ? now.name : ''),
      /** Answers the empty box, or null when this press closed it. `lent`: the anchor is another panel's button. */
      open(name, anchor, labelKey, { centre, lent, closed } = {}) {
        const same = now && now.name === name;
        close(same);
        if (same) return null;
        const box = el('div', { role: 'dialog', tabIndex: -1 }), scrim = el('div', { on: { click: () => close(true) } });
        say(box, labelKey, null, 'aria-label');
        box.addEventListener('keydown', (e) => holdFocus(box, e));
        now = { name, box, scrim, anchor, centre, closed };
        if (!lent) anchor.setAttribute('aria-expanded', 'true');
        root.append(scrim, box);
        arrange();
        return box;
      },
      /** After the box is filled: put it in place and give it the keyboard. */
      settle(focus) { arrange(); if (now) (focus || now.box).focus({ preventScroll: true }); },
      centre(on, labelKey) { if (now) { now.centre = on; say(now.box, labelKey, null, 'aria-label'); arrange(); } },
    };
  }

  // --- dialogs the web page opens ---

  function pageDialog(stage, answer) {
    let id = 0, shade = null, again = null;
    function build(dialog) {
      const { kind } = dialog, input = kind === 'prompt' ? el('input.nb-input', { value: dialog.preset || '', autocomplete: 'off' }) : null;
      let sent = false, controls = [];
      const reply = (ok) => {
        if (sent) return;
        sent = answer({ id: dialog.id, ok, text: ok && input ? input.value : '' });
        for (const node of controls) node.disabled = sent;
      };
      const yes = el('button.nb-button.nb-main', { on: { click: () => reply(true) } }, words(kind === 'leave' ? 'brw.leave_page' : 'brw.ok'));
      const no = kind === 'alert' ? null : el('button.nb-button', { on: { click: () => reply(false) } }, words(kind === 'leave' ? 'brw.stay' : 'brw.cancel'));
      controls = [yes, no].filter(Boolean);
      const about = kind === 'leave' ? words('brw.leave_q', null, 'div.nb-dialog-text') : el('div.nb-dialog-text', { textContent: dialog.text });
      const from = { host: dialog.host || 'web' };
      const box = el('div.nb-dialog', { role: 'dialog', 'aria-modal': 'true' }, el('div.nb-dialog-from', {}, icon('globe'), words('brw.dlg_from', from)),
        about, input, el('div.nb-actions', {}, no, yes));
      say(box, 'brw.dlg_from', from, 'aria-label');
      box.addEventListener('keydown', (e) => {
        e.stopPropagation();
        holdFocus(box, e);
        if (composing(e)) return;
        if (e.key === 'Escape') { e.preventDefault(); reply(false); }
        else if (e.key === 'Enter' && e.target !== no) { e.preventDefault(); reply(true); }
      });
      shade = el('div.nb-dialog-shade', {}, box);
      stage.append(shade);
      (input || yes).focus();
      if (input) input.select();
      again = () => { sent = false; for (const node of controls) node.disabled = false; };
    }
    return {
      show(dialog) {
        const next = dialog ? dialog.id : 0;
        if (next === id) return;
        id = next;
        if (shade) shade.remove();
        shade = null;
        if (dialog) build(dialog);
      },
      /** After the line was lost the answer may not have arrived. */
      again() { if (shade) again(); },
      open: () => !!shade,
    };
  }

  // --- menu ---

  /** app: { state, tabs, tab, on, fresh, narrow, mode, setMode, history, downloads, copy, logins, powerOff } */
  function fillMenu(box, app) {
    const item = (name, key, run) => button('button.nb-item', name, key, run);
    const line = () => el('div.nb-line');
    const ways = [['desktop', 'monitor', 'brw.view_desktop'], ['mobile', 'smartphone', 'brw.view_mobile']].map(([mode, name, key]) => {
      const node = button('button.nb-way', name, key, () => app.setMode(mode));
      node.setAttribute('aria-pressed', String(mode === app.mode()));
      return node;
    });
    const forward = item('arrow-right', 'brw.forward', () => app.history('forward')), reload = item('rotate-cw', 'brw.reload', () => app.history('reload'));
    const files = item('download', 'brw.downloads', app.downloads), copy = item('copy', 'brw.copy_sel', app.copy), off = item('power', 'brw.power_off', app.powerOff);
    off.classList.add('nb-danger');
    const top = el('div', {}, forward, reload, files, line()), use = el('span'), more = el('span.nb-hold');
    box.append(top, el('div.nb-view', { role: 'group' }, words('brw.view'), el('div.nb-ways', {}, ...ways)), copy, item('cookie', 'brw.open_cookies', app.logins),
      line(), el('div.nb-use', {}, use, more), off);
    let ram = null, limits = '';
    const update = () => {
      const state = app.state() || { max_tabs: 0, idle_min: 0, power: 'off' }, tab = app.tab(), on = app.on();
      top.hidden = !app.narrow();
      forward.disabled = !on || !tab || !tab.forward;
      reload.disabled = !on || !tab;
      copy.disabled = !on;
      files.classList.toggle('nb-dot', app.fresh());
      off.disabled = !(on || state.power === 'starting');
      say(use, ram === null ? 'brw.mem_tabs' : 'brw.mem', { mb: ram, n: app.tabs().length, max: state.max_tabs });
      if (limits !== `${state.idle_min}/${state.max_tabs}`) { // an open explanation is not torn down for nothing
        limits = `${state.idle_min}/${state.max_tabs}`;
        more.replaceChildren(info('brw.mem_info', { min: state.idle_min, max: state.max_tabs }));
      }
    };
    update();
    ask('/browser/status').then((status) => { if (typeof status.mem_mb === 'number') { ram = status.mem_mb.toLocaleString(window.NaotaBrowserKit.locale()); update(); } }, () => { /* the line simply shows tabs only */ });
    return update;
  }

  // --- tabs on a narrow screen ---

  /** Rows are kept by tab, so a press that started before an update still counts. */
  function rows(holder, make, change) {
    const known = new Map();
    return (tabs) => {
      for (const [id, row] of known) if (!tabs.some((tab) => tab.id === id)) { row.node.remove(); known.delete(id); }
      tabs.forEach((tab, place) => {
        if (!known.has(tab.id)) known.set(tab.id, make(tab.id));
        const row = known.get(tab.id);
        change(row, tab);
        if (holder.children[place] !== row.node) holder.insertBefore(row.node, holder.children[place] || null);
      });
    };
  }

  function fillTabs(box, app) {
    const count = el('span.nb-sum'), add = button('button.nb-button.nb-small.nb-far', 'plus', 'brw.new_tab', app.add), list = el('div');
    box.append(head('brw.tabs', null, count, add), list);
    const draw = rows(list, (id) => {
      const mark = icon('globe'), name = el('span.nb-name'), address = el('span.nb-sub');
      const open = el('button.nb-pick', { on: { click: () => app.show(id) } }, el('span.nb-tile', {}, mark), el('span.nb-two', {}, name, address));
      return { node: el('div.nb-row', {}, open, iconButton('button.nb-icon.nb-mini', 'x', 'brw.close_tab', () => app.shut(id))), mark, name, address, open };
    }, app.paint);
    return () => {
      put(count, `${app.tabs().length}/${app.state().max_tabs}`);
      add.disabled = !app.canAdd();
      draw(app.tabs());
    };
  }

  // --- saving a login ---

  async function fillSave(box, app, tab) {
    const live = () => box.isConnected, body = el('div', {}, words('common.loading', null, 'div.nb-note'));
    box.append(head('brw.save_login', app.close, info('brw.save_info')), body);
    let seen = null, failed = null;
    try { seen = await ask(`/browser/save-login/preview?tab=${tab}`); } catch (error) { failed = error; }
    if (!live()) return;
    if (failed) body.replaceChildren(warning(el('span', { role: 'alert', textContent: failed.message })));
    else body.replaceChildren(...form(seen));
    app.settle();

    function form({ site, url, sites, matches, selected, encryption }) {
      const picked = new Set(sites.filter((one) => one.checked).map((one) => one.site));
      let target = matches.some((one) => one.id === selected) ? selected : matches.length ? matches[0].id : '';

      const name = el('input.nb-input', { value: site.slice(0, NAME_MOST), maxLength: NAME_MOST, autocomplete: 'off', id: 'nb-login-name' });
      const naming = el('div', { hidden: !!target }, words('brw.save_name', null, 'label.nb-note'), name);
      naming.children[0].setAttribute('for', 'nb-login-name');

      const choice = (id, title, vars, sub) => {
        const node = el('button.nb-choice', { role: 'radio' }, el('span.nb-circle'), el('span.nb-two', {}, words(title, vars, 'span.nb-name'), sub));
        node.login = id;
        node.addEventListener('click', () => { target = id; mark(); if (!id) { name.focus(); name.select(); } });
        return node;
      };
      const choices = matches.length ? [...matches.map((one) => choice(one.id, 'brw.save_update', { name: one.name }, el('span.nb-sub', { textContent: one.sites.join(', ') }))),
        choice('', 'brw.save_new', null, words('brw.save_new_sub', null, 'span.nb-sub'))] : [];
      const mark = () => { naming.hidden = !!target; for (const node of choices) node.setAttribute('aria-checked', String(node.login === target)); };
      mark();

      const others = sites.filter((one) => one.site !== site), list = el('div', {}, ...others.map((one) => other(one, picked)));
      const save = button('button.nb-button.nb-main', 'check', 'brw.save_btn', submit), label = save.lastChild;
      save.disabled = !encryption;
      name.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !composing(e)) { e.preventDefault(); save.click(); } });

      async function submit() {
        save.disabled = true;
        say(label, 'brw.saving');
        try {
          await ask('/browser/save-login', { tab, sites: [...picked], login_id: target, name: target ? '' : name.value.trim() || site });
          app.saved(live());
        } catch (error) { app.failed(error.message); }
        save.disabled = false;
        say(label, 'brw.save_btn');
      }

      return [
        el('div.nb-site', {}, icon('globe'), el('span.nb-two', {}, el('strong.nb-name', { textContent: site, title: site }), el('span.nb-sub', { textContent: app.pretty(url), title: url }))),
        choices.length && el('div', { role: 'radiogroup' }, ...choices),
        naming,
        others.length && fold(list, 'brw.save_more_sites', null, el('span.nb-number', { textContent: String(others.length) })),
        others.length && list,
        warning(words(encryption ? 'brw.save_risk' : 'lv.no_crypto')),
        el('div.nb-actions', {}, save),
      ].filter(Boolean);
    }
  }

  /** Another site whose cookies can go along. */
  function other({ site, count }, picked) {
    const turn = iconButton('button.nb-icon.nb-mini', 'plus', 'brw.add', () => { if (!picked.delete(site)) picked.add(site); mark(); });
    const node = el('div.nb-other', {}, el('span.nb-two', {}, el('span.nb-name', { textContent: site, title: site }), words('brw.n_cookies', { n: count }, 'span.nb-sub')), turn);
    function mark() {
      const has = picked.has(site);
      node.classList.toggle('nb-added', has);
      setIcon(turn.children[0], has ? 'x' : 'plus');
      for (const where of ['aria-label', 'title']) say(turn, has ? 'brw.remove' : 'brw.add', null, where);
    }
    mark();
    return node;
  }

  // --- copying by hand ---

  function fillCopy(box, text, close) {
    const area = say(el('textarea.nb-input.nb-copy', { value: text, readOnly: true }), 'brw.copy_title', null, 'aria-label');
    area.addEventListener('focus', () => area.select());
    box.append(head('brw.copy_title', close), words('brw.copy_manual', null, 'div.nb-note'), area, el('div.nb-actions', {}, button('button.nb-button', null, 'brw.close', close)));
  }

  window.NaotaBrowserBoxes = { toasts, panels, pageDialog, fillMenu, fillTabs, fillSave, fillCopy, rows };
})();
