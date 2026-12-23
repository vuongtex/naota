// Card under a "plan ran out" bubble: when the question will be asked again, and the
// controls for it. The server owns the clock and the question; this file only displays,
// counts down, and passes on what the customer chose.
(function (root) {
  'use strict';

  const MINUTE = 60000;
  const ENGINES = new Map([
    ['claude-code', 'Claude Code'], ['codex', 'ChatGPT'],
    ['grok-cli', 'Grok Build'], ['antigravity-cli', 'Antigravity CLI'],
  ]);
  // Phases: limit (server has not said yet), wait, running, done, cancelled, gone.
  const ENDED = new Set(['done', 'cancelled', 'gone']);

  const text = (value) => (typeof value === 'string' ? value : '');
  const count = (value) => (Number.isFinite(value) && value > 0 ? value : 0);

  function clock(ms, now, t) {
    const at = new Date(ms);
    if (Number.isNaN(at.getTime())) return '';
    const two = (n) => String(n).padStart(2, '0');
    const time = two(at.getHours()) + ':' + two(at.getMinutes());
    if (at.toDateString() === new Date(now).toDateString()) return time;
    const month = t('rsm.months').split(' ')[at.getMonth()] || String(at.getMonth() + 1);
    return t('rsm.time_date', { time, day: at.getDate(), month });
  }

  function remaining(ms, t) {
    if (ms < MINUTE) return t('rsm.left.soon');
    const total = Math.floor(ms / MINUTE);
    const hours = Math.floor(total / 60);
    const minutes = total % 60;
    const h = t('rsm.hours', { count: hours });
    const m = t('rsm.minutes', { count: minutes });
    if (!hours) return t('rsm.left.in', { span: m });
    return t('rsm.left.in', { span: minutes ? t('rsm.hours_minutes', { hours: h, minutes: m }) : h });
  }

  function whyText(rec, t) {
    switch (rec.reason) {
      case 'partial': return t('rsm.why.partial');
      case 'no_reset': return t('rsm.why.no_reset');
      case 'too_far': return t('rsm.why.too_far');
      case 'max_attempts':
        return rec.attempt ? t('rsm.why.max_attempts', { count: rec.attempt }) : t('rsm.why.max_unknown');
      case 'off': return t('rsm.why.off');
      default: return t('rsm.why.other');
    }
  }

  const ENTITIES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

  // The reminder goes behind the page's shared "i" button; without it, plainly on the card.
  function infoBody(words) {
    const safe = words.replace(/[&<>"']/g, (c) => ENTITIES[c]);
    return root.NaotaInfo ? root.NaotaInfo.body(safe) : '<p class="rsm-note">' + safe + '</p>';
  }

  // Everything the card says, worked out without a page. Null means there is nothing to say.
  function view(rec, now, t) {
    const opens = clock(rec.at * 1000, now, t);
    const out = { status: '', detail: '', left: '', box: null, button: '', engine: '', tip: false };
    // The dot before the main line: lit only while a retry is really booked.
    out.mark = rec.phase === 'running' ? 'busy' : rec.phase === 'wait' && rec.auto ? 'on' : 'dim';
    if (rec.phase === 'limit') {
      if (!rec.at || !opens) return null;
      out.status = t('rsm.opens', { time: opens });
    } else if (rec.phase === 'wait') {
      if (rec.auto) {
        // The countdown alone decides "due", so a wrong device clock cannot split the two lines.
        const left = rec.deadline - now;
        if (rec.deadline && left <= 0) out.status = t('rsm.due');
        else {
          out.status = rec.at && opens ? t('rsm.scheduled', { time: opens }) : t('rsm.scheduled_unknown');
          if (rec.deadline) out.left = remaining(left, t);
          out.detail = t('rsm.keep_on'); // NAOTA may run on the very computer the customer would shut down
        }
      } else {
        out.status = whyText(rec, t);
        out.tip = rec.reason === 'partial'; // the one case where asking again may repeat a send
        if (rec.at && opens) out.detail = t('rsm.opens', { time: opens });
      }
      if (rec.auto || rec.reason === 'off') out.box = rec.auto;
      out.button = 'ready';
      const name = ENGINES.get(rec.engine);
      if (name) out.engine = t('rsm.engine', { name });
    } else if (rec.phase === 'running') {
      out.status = t('rsm.running');
      out.button = 'busy';
    } else if (rec.phase === 'done') {
      out.status = t('rsm.done', { time: clock(rec.started, now, t) });
    } else if (rec.phase === 'cancelled') {
      out.status = rec.stopped ? t('rsm.cancelled_stop') : t('rsm.cancelled_new');
    } else {
      out.status = t('rsm.gone');
    }
    return out;
  }

  // Built once per chat and then edited in place, so keyboard focus survives an update.
  function buildCard(doc, onAuto, onNow) {
    const make = (tag, name, parent) => {
      const node = doc.createElement(tag);
      node.className = name;
      if (parent) parent.appendChild(node);
      return node;
    };
    const card = make('div', 'rsm-card');
    const head = make('div', 'rsm-head', card);
    const status = make('p', 'rsm-status', head);
    status.setAttribute('role', 'status'); // the countdown stays outside so it is not read aloud
    const tip = make('span', 'rsm-tip', head); // outside the status, so it is not read with it
    const left = make('p', 'rsm-left', card);
    const detail = make('p', 'rsm-detail', card);
    const label = make('label', 'rsm-auto', card);
    const box = make('input', 'rsm-box', label);
    box.type = 'checkbox';
    const boxText = make('span', 'rsm-auto-text', label);
    const row = make('div', 'rsm-row', card);
    const button = make('button', 'rsm-now', row);
    button.type = 'button';
    const engine = make('span', 'rsm-engine', row);
    box.addEventListener('change', () => onAuto(box.checked));
    button.addEventListener('click', () => { if (!button.disabled) onNow(); });
    const put = (node, value) => {
      if (node.textContent !== value) node.textContent = value; // rewriting would be read again
      node.hidden = !value;
    };
    let tipShown = '';
    const closeTip = () => {
      const info = tip.querySelector('button');
      // close() shuts whatever box is open on the page, so make sure it is ours.
      if (info && info.getAttribute('aria-expanded') === 'true') root.NaotaInfo.close();
    };
    const putTip = (name, body) => {
      if (tipShown === name + body) return;
      tipShown = name + body;
      const info = tip.querySelector('button');
      if (name && info) { // new language: a new button would orphan an open box
        info.setAttribute('aria-label', name);
        info.setAttribute('title', name);
        tip.lastElementChild.outerHTML = body;
        return;
      }
      closeTip();
      tip.innerHTML = name && root.NaotaInfo ? root.NaotaInfo.btn(name) + body : body;
    };
    return {
      node: card,
      remove() { closeTip(); card.remove(); },
      show(v, t) {
        put(status, v.status);
        if (v.tip) putTip(t('rsm.tip.name'), infoBody(t('rsm.tip.partial')));
        else putTip('', '');
        put(left, v.left);
        put(detail, v.detail);
        label.hidden = v.box === null;
        box.checked = v.box === true;
        put(boxText, t('rsm.auto'));
        row.hidden = !v.button;
        button.disabled = v.button !== 'ready';
        put(button, t('rsm.now'));
        put(engine, v.engine);
        card.classList.toggle('rsm-busy', v.mark === 'busy');
        card.classList.toggle('rsm-on', v.mark === 'on');
      },
    };
  }

  /* options:
   *   send(message)   sends a control message; returns false while disconnected
   *   lastBubble()    last NAOTA bubble of the open chat, or null
   *   currentChat()   id of the open chat, or ''
   *   now, t, document, setTimeout, clearTimeout   optional, for tests */
  function create(options) {
    const doc = options.document || root.document;
    const now = options.now || Date.now;
    const t = options.t || ((key, vars) => root.t(key, vars));
    const later = options.setTimeout || ((fn, ms) => root.setTimeout(fn, ms));
    const clear = options.clearTimeout || ((id) => root.clearTimeout(id));
    const chats = new Map(); // chat id -> record; holds chats that are not open too
    let timer = null;

    const current = () => text(options.currentChat());

    function unmount(rec) {
      if (rec.card) rec.card.remove();
    }

    function render(sid, bubble) {
      const rec = chats.get(sid);
      if (!rec || sid !== current()) return;
      const v = view(rec, now(), t);
      if (!v) return unmount(rec);
      if (!rec.card) rec.card = buildCard(doc, (on) => setAuto(sid, on), () => askNow(sid));
      if (bubble || !rec.card.node.isConnected) {
        const host = bubble || options.lastBubble();
        if (!host) return;
        host.appendChild(rec.card.node);
      }
      rec.card.show(v, t);
      rec.seen = ENDED.has(rec.phase);
    }

    // One timer, set for the moment the minutes on the open card change; none otherwise.
    function plan() {
      if (timer !== null) clear(timer);
      timer = null;
      const rec = chats.get(current());
      if (!rec || rec.phase !== 'wait' || !rec.auto || !rec.deadline || doc.hidden) return;
      const left = rec.deadline - now();
      if (left <= 0) return;
      timer = later(() => { timer = null; refresh(); }, (left % MINUTE) + 1);
    }

    function refresh(sid, bubble) {
      render(sid || current(), bubble);
      plan();
    }

    function record(sid) {
      if (!chats.has(sid)) chats.set(sid, { phase: '', card: null });
      return chats.get(sid);
    }

    function setWaiting(sid, msg, auto) {
      const rec = record(sid);
      // A fresh wait belongs to the newest bubble; an update stays where the card already is.
      if (rec.phase !== 'limit' && rec.phase !== 'wait') unmount(rec);
      const at = count(msg.resume_at);
      const known = Number.isFinite(msg.wait_seconds);
      Object.assign(rec, {
        phase: 'wait', auto, at, clicked: false, seen: false,
        reason: auto ? '' : text(msg.reason) || 'off',
        engine: text(msg.engine),
        attempt: count(msg.attempt),
        // Counting from "seconds left" stays right even when this device's clock is wrong.
        deadline: at ? (known ? now() + count(msg.wait_seconds) * 1000 : at * 1000) : 0,
      });
    }

    function setAuto(sid, on) {
      const rec = chats.get(sid);
      if (!rec || rec.phase !== 'wait' || !(rec.auto || rec.reason === 'off')) return refresh(sid);
      rec.auto = on;
      rec.reason = on ? '' : 'off';
      const sent = options.send({ action: 'resume_auto', session_id: sid, enabled: on });
      rec.unsent = sent === false ? on : undefined;
      refresh(sid);
    }

    function askNow(sid) {
      const rec = chats.get(sid);
      if (!rec || rec.phase !== 'wait') return;
      if (options.send({ action: 'resume_now', session_id: sid }) === false) return;
      rec.clicked = true; // not confirmed yet; undone if the server says the chat is busy
      rec.phase = 'running';
      rec.started = now();
      refresh(sid);
    }

    function onResume(sid, msg) {
      const rec = chats.get(sid);
      if (msg.state === 'scheduled') setWaiting(sid, msg, true);
      else if (msg.state === 'off') setWaiting(sid, msg, false);
      else if (msg.state === 'running') {
        const live = record(sid);
        if (live.phase !== 'running') live.started = now();
        Object.assign(live, { phase: 'running', clicked: false, seen: false });
      } else if (rec && msg.state === 'cancelled') {
        Object.assign(rec, { phase: 'cancelled', stopped: msg.reason === 'stopped', clicked: false });
      } else if (rec && msg.state === 'gone') Object.assign(rec, { phase: 'gone', clicked: false });
      else return;
      if (chats.get(sid).phase !== 'wait') chats.get(sid).unsent = undefined;
      refresh(sid);
    }

    function onError(sid, msg, bubble) {
      let rec = chats.get(sid);
      if (msg.limit && typeof msg.limit === 'object') {
        rec = record(sid);
        // The booking may arrive before this message; then only the place is new.
        if (rec.phase !== 'wait') {
          unmount(rec);
          Object.assign(rec, { phase: 'limit', at: count(msg.limit.reset_epoch), clicked: false });
        }
        refresh(sid, bubble || (sid === current() ? options.lastBubble() : null));
      } else if (rec && rec.clicked) {
        rec.phase = 'wait';
        rec.clicked = false;
        refresh(sid);
      }
    }

    function onHello(items) {
      const held = new Set();
      for (const item of items) {
        const sid = item && typeof item === 'object' ? text(item.session_id) : '';
        if (!sid) continue;
        held.add(sid);
        const rec = chats.get(sid);
        const choice = rec ? rec.unsent : undefined;
        setWaiting(sid, item, item.auto === true);
        chats.get(sid).unsent = undefined;
        // A box ticked while offline: only that choice is passed on, never the question.
        if (choice !== undefined && choice !== (item.auto === true)) setAuto(sid, choice);
      }
      for (const [sid, rec] of chats) {
        if (held.has(sid)) continue;
        // An unconfirmed click may have been lost with the connection.
        if (rec.phase === 'wait' || (rec.phase === 'running' && rec.clicked)) {
          Object.assign(rec, { phase: 'gone', clicked: false, unsent: undefined });
        }
      }
      refresh();
    }

    // Feed every contract message here. where: {chat, bubble}, both optional.
    function handle(msg, where) {
      if (!msg || typeof msg !== 'object') return;
      const sid = text(msg.session_id);
      if (msg.type === 'hello' && Array.isArray(msg.resumes)) onHello(msg.resumes);
      else if (msg.type === 'resume' && sid) onResume(sid, msg);
      else if (msg.type === 'error') {
        const chat = sid || text(where && where.chat) || current();
        if (chat) onError(chat, msg, where && where.bubble);
      }
    }

    // The page learned that a turn of this chat finished.
    function turnEnded(sid) {
      const rec = chats.get(sid);
      if (!rec || rec.phase !== 'running') return;
      rec.phase = 'done'; // "clicked" stays: a busy answer to a click may still be on its way
      refresh(sid);
    }

    // A chat was opened and its bubbles are drawn. busy === false: no turn is running in it.
    function opened(sid, state) {
      for (const [id, rec] of chats) {
        if (id !== sid) unmount(rec);
        else if (rec.seen && !(rec.card && rec.card.node.isConnected)) chats.delete(id);
      }
      if (state && state.busy === false) turnEnded(sid);
      refresh();
    }

    function forget(sid) {
      const rec = chats.get(sid);
      if (rec) unmount(rec);
      chats.delete(sid);
      plan();
    }

    if (root.addEventListener) root.addEventListener('naota:i18n', () => refresh());
    if (doc.addEventListener) {
      doc.addEventListener('visibilitychange', () => (doc.hidden ? plan() : refresh()));
    }
    return { handle, turnEnded, opened, forget };
  }

  root.NaotaResumeCard = { create, view };
})(typeof window === 'undefined' ? globalThis : window);
