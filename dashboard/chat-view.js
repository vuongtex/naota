/* Everything seen inside #chatArea: draws one record, keeps the area in the order
   it is told, and is the only place that adds or removes messages there. */
(function (root, make) {
  const node = typeof require === 'function';
  const api = make(node ? require('./chat-base.js') : root.NaotaChatBase, node ? require('./chat-blocks.js') : root.NaotaChatBlocks);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaChatView = api;
})(typeof window !== 'undefined' ? window : globalThis, function (base, blocks) {
  'use strict';

  const STEER = {
    sent: 'app.steer_sent', live: 'app.steer_live', goal: 'app.steer_goal', after: 'app.steer_after',
    read: 'app.steer_read', turn: 'app.steer_turn', dropped: 'app.steer_dropped',
  };

  const PIC = { check: { cls: 'hinh-on' }, 'triangle-alert': { cls: 'ic-warn' } };

  // 45s, 1m 56s, 1h 30m 40s
  function clockText(ms) {
    const s = Math.max(0, Math.floor(ms / 1000));
    const h = Math.floor(s / 3600);
    const m = Math.floor(s / 60) % 60;
    return (h ? `${h}h ` : '') + (h || m ? `${m}m ` : '') + `${s % 60}s`;
  }

  // Change only what differs, from the first different node to the last one.
  function patch(el, html, doc, start) {
    const box = doc.createElement('div');
    box.innerHTML = html;
    const now = Array.from(el.childNodes).slice(start || 0);
    const want = Array.from(box.childNodes);
    let a = 0;
    while (a < now.length && a < want.length && now[a].isEqualNode(want[a])) a += 1;
    let b = 0;
    while (b < now.length - a && b < want.length - a && now[now.length - 1 - b].isEqualNode(want[want.length - 1 - b])) b += 1;
    const ref = now[now.length - b] || null;
    now.slice(a, now.length - b).forEach((n) => n.remove());
    want.slice(a, want.length - b).forEach((n) => el.insertBefore(n, ref));
  }

  function createView(env) {
    const { doc, h, host } = env;
    const area = () => doc.getElementById('chatArea');
    let shown = []; // what paint() put there, in order

    // ---- pieces of a message ------------------------------------------------
    function lostImage(name) {
      return h('span.kem-mat3', { sayTitle: 'chat.att_gone_hint' }, env.icon('image'),
        h('span.kem-mat3-ten2', { title: name }, name), h('span.kem-mat3-ghi', { say: 'chat.att_gone' }));
    }
    function attachment(a) {
      const name = String(a.name || '');
      if (a.kind !== 'image') return h('span.tep2-nhan', { title: name }, env.svg('file-text'), ' ', name);
      if (!a.url) return lostImage(name);
      const img = h('img', { alt: name, loading: 'lazy', src: a.url });
      const link = h('a.nt-img-link.kem-anh', { href: a.url, 'data-img-ten': name, target: '_blank', rel: 'noopener', sayTitle: 'chat.att_zoom' }, img);
      env.on(img, 'error', () => link.replaceWith(lostImage(name)));
      return link;
    }
    function buttons(el, rec) {
      const role = rec.role === 'user' ? 'user' : 'naota';
      env.put(el, host('msg.buttons', { role, text: rec.text, ts: rec.ts, pinned: Boolean(rec.pinned), error: Boolean(rec.error) }));
    }
    function base1(rec, cls) {
      const el = doc.createElement('div');
      el.className = `msg ${cls}`;
      if (rec.ts) el.setAttribute('data-ts', String(rec.sts || rec.ts / 1000));
      return el;
    }

    function drawUser(rec) {
      const el = base1(rec, 'tin-nguoi2');
      el.setAttribute('data-text', rec.text);
      if (rec.via) {
        el.classList.add('msg-gate');
        el.appendChild(env.say(doc.createElement('div'), 'chat.via_gate', { src: rec.via })).className = 'tin-via';
      }
      const bubble = h('div.bubble');
      if (rec.text) {
        const words = h('div.utext');
        const body = host('msg.userBody', rec.text);
        if (body) env.put(words, body); else words.textContent = rec.text;
        bubble.appendChild(words);
        if (host('msg.isLong', rec.text)) {
          words.classList.add('clamped');
          env.put(bubble, host('msg.foldButton', words));
        }
      }
      if (rec.atts && rec.atts.length) bubble.appendChild(h('div.tin-dinh', null, ...rec.atts.map(attachment)));
      el.appendChild(bubble);
      if (rec.draft) el.classList.add('tin-nhap-giong'); else buttons(el, rec);
      if (rec.steer) {
        el.classList.add('msg-steer');
        el.appendChild(env.say(doc.createElement('div'), STEER[rec.steer.state] || STEER.sent)).className = 'lai-ghi';
      }
      return el;
    }
    function steerState(rec) {
      const line = rec.el && rec.el.querySelector('.lai-ghi');
      if (line) env.say(line, STEER[rec.steer.state] || STEER.sent);
    }

    // Cards of background jobs, memories and so on: each kind takes its block out.
    function takeCards(text) {
      const cards = [];
      let rest = text;
      const kinds = (env.hosts.cards && env.hosts.cards.kinds) || [];
      kinds.forEach((kind) => {
        try {
          const got = kind.split(rest);
          if (!got) return;
          if (typeof got.text === 'string') rest = got.text;
          if (got.data) cards.push({ kind, data: got.data });
        } catch (e) { env.report('card', e); }
      });
      return { text: blocks.visible(rest).trim(), cards };
    }
    const html = (text, rec) => host('md.render', text, { brain: rec.brain, version: rec.ver || rec.ts || 0 });

    // Body and extras of an answer, into a new element or the one that was being written.
    function fillNaota(el, rec, o) {
      const { text, cards } = takeCards(rec.text);
      el.setAttribute('data-md', rec.text);
      const bubble = el.querySelector('.bubble');
      // The answer buttons sit inside the bubble: out of the way while the words change.
      const was = el._ask;
      if (was) was.nodes.forEach((n) => n.remove());
      Array.from(el.children).forEach((c) => { if (c !== bubble) c.remove(); });
      if (!o.voiceDraws) {
        const body = html(text, rec);
        if (typeof body === 'string') {
          patch(bubble, body, doc);
        } else {
          el.classList.add('tin-plain');
          bubble.textContent = text;
        }
        if (rec.error) {
          const mark = env.icon('triangle-alert', 'ic-warn');
          bubble.insertBefore(mark, bubble.firstChild);
        }
        bubble.hidden = !text && !rec.error && !rec.ask && !rec.flow;
      }
      buttons(el, rec);
      cards.forEach(({ kind, data }) => {
        try { kind.draw(data, el, { brain: rec.brain }); } catch (e) { env.report('card', e); }
      });
      el._ask = null;
      if (rec.ask) {
        const live = Boolean(o.live);
        const face = JSON.stringify([rec.ask, live]);
        if (was && was.face === face && was.nodes.length) {
          was.nodes.forEach((n) => bubble.appendChild(n));
          el._ask = was;
        } else {
          const had = new Set(bubble.childNodes);
          env.put(el, host('asks.draw', rec.ask, { live, el }));
          el._ask = { face, nodes: Array.from(bubble.childNodes).filter((n) => !had.has(n)) };
        }
      }
      if (rec.cost) host('misc.costLine', el, rec.cost);
    }
    function drawNaota(rec, o) {
      const el = base1(rec, `msg-naota${rec.command ? ' tin-lenh' : ''}`);
      el.appendChild(h('div.bubble'));
      if (rec.command) {
        el.setAttribute('data-md', rec.text);
        const body = html(rec.text, rec);
        if (typeof body === 'string') el.firstChild.innerHTML = body; else el.firstChild.textContent = rec.text;
        return el;
      }
      fillNaota(el, rec, o);
      return el;
    }
    function drawPlain(rec) {
      const el = base1(rec, rec.role === 'user' ? 'tin-nguoi2 tin-plain' : 'msg-naota tin-plain');
      const text = blocks.visible(blocks.strip(rec.text));
      el.setAttribute(rec.role === 'user' ? 'data-text' : 'data-md', text);
      el.appendChild(h('div.bubble', null, text));
      return el;
    }
    function drawNote(rec) {
      const el = h('div.msg.tin-ghichu', null, rec.icon ? env.icon(rec.icon, rec.icon === 'triangle-alert' ? 'ic-warn' : '') : null);
      if (rec.stay) el.classList.add('msg-doiduong');
      const words = h('span');
      if (rec.key) env.say(words, rec.key, rec.vars); else words.textContent = rec.text;
      el.appendChild(words);
      return el;
    }

    // Lines, command replies, drafts, errors and unfinished bubbles take no reactions.
    function attach(el, rec) {
      if (rec.role === 'note' || rec.command || rec.draft || rec.error || rec.flow || (rec.goalRound && rec.mid == null)) return;
      host('reactions.attach', el, rec);
    }

    // One bad message must not cost the owner the rest of the chat.
    function draw(rec, o) {
      let el;
      try {
        if (rec.role === 'note') el = drawNote(rec);
        else if (rec.goalRound) el = host('goal.drawRound', rec) || drawUser(rec);
        else if (rec.role === 'user') el = drawUser(rec);
        else el = drawNaota(rec, o || {});
      } catch (e) {
        env.report('draw', e);
        el = drawPlain(rec);
      }
      if (rec.ts && !el.getAttribute('data-ts')) el.setAttribute('data-ts', String(rec.sts || rec.ts / 1000));
      if (o && o.batch) el.classList.add('msg-tinh');
      attach(el, rec);
      if (rec.pinned) el.setAttribute('data-pinned', '1');
      if (rec.voice_metadata) host('voice.metadata', rec.voice_metadata, el);
      return el;
    }
    function drawSteps(state, running, old) {
      const el = host('steps.draw', old || null, state, Boolean(running));
      return el || null;
    }

    // ---- lines around the messages ------------------------------------------
    function activityLine() {
      const text = h('span.act-text');
      const clock = h('span.hd-gio');
      const el = h('div.msg.tin-activity', { role: 'status' },
        h('div.hd-bubble', null, h('span.hd-chams', { 'aria-hidden': 'true' }, h('i'), h('i'), h('i')), text, clock));
      let timer = null;
      return {
        el,
        label(l) {
          const words = h('span');
          if (l.key) env.say(words, l.key, l.vars); else words.textContent = l.text || '';
          text.replaceChildren();
          if (l.icon && env.put(text, env.ic(l.icon, PIC[l.icon]))) text.append(' ');
          text.appendChild(words);
        },
        run(since) {
          const tick = () => {
            const ran = env.now() - since;
            clock.textContent = ran >= env.N.CLOCK ? clockText(ran) : '';
            timer = env.later(tick, 1000 - (ran % 1000));
          };
          tick();
        },
        stop() { env.cancel(timer); },
      };
    }
    function olderBox(onclick) {
      const button = h('button.cu-nut', { type: 'button', say: 'app.older_load', onclick });
      const el = h('div.cu-seed', null, button);
      return { el, busy(on) { button.disabled = on; env.say(button, on ? 'app.older_loading' : 'app.older_load'); } };
    }
    function openNotice(key, onretry) {
      return h('div.msg.tin-ghichu.tin-mo-notice', { role: 'status' }, h('span', { say: key }),
        h('button.cu-nut', { type: 'button', say: 'app.open_retry', onclick: onretry }));
    }
    function brainNote(name, onswitch) {
      const words = env.say(h('span'), 'app.brain_of_chat', { name });
      const el = h('div.nt-brain-note', { role: 'status' }, words);
      if (onswitch) el.appendChild(env.say(h('button.nt-brain-note-btn', { type: 'button', onclick: onswitch }), 'app.brain_switch_to', { name }));
      return el;
    }

    // ---- order of the area ----------------------------------------------------
    function steady(fn) {
      let ran = false;
      const once = () => { if (!ran) { ran = true; fn(); } };
      host('scroll.steady', once);
      once();
    }
    // Put exactly these elements there, moving as few as possible: a node that is
    // moved loses its selection and its images flash.
    function arrange(list) {
      const box = area();
      if (!box) return;
      const want = new Set(list);
      shown.forEach((el) => { if (!want.has(el) && el.parentNode === box) el.remove(); });
      const known = (el) => { let n = el; while (n && !want.has(n)) n = n.nextElementSibling; return n; };
      let next = null;
      for (let i = list.length - 1; i >= 0; i -= 1) {
        const el = list[i];
        const inPlace = el.parentNode === box && known(el.nextElementSibling) === next;
        if (!inPlace) {
          const end = host('scroll.button');
          box.insertBefore(el, next || (end && end.parentNode === box ? end : null));
        }
        next = el;
      }
      shown = list.slice();
      const end = host('scroll.button');
      if (end) {
        if (list.length && box.lastElementChild !== end) box.appendChild(end);
        else if (!list.length && end.parentNode === box) end.remove();
      }
    }
    function clear() {
      const box = area();
      shown = [];
      if (box) box.replaceChildren();
    }

    return {
      area, draw, drawSteps, fillNaota, attach, takeCards, html, steerState, activityLine, olderBox, openNotice, brainNote,
      steady, arrange, clear, patch: (el, body, start) => patch(el, body, doc, start),
    };
  }

  return { createView, clockText, patch, STEER };
});
