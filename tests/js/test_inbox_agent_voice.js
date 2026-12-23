// Dictation and calls with the assistant: HT48..HT56. Run: node tests/js/test_inbox_agent_voice.js
'use strict';
const assert = require('assert');
const { press, settle, test, run, failure, MiniEvent } = require('./mini_dom.js');
const { setup, body, clock } = require('./agent_room.js');

const eq = assert.strictEqual;
const same = assert.deepStrictEqual;
const said = (...parts) => ({ role: 'assistant', ts: 20, parts });

function dictation(kept, phone) {
  return { dictation: { isPhone: () => phone, create: (o) => { kept.d = o; kept.did = []; return { start: () => kept.did.push('start'), stop: () => kept.did.push('stop'), cancel: () => kept.did.push('cancel') }; } } };
}

function phone(kept, more) {
  Object.assign(kept, { did: [], hears: false, main: 0 });
  const log = (name) => (v) => { kept.did.push(v === undefined ? name : `${name} ${v}`); };
  return {
    stopMainCall: () => kept.did.push('main off'), wakeLock: { acquire: log('awake'), release: log('sleep') },
    voiceSettings: () => ({ voice: 'v1', rate: 1.2, lang: 'xx', autoLang: true, serverListen: true }),
    voice: {
      create: (o) => {
        kept.o = o;
        return {
          supported: () => kept.no !== true, micDead: () => !!kept.dead, listening: () => kept.hears, speaking: () => false,
          listen: () => { kept.hears = true; kept.did.push('listen'); }, stopListen: () => { kept.hears = false; kept.did.push('deaf'); },
          speak: (text, x) => { kept.did.push(`say ${text}${x.force ? '!' : ''}`); }, stopSpeak: log('hush'),
          setVoice: log('voice'), setRate: log('rate'), setLang: log('lang'), setServerListen: (on, id) => kept.did.push(`server ${on} ${id}`), setMuted: log('muted'),
        };
      },
    },
    ...more,
  };
}
const take = (kept) => kept.did.splice(0);
const bar = (s) => s.$('.trolyc-callbar');

test('fix 2 call bar: the three buttons are words only', async () => {
  const kept = {};
  const s = await setup({}, phone(kept));
  press(s.$('.trolyc-goi'));
  kept.o.onFinal('hoi');
  await settle();
  s.stream(0).end(body({ messages: [said({ type: 'text', text: 'dap' })] }));
  await settle();
  const all = bar(s).querySelectorAll('.goi-nut');
  same(all.map((b) => b.innerHTML), ['ib.ag_call_cut', 'call.mute', 'call.hangup'].map((x) => `<span>${x}</span>`));
  press(s.$('.goi-mute'));
  eq(s.$('.goi-mute').innerHTML, '<span>call.unmute</span>');
  press(s.$('.goi-hangup'));
});

test('HT48 dictation: words join the box, live on a computer, at the end on a phone; errors', async () => {
  const kept = {};
  const s = await setup({}, dictation(kept, false));
  s.type('gia');
  press(s.$('.ag-mic'));
  assert(s.$('.ag-mic.is-rec .square'));
  kept.d.onText('bao', false);
  eq(s.$('.hthu-cin textarea').value, 'gia bao');
  kept.d.onText('bao nhieu', true);
  press(s.$('.ag-mic'));
  kept.d.onState('idle');
  same(kept.did, ['start', 'stop']);
  eq(s.$('.hthu-cin textarea').value, 'gia bao nhieu');
  eq(s.doc.activeElement, s.$('.hthu-cin textarea'));
  for (const [code, words] of [['denied', 'dict.denied'], ['unsupported', 'dict.unsupported'], ['x', 'dict.failed']]) {
    press(s.$('.ag-mic')); kept.d.onError(code);
    eq(s.last(), words);
    assert(!s.$('.ag-mic.is-rec'));
  }
  const p = await setup({}, dictation(kept, true));
  press(p.$('.ag-mic'));
  kept.d.onText('nua', false);
  eq(p.$('.hthu-cin textarea').value, '');
  p.attach(8);
  same(kept.did, ['start', 'stop']);
  kept.d.onText('nua chung', true);
  eq(p.$('.hthu-cin textarea').value, '');
  p.attach(7);
  eq(p.$('.hthu-cin textarea').value, 'nua chung');
  const none = await setup();
  press(none.$('.ag-mic'));
  eq(none.last(), 'dict.unsupported');
});

test('HT49 HT50 HT51 HT53 HT56 a call: order of the press, words sent, answer read, listening again', async () => {
  const kept = {};
  const s = await setup({}, phone(kept));
  s.type('dang go');
  press(s.$('.trolyc-goi'));
  same(take(kept), ['main off', 'voice v1', 'rate 1.2', 'lang auto', 'server true ', 'muted false', 'awake', 'listen']);
  assert(s.$('.trolyc-goi').hidden && !bar(s).hidden);
  eq(bar(s).getAttribute('data-state'), 'listening');
  kept.o.onInterim('gia ca');
  eq(s.$('.trolyc-goi-heard').textContent, 'gia ca');
  kept.o.onFinal('gia ca sao'); await settle();
  assert(s.$('.trolyc-goi-heard').hidden);
  eq(s.stream(0).form.text, 'gia ca sao');
  eq(s.$('.hthu-cin textarea').value, 'dang go');
  eq(bar(s).getAttribute('data-state'), 'working');
  s.replies['/conversations/7/agent-chat/steer'] = { id: 1, mode: 'live' };
  kept.o.onFinal('them nua'); await settle();
  eq(s.sent('/conversations/7/agent-chat/steer')[0].form.text, 'them nua');
  s.stream(0).on({ type: 'steer_read', ids: [1] });
  await s.stream(0).end({ ok: true, session_id: 's5', message: said({ type: 'text', text: 'day' }, { type: 'reply', key: 'k', text: 'chao' }, { type: 'rule', key: 'r', text: 'nho' }) });
  same(take(kept), ['deaf', 'say day!']);
  eq(bar(s).getAttribute('data-state'), 'speaking');
  assert(s.$('.call-cut'));
  kept.o.onSpeakEnd(); kept.o.onSpeakEnd();
  same(take(kept).filter((x) => x !== 'deaf'), ['say ib.ag_call_reply chao!', 'say ib.ag_call_rule nho!']);
  kept.o.onSpeakEnd();
  same(take(kept), ['listen']);
  await clock.go(61000);
  eq(s.$('.goi-clock').textContent, '01:01');
  same(take(kept), ['server true s5']);
  s.ports.refuse = failure('khong mang');
  kept.o.onFinal('alo'); await settle();
  same(take(kept), ['deaf', 'say ib.ag_call_err{err=khong mang}!']);
  eq(s.$('.hthu-cin textarea').value, 'dang go');
  press(s.$('.goi-hangup'));
  same(take(kept), ['deaf', 'hush', 'sleep']);
  assert(bar(s).hidden);
});

test('HT50 HT52 cutting in and muting', async () => {
  const kept = {};
  const s = await setup({}, phone(kept));
  press(s.$('.trolyc-goi'));
  kept.o.onFinal('a'); await settle();
  await s.stream(0).end({ ok: true, message: said({ type: 'text', text: 'dai' }, { type: 'text', text: 'nua' }) });
  take(kept);
  press(s.$('.call-cut'));
  same(take(kept), ['hush', 'listen']);
  kept.o.onInterim('do dang');
  press(s.$('.goi-mute'));
  same(take(kept), ['muted true', 'deaf']);
  eq(bar(s).getAttribute('data-state'), 'muted');
  assert(s.$('.trolyc-goi-heard').hidden);
  eq(s.$('.goi-mute').getAttribute('aria-pressed'), 'true');
  kept.o.onFinal('bo di');
  eq(s.streams.length, 1);
  s.type2('hoi'); await settle();
  await s.stream(1).end({ ok: true, message: said({ type: 'text', text: 'van doc' }) });
  same(take(kept), ['deaf', 'say van doc!']);
  assert(s.$('.call-cut'));
  kept.o.onSpeakEnd();
  same(take(kept), []);
  press(s.$('.goi-mute'));
  same(take(kept), ['muted false', 'listen']);
});

test('HT54 one call, one microphone', async () => {
  const kept = {};
  const d = {};
  const s = await setup({}, { ...phone(kept), ...dictation(d, false) });
  press(s.$('.ag-mic'));
  press(s.$('.trolyc-goi'));
  same(d.did, ['start', 'cancel']);
  press(s.$('.ag-mic'));
  eq(s.last(), 'ib.ag_call_busy_mic');
  take(kept);
  s.chat.endCall();
  same(take(kept), ['deaf', 'hush', 'sleep']);
});

test('HT55 the call ends soon after the panel goes, but not on a short redraw', async () => {
  const kept = {};
  const s = await setup({}, phone(kept));
  const ringing = () => !bar(s).hidden;
  press(s.$('.trolyc-goi'));
  s.chat.detach();
  await clock.go(1500);
  s.reopen(); await settle();
  await clock.go(5000);
  assert(ringing());
  s.el().hidden = true;
  await clock.go(3000);
  assert(!ringing());
  s.el().hidden = false;
  press(s.$('.trolyc-goi'));
  s.attach(8);
  assert(!ringing() && take(kept).includes('sleep'));
  await settle();
  press(s.$('.trolyc-goi'));
  s.doc.defaultView.dispatchEvent(new MiniEvent('pagehide'));
  assert(!ringing());
});

test('HT56 not supported, a dead microphone, and passing trouble', async () => {
  const kept = {};
  const s = await setup({}, phone(kept));
  kept.no = true;
  press(s.$('.trolyc-goi'));
  eq(s.last(), 'ib.ag_call_unsupported');
  assert(bar(s).hidden);
  kept.no = false;
  press(s.$('.trolyc-goi'));
  take(kept);
  kept.hears = false; kept.o.onError('nghen');
  await clock.go(399);
  same(take(kept), []);
  await clock.go(1);
  same(take(kept), ['listen']);
  kept.dead = true; kept.hears = false; kept.o.onError('chet');
  eq(s.last(), 'ib.ag_call_mic');
  assert(bar(s).hidden && take(kept).includes('sleep'));
});

test('common: nothing keeps running once the panel is gone', async () => {
  const before = clock.count();
  const s = await setup({}, phone({}));
  s.chat.detach();
  await clock.go(100);
  eq(clock.count(), before);
  eq(s.el().heard.length, 0);
  assert(body().agent);
});

run();
