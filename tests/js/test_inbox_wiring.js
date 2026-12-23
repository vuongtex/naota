// The customer inbox as the app runs it: load order, words, the parts of the app it is given (inbox-wiring.js,
// inbox-side-wiring.js), and what earlier versions left in the browser.
//
//     node tests/js/test_inbox_wiring.js
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const inbox = require('./fake_inbox_page.js');

const D = path.join(__dirname, '../../dashboard');
const read = (name) => fs.readFileSync(path.join(D, name), 'utf8');
const HTML = read('index.html');
const VI = JSON.parse(read('i18n/vi.json'));
const EN = JSON.parse(read('i18n/en.json'));
const GROUP = JSON.parse(/id="naota-lazy"[^>]*>([\s\S]*?)<\/script>/.exec(HTML)[1]).hoithoai.map((url) => url.replace('/static/', '').split('?')[0]);
const MINE = GROUP.filter((name) => /^(inbox[-_]|channel_).*\.js$/.test(name));
const REPLACED = ['conversations.js', 'conversations-filters.js', 'inbox-v5.js', 'inbox-agent-chat.js', 'ht-media.js'];
const cases = {};

cases['every file is loaded once, helpers first, the wiring last'] = () => {
  const at = (name) => GROUP.indexOf(name);
  for (const name of GROUP) assert.ok(fs.existsSync(path.join(D, name)), name);
  assert.equal(new Set(GROUP).size, GROUP.length);
  assert.ok(at('inbox-core.js') < Math.min(...MINE.filter((n) => n !== 'inbox-core.js').map(at)));
  assert.ok(at('inbox_kit.js') < Math.min(...MINE.filter((n) => /^(inbox_|channel_)/.test(n) && n !== 'inbox_kit.js').map(at)));
  assert.deepEqual(MINE.slice(-2), ['inbox-wiring.js', 'inbox-side-wiring.js']);
  assert.ok(at('period-picker.js') < at('inbox-core.js') && at('channel-desk-host.js') < at('inbox-core.js'));
  const onDisk = fs.readdirSync(D).filter((n) => /^(inbox[-_].*|channel_.*)\.js$/.test(n) && n !== 'inbox-media.js');
  assert.deepEqual([...MINE].sort(), onDisk.sort());
};

cases['pictures and files are read early: the main chat and the pin bar need them'] = () => {
  assert.match(HTML, /<script src="\/static\/inbox-media\.js\?v=\d+"><\/script>/);
  assert.ok(HTML.indexOf('/static/inbox-media.js') < HTML.indexOf('/static/console.js'));
  assert.ok(!GROUP.includes('inbox-media.js'));
};

cases['the files that were replaced are gone, and nothing asks for them'] = () => {
  for (const name of REPLACED) assert.ok(!fs.existsSync(path.join(D, name)), name);
  for (const file of fs.readdirSync(D).filter((n) => n.endsWith('.js') || n === 'index.html')) {
    const code = read(file);
    assert.ok(!/NaotaConvFilters|NaotaInboxAgent\b/.test(code), file);
    for (const name of REPLACED) assert.ok(!code.includes(`/static/${name}`), `${file} ${name}`);
  }
};

cases['every word asked for by name exists in both languages'] = () => {
  const asked = new Set();
  for (const name of [...MINE, 'inbox-media.js']) {
    for (const m of read(name).matchAll(/['"`]((?:ht|ib|cb|cb2|pin|dict|call|sess|proj|mpick|info|common)\.[a-zA-Z0-9_.]+[a-zA-Z0-9])['"`](?!\s*\+)/g)) asked.add(m[1]);
  }
  assert.ok(asked.size > 250, String(asked.size));
  for (const key of asked) assert.ok(VI[key] && EN[key], key);
  // Words put together from a code.
  const codes = {
    'ib.wc_': ['ai', 'bot_off', 'bot_off_waiting', 'draft_mode', 'draft_ready', 'no_bot', 'no_bot_wanted', 'not_allowed', 'waiting', 'waiting_you', 'you', 'pending', 'ai_group'],
    'ib.who_': ['you', 'ai', 'owner', 'log'], 'ib.wq_': ['you', 'ai', 'owner', 'all', 'you_d', 'ai_d', 'owner_d', 'all_d'], 'ib.empty_': ['you', 'ai', 'owner'],
    'ib.khi_': ['mention', 'auto', 'always'], 'ib.i_when_': ['mention', 'auto', 'always'], 'ib.t_mode_': ['ai', 'draft', 'human'],
    'ib.m_': ['ai', 'draft', 'human', 'ai_s', 'draft_s', 'human_s', 'ai_d', 'draft_d', 'human_d'],
    'ib.aiw_': ['read', 'docs', 'image', 'think', 'tool', 'write', 'send'], 'ib.fc_last_': ['customer', 'ai', 'human'], 'ib.fc_st_': ['unread', 'waiting', 'hidden'],
    'ib.fc_': ['group', 'private'], 'ib.od_f_': ['name', 'phone', 'address', 'note'], 'ib.ag_q': ['1', '2', '3', '4', '1_t', '2_t', '3_t', '4_fill'],
    'ht.zalo_': ['sending', 'cancelled', 'failed', 'unknown'], 'ht.zalo_why.': ['superseded', 'silent', 'image_unconfirmed', 'bot_stopped', 'interrupted', 'stale'],
    'ht.send_': ['sent', 'failed', 'unknown'], 'ht.block_q_': ['fb', 'zalo', 'local'], 'ht.rm_block_sub_': ['fb', 'zalo', 'local'],
    'ht.del_q_': ['fbc', 'igc', 'thc', 'meta', 'zalo', 'local'], 'ht.rm_delete_sub_': ['cmt', 'th', 'zalo', 'local'],
    'ht.rm_rename_sub_': ['title', 'alias', 'local'], 'ht.rename_hint_': ['title', 'alias', 'local'],
  };
  for (const [head, tails] of Object.entries(codes)) for (const tail of tails) assert.ok(VI[head + tail] && EN[head + tail], head + tail);
};

cases['no robot picture, no long dash, one door to the server'] = () => {
  let fetches = 0;
  for (const name of [...MINE, 'inbox-media.js']) {
    const code = read(name);
    assert.ok(!/ic\(["']bot["']/.test(code), name);
    assert.ok(!code.includes(String.fromCharCode(0x2014)), name);
    fetches += (code.match(/\bfetch\(/g) || []).length;
  }
  assert.equal(fetches, 2); // the one door in inbox-core.js and the browser's own behind it
};

/* The inbox with the real wiring over stand-ins of the app's own parts. */
function wired({ app = {}, ...rest } = {}) {
  const p = inbox.shop({ saved: inbox.seeAll, ...rest });
  const seen = (p.seen = {});
  const option = (value, name) => ({ value, dataset: { brainName: name }, textContent: name + ' · 12' });
  const byId = p.doc.getElementById.bind(p.doc);
  p.doc.getElementById = (id) => (id === 'graphSource' ? { options: [option('brain', 'Mặc định'), option('path:/b/shop', 'Shop Hoa')] } : byId(id));
  Object.assign(p.win, {
    t: p.t, ic: (name, o) => `<svg data-ic="${name}" class="${(o && o.cls) || ''}"></svg>`,
    Icons: { has: (name) => name === 'heart', kenh: (name, o) => `<svg data-mark="${name}" width="${o.size}"></svg>`, learnChannels: (list) => { seen.channels = list; } },
    NaotaI18n: { locale: () => 'vi-VN', lang: () => 'vi' },
    NaotaInfo: { btn: (label) => `<button type="button" class="chuthich-i" title="${label}"></button>`, body: (html) => `<div class="chuthich-than" hidden>${html}</div>` },
    NaotaEnterKey: { watch: () => ({}), shouldSend: (e) => e.key === 'Enter' && !e.shiftKey, isTouchFirst: () => false },
    NaotaPinBar: { update: (host, state) => { seen.pins = state; host.textContent = state.pins.length ? 'bar' : ''; return true; }, menuKeys() {} },
    NaotaHoldSheet: { holder: (target, describe) => ({ target, describe }) },
    NaotaMessageGestures: { attach: (box, o) => { seen.hold = o.hold; } },
    NaotaDictate: { create: (o) => { seen.dictate = o; return { start() {}, stop() {}, cancel() {} }; }, joinText: (a, b) => a + ' ' + b, nothingKey: () => 'dict.nothing_phone' },
    NaotaColResize: { FOLD_AT: (min) => min - 60, apply: (o) => { seen.width = o; }, attach() {}, miniTip: { show: (row, d) => { seen.card = d; }, hide() {} } },
    NaotaTextEdit: { open: (o) => { seen.edit = o; return Promise.resolve(true); } },
    NaotaReplyPolicy: { codeLabel: (code) => (code === 'low' ? 'điểm thấp' : code), openPanel: (bot) => { seen.rules = bot; } },
    NaotaLightbox: { openFrom: (link) => { seen.photo = link; } },
    NaotaWsOpen: () => true, mdToHtml: (words) => `<p>${words}</p>`, currentBrainPath: () => '/b/shop', ...app,
  });
  for (const name of ['period-picker.js', ...MINE.filter((n) => /^(inbox_|channel_)/.test(n)), 'inbox-wiring.js', 'inbox-side-wiring.js']) {
    vm.runInContext(read(name), p.win, { filename: name });
  }
  return p;
}

cases['logos: a channel draws its own mark, a mark without a channel draws itself'] = () => {
  const p = wired();
  p.I.shop.channels = [{ id: 'zalo_personal', logo: 'zalo' }, { id: 'web', logo: '' }];
  const { logo } = p.I.ports;
  assert.match(logo('zalo_personal', 21), /data-mark="zalo" width="21px"/);
  assert.match(logo('fbcomment', '18px'), /data-mark="fbcomment" width="18px"/);
  assert.match(logo('zalo_personal'), /width="13px"/);
};

cases['brains come from the app picker, with their bare names'] = () => {
  const p = wired();
  assert.equal(JSON.stringify(p.I.ports.brain.list()), JSON.stringify([{ id: 'brain', name: 'Mặc định' }, { id: '/b/shop', name: 'Shop Hoa' }]));
  assert.equal(p.I.ports.brain.current(), '/b/shop');
  assert.equal(p.win.NaotaConversations.tenBrain('/b/shop'), 'Shop Hoa');
  assert.equal(p.win.NaotaConversations.tenBrain('/x/Kho cũ/'), 'Kho cũ');
};

cases['periods: the picker says the names, the days and which saved days are real'] = () => {
  const p = wired(), { dates } = p.I.ports, { NaotaPeriod } = p.win;
  assert.equal(JSON.stringify(dates.presets().map((x) => x.code)), JSON.stringify(NaotaPeriod.presets().map((x) => x.code)));
  assert.ok(dates.valid('2026-12-01') && !dates.valid('2026-02-30'));
  assert.equal(JSON.stringify(dates.range({ preset: 'd30' })), JSON.stringify(NaotaPeriod.dates({ preset: 'd30' })));
  for (const { code } of NaotaPeriod.presets()) assert.equal(p.I.filters.clean({ when: { preset: code } }).when.preset, code);
};

cases['pins: a photo, a file and words reach the bar in its own terms'] = async () => {
  const pin = (id, more) => ({ message_id: id, sender_type: 'customer', sender_name: 'Lan', text: '', ...more });
  const p = wired({ chats: [inbox.chat(1)], msgs: { 1: [inbox.msg(1)] } });
  p.S.pins = [pin(1, { message_type: 'image', text: '[Ảnh đã tải về: /data/a.jpg] áo này' }), pin(2, { message_type: 'file', text: '[File đã tải về: /data/bang gia.pdf]' }),
    pin(3, { message_type: 'text', text: 'giá bao nhiêu' })];
  await p.render();
  await p.click(inbox.row(p, 1));
  const said = p.seen.pins.pins.map((one) => p.seen.pins.read(one));
  assert.equal(JSON.stringify(said), JSON.stringify([{ kind: 'image', text: 'áo này' }, { kind: 'file', text: 'bang gia.pdf' }, { kind: 'text', text: 'giá bao nhiêu' }]));
  assert.equal(p.seen.pins.nameOf(p.S.pins[0]), 'Lan');
};

cases['long press: a message offers pin and copy, a reaction or a system line nothing'] = async () => {
  const p = wired({ chats: [inbox.chat(1)], msgs: { 1: [inbox.msg(1), inbox.msg(2, { message_type: 'reaction', metadata: { reaction: { emoji: 'x' } } }), inbox.msg(3, { sender_type: 'system' })] } });
  await p.render();
  await p.click(inbox.row(p, 1));
  const line = (id) => p.I.thread.find(id), { target, describe } = p.seen.hold;
  assert.ok(target(line(1)) === line(1));
  assert.equal(JSON.stringify(describe(line(1)).actions.map((a) => a.icon)), '["pin","copy"]');
  assert.ok(!target(line(2)));
  assert.ok(line(3) === null); // a system line carries no message id at all
};

cases['dictation: its states and its own words for "nothing heard"'] = () => {
  const p = wired(), said = [];
  p.I.ports.dictation.create({ context: [{ text: 'a  b' }, { text: 'x'.repeat(400) }], onText() {}, onState: (s) => said.push(s), onError: (code, key) => said.push(code, key) });
  const o = p.seen.dictate;
  assert.equal(o.context()[0], 'a b');
  assert.equal(o.context()[1].length, 303);
  for (const s of ['listening', 'transcribing', 'idle']) o.onState(s);
  o.onError('nothing');
  assert.deepEqual(said, ['listening', 'converting', 'idle', 'nothing', 'dict.nothing_phone']);
};

cases['the column keeps its remembered width, and folds into a strip of pictures'] = async () => {
  const p = wired();
  await p.render();
  const { width } = p.seen;
  assert.equal(JSON.stringify([width.key, width.varName, width.min, width.max, width.keep, width.snap.below, width.snap.to]), '["naota_ht_list_w","--ht-list-w",260,560,420,200,72]');
  width.snap.onSnap(true);
  assert.ok(p.$('.hthoai-bao').classList.contains('hthoai-nho'));
};

cases['the guide of a channel: the Vietnamese page for Vietnamese, else the English one'] = () => {
  const code = read('inbox-side-wiring.js'), from = code.indexOf('  function guideUrl('), body = code.slice(from, code.indexOf('\n  }\n', from) + 4);
  const link = (lang, guide) => new Function('root', 'DOCS', body + 'return guideUrl;')({ NaotaI18n: { lang: () => lang } }, 'D/')({ huong_dan: guide });
  assert.equal(link('vi', { vi: 'a.md', en: 'b.md' }), 'D/a.md');
  assert.equal(link('en', { vi: 'a.md', en: 'b.md' }), 'D/en/b.md');
  assert.equal(link('vi', { en: 'b.md' }), 'D/en/b.md');
  assert.equal(link('vi', {}), '');
};

cases['the Connections form of a channel waits for its files'] = () => {
  const code = read('inbox-side-wiring.js');
  assert.match(code, /NaotaNapCham\.goi\('packs', show\)/);
  assert.match(code, /channelId === 'threads'\) forms\.openThreadsForm\(\); else forms\.openForm\(null\);/);
};

// Written by release 1.177.0 itself.
const OLD_FILTERS = [
  '{"bot":"bot_1","status":"waiting","type":"group","channel":"zalo","contact":"1","who":"ai","accs":["telegram:acc_1"],"tagsAny":["3"],"tagsNone":["5"],"when":{"preset":"d30"},"lastBy":"customer","pinned":"1"}',
  '{"bot":"","status":"","type":"","channel":"","contact":"","who":"","accs":[],"tagsAny":[],"tagsNone":[],"when":{"from":"2026-12-01","to":"2026-12-20"},"lastBy":"","pinned":""}',
];
cases['filters saved by 1.177.0 are read back whole, and written back the same'] = () => {
  for (const text of OLD_FILTERS) {
    const p = wired({ saved: { 'naota.inbox.filters': text } });
    const got = p.I.filters.load(), was = JSON.parse(text);
    for (const key of Object.keys(was)) assert.equal(JSON.stringify(got[key]), JSON.stringify(was[key]), key);
    p.I.filters.save(got);
    assert.deepEqual(JSON.parse(p.store.get('naota.inbox.filters')), was);
  }
};

cases['names the rest of the app calls are all there'] = () => {
  const p = wired(), N = p.win.NaotaConversations;
  for (const name of ['render', 'mo', 'chonTab', 'tenBrain', 'themTaiKhoan', 'suaKenh', 'nhapTinCu']) assert.equal(typeof N[name], 'function', name);
  assert.equal(typeof p.win.NaotaInboxV5.whoSentence, 'function');
  const used = ['console.js', 'chatbots.js', 'notifications.js', 'app.js'].map(read).join('\n');
  for (const [, name] of used.matchAll(/NaotaConversations\.(\w+)/g)) assert.ok(N[name], name);
  const media = p.win.NaotaHtMedia;
  for (const [, name] of ['chat-render.js', 'chatbots.js', 'console.js'].map(read).join('\n').matchAll(/NaotaHtMedia\.(\w+)/g)) assert.ok(media[name], name);
};

inbox.run(cases);
