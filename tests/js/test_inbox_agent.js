// Side talk with the assistant: HT1..HT42. Run: node tests/js/test_inbox_agent.js
'use strict';
const assert = require('assert');
const { MiniEvent, press, type, key, pick, settle, test, run, defer, failure } = require('./mini_dom.js');
const { setup, AGENT, body, clock } = require('./agent_room.js');
const { filterList } = require('../../dashboard/inbox_agent_view.js');

const eq = assert.strictEqual;
const same = assert.deepStrictEqual;
const reply = (o) => ({ type: 'reply', text: 'Xin loi 2 ngay', key: 'k1', state: '', ...o });
const rule = (o) => ({ type: 'rule', text: 'tang voucher', key: 'r1', state: '', where: 'all', ...o });
const answer = (...parts) => ({ role: 'assistant', ts: 20, parts });

test('HT1 HT2 HT3 header: face, names, count capped at 30, sub line, workspace', async () => {
  const s = await setup();
  s.show('.trolyc-dau > .trolyc-anhdd2.is-face');
  eq(s.$('.trolyc-tt b').textContent, 'Mai');
  eq(s.$('.trolyc-tt small').textContent, 'ib.ag_sub{bot=Hoa}');
  eq(s.$('.trolyc-canh2 span').textContent, 'ib.ag_ctx{n=30}');
  eq(s.$('.trolyc-swap').getAttribute('aria-expanded'), 'false');
  assert(!s.$('.trolyc-ws'));
  const p = await setup({ agent: { ...AGENT, picked: true }, session_id: 's9' }, { face: () => '' });
  eq(p.$('.ag-sub-picked').textContent, 'ib.ag_sub_picked{own=Goc}');
  assert(!p.$('.is-face') && p.$('.trolyc-anhdd2 .star'));
  press(p.$('.trolyc-ws'));
  same(p.did, [['workspace', 'mai', 's9']]);
  const q = await setup({ agent: { ...AGENT, bot_icon: 'bot' } }, { face: () => '' });
  assert(q.$('.trolyc-anhdd2 .sparkles'));
});

test('HT4 opening again asks again; a new chat message moves only the count', async () => {
  const s = await setup();
  const face = s.$('.trolyc-dau .is-face');
  face.mark = 1;
  s.$('.trolyc-dau .info-p').hidden = false;
  s.conv.messages.length = 3;
  s.chat.convChanged();
  eq(s.$('.trolyc-canh2 span').textContent, 'ib.ag_ctx{n=3}');
  eq(s.$('.trolyc-dau .is-face').mark, 1);
  eq(s.$('.trolyc-dau .info-p').hidden, false);
  eq(s.gets('/conversations/7/agent-chat'), 1);
  s.reopen();
  eq(s.$('.trolyc-tt b').textContent, 'Mai');
  await settle();
  eq(s.gets('/conversations/7/agent-chat'), 2);
});

test('HT5 nobody to talk to: reasons, everything locked', async () => {
  const s = await setup({ agent: null, reason: 'no_bot', mode: null });
  eq(s.$('.trolyc-cactin .trolyc-trong').textContent, 'ib.ag_no_bot');
  for (const sel of ['.hthu-cin textarea', '.ag-mic', '.ag-plus', '.trolyc-gui', '.ag-qc']) assert(s.$(sel).disabled, sel);
  assert(s.$('.trolyc-modes').hidden && !s.$('.trolyc-swap') && !s.$('.trolyc-canh2'));
  eq((await setup({ agent: null, reason: 'x' })).$('.trolyc-trong').textContent, 'ib.ag_no_agent{bot=Hoa}');
});

test('HT6 a failed load says why, stays locked, and is asked again', async () => {
  const s = await setup(failure('mat mang'));
  eq(s.$('.trolyc-loi').textContent.trim(), 'ib.ag_err{err=mat mang}');
  assert(s.$('.hthu-cin textarea').disabled);
  s.replies['GET /conversations/7/agent-chat'] = body();
  s.chat.convChanged();
  await settle();
  assert(!s.$('.trolyc-loi') && !s.$('.hthu-cin textarea').disabled);
});

test('HT7 HT8 HT9 HT10 picker: list, search, Enter, Escape, back row, failure', async () => {
  const s = await setup({ agent: { ...AGENT, picked: true } });
  const list = defer();
  s.replies['/agents'] = () => list;
  press(s.$('.trolyc-swap'));
  eq(s.$('.bot-nl-trong').textContent, 'common.loading');
  eq(s.doc.activeElement, s.$('.ag-pick-q'));
  type(s.$('.ag-pick-q'), 'da');
  s.chat.convChanged();
  eq(s.$('.ag-pick-q').value, 'da');
  await list.done({ agents: [{ slug: 'mai', name: 'Mai' }, { slug: 'goc', name: 'Goc', role: 'x' }, { slug: 'dao', name: 'Đào', role: 'Kho' }, { slug: 'ti', name: 'Ti', role: 'da nang' }] });
  assert(s.log.calls.some((c) => c.path === '/agents?prompt=0&brain=B%2F1'));
  same(s.all('.ag-pick-hit').map((b) => b.getAttribute('data-slug')), ['dao', 'ti']);
  type(s.$('.ag-pick-q'), 'zz');
  eq(s.$('.bot-nl-trong').textContent, 'cb2.ag_none_q{q=zz}');
  type(s.$('.ag-pick-q'), '');
  same(s.all('.ag-pick-hit').map((b) => b.getAttribute('data-slug')), ['', 'dao', 'ti']);
  assert(s.$('.trolyc-chon-lui .undo-2'));
  eq(key(s.$('.ag-pick-q'), 'Escape').stopped, true);
  assert(s.$('.trolyc-chon').hidden);
  eq(s.doc.activeElement, s.$('.trolyc-swap'));
  s.replies['/agents'] = { agents: [{ slug: 'dao', name: 'Đào' }] };
  press(s.$('.trolyc-swap')); await settle();
  type(s.$('.ag-pick-q'), 'dao');
  s.replies['/conversations/7/partner'] = body({ agent: { ...AGENT, slug: 'dao', name: 'Đào', picked: true }, mode: { provider: 'p', model: 'm9' }, messages: [{ role: 'user', text: 'cu', ts: 1, files: [] }] });
  key(s.$('.ag-pick-q'), 'Enter'); await settle();
  eq(s.sent('/conversations/7/partner')[0].form.slug, 'dao');
  eq(s.last(), 'ib.ag_pick_done{name=Đào}');
  eq(s.$('.trolyc-tt b').textContent, 'Đào');
  eq(s.$('.trolyc-bub').textContent, 'cu');
  assert(s.$('.trolyc-chon').hidden);
  press(s.$('.trolyc-swap')); await settle();
  s.replies['/conversations/7/partner'] = failure('hong');
  press(s.$('.trolyc-chon-lui')); await settle();
  eq(s.sent('/conversations/7/partner')[1].form.slug, '');
  eq(s.last(), 'ib.ag_pick_fail hong');
  s.type('hoi'); s.send();
  press(s.$('.ag-pick-hit')); await settle();
  eq(s.last(), 'ib.ag_pick_busy');
  eq(s.sent('/conversations/7/partner').length, 2);
});

test('HT9 empty and failed lists; the app filter falls back to ours', async () => {
  const s = await setup();
  s.replies['/agents'] = failure('hong');
  press(s.$('.trolyc-swap')); await settle();
  eq(s.$('.bot-nl-trong').textContent, 'hong');
  press(s.$('.ag-pick-x'));
  s.replies['/agents'] = { agents: [{ slug: 'mai', name: 'Mai' }] };
  press(s.$('.trolyc-swap')); await settle();
  eq(s.$('.bot-nl-trong').textContent, 'ib.ag_pick_none');
  same(filterList([{ name: 'A', desc: 'Đơn' }, { name: 'đon hang', desc: '' }], 'DON').map((x) => x.name), ['đon hang', 'A']);
});

test('HT11 HT12 HT14 messages: files, safe links, parts, unknown part, bare text, empty', async () => {
  eq((await setup()).$('.trolyc-trong').textContent.trim(), 'ib.ag_empty');
  const s = await setup({
    messages: [
      { role: 'user', text: '<b>a</b>', ts: 5, files: [{ name: 'a.png', kind: 'image', url: '/files/a.png' }, { name: 'x', kind: 'image', url: 'javascript:1' }, { name: 'b.pdf', kind: 'file', url: '/b' }] },
      { role: 'assistant', ts: 6, text: 'tran' }, answer({ type: 'lạ', text: '<i>q</i>' }),
    ],
  });
  eq(s.$('.trolyc-m.me .trolyc-bub').textContent, '<b>a</b>');
  const a = s.$('.trolyc-mimg');
  same([a.getAttribute('href'), a.getAttribute('target'), a.getAttribute('rel'), a.firstChild.getAttribute('loading')], ['/files/a.png', '_blank', 'noopener', 'lazy']);
  eq(s.all('.trolyc-mfile').length, 2);
  same(s.all('.ag-text').map((x) => x.textContent), ['tran', '<i>q</i>']);
  assert(s.$('.trolyc-m.ag .trolyc-ai .is-face.sm'));
});

test('HT13 HT27 HT31 a turn: bubble at once, stages, seconds move without a rebuild', async () => {
  const s = await setup();
  s.type(' chao '); s.send();
  eq(s.$('.trolyc-m.me .trolyc-bub').textContent, 'chao');
  eq(s.$('.hthu-cin textarea').value, '');
  same(s.stream(0).form, { text: 'chao', stream: '1' });
  const dots = s.$('.trolyc-chams');
  eq(s.$('.ag-stage').textContent, 'ib.aiw_read');
  await clock.go(3000);
  eq(s.$('.ag-work small').textContent, 'ib.aiw_secs{n=3}');
  for (const [stage, words] of [['think', 'think'], ['tool', 'tool'], ['write', 'write'], ['gi do', 'read']]) {
    s.stream(0).on({ type: 'stage', stage });
    eq(s.$('.ag-stage').textContent, 'ib.aiw_' + words);
  }
  eq(s.$('.trolyc-chams'), dots);
  await s.stream(0).end({ ok: true, message: answer({ type: 'text', text: 'da' }), session_id: 's1' });
  assert(!s.$('.ag-work') && s.$('.trolyc-ws'));
  eq(s.$('.ag-text').textContent, 'da');
  s.type('  '); s.send();
  eq(s.streams.length, 1);
});

test('HT15 HT29 refused: reason, words and files back in the box, unless something new was typed', async () => {
  const s = await setup();
  s.ports.refuse = failure('khong co mang');
  s.type('giam 5%'); s.send(); await settle();
  eq(s.$('.trolyc-loi').textContent.trim(), 'ib.ag_err{err=khong co mang}');
  eq(s.$('.hthu-cin textarea').value, 'giam 5%');
  assert(!s.$('.trolyc-m.me'));
  s.send();
  assert(!s.$('.trolyc-loi'));
  s.type('chu moi');
  await s.stream(0).end({ ok: false, error: '' }, 413);
  eq(s.$('.trolyc-loi').textContent.trim(), 'ib.ag_err{err=cb.loi_ma{ma=413}}');
  eq(s.$('.hthu-cin textarea').value, 'chu moi');
  eq(s.$('.trolyc-m.me .trolyc-bub').textContent, 'giam 5%');
  s.send();
  s.stream(1).on({ type: 'stage', stage: 'think' });
  await s.stream(1).end({ ok: false, error: 'mo hinh hong' }, 500);
  eq(s.$('.hthu-cin textarea').value, '');
  eq(s.all('.trolyc-m.me').length, 2);
});

test('HT15 HT28 HT29 a broken line asks the server; the running turn shows, its answer comes by itself', async () => {
  const s = await setup();
  s.type('hoi'); s.send();
  s.stream(0).on({ type: 'stage', stage: 'think' });
  const mine = { role: 'user', text: 'hoi', ts: 1, files: [] };
  s.replies['GET /conversations/7/agent-chat'] = body({ messages: [mine], busy: true });
  await s.stream(0).end({}, 0, true);
  eq(s.$('.trolyc-loi').textContent.trim(), 'ib.ag_err{err=ib.aiw_lost}');
  assert(s.$('.ag-work'));
  eq(s.all('.trolyc-m.me').length, 1);
  s.replies['GET /conversations/7/agent-chat'] = body({ messages: [mine, answer({ type: 'text', text: 'xong' })] });
  await clock.go(2000);
  assert(!s.$('.ag-work'));
  eq(s.$('.ag-text').textContent, 'xong');
  s.type('mat hut'); s.send();
  await s.stream(1).end({}, 0, true);
  eq(s.$('.hthu-cin textarea').value, 'mat hut');
});

test('HT28 HT35 a talk goes on behind another customer; stop also works on a turn from another tab', async () => {
  const s = await setup();
  s.type('dai'); s.send();
  s.replies['GET /conversations/8/agent-chat'] = body({ busy: true, messages: [] });
  s.attach(8); await settle();
  assert(s.$('.ag-work') && !s.$('.trolyc-m.me'));
  assert(s.chat.isShowing(8) && !s.chat.isShowing(7));
  const asked = s.gets('/conversations/8/agent-chat');
  s.el().hidden = true;
  await clock.go(6000);
  eq(s.gets('/conversations/8/agent-chat'), asked);
  s.el().hidden = false;
  await clock.go(2000);
  eq(s.gets('/conversations/8/agent-chat'), asked + 1);
  s.replies['/conversations/8/agent-chat/stop'] = { stopped: true };
  s.replies['GET /conversations/8/agent-chat'] = body();
  press(s.$('.trolyc-gui')); await settle();
  assert(s.$('.trolyc-stopped') && !s.$('.trolyc-loi') && !s.$('.ag-work'));
  await s.stream(0).end({ ok: true, message: answer({ type: 'text', text: 'da xong' }) });
  assert(!s.$('.ag-text'));
  s.attach(7);
  eq(s.$('.ag-text').textContent, 'da xong');
});

test('HT16 follows the end, unless the owner scrolled up or edits a card', async () => {
  const s = await setup({ messages: [answer(reply())] });
  const l = s.$('.trolyc-cactin');
  Object.assign(l, { scrollHeight: 1000, clientHeight: 200 });
  const scroll = (top) => { l.scrollTop = top; l.dispatchEvent(new MiniEvent('scroll', { bubbles: false })); };
  s.chat.convChanged();
  eq(l.scrollTop, 1000);
  scroll(800);
  l.clientHeight = 100; l.dispatchEvent(new MiniEvent('scroll', { bubbles: false }));
  l.scrollHeight = 1100; s.chat.convChanged();
  eq(l.scrollTop, 1100);
  scroll(300); s.chat.convChanged();
  eq(l.scrollTop, 300);
  scroll(1000);
  s.$('.trolyc-sua').focus(); l.scrollHeight = 1300; s.chat.convChanged();
  eq(l.scrollTop, 1000);
});

test('HT17 card words, caret and the rule choice survive an answer, another chat, a reload', async () => {
  const s = await setup({ messages: [answer(reply(), rule())] });
  const card = s.$('.trolyc-sua');
  type(card, 'Xin loi 1 ngay');
  card.setSelectionRange(3, 6);
  pick(s.$('input[value="one"]'));
  s.type2('hoi them');
  await s.stream(0).end({ ok: true, message: answer({ type: 'text', text: 'them' }) });
  eq(s.$('.trolyc-sua'), card);
  same([card.value, card.selectionStart, card.selectionEnd], ['Xin loi 1 ngay', 3, 6]);
  s.attach(8); await settle(); s.attach(7); await settle();
  eq(s.$('.trolyc-sua').value, 'Xin loi 1 ngay');
  eq(s.$('input[value="one"]').checked, true);
  s.replies['/conversations/7/agent-chat/rule'] = { key: 'r1', state: 'saved', where: 'one' };
  press(s.$('.trolyc-luu')); await settle();
  same(s.sent('/conversations/7/agent-chat/rule')[0].form, { text: 'tang voucher', action: 'save', where: 'one' });
  same(s.did, [['profile', 7]]);
});

test('HT18 HT19 HT20 HT21 send a card: the edited words, once, every twin follows, words by case', async () => {
  const s = await setup({ messages: [answer(reply()), answer({ type: 'text', text: 'x' }, reply()), answer(reply({ key: '', text: 'khong khoa' }))] });
  const wait = defer();
  s.replies['/conversations/7/agent-chat/send'] = () => wait;
  type(s.$('.trolyc-sua'), 'Ban moi');
  press(s.$('.ag-copy')); await settle();
  eq(s.log.copied, 'Ban moi');
  eq(s.last(), 'ib.ag_copied');
  press(s.$('.trolyc-sendc')); press(s.$('.trolyc-sendc'));
  assert(s.$('.trolyc-sua').disabled && s.all('.trolyc-sendc').every((b) => b.disabled));
  eq(s.$('.trolyc-sendc').textContent.trim(), 'ib.ag_sending');
  await wait.done({ key: 'k1', sent_text: 'Ban moi', sent_at: 77, bot_on_duty: true });
  eq(s.sent('/conversations/7/agent-chat/send').length, 1);
  eq(s.all('.trolyc-dap.sent').length, 2);
  eq(s.$('.trolyc-dap.sent .trolyc-q').textContent, 'Ban moi');
  eq(s.$('.trolyc-sent').textContent.trim(), 'ib.ag_sent · T77');
  assert(s.$('.trolyc-sendc').disabled);
  const said = s.log.toasts.slice(-1)[0];
  same([said.text, said.undoLabel], ['ib.ag_sent_on_duty', 'ib.ag_pause_bot']);
  said.undo(); await settle();
  same(s.sent('/conversations/7/mode')[0].form, { mode: 'human' });
  eq(s.last(), 'ib.ag_bot_paused');
  for (const [r, words, open] of [[{ tiep_quan: true }, 'ib.ag_sent_took'], [{}, 'ib.ag_sent'], [{ bot_on_duty: true }, 'ib.ag_sent_pub', true]]) {
    const x = await setup({ messages: [answer(reply())] }, open ? { isPublic: () => true } : {});
    if (open) eq(x.$('.trolyc-sendc').textContent.trim(), 'ib.ag_send_pub');
    x.replies['/conversations/7/agent-chat/send'] = r;
    press(x.$('.trolyc-sendc')); await settle();
    eq(x.last(), words);
  }
});

test('HT19 HT22 an empty card cannot go; a refusal reads the truth again and keeps the words', async () => {
  const s = await setup({ messages: [answer(reply())] });
  type(s.$('.trolyc-sua'), '  ');
  assert(s.$('.trolyc-sendc').disabled);
  type(s.$('.trolyc-sua'), 'sua roi');
  assert(!s.$('.trolyc-sendc').disabled);
  s.replies['/conversations/7/agent-chat/send'] = failure('kenh hong');
  press(s.$('.trolyc-sendc')); await settle();
  eq(s.last(), 'ib.ag_err{err=kenh hong}');
  eq(s.$('.trolyc-sua').value, 'sua roi');
  s.replies['GET /conversations/7/agent-chat'] = body({ messages: [answer(reply({ state: 'sent', sent_text: 'noi khac', sent_at: 9 }))] });
  press(s.$('.trolyc-sendc')); await settle();
  eq(s.$('.trolyc-dap.sent .trolyc-q').textContent, 'noi khac');
});

test('HT23 HT24 HT25 rule card: save, drop, undo, refusal', async () => {
  const s = await setup({ messages: [answer(rule())] });
  const path = '/conversations/7/agent-chat/rule';
  eq(s.$('input[value="all"]').checked, true);
  s.replies[path] = failure('qua dai');
  press(s.$('.trolyc-luu')); await settle();
  eq(s.last(), 'ib.ag_err{err=qua dai}');
  assert(s.$('.trolyc-luu'));
  s.replies[path] = (c) => ({ key: 'r1', state: { save: 'saved', drop: 'dropped', undo: '' }[c.form.action], where: c.form.where });
  press(s.$('.trolyc-luu')); await settle();
  eq(s.$('.trolyc-daluu').textContent.trim(), 'ib.ag_saved_all{name=Mai} ib.ag_undo');
  eq(s.last(), 'ib.ag_saved_all{name=Mai}');
  eq(s.did.length, 0);
  press(s.$('.ag-undo')); await settle();
  same(s.did, [['profile', 7]]);
  press(s.$('.ag-drop')); await settle();
  eq(s.$('.trolyc-daluu.off').textContent.trim(), 'ib.ag_dropped ib.ag_undo');
});

test('HT26 quick questions', async () => {
  const s = await setup();
  press(s.$('.ag-qc[data-q="4"]'));
  eq(s.$('.hthu-cin textarea').value, 'ib.ag_q4_fill');
  eq(s.doc.activeElement.selectionStart, 'ib.ag_q4_fill'.length);
  press(s.$('.ag-qc[data-q="2"]'));
  eq(s.stream(0).form.text, 'ib.ag_q2_t');
  assert(s.all('.ag-qc').every((b) => b.disabled));
});

run();
