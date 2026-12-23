'use strict';
const assert = require('assert');
const { open, run, later } = require('./fake_dom.js');
const FILES = ['page-kit.js', 'release-list.js', 'update-page.js'];
const MINUTE = 60000;

const rel = (version, more) => ({ version, date: '2027-03-11', installed: true, is_current: false,
  sections: [{ title: 'Thêm mới', items: ['a', 'b', 'c', 'd'].map(x => `${version} ${x}`) }], ...more });
function world(version, more = {}) {
  const it = {
    version: { current: '3.4.0', latest: '3.6.0', update_available: true, can_self_update: true, mode: 'docker', platform: 'linux', self_update_off: '', ...version },
    list: { current: '3.4.0', latest: '3.6.0', update_available: true, total: 45, releases: [rel('3.6.0', { installed: false }), rel('3.5.0', { installed: false }), rel('3.4.0', { is_current: true })] },
    state: { phase: 'idle', result: null }, update: () => ({ body: { ok: true } }), reloads: 0, yes: true, asked: 0, current: true, ...more,
  };
  it.page = open(FILES, (url, method, f, page) => {
    if (url === '/update') return it.update();
    if (it.away) return null;
    if (url === '/version') return it.version && { body: it.version };
    if (url === '/update/status') return it.state && { body: { ok: true, state: it.state } };
    const offset = Number(/offset=(\d+)/.exec(url)[1]);
    return it.list && (it.slowList ? it.slowList.promise.then(() => ({ body: it.list })) : { body: { ...it.list, offset } });
  });
  it.deps = { isCurrent: () => it.current, confirm: async () => { it.asked += 1; return it.yes; }, reloadWhenReady: () => { it.reloads += 1; } };
  it.show = async () => { await it.page.win.NaotaUpdatePage.render(it.page.host, it.deps); await it.page.settle(); };
  it.go = async () => { await it.show(); await it.page.click('[data-do="update"]'); };
  it.updates = () => it.page.posts().length;
  it.flag = () => it.page.win.__naotaUpdating;
  return it;
}
const has = (it, ...words) => { for (const w of words) assert(it.page.text().includes(w), `missing ${w} in ${it.page.text()}`); };
const hasNot = (it, ...words) => { for (const w of words) assert(!it.page.text().includes(w), `unexpected ${w}`); };

run({
  async 'C1 C2: nothing but the button and a yes sends an update'() {
    const it = world(), { page } = it;
    await page.win.NaotaUpdatePage.boot();
    await it.show();
    for (let i = 0; i < 3; i++) await page.click('[data-do="recheck"]');
    it.yes = false;
    await page.click('[data-do="update"]');
    await page.wait(60 * MINUTE);
    await page.speak('en');
    it.away = true;
    await page.click('[data-do="recheck"]');
    it.away = false;
    await it.show();
    assert(it.asked === 1 && it.updates() === 0 && it.flag() === undefined);
    it.yes = true;
    page.click('[data-do="update"]');
    page.click('[data-do="update"]');
    await page.click('[data-do="update"]', 2);
    assert(it.asked === 2 && it.updates() === 1);
    it.away = true;
    await page.wait(11 * MINUTE);
    it.away = false;
    await page.wait(60 * MINUTE);
    await it.show();
    assert(it.updates() === 1);
    assert(page.sent.every(s => s.cache === 'no-store') && page.sent.every(s => /^\/(version|changelog\?|update$|update\/status)/.test(s.url)));
  },
  async 'H1 H2: number, place and the four states'() {
    const it = world(), { page } = it;
    const going = it.show();
    has(it, '…', '[cs.upd_checking]');
    await going;
    has(it, 'v3.4.0', '🆕 [cs.upd_have_new] v3.6.0 [cs.upd_running 3.4.0] · Docker / VPS');
    for (const [v, words] of [[{ mode: 'windows', platform: 'windows', latest: '3.4.0', update_available: false }, '[cs.upd_latest 3.4.0] · Windows'],
      [{ mode: 'native', platform: 'mac', latest: '', update_available: false }, 'v3.4.0 · macOS · [cs.upd_nocompare]'],
      [{ mode: 'native', platform: 'linux', latest: '3.4.0', update_available: false, error: 'HTTP 500' }, '· Linux · [cs.upd_nocompare]']]) {
      it.version = { ...world().version, ...v };
      await it.show();
      has(it, words);
      assert(!page.$('[data-do="update"]'));
    }
    it.version = null;
    await it.show();
    has(it, '[cs.upd_check_err]');
    hasNot(it, '[cs.upd_latest');
  },
  async 'H3 H19: news of the two releases not installed, one request for both parts'() {
    const it = world(), { page } = it;
    await it.show();
    const news = page.host.querySelectorAll('.upd-news-one').map(x => x.textContent.replace(/\s+/g, ' ').trim());
    assert.deepStrictEqual(news, ['v3.6.0 2027-03-11 3.6.0 a3.6.0 b3.6.0 c', 'v3.5.0 2027-03-11 3.5.0 a3.5.0 b3.5.0 c'].map(s => s.replace('11 ', '11')));
    assert(page.sent.filter(s => s.url.startsWith('/changelog')).length === 1);
    it.list = null;
    await it.show();
    assert(!page.$('.upd-news') && page.$('[data-do="update"]'));
    has(it, '[cs.cl_load_err]');
  },
  async 'H4 H5: no button, and why'() {
    for (const [why, words] of [['watchtower_off', ['[cs.upd_wt_a]', 'docker compose --profile update up -d', 'no configuration file provided: not found',
      `docker ps --format '{{.Names}}\\t{{.Label "com.docker.compose.project.working_dir"}}'`, 'curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml']],
    ['no_token', ['[cs.upd_nt_a]', 'Redeploy', 'docker compose up -d --pull always']], ['odd', ['↻ [cs.upd_fb_a] Redeploy [cs.upd_fb_b]']]]) {
      const it = world({ can_self_update: false, self_update_off: why });
      await it.show();
      has(it, ...words);
      assert(!it.page.$('[data-do="update"]'));
    }
  },
  async 'H6: check again refreshes card and list from GitHub, list asked first'() {
    const it = world(), { page } = it;
    await it.show();
    await page.click('[data-id="1"]');
    page.sent.length = 0;
    it.version = { ...it.version, latest: '3.7.0' };
    it.list = { ...it.list, latest: '3.7.0' };
    await page.click('[data-do="recheck"]');
    assert.deepStrictEqual(page.sent.map(s => s.url), ['/changelog?limit=20&offset=0&refresh=1', '/version']);
    has(it, 'v3.7.0', '[cs.cl_badge_new 3.7.0]', '[cs.cl_pg_info 1,3,45]');
  },
  async 'H7: dot and version line at start-up'() {
    const it = world(), { page } = it;
    page.doc.body.append(Object.assign(page.doc.createElement('span'), { id: 'cotVersion' }));
    const fresh = Object.assign(page.doc.createElement('script'), { id: 'naota-fresh', textContent: '{"version":"3.3.0"}' });
    page.doc.body.append(fresh);
    it.away = true;
    await page.win.NaotaUpdatePage.boot();
    assert(page.text('#cotVersion') === 'NAOTA v3.3.0' && page.nav.updAvail === undefined);
    it.away = false;
    await page.win.NaotaUpdatePage.boot();
    assert(page.text('#cotVersion') === 'NAOTA v3.4.0' && page.nav.updAvail === true);
    it.version = { ...it.version, update_available: false };
    await it.show();
    assert(page.nav.updAvail === false);
  },
  async 'H9 to H14 on Docker: the server goes away, comes back new'() {
    const it = world(), { page } = it;
    it.state = { phase: 'done', result: 'success', started_at: 'old' };
    await it.go();
    assert(it.flag() === true && page.$('[data-do="update"]').disabled && it.updates() === 1);
    it.state = { phase: 'pulling', result: null, started_at: 'new', stashed: true };
    await page.wait(2000);
    has(it, '[cs.upd_running_now]', '[cs.upd_stashed]');
    assert(page.$('.upd-here').textContent.includes('[cs.upd_step_pull]') && page.host.querySelectorAll('.upd-past').length === 1);
    it.away = true;
    await page.wait(8000);
    hasNot(it, 'err]');
    assert(page.$('.upd-here').textContent.includes('[cs.upd_step_restart]') && it.reloads === 0);
    it.away = false;
    it.state = { phase: 'done', result: 'success', started_at: 'new' };
    await page.wait(2000);
    assert(it.reloads === 0); // the old number still answers
    it.version = { ...it.version, current: '3.6.0', update_available: false };
    await page.wait(2000);
    has(it, '[cs.upd_done_reload]');
    await page.wait(5 * MINUTE);
    assert(it.reloads === 1 && page.host.querySelectorAll('.upd-past').length === 6 && it.flag() === true);
  },
  async 'H10: the very request of the button is cut'() {
    const it = world(), { page } = it, hung = later();
    it.update = () => hung.promise;
    await it.go();
    it.away = true;
    await page.wait(4000);
    hung.done(null);
    await page.wait(4000);
    has(it, '[cs.upd_preparing]');
    it.away = false;
    it.version = { ...it.version, current: '3.6.0' };
    await page.wait(2000);
    assert(it.reloads === 1 && it.updates() === 1);
  },
  async 'H10: a server that hangs does not stop the watch'() {
    const it = world(), { page } = it, never = new Promise(() => {});
    await it.go();
    const real = page.win.fetch;
    page.win.fetch = (url, o) => (url === '/update' ? real(url, o) : new Promise((_, no) => { never.then(no); o.signal.addEventListener('abort', () => no(Error('x'))); }));
    await page.wait(11 * MINUTE);
    has(it, '[cs.upd_timeout]');
  },
  async 'H12 H17: 45 seconds, ten minutes, the way back on Docker'() {
    const it = world({ previous_version: '3.3.9' }), { page } = it;
    await it.go();
    await page.wait(43000);
    hasNot(it, '[cs.upd_pulling_long]');
    await page.wait(3000);
    has(it, '[cs.upd_pulling_long]');
    await page.wait(9 * MINUTE);
    hasNot(it, '[cs.upd_timeout]');
    await page.wait(15000);
    has(it, '[cs.upd_timeout]', '[cs.upd_rb_docker]', 'docker compose pull && docker compose up -d', 'ghcr.io/vuongtex/naota:3.3.9');
    assert(it.flag() === false && it.reloads === 0 && !page.$('[data-do="update"]').disabled);
    const native = world({ mode: 'native' });
    await native.go();
    await native.page.wait(11 * MINUTE);
    has(native, '[cs.upd_timeout]');
    hasNot(native, '[cs.upd_rb_docker]');
  },
  async 'H14 H15: a git install counts only the recorded result'() {
    const it = world({ mode: 'native' }), { page } = it;
    await it.go();
    it.version = { ...it.version, current: '3.6.0', update_available: false };
    it.state = { phase: 'rolling_back', result: null, started_at: 'new' };
    await page.wait(6000);
    has(it, '↩ [cs.upd_rolling]');
    assert(it.reloads === 0 && page.$('.upd-here').textContent.includes('[cs.upd_step_health]'));
    it.state = { phase: 'done', result: 'rolled_back', started_at: 'new', cause: 'thiếu <thư viện>' };
    await page.wait(2000);
    has(it, '↩ [cs.upd_rb_a] [cs.upd_rb_b]. [cs.upd_rb_cause] thiếu <thư viện>.');
    hasNot(it, 'update.log');
    assert(it.flag() === false && it.reloads === 0 && !page.$('[data-do="update"]').disabled);
    await page.click('[data-do="update"]');
    it.state = { phase: 'done', result: 'success', started_at: 'newer' };
    await page.wait(2000);
    assert(it.reloads === 1 && it.updates() === 2);
  },
  async 'H15: other failures show the words of the server'() {
    for (const [state, words] of [[{ result: 'pull_failed', error: 'không tải được' }, 'không tải được'], [{ result: 'rollback_failed' }, '[cs.upd_err]'],
      [{ phase: 'error', result: null, error: '<b>x</b>' }, '<b>x</b>']]) {
      const it = world();
      await it.go();
      it.state = { phase: 'done', started_at: 'new', ...state };
      await it.page.wait(2000);
      has(it, `${words} [cs.upd_see] update.log.`);
      assert(it.flag() === false);
    }
  },
  async 'H16: refused at once'() {
    const it = world(), { page } = it;
    it.update = () => ({ body: { ok: false, error: 'Có việc đang chạy', manual: 'git pull' } });
    await it.go();
    has(it, 'Có việc đang chạy [cs.upd_run] git pull');
    assert(!page.$('.upd-steps') && it.flag() === false);
    await page.wait(MINUTE);
    it.update = () => ({ status: 500, page: true });
    await page.click('[data-do="update"]');
    has(it, '[cs.upd_failed]');
  },
  async 'L3-1: last month\'s result is not this one'() {
    for (const old of [{ phase: 'done', result: 'success', started_at: '2027-01-01T00:00:00' }, { phase: 'error', result: 'error', started_at: 'x' }]) {
      const it = world({ mode: 'native' });
      it.state = old;
      it.update = () => null;
      await it.go();
      await it.page.wait(9 * MINUTE);
      assert(it.reloads === 0 && it.flag() === true);
      hasNot(it, '[cs.upd_err]');
      await it.page.wait(MINUTE + 5000);
      has(it, '[cs.upd_timeout]');
    }
    const blind = world({ mode: 'native' }); // the state could not be read before the press
    blind.state = null;
    await blind.go();
    blind.state = { phase: 'done', result: 'success', started_at: 'old' };
    await blind.page.wait(4000);
    assert(blind.reloads === 0);
    blind.state = { phase: 'done', result: 'success', started_at: 'new' };
    await blind.page.wait(2000);
    assert(blind.reloads === 1);
  },
  async 'L3-2: leaving the page does not stop the watch'() {
    const it = world({ mode: 'native' }), { page } = it;
    await it.go();
    it.current = false;
    page.host.innerHTML = 'trang khác';
    it.state = { phase: 'installing', result: null, started_at: 'new' };
    await page.wait(4000);
    assert(page.text() === 'trang khác');
    it.current = true;
    await it.show();
    assert(page.$('.upd-here').textContent.includes('[cs.upd_step_install]') && page.$('[data-do="update"]').disabled);
    page.$('[data-do="update"]').disabled = false;
    await page.click('[data-do="update"]');
    page.host.innerHTML = 'trang khác';
    it.state = { phase: 'done', result: 'success', started_at: 'new' };
    await page.wait(2000);
    assert(it.updates() === 1 && it.reloads === 1 && page.text() === 'trang khác');
  },
  async 'H18 H20: marks, icons, safe text'() {
    const it = world(), { page } = it;
    const titles = [['Thêm mới', 'Added', 'sparkles'], ['Sửa lỗi', 'Fixed', 'wrench'], ['Cải thiện', 'Improved', 'zap'], ['Bảo mật', 'Security', 'lock'], ['Tài liệu', 'Docs', 'book-open']];
    it.list = { ...it.list, total: 3, releases: [rel('3.6.0', { installed: false, sections: [...titles.flatMap(([a, b]) => [a, b]), 'Bạn có thể phải bấm một lần'].map(title => ({ title, items: ['x'] })) }),
      rel('3.4.0', { is_current: true, sections: [{ title: 'Khác', items: ['Sửa **lỗi in** ở `ban_in.py`, xem [bài](javascript:x)', '<img src=x onerror=alert(1)>', '**a `b` c** lẻ ** `'] }] }), rel('3.3.0', { sections: [] })] };
    await it.show();
    const bullets = page.host.querySelectorAll('.upd-bullet').map(b => (b.querySelector('svg') ? b.querySelector('svg').getAttribute('data-ic') : b.textContent));
    assert.deepStrictEqual(bullets, [...titles.flatMap(([, , i]) => [i, i]), '•', '•', '•', '•']);
    const items = page.$('.upd-now').querySelectorAll('li');
    assert(items[0].textContent === '•Sửa lỗi in ở ban_in.py, xem bài' && items[0].querySelector('b').textContent === 'lỗi in' && items[0].querySelector('code').textContent === 'ban_in.py');
    assert(items[1].textContent === '•<img src=x onerror=alert(1)>' && !page.$('img') && !page.$('a') && !/\*|`/.test(items[2].textContent));
    has(it, 'v3.6.0 2027-03-11 [cs.cl_new]', 'v3.4.0 2027-03-11 [cs.cl_current]', '[cs.cl_no_detail]', '[cs.cl_installed] v3.4.0', '[cs.cl_upnote_a] Redeploy');
    assert(!page.$('.upd-pager'));
  },
  async 'H19: pages, kept once seen'() {
    const it = world(), { page } = it;
    await it.show();
    has(it, '[cs.cl_pg_info 1,3,45]');
    assert(page.$('[data-id="-1"]').disabled);
    await page.click('[data-id="1"]');
    has(it, '[cs.cl_pg_info 2,3,45]');
    assert(page.$('.upd-head').scrolled === 1 && page.doc.activeElement === page.$('.upd-head'));
    await page.click('[data-id="2"]', 2);
    assert(page.$('[data-id="3"]').disabled);
    await page.click('[data-id="1"]');
    await page.click('[data-id="0"]');
    assert.deepStrictEqual(page.sent.filter(s => s.url.startsWith('/changelog')).map(s => s.url),
      [0, 20, 40].map(o => `/changelog?limit=20&offset=${o}`));
    await it.show();
    assert(page.sent.filter(s => s.url.startsWith('/changelog')).length === 4); // H22: opening asks again
  },
  async 'H21 H22: loading, broken, empty; late news stays off another page'() {
    const it = world(), { page } = it;
    it.slowList = later();
    const going = it.show();
    has(it, '[cs.cl_loading]');
    it.current = false;
    page.host.innerHTML = 'trang khác';
    it.slowList.done();
    await going;
    assert(page.text() === 'trang khác');
    it.current = true;
    it.slowList = null;
    it.list = { ...it.list, total: 0, releases: [] };
    await it.show();
    has(it, '[cs.cl_empty_a] CHANGELOG.md [cs.cl_empty_b]');
  },
  async 'H23: the support card of another unit'() {
    const it = world(), { page } = it;
    let opened = 0;
    page.win.NaotaStar = { theUngHo: () => '<div class="sao-ho"><button class="sao-di">★</button></div>', open: () => { opened += 1; } };
    await it.show();
    await page.click('.sao-di');
    assert(opened === 1);
  },
  async 'S10: a new language redraws without asking'() {
    const it = world(), { page } = it;
    await it.show();
    const asked = page.sent.length;
    await page.speak('en');
    has(it, 'en[cs.upd_have_new]', 'en[cs.cl_installed]');
    assert(page.sent.length === asked);
  },
});
