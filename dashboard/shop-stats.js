/* Customer inbox, Stats tab: what the A.I. did for the shop owner.
 * window.NaotaShopStats.mount(box, port) draws the tab, .calc holds the arithmetic.
 * port = {
 *   api(path, form?)   GET without form, form POST with it; resolves to data, rejects with a readable message
 *   toast(text, kind)  kind is 'ok' or 'error'
 *   icon(name)         trusted HTML, or '' when the set has no such picture
 *   logo(channel)      trusted HTML
 *   openWaiting()      shows the inbox filtered to chats waiting for the owner
 * } */
(function (root) {
  'use strict';

  const LAST_WEEK = { preset: 'd7' };
  const RANGE_KEY = 'naota.stats.range';
  const ACCOUNT_KEY = 'naota.stats.account';
  const REPORT_URL = '/conversations/morning-report';
  const PRIVACY_URL = '/privacy/settings';
  const SECONDS_SAVED = 60; // per A.I. reply; the screen tells the owner this rule
  const AT_FIRST = '04:00'; // the server only sends inside this window
  const AT_LAST = '11:59';
  const WIDE_WINDOW = '(min-width: 761px)'; // the same edge as in the CSS; below it the figures come before the settings
  const PICKER_REST_MS = 1650; // a picker reports every step; no news for this long means the owner is done

  const t = (key, vars) => (typeof root.t === 'function' ? root.t(key, vars) : key);
  const esc = (text) => String(text ?? '').replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
  const say = (key, vars) => esc(t(key, vars));
  /** A picture for the eye only: unspoken, and no empty box when the icon set has none. */
  const pic = (html, kind = '') => (html ? `<i class="sst-ico${kind}" aria-hidden="true">${html}</i>` : '');

  /** A heading by role, not by tag: the page around restyles every h3 and h4. */
  const heading = (level, html) => `<div class="${level === 3 ? 'sst-title' : 'sst-h4'}" role="heading" aria-level="${level}">${html}</div>`;

  /* ---------- arithmetic ---------- */

  const count = (n) => (typeof n === 'number' && n > 0 && Number.isFinite(n) ? n : 0);
  const seconds = (n) => (typeof n === 'number' && n >= 0 && Number.isFinite(n) ? n : null);
  const isRest = (hour) => hour >= 21 || hour < 7;
  const freed = (ai) => ai * SECONDS_SAVED;
  /** HH:MM inside the sending window; zero padded, so plain text order is clock order. */
  const validAt = (at) => /^\d\d:[0-5]\d$/.test(at) && at >= AT_FIRST && at <= AT_LAST;

  /** Whole percent, but never 0 or 100 while the other side still has something. */
  function percent(part, whole) {
    if (!whole) return null;
    if (part === 0 || part === whole) return part ? 100 : 0;
    return Math.min(99, Math.max(1, Math.round((part / whole) * 100)));
  }

  /** way: none (no earlier figure), same, up, down. pct 0 means a change below one percent. */
  function compare(now, before) {
    if (!count(before)) return { way: 'none', pct: null };
    if (now === before) return { way: 'same', pct: 0 };
    const raw = (Math.abs(now - before) / before) * 100;
    const pct = raw < 1 ? 0 : Math.round(raw);
    if (now > before) return { way: 'up', pct };
    return { way: 'down', pct: now ? Math.min(99, pct) : 100 };
  }

  /** Busiest hour, or null when nobody wrote. */
  function busiest(hours) {
    const top = Math.max(...hours);
    return top > 0 ? hours.indexOf(top) : null;
  }

  /** One period from the server, with every gap filled so drawing never has to check. */
  function tidy(raw) {
    const r = raw || {};
    const accounts = Object.entries(r.by_account || {}).map(([id, v]) => ({
      id, ai: count(v?.ai), human: count(v?.human), customer: count(v?.customer),
    }));
    return {
      ai: count(r.ai),
      human: count(r.human),
      chats: count(r.chats),
      fresh: count(r.new_chats),
      waitAi: seconds(r.wait_ai),
      waitHuman: seconds(r.wait_human),
      rest: count(r.ai_rest),
      hours: Array.from({ length: 24 }, (_, h) => count(r.hours?.[h])),
      accounts: accounts.filter((a) => a.ai + a.human).sort((a, b) => b.ai + b.human - a.ai - a.human),
      bots: Object.entries(r.by_bot || {}).map(([id, n]) => ({ id, n: count(n) }))
        .filter((b) => b.n).sort((a, b) => b.n - a.n),
    };
  }

  /* ---------- wording ---------- */

  function num(value, digits = 0) {
    const options = { maximumFractionDigits: digits };
    try {
      return new Intl.NumberFormat(t('sst.locale'), options).format(value);
    } catch {
      return new Intl.NumberFormat('vi-VN', options).format(value); // dictionary not here yet
    }
  }

  const pctText = (p) => (p === null ? '-' : `${num(p)}%`);
  const messages = (n) => t('sst.messages', { count: n, n: num(n) });

  function duration(value) {
    const s = seconds(value);
    if (s === null) return '-';
    if (s < 0.5) return t('sst.dur.instant');
    // One decimal below ten, none above: the rounding error stays under 5 percent either way.
    const short = (v) => (v < 9.95 ? Math.round(v * 10) / 10 : Math.round(v));
    if (Math.round(s) < 60) return t('sst.dur.second', { count: Math.round(s), n: num(Math.round(s)) });
    const minutes = short(s / 60);
    if (minutes < 60) return t('sst.dur.minute', { count: minutes, n: num(minutes, 1) });
    const hours = short(s / 3600);
    return t('sst.dur.hour', { count: hours, n: num(hours, 1) });
  }

  /** Escaped, and the number never leaves its unit at the end of a line. */
  const durationHtml = (value) => esc(duration(value)).replace(/(\d) /g, '$1&#160;');

  /** mood: 'more' when a rise is good, 'less' when a fall is good, 'plain' when neither is. */
  function change(now, before, mood) {
    const { way, pct } = compare(now, before);
    if (way === 'none') return { tone: '', text: t('sst.delta.none') };
    if (way === 'same') return { tone: '', text: t('sst.delta.same') };
    const vars = { pct: pct ? pctText(pct) : t('sst.delta.tiny') };
    const up = way === 'up';
    if (mood === 'more') {
      return up ? { tone: 'good', text: t('sst.delta.better', vars) } : { tone: 'bad', text: t('sst.delta.worse', vars) };
    }
    if (mood === 'less') {
      return up ? { tone: 'bad', text: t('sst.delta.slower', vars) } : { tone: 'good', text: t('sst.delta.faster', vars) };
    }
    return { tone: '', text: up ? t('sst.delta.up', vars) : t('sst.delta.down', vars) };
  }

  /** What to call each account: the owner's own name for it, never our channel code. Map of id to text. */
  function accountLabels(accounts, channels) {
    const list = Array.isArray(channels) ? channels : [];
    const channelNames = new Map(list.map((c) => [c?.id, c?.nhan === c?.id ? '' : c?.nhan]));
    const times = new Map();
    for (const a of accounts) times.set(a.name, (times.get(a.name) || 0) + 1);
    return new Map(accounts.map(({ id, name, channel }) => {
      const cut = id.indexOf(':');
      const from = channelNames.get(channel ?? id.slice(0, Math.max(0, cut))) || '';
      if (!name || name === id) return [id, `${from} ${id.slice(cut + 1)}`.trim()]; // the owner never named it
      return [id, from && times.get(name) > 1 ? `${name} (${from})` : name];
    }));
  }

  const hourVars = (hour) => ({ from: hour, to: hour + 1 });

  /* ---------- memory on this machine ---------- */

  function recall(key) {
    try { return root.localStorage.getItem(key) || ''; } catch { return ''; }
  }
  function remember(key, value) {
    try { root.localStorage.setItem(key, value); } catch { /* private mode: the choice lasts until reload */ }
  }
  function recallRange() {
    try { return JSON.parse(recall(RANGE_KEY)); } catch { return null; }
  }

  /* ---------- drawing: numbers ---------- */

  const deltaHtml = (now, before, mood) => {
    const { tone, text } = change(now, before, mood);
    return `<span class="sst-delta${tone ? ` sst-${tone}` : ''}">${esc(text)}</span>`;
  };

  function heroHtml(now, before, icon) {
    const lead = now.ai
      ? say('sst.hero.lead', { count: now.ai, n: num(now.ai) })
      : say('sst.hero.nothing');
    const fact = (value, label, note) =>
      `<div class="sst-fact"><b>${value}</b><span>${label}</span><small>${note}</small></div>`;
    return `<section class="sst-card sst-hero">
      <div class="sst-headline">${pic(icon('sparkles'), ' sst-spark')}${heading(3, lead)}</div>
      ${now.ai || before.ai ? deltaHtml(now.ai, before.ai, 'more') : ''}
      <div class="sst-facts">
        ${fact(pctText(percent(now.ai, now.ai + now.human)), say('sst.hero.share'), say('sst.hero.share_note'))}
        ${fact(now.ai ? durationHtml(freed(now.ai)) : '-', say('sst.hero.freed'), say('sst.hero.freed_note'))}
        ${fact(num(now.rest), say('sst.hero.rest'), say('sst.hero.rest_note'))}
      </div>
    </section>`;
  }

  function waitHtml(name, now, before) {
    // Compare what is shown, not hidden fractions of a second.
    const whole = (s) => (s === null ? 0 : Math.max(1, Math.round(s)));
    const delta = now === null ? '' : deltaHtml(whole(now), whole(before), 'less');
    return `<div><small>${name}</small><b>${durationHtml(now)}</b>${delta}</div>`;
  }

  function tilesHtml(now, before, waiting, icon) {
    const fresh = now.fresh ? say('sst.tile.fresh', { count: now.fresh, n: num(now.fresh) }) : say('sst.tile.no_fresh');
    return `<div class="sst-tiles">
      <section class="sst-card">${heading(4, `${pic(icon('users'))}${say('sst.tile.chats')}`)}
        <b class="sst-big">${esc(num(now.chats))}</b><span>${fresh}</span></section>
      <section class="sst-card">${heading(4, `${pic(icon('zap'))}${say('sst.tile.wait')}`)}
        <div class="sst-pair">${waitHtml(say('sst.ai'), now.waitAi, before.waitAi)}${waitHtml(say('sst.you'), now.waitHuman, before.waitHuman)}</div></section>
      <section class="sst-card">${heading(4, `${pic(icon('hand'))}${say('sst.tile.human')}`)}
        <b class="sst-big">${esc(num(now.human))}</b>${deltaHtml(now.human, before.human, 'plain')}</section>
      <button type="button" class="sst-card sst-waiting${waiting ? ' sst-due' : ''}" id="sst-waiting" data-do="waiting">
        <span class="sst-h4">${pic(icon('inbox'))}${say('sst.tile.waiting')}</span>
        <b class="sst-big">${esc(num(waiting))}</b>
        <span class="sst-go">${waiting ? say('sst.tile.waiting_open') : say('sst.tile.waiting_none')}${icon('chevron-right')}</span>
      </button>
    </div>`;
  }

  function hoursHtml(hours) {
    const peak = busiest(hours);
    const title = heading(3, say('sst.hours.title'));
    if (peak === null) return `<section class="sst-card">${title}<p class="sst-empty">${say('sst.hours.empty')}</p></section>`;
    const columns = hours.map((n, h) => {
      const label = say('sst.hours.at', { ...hourVars(h), messages: messages(n) });
      const height = n ? `max(4px,${((n / hours[peak]) * 100).toFixed(1)}%)` : '0';
      // One Tab stop for the whole chart, arrows move inside it.
      return `<button type="button" class="sst-col${isRest(h) ? ' sst-rest' : ''}${h === peak ? ' sst-peak' : ''}" id="sst-hour-${h}" data-hour="${h}"
        tabindex="${h === peak ? 0 : -1}" aria-label="${label}"><i style="height:${height}"></i></button>`;
    }).join('');
    const axis = [0, 6, 12, 18, 23].map((h) => `<span>${say('sst.hours.tick', { hour: h })}</span>`).join('');
    return `<section class="sst-card">${title}
      <p class="sst-lead">${say('sst.hours.peak', hourVars(peak))}</p>
      <div class="sst-chart" role="group" aria-label="${say('sst.hours.title')}">${columns}</div>
      <div class="sst-axis" aria-hidden="true">${axis}</div>
      <p class="sst-readout">${say('sst.hours.hint')}</p>
      <p class="sst-legend"><span><i></i>${say('sst.hours.day')}</span><span class="sst-rest"><i></i>${say('sst.hours.rest')}</span></p>
    </section>`;
  }

  /** The extra figure shows on hover, focus or tap, after the others or right under them. It takes no height and is always in the spoken label. */
  function rowHtml({ logo = '', name, bar, share = '', main, extra }) {
    return `<button type="button" class="sst-row" data-do="row" aria-label="${esc([name, share, ...main, extra].filter(Boolean).join(', '))}">
      <span class="sst-name">${logo}<span>${esc(name)}</span></span>
      <span class="sst-bar" aria-hidden="true">${bar}</span>
      <span class="sst-nums">${share && `<span class="sst-share">${esc(share)}</span>`}${main.map((m) => `<span>${esc(m)}</span>`).join('')}
        <span class="sst-extra"><span>${esc(extra)}</span></span></span>
    </button>`;
  }

  function listHtml(title, rows, legend = '') {
    const body = rows.length ? legend + rows.join('') : `<p class="sst-empty">${say('sst.list.empty')}</p>`;
    return `<section class="sst-card">${heading(3, title)}${body}</section>`;
  }

  /** Length: this account's replies next to the busiest one's. Colours: its own two sides. */
  function accountBar(ai, human, most) {
    const part = (side, n) => (n ? `<i class="sst-${side}" style="width:${((n / (ai + human)) * 100).toFixed(1)}%"></i>` : '');
    return `<span class="sst-used" style="width:max(4px,${(((ai + human) / most) * 100).toFixed(1)}%)">${part('ai', ai)}${part('you', human)}</span>`;
  }

  function accountsHtml(now, names, logo) {
    const [first] = now.accounts; // sorted, so this one has the most replies
    const rows = now.accounts.map((a) => {
      const cut = a.id.indexOf(':');
      return rowHtml({
        logo: logo(a.id.slice(0, Math.max(0, cut))),
        name: names.get(a.id) || t('sst.account.gone', { id: a.id.slice(cut + 1) }),
        bar: accountBar(a.ai, a.human, first.ai + first.human),
        share: t('sst.account.share', { pct: pctText(percent(a.ai, a.ai + a.human)) }),
        main: [t('sst.account.ai', { n: num(a.ai) }), t('sst.account.you', { n: num(a.human) })],
        extra: t('sst.account.customer', { count: a.customer, n: num(a.customer) }),
      });
    });
    const legend = `<p class="sst-legend"><span class="sst-ai"><i></i>${say('sst.ai')}</span><span class="sst-you"><i></i>${say('sst.you')}</span></p>`;
    return listHtml(say('sst.account.title'), rows, legend);
  }

  function botsHtml(now, before, names) {
    const earlier = new Map(before.bots.map((b) => [b.id, b.n]));
    const rows = now.bots.map((b) => rowHtml({
      name: names[b.id] || b.id,
      bar: `<i class="sst-ai" style="width:${percent(b.n, now.bots[0].n)}%"></i>`,
      main: [messages(b.n)],
      extra: earlier.has(b.id) ? t('sst.bot.before', { messages: messages(earlier.get(b.id)) }) : t('sst.delta.none'),
    }));
    return listHtml(say('sst.bot.title'), rows);
  }

  /* ---------- drawing: settings ---------- */

  function helpHtml(name, lines) {
    const text = lines.map((line) => `<p>${esc(line)}</p>`).join('');
    const info = root.NaotaInfo;
    return info ? info.btn(name) + info.body(text) : `<div class="sst-note">${text}</div>`;
  }

  const optionHtml = (value, label, chosen) =>
    `<option value="${esc(value)}"${chosen ? ' selected' : ''}>${esc(label)}</option>`;

  function tickHtml(field, label, checked, disabled) {
    return `<label class="sst-tick"><input type="checkbox" id="sst-${field}" data-save="${field}"${checked ? ' checked' : ''}${disabled ? ' disabled' : ''}><span>${label}</span></label>`;
  }

  /** The time box is drawn once and never redrawn: a redraw would take the caret and the half typed time with it. */
  const MORNING_FRAME = `<div class="sst-mr-head"></div>
    <div class="sst-more" hidden>
      <label class="sst-field"><span class="sst-at-label"></span><input type="time" class="sst-at" id="sst-at" data-at="1" required
        min="${AT_FIRST}" max="${AT_LAST}"></label>
      <div class="sst-mr-rest"></div>
    </div>`;

  function morningHeadHtml(m) {
    const help = helpHtml(t('sst.mr.help'), [t('sst.mr.help1'), t('sst.mr.help2'), t('sst.mr.help3')]);
    return `<div class="sst-line">${tickHtml('on', say('sst.mr.title'), m.on, !m.allowed)}${help}
        <button type="button" class="sst-btn" id="sst-send" data-do="send">${say('sst.mr.send')}</button></div>
      ${m.allowed ? '' : `<p class="sst-why">${say('sst.mr.not_allowed')}</p>`}`;
  }

  function morningRestHtml(m) {
    // Zalo that stopped being ready can still be unticked, only not ticked again.
    return `${tickHtml('pos', say('sst.mr.pos'), m.pos)}
      <div class="sst-zalo">${tickHtml('zalo', say('sst.mr.zalo'), m.zalo, !m.zalo_ready && !m.zalo)}
        ${m.zalo_ready ? '' : `<p class="sst-why">${m.zalo_why ? esc(m.zalo_why) : say('sst.mr.zalo_off')}</p>`}</div>`;
  }

  const keepLabel = (days) => (days ? t('sst.keep.days', { count: days, n: num(days) }) : t('sst.keep.never'));

  function privacyHtml(p, asking) {
    const shown = asking ?? p.days;
    const choices = [...new Set([0, ...p.choices, p.days])].sort((a, b) => a - b);
    const ask = asking === null ? '' : `<div class="sst-ask" role="alertdialog" aria-labelledby="sst-ask-text">
      <p id="sst-ask-text">${say('sst.keep.ask', { count: asking, n: num(asking) })}</p>
      <button type="button" class="sst-btn" id="sst-keep-no" data-do="keep-no">${say('sst.keep.no')}</button>
      <button type="button" class="sst-btn sst-danger" id="sst-keep-yes" data-do="keep-yes">${say('sst.keep.yes')}</button>
    </div>`;
    // The mark shares a box with the picker: on a phone the title goes above both, and the mark is never left alone.
    return `<div class="sst-keep"><label for="sst-keep">${say('sst.keep.title')}</label>
      <span class="sst-choice"><select id="sst-keep" data-keep="1">${choices.map((d) => optionHtml(d, keepLabel(d), d === shown)).join('')}</select>
        ${helpHtml(t('sst.keep.help'), [t('sst.keep.help1'), t('sst.keep.help2')])}</span></div>${ask}`;
  }

  const tidyPrivacy = (data) => ({
    days: count(data.retention_days),
    choices: (Array.isArray(data.choices) ? data.choices : []).map(count).filter(Boolean),
  });

  /** Redraw a region without dropping the keyboard user back to the top of the page. */
  function redraw(box, html) {
    const doc = root.document;
    const active = doc.activeElement;
    const id = active && box.contains(active) ? active.id : '';
    box.innerHTML = html;
    if (id) doc.getElementById(id)?.focus({ preventScroll: true });
  }

  /* ---------- the tab ---------- */

  function mount(box, port) {
    box.innerHTML = `<div class="sst">
      <div class="sst-top">
        <button type="button" class="sst-btn sst-period" id="sst-period" data-do="period"></button>
        <span class="sst-account" hidden></span>
      </div>
      <div class="sst-settings"><div class="sst-morning" hidden>${MORNING_FRAME}</div><div class="sst-privacy" hidden></div></div>
      <div class="sst-body"></div>
      <div class="sst-body" hidden></div>
    </div>`;
    const [periodBtn, accountBox, settingsBox, morningBox, privacyBox] = ['.sst-period', '.sst-account', '.sst-settings', '.sst-morning', '.sst-privacy']
      .map((selector) => box.querySelector(selector));
    const bodies = [...box.querySelectorAll('.sst-body')];
    const [figuresBox, detailsBox] = bodies; // what the A.I. did and the four tiles; the hours, the lists and the note
    const [headBox, moreBox, atLabel, atBox, restBox] = ['.sst-mr-head', '.sst-more', '.sst-at-label', '.sst-at', '.sst-mr-rest']
      .map((selector) => morningBox.querySelector(selector));
    const icon = (name) => port.icon?.(name) || '';
    const logo = (channel) => port.logo?.(channel) || '';
    const reason = (error) => error?.message || t('sst.error.unknown');

    let dead = false;
    let turn = 0; // only the newest question may draw its answer
    let range = recallRange();
    let account = recall(ACCOUNT_KEY);
    let accounts = [];
    let labels = new Map();
    let stats = null;
    let failure = '';
    let morning = null;
    let privacy = null;
    let asking = null; // days waiting for the owner's yes
    let sending = false;
    let drawing = false; // a focused control that a redraw removes still reports "change"
    let typing = false; // the time is being typed, so a "change" is only a part of it
    let atShown = ''; // the last time put in the box by us or saved by the owner
    let atWanted = null; // the newest time the owner set, until its own save is answered
    let atSaves = 0;
    let atTimer = 0;
    let saves = 0;
    let language = 0; // switches so far
    let openedRow = null;
    let tapCloses = false;
    const drawn = new Map();
    let queue = Promise.resolve();

    function fill(region, html) {
      drawing = true;
      try { redraw(region, html); } finally { drawing = false; }
    }

    /** Only the figures ever move, never the settings: a time box taken off the page drops the caret and the half typed time. */
    const wideWindow = root.matchMedia?.(WIDE_WINDOW);
    function place() {
      const active = root.document.activeElement;
      if (!wideWindow || wideWindow.matches) settingsBox.after(figuresBox);
      else settingsBox.before(figuresBox);
      if (active && figuresBox.contains(active)) active.focus({ preventScroll: true });
      if (active === atBox) atBox.scrollIntoView({ block: 'nearest' });
    }

    /* The date picker may load after us, so it is looked up at every use. */
    const period = () => root.NaotaPeriod || null;
    function currentRange() {
      const picker = period();
      if (!picker || !range || typeof range !== 'object') return LAST_WEEK;
      return picker.clean(range, LAST_WEEK) || LAST_WEEK;
    }

    function paintTop() {
      const picker = period();
      const value = currentRange();
      const label = picker ? picker.label(value) : t('sst.range.week');
      const dates = picker && value.preset ? picker.datesLabel(value) : '';
      periodBtn.innerHTML = `${pic(icon('calendar'))}<span class="sst-when"><b>${esc(label)}</b>${dates ? `<span>${esc(dates)}</span>` : ''}</span>${pic(icon('chevron-down'))}`;
      accountBox.hidden = accounts.length < 2;
      const options = accounts.map((a) => optionHtml(a.id, labels.get(a.id), a.id === account));
      fill(accountBox, accountBox.hidden ? '' : `<label class="sst-field"><span>${say('sst.account.pick')}</span>
        <select id="sst-pick" data-pick="1">${optionHtml('', t('sst.account.all'), !account)}${options.join('')}</select></label>`);
    }

    function paintBody() {
      detailsBox.hidden = Boolean(failure) || !stats;
      if (detailsBox.hidden) fill(detailsBox, '');
      if (failure) {
        fill(figuresBox, `<div class="sst-card sst-error" role="alert"><p>${say('sst.error.load', { why: failure })}</p>
          <button type="button" class="sst-btn" id="sst-retry" data-do="retry">${say('sst.error.retry')}</button></div>`);
        return;
      }
      if (!stats) {
        fill(figuresBox, `<p class="sst-card sst-empty sst-first">${say('sst.loading')}</p>`);
        return;
      }
      const { now, before, waiting, bots } = stats;
      fill(figuresBox, heroHtml(now, before, icon) + tilesHtml(now, before, waiting, icon));
      fill(detailsBox, `${hoursHtml(now.hours)}
        <div class="sst-lists">${accountsHtml(now, labels, logo)}${botsHtml(now, before, bots)}</div>
        <p class="sst-foot">${say('sst.foot')}</p>`);
    }

    /** Same HTML, no redraw: a tick being pressed right now keeps its click. */
    function fillIfNew(region, html) {
      if (drawn.get(region) === html) return;
      drawn.set(region, html);
      fill(region, html);
    }

    function paintMorning() {
      morningBox.hidden = !morning;
      if (!morning) return;
      fillIfNew(headBox, morningHeadHtml(morning));
      fillIfNew(restBox, morningRestHtml(morning));
      atLabel.textContent = t('sst.mr.at');
      if (!atEdited()) showAt();
      // Hiding a box takes its caret too, so an owner still in there finishes first.
      moreBox.hidden = !morning.on && root.document.activeElement !== atBox;
    }

    const atGoal = () => atWanted ?? morning.at;
    const atEdited = () => typing || atBox.value !== atShown;
    function showAt() {
      atShown = atGoal();
      if (atBox.value !== atShown) atBox.value = atShown;
    }

    function paintPrivacy() {
      privacyBox.hidden = !privacy;
      fill(privacyBox, privacy ? privacyHtml(privacy, asking) : '');
    }

    function paintAll() {
      paintTop();
      paintBody();
      paintMorning();
      paintPrivacy();
    }

    function setAccount(id) {
      account = id;
      remember(ACCOUNT_KEY, id);
    }

    const bodiesBusy = (busy) => bodies.forEach((part) => part.setAttribute('aria-busy', String(busy)));

    async function load() {
      const mine = ++turn;
      const span = period()?.dates(currentRange());
      const ask = new URLSearchParams(span ? { from: span.from, to: span.to } : { days: '7' });
      ask.set('account', account);
      bodiesBusy(true);
      let data = null;
      let why = '';
      try {
        data = await port.api(`/conversations/insights?${ask}`);
        if (!data?.now) throw new Error(t('sst.error.unknown'));
      } catch (error) {
        why = reason(error);
      }
      if (dead || mine !== turn) return;
      if (!why) {
        accounts = Array.isArray(data.accounts) ? data.accounts : [];
        labels = accountLabels(accounts, data.channels);
        if (account && data.account && accounts.length < 2) {
          // The picker is hidden now, so a leftover filter could never be lifted by hand.
          setAccount('');
          await load();
          return;
        }
        if (account && !data.account) setAccount('');
        stats = {
          now: tidy(data.now), before: tidy(data.before), waiting: count(data.needs_you), bots: data.bot_names || {},
        };
      }
      failure = why;
      bodiesBusy(false);
      paintTop();
      paintBody();
    }

    /** A settings block that cannot be read stays hidden; the numbers do not depend on it. */
    async function read(url) {
      try {
        const data = await port.api(url);
        return dead ? null : data;
      } catch { return null; }
    }

    /** Of a block already shown only Zalo's state is taken, and only from the newest language: the rest is the owner's, a save may be on its way. */
    async function readMorning() {
      const asked = language;
      const data = await read(REPORT_URL);
      if (!data) return;
      if (!morning) morning = data;
      else if (asked === language) morning = { ...morning, zalo_ready: data.zalo_ready, zalo_why: data.zalo_why };
      paintMorning();
    }

    async function readPrivacy() {
      const data = await read(PRIVACY_URL);
      if (!data) return;
      privacy ??= tidyPrivacy(data);
      paintPrivacy();
    }

    const loadSettings = () => Promise.all([morning ? null : readMorning(), privacy ? null : readPrivacy()]);

    function savedText(field) {
      if (field === 'at') return t('sst.saved.at', { at: morning.at });
      if (field === 'pos') return morning.pos ? t('sst.saved.pos_on') : t('sst.saved.pos_off');
      if (field === 'zalo') return morning.zalo ? t('sst.saved.zalo_on') : t('sst.saved.zalo_off');
      return morning.on ? t('sst.saved.on', { at: morning.at }) : t('sst.saved.off');
    }

    /** Saves run one after another: two at once could reach the server in the wrong order. */
    function saveMorning(field, value) {
      const run = async () => {
        const asked = language;
        try {
          const got = await port.api(REPORT_URL, { action: 'save', [field]: value }); // also when the tab is gone by now
          if (dead) return;
          if (!got) throw new Error(t('sst.error.unknown'));
          morning = asked === language ? got : { ...got, zalo_why: morning.zalo_why }; // its reason is in the old language
          const held = field === 'at' ? got.at : (got[field] ? '1' : '0');
          if (held !== value) throw new Error(t('sst.error.refused'));
          port.toast(savedText(field), 'ok');
        } catch (error) {
          if (!dead) port.toast(t('sst.error.save', { why: reason(error) }), 'error');
        } finally {
          saves -= 1;
          if (field === 'at') {
            atSaves -= 1;
            if (!atSaves) atWanted = null;
          }
          morningBusy();
          if (!dead) paintMorning();
        }
      };
      saves += 1;
      if (field === 'at') atSaves += 1;
      morningBusy();
      queue = queue.then(run);
    }

    /** The owner is done with the time box. Only a time they changed is saved, so a second call is harmless. */
    function commitAt() {
      root.clearTimeout(atTimer);
      if (!morning || !atEdited()) return;
      const at = atBox.value;
      typing = false;
      if (validAt(at) && at !== atGoal()) {
        atWanted = at;
        saveMorning('at', at);
      }
      showAt();
    }

    function onAtChange() {
      root.clearTimeout(atTimer);
      if (!typing && atEdited()) atTimer = root.setTimeout(commitAt, PICKER_REST_MS);
    }

    function onAtKey(event) {
      const { key } = event;
      if (key === 'Enter') commitAt();
      else if (key === ' ' || key === 'F4' || (event.altKey && key === 'ArrowDown')) typing = false; // opens the picker
      else if ((key.length === 1 && !event.ctrlKey && !event.metaKey) || ['Backspace', 'Delete', 'ArrowUp', 'ArrowDown'].includes(key)) {
        typing = true;
        root.clearTimeout(atTimer);
      }
    }

    function morningBusy() {
      morningBox.setAttribute('aria-busy', String(sending || saves > 0));
    }

    async function sendReport() {
      if (sending) return;
      sending = true;
      morningBusy();
      try {
        const zalo = (await port.api(REPORT_URL, { action: 'send' }))?.zalo;
        if (dead) return;
        if (!zalo) port.toast(t('sst.sent.app'), 'ok');
        else if (zalo.sent) port.toast(t('sst.sent.both'), 'ok');
        else port.toast(t('sst.sent.zfail', { why: zalo.error || t('sst.error.unknown') }), 'error');
      } catch (error) {
        if (!dead) port.toast(t('sst.error.send', { why: reason(error) }), 'error');
      } finally {
        sending = false;
        morningBusy();
      }
    }

    function askKeep(days) {
      asking = days;
      paintPrivacy();
      root.document.getElementById(days === null ? 'sst-keep' : 'sst-keep-no')?.focus();
    }

    async function saveKeep(days) {
      askKeep(null);
      privacyBox.setAttribute('aria-busy', 'true');
      try {
        const got = await port.api(PRIVACY_URL, { retention_days: String(days) });
        if (dead) return;
        if (typeof got?.retention_days !== 'number') throw new Error(t('sst.error.unknown'));
        privacy.days = got.retention_days;
        if (privacy.days !== days) throw new Error(t('sst.error.refused'));
        port.toast(days ? t('sst.saved.keep', { count: days, n: num(days) }) : t('sst.saved.keep_off'), 'ok');
      } catch (error) {
        if (!dead) port.toast(t('sst.error.save', { why: reason(error) }), 'error');
      } finally {
        privacyBox.setAttribute('aria-busy', 'false');
        if (!dead) paintPrivacy();
      }
    }

    function pickPeriod() {
      const picker = period();
      if (!picker) return;
      if (picker.isOpen()) {
        picker.close();
        return;
      }
      picker.open({
        anchor: periodBtn,
        value: currentRange(),
        onApply(value) {
          if (dead) return;
          range = value;
          remember(RANGE_KEY, JSON.stringify(currentRange()));
          paintTop();
          load();
        },
      });
    }

    /* ---------- events, all caught on the box because regions are redrawn ---------- */

    const actions = {
      period: pickPeriod,
      retry: () => refresh(), // also reads again a settings block that failed
      waiting: () => port.openWaiting(),
      row: (el) => openRow(tapCloses ? null : el),
      send: sendReport,
      'keep-no': () => askKeep(null),
      'keep-yes': () => saveKeep(asking),
    };

    function onClick(event) {
      const el = event.target.closest('[data-do]');
      if (el) actions[el.dataset.do](el);
      else onHour(event); // iPhone taps do not focus a button
    }

    function onChange(event) {
      const el = event.target;
      if (drawing) return;
      if (el.dataset.at) {
        onAtChange();
      } else if (el.dataset.save) {
        const on = el.checked;
        el.checked = !on; // back to what the server holds until it answers
        saveMorning(el.dataset.save, on ? '1' : '0');
      } else if (el.dataset.pick) {
        setAccount(el.value);
        load();
      } else if (el.dataset.keep) {
        const days = Number(el.value);
        if (days === privacy.days) askKeep(null);
        else if (days) askKeep(days);
        else saveKeep(0);
      }
    }

    function onHour(event) {
      const column = event.target.closest('[data-hour]');
      if (column) box.querySelector('.sst-readout').textContent = column.getAttribute('aria-label');
    }

    /** One row at a time shows its extra figure: it may lie over a neighbour, so two of them would hide each other. */
    function openRow(row) {
      openedRow?.classList.remove('sst-open');
      openedRow = row;
      openedRow?.classList.add('sst-open');
    }

    /** The mouse or the caret went somewhere. Off the rows, the one with the caret shows again. */
    function onPoint(event) {
      onHour(event);
      openRow(event.target.closest('.sst-row') || root.document.activeElement?.closest('.sst-row') || null);
    }

    function onLeave(event) {
      if (event.target === openedRow) openRow(null);
      if (!event.target.dataset.at) return;
      commitAt();
      paintMorning();
    }

    function onPress(event) {
      tapCloses = event.pointerType === 'touch' && Boolean(openedRow) && event.target.closest('.sst-row') === openedRow;
      if (event.target.dataset.at) typing = false; // a finger or a mouse leads to the picker; the next key says otherwise
    }

    function onKey(event) {
      if (event.key === 'Escape' && asking !== null) {
        event.stopPropagation(); // Escape answers the question, not the whole inbox
        askKeep(null);
        return;
      }
      if (event.target.dataset.at) {
        onAtKey(event);
        return;
      }
      const column = event.target.closest('[data-hour]');
      if (!column) return;
      const hour = Number(column.dataset.hour);
      const next = {
        ArrowLeft: Math.max(0, hour - 1), ArrowRight: Math.min(23, hour + 1), Home: 0, End: 23,
      }[event.key];
      if (next === undefined) return;
      event.preventDefault();
      const target = root.document.getElementById(`sst-hour-${next}`);
      column.setAttribute('tabindex', '-1');
      target.setAttribute('tabindex', '0');
      target.focus();
    }

    /** The server words the report's reason and the channel names, so they are asked for again. */
    function onLanguage() {
      language += 1;
      paintAll();
      readMorning();
      if (accounts.some((a) => labels.get(a.id) !== a.name)) load();
    }

    const listeners = {
      click: onClick, change: onChange, mouseover: onPoint, mouseleave: onPoint, focusin: onPoint, focusout: onLeave, pointerdown: onPress, keydown: onKey,
    };
    for (const [name, handler] of Object.entries(listeners)) box.addEventListener(name, handler);
    root.addEventListener('naota:i18n', onLanguage);
    wideWindow?.addEventListener('change', place);

    function refresh() {
      return Promise.all([load(), loadSettings()]).then(() => undefined);
    }

    function destroy() {
      if (dead) return;
      commitAt(); // leaving the tab is leaving the box
      dead = true;
      if (period()?.isOpen()) period().close();
      for (const [name, handler] of Object.entries(listeners)) box.removeEventListener(name, handler);
      root.removeEventListener('naota:i18n', onLanguage);
      wideWindow?.removeEventListener('change', place);
      box.innerHTML = '';
    }

    place();
    paintAll();
    refresh();
    return { refresh, destroy };
  }

  root.NaotaShopStats = {
    mount,
    calc: { percent, compare, busiest, freed, isRest, tidy, duration, change, validAt },
  };
})(typeof window === 'undefined' ? globalThis : window);
