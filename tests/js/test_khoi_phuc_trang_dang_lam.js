/* Sau khi trình duyệt tạm dừng tab rồi mở lại: Naota về đúng trang đang làm và đúng phiên của
   cộng sự. Hội thoại đang hiện thì không bị dựng lại vô cớ: test_chat_sending.js giữ ("2 back to the
   app"). */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const dashboardDir = path.join(__dirname, '..', '..', 'dashboard');
const readDashboard = (file) => fs.readFileSync(path.join(dashboardDir, file), 'utf8');
const consoleJs = readDashboard('console.js');
const workspaceJs = readDashboard('workspace.js');

// Cắt nguyên một hàm khai báo ở mức thụt `indent`: từ dòng "function tên(" tới dấu "}" đầu tiên
// cùng mức thụt.
function extractFunction(source, name, indent = '  ') {
  const start = source.indexOf(indent + 'function ' + name + '(');
  assert.ok(start >= 0, 'missing ' + name);
  const end = source.indexOf('\n' + indent + '}', start);
  assert.ok(end > start, 'unterminated ' + name);
  return source.slice(start, end + indent.length + 2);
}
const extractAll = (source, names, indent = '\t') =>
  names.map((name) => extractFunction(source, name, indent)).join('\n');

function memoryStorage(seed = {}) {
  const data = { ...seed };
  return {
    getItem: (key) => (Object.hasOwn(data, key) ? data[key] : null),
    setItem: (key, value) => {
      data[key] = String(value);
    },
    data,
  };
}

// ----- Trang mở lại sau khi khởi động -----
// Lần đầu mở là trang đồ thị (home). Chỉ chat và workspace mới được nhớ làm trang mở lần sau.
function checkRestoredPage(seed, expected) {
  const localStorage = memoryStorage(seed);
  const navStore = { active: 'home' };
  const renderedPages = [];
  const bodyClasses = new Set();
  const sandbox = {
    localStorage,
    Alpine: { store: () => navStore },
    RAIL_BY_ID: { home: {}, chat: {}, workspace: {}, settings: {} },
    TRANG_GOP: { agents: 'workspace' },
    TRANG_CUOI_KEY: 'naota_last_page',
    document: {
      body: {
        classList: {
          toggle: (name, on) => (on ? bodyClasses.add(name) : bodyClasses.delete(name)),
        },
      },
    },
    window: { NaotaSettingsPage: { leave() {} } },
    renderPage: (pageId) => renderedPages.push(pageId),
    refreshModelUi() {},
    recomputeGraph() {},
    _pageLeave: null,
  };
  vm.createContext(sandbox);
  vm.runInContext(extractAll(consoleJs, ['navigateTo', 'khoiPhucTrang']), sandbox);
  const lastPage = () => localStorage.data.naota_last_page;

  sandbox.khoiPhucTrang();
  assert.equal(navStore.active, expected);
  assert.equal(renderedPages.at(-1), expected === 'home' ? undefined : expected);
  assert.equal(bodyClasses.has('in-console'), expected !== 'home');

  sandbox.navigateTo('chat');
  assert.equal(lastPage(), 'chat');
  sandbox.navigateTo('settings');
  assert.equal(lastPage(), 'chat', 'mở Cài đặt không được thay chỗ hội thoại vừa xem');
  sandbox.khoiPhucTrang();
  assert.equal(navStore.active, 'chat');

  for (const pageId of ['workspace', 'settings', 'home']) sandbox.navigateTo(pageId);
  assert.equal(lastPage(), 'workspace');
  sandbox.khoiPhucTrang();
  assert.equal(
    navStore.active,
    'workspace',
    'đồ thị hay Cài đặt không được thay chỗ trợ lý vừa xem',
  );
}

const restoreCases = [
  [{}, 'home'],
  [{ naota_last_page: 'chat' }, 'chat'],
  [{ naota_last_page: 'workspace' }, 'workspace'],
  [{ naota_last_page: 'agents' }, 'workspace'],
  [{ naota_last_page: 'settings' }, 'home'],
  [{ naota_last_page: 'home' }, 'home'],
  [{ naota_last_page: 'not-a-page' }, 'home'],
];
for (const [seed, expected] of restoreCases) checkRestoredPage(seed, expected);

// ----- Phiên của trợ lý -----
// Hội thoại đang chọn của một trợ lý có thể cũ hơn hội thoại mới nhất. Mở lại workspace phải
// dùng đúng id đó, đồng thời nhớ id hội thoại chính để còn đường quay về.
{
  const savedView = {
    brain: 'brain-a',
    kind: 'agent',
    slug: 'writer',
    sessionId: 'older-chat',
    mainSessionId: 'main-chat',
  };
  const localStorage = memoryStorage({ naota_workspace_view: JSON.stringify(savedView) });
  let openedWith = null;
  const sandbox = {
    localStorage,
    brainKey: () => 'brain-a',
    SPOT_STORE: 'naota_workspace_view',
    view: { loai: 'agent', chon: { agent: 'writer', workflow: 'review' }, sessionCuaPhien: {} },
    mainChatBefore: null,
    currentList: () => [{ slug: 'writer' }],
    selectedItem: () =>
      sandbox.currentList().find((item) => item.slug === sandbox.view.chon[sandbox.view.loai]),
    drawList() {},
    openChat: (...args) => {
      openedWith = args;
    },
    window: { NaotaSessions: { current: () => 'older-chat' } },
  };
  vm.createContext(sandbox);
  vm.runInContext(
    extractAll(workspaceJs, ['readSpot', 'saveSpot', 'rememberMainChat', 'openDefault']),
    sandbox,
  );
  sandbox.rememberMainChat();
  sandbox.openDefault();
  assert.equal(sandbox.mainChatBefore, 'main-chat');
  assert.equal(openedWith[2], 'older-chat');

  sandbox.saveSpot('selected-older');
  assert.deepEqual(JSON.parse(localStorage.data.naota_workspace_view), {
    ...savedView,
    sessionId: 'selected-older',
  });

  // Chuyển sang một cộng sự khác: không được mở nhầm hội thoại của trợ lý kia.
  sandbox.view.loai = 'workflow';
  sandbox.currentList = () => [{ slug: 'review' }];
  sandbox.openDefault();
  assert.equal(openedWith[2], null, 'cộng sự khác mở nhầm hội thoại của trợ lý');
}

console.log('OK - khoi phuc trang dang lam va phien tro ly');
