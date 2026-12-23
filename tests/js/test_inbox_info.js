// Info face of the inbox panel: TT1..TT45. Run: node tests/js/test_inbox_info.js
'use strict';
const assert = require('assert');
const { createDocument, MiniEvent, press, type, key, pick, settle, test, run, basePorts, defer, failure } = require('./mini_dom.js');
const kit = require('../../dashboard/inbox_kit.js');
const { createInfoPanel, contactOf } = require('../../dashboard/inbox_info.js');
const { COLORS } = require('../../dashboard/inbox_tags.js');

const eq = assert.strictEqual;
const TAGS = [{ id: 1, name: 'VIP', color: 'red', count: 4 }, { id: 2, name: '<b>x</b>', color: 'neon', count: 0 }, { id: 3, name: 'Moi', color: 'blue', count: 1 }];
const conversation = (o) => ({
  id: 7, title: 'Lan', channel: 'zalo', channel_account_id: 'acc-k', chat_type: 'user', contact: '0901', email: '', note: 'n0',
  tags: [{ id: 1, name: 'VIP', color: 'red' }], bot_id: 5, bot_name: 'Hoa', ai_allowed: true, mode: 'ai', yield_min: null, metadata: {}, ...o,
});
const SHEET = (o) => ({
  status: 'draft', made_at: 100, auto: true,
  fields: { name: { value: 'Lan', from_contact: true }, phone: { value: '0901' }, address: { value: '12 Le Loi', quote: 'giao 12 Le Loi', who: 'customer' }, note: {} },
  items: [{ name: 'Ao M', qty: 2, quote: 'lay 2 ao M', who: 'customer' }], ...o,
});
const withSheet = (o) => conversation({ metadata: { order_draft: SHEET(o) } });

function setup(first, extra) {
  const doc = createDocument();
  const frame = doc.createElement('div');
  frame.innerHTML = '<div class="head">head</div>';
  doc.body.appendChild(frame);
  const chat = doc.createElement('div');
  chat.innerHTML = '<div class="hthu-htags"><button class="hthu-htag-them2">+</button></div><div class="hthoai-compose"><p>box</p></div>';
  doc.body.appendChild(chat);
  const state = { tags: TAGS.map((x) => ({ ...x })), tagEvents: [], reloads: [], done: [], events: [] };
  const base = basePorts({
    reload: async (id) => { state.reloads.push(id); return state.reloadOk !== false; },
    customerHtml: () => '<i class="face"></i>', channelLogo: () => '<i class="logo"></i>', channelName: () => 'Zalo', accountName: () => 'Shop A',
    isPublic: (c) => c.public, chatFrame: () => chat, tags: () => state.tags,
    tagHtml: (g) => `<span class="hthoai-nhan">${kit.esc(g.name)}</span>`,
    tagsHtml: (list, max) => list.slice(0, max).map((g) => `<span class="hthoai-nhan">${kit.esc(g.name)}</span>`).join('')
      + (list.length > max ? `<span class="hthoai-nhan-them">+${list.length - max}</span>` : ''),
    onTags: (id, list) => state.tagEvents.push([id, list]), onTagList: (list) => { state.tags = list; },
    accounts: () => [{ id: 'A1', account_key: 'acc-k' }], openBotTab: async () => { state.events.push('tab'); },
    changeWho: async (c, v) => { state.done.push(['who', v]); if (state.whoFails) throw failure('khong duoc'); },
    renameBox: (c) => state.done.push(['rename', c.id]),
    actionRowsHtml: () => '<button class="hthoai-xoa-it" role="menuitem" tabindex="-1" data-act="block">Chan</button>',
    doAction: async (c, act) => state.done.push([act, c.id]),
    ...extra,
  });
  const panel = createInfoPanel(base.ports);
  doc.addEventListener('naota:chatbot-new', (e) => state.events.push(e.detail));
  doc.addEventListener('naota:chatbot-open', (e) => state.events.push(e.detail));
  panel.attach(frame, conversation(first));
  const $ = (s) => frame.querySelector(s);
  return { ...base, doc, frame, chat, state, panel, $, all: (s) => frame.querySelectorAll(s), last: () => (base.log.toasts.slice(-1)[0] || {}).text };
}

test('TT1 a redraw keeps typed words, caret, an open hint and an open select', async () => {
  const s = setup({ metadata: { order_draft: SHEET() } });
  const note = s.$('.ib-notebox');
  type(note, 'dang go do');
  note.setSelectionRange(2, 5);
  const sel = s.$('#ibSet_who');
  s.$('.ib-od .info-p').hidden = false;
  s.panel.update({ ...withSheet(), title: 'Lan 2' });
  eq(s.$('.ib-notebox'), note);
  eq(note.value, 'dang go do');
  assert.deepStrictEqual([note.selectionStart, note.selectionEnd], [2, 5]);
  eq(s.doc.activeElement, note);
  eq(s.$('#ibSet_who'), sel);
  eq(s.$('.ib-od .info-p').hidden, false);
  eq(s.$('.hthu-kh b').textContent, 'Lan 2');
  eq(s.frame.firstElementChild.textContent, 'head');
});

test('TT2 leaving saves the note for the old conversation; a failed save is kept for the way back', async () => {
  const s = setup();
  s.replies['/conversations/7/note'] = failure('mat mang');
  type(s.$('.ib-notebox'), 'cho Lan');
  s.panel.openTags();
  s.panel.update(conversation({ id: 8, note: 'cua 8' }));
  await settle();
  eq(s.$('.ib-notebox').value, 'cua 8');
  assert(!s.$('.hthoai-tagpop'));
  eq(s.sent('/conversations/7/note').length, 1);
  eq(s.sent('/conversations/8/note').length, 0);
  s.panel.update(conversation());
  eq(s.$('.ib-notebox').value, 'cho Lan');
  press(s.$('.hthu-ct[data-f="phone"] .hthu-ct-sua'));
  type(s.$('.hthu-ct-vao'), '0999');
  s.panel.update(conversation({ id: 8 }));
  assert(!s.$('.hthu-ct-vao'));
  eq(s.sent('/conversations/7/contact').length + s.sent('/conversations/8/contact').length, 0);
});

test('TT3 TT6 a saved phone shows what the server returned; Enter plus blur is one request', async () => {
  const s = setup();
  const wait = defer();
  s.replies['/conversations/7/contact'] = () => wait;
  press(s.$('.hthu-ct[data-f="phone"] .hthu-ct-sua'));
  const box = s.$('.hthu-ct-vao');
  eq(s.doc.activeElement, box);
  eq(box.selectionStart, 4);
  eq(box.getAttribute('maxlength'), '120');
  eq(box.getAttribute('type'), 'tel');
  type(box, ' 0902 ');
  eq(key(box, 'Enter', { isComposing: true }).defaultPrevented, false);
  key(box, 'Enter'); key(box, 'Enter'); box.blur();
  assert(s.$('.hthu-ct-on').disabled && s.$('.hthu-ct-on .ic-spin'));
  await wait.done({ conversation: conversation({ contact: '+84902' }) });
  eq(s.sent('/conversations/7/contact').length, 1);
  assert.deepStrictEqual(s.log.calls[0].form, { field: 'phone', value: '0902' });
  eq(s.$('.hthu-ct[data-f="phone"] .hthu-ct-v').textContent, '+84902');
  eq(s.last(), 'ib.t_phone');
  assert(s.doc.activeElement.classList.contains('hthu-ct-sua'));
});

test('TT4 customer row, name order and rename', () => {
  const s = setup({ title: '', customer_name: '<i>A</i>' });
  eq(s.$('.hthu-kh b').textContent, '<i>A</i>');
  eq(s.$('.hthu-kh small').textContent.trim(), 'Shop A');
  press(s.$('.hthu-rename'));
  assert.deepStrictEqual(s.state.done, [['rename', 7]]);
  eq(setup({ title: '', external_chat_id: 'x9' }).$('.hthu-kh b').textContent, 'x9');
});

test('TT5 TT8 TT9 phone and email lines; groups show only what exists', () => {
  const s = setup();
  eq(s.$('.hthu-ct[data-f="email"] .hthu-nhat').textContent, 'ib.i_no_email');
  eq(s.$('.hthu-ct[data-f="email"] .hthu-at').textContent, '@');
  eq(s.$('.hthu-ct[data-f="email"]').nextElementSibling, s.$('.hthoai-tagrow'));
  eq(setup({ chat_type: 'group' }).all('.hthu-ct').length, 1);
  assert.deepStrictEqual(contactOf({ contact: 'a@b.vn' }), { phone: '', email: 'a@b.vn' });
  assert.deepStrictEqual(contactOf({ contact: 'a@b.vn', email: 'c@d.vn' }), { phone: '', email: 'c@d.vn' });
  assert.deepStrictEqual(contactOf({ contact: null }), { phone: '', email: '' });
});

test('TT6 Escape drops, an unchanged value sends nothing, the tick saves once, empty clears', async () => {
  const s = setup();
  const open = () => { press(s.$('.hthu-ct[data-f="phone"] .hthu-ct-sua')); return s.$('.hthu-ct-vao'); };
  type(open(), 'zzz');
  key(s.$('.hthu-ct-vao'), 'Escape');
  assert(!s.$('.hthu-ct-vao'));
  type(open(), ' 0901 ');
  s.$('.hthu-ct-vao').blur();
  assert(!s.$('.hthu-ct-vao'));
  eq(s.log.calls.length, 0);
  type(open(), '');
  s.replies['/conversations/7/contact'] = { conversation: conversation({ contact: '' }) };
  press(s.$('.hthu-ct-on'));
  await settle();
  assert.deepStrictEqual(s.sent('/conversations/7/contact').map((c) => c.form.value), ['']);
});

test('TT7 a refused phone keeps the box, the words and the caret there', async () => {
  const s = setup();
  s.replies['/conversations/7/contact'] = failure('Khong phai so');
  press(s.$('.hthu-ct[data-f="phone"] .hthu-ct-sua'));
  type(s.$('.hthu-ct-vao'), 'abc');
  s.$('.hthu-ct-vao').blur();
  await settle();
  eq(s.$('.hthu-ct-vao').value, 'abc');
  eq(s.doc.activeElement, s.$('.hthu-ct-vao'));
  eq(s.last(), 'Khong phai so');
});

test('TT10 profile, private note, group note', () => {
  const p = setup({ profile_chat: true, profile_at: 50 });
  const box = p.$('.ib-prof .ib-notebox');
  eq(box.getAttribute('rows'), '8');
  eq(box.getAttribute('maxlength'), '4000');
  eq(box.getAttribute('data-profile'), '1');
  eq(p.$('.hthu-prof-at').textContent, 'ib.i_profile_at{time=T50}');
  const g = setup({ profile_chat: true, chat_type: 'group' });
  assert(!g.$('.ib-prof'));
  eq(g.$('.ib-notebox').getAttribute('placeholder'), 'ib.i_note_group_ph');
  const c = setup({ profile_chat: true, public: true });
  eq(c.$('.ib-notebox').getAttribute('placeholder'), 'ib.i_note_ph');
  eq(c.$('.hthoai-tagrow').nextElementSibling, c.$('.ib-notebox'));
});

test('TT11 TT12 the note saves on leaving, keeps newer words, never loses to the machine', async () => {
  const s = setup({ profile_chat: true });
  const box = s.$('.ib-notebox');
  const wait = defer();
  s.replies['/conversations/7/note'] = (c) => (c.form.note === 'mot' ? wait : { conversation: conversation({ profile_chat: true, note: c.form.note }) });
  box.focus(); box.blur();
  eq(s.log.calls.length, 0);
  type(box, 'mot');
  s.panel.update(conversation({ profile_chat: true, note: 'may viet lai' }));
  eq(box.value, 'mot');
  box.blur();
  type(box, 'mot hai');
  box.blur();
  await wait.done({ conversation: conversation({ profile_chat: true, note: 'mot' }) });
  assert.deepStrictEqual(s.log.calls.map((c) => c.form.note), ['mot', 'mot hai']);
  eq(box.value, 'mot hai');
  eq(s.last(), 'ib.t_profile');
  s.replies['/conversations/7/note'] = failure('mat mang');
  type(box, 'ba'); box.blur(); await settle();
  eq(s.last(), 'ht.act_fail{err=mat mang}');
  eq(box.value, 'ba');
  box.focus(); box.blur(); await settle();
  eq(s.log.calls.length, 4);
});

test('TT13 private rules: shown when worded, removed one by one, then read again', async () => {
  assert(!setup({ metadata: { taught_rules: ['', '  '] } }).$('.ib-rules'));
  const s = setup({ metadata: { taught_rules: ['giam 5%', { text: 'goi truoc' }] } });
  eq(s.all('.hthu-rule-ds li').length, 2);
  const b = s.all('.hthu-rule-x')[1];
  press(b); press(b);
  assert(b.disabled);
  await settle();
  assert.deepStrictEqual(s.log.calls.map((c) => c.form), [{ text: 'goi truoc', action: 'undo' }]);
  eq(s.last(), 'ib.t_rule_rm');
  assert.deepStrictEqual(s.state.reloads, [7]);
});

test('TT14 no bot: create one for this account', async () => {
  const s = setup({ bot_id: null });
  assert(!s.$('#ibSet_who'));
  press(s.$('.ib-make-bot'));
  await settle();
  assert.deepStrictEqual(s.state.events, ['tab', { account_id: 'A1' }]);
  await s.panel.makeBot({ channel_account_id: 'none' });
  assert.deepStrictEqual(s.state.events[3], { account_id: '' });
});

test('TT15 TT19 who answers: order, current value, a failure goes to the notice line', async () => {
  const s = setup({ mode: 'la' });
  assert.deepStrictEqual(s.$('#ibSet_who').options.map((o) => o.value), ['off', 'ai', 'draft', 'human']);
  eq(s.$('#ibSet_who').value, 'ai');
  eq(setup({ ai_allowed: false, mode: 'human' }).$('#ibSet_who').value, 'off');
  s.state.whoFails = true;
  pick(s.$('#ibSet_who'), 'human');
  eq(s.$('#ibSet_who').disabled, true);
  await settle();
  eq(s.$('#ibSet_who').value, 'ai');
  eq(s.chat.querySelector('.hthu-ghi.err span').textContent, 'ht.act_fail{err=khong duoc}');
});

test('TT16 TT18 when the assistant speaks in a group; undo once', async () => {
  assert(!setup().$('#ibSet_when'));
  assert(!setup({ chat_type: 'group', ai_allowed: false }).$('#ibSet_when'));
  const s = setup({ chat_type: 'group', reply_when_bot: 'mention', reply_when_own: 'auto' });
  const sel = s.$('#ibSet_when');
  assert.deepStrictEqual(sel.options.map((o) => o.value), ['', 'mention', 'auto', 'always']);
  eq(sel.options[0].textContent, 'ib.i_when_bot{mode=ib.i_when_mention}');
  eq(sel.value, 'auto');
  pick(sel, '');
  await settle();
  eq(s.last(), 'ib.t_when_follow');
  s.log.toasts[0].undo();
  await settle();
  assert.deepStrictEqual(s.sent('/conversations/7/reply-when').map((c) => c.form.value), ['', 'auto']);
  eq(s.last(), 'ib.t_when_group');
  eq(s.log.toasts[1].undo, undefined);
  eq(sel.value, 'auto');
});

test('TT17 waiting time: the usual values, plus an odd one that is set', async () => {
  const s = setup({ yield_min: 45 });
  const sel = s.$('#ibSet_yield');
  assert.deepStrictEqual(sel.options.map((o) => o.value), ['', '0', '5', '10', '30', '60', '45']);
  eq(sel.value, '45');
  eq(setup({ yield_min: 0 }).$('#ibSet_yield').value, '0');
  pick(sel, '0');
  await settle();
  assert.deepStrictEqual(s.sent('/chatbots/5/update')[0].form, { nhuong_tay_phut: '0' });
  eq(s.last(), 'ib.t_yield');
  s.replies['/chatbots/5/update'] = failure('hong');
  pick(sel, '30');
  await settle();
  eq(sel.value, '0');
  assert(s.chat.querySelector('.hthu-ghi.err'));
});

test('TT20 TT21 TT22 open the bot, channel line, last rows as plain buttons', async () => {
  const s = setup();
  press(s.$('.ib-open-bot'));
  await settle();
  assert.deepStrictEqual(s.state.events, ['tab', { bot_id: 5 }]);
  eq(setup({ bot_name: '' }).$('.ib-open-bot').textContent.trim(), 'ib.i_open_bot{bot=ht.bot}');
  eq(s.all('.hthu-dong').slice(-1)[0].textContent.trim(), 'Zalo · Shop A');
  const b = s.$('.hthu-lam .hthoai-xoa-it');
  assert(!b.hasAttribute('role') && !b.hasAttribute('tabindex'));
  press(b); press(b);
  assert.deepStrictEqual(s.state.done, [['block', 7]]);
  assert(!setup({}, { actionRowsHtml: () => '' }).$('.hthu-lam'));
});

test('TT23 TT24 TT26 tag row and box: order, colours, unknown colour, strange names', () => {
  const s = setup({ tags: [{ id: 2, name: '<b>x</b>', color: 'neon"><i>' }] });
  const chip = s.$('.hthoai-nhan-bat2');
  eq(chip.getAttribute('data-c'), 'gray');
  eq(chip.querySelector('.hthoai-nhan-ten').textContent, '<b>x</b>');
  const b = s.$('.hthoai-nhan-them2');
  press(b);
  eq(b.getAttribute('aria-expanded'), 'true');
  eq(b.nextElementSibling, s.$('.hthoai-tagpop'));
  assert.deepStrictEqual(s.all('.hthoai-nhan-chon').map((x) => x.getAttribute('aria-pressed')), ['false', 'true', 'false']);
  assert.deepStrictEqual(COLORS, ['gray', 'red', 'orange', 'yellow', 'green', 'teal', 'blue', 'purple', 'pink']);
  eq(s.all('.hthoai-tagpop-moi .hthoai-cong').length, 9);
  eq(s.$('.hthoai-tagpop-moi .hthoai-cong.on').getAttribute('data-c'), 'green');
  eq(s.$('.ht-tagpop-nname').getAttribute('maxlength'), '40');
  press(b);
  assert(!s.$('.hthoai-tagpop'));
});

test('TT27 TT33 TT34 a tick works at once, one request per press, and the chat header follows', async () => {
  const s = setup();
  s.panel.openTags();
  const wait = defer();
  s.replies['/conversations/7/tags'] = (c) => (c.form.tag_id === '3' ? wait : { tags: [...TAGS, { id: 4, name: 'D' }] });
  const b = s.all('.hthoai-nhan-chon')[2];
  press(b); press(b);
  press(s.all('.hthoai-nhan-chon')[1]);
  await settle();
  eq(s.sent('/conversations/7/tags').length, 1);
  await wait.done({ tags: [TAGS[0], TAGS[2]] });
  assert.deepStrictEqual(s.sent('/conversations/7/tags').map((c) => [c.form.tag_id, c.form.on]), [['3', '1'], ['2', '1']]);
  eq(s.state.tags[2].count, 2);
  eq(s.state.tagEvents.length, 2);
  assert(s.$('.hthoai-tagpop'));
  const head = s.chat.querySelector('.hthu-htags');
  eq(head.querySelectorAll('.hthoai-nhan').length, 3);
  eq(head.querySelector('.hthoai-nhan-them').textContent, '+1');
  assert(head.children.slice(-1)[0].classList.contains('hthu-htag-them2'));
});

test('TT28 TT29 create attaches at once; empty name, server refusal, failed attach', async () => {
  const s = setup();
  s.panel.openTags({ focusNew: true });
  const box = s.$('.ht-tagpop-nname');
  eq(s.doc.activeElement, box);
  key(box, 'Enter');
  eq(s.$('.hthoai-tagpop-loi span').textContent, 'ht.tag_need_name');
  eq(s.log.calls.length, 0);
  s.replies['/conversations/tags'] = failure('Trung ten');
  type(box, 'Si');
  press(s.$('.hthoai-tagpop-moi .hthoai-cong[data-c="pink"]'));
  key(box, 'Enter');
  await settle();
  eq(s.$('.hthoai-tagpop-loi span').textContent, 'Trung ten');
  eq(box.value, 'Si');
  const fresh = { id: 9, name: 'Si', color: 'pink', count: 0 };
  s.replies['/conversations/tags'] = { tag: fresh, tags: [...TAGS, fresh] };
  s.replies['/conversations/7/tags'] = failure('gan hong');
  key(box, 'Enter'); key(box, 'Enter');
  await settle();
  eq(s.sent('/conversations/tags').length, 2);
  assert.deepStrictEqual(s.sent('/conversations/tags')[1].form, { name: 'Si', color: 'pink' });
  eq(s.$('.hthoai-tagpop-loi span').textContent, 'gan hong');
  eq(s.all('.hthoai-tagpop-hang').length, 4);
  eq(box.value, '');
  eq(s.doc.activeElement, box);
});

test('TT25 TT30 TT33 edit and delete a tag; the open conversation follows', async () => {
  const s = setup();
  s.panel.openTags();
  press(s.$('.hthoai-nhan-sua[data-id="1"]'));
  const box = s.$('.ht-tagpop-ename');
  eq(s.doc.activeElement, box);
  type(box, 'Quen');
  s.replies['POST /conversations/tags/1'] = { tags: [{ id: 1, name: 'Quen', color: 'red', count: 4 }, TAGS[1]] };
  key(box, 'Enter');
  await settle();
  eq(s.$('.hthoai-nhan-bat2 .hthoai-nhan-ten').textContent, 'Quen');
  press(s.$('.hthoai-nhan-sua[data-id="1"]'));
  s.log.answer = false;
  press(s.$('.hthoai-nhan-xoa2'));
  await settle();
  eq(s.log.asks[0], 'ht.tag_del_confirm{name=Quen,n=4}');
  assert(!s.log.calls.some((c) => c.method === 'DELETE'));
  s.log.answer = true;
  s.replies['DELETE /conversations/tags/1'] = { tags: [TAGS[1]] };
  press(s.$('.hthoai-nhan-xoa2'));
  await settle();
  assert(!s.$('.hthoai-nhan-bat2'));
});

test('TT31 TT32 TT35 Escape gives the focus back, a press outside does not; errors when closed', async () => {
  const s = setup();
  s.panel.openTags();
  key(s.$('.ht-tagpop-nname'), 'Escape');
  assert(!s.$('.hthoai-tagpop'));
  eq(s.doc.activeElement, s.$('.hthoai-nhan-them2'));
  s.panel.openTags();
  s.$('.hthoai-tagpop').dispatchEvent(new MiniEvent('pointerdown'));
  assert(s.$('.hthoai-tagpop'));
  s.doc.activeElement.blur();
  s.chat.dispatchEvent(new MiniEvent('pointerdown'));
  assert(!s.$('.hthoai-tagpop'));
  eq(s.doc.activeElement, s.doc.body);
  s.replies['/conversations/7/tags'] = failure('hong');
  press(s.$('.hthoai-nhan-x'));
  await settle();
  eq(s.last(), 'hong');
  s.panel.tagsChanged(7, [TAGS[2]]);
  eq(s.$('.hthoai-nhan-ten').textContent, 'Moi');
});

test('TT36 make a sheet: locked while working, other work goes on, result words', async () => {
  assert(!setup({ chat_type: 'group' }).$('.ib-od') && !setup({ public: true }).$('.ib-od'));
  const s = setup({ metadata: { order_draft: SHEET({ items: [] }) } });
  const wait = defer();
  s.replies['/conversations/7/order-draft'] = () => wait;
  press(s.$('.od-make')); press(s.$('.od-make'));
  assert(s.$('.od-make').disabled && s.$('.od-make .ic-spin'));
  eq(s.$('.od-make').textContent.trim(), 'ib.od_making');
  s.panel.update(conversation({ id: 8 }));
  assert(!s.$('.od-make').disabled);
  s.panel.update(conversation());
  assert(s.$('.od-make').disabled);
  await wait.done({ conversation: withSheet(), dropped: 2 });
  eq(s.sent('/conversations/7/order-draft').length, 1);
  eq(s.last(), 'ib.od_t_made_drop{n=2}');
  eq(s.all('.od-items li').length, 1);
});

test('TT37 TT38 sheet boxes and where each value came from', () => {
  const s = setup({ metadata: { order_draft: SHEET() } });
  eq(s.$('.ib-od > .hthu-nhac').textContent, 'ib.od_made_auto{time=T100}');
  assert.deepStrictEqual(s.all('[data-od]').map((x) => [x.getAttribute('data-od'), x.getAttribute('maxlength'), x.nodeName]),
    [['name', '80', 'INPUT'], ['phone', '20', 'INPUT'], ['address', '300', 'TEXTAREA'], ['note', '300', 'TEXTAREA']]);
  assert.deepStrictEqual(s.all('.od-src').map((x) => x.textContent), ['ib.od_from_contact', 'ib.od_said_customer giao 12 Le Loi', 'ib.od_said_customer lay 2 ao M']);
  const name = s.$('.od-name');
  type(name, 'Ao L');
  eq(s.$('.od-items .od-src').textContent, 'ib.od_edited');
  assert(!s.$('.od-items q'));
  type(name, 'Ao M');
  eq(s.$('.od-items q').textContent, 'lay 2 ao M');
  type(s.$('.od-qty'), '3');
  eq(s.$('.od-items .od-src').textContent, 'ib.od_edited');
  press(s.$('.od-add'));
  eq(s.doc.activeElement, s.all('.od-name')[1]);
  eq(s.all('.od-items li')[1].querySelector('.od-src'), null);
  type(s.all('.od-name')[1], 'Non');
  eq(s.all('.od-items li')[1].querySelector('.od-src').textContent, 'ib.od_edited');
  press(s.all('.od-rm')[1]);
  eq(s.all('.od-items li').length, 1);
  for (let i = 0; i < 25; i++) press(s.$('.od-add'));
  eq(s.all('.od-items li').length, 20);
});

test('TT39 TT42 edits live through updates, approve sends what is shown, copy too', async () => {
  const s = setup({ metadata: { order_draft: SHEET() } });
  type(s.$('#ibOd_name'), '  Lan Anh ');
  type(s.$('.od-qty'), '');
  s.panel.update(withSheet());
  eq(s.$('#ibOd_name').value, '  Lan Anh ');
  press(s.$('.od-copy'));
  await settle();
  eq(s.log.copied, 'ib.od_f_name: Lan Anh\nib.od_f_phone: 0901\nib.od_f_address: 12 Le Loi\n- Ao M x 1');
  s.replies['/conversations/7/order-draft'] = failure('khong con mon');
  press(s.$('.od-approve'));
  await settle();
  eq(s.$('#ibOd_name').value, '  Lan Anh ');
  assert.deepStrictEqual(JSON.parse(s.sent('/conversations/7/order-draft')[0].form.fields),
    { name: 'Lan Anh', phone: '0901', address: '12 Le Loi', note: '', items: [{ name: 'Ao M', qty: 1 }] });
  s.log.copyFails = true;
  press(s.$('.od-copy')); await settle();
  eq(s.last(), 'ib.od_copy_fail');
  s.panel.update(withSheet({ made_at: 200 }));
  eq(s.$('#ibOd_name').value, 'Lan');
});

test('TT40 changing an approved sheet brings Approve back and hides the push', async () => {
  const s = setup({ metadata: { order_draft: SHEET({ status: 'approved', approved_at: 150 }) } });
  eq(s.$('.od-ok').textContent.trim(), 'ib.od_approved{time=T150}');
  assert(!s.$('.od-approve') && s.$('.od-pos'));
  type(s.$('#ibOd_address'), '99 Hue');
  assert(s.$('.od-approve') && !s.$('.od-pos'));
  const now = SHEET({ status: 'approved', approved_at: 160 });
  now.fields.address = { value: '99 Hue', edited: true };
  s.replies['/conversations/7/order-draft'] = { conversation: withSheet(now) };
  press(s.$('.od-approve'));
  await settle();
  eq(s.last(), 'ib.od_t_approved');
  assert(!s.$('.od-approve') && s.$('.od-pos'));
  const d = setup({ metadata: { order_draft: SHEET({ status: 'pushed', pos: { order_id: 'D9' } }) } });
  type(d.$('#ibOd_address'), 'x');
  assert(!d.$('.od-approve') && !d.$('.od-pos'));
  eq(d.all('.od-ok')[1].textContent.trim(), 'ib.od_pos_done{id=D9}');
});

test('TT41 TT44 push: preview, missing fields, other tool, one request, no second offer until read', async () => {
  const s = setup({ metadata: { order_draft: SHEET({ status: 'approved', pos_try: { result: 'refused', detail: 'het hang' } }) } });
  eq(s.$('.od-warn').textContent, 'ib.od_pos_refused{detail=het hang}');
  const path = '/conversations/7/order-draft';
  s.replies[path] = (c) => (c.form.tool === 'B' ? { tool: 'B', tools: ['A', 'B'], rows: [{ key: 'Ten', value: '<i>' }], missing: [] }
    : { tool: 'A', tools: ['A', 'B'], rows: [], missing: ['SDT', 'Dia chi'] });
  press(s.$('.od-pos'));
  await settle();
  eq(s.sent(path)[0].form.tool, '');
  assert(!s.$('.od-pos-send'));
  eq(s.all('.od-warn')[1].textContent, 'ib.od_pos_missing{fields=SDT, Dia chi}');
  pick(s.$('.od-pos-tool'), 'B');
  await settle();
  eq(s.$('.od-pos-rows li').textContent, 'Ten <i>');
  s.state.reloadOk = false;
  const wait = defer();
  s.replies[path] = () => wait;
  const send = s.$('.od-pos-send');
  press(send); press(send); press(send);
  assert(s.$('.od-make').disabled && s.$('.od-pos-send .ic-spin'));
  await wait.done(failure('mat mang'));
  eq(s.sent(path).filter((c) => c.form.action === 'pos_push').length, 1);
  assert(!s.$('.od-pos') && !s.$('.od-pos-send'));
  s.state.reloadOk = true;
  s.panel.update(withSheet({ status: 'approved', pos_try: { result: 'unsure' } }));
  await settle();
  eq(s.$('.od-warn').textContent, 'ib.od_pos_unsure');
  assert(s.$('.od-pos'));
  s.replies[path] = (c) => (c.form.action === 'pos_push' ? { order_id: 'D1', conversation: withSheet({ status: 'pushed', pos: { order_id: 'D1' } }) }
    : { tool: 'A', tools: ['A'], rows: [] });
  press(s.$('.od-pos')); await settle();
  assert(!s.$('.od-pos-tool'));
  press(s.$('.od-pos-send')); await settle();
  eq(s.last(), 'ib.od_t_pushed{id=D1}');
});

test('TT43 discard asks nothing', async () => {
  const s = setup({ metadata: { order_draft: SHEET() } });
  press(s.$('.od-drop'));
  await settle();
  eq(s.log.asks.length, 0);
  eq(s.last(), 'ib.od_t_dropped');
  assert(!s.$('.od-items'));
});

test('TT45 notice line: first in the reply box, replaced, cleared, handed out as HTML', () => {
  const s = setup();
  const box = s.chat.querySelector('.hthoai-compose');
  s.panel.notice.show('mot');
  s.panel.notice.show('<hai>', true);
  eq(box.querySelectorAll('.hthu-ghi').length, 1);
  eq(box.firstElementChild.querySelector('span').textContent, '<hai>');
  assert(s.panel.notice.html().includes('role="status"') && s.panel.notice.html().includes('&lt;hai&gt;'));
  s.panel.notice.show('');
  eq(box.querySelectorAll('.hthu-ghi').length + s.panel.notice.html().length, 0);
});

test('fix 1 the drop button shows a picture only, its words are the title and the label', () => {
  const b = setup({ metadata: { order_draft: SHEET() } }).$('.od-drop');
  assert(b.querySelector('.trash-2'));
  eq(b.textContent.trim(), '');
  eq(b.getAttribute('title'), 'ib.od_drop');
  eq(b.getAttribute('aria-label'), 'ib.od_drop');
});

test('fix 3 a host with its own notice gets every line, nothing is put into the chat', async () => {
  const got = [];
  const s = setup({}, { notice: (words, isError) => got.push([words, isError]) });
  const before = s.chat.innerHTML;
  s.panel.notice.show('mot');
  s.state.whoFails = true;
  pick(s.$('#ibSet_who'), 'draft');
  await settle();
  s.panel.notice.show('');
  s.panel.notice.show(null);
  assert.deepStrictEqual(got, [['mot', false], ['ht.act_fail{err=khong duoc}', true], ['', false], ['', false]]);
  eq(s.chat.innerHTML, before);
  eq(s.panel.notice.html(), '');
});

test('fix 4 a host that owns the header tags finds them untouched', async () => {
  const s = setup({}, { headTagsOwned: true });
  const head = s.chat.querySelector('.hthu-htags');
  head.insertAdjacentHTML('afterbegin', '<span class="hthoai-nhan">cua noi goi</span>');
  const before = head.innerHTML;
  s.replies['/conversations/7/tags'] = { tags: [TAGS[2]] };
  press(s.$('.hthoai-nhan-x'));
  await settle();
  s.panel.tagsChanged(7, [TAGS[1]]);
  eq(head.innerHTML, before);
  eq(s.state.tagEvents.length, 1);
  eq(s.$('.hthoai-nhan-ten').textContent, '<b>x</b>');
});

test('fix 5 escape(): closes the top layer, focus to its button, false when nothing is open', async () => {
  let face = 'info';
  const s = setup({}, { panelFace: () => face });
  const still = s.frame.innerHTML;
  eq(s.panel.escape(), false);
  eq(s.frame.innerHTML, still);
  for (const f of ['phone', 'email']) {
    const at = `.hthu-ct[data-f="${f}"] `;
    press(s.$(at + '.hthu-ct-sua'));
    type(s.$(at + 'input'), 'dang go');
    eq(s.panel.escape(), true);
    assert(!s.$('.hthu-ct-vao'));
    eq(s.doc.activeElement, s.$(at + '.hthu-ct-sua'));
  }
  s.panel.openTags();
  press(s.$('.hthoai-nhan-sua[data-id="1"]'));
  face = 'agent';
  eq(s.panel.escape(), false);
  face = 'info';
  eq(s.panel.escape(), true);
  assert(!s.$('.hthoai-tagpop'));
  eq(s.doc.activeElement, s.$('.hthoai-nhan-them2'));
  s.panel.openTags();
  assert(!s.$('.hthoai-tagpop-sua'));
  eq(s.panel.escape(), true);
  // While it is being saved the box is locked: Escape there does nothing either.
  const wait = defer();
  s.replies['/conversations/7/contact'] = () => wait;
  press(s.$('.hthu-ct[data-f="phone"] .hthu-ct-sua'));
  type(s.$('.hthu-ct-vao'), '0902');
  press(s.$('.hthu-ct-on'));
  eq(s.panel.escape(), false);
  assert(s.$('.hthu-ct-vao').disabled);
  await wait.done({ conversation: conversation({ contact: '0902' }) });
  eq(s.sent('/conversations/7/contact').length, 1);
  s.panel.detach();
  eq(s.panel.escape(), false);
});

test('common: attaching again does not double a press; detach takes every listener away', async () => {
  const s = setup();
  s.panel.detach();
  eq(s.frame.heard.length, 0);
  s.panel.attach(s.frame, conversation());
  s.panel.attach(s.frame, conversation());
  press(s.$('.hthu-rename'));
  eq(s.state.done.length, 1);
});

test('common: links accept only web and app addresses; browser wording never shows', () => {
  for (const bad of ['javascript:alert(1)', 'java\nscript:x', 'data:text/html,x', '//evil.vn', ' vbscript:x', '/\\evil', '']) eq(kit.safeUrl(bad), '');
  for (const good of ['https://a.vn/x', 'http://a.vn', '/files/a.png', 'files/a.png']) eq(kit.safeUrl(good), good);
  const k = kit.create(basePorts().ports);
  eq(k.why(new TypeError('Failed to fetch')), 'cb.loi_ma{ma=?}');
  assert(!k.ic('bot').includes(' bot"'));
});

run();
