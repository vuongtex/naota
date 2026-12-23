/* Inside of the settings card "Use from anywhere": window.NaotaRemoteAccess = { mount, refresh }.
   The page already has the title and the introduction above the slot it hands over.
   Fixed frame, redrawn slots: the token box is never redrawn, so typing survives. */
(function (root) {
  'use strict';

  if (!root.NaotaGateKit && typeof require === 'function') require('./gate-kit.js');
  const { t, h, icon, info, para, steps, call, fill, once, isGo } = root.NaotaGateKit;
  const MOVING = ['installing', 'starting', 'waiting'];
  const FAST = 2000; // something is happening now
  const SLOW = 5000; // waiting for the owner to finish something elsewhere
  const COPIED = 2000;
  const STATE = {
    off: 'ra.state_off', installing: 'ra.state_installing', starting: 'ra.state_starting',
    running: 'ra.state_running', waiting: 'ra.state_waiting', error: 'ra.state_error',
  };
  const MODE = { quick: 'ra.mode_quick', token: 'ra.mode_token', tailscale: 'ra.mode_tailscale' };
  const HINT = { quick: 'ra.quick_hint', token: 'ra.token_hint', tailscale: 'ra.ts_hint' };
  // What is drawn until the server has answered once.
  const UNKNOWN = {
    enabled: false, mode: 'quick', state: 'off', error: '', url: '', hostnames: [], service_mismatch: [], target: '',
    has_token: false, binary: true, password_set: true, tailscale: null, enable_url: '',
  };

  let card = null;

  function build(host) {
    const slot = (cls, more) => h('div', { cls, ...more });
    const ui = {
      status: null, chosen: null, said: null, busy: false, copied: '', timer: 0, asked: 0,
      head: slot('rac-head'), notes: slot('rac-part'), modes: slot('rac-modes', { role: 'group' }), hint: slot('rac-dim'),
      tokenHead: slot('rac-label'), tokenFoot: slot('rac-part'), tailscale: slot('rac-part'),
      say: slot('rac-say', { role: 'status' }), buttons: slot('rac-buttons'),
    };
    ui.token = h('input', {
      cls: 'rac-input', id: 'rac-token', type: 'text', 'data-secret': true, spellcheck: 'false', autocomplete: 'off',
      autocapitalize: 'off',
      onkeydown: (event) => {
        if (!isGo(event)) return;
        event.preventDefault();
        turnOn(ui);
      },
      onpaste: (event) => oneLine(ui.token, event, event.clipboardData),
      ondrop: (event) => oneLine(ui.token, event, event.dataTransfer),
    });
    ui.tokenBox = h('div', { cls: 'rac-part', hidden: true }, ui.tokenHead, ui.token, ui.tokenFoot);
    ui.root = h('div', { cls: 'rac' }, ui.head, ui.notes, ui.modes, ui.hint, ui.tokenBox, ui.tailscale, ui.say, ui.buttons);
    ui.turnOn = once(() => enable(ui));
    ui.turnOff = once(() => disable(ui));
    host.replaceChildren(ui.root);
    return ui;
  }

  /** A one-line box drops line breaks, gluing the token to the next word: make them spaces. */
  function oneLine(box, event, data) {
    const words = data ? data.getData('text') : '';
    if (!/[\r\n]/.test(words)) return;
    event.preventDefault();
    box.setRangeText(words.replace(/\s*[\r\n]+\s*/g, ' ').trim(), box.selectionStart, box.selectionEnd, 'end');
  }

  const turnOn = (ui) => { if (canTurnOn(ui)) ui.turnOn(); };
  const mode = (ui) => ui.chosen || (ui.status || UNKNOWN).mode;
  const ready = (ts) => Boolean(ts && ts.installed && ts.backend === 'Running');

  function canTurnOn(ui) {
    const now = ui.status;
    if (!now || ui.busy || !now.password_set) return false;
    return now.enabled || mode(ui) !== 'tailscale' || ready(now.tailscale);
  }

  // ---- drawing ------------------------------------------------------------------------------

  function copyButton(ui, text, key) {
    const done = ui.copied === text;
    return h('button', { type: 'button', cls: 'rac-copy', 'data-k': key, onclick: () => copy(ui, text) },
      done && icon('check'), t(done ? 'ra.copied' : 'ra.copy'));
  }

  const away = (url, text, key) => h('a', {
    href: url, target: '_blank', rel: 'noopener noreferrer', cls: 'rac-' + key, 'data-k': key,
  }, text + ' \u2197');
  const dim = (words) => h('div', { cls: 'rac-dim' }, words);
  const note = (...kids) => h('div', { cls: 'rac-note' }, ...kids);
  const guide = (title, keys, url, text) => info(para(title) + steps(keys)
    + `<p><a href="${url}" target="_blank" rel="noopener noreferrer">${text} \u2197</a></p>`, t('info.more'));

  function notes(now, picked) {
    const running = now.state === 'running' && now.mode === 'token';
    return [
      running && !now.hostnames.length && dim(t('ra.no_hostname')),
      ...now.service_mismatch.map((svc) => note(t('ra.mismatch', { svc }))),
      !now.password_set && note(t('ra.need_password')),
      picked !== 'tailscale' && !now.binary && !now.can_download && note(t('ra.no_build')),
    ];
  }

  function tailscale(now) {
    const ts = now.tailscale;
    const mine = now.mode === 'tailscale';
    return [
      h('div', { cls: 'rac-label' }, h('strong', {}, t('ra.ts_title')), guide('ra.ts_steps_title',
        ['ra.ts_step1', 'ra.ts_step2', 'ra.ts_step3', 'ra.ts_step4'], 'https://tailscale.com/download', 'tailscale.com/download')),
      ts && !ts.installed && note(t('ra.ts_missing') + ' ', away('https://tailscale.com/download', t('ra.ts_download'), 'download')),
      ts && ts.installed && !ready(ts) && note(t('ra.ts_login')),
      ready(ts) && dim(t('ra.ts_device', { name: ts.dns_name })),
      mine && now.enable_url && note(t('ra.ts_enable_https') + ' ', away(now.enable_url, t('ra.ts_open_enable'), 'https')),
      mine && now.state === 'running' && dim(t('ra.ts_only_tailnet')),
    ];
  }

  /** The one line that reports: [words, class], or nothing. */
  function report(ui, now) {
    if (ui.busy) return [t('ra.working'), 'rac-dim'];
    if (ui.said) return ui.said;
    return now.error && (now.cleanup_pending || ['error', 'waiting'].includes(now.state)) ? [now.error, 'rac-bad'] : null;
  }

  function draw(ui) {
    const now = ui.status || UNKNOWN;
    const picked = mode(ui);
    const tongue = t('ra.enable'); // changes with the language, so every slot is redrawn then
    const link = now.state === 'running' && now.url;
    fill(ui.head, [now.state, link, ui.copied, tongue], () => [
      h('span', { cls: 'rac-badge rac-' + now.state }, t(STATE[now.state] || STATE.error)),
      link && away(link, link, 'link'), link && copyButton(ui, link, 'copy')]);
    fill(ui.notes, [now, picked, tongue], () => notes(now, picked));
    ui.modes.setAttribute('aria-label', t('remacc.modes'));
    fill(ui.modes, [picked, tongue], () => Object.keys(MODE).map((name) => h('button', {
      type: 'button', cls: 'gcard-btn rac-mode' + (name === picked ? ' rac-picked' : ''), 'aria-pressed': String(name === picked),
      'data-k': name, onclick: () => choose(ui, name),
    }, t(MODE[name]))));
    ui.hint.textContent = t(HINT[picked]);
    ui.tokenBox.hidden = picked !== 'token';
    ui.token.setAttribute('placeholder', t('ra.token_ph'));
    fill(ui.tokenHead, [tongue], () => [h('label', { for: 'rac-token' }, t('ra.token_label')), guide('ra.steps_title',
      ['ra.step1', 'ra.step2', 'ra.step3', 'ra.step4'], 'https://one.dash.cloudflare.com', 'one.dash.cloudflare.com')]);
    const service = now.target.replace(/^http:\/\//, '');
    fill(ui.tokenFoot, [now.has_token, now.tunnel_id, service, ui.copied, tongue], () => [
      now.has_token && dim(t('ra.token_saved', { id: now.tunnel_id })),
      service && dim(t('ra.target_label')),
      service && h('div', { cls: 'rac-head' }, h('code', { cls: 'rac-code' }, service), copyButton(ui, service, 'service'))]);
    ui.tailscale.hidden = picked !== 'tailscale';
    fill(ui.tailscale, [now, tongue], () => tailscale(now));
    const line = report(ui, now);
    fill(ui.say, [line], () => line && h('div', { cls: line[1] }, line[0]));
    const on = now.enabled || !['off', 'error'].includes(now.state);
    const can = canTurnOn(ui);
    fill(ui.buttons, [on, can, ui.busy, tongue], () => [
      h('button', {
        // Never `disabled`: the page would pale it, and it would lose the keyboard focus.
        type: 'button', cls: 'gcard-btn rac-btn', 'data-k': 'on', 'aria-disabled': String(!can),
        onclick: () => turnOn(ui),
      }, t(on ? 'ra.reconnect' : 'ra.enable')),
      on && h('button', {
        type: 'button', cls: 'gcard-btn ghost rac-btn', 'data-k': 'off', 'aria-disabled': String(ui.busy),
        onclick: () => { if (!ui.busy) ui.turnOff(); },
      }, t('ra.disable'))]);
  }

  function choose(ui, name) {
    if (name !== mode(ui)) ui.said = null;
    ui.chosen = name;
    draw(ui);
  }

  // ---- talking to the server ------------------------------------------------------------------

  /** Is anybody looking at this card? */
  const seen = (ui) => !document.hidden && ui.root.isConnected !== false
    && !(ui.root.getClientRects && !ui.root.getClientRects().length);

  function nextAsk(ui) {
    clearTimeout(ui.timer);
    ui.timer = 0;
    const now = ui.status;
    if (card !== ui || !now || ui.busy || !seen(ui)) return;
    const waitsForOwner = now.cleanup_pending || now.enable_url
      || (now.state === 'running' && now.mode === 'token' && !now.hostnames.length);
    const pause = MOVING.includes(now.state) && !now.enable_url ? FAST : waitsForOwner ? SLOW : 0;
    if (pause) ui.timer = setTimeout(() => ask(ui), pause);
  }

  async function ask(ui) {
    const mine = ++ui.asked;
    const got = await call('ra.net_err', '/remote-access/status');
    // A button pressed meanwhile knows better than this older answer.
    if (card !== ui || mine !== ui.asked || ui.busy) return;
    if (got.ok) ui.status = got.data;
    draw(ui); // with no answer the picture stays as it is
    if (got.ok) nextAsk(ui);
    else if (seen(ui)) ui.timer = setTimeout(() => ask(ui), SLOW);
  }

  async function press(ui, url, body) {
    clearTimeout(ui.timer);
    ui.asked += 1;
    ui.busy = true;
    ui.said = null;
    draw(ui);
    const got = await call('ra.net_err', url, { method: 'POST', body });
    ui.busy = false;
    if (!got.ok) ui.said = [got.error, 'rac-bad'];
    if (got.data.state) ui.status = got.data;
    return got;
  }

  async function enable(ui) {
    const sent = ui.token.value;
    const body = new URLSearchParams({ mode: mode(ui), token: mode(ui) === 'token' ? sent : '' });
    const got = await press(ui, '/remote-access/enable', body);
    if (got.ok) {
      ui.chosen = null;
      if (ui.token.value === sent) ui.token.value = '';
    }
    draw(ui);
    nextAsk(ui);
  }

  async function disable(ui) {
    const got = await press(ui, '/remote-access/disable');
    // Closed, but with something still owed: the server's sentence is the honest one.
    if (got.ok && !got.data.error) ui.said = [t('ra.disabled_ok'), 'rac-dim'];
    draw(ui);
    nextAsk(ui);
  }

  async function copy(ui, text) {
    try {
      await navigator.clipboard.writeText(text);
    } catch (_) {
      return; // blocked: the address is on the screen and can be selected
    }
    ui.copied = text;
    setTimeout(() => {
      if (ui.copied === text) ui.copied = '';
      draw(ui);
    }, COPIED);
    draw(ui);
  }

  function refresh() {
    if (card) return ask(card);
    return Promise.resolve();
  }

  function mount(host) {
    if (card) clearTimeout(card.timer);
    else {
      root.addEventListener('naota:i18n', () => { if (card) draw(card); });
      document.addEventListener('visibilitychange', () => {
        if (!card) return;
        if (seen(card)) refresh(); // the owner may just have finished a step elsewhere
        else clearTimeout(card.timer);
      });
    }
    card = build(host);
    draw(card);
    return refresh();
  }

  root.NaotaRemoteAccess = { mount, refresh };
})(typeof window === 'undefined' ? globalThis : window);
