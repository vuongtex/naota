/* What a press on a message does. One listener on #chatArea serves every message,
   old, new or loaded later. */
(function (root, make) {
  const node = typeof require === 'function';
  const api = make(node ? require('./chat-base.js') : root.NaotaChatBase, node ? require('./chat-blocks.js') : root.NaotaChatBlocks, node ? require('./chat-records.js') : root.NaotaChatRecords);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaChatActions = api;
})(typeof window !== 'undefined' ? window : globalThis, function (base, blocks, records) {
  'use strict';

  function createActions(cx) {
    const { env, room } = cx;
    const { N, host, win } = env;
    let speaking = null; // {rec, button}

    const isUser = (rec) => rec.role === 'user';
    // Raw words of a message, also while it is still being written.
    function wordsOf(rec) {
      if (isUser(rec)) return rec.text;
      const out = host('md.copyText', rec.text);
      return typeof out === 'string' ? out : blocks.visible(rec.text).trim();
    }
    function recordAt(el) {
      const rec = room.byEl(el);
      if (rec) return rec.flow ? { ...rec, text: el.getAttribute('data-md') || '' } : rec;
      const turn = cx.turns.live.get(room.cur.sid);
      return turn && turn.bubble === el ? { role: 'naota', text: turn.text, el, writing: true } : null;
    }
    const face = (button, on) => {
      const key = on ? 'cact.stop_speak' : 'cact.speak';
      button.innerHTML = env.ic(on ? 'square' : 'volume-2');
      button.classList.toggle('on', on);
      if (env.has('msg.showReading')) { host('msg.showReading', button, on); return; }
      env.say(button, key, null, 'title');
      env.say(button, key, null, 'aria-label');
    };
    const selected = () => { const s = win.getSelection && win.getSelection(); return s && !s.isCollapsed ? String(s).trim() : ''; };

    const acts = {
      quote(rec) {
        const part = host('msg.selectionIn', rec.el);
        let text = part || wordsOf(rec);
        if (!part && isUser(rec)) {
          const got = host('msg.splitQuote', rec.text);
          if (got && typeof got.text === 'string') text = got.text;
        }
        if (!String(text).trim()) return;
        cx.tray.setQuote({ text, role: rec.role, mid: rec.mid });
        cx.box.focus();
      },
      async copy(rec, button) {
        const text = wordsOf(rec);
        let ok = env.has('msg.copy') ? await host('msg.copy', text) : undefined;
        if (ok === undefined) { try { await win.navigator.clipboard.writeText(text); ok = true; } catch (e) { ok = false; } }
        if (!ok) return;
        const old = button.innerHTML;
        if (button.getAttribute('data-done')) return;
        button.setAttribute('data-done', '1');
        button.innerHTML = env.ic('check', { cls: 'hinh-on' });
        button.append(' ');
        env.put(button, env.h('span', { say: 'app.copied' }));
        env.later(() => { button.removeAttribute('data-done'); button.innerHTML = old || '⧉'; }, N.COPIED);
      },
      async pin(rec, button) {
        if (rec.mid == null || button.disabled) return;
        const { sid } = room.cur;
        const want = !rec.pinned;
        mark(rec, want);
        button.disabled = true;
        const r = await env.http(`/sessions/${encodeURIComponent(sid)}/messages/${encodeURIComponent(rec.mid)}/pin`, { json: { pinned: want } });
        button.disabled = false;
        if (r.ok && r.body.ok !== false) {
          room.save();
          signal('nt-pins-saved');
        } else {
          mark(rec, !want);
          if (room.isOpen(sid)) env.tell((r.body && r.body.error) || env.t('cact.pin_failed'));
        }
      },
      speak(rec, button) {
        const again = speaking && speaking.rec.el === rec.el;
        hush();
        if (again) return;
        const mine = { rec, button };
        speaking = mine;
        face(button, true);
        const out = host('voice.speakOne', blocks.visible(rec.text).trim(), () => { if (speaking === mine) hush(true); });
        if (out === false) hush(true);
      },
      rewind,
    };
    function hush(ended) {
      if (!speaking) return;
      const { button } = speaking;
      speaking = null;
      if (!ended) host('voice.stopOne');
      face(button, false);
    }
    // The buttons of this message were made anew while it is being read aloud.
    function redrawn(el) {
      const button = speaking && speaking.rec.el === el && el.querySelector('[data-act="speak"]');
      if (button) { speaking.button = button; face(button, true); }
    }

    function signal(name) {
      const area = cx.view.area();
      if (area) area.dispatchEvent(new win.CustomEvent(name));
    }
    function mark(rec, on) {
      rec.pinned = on;
      if (rec.el) {
        if (on) rec.el.setAttribute('data-pinned', '1'); else rec.el.removeAttribute('data-pinned');
        host('msg.showPinned', rec.el, on);
      }
      signal('nt-pins');
    }

    /* Take back a question: it and everything after it leave the chat. */
    async function rewind(rec) {
      const chat = room.cur;
      const { sid } = chat;
      if (!sid || !isUser(rec)) return;
      if (cx.turns.isRunning(sid)) { env.tell(env.t('cact.rewind_busy')); return; }
      const sure = env.has('misc.confirm') ? await host('misc.confirm', env.t('cact.rewind_confirm')) : win.confirm(env.t('cact.rewind_confirm'));
      if (!sure) return;
      const words = records.said(rec);
      const at = chat.convo.indexOf(rec);
      if (at < 0) return;
      const nth = chat.convo.slice(at + 1).filter((r) => isUser(r) && !r.draft && records.said(r) === words).length;
      const r = await env.http(`/sessions/${encodeURIComponent(sid)}/rewind`, { form: { text: words, nth: String(nth) } });
      if (!r.ok || r.body.ok === false) {
        if (!room.isOpen(sid)) return;
        const b = r.body || {};
        env.tell(b.ly_do === 'dang_chay' ? env.t('cact.rewind_busy') : `${env.t('cact.rewind_fail')} ${b.error || env.t('app.err_net_low')}`);
        return;
      }
      cx.history.dirty(sid);
      const where = chat.convo.indexOf(rec);
      if (where >= 0) chat.convo.splice(where);
      env.emit('naota:sessions-changed', { reason: '' });
      if (room.cur !== chat) return;
      room.paint();
      room.save();
      cx.box.prepend(rec.text);
      cx.box.focus();
    }

    // ---- presses --------------------------------------------------------------------
    async function toSource(quote) {
      const { sid } = room.cur;
      while (room.isOpen(sid) && !host('msg.goToSource', quote)) {
        if (!(await cx.history.older())) return;
      }
    }
    function press(e) {
      const { target } = e;
      if (!target || !target.closest) return false;
      const el = target.closest('.msg');
      const button = target.closest('[data-act]');
      if (button && el) {
        const rec = recordAt(el);
        const act = acts[button.getAttribute('data-act')];
        if (rec && act) act(rec, button);
        return true;
      }
      if (target.closest('.muctieu-vong-dung')) { host('goal.stop', room.cur.sid); return true; }
      const quote = host('msg.quoteAt', target);
      if (quote) {
        if (!selected()) toSource(quote);
        return true;
      }
      return false;
    }
    function click(e) {
      if (press(e)) return;
      const { target } = e;
      const el = target && target.closest && target.closest('.msg');
      if (!el || !env.media(base.TOUCH) || selected() || target.closest('.camxuc-tro, a, button, audio, input, summary')) return;
      if (!room.byEl(el)) return;
      const on = !el.classList.contains('acts-on');
      cx.view.area().querySelectorAll('.msg.acts-on').forEach((x) => x.classList.remove('acts-on'));
      el.classList.toggle('acts-on', on);
    }
    function keydown(e) {
      if ((e.key !== 'Enter' && e.key !== ' ') || e.repeat || !e.target.closest || e.target.closest('button, a, input')) return;
      const quote = host('msg.quoteAt', e.target);
      if (quote) { e.preventDefault(); toSource(quote); }
    }
    function start() {
      const area = cx.view.area();
      env.on(area, 'click', click);
      env.on(area, 'keydown', keydown);
      env.on(area, 'scroll', () => cx.history.scrolled(), { passive: true });
    }

    return { start, mark, hush, redrawn };
  }

  return { createActions };
});
