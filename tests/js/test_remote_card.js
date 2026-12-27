/* The remote access card on a stand-in browser: node tests/js/test_remote_card.js */
'use strict';
require('./_sample_words.js');
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { rules, ROOT, old, open, settle, test, run } = require('./gate_fake_page.js');

const status = (more) => ({
  ok: true, enabled: false, mode: 'quick', state: 'off', error: '', url: '', hostnames: [], service_mismatch: [], target: 'http://127.0.0.1:7788',
  has_token: false, tunnel_id: '', binary: true, can_download: true, password_set: true, since: 0, enable_url: '', cleanup_pending: false, ...more,
  tailscale: { installed: true, backend: 'Running', dns_name: 'may.net.ts.net', ip: '100.64.0.9', ...(more && more.tailscale) },
});
const vi = (key, vars) => old.vi[key].replace(/\{(\w+)\}/g, (_, name) => vars[name]);

async function start(now, extra, down) {
  const state = { now: status(now), answer: null, down };
  const page = open(async (url) => {
    if (state.down) throw new TypeError('Failed to fetch');
    if (state.gate) await state.gate;
    return url.endsWith('/status') ? state.now : state.answer || state.now;
  }, extra);
  await global.NaotaRemoteAccess.mount(page.host);
  const posts = () => page.calls.filter((call) => call.method === 'POST').map((call) => [call.url, String(call.body || '')]);
  const find = (cls) => page.host.querySelector(cls);
  const every = (cls) => page.host.all((el) => ` ${el.className} `.includes(` ${cls} `) && !hidden(el)).map((el) => el.textContent);
  const hidden = (el) => Boolean(el && (el.hidden || hidden(el.parentNode)));
  const mode = (name) => find(`[data-k="${name}"]`);
  const again = async (more) => { state.now = status(more); await global.NaotaRemoteAccess.refresh(); };
  const link = (href) => page.host.all((el) => el.tagName === 'A' && el.attrs.href === href && !hidden(el))[0];
  return {
    page, state, posts, find, every, mode, again, link,
    text: () => page.host.textContent, on: () => mode('on'), off: () => mode('off'), barred: () => mode('on').attrs['aria-disabled'] === 'true', said: () => find('.rac-say'), badge: () => find('.rac-badge'),
    token: () => page.host.all((el) => el.attrs.id === 'rac-token')[0], tokenOpen: () => !hidden(page.host.all((el) => el.attrs.id === 'rac-token')[0]),
    asks: () => page.calls.filter((call) => call.url.endsWith('/status')).length,
  };
}

test('H18, loi-noi D1, D3, D7', 'states, link, buttons', async () => {
  const w = await start({});
  assert(w.badge().textContent === 'Chưa mở' && w.on().textContent === vi('ra.enable') && !w.off());
  assert.deepStrictEqual(['quick', 'token', 'tailscale'].map((name) => [w.mode(name).textContent, w.mode(name).attrs['aria-pressed']]), [['Link ngay', 'true'], ['Web riêng', 'false'], ['Tailscale', 'false']]);
  assert(w.mode('quick').className === 'gcard-btn rac-mode rac-picked' && !w.text().includes(vi('ra.title')));
  assert.deepStrictEqual(w.page.host.children[0].children.map((el) => el.className), ['rac-head', 'rac-part', 'rac-modes', 'rac-dim', 'rac-part', 'rac-part', 'rac-say', 'rac-buttons']);
  const link = 'https://an-toan.trycloudflare.com';
  await w.again({ enabled: true, state: 'running', url: link });
  assert(w.link(link).textContent === link + ' ↗' && w.mode('copy').textContent === 'Chép' && w.on().textContent === 'Nối lại' && w.off().textContent === 'Ngừng' && w.page.timers.length === 0);
  for (const [state, shown] of [['installing', false], ['starting', false], ['waiting', true], ['error', true]]) {
    await w.again({ enabled: true, state, error: '<b>vì sao</b>' });
    assert(w.badge().textContent === old.vi['ra.state_' + state] && w.badge().className === 'rac-badge rac-' + state);
    assert.strictEqual(w.said().textContent, shown ? '<b>vì sao</b>' : '');
  }
  assert(w.page.host.all((el) => el.attrs.role === 'status').length === 1);
  await w.again({ password_set: false });
  assert(w.barred() && w.every('rac-note')[0] === vi('ra.need_password'));
  await w.again({ binary: false, can_download: false });
  assert.deepStrictEqual(w.every('rac-note'), [vi('ra.no_build')]);
  w.mode('tailscale').click();
  assert.deepStrictEqual(w.every('rac-note'), []);
  assert.deepStrictEqual(w.page.missing, []);
});

test('loi-noi D: before the first answer', 'the plain picture, no words about loading or the network', async () => {
  const w = await start({ enabled: true, state: 'running', url: 'https://a.b' }, {}, true);
  assert(w.badge().textContent === 'Chưa mở' && w.barred() && w.on().textContent === vi('ra.enable') && w.said().textContent === '' && w.page.timers.length === 1);
  for (const name of ['token', 'tailscale', 'quick']) w.mode(name).click();
  assert(w.barred() && w.every('rac-note').length === 0);
  w.state.down = false;
  await w.page.tick();
  assert(w.link('https://a.b') && !w.barred());
});

test('L3-10, L3-11, loi-noi D4', 'own domain; choosing only changes the screen', async () => {
  const w = await start({ has_token: true, tunnel_id: '6ff42ae2' });
  assert(!w.tokenOpen());
  w.mode('token').focus();
  w.mode('token').click();
  assert(w.tokenOpen() && w.posts().length === 0 && document.activeElement === w.mode('token'));
  assert(w.token().tagName === 'INPUT' && w.token().attrs.type === 'text' && 'data-secret' in w.token().attrs && w.token().attrs.placeholder === vi('ra.token_ph'));
  assert.deepStrictEqual(w.every('rac-dim'), [vi('ra.token_hint'), vi('ra.token_saved', { id: '6ff42ae2' }), vi('ra.target_label')]);
  assert(w.every('rac-code')[0] === '127.0.0.1:7788' && w.mode('service').textContent === 'Chép');
  const guide = w.page.host.all((el) => el.className === 'gk-info')[0].html;
  for (const words of ['class="round" aria-label="Đọc giải thích"', `<b>${vi('ra.steps_title')}`, 'href="https://one.dash.cloudflare.com"', '>one.dash.cloudflare.com ↗<', ...[1, 2, 3, 4].map((n) => `<li>${vi('ra.step' + n).slice(0, 20)}`)]) assert(guide.includes(words), words);
});

test('loi-noi D4 paste', 'line breaks in a pasted command become spaces', async () => {
  const w = await start({});
  const paste = (text, kind) => w.token().fire(kind || 'paste', { clipboardData: { getData: () => text }, dataTransfer: { getData: () => text } });
  Object.assign(w.token(), { value: 'ab', selectionStart: 1, selectionEnd: 2 });
  assert(paste('docker run \\\r\n  --token eyJx\nnext\n').stopped);
  assert.strictEqual(w.token().value, 'adocker run \\ --token eyJx next');
  assert(!paste('eyJone').stopped); // the browser does that by itself
  Object.assign(w.token(), { value: '', selectionStart: 0, selectionEnd: 0 });
  assert(paste('a\nb', 'drop').stopped && w.token().value === 'a b');
});

test('L3-10, loi-noi D5, D7', 'the private way', async () => {
  const w = await start({});
  w.mode('tailscale').click();
  assert.deepStrictEqual(w.every('rac-dim'), [vi('ra.ts_hint'), vi('ra.ts_device', { name: 'may.net.ts.net' })]);
  assert(!w.barred() && w.text().includes(vi('ra.ts_title')) && w.page.host.all((el) => el.html.includes('>tailscale.com/download ↗<')).length === 1);
  await w.again({ tailscale: { installed: false, backend: '' } });
  assert(w.every('rac-note')[0] === vi('ra.ts_missing') + ' Cài Tailscale ↗' && w.link('https://tailscale.com/download') && w.barred());
  await w.again({ tailscale: { backend: 'NeedsLogin' } });
  assert(w.every('rac-note')[0] === vi('ra.ts_login') && w.barred());
  await w.again({ enabled: true, mode: 'tailscale', state: 'waiting', tailscale: { backend: 'Stopped' } });
  assert(!w.barred());
  const url = 'https://login.tailscale.com/f/x';
  await w.again({ mode: 'tailscale', enabled: true, state: 'waiting', enable_url: url, error: 'Bật đi' });
  assert(w.every('rac-note')[0] === vi('ra.ts_enable_https') + ' ' + vi('ra.ts_open_enable') + ' ↗' && w.link(url) && w.said().textContent === 'Bật đi');
  assert(w.page.timers.length === 1 && w.page.timers[0].ms === 5000);
  await w.again({ mode: 'tailscale', enabled: true, state: 'running', url: 'https://may.net.ts.net' });
  assert.strictEqual(w.every('rac-dim')[2], vi('ra.ts_only_tailnet'));
});

test('H7, loi-noi D2', 'missing and wrong addresses', async () => {
  const w = await start({ mode: 'token', enabled: true, state: 'running' });
  assert(w.every('rac-dim')[0] === vi('ra.no_hostname') && w.page.timers.length === 1);
  await w.again({ mode: 'token', enabled: true, state: 'running', url: 'https://n.vn', hostnames: ['n.vn'], service_mismatch: ['http://localhost:8080', 'ssh://x'], password_set: false });
  assert.deepStrictEqual(w.every('rac-note'), [vi('ra.mismatch', { svc: 'http://localhost:8080' }), vi('ra.mismatch', { svc: 'ssh://x' }), vi('ra.need_password')]);
  assert.strictEqual(w.page.timers.length, 0);
});

test('H19', 'asking again only while something moves and somebody looks', async () => {
  const w = await start({ enabled: true, state: 'starting' });
  w.mode('token').click();
  const box = w.token();
  box.value = 'eyJdang-go'; box.focus();
  assert(w.page.timers.length === 1 && w.page.timers[0].ms === 2000);
  await w.page.tick();
  assert(w.asks() === 2 && w.token() === box && box.value === 'eyJdang-go' && document.activeElement === box);
  document.hidden = true; w.page.tell('visibilitychange');
  assert.strictEqual(w.page.timers.length, 0);
  document.hidden = false; w.page.tell('visibilitychange'); await settle();
  assert(w.asks() === 3 && w.page.timers.length === 1);
  const before = w.text();
  w.state.down = true; await w.page.tick();
  assert(w.text() === before && w.page.timers.length === 1);
  w.state.down = false; w.state.now = status({ enabled: true, state: 'running', url: 'https://a.b' });
  await w.page.tick();
  assert(w.badge().textContent === 'Đang hoạt động' && w.page.timers.length === 0);
  await w.again({ state: 'off', error: 'nợ', cleanup_pending: true });
  assert(w.page.timers.length === 1 && w.said().textContent === 'nợ');
  w.page.language = 'en'; const asked = w.asks(); w.page.tell('naota:i18n');
  assert(w.mode('token').textContent === 'Own domain' && box.attrs.placeholder === old.en['ra.token_ph'] && w.asks() === asked && box.value === 'eyJdang-go');
});

test('L3-12, loi-noi D6', 'one press, one request; a refusal keeps the token', async () => {
  const w = await start({});
  w.mode('token').click();
  w.token().value = 'docker run --token eyJabc';
  w.state.answer = { ok: false, error: 'Không thấy token' };
  w.token().fire('keydown', { key: 'Enter', isComposing: true });
  assert.strictEqual(w.posts().length, 0);
  w.token().fire('keydown', { key: 'Enter' }); w.token().fire('keydown', { key: 'Enter' }); w.on().click();
  assert(w.said().textContent === 'Đang làm...' && w.on().textContent === vi('ra.enable') && w.on().attrs['aria-disabled'] === 'true' && !w.on().disabled);
  await settle();
  assert.deepStrictEqual(w.posts(), [['/remote-access/enable', 'mode=token&token=docker+run+--token+eyJabc']]);
  assert(w.said().textContent === 'Không thấy token' && w.said().children[0].className === 'rac-bad' && w.token().value.includes('eyJabc'));
  w.mode('token').click();
  assert.strictEqual(w.said().textContent, 'Không thấy token');
  w.mode('quick').click(); w.mode('token').click();
  assert.strictEqual(w.said().textContent, '');
  w.state.down = true; w.on().click(); await settle();
  assert.strictEqual(w.said().textContent, vi('ra.net_err'));
  w.state.down = false;
  w.state.answer = status({ enabled: true, mode: 'token', state: 'starting', has_token: true });
  let free;
  w.state.gate = new Promise((done) => { free = done; });
  global.NaotaRemoteAccess.refresh(); // an older question whose answer comes late
  w.on().click(); free(); await settle();
  assert(w.token().value === '' && w.badge().textContent === 'Đang nối...' && w.said().textContent === '');
  w.state.answer = status({});
  w.off().click(); w.off().click(); await settle();
  assert(w.posts().length === 4 && w.posts()[3][0] === '/remote-access/disable' && w.said().textContent === vi('ra.disabled_ok') && w.said().children[0].className === 'rac-dim');
  await w.again({ enabled: true, state: 'running' });
  w.state.answer = status({ cleanup_pending: true, state: 'error', error: 'Chưa gỡ được' });
  w.off().click(); await settle();
  assert.strictEqual(w.said().textContent, 'Chưa gỡ được');
});

test('L3-13', 'copying', async () => {
  const copied = [];
  const w = await start({ enabled: true, state: 'running', url: 'https://a.b' }, { navigator: { clipboard: { writeText: async (text) => { copied.push(text); } } } });
  w.mode('copy').click(); await settle();
  assert(copied[0] === 'https://a.b' && w.mode('copy').textContent.trim() === 'Đã chép' && w.page.icons().has('check'));
  await w.page.tick();
  assert(w.mode('copy').textContent === 'Chép' && !w.page.icons().has('check'));
  const before = w.text();
  navigator.clipboard.writeText = async () => { throw new Error('NotAllowedError'); };
  w.mode('copy').click(); await settle();
  assert.strictEqual(w.text(), before);
});

test('section 13, loi-noi B, D style', 'the sizes, and explanations open without a helper', async () => {
  const w = await start({}, { NaotaInfo: undefined, ic: undefined });
  assert(w.text().includes(vi('ra.ts_step4')));
  const css = fs.readFileSync(path.join(ROOT, 'dashboard', 'remote-access.css'), 'utf8').replace(/\s+/g, ' ');
  for (const rule of ['margin-top: 8px', 'gap: 10px', 'padding: 3px 10px', 'border-radius: 20px', 'padding: 4px 10px', 'padding: 8px 10px', 'padding: 9px 10px', 'padding: 3px 7px',
    'line-height: 1.25', 'background: var(--accent)', 'color: var(--on-accent)', '.rac-input:focus { border-color: var(--accent)', 'grid-auto-columns: minmax(0, 1fr)',
    '(max-width: 600px) { .rac-buttons { grid-auto-flow: row', 'min-height: 40px', '.rac-note a { color: inherit; text-decoration: underline']) assert(css.includes(rule), rule);
  assert(!/gcard|font-size: 1[0-5]px|rac-part > :empty/.test(css));
});

const css = (selector, media) => rules('remote-access.css', selector, media);
test('loi-noi 2, 8 9 11', 'the (i) beside its label, the address font, the copy button', () => {
  assert(css('.rac-label').includes('gap: 6px') && css('.rac-label').includes('align-items: center'));
  assert(css('.rac-label .gk-info').includes('display: grid') && css('.rac-label .gk-info > button') === 'justify-self: start;');
  assert(css('.rac-code').includes('font-family: monospace;'));
  assert(css('.rac-copy', 'coarse') === 'position: relative;' && css('.rac-copy').includes('padding: 4px 10px') && css('.rac-copy::after', 'coarse').includes('height: max(100%, 40px)'));
});

test('loi-noi 2, 10', 'a button that cannot be pressed keeps its colour and sends nothing', async () => {
  assert.strictEqual(css('.rac .rac-btn[aria-disabled="true"]'), 'opacity: 1; cursor: not-allowed;');
  for (const more of [{ password_set: false }, { mode: 'tailscale', tailscale: { installed: false } }, { mode: 'tailscale', tailscale: { backend: 'Stopped' } }]) {
    const w = await start(more);
    assert(!w.on().disabled && w.on().attrs['aria-disabled'] === 'true');
    w.on().click(); await settle();
    assert.strictEqual(w.posts().length, 0);
  }
  const w = await start({ enabled: true, state: 'running', url: 'https://a.b' });
  w.off().click();
  for (const one of [w.on(), w.off()]) assert(!one.disabled && one.attrs['aria-disabled'] === 'true');
  w.on().click(); await settle();
  assert.strictEqual(w.posts().length, 1);
});

run();
