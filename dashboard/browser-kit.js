/* Small tools shared by the Browse page and its Downloads panel.
   Text from outside only ever enters the page through textContent. */
(function () {
  'use strict';

  const t = (key, vars) => window.t(key, vars);
  const spoken = new Set(); // elements whose words follow the language

  /** el('button.big', {title, on: {click}}, child, 'text') */
  function el(spec, props, ...children) {
    const [tag, ...classes] = spec.split('.');
    const node = document.createElement(tag || 'div');
    if (classes.length) node.className = classes.join(' ');
    if (tag === 'button') node.type = 'button';
    for (const [name, value] of Object.entries(props || {})) {
      if (value === undefined || value === null) continue;
      if (name === 'on') for (const [type, run] of Object.entries(value)) node.addEventListener(type, run);
      else if (name in node && name !== 'list') node[name] = value;
      else node.setAttribute(name, value);
    }
    node.append(...children.filter((child) => child !== null && child !== undefined && child !== false));
    return node;
  }

  /** Words by key; `where` is an attribute name or nothing for the text itself. */
  function say(node, key, vars, where) {
    node.nbWords = (node.nbWords || []).filter((word) => word.where !== where);
    if (key) node.nbWords.push({ key, vars, where });
    spoken.add(node);
    put(node, key ? t(key, vars) : '', where);
    return node;
  }

  /** Change only what differs, so nothing under the finger or cursor moves. */
  function put(node, text, where) {
    if (where) { if (node.getAttribute(where) !== text) node.setAttribute(where, text); }
    else if (node.textContent !== text) node.textContent = text;
  }

  function sayAgain() {
    for (const node of spoken) {
      if (!node.isConnected) spoken.delete(node);
      else if (node.nbAgain) node.nbAgain();
      else for (const word of node.nbWords) put(node, word.key ? t(word.key, word.vars) : '', word.where);
    }
  }

  const words = (key, vars, spec) => say(el(spec || 'span'), key, vars);

  /** App-made markup (icons, the (i) button) may come as text or as a node. */
  function fill(node, made) {
    if (typeof made === 'string') node.innerHTML = made; else node.replaceChildren(made);
    return node;
  }

  const icon = (name) => setIcon(el('span.nb-ic', { 'aria-hidden': 'true' }), name);

  function setIcon(node, name) {
    if (node.dataset.icon !== name) {
      node.dataset.icon = name;
      fill(node, window.ic ? window.ic(name) : '');
    }
    return node;
  }

  const safe = (text) => String(text).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

  /** An explanation behind an (i); printed in full when the app has no (i). */
  function info(key, vars) {
    const node = el('span.nb-info');
    node.nbAgain = () => {
      const maker = window.NaotaInfo;
      if (!maker) { node.className = 'nb-info nb-more'; put(node, t(key, vars)); return; }
      const made = [maker.btn(t('info.more')), maker.body(safe(t(key, vars)))];
      if (made.every((part) => typeof part === 'string')) node.innerHTML = made.join(''); // side by side, so the app can pair them
      else node.replaceChildren(...made.map((part) => (typeof part === 'string' ? fill(el('span'), part) : part)));
    };
    node.nbAgain();
    spoken.add(node);
    return node;
  }

  /** Run once however often it is pressed; usable again when it is over. */
  function once(button, work) {
    let busy = false;
    return async (event) => {
      if (busy) return;
      busy = true;
      button.setAttribute('aria-busy', 'true');
      try { await work(event); } finally { busy = false; button.removeAttribute('aria-busy'); }
    };
  }

  /** A button with an icon, words, or both; `run` is not started twice. */
  function button(spec, name, key, run, vars) {
    const node = el(spec, {}, name ? icon(name) : null, key ? words(key, vars, 'span.nb-label') : null);
    node.addEventListener('click', once(node, run));
    return node;
  }

  /** A button that is only an icon; its words are its name and its tooltip. */
  function iconButton(spec, name, key, run) {
    const node = button(spec, name, null, run);
    return say(say(node, key, null, 'aria-label'), key, null, 'title');
  }

  /** The top line of a panel; what is given goes between the name and the X. */
  function head(key, close, ...more) {
    return el('div.nb-head', {}, words(key, null, 'span.nb-title'), ...more, close && iconButton('button.nb-icon.nb-shut', 'x', 'brw.close', close));
  }

  /** A line that opens and closes what is under it. */
  function fold(content, key, vars, extra) {
    const node = button('button.nb-fold', 'chevron-right', key, () => { content.hidden = !content.hidden; node.setAttribute('aria-expanded', String(!content.hidden)); }, vars);
    node.setAttribute('aria-expanded', 'false');
    content.hidden = true;
    if (extra) node.append(extra);
    return node;
  }

  /** The framed warning: risks, and why something could not be read. */
  const warning = (said) => el('div.nb-risk', {}, icon('triangle-alert'), said);

  /** The server's answer, or an error whose message the owner can read. */
  async function ask(path, body) {
    let reply, data = null;
    try {
      reply = await fetch(path, body === undefined ? { headers: { Accept: 'application/json' } }
        : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    } catch (_) {
      throw Object.assign(new Error(t('brw.net_error')), { offline: true });
    }
    try { data = await reply.json(); } catch (_) { /* not ours: a proxy page, for instance */ }
    if (!reply.ok || !data || data.ok === false) throw new Error((data && typeof data.error === 'string' && data.error) || t('nb.server_error'));
    return data;
  }

  /** Keep Tab inside a box. */
  function holdFocus(box, event) {
    if (event.key !== 'Tab') return;
    const stops = [...box.querySelectorAll('button, input, textarea, a')].filter((n) => !n.disabled && !n.hidden && n.tabIndex !== -1 && !n.closest('[hidden]'));
    if (!stops.length) return;
    const first = stops[0], last = stops[stops.length - 1], now = document.activeElement;
    if (event.shiftKey ? now === first || !box.contains(now) : now === last || !box.contains(now)) {
      event.preventDefault();
      (event.shiftKey ? last : first).focus();
    }
  }

  function locale() { return window.NaotaI18n && window.NaotaI18n.locale ? window.NaotaI18n.locale() : undefined; }

  /** Whole KB, at least one; from 1 MB on, MB with one decimal at most. Never GB: that is how the owner reads it (imposed). */
  function size(bytes) {
    const mb = (bytes || 0) / 1048576;
    const show = (value, digits) => value.toLocaleString(locale(), { maximumFractionDigits: digits });
    return mb >= 1 ? `${show(mb, 1)} MB` : `${show(Math.max(1, Math.round(mb * 1024)), 0)} KB`;
  }

  window.NaotaBrowserKit = { t, el, say, put, sayAgain, words, icon, setIcon, info, once, button, iconButton, head, fold, warning, ask, holdFocus, locale, size };
})();
