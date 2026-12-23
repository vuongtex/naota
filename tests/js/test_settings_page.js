'use strict';
const assert = require('assert');
const { open, run, later } = require('./fake_dom.js');
const FILES = ['page-kit.js', 'two-factor.js', 'settings-general.js', 'settings-page.js'];
// Values made inside the page have their own Array: compare what they say.
const same = (a, b) => assert.strictEqual(JSON.stringify(a), JSON.stringify(b));
const QUICK = `<div id="quickSetHolder"><div id="quickSet" hidden><div id="dapNguChua"></div>
  <section data-settings-section="general"><input id="domain"><button id="domainGo"></button></section>
  <section data-settings-section="voice" id="voicePart"></section></div></div>`;

function world(settings, extra) {
  const it = { settings: { workspace_name: '<b>Tiệm Hoa</b>', lang_list: [{ ma: 'vi', ten: 'Việt' }, { ma: 'en', ten: 'Anh' }],
    ui_lang_list: [{ ma: 'vi', ten: 'Việt' }, { ma: 'en', ten: 'Anh' }, { ma: 'nl', ten: 'Hà Lan' }],
    model: { main: { provider: 'openrouter', model: 'big/one' }, providers: [{ id: 'openrouter', label: 'Nhà mở' }] },
    locale: { tz: 'Asia/Tokyo' }, telegram: { enabled: true }, ...settings },
  saves: [], toasts: [], calls: { extras: 0, auth: 0, clicks: 0, graph: [], reads: 0 }, answer: { ok: true }, auto: true };
  const page = open(FILES, (url, method, f) => (url === '/auth/status' ? { body: {} } : it.migrate(f)), extra);
  it.page = page;
  const side = page.doc.createElement('div');
  side.innerHTML = QUICK;
  page.doc.body.append(side);
  page.$('#domainGo').addEventListener('click', () => { it.calls.clicks += 1; });
  Object.assign(page.win, {
    NaotaTz: { options: z => ['Asia/Ho_Chi_Minh', 'Asia/Tokyo', 'Europe/Paris'].map(x => `<option value="${x}"${x === z ? ' selected' : ''}>${x}</option>`).join(''), nowIn: z => `giờ ${z}` },
    NaotaI18n: { now: 'vi', lang() { return this.now; }, async setLang(c) { this.now = c; await page.speak(c); } },
    __naotaRefreshExtras() { it.calls.extras += 1; throw Error('theirs'); }, __naotaRefreshAuthRow() { it.calls.auth += 1; },
    NaotaNapCham: { goi: (name, fn) => fn() }, NaotaTextSizeBox: { render: el => { el.textContent = 'cỡ chữ'; } }, ...extra,
  });
  it.deps = {
    go(name, tab) { it.went = [name, tab]; if (name === 'settings') { page.nav.settingsTab = tab; it.last = it.show(); } },
    async readSettings() { it.calls.reads += 1; if (it.slow) await it.slow.shift().promise; if (it.down) throw Error('net'); return it.settings; },
    async save(section, data) { it.saves.push([section, data]); return it.answer; },
    toast: (text, bad) => it.toasts.push([text, Boolean(bad)]), brain: () => 'não 1', showGraph: on => it.calls.graph.push(on),
    drawTheme: el => { el.textContent = 'sáng tối'; }, fillVoice: () => { it.voice = true; }, drawPet: el => { el.textContent = 'thú'; },
    drawUsage: el => { el.textContent = 'đã dùng'; }, drawAutostart: async el => { el.textContent = 'tự mở'; return it.auto; },
  };
  it.show = async tab => {
    if (tab) page.nav.settingsTab = tab;
    const going = page.win.NaotaSettingsPage.render(page.host, it.deps);
    if (!it.slow) { await going; await page.settle(); }
    return going;
  };
  it.leave = () => { page.win.NaotaSettingsPage.leave(); page.host.replaceChildren(); };
  return it;
}

run({
  async 'H1 H2: four tabs, keyboard, roles'() {
    const it = world(), { page } = it;
    await it.show('odd');
    const tabs = () => page.host.querySelectorAll('[role="tab"]');
    same(tabs().map(x => x.textContent), ['[settings.tab.general]', '[settings.tab.voice]', '[settings.tab.pet]', '[settings.tab.usage]']);
    assert(tabs()[0].getAttribute('aria-selected') === 'true' && page.$('[role="tablist"]').getAttribute('aria-label') === '[page.settings.label]');
    assert(page.$('[role="tabpanel"]').getAttribute('aria-labelledby') === 'cdsTab-general');
    for (const [key, id] of [['ArrowLeft', 'usage'], ['ArrowRight', 'general'], ['ArrowRight', 'voice'], ['End', 'usage'], ['Home', 'general']]) {
      assert(await page.key('[aria-selected="true"]', key));
      assert(page.nav.settingsTab === id && page.doc.activeElement.id === `cdsTab-${id}` && page.doc.activeElement.scrolled, id);
    }
    const reads = it.calls.reads;
    await page.click('#cdsTab-general');
    assert(it.calls.reads === reads);
    await page.click('#cdsTab-pet');
    assert(page.text('[role="tabpanel"]') === 'thú');
  },
  async 'H3: quick clicks, slow answers, only the last tab shows'() {
    const it = world(), { page } = it, slow = [later(), later(), later()];
    it.slow = [...slow];
    it.show('voice');
    page.click('#cdsTab-general');
    page.click('#cdsTab-voice');
    await page.settle();
    assert(page.text().includes('[common.loading]'));
    for (const s of [slow[2], slow[0], slow[1]]) { s.done(); await page.settle(); }
    assert(page.nav.settingsTab === 'voice' && page.$('[role="tabpanel"]').querySelector('#quickSet') && !page.text().includes('Engine'));
    await page.click('#domainGo');
    assert(it.calls.clicks === 1 && it.voice);
  },
  async 'H3: reading fails, first time and later'() {
    const it = world(), { page } = it;
    it.down = true;
    await it.show('general');
    assert(page.text().includes('[app.err_net]') && page.$('#cdsTab-voice'));
    it.down = false;
    await it.show();
    it.down = true;
    await it.show();
    assert(page.text().includes('big/one') && !page.text().includes('[app.err_net]'));
  },
  async 'H4 L3-1 L3-2: the borrowed block survives, extras once per visit'() {
    const it = world(), { page } = it, quick = page.$('#quickSet');
    page.$('#domain').value = 'gõ dở';
    for (let i = 0; i < 10; i++) {
      await it.show(i % 2 ? 'voice' : 'general');
      assert(page.host.contains(quick) && page.$('#voicePart').hidden === !(i % 2));
      if (i === 4) page.host.innerHTML = ''; // the app forgot to call leave()
    }
    assert(it.calls.extras === 1 && it.calls.auth === 10 && page.$('#domain').value === 'gõ dở');
    await it.show('pet');
    assert(quick.parentNode.id === 'quickSetHolder');
    it.leave();
    assert(page.$('#quickSet') === quick);
    await it.show('general');
    await page.click('#domainGo');
    assert(it.calls.extras === 2 && it.calls.clicks === 1);
  },
  async 'order of the General tab, autostart only when supported'() {
    const it = world(), { page } = it;
    await it.show('general');
    const text = page.text('[role="tabpanel"]');
    const order = ['cỡ chữ', '[settings.grp_system]', '[settings.grp_ui]', '[settings.graph]', '[settings.migrate]', '[settings.c2pa]',
      'sáng tối', '[settings.grp_lang]', '[settings.ui_lang.title]', '[settings.tz.title]', '[settings.grp_autostart]', 'tự mở'];
    order.reduce((at, word) => { const next = text.indexOf(word, at); assert(next >= at && next >= 0, word); return next; }, 0);
    const groups = page.host.querySelectorAll('details');
    assert(groups.length === 3 && groups.every(g => g.open) && !groups[2].hidden);
    it.auto = false;
    await it.show();
    assert(page.host.querySelectorAll('details')[2].hidden);
  },
  async 'H5: machine state, old and new settings, quick links'() {
    const it = world(), { page } = it;
    await it.show('general');
    const values = () => page.host.querySelectorAll('.cds-tile-value').map(x => x.textContent);
    same(values(), ['Nhà mở', 'big/one', '<b>Tiệm Hoa</b>', '[settings.on]']);
    assert(page.$('.cds-tile').getAttribute('title') === 'Nhà mở');
    for (const [model, wanted] of [[{ engine: 'openrouter', openrouter_model: 'x/y' }, ['OpenRouter', 'x/y']], [{ engine: 'cli', claude_model: 'big' }, ['Claude CLI', 'big']],
      [{ main: { provider: 'openai-oauth' } }, ['ChatGPT OAuth', '[common.default]']], [{ main: { provider: 'mới' } }, ['mới', '[common.default]']]]) {
      it.settings = { model };
      await it.show();
      same(values(), [...wanted, 'NAOTA', '[settings.off]']);
    }
    await page.click('[data-id="channels"]');
    same(it.went, ['channels', null]);
  },
  async 'H6: language changes here at once, the server gets one it speaks'() {
    const it = world(), { page } = it;
    await it.show('general');
    await page.pick('#cdsLang', 'nl');
    assert(page.text().includes('nl[settings.grp_ui]') && page.text().includes('nl[settings.tab.voice]') && it.calls.reads === 1);
    same(it.saves, [['locale', { ui_lang: 'en' }]]);
    it.answer = { ok: false };
    await page.pick('#cdsLang', 'en');
    assert(page.text().includes('en[settings.grp_ui]') && it.toasts.length === 1 && it.toasts[0][1] && page.$('#cdsLang').value === 'en');
  },
  async 'L3-3: language list for the side bar and start-up'() {
    const page = open(FILES, () => null), { languages, languageToSave } = page.win.NaotaSettingsPage;
    const codes = s => languages(s).map(l => l.ma);
    same(codes({ lang_list: [{ ma: 'a' }], ui_lang_list: [{ ma: 'a' }, { ma: 'b' }] }), ['a', 'b']);
    assert(languageToSave('a') === 'a' && languageToSave('b') === 'en');
    same(codes({ lang_list: [{ ma: 'c', ten: 'C' }] }), ['c']);
    same([codes({}), codes(null)], [[], []]);
  },
  async 'H7: time zone saves, or goes back'() {
    const it = world(), { page } = it;
    await it.show('general');
    assert(page.text().includes('giờ Asia/Tokyo'));
    await page.pick('#cdsZone', 'Europe/Paris');
    same(it.saves, [['locale', { tz: 'Europe/Paris' }]]);
    assert(page.text().includes('giờ Europe/Paris') && it.toasts[0][0] === '[settings.tz.saved]');
    it.answer = { ok: false, error: 'Mất mạng' };
    await page.pick('#cdsZone', 'Asia/Tokyo');
    assert(page.$('#cdsZone').value === 'Europe/Paris' && page.text().includes('giờ Europe/Paris') && page.text().includes('Mất mạng'));
    it.answer = { ok: false };
    await page.pick('#cdsZone', 'Asia/Tokyo');
    assert(page.text().includes('[settings.save_failed]'));
    it.settings = {};
    page.win.NaotaTz = undefined;
    await it.show();
    assert(page.$('#cdsZone').querySelectorAll('option').length === 1 && page.$('#cdsZone').value === 'Asia/Ho_Chi_Minh');
    it.settings = { locale_fmt: { tz: 'Asia/Seoul' } };
    await it.show();
    assert(page.$('#cdsZone').value === 'Asia/Seoul');
  },
  async 'H7: two quick choices, the last one stays'() {
    const it = world(), { page } = it, first = later();
    await it.show('general');
    let n = 0;
    it.deps.save = async (s, d) => { it.saves.push(d.tz); n += 1; if (n === 1) await first.promise; return { ok: true }; };
    await page.pick('#cdsZone', 'Europe/Paris');
    await page.pick('#cdsZone', 'Asia/Ho_Chi_Minh');
    same(it.saves, ['Europe/Paris']);
    first.done();
    await page.settle();
    same(it.saves, ['Europe/Paris', 'Asia/Ho_Chi_Minh']);
    assert(page.$('#cdsZone').value === 'Asia/Ho_Chi_Minh' && it.toasts.length === 1);
  },
  async 'H8: brain map on and off'() {
    const it = world(), { page } = it;
    await it.show('general');
    assert(page.text().includes('[settings.tag_on]'));
    it.answer = { ok: false, error: 'bận' };
    await page.click('[data-do="flip"]');
    assert(page.text().includes('bận') && page.text().includes('[settings.tag_on]') && it.calls.graph.length === 0);
    it.answer = { ok: true };
    await page.click('[data-do="flip"]');
    same([it.saves.at(-1), it.calls.graph], [['dashboard', { graph_enabled: false }], [false]]);
    assert(page.text().includes('[settings.tag_off]') && !page.text().includes('bận'));
  },
  async 'H9: brain clean-up'() {
    const it = world(), { page } = it, slow = later();
    await it.show('general');
    page.win.confirm = () => false;
    await page.click('[data-do="migrate"]');
    assert(page.posts().length === 0);
    page.win.confirm = () => true;
    it.migrate = () => slow.promise;
    await page.click('[data-do="migrate"]');
    assert(page.$('[data-do="migrate"]').disabled && page.text().includes('[cs.ov_mig_running]'));
    slow.done({ body: { ok: true, moved: ['<i>a</i>', 'c'], skipped: ['b', 'd'] } });
    await page.settle();
    same(page.posts()[0].fields, { brain: 'não 1' });
    const mark = () => page.$('[data-do="migrate"]').parentNode.querySelector('[role="status"] svg').getAttribute('data-ic');
    // A7: one paragraph each, the mark in front.
    assert(page.text().includes('[cs.ov_mig_moved] <i>a</i>, c') && mark() === 'circle-check');
    assert(page.$('.cds-dim').textContent === '[cs.ov_mig_skipped] b; d' && !page.$('[data-do="migrate"]').disabled);
    for (const [answer, wanted] of [[{ body: { ok: true, moved: [], skipped: [] } }, '[cs.st_mig_ok]'], [null, '[cs.ch_net_err]'],
      [{ body: { ok: false, error: 'hỏng ổ' } }, 'hỏng ổ'], [{ status: 500, page: true }, '[cs.st_mig_err]']]) {
      it.migrate = () => answer;
      await page.click('[data-do="migrate"]');
      assert(page.text().includes(wanted) && mark() === (wanted === '[cs.st_mig_ok]' ? 'circle-check' : 'triangle-alert'), wanted);
    }
  },
  async 'H10: the AI mark card has no button'() {
    const it = world(), { page } = it;
    await it.show('general');
    const card = page.host.querySelectorAll('.caidat-the3').find(c => c.textContent.includes('[settings.c2pa]'));
    assert(card.textContent.includes('[settings.c2pa_keeping]') && card.textContent.includes('[settings.c2pa_meta_keep]') && !card.querySelector('button,input'));
  },
});
