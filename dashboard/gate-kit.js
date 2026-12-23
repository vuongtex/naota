/* Small helpers shared by the Saved logins page and the remote access card. */
(function (root) {
  'use strict';

  const t = (key, vars) => root.t(key, vars);

  const esc = (text) => String(text == null ? '' : text).replace(/[&<>"']/g,
    (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]));

  /** Build an element. Children that are strings become text, so nothing needs escaping. */
  function h(tag, props, ...kids) {
    const el = document.createElement(tag);
    for (const [name, value] of Object.entries(props || {})) {
      if (value == null || value === false) continue;
      if (name.startsWith('on')) el.addEventListener(name.slice(2), value);
      else if (name === 'cls') el.className = value;
      else if (name === 'value') el.value = value;
      else el.setAttribute(name, value === true ? '' : String(value));
    }
    el.append(...kids.flat().filter((kid) => kid != null && kid !== false && kid !== ''));
    return el;
  }

  function icon(name) {
    const el = h('span', { cls: 'gk-ic', 'aria-hidden': 'true' });
    el.innerHTML = root.ic ? root.ic(name) || '' : '';
    return el;
  }

  /** An explanation behind an (i); printed open when the page has no such helper.
      `pair`: the button carries the label. Otherwise it is the bare round (i). */
  function info(html, label, pair) {
    const tool = root.NaotaInfo || {};
    const el = h('div', { cls: 'gk-info' });
    if (pair && tool.pair) el.innerHTML = tool.pair(html, label);
    else if (!pair && tool.btn && tool.body) el.innerHTML = tool.btn(label) + tool.body(html);
    else el.innerHTML = '<strong>' + esc(label) + '</strong><div>' + html + '</div>';
    return el;
  }

  const para = (head, key) => '<p>' + (head ? '<b>' + esc(t(head)) + ':</b> ' : '') + (key ? esc(t(key)) : '') + '</p>';
  const steps = (keys) => '<ol>' + keys.map((key) => '<li>' + esc(t(key)) + '</li>').join('') + '</ol>';

  /** Ask the server. Always resolves: {ok, data, error}; `lost` is the word key for "no usable answer". */
  async function call(lost, url, options) {
    try {
      const answer = await fetch(url, options);
      const data = await answer.json();
      const ok = answer.ok && data.ok !== false;
      return { ok, data, error: ok ? '' : data.error || t(lost) };
    } catch (_) { // offline, a proxy page, a cut answer: never the browser's own words
      return { ok: false, data: {}, error: t(lost) };
    }
  }

  /** Redraw a slot only when what it shows changed; the focused control keeps its focus. */
  function fill(slot, facts, build) {
    const mark = JSON.stringify(facts);
    if (slot.gkMark === mark) return;
    slot.gkMark = mark;
    const held = document.activeElement;
    const key = held && slot.contains(held) ? held.getAttribute('data-k') : null;
    slot.replaceChildren(...[build()].flat().filter(Boolean));
    if (key) {
      const again = slot.querySelector('[data-k="' + key + '"]');
      if (again) again.focus({ preventScroll: true });
    }
  }

  /** Wrap a job so that a second start does nothing while the first still runs. */
  function once(job) {
    let busy = false;
    return async (...args) => {
      if (busy) return undefined;
      busy = true;
      try { return await job(...args); } finally { busy = false; }
    };
  }

  /** Enter was meant as "go", not as part of typing with an input method. */
  const isGo = (event) => event.key === 'Enter' && !event.isComposing && event.keyCode !== 229;

  root.NaotaGateKit = { t, h, icon, info, para, steps, call, fill, once, isGo };
})(typeof window === 'undefined' ? globalThis : window);
