/* The Saved logins page. window.NaotaLogins = { mount(host) } returns { refresh, ready, destroy }.
   A card is a long-lived element: only slots whose facts changed are redrawn, so switches can
   slide, and nothing typed is lost when the list or a card is refreshed. */
(function (root) {
  'use strict';

  if (!root.NaotaGateKit && typeof require === 'function') require('./gate-kit.js');
  const { t, h, icon, info, para, steps, call, fill, once, isGo } = root.NaotaGateKit;
  const FILE_MAX = 1024 * 1024;
  const SHOWN_SITES = 6;
  const DAY = 86400;
  const STATUS = { ok: 'lv.st_ok', signed_out: 'lv.st_out', error: 'lv.st_err', unknown: 'lv.st_unknown' };

  const guide = () => para('', 'lv.intro_what') + para('lv.intro_browser_h', 'lv.intro_browser') + para('lv.intro_how')
    + steps(['lv.intro_s1', 'lv.intro_s2', 'lv.intro_s3']) + para('', 'lv.intro_formats')
    + para('lv.intro_safe_h', 'lv.intro_safe') + para('lv.intro_note_h', 'lv.intro_note');
  const dangers = () => para('lv.risk_key_h', 'lv.risk_key') + para('lv.risk_act_h', 'lv.risk_act')
    + para('lv.risk_inject_h', 'lv.risk_inject') + para('lv.risk_seen_h', 'lv.risk_seen')
    + para('lv.risk_lock_h', 'lv.risk_lock') + para('lv.risk_own_h', 'lv.risk_own');

  /** "01/02/2027" and "09:26 23/12", the same in every browser. */
  function clock(seconds) {
    const at = new Date(seconds * 1000);
    const two = (number) => String(number).padStart(2, '0');
    const day = two(at.getDate()) + '/' + two(at.getMonth() + 1);
    return { date: day + '/' + at.getFullYear(), time: two(at.getHours()) + ':' + two(at.getMinutes()) + ' ' + day };
  }
  let serial = 0;

  /** A button with an icon. `kind` is main or ghost. */
  function button(kind, name, label, act, more) {
    return h('button', {
      type: 'button',
      ...more,
      onclick: act,
      cls: (kind === 'main' ? 's-btn' : 's-btn-ghost') + ' lgn-btn' + (more && more.cls ? ' ' + more.cls : ''),
    }, name && icon(name), label && h('span', {}, label));
  }

  const tall = { cls: 'lgn-tall' };

  /** A label right above its box, with an optional button at the other end. */
  function field(label, input, extra) {
    serial += 1;
    input.setAttribute('id', 'lgn-f' + serial);
    const name = h('label', { for: 'lgn-f' + serial }, label);
    return h('div', { cls: 'lgn-field' }, extra ? h('div', { cls: 'lgn-over-box' }, name, extra) : name, input);
  }

  const line = (more) => h('input', {
    cls: 'lgn-input', type: 'text', autocapitalize: 'off', autocomplete: 'off', ...more,
  });

  /** The line beside the buttons of a form. */
  function sayer() {
    const node = h('span', { role: 'status', cls: 'lgn-say' });
    return {
      node,
      say(words, good) {
        node.className = 'lgn-say' + (good ? ' lgn-good' : '');
        node.textContent = words;
      },
    };
  }

  // ---- pasting and files --------------------------------------------------------------------

  /** name=value text says nothing about its site, so only then the site box is needed. */
  function needsSite(text) {
    const body = text.replace(/^\ufeff/, '').trim();
    return body.includes('=') && !/^[[{]/.test(body) && !/\t.*\t.*\t/.test(body);
  }

  /** A name taken from a file, or "" when the exporting tool chose it. */
  function nameFromFile(file) {
    const base = file.replace(/\.[^.]*$/, '').replace(/\s*\(\d+\)$/, '').trim()
      .replace(/[\s_.-]+cookies?$/i, '');
    const rest = base.replace(
      /cookies?|editor|export(ed)?|json|txt|netscape|playwright|storage|state|auth|session|download|untitled/gi, '');
    return /[^\d\s_.,:()TZ-]/.test(rest) ? base.slice(0, 80) : '';
  }

  /** The paste box with its file button and site box, for the add panel and for Refresh. */
  function pasteBox(say, onFile) {
    const text = h('textarea', {
      cls: 'lgn-input lgn-paste', rows: 5, spellcheck: 'false', autocomplete: 'off', autocapitalize: 'off',
      placeholder: t('lv.paste_ph'),
    });
    const site = line({ inputmode: 'url', placeholder: t('lv.site_ph') });
    const siteRow = field(t('lv.site'), site);
    const picker = h('input', { type: 'file', accept: '.json,.txt,.cookies', hidden: true });
    const look = () => { siteRow.hidden = !needsSite(text.value); };

    async function take(file) {
      if (!file) return;
      if (file.size > FILE_MAX) {
        say(t('lv.file_big'));
        return;
      }
      try {
        if (!/\.(json|txt|cookies)$/i.test(file.name)) throw new Error('kind');
        text.value = await file.text();
        look();
        if (onFile) onFile(file.name);
        say(t('lv.file_ok', { f: file.name }), true);
      } catch (_) {
        say(t('lv.file_err'));
      }
    }
    const over = (event, on) => {
      event.preventDefault();
      text.classList.toggle('lgn-over', on);
    };
    text.addEventListener('input', look);
    text.addEventListener('dragover', (event) => over(event, true));
    text.addEventListener('dragleave', (event) => over(event, false));
    text.addEventListener('drop', (event) => {
      over(event, false);
      take(event.dataTransfer && event.dataTransfer.files[0]);
    });
    picker.addEventListener('change', () => {
      take(picker.files[0]);
      picker.value = ''; // so the same file can be chosen again
    });
    look();
    return {
      text,
      picker,
      node: h('div', { cls: 'lgn-stack' }, field(t('lv.paste'), text,
        button('ghost', 'file-up', t('lv.file_pick'), () => picker.click(), { cls: 'lgn-file' })), picker, siteRow),
      values: () => ({ text: text.value, site: siteRow.hidden ? '' : site.value }),
      clear() {
        text.value = '';
        site.value = '';
        look();
      },
    };
  }

  /** Enter in a one-line box saves; in the paste box it stays a new line. */
  const goOnEnter = (box, act) => box.addEventListener('keydown', (event) => {
    if (event.target.tagName === 'INPUT' && isGo(event)) {
      event.preventDefault();
      act();
    }
  });

  function openBrowser(address, id, fresh) {
    const url = !address || /^https?:\/\//i.test(address) ? address : 'https://' + address;
    try {
      sessionStorage.setItem('naota.browser.open', JSON.stringify({ url, login_id: id, fresh }));
    } catch (_) { /* storage blocked: the page still opens, only without the address */ }
    if (root.NaotaNav) root.NaotaNav.go('browser');
  }

  const post = (url, body) => call('lv.err_net', url, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  });

  function mount(host) {
    const cards = new Map();
    let alive = true;
    let version = 0; // grows with every change, so an older list never overwrites a newer card
    const banner = h('div', { cls: 'lgn-banner', role: 'status' });
    const grid = h('div', { cls: 'lgn-grid' });
    const add = addPanel();
    const page = h('div', { cls: 'lgn', role: 'region', 'aria-label': t('page.logins.label') },
      h('div', { cls: 'lgn-top' }, info(guide(), t('lv.intro_how'), true), h('div', { cls: 'lgn-row' },
        button('ghost', 'file-up', t('lv.upload'), () => { add.open(); add.picker.click(); }), add.opener)),
      banner, add.node, grid);
    host.replaceChildren(page);

    const here = () => alive && page.isConnected !== false;
    const notice = (words) => { banner.textContent = words || ''; };

    // ---- the add panel ----------------------------------------------------------------------

    function addPanel() {
      const { node: told, say } = sayer();
      const name = line({ maxlength: 80, placeholder: t('lv.name_ph') });
      const test = line({ inputmode: 'url', placeholder: t('lv.test_url_ph') });
      const paste = pasteBox(say, (file) => { if (!name.value.trim()) name.value = nameFromFile(file); });
      const opener = button('main', 'plus', t('lv.add'), open, { cls: 'lgn-add' });
      const go = once(async () => {
        say('');
        save.setAttribute('aria-disabled', 'true');
        const got = await post('/logins', { name: name.value, ...paste.values(), test_url: test.value });
        save.removeAttribute('aria-disabled');
        const { login } = got.data;
        if (!got.ok || !login) {
          say(got.error || t('lv.err_net'));
          return;
        }
        version += 1;
        close();
        await refresh(); // the server knows the order
        if (!here()) return;
        if (!cards.has(login.id)) show([...[...cards.values()].map((card) => card.login), login]);
        await act(cards.get(login.id), 'check');
      });
      const save = button('main', '', t('lv.save'), go, tall);
      const node = h('section', { cls: 'lgn-panel lgn-stack', hidden: true, 'aria-label': t('lv.add') },
        h('div', { cls: 'lgn-via' }, icon('globe'), h('div', {}, h('b', {}, t('lv.via_browser')),
          h('div', { cls: 'lgn-sub' }, t('lv.via_browser_sub'))),
        button('main', '', t('lv.open_browser'), () => openBrowser(test.value.trim(), '', false), tall)),
        h('div', { cls: 'lgn-or' }, h('span', {}, t('lv.or_paste'))),
        field(t('lv.name'), name), paste.node, field(t('lv.test_url'), test),
        h('div', { cls: 'lgn-risk' }, icon('triangle-alert'), h('div', { cls: 'lgn-risk-words' },
          h('span', {}, t('lv.risk')), info(dangers(), t('lv.risk_more'), true))),
        h('div', { cls: 'lgn-row' }, save, button('ghost', '', t('lv.cancel'), close, tall), told));
      goOnEnter(node, go);

      function close() {
        const inside = node.contains(document.activeElement);
        node.hidden = true;
        opener.hidden = false;
        name.value = '';
        test.value = '';
        paste.clear();
        say('');
        if (inside) opener.focus();
      }
      function open() {
        if (!node.hidden) return;
        node.hidden = false;
        opener.hidden = true;
        name.focus();
      }
      return { node, open, opener, picker: paste.picker };
    }

    // ---- one card -----------------------------------------------------------------------------

    function makeCard(login) {
      const slot = (cls) => h('div', { cls });
      const card = { login, busy: false, wide: false, paste: null };
      const act_ = (action, more) => act(card, action, more);
      card.title = slot('lgn-title');
      card.sites = slot('lgn-sites');
      card.facts = slot('lgn-facts');
      card.note = slot('lgn-note');
      card.ai = toggle('lv.allow', () => act_(card.login.allow_ai ? 'deny' : 'allow'));
      card.act = toggle('lv.allow_act', () => {
        if (card.busy) return;
        if (card.login.allow_act) act_('deny_act');
        else if (root.confirm(t('lv.act_q', { ten: card.login.name }))) act_('allow_act');
      });
      card.refreshing = button('ghost', 'clipboard-paste', t('lv.update'), () => openPaste(card));
      card.more = button('ghost', 'ellipsis', '', () => openMenu(card), { 'data-k': 'more' });
      card.testing = h('div', { cls: 'lgn-test' });
      card.menu = h('section', { cls: 'lgn-drawer lgn-menu', hidden: true }, h('div', { cls: 'lgn-row' },
        button('ghost', 'pencil', t('lv.rename'), () => rename(card)),
        button('ghost', 'link', t('lv.set_test'), () => retest(card)),
        button('ghost', 'trash-2', t('lv.delete'), () => {
          if (!card.busy && root.confirm(t('lv.delete_q', { ten: card.login.name }))) act_('delete');
        }, { cls: 'lgn-delete' })), card.testing);
      card.drawer = h('div', {}, card.menu);
      card.node = h('article', { cls: 'lgn-card' }, card.title, card.sites, card.facts, card.note, card.ai, card.act,
        h('div', { cls: 'lgn-row' },
          button('ghost', 'rotate-cw', t('lv.check'), () => act_('check')), card.refreshing,
          button('ghost', 'globe', t('lv.relogin'), () => {
            const [first] = card.login.domains;
            openBrowser(card.login.test_url || (first ? 'https://' + first + '/' : ''), card.login.id, true);
          }), card.more), card.drawer);
      return card;
    }

    const toggle = (key, flip) => h('button', { type: 'button', role: 'switch', cls: 'lgn-switch', onclick: flip },
      h('span', { cls: 'lgn-track', 'aria-hidden': 'true' }), h('span', {}, t(key)));

    /** [words, class] of how long the cookies last. */
    function expiry(login) {
      if (!login.expires_at) return [t('lv.exp_session')];
      const left = (login.expires_at - Date.now() / 1000) / DAY;
      if (login.expired || left <= 0) return [t('lv.exp_past'), 'lgn-late'];
      return left < 7 ? [t('lv.exp_soon', { n: Math.floor(left) }), 'lgn-soon']
        : [t('lv.exp_date', { d: clock(login.expires_at).date })];
    }

    function draw(card) {
      const { login } = card;
      const state = STATUS[login.status] ? login.status : 'unknown';
      const label = t(STATUS[state]);
      card.node.className = 'lgn-card' + (login.allow_ai ? '' : ' lgn-off') + (card.busy ? ' lgn-busy' : '');
      card.node.setAttribute('aria-busy', String(card.busy));
      fill(card.title, [login.name, state, login.status_note, card.wide], () => [
        icon('cookie'),
        h('button', {
          type: 'button', cls: 'lgn-name' + (card.wide ? ' lgn-wide' : ''), title: login.name, 'data-k': 'name',
          'aria-expanded': card.wide ? 'true' : null, onclick: (event) => widen(card, event),
        }, h('span', {}, login.name)),
        h('span', { cls: 'lgn-badge lgn-' + state, title: login.status_note || label },
          h('i', { cls: 'lgn-dot', 'aria-hidden': 'true' }), label)]);
      const more = login.domains.length - SHOWN_SITES;
      fill(card.sites, login.domains, () => login.domains.slice(0, SHOWN_SITES).concat(more > 0 ? '+' + more : [])
        .map((name) => h('span', { cls: 'lgn-tag' }, name)));
      const facts = [[t('lv.count', { n: login.count })], expiry(login)];
      if (login.uses) facts.push([t('lv.used', { n: login.uses, t: clock(login.used_at).time })]);
      if (login.in_browser) facts.push([t('lv.in_browser')]);
      fill(card.facts, facts, () => facts.flatMap(([words, cls], i) => [
        i > 0 && h('span', {}, ' \u00b7 '), h('span', { cls }, words)]));
      card.note.textContent = state === 'ok' ? '' : login.status_note || '';
      for (const [knob, on] of [[card.ai, login.allow_ai], [card.act, login.allow_act]]) {
        knob.setAttribute('aria-checked', String(Boolean(on)));
      }
      card.act.disabled = !login.allow_ai;
      card.more.setAttribute('aria-label', t('lgn.more', { name: login.name }));
      card.more.setAttribute('aria-expanded', String(!card.menu.hidden));
      card.refreshing.setAttribute('aria-expanded', String(Boolean(card.paste && !card.paste.node.hidden)));
      card.testing.textContent = t('lv.test_now', { u: login.test_url || '-' });
    }

    /** A name that was cut shows whole on a press, and folds again on the next. */
    function widen(card, event) {
      const [name] = event.currentTarget.children;
      if (!card.wide && !(name.scrollWidth > name.clientWidth)) return;
      card.wide = !card.wide;
      draw(card);
    }

    /** Run one action on a card. True when the server agreed. */
    async function act(card, action, more) {
      if (!card || card.busy) return false;
      card.busy = true;
      draw(card);
      const got = await post('/logins/action', { id: card.login.id, action, ...more });
      card.busy = false;
      version += 1;
      if (!here()) return got.ok;
      const { login } = got.data;
      if (got.ok && login && login.deleted) {
        cards.delete(card.login.id);
        card.node.remove();
        empty();
      } else {
        if (got.ok && login) card.login = login;
        draw(card);
      }
      const words = got.ok ? got.data.warning : got.error;
      if (words) root.alert(words);
      return got.ok;
    }

    async function rename(card) {
      if (card.busy) return;
      const name = (root.prompt(t('lv.rename_q'), card.login.name) || '').trim();
      if (name && name !== card.login.name && await act(card, 'rename', { name }) && here()) await refresh();
    }

    function retest(card) {
      if (card.busy) return;
      const address = (root.prompt(t('lv.test_q'), card.login.test_url) || '').trim();
      if (address && address !== card.login.test_url) act(card, 'test_url', { test_url: address });
    }

    function openPaste(card) {
      if (card.busy) return;
      if (!card.paste) makePaste(card);
      const { node, text } = card.paste;
      node.hidden = !node.hidden;
      card.menu.hidden = true;
      draw(card);
      if (!node.hidden) text.focus();
    }

    function makePaste(card) {
      const { node: told, say } = sayer();
      const paste = pasteBox(say);
      const done = () => {
        paste.clear();
        say('');
        if (!node.hidden) openPaste(card);
        card.refreshing.focus();
      };
      const save = async () => {
        if (card.busy) return;
        say('');
        if (!await act(card, 'replace', paste.values()) || !here()) return;
        done();
        await act(card, 'check');
      };
      const node = h('section', { cls: 'lgn-drawer lgn-stack', hidden: true, 'aria-label': t('lv.update') }, paste.node,
        h('div', { cls: 'lgn-row' }, button('main', '', t('lv.save_update'), save, tall),
          button('ghost', '', t('lv.cancel'), done, tall), told));
      goOnEnter(node, save);
      card.paste = { node, text: paste.text };
      card.drawer.append(node);
    }

    function openMenu(card) {
      if (card.busy) return;
      card.menu.hidden = !card.menu.hidden;
      if (card.paste) card.paste.node.hidden = true; // what was pasted stays for the next time
      draw(card);
    }

    // ---- the list -------------------------------------------------------------------------------

    function empty() {
      const none = grid.querySelector('.lgn-empty');
      if (cards.size && none) none.remove();
      if (!cards.size && !none) {
        grid.append(h('div', { cls: 'lgn-empty' }, icon('cookie'), h('div', {}, t('lv.empty'))));
      }
    }

    function show(logins) {
      const ids = new Set(logins.map((login) => login.id));
      for (const [id, card] of cards) {
        if (!ids.has(id)) {
          card.node.remove();
          cards.delete(id);
        }
      }
      for (const login of logins) {
        const card = cards.get(login.id) || makeCard(login);
        cards.set(login.id, card);
        if (!card.busy) card.login = login;
        draw(card);
      }
      empty();
      arrange(logins.map((login) => cards.get(login.id).node));
    }

    /** Put the cards in order. The one being used stays put: moving it would drop its focus. */
    function arrange(nodes) {
      if (nodes.every((node, i) => grid.children[i] === node)) return;
      const held = nodes.findIndex((node) => node.contains(document.activeElement));
      nodes.forEach((node, i) => {
        if (i < held) grid.insertBefore(node, nodes[held]);
        else if (i !== held) grid.append(node);
      });
    }

    async function refresh() {
      const asked = version;
      const got = await call('lv.err_net', '/logins');
      if (!here()) return;
      if (!got.ok || !Array.isArray(got.data.logins)) {
        notice(got.error || t('lv.err_net'));
        return;
      }
      if (asked !== version) {
        await refresh();
        return;
      }
      notice(got.data.encryption === false ? t('lv.no_crypto') : '');
      show(got.data.logins);
    }

    return { refresh, ready: refresh(), destroy() { alive = false; } };
  }

  root.NaotaLogins = { mount };
})(typeof window === 'undefined' ? globalThis : window);
