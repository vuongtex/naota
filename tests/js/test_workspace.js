/* Collaborators page (dashboard/workspace.js): ordering, grouping, tags, sessions, workflow progress.

       node tests/js/test_workspace.js

   workspace.js exposes its pure helpers on window.NaotaWorkspace, so most of this runs under node
   with a bare minimum of browser globals. Where the behaviour lives in code that touches the DOM,
   the relevant stretch of workspace.js is cut out and run in a vm context that supplies exactly the
   names that stretch reads from the rest of the module. */
const fs = require('fs');
const path = require('path');
const vm = require('node:vm');

const REPO = path.join(__dirname, '..', '..');
const readDashboard = (name) => fs.readFileSync(path.join(REPO, 'dashboard', name), 'utf8');
const readServer = (name) => fs.readFileSync(path.join(REPO, 'server', name), 'utf8');

// A real browser always has removeEventListener; several parts of the page unhook listeners on
// leave, so a fake without it would be a broken fake, not broken code.
global.window = {
  t: (key) => key,
  ic: () => '',
  addEventListener() {},
  removeEventListener() {},
  matchMedia: () => ({ matches: false }),
};
global.document = {
  getElementById: () => null,
  createElement: () => ({ classList: { add() {}, remove() {} }, appendChild() {} }),
  body: { classList: { add() {}, remove() {} } },
};
global.localStorage = { getItem: () => null, setItem() {} };
require(path.join(REPO, 'dashboard', 'workspace.js'));
const W = window.NaotaWorkspace;

const workspaceSrc = readDashboard('workspace.js');
const consoleCss = readDashboard('console.css');
const vi = JSON.parse(readDashboard('i18n/vi.json'));
const en = JSON.parse(readDashboard('i18n/en.json'));

const failed = [];
function check(label, passed, detail) {
  const note = passed || detail === undefined ? '' : '  [' + detail + ']';
  console.log((passed ? 'ok   ' : 'FAIL ') + label + note);
  if (!passed) failed.push(label);
}

const slugs = (list) => list.map((item) => item.slug);
const countOf = (html, re) => (html.match(re) || []).length;
// The text of workspace.js from `start` up to (not including) `end`.
const cutSource = (start, end) =>
  workspaceSrc.slice(workspaceSrc.indexOf(start), workspaceSrc.indexOf(end));
// classList stand-in that remembers toggle() calls; `co(name)` reads one back.
function toggleClasses() {
  return {
    _c: {},
    toggle(name, on) {
      this._c[name] = !!on;
    },
    co(name) {
      return !!this._c[name];
    },
  };
}
// The NaotaSessions store fake: records new/open calls.
function fakeSessions(current) {
  return {
    _cur: current,
    _goi: [],
    current() {
      return this._cur;
    },
    new() {
      this._goi.push('new');
      this._cur = null;
    },
    open(id) {
      this._goi.push('open:' + id);
      this._cur = id;
    },
  };
}
function runInSandbox(code, sandbox) {
  vm.createContext(sandbox);
  vm.runInContext(code, sandbox);
  return sandbox;
}

// ================================================================ ordering and filtering
{
  const workflows = [
    { slug: 'a', name: 'Bản tin', last_run_at: 0 },
    { slug: 'b', name: 'Viết bài', last_run_at: 50 },
    { slug: 'c', name: 'Ads', last_run_at: 99 },
    { slug: 'd', name: 'Zalo', last_run_at: 0 },
  ];
  check(
    'workflows sort by latest run, never-run ones after',
    slugs(W.sapXep(workflows, 'last_run_at')).join(',') === 'c,b,a,d',
  );
  const assistants = [
    { slug: 'x', name: 'Người viết', last_chat_at: 0 },
    { slug: 'y', name: 'Naota', last_chat_at: 3 },
  ];
  check(
    'assistants sort by latest chat',
    slugs(W.sapXep(assistants, 'last_chat_at')).join(',') === 'y,x',
  );

  const people = [
    { slug: 'a', name: 'Người viết', role: 'viết', group: 'Marketing' },
    { slug: 'b', name: 'Kế toán', role: 'sổ sách', group: 'Finance' },
  ];
  check('search ignores Vietnamese marks', slugs(W.loc(people, 'nguoi viet', '')).join() === 'a');
  check('filter by group', slugs(W.loc(people, '', 'Finance')).join() === 'b');
}

// ================================================================ groups in the "All" view
// Asked for: several agents gathered into groups, like project folders on the Chat page.
{
  const members = [
    { slug: 'a', name: 'A', group: 'Marketing' },
    { slug: 'b', name: 'B', group: 'Chung' },
    { slug: 'c', name: 'C', group: 'Finance', pinned: true },
    { slug: 'd', name: 'D' }, // no group declared, so it lands in Chung
    { slug: 'e', name: 'E', group: 'Ăn uống' },
    { slug: 'f', name: 'F', group: 'Marketing' },
  ];
  const blocks = W.gomNhom(members, '');
  const groupNames = (list) => list.map((block) => block.nhom).join('|');
  check(
    'the Pinned block comes first',
    blocks[0].ghim === true && slugs(blocks[0].items).join() === 'c',
  );
  check(
    "one block per group, sorted by Vietnamese name, 'Chung' last",
    groupNames(blocks.slice(1)) === 'Ăn uống|Marketing|Chung',
    groupNames(blocks),
  );
  check(
    'group blocks carry theoNhom (a foldable title)',
    blocks.slice(1).every((block) => block.theoNhom === true),
  );
  check('members without a group fall into Chung', slugs(blocks[3].items).join() === 'b,d');
  check('order inside a group is kept', slugs(blocks[2].items).join() === 'a,f');

  // Filtering ONE group: no group split any more, only Pinned + the rest.
  const marketingOnly = W.gomNhom(
    members.filter((m) => (m.group || 'Chung') === 'Marketing'),
    'Marketing',
  );
  check(
    'one group filtered gives one block with no group title',
    marketingOnly.length === 1 &&
      marketingOnly[0].theoNhom === false &&
      marketingOnly[0].tieuDe === false,
  );
  check('nothing in, nothing out', W.gomNhom([], '').length === 0);

  // Assistants WAITING FOR YOU get their own block above even the pinned one, each listed once.
  const waiting = W.gomNhom(members, '*', [], (m) => m.slug === 'c' || m.slug === 'f');
  check(
    'the Waiting for you block is first, above pinned, and not repeated below',
    waiting[0].can === true &&
      slugs(waiting[0].items).join() === 'c,f' &&
      !waiting.some((block) => block.ghim) &&
      slugs(waiting[1].items).join() === 'a,b,d,e' &&
      waiting[1].tieuDe === true,
    JSON.stringify(waiting),
  );
  check(
    'nobody waiting, no Waiting block',
    !W.gomNhom(members, '*', [], () => false).some((block) => block.can),
  );

  // An EMPTY group (just made with "+ New group") still gets a block of 0, in name order.
  const withEmpty = W.gomNhom(members, '', ['Bán hàng', 'Marketing', 'Chung']);
  const sizes = (list) => list.map((block) => block.nhom + ':' + block.items.length).join('|');
  check(
    "an empty group becomes a block of 0 in name order; a real group or 'Chung' named again is skipped",
    sizes(withEmpty.slice(1)) === 'Ăn uống:1|Bán hàng:0|Marketing:2|Chung:2',
    sizes(withEmpty),
  );
  const title = W.nhomHtml('Marketing', 2, true);
  check(
    'group title: fold button, name, member count, manage button, folded class when folded',
    [
      'ws-grp-tog',
      'Marketing',
      'ws-grp-n">2<',
      'data-gmore',
      'ws-grp thu',
      'aria-expanded="false"',
    ].every((part) => title.includes(part)),
  );
}

// ================================================================ workflow progress from wf_event
const progress = W.tienDoMoi(3);
W.apDung(progress, { type: 'step_start', i: 0, agent: 'A' });
check(
  'step_start: step 0 is in progress',
  progress.buoc[0].trang_thai === 'dang' && progress.hien_tai === 0,
);
W.apDung(progress, { type: 'step_done', i: 0 });
W.apDung(progress, { type: 'step_start', i: 1, agent: 'B' });
check(
  'step_done: done, step 1 starts',
  progress.buoc[0].trang_thai === 'xong' && progress.buoc[1].trang_thai === 'dang',
);
W.apDung(progress, { type: 'wait_user', node: 'dang', task_id: 'tk', code: 'AB' });
check(
  'wait_user: waiting for approval, code kept',
  progress.cho_duyet && progress.cho_duyet.code === 'AB' && progress.trang_thai === 'cho',
);
W.apDung(progress, { type: 'done' });
check(
  'done: every step done',
  progress.trang_thai === 'xong' && progress.buoc.every((step) => step.trang_thai === 'xong'),
);
{
  const crashed = W.tienDoMoi(2);
  W.apDung(crashed, { type: 'step_start', i: 0, agent: 'A' });
  W.apDung(crashed, { type: 'error', content: 'chết' });
  check(
    'error: the running step turns into an error',
    crashed.trang_thai === 'loi' && crashed.buoc[0].trang_thai === 'loi',
  );
}
check('percent', W.phanTram(W.tienDoMoi(4)) === 0 && W.phanTram(progress) === 100);

// ---- a FAILED step is never drawn as a green tick ----
// Seen for real: the right column showed all 7 steps "Done" for a run that died midway, because
// step_error only wrote the message into .loi and a later step_done/done overwrote the state.
{
  const run = W.tienDoMoi(2);
  W.apDung(run, { type: 'step_start', i: 0, agent: 'A' });
  W.apDung(run, { type: 'step_error', i: 0, content: 'engine chết' });
  check(
    'step_error: the step becomes an ERROR, not still running',
    run.buoc[0].trang_thai === 'loi' && run.buoc[0].loi === 'engine chết',
  );
  W.apDung(run, { type: 'step_done', i: 0 });
  check(
    'CANARY: a later step_done does NOT turn the failed step into done',
    run.buoc[0].trang_thai === 'loi',
  );
  W.apDung(run, { type: 'done' });
  check(
    'CANARY: done does NOT wipe the failure mark either',
    run.buoc[0].trang_thai === 'loi' && run.buoc[1].trang_thai === 'xong',
  );

  // An error that names its step marks THAT step, not whichever one is running.
  const named = W.tienDoMoi(3);
  W.apDung(named, { type: 'step_start', i: 0, agent: 'A' });
  W.apDung(named, { type: 'step_done', i: 0 });
  W.apDung(named, { type: 'step_start', i: 1, agent: 'B' });
  W.apDung(named, { type: 'error', i: 1, agent: 'B', content: 'Hết lượt gói Claude.' });
  check(
    'an error with i marks exactly that step',
    named.buoc[1].trang_thai === 'loi' &&
      named.buoc[1].loi === 'Hết lượt gói Claude.' &&
      named.buoc[0].trang_thai === 'xong' &&
      named.buoc[2].trang_thai === 'cho',
  );
}

// ---- the SPINNING icon on the row of a running workflow ----
// Every row used to wear a still icon, so after pressing Run nothing on the left showed which one was
// going. The state is read straight from S.tienDo rather than a separate flag: a flag must be cleared
// on all three exits (done, error, waiting for approval), and missing one leaves it spinning forever.
{
  const S = W.state();
  S.sessionCuaPhien = { s1: 'viet-bai' };
  S.tienDo = { s1: W.tienDoMoi(2) };
  check('not started, not spinning', W.dangChay('viet-bai') === false);
  W.apDung(S.tienDo.s1, { type: 'step_start', i: 0, agent: 'A' });
  check('running, spinning', W.dangChay('viet-bai') === true);
  check('ANOTHER workflow does not catch the spin', W.dangChay('ban-tin') === false);
  W.apDung(S.tienDo.s1, { type: 'wait_user', node: 'x', code: 'AB' });
  check('waiting for approval stops the spin', W.dangChay('viet-bai') === false);
  W.apDung(S.tienDo.s1, { type: 'step_start', i: 1, agent: 'B' });
  W.apDung(S.tienDo.s1, { type: 'error', content: 'chết' });
  check('an error stops the spin', W.dangChay('viet-bai') === false);
  S.tienDo = { s1: W.tienDoMoi(1) };
  W.apDung(S.tienDo.s1, { type: 'step_start', i: 0, agent: 'A' });
  W.apDung(S.tienDo.s1, { type: 'done' });
  check('finishing stops the spin', W.dangChay('viet-bai') === false);
  S.sessionCuaPhien = {};
  S.tienDo = {};
}

// ================================================================ left and right column, run for real
// Three behaviours here cannot be seen by reading code: the group filter is a bar (no <select>), the
// search box only opens from its button, and switching the right tab must HAND BACK the Vault tree
// (there is one such node; forgetting to return it strips the Vault panel off the main screen and
// the Chat page alike).
{
  const columnsCode =
    cutSource('  // ---------- ô tìm thu gọn ----------', '  function chonMacDinh(') +
    // roi() calls into the block that hands the chat back to the main brain.
    cutSource(
      '  // ---------- trả khung chat về bộ não chính',
      '  // ---------- phiên ----------',
    ) +
    workspaceSrc.slice(
      workspaceSrc.indexOf('  function roi() {'),
      workspaceSrc.indexOf('\n  window.NaotaWorkspace ='),
    );

  function fakeNode() {
    return {
      innerHTML: '',
      textContent: '',
      value: '',
      hidden: true,
      dataset: {},
      _attrs: {},
      _focus: 0,
      scrollTop: 0,
      classList: toggleClasses(),
      setAttribute(name, value) {
        this._attrs[name] = value;
      },
      focus() {
        this._focus++;
      },
      // veDanhSach looks up the "Show more" button it just drew. Hand back a node only when the
      // HTML really has that id, so the paging case can click it.
      querySelector(selector) {
        if (selector !== '#wsMore' || this.innerHTML.indexOf('id="wsMore"') === -1) return null;
        if (!this._more) this._more = fakeNode();
        return this._more;
      },
      querySelectorAll() {
        return [];
      },
    };
  }
  const NODE_IDS = [
    '#wsGroup',
    '#wsNew',
    '#wsImport',
    '#wsList',
    '#wsSearch',
    '#wsSearchBtn',
    '#wsRightJobs',
    '#wsRightHistory',
    '#wsPage',
  ];
  const nodes = Object.fromEntries(NODE_IDS.map((id) => [id, fakeNode()]));
  const RIGHT_TABS = ['cai', 'lichsu', 'viec'];
  const tabs = RIGHT_TABS.map((name) => ({ dataset: { rtab: name }, classList: toggleClasses() }));
  const panes = RIGHT_TABS.map((name) => ({
    dataset: { rpane: name },
    classList: toggleClasses(),
  }));
  const pageEl = {
    querySelector: (selector) => nodes[selector] || null,
    querySelectorAll: (selector) => {
      if (selector === '[data-rtab]') return tabs;
      if (selector === '[data-rpane]') return panes;
      return [];
    },
  };
  const roster = [
    { slug: 'a', name: 'Người viết', role: 'viết', group: 'Marketing' },
    { slug: 'b', name: 'Kế toán', role: 'sổ sách', group: 'Finance' },
    { slug: 'c', name: 'Chạy ads', role: 'ads', group: 'Marketing' },
  ];
  const calls = [];
  const stored = {};
  const ctx = {
    // TRANG (page size of the left list) is declared at the top of the module, outside the cut.
    TRANG: 20,
    S: {
      loai: 'agent',
      q: '',
      nhom: '',
      chon: { agent: 'a' },
      el: pageEl,
      tienDo: {},
      sessionCuaPhien: {},
      tabPhai: 'cai',
      hien: 20,
      lanChay: {},
    },
    danhSach: () => roster,
    loc: W.loc,
    cacBuoc: () => [],
    dangChon: () => roster[0],
    // The group helpers live at the top of the module too: borrow the real ones through W, with
    // nothing folded so the list draws in full.
    gomNhom: W.gomNhom,
    nhomHtml: W.nhomHtml,
    daThu: () => false,
    nhomCua: (item) => String((item && item.group) || '').trim() || 'Chung',
    NHOM_MD: 'Chung',
    brain: () => 'brain',
    // Agent tags as well.
    tagsCua: W.tagsCua,
    tagCap: W.tagCap,
    laKhoa: W.laKhoa,
    demTag: W.demTag,
    coTag: W.coTag,
    khoaTag: W.khoaTag,
    dongChonTag: W.dongChonTag,
    TAG_NONE: W.TAG_NONE,
    TAG_AUTO: W.TAG_AUTO,
    laLocGia: W.laLocGia,
    autoBat: W.autoBat,
    TAB_PHAI: RIGHT_TABS.slice(),
    luuChon() {},
    moPhien() {},
    heptLai: () => false,
    chatReady() {},
    active: true,
    opening: 0,
    // daTai (the list arrived at least once) and the "Loading..." line are outside the cut.
    daTai: true,
    dangTaiHtml: (key) => '<div class="pg-loading">' + key + '</div>',
    // The avatar strip's name card, the unread pill, the muted mark and the unread dots on the filter
    // button and right-hand tabs are all drawn by helpers outside the cut.
    anTheMini() {},
    hienTheMini() {},
    chuaDoc: () => 0,
    tinHtml: () => '',
    soTinHtml: () => '',
    drawFilterUnread() {},
    drawTabUnread() {},
    tabDotHtml: () => '',
    drawRtabDots() {},
    rtabDotHtml: () => '',
    esc: (value) => String(value == null ? '' : value),
    t: (key) => key,
    ic: () => '<svg></svg>',
    avatar: () => '<i></i>',
    localStorage: {
      getItem: (key) => (key in stored ? stored[key] : null),
      setItem(key, value) {
        stored[key] = String(value);
      },
    },
    document: { getElementById: () => null },
    window: {
      // The tag bar and picker markup are shared with the Teams page.
      NaotaTagPicker: require(path.join(REPO, 'dashboard', 'tag-picker.js')),
      NaotaVaultPanel: {
        borrow(host) {
          calls.push('borrow');
          ctx._into = host;
          return true;
        },
        giveBack() {
          calls.push('giveBack');
        },
      },
      // The Jobs tab: remember which assistant it was mounted for.
      NaotaAgentJobs: {
        mount(host, opts) {
          calls.push('jobs:' + opts.slug);
          ctx._jobsInto = host;
          return { destroy() {} };
        },
      },
      NaotaSessions: fakeSessions(null),
      addEventListener() {},
      removeEventListener() {},
    },
  };
  runInSandbox(columnsCode, ctx);
  const listHtml = () => nodes['#wsList'].innerHTML;
  const barHtml = () => nodes['#wsGroup'].innerHTML;

  // ---- the group picker is a bar with a floating panel, shaped like the Chat page's project bar ----
  // GROUPS are for workflows only now; agents use tags (checked right after).
  // Before the first list arrives the column says Loading, not "nothing here".
  ctx.daTai = false;
  const realList = ctx.danhSach;
  ctx.danhSach = () => [];
  ctx.veDanhSach();
  check(
    'before the list arrives the left column says loading, not empty',
    listHtml().includes('ws.loading_list') && !listHtml().includes('ws.empty'),
  );
  ctx.daTai = true;
  ctx.veDanhSach();
  check('only a list that arrived and is empty says empty', listHtml().includes('ws.empty'));
  ctx.danhSach = realList;
  ctx.S.loai = 'workflow';
  ctx.veTrai();
  {
    const bar = barHtml();
    check(
      'the group bar uses the project bar class cs-proj-cur, no <select>/<option>',
      bar.includes('cs-proj-cur') && !bar.includes('<option') && !/ws-group-chip/.test(bar),
    );
    check(
      'by default it shows All groups, with no clear button',
      bar.includes('ws.all_groups') && !bar.includes('cs-proj-x'),
    );
    check('a new-group button sits next to it', bar.includes('cs-proj-add'));
  }
  check('the picker starts on All', ctx.S.nhom === '');
  {
    // "All": the list is split by GROUP with titles, Finance before Marketing.
    const html = listHtml();
    const financeAt = html.indexOf('data-nhom="Finance"');
    const marketingAt = html.indexOf('data-nhom="Marketing"');
    check(
      'All shows group titles for Finance and Marketing',
      html.includes('data-nhom="Finance"') &&
        html.includes('data-nhom="Marketing"') &&
        financeAt < marketingAt,
    );
    check('a group title stands before its members', marketingAt < html.indexOf('Người viết'));
  }
  ctx.chonNhom('Finance');
  check(
    'picking a group filters to it',
    ctx.S.nhom === 'Finance' &&
      listHtml().includes('Kế toán') &&
      !listHtml().includes('Người viết'),
  );
  check(
    'while filtered the bar shows the group name and a clear button',
    barHtml().includes('Finance') && barHtml().includes('cs-proj-x'),
  );
  ctx.S.nhom = '';
  ctx.S.loai = 'agent';
  ctx.veTrai();

  // ---- agent TAGS ----
  {
    const bar = barHtml();
    const html = listHtml();
    check(
      'agents: the filter bar shows All agents, no create-group/tag button',
      bar.includes('ws.tag_all') && !bar.includes('cs-proj-add') && !bar.includes('cs-proj-x'),
    );
    check(
      'agents: no titles per tag (an agent with two tags would show twice)',
      !html.includes('data-nhom='),
    );
    // Tags sit on the card as chips on the line under the name, with the full list in the tooltip.
    check(
      'agent card: tag chips on the line under the name, full list in the tooltip',
      /<\/strong><\/span><span class="ws-item-sub"><span class="ws-tags"[^>]*><span class="ws-tag" title="Marketing">/.test(
        html,
      ) && /title="[^"]*ws\.tags_aria: /.test(html),
      html.slice(0, 300),
    );
  }
  roster[0].tags = ['Marketing', 'Viết nội dung'];
  roster[1].tags = [];
  roster[2].tags = ['marketing'];
  ctx.veTrai();
  check(
    'agent card: an assistant without tags gets no empty sub line',
    listHtml().includes('Kế toán</strong></span>') &&
      !listHtml().includes('Kế toán</strong></span><span class="ws-item-sub">') &&
      listHtml().includes('Người viết</strong></span><span class="ws-item-sub">'),
  );
  {
    const fourTags = { tags: ['A', 'B', 'C', 'D'] };
    check(
      'agent card: at most two chips on the card, the rest folded into +n',
      countOf(W.chipTagHtml(fourTags, 2), /class="ws-tag"/g) === 2 &&
        /ws-tag-more" title="C, D"/.test(W.chipTagHtml(fourTags, 2)),
    );
  }
  check(
    'an agent with several tags shows exactly ONCE under All',
    countOf(listHtml(), /<strong>Người viết<\/strong>/g) === 1,
  );
  ctx.chonNhom('Marketing');
  check(
    'one tag filtered: case does not matter, agents without it are left out',
    listHtml().includes('Người viết') &&
      listHtml().includes('Chạy ads') &&
      !listHtml().includes('Kế toán'),
  );
  ctx.chonNhom('Viết nội dung');
  check(
    'an agent with several tags shows under EACH matching tag',
    listHtml().includes('Người viết') && !listHtml().includes('Chạy ads'),
  );
  ctx.chonNhom(W.TAG_NONE);
  check(
    'the Untagged filter keeps only agents without tags',
    listHtml().includes('Kế toán') &&
      !listHtml().includes('Người viết') &&
      barHtml().includes('ws.tag_none'),
  );
  ctx.S.q = 'viet noi';
  ctx.chonNhom('');
  check(
    'search by tag name (no marks) works alongside the filter',
    listHtml().includes('Người viết') && !listHtml().includes('Kế toán'),
  );
  ctx.S.q = '';
  {
    const tally = W.demTag(roster);
    check(
      'demTag counts agents per tag and the untagged ones',
      JSON.stringify(tally.tags.map((tag) => [tag.ten, tag.n])) ===
        JSON.stringify([
          ['Marketing', 2],
          ['Viết nội dung', 1],
        ]) && W.demTag(roster).khong === 1,
    );
  }
  ctx.S.nhom = 'Tag-da-bi-xoa';
  ctx.veTrai();
  check(
    'a filtered tag nobody carries any more (renamed/removed elsewhere) falls back to All',
    ctx.S.nhom === '',
  );

  // Review round 1, R2: tag names are typed by people; "__proto__" and "constructor" are valid names.
  {
    const oddTags = [
      { slug: 'x', tags: ['Marketing', '__proto__', 'constructor'] },
      { slug: 'y', tags: ['constructor'] },
    ];
    let tally = null;
    let thrown = '';
    try {
      tally = W.demTag(oddTags);
    } catch (err) {
      thrown = err.message;
    }
    const tagged = (name, n) => tally.tags.some((tag) => tag.ten === name && tag.n === n);
    check(
      'R2 demTag counts __proto__ and constructor without throwing',
      tally && tagged('__proto__', 1) && tagged('constructor', 2),
      thrown,
    );
    const rows = W.dongChonTag(oddTags[1], oddTags);
    check(
      'R2 picker: the tick sits right for special names (y only has constructor)',
      rows
        .filter((row) => row.on)
        .map((row) => row.ten)
        .join() === 'constructor' && rows.some((row) => row.ten === '__proto__' && !row.on),
    );
  }
  check('R2 the prototype is untouched', {}.n === undefined && Object.prototype.n === undefined);
  {
    const sameKey = [
      { slug: 'a', tags: ['Straße'], tag_keys: ['strasse'] },
      { slug: 'b', tags: ['STRASSE'], tag_keys: ['strasse'] },
    ];
    check(
      "R3 filter by host key: 'strasse' gathers Straße and STRASSE",
      W.loc(sameKey, '', 'STRASSE', true).length === 2,
    );
  }
  {
    const chips = W.chipTagHtml({ tags: ['<img src=x onerror="a()">', 'B', 'C', 'D', 'E'] });
    check(
      'tag chips escape what people typed (no XSS)',
      chips.includes('&lt;img') && !chips.includes('<img'),
    );
    check(
      'at most 3 tag chips, the rest folded into +n',
      countOf(chips, /class="ws-tag"/g) === 3 && chips.includes('ws-tag-more'),
    );
  }
  for (const member of roster) delete member.tags;
  ctx.S.nhom = '';
  ctx.veTrai();

  // ---- the row of a RUNNING workflow wears a spinning icon ----
  ctx.S.loai = 'workflow';
  ctx.S.chon.workflow = 'a';
  ctx.S.sessionCuaPhien = { s1: 'a' };
  ctx.S.tienDo = { s1: W.apDung(W.tienDoMoi(2), { type: 'step_start', i: 0, agent: 'X' }) };
  ctx.ic = (name, opts) =>
    '<svg data-ic="' + name + '" class="' + ((opts && opts.cls) || '') + '"></svg>';
  ctx.veDanhSach();
  check('the running workflow row has the ic-spin class', /ic-spin/.test(listHtml()));
  check('OTHER workflow rows keep a still icon', countOf(listHtml(), /ic-spin/g) === 1);
  // A spinning icon alone is not enough: reduced motion and screen readers never see it spin.
  check('running is also said IN WORDS on the sub line', countOf(listHtml(), /ws\.running/g) === 1);
  W.apDung(ctx.S.tienDo.s1, { type: 'done' });
  ctx.veDanhSach();
  check('once finished, a redraw has no spin', !/ic-spin/.test(listHtml()));
  ctx.S.loai = 'agent';
  ctx.S.tienDo = {};
  ctx.S.sessionCuaPhien = {};

  // ---- the search box: the magnifier opens it, an empty box folds itself ----
  ctx.noiODoTim(pageEl);
  const searchBox = nodes['#wsSearch'];
  const searchBtn = nodes['#wsSearchBtn'];
  const typeSearch = (text) => {
    searchBox.value = text;
    searchBox.oninput({ target: searchBox });
  };
  check('the search box starts closed', searchBox.hidden === true);
  searchBtn.onclick();
  check(
    'the button opens the box and puts the caret in it',
    searchBox.hidden === false &&
      searchBox._focus === 1 &&
      searchBtn._attrs['aria-expanded'] === 'true',
  );
  typeSearch('ke toan');
  check(
    'typing filters as before',
    ctx.S.nhom === '' && listHtml().includes('Kế toán') && !listHtml().includes('Người viết'),
  );
  searchBox.onblur();
  check('losing focus with text left does NOT fold it', searchBox.hidden === false);
  searchBox.value = '';
  searchBox.onblur();
  check('losing focus while empty folds it', searchBox.hidden === true);
  searchBtn.onclick();
  typeSearch('ke toan');
  {
    let prevented = 0;
    searchBox.onkeydown({
      key: 'Escape',
      preventDefault() {
        prevented++;
      },
      stopPropagation() {},
    });
    check(
      'Esc clears the text, brings the whole list back and folds the box',
      prevented === 1 &&
        searchBox.value === '' &&
        ctx.S.q === '' &&
        searchBox.hidden === true &&
        listHtml().includes('Người viết'),
    );
  }

  // ---- right-hand tabs: Jobs replaced Folder; this page no longer borrows the Vault tree ----
  const lastCall = () => calls[calls.length - 1];
  check(
    'CANARY: Jobs is not mounted before its tab is opened',
    calls.filter((c) => c.indexOf('jobs:') === 0).length === 0,
  );
  ctx.chonTabPhai('viec');
  check(
    'opening Jobs mounts it for the right assistant, without borrowing the Vault tree',
    lastCall() === 'jobs:a' &&
      ctx._jobsInto === nodes['#wsRightJobs'] &&
      calls.indexOf('borrow') < 0,
    calls,
  );
  check(
    'the Jobs pane is on, Settings off',
    panes[2].classList.co('on') && !panes[0].classList.co('on') && tabs[2].classList.co('active'),
  );
  check('the current tab is remembered', stored['naota_ws_rtab'] === 'viec');
  ctx.chonTabPhai('cai');
  check('CANARY: back to Settings HANDS BACK the Vault tree', lastCall() === 'giveBack');
  // HISTORY is the third tab, and it does not hold on to the Vault tree either.
  ctx.chonTabPhai('lichsu');
  check(
    'History is its own tab, no longer under the Settings pane',
    panes[1].classList.co('on') && !panes[0].classList.co('on') && tabs[1].classList.co('active'),
  );
  check('CANARY: opening History also HANDS BACK the Vault tree', lastCall() === 'giveBack');
  check('the History tab is remembered', stored['naota_ws_rtab'] === 'lichsu');
  ctx.chonTabPhai('tab-la-hoac');
  check('an unknown tab falls back to Settings', ctx.S.tabPhai === 'cai');
  ctx.chonTabPhai('viec');
  ctx.roi();
  check('CANARY: leaving the page HANDS BACK the Vault tree', lastCall() === 'giveBack');

  // ---- leaving the page CLEARS the search text ----
  // S.q lives at module level while the box dies with the page's DOM. Keeping the text means coming
  // back to a filtered list behind an empty, folded box: collaborators gone with no explanation.
  ctx.S.q = 'ke toan';
  ctx.veDanhSach();
  check(
    'CANARY: while filtered the list really is missing people',
    !listHtml().includes('Người viết'),
  );
  ctx.roi();
  check('leaving clears the search text', ctx.S.q === '');
  ctx.veDanhSach();
  check('coming back shows the full list again', listHtml().includes('Người viết'));

  // ---- a PINNED row must be recognisable ----
  // Seen before: pinned, yet the list looked unpinned. The pin mark sat inside the name's <strong>,
  // which clips with an ellipsis, so a slightly long name pushed the mark out of sight.
  roster[1].pinned = true;
  ctx.veDanhSach();
  {
    const html = listHtml();
    check('a pinned row has its own class', /ws-item-wrap ghim/.test(html));
    // No pin mark is drawn any more (people read the pin next to the hand icon as "pin the hand").
    // A pinned card sits under the "Pinned" label with a coloured left edge, which is enough.
    check(
      'pinned: no separate pin mark, the pinned card sits under the Pinned label',
      !html.includes('ws-item-pin') &&
        html.indexOf('ws.grp_pinned') < html.indexOf('ws-item-wrap ghim'),
    );
    check(
      'CANARY: the pin mark is no longer inside <strong>',
      !/<strong>[^<]*<span class="ws-item-pin"/.test(html),
    );
    // Under All, the unpinned part is split by GROUP rather than one "Rest" block; the "Rest" label
    // only appears when ONE group is filtered and something is pinned above. Agents have no groups:
    // one Pinned block, then one Rest block.
    check(
      'agents: a Pinned label, then the rest as one block (no split by tag)',
      html.includes('ws.grp_pinned') &&
        html.includes('ws.grp_rest') &&
        !html.includes('data-nhom='),
    );
  }
  ctx.S.loai = 'workflow';
  ctx.veDanhSach();
  {
    const html = listHtml();
    check(
      'workflows: a Pinned label, the rest split by group (no Rest label)',
      html.includes('ws.grp_pinned') &&
        !html.includes('ws.grp_rest') &&
        html.includes('data-nhom="Marketing"'),
    );
  }
  ctx.S.loai = 'agent';
  ctx.veDanhSach();
  ctx.S.nhom = 'Finance';
  ctx.veDanhSach();
  check(
    'one group filtered with something pinned still has the Rest label, no group titles',
    listHtml().includes('ws.grp_pinned') === (roster[1].group === 'Finance') &&
      !listHtml().includes('data-nhom='),
  );
  ctx.S.nhom = '';
  ctx.veDanhSach();
  roster[1].pinned = false;
  ctx.veDanhSach();
  check(
    'nothing pinned adds no extra labels',
    !listHtml().includes('ws.grp_pinned') && !listHtml().includes('ws.grp_rest'),
  );

  // ---- left list paging: 20 rows, Show more adds 20 ----
  const savedRoster = roster.slice();
  roster.length = 0;
  for (let i = 0; i < 45; i++)
    roster.push({ slug: 't' + i, name: 'Tro ly ' + i, role: 'r', group: 'Chung' });
  ctx.S.hien = 20;
  ctx.veDanhSach();
  const rowCount = () => countOf(listHtml(), /data-slug="/g);
  check('only the first 20 rows are drawn', rowCount() === 20);
  check(
    'with more behind, there is a Show more button',
    listHtml().includes('id="wsMore"') && listHtml().includes('sess.more'),
  );
  nodes['#wsList']._more.onclick();
  check('Show more adds 20 rows', rowCount() === 40 && ctx.S.hien === 40);
  nodes['#wsList']._more.onclick();
  check(
    'once all are shown the Show more button goes',
    rowCount() === 45 && !listHtml().includes('id="wsMore"'),
  );
  typeSearch('Tro ly 4');
  check('CANARY: typing a search goes back to the FIRST page', ctx.S.hien === 20);
  typeSearch('');
  roster.length = 0;
  savedRoster.forEach((member) => roster.push(member));
  ctx.S.hien = 20;
}

// ================================================================ the START screen with no collaborators
// Seen for real: a brain with no assistant and no workflow left the middle column with one line of
// text and nothing to click, and "Retry" after a failed load wiped the error without reloading what
// failed. Now the chat slot holds two create buttons, and Retry reloads the LIST.
{
  const startCode = cutSource('  function veLoi(msg) {', '  function thuGonCaiDat() {');
  const buttons = {}; // child buttons fished out of the frame, kept so they can be clicked
  const buttonFor = (selector) => (buttons[selector] = buttons[selector] || { onclick: null });
  const startFrame = { innerHTML: '', hidden: true, querySelector: buttonFor };
  const identity = { innerHTML: '', querySelector: buttonFor };
  const mainArea = { classList: toggleClasses() };
  const nodes = { '#wsIdentity': identity, '#wsOnboard': startFrame, '.ws-main': mainArea };
  const created = [];
  const ctx = {
    S: {
      loai: 'agent',
      agents: [],
      workflows: [],
      chon: {},
      el: { querySelector: (selector) => nodes[selector] || null },
    },
    daTai: true,
    active: true,
    danhSach: () => (ctx.S.loai === 'agent' ? ctx.S.agents : ctx.S.workflows),
    taoMoi: (kind) => created.push(kind),
    dangChon: () => null,
    taiDanhSach: async () => {},
    veTrai() {},
    chonMacDinh() {},
    cacBuoc: () => [],
    avatar: () => '<i></i>',
    esc: (value) => String(value == null ? '' : value),
    t: (key) => key,
    ic: (name) => '<svg data-ic="' + name + '"></svg>',
    // The (i) helpers live outside the cut.
    infoBtn: () => '',
    infoBody: (html) => '<div class="info-body">' + html + '</div>',
    document: { getElementById: () => null },
    window: { addEventListener() {}, removeEventListener() {} },
  };
  runInSandbox(startCode, ctx);

  ctx.veGiua(null, 'ws.none_yet');
  check(
    'an empty list shows the start screen instead of the chat',
    startFrame.hidden === false && mainArea.classList.co('onboard-on'),
  );
  check(
    'the start screen offers BOTH create buttons',
    /id="wsObAgent"/.test(startFrame.innerHTML) &&
      /id="wsObWf"/.test(startFrame.innerHTML) &&
      startFrame.innerHTML.includes('ws.new_agent') &&
      startFrame.innerHTML.includes('ws.new_workflow'),
  );
  check(
    'with nothing at all it greets a new brain',
    startFrame.innerHTML.includes('ws.start_title'),
  );
  buttons['#wsObAgent'].onclick();
  buttons['#wsObWf'].onclick();
  check('each button opens the creator of its own kind', created.join(',') === 'agent,workflow');

  ctx.veGiua({ slug: 'a', name: 'Người viết', role: 'viết', group: 'Marketing' });
  check(
    'once a collaborator is chosen the start screen goes and the chat comes back',
    startFrame.hidden === true &&
      !mainArea.classList.co('onboard-on') &&
      startFrame.innerHTML === '',
  );

  // Only the CURRENT tab is empty (assistants yes, workflows no): still buttons, naming what is missing.
  ctx.S.agents = [{ slug: 'a', name: 'Người viết' }];
  ctx.S.loai = 'workflow';
  ctx.veGiua(null, 'ws.none_yet');
  check(
    'an empty Workflows tab says workflows are missing',
    startFrame.hidden === false &&
      startFrame.innerHTML.includes('ws.start_no_workflow') &&
      !startFrame.innerHTML.includes('ws.start_title'),
  );

  // A FAILED load also leaves the arrays empty, but that is a network error, not a fresh brain.
  ctx.daTai = false;
  ctx.S.agents = [];
  ctx.S.workflows = [];
  ctx.S.loai = 'agent';
  ctx.veGiua(null);
  check(
    "CANARY: a failed list load does NOT claim 'no collaborators yet'",
    startFrame.hidden === true,
  );

  // Retry reloads the LIST before opening a session, not just the session.
  ctx.veLoi('ws.err_list');
  check('Retry calls lamLai (reload the list)', buttons['#wsRetry'].onclick === ctx.lamLai);
  check(
    'the list-load error differs from the open-chat error',
    identity.innerHTML.includes('ws.err_list'),
  );
}
check(
  'the start-screen frame is already in the middle column',
  workspaceSrc.includes('id="wsOnboard"'),
);
check(
  'a failed list load says it is the LIST that failed',
  workspaceSrc.includes('veLoi(t("ws.err_list"))'),
);
check(
  'the start screen HIDES the borrowed chat',
  /\.ws-main\.onboard-on > \.ws-slot \{ display: none; \}/.test(consoleCss) &&
    /\.ws-onboard\[hidden\]/.test(consoleCss),
);
check(
  'the start-screen words exist in both languages',
  [
    'ws.start_title',
    'ws.start_no_agent',
    'ws.start_no_workflow',
    'ws.start_desc',
    'ws.err_list',
  ].every((key) => vi[key] && en[key]),
);

// Building the frame: the box is SEEDED from S.q, and the magnifier points at it with aria-controls.
// render() is outside the cuts above, so this is read from the source.
check(
  'the search box is seeded from S.q',
  workspaceSrc.includes('(S.q ? "" : " hidden")') && workspaceSrc.includes('esc(S.q)'),
);
check(
  'the magnifier has aria-controls pointing at the box',
  workspaceSrc.includes('aria-controls="wsSearch"'),
);

// ================================================================ wiring
const appJs = readDashboard('app.js');
check(
  'app.js forwards wf_event to NaotaWorkspace',
  /data\.type === "wf_event"/.test(appJs) && /NaotaWorkspace\.onWfEvent\(/.test(appJs),
);
{
  const indexHtml = readDashboard('index.html');
  // Look for the path "/static/<name>.js", not the bare name: bare names also appear in dozens of
  // comment lines higher up, and comparing positions would compare against a comment.
  const loadedAt = (name) => indexHtml.indexOf('/static/' + name + '.js');
  check(
    'index.html loads workspace.js after studio.js and before console.js',
    loadedAt('studio') > 0 &&
      loadedAt('studio') < loadedAt('workspace') &&
      loadedAt('workspace') < loadedAt('console'),
  );
}
const consoleJs = readDashboard('console.js');
check(
  'console.js has renderWorkspace borrowing the chat',
  /function renderWorkspace\(el\)/.test(consoleJs) &&
    /NaotaWorkspace\.render\(el, \{ borrow: _borrowChatNodes \}\)/.test(consoleJs),
);
{
  const studioJs = readDashboard('studio.js');
  check(
    'studio.js editAgent takes host + onSaved',
    /function editAgent\(a, opts\)/.test(studioJs) &&
      /opts\.host/.test(studioJs) &&
      /opts\.onSaved/.test(studioJs),
  );
  // Studio's run panel: a step that reported an error stops its OWN spinner. Only step_done used to
  // replace .rs-spin, and a failed step never gets one (the server stops at once), so it span forever.
  const errorBranch = studioJs.slice(
    studioJs.indexOf('d.type === "step_error"'),
    studioJs.indexOf('d.type === "step_model"'),
  );
  check(
    'studio.js: step_error swaps .rs-spin for a failure mark',
    /querySelector\("\.rs-spin"\)/.test(errorBranch) && /rs-fail/.test(errorBranch),
  );
  check('the step failure mark has a style', /\.rs-fail \{/.test(readDashboard('style.css')));
}

// ================================================================ pressing STOP stops the spinner
// Seen for real: after Stop the chat said the run was stopped on request, yet the left row kept
// spinning and the right column still read "Running - Step 1/3". The turn was cancelled, so no
// done/error event ever came and the state machine sat on "dang" for good.
{
  const stopped = W.tienDoMoi(3);
  W.apDung(stopped, { type: 'step_start', i: 0, agent: 'A' });
  W.apDung(stopped, { type: 'stopped' });
  check('stopped: no longer running', stopped.trang_thai === 'dung');
  check(
    'stopped: the running step goes back to waiting, NOT marked failed',
    stopped.buoc[0].trang_thai === 'cho' && !stopped.buoc.some((step) => step.trang_thai === 'loi'),
  );
  const failedThenStopped = W.tienDoMoi(2);
  W.apDung(failedThenStopped, { type: 'step_start', i: 0, agent: 'A' });
  W.apDung(failedThenStopped, { type: 'step_error', i: 0, content: 'chết' });
  W.apDung(failedThenStopped, { type: 'stopped' });
  check(
    'CANARY: stopped does NOT wipe the mark of a failed step',
    failedThenStopped.buoc[0].trang_thai === 'loi',
  );

  const S = W.state();
  S.loai = 'workflow';
  S.sessionCuaPhien = { s9: 'viet-bai' };
  S.tienDo = { s9: W.apDung(W.tienDoMoi(2), { type: 'step_start', i: 0, agent: 'A' }) };
  check('CANARY: before stopping the row is spinning', W.dangChay('viet-bai') === true);
  W.onTurnDone('s9');
  check(
    "a closed turn whose progress is stuck on 'dang' stops it itself",
    W.dangChay('viet-bai') === false,
  );
  S.tienDo = {};
  S.sessionCuaPhien = {};
  S.loai = 'agent';
  check(
    'the progress label has its own wording for a stopped run',
    /ws\.stopped/.test(workspaceSrc),
  );
}
// Both ends of the stop wire: the server must SEND the event, and app.js must call onTurnDone (the
// safety net for deaths that send nothing).
const serverMainPy = readServer('main.py');
check(
  'the server sends wf_event stopped when a turn is cancelled',
  /asyncio\.CancelledError[\s\S]{0,900}"event": \{"type": "stopped"\}/.test(serverMainPy),
);
check(
  'app.js calls NaotaWorkspace.onTurnDone in the turn_done frame',
  /data\.type === "turn_done"[\s\S]{0,900}NaotaWorkspace\.onTurnDone\(sid\)/.test(appJs),
);

// ================================================================ a collaborator called from Chat reports back THERE
{
  const renderJs = readDashboard('chat-render.js');
  check(
    'app.js remembers which Chat called the collaborator',
    /_gocCongSu\[savedSessionId\] = goc;/.test(appJs) && /origin_chat: _goc,/.test(appJs),
  );
  check(
    'reported ONCE: the origin is forgotten after sending',
    /delete _gocCongSu\[sid\];/.test(appJs),
  );
  check(
    'the server takes origin_chat and passes it down both run paths',
    /payload\.get\("origin_chat"\)/.test(serverMainPy) && /goc_chat=_goc/.test(serverMainPy),
  );
  check(
    'the server pushes the result back to the origin chat (even on failure)',
    countOf(serverMainPy, /_bao_ve_khung_goc\(/g) >= 4,
  );
  check('a #cs= link is drawn as a clickable button in chat', /class="nt-cs"/.test(renderJs));
  check(
    'clicking a #cs= link opens that collaborator',
    /window\.NaotaOpenCongSu\(cs\.getAttribute\("data-cs"\)\)/.test(renderJs),
  );
  check(
    'console.js has NaotaOpenCongSu and the #cs= deep link',
    /window\.NaotaOpenCongSu = moCongSu/.test(consoleJs) && /\/\^#cs=\(\.\+\)\$\//.test(consoleJs),
  );
}

// ================================================================ chat history = the Chat page's own history column
// Asked for "bê nguyên cách làm trong phần trò chuyện vào": search, day groups, pin / rename / delete,
// Show more. The same module is mounted with a channel filter; a second copy would drift from the
// original at its first edit.
const sessionsUiJs = readDashboard('sessions-ui.js');
{
  check(
    'the Collaborators page mounts the Chat page history column itself',
    /NaotaChatSide\.mount\(host\.querySelector\("#wsSess"\), \{/.test(workspaceSrc) &&
      /kenh: kenh\(item\), chiHoiThoai: true/.test(workspaceSrc),
  );
  check(
    'its New chat button opens the collaborator CHANNEL',
    /onNew: function \(\) \{ var x = dangChon\(\); if \(x\) moPhien\(x, true\); \}/.test(
      workspaceSrc,
    ),
  );
  check('NO second chat list left in workspace.js', !/taiPhienGanDay/.test(workspaceSrc));
  check(
    'sessions-ui: mount takes a channel filter option',
    /function mount\(container, opts\)/.test(sessionsUiJs),
  );
  // One helper (chanQuery) builds the channel part, so the list, the search and the project counts
  // always filter on the same channel; for an agent:<slug> channel they also ask for the dedicated
  // bot's chats (bots=1).
  check(
    'sessions-ui: the list and the search both filter by channel',
    /function chanQuery\(\) \{\s*if \(!kenhLoc\) return "";\s*return "&channel=" \+ encodeURIComponent\(kenhLoc\)/.test(
      sessionsUiJs,
    ) &&
      /\(kenhLoc\.indexOf\("agent:"\) === 0 \? "&bots=1" : ""\)/.test(sessionsUiJs) &&
      /"&project=" \+ encodeURIComponent\(p\) : ""\) \+ chanQuery\(\)/.test(sessionsUiJs) &&
      /chanQuery\(\) \+ "&limit=40"/.test(sessionsUiJs),
  );
  check(
    'server: /sessions/search takes channel',
    /(async )?def sessions_search[\s\S]{0,200}channel: str = Query\(""\)/.test(serverMainPy),
  );
  check(
    'the compact mode of the history column has a style',
    /\.cside-gon \.cside-pane \{/.test(consoleCss) &&
      /side\.classList\.add\("cside-gon"\)/.test(sessionsUiJs),
  );
}

// ================================================================ phone screens: the header bar
// Reported on an iPhone: the list button, "Files & links", "New chat" and the right-column button
// crowded one line and squeezed the collaborator name down to ONE letter ("C" and "C."). Buttons on
// top, name and small icon on their own row below.
{
  const phoneAt = consoleCss.indexOf('@media (max-width:600px) {');
  check('the phone block of the Collaborators page is found', phoneAt !== -1);
  const phoneBlock = consoleCss.slice(phoneAt, phoneAt + 900);
  // The button row now stays on ONE line instead of wrapping: the phone header already has a +
  // (new chat), so the bar's "New chat" hides, the files button keeps only its pin, and the right
  // column button no longer drops to a line of its own. The name still has its own row (.ws-id).
  const narrowAt = consoleCss.indexOf('@media (max-width:860px) {\n  .ws-bar');
  check('the narrow-screen toolbar block is found', narrowAt !== -1);
  const narrowBlock = consoleCss.slice(narrowAt, narrowAt + 400);
  check(
    'the header bar stays on one line',
    /\.ws-bar \{[^}]*flex-wrap:\s*nowrap/.test(narrowBlock),
  );
  check(
    'the New chat button that duplicates the header + is hidden',
    /\.ws-bar #wsNewChat \{[^}]*display:\s*none/.test(narrowBlock),
  );
  check(
    'the files button keeps only its pin icon',
    /\.ws-bar #wsFiles \.ws-files-lbl \{[^}]*display:\s*none/.test(narrowBlock),
  );
  check(
    'the right-column button is pushed to the right edge',
    /#wsRightBtn \{[^}]*margin-left:\s*auto/.test(consoleCss),
  );
  check(
    'CANARY: the 600px block does not turn wrapping back on',
    !/\.ws-bar \{[^}]*flex-wrap:\s*wrap/.test(phoneBlock),
  );
  check(
    'the pin button keeps a name when its text is hidden (title + aria-label)',
    /id="wsFiles" title="' \+ esc\(nhanNutTaiLieu\(\)\) \+ '" aria-label=/.test(workspaceSrc),
  );
  check(
    'the header + opens a new chat of the Collaborators page',
    /closest\("#newChatBtn"\)/.test(workspaceSrc) &&
      /S\.el\.querySelector\("#wsNewChat"\)/.test(workspaceSrc) &&
      /\}, true\);/.test(workspaceSrc) &&
      /bindHeaderNewChat\(\);/.test(workspaceSrc),
  );
  // veLoi() puts the error and the Retry button INTO the name box, so that box must wrap too, or the
  // message is cut mid-word and the button text breaks onto two lines.
  check(
    'the error and the Retry button wrap onto their own line in the name box',
    /\.ws-id:has\(\.ws-err\) \{[^}]*flex-wrap:\s*wrap/.test(consoleCss) &&
      /\.ws-id \.ws-err \{[^}]*flex:\s*1 0 100%/.test(phoneBlock),
  );
}

// ================================================================ pin / move / edit / delete on EACH row
{
  // PINNED first; inside the pinned part, still by latest activity.
  const rows = [
    { slug: 'a', name: 'Aa', last_chat_at: 99 },
    { slug: 'b', name: 'Bb', last_chat_at: 10, pinned: true },
    { slug: 'c', name: 'Cc', last_chat_at: 50, pinned: true },
    { slug: 'd', name: 'Dd', last_chat_at: 70 },
  ];
  check(
    'pinned first, and by latest activity among the pinned',
    slugs(W.sapXep(rows, 'last_chat_at')).join(',') === 'c,b,a,d',
  );
  const unpinned = rows.map((row) => ({ ...row, pinned: false }));
  check(
    'with nothing pinned the order is exactly AS BEFORE',
    slugs(W.sapXep(unpinned, 'last_chat_at')).join(',') === 'a,d,c,b',
  );

  // The "..." button must NOT sit inside the row button (a button in a button is invalid HTML).
  check(
    'the manage button sits OUTSIDE the row button, inside a wrapper',
    /class="ws-item-wrap/.test(workspaceSrc) &&
      /class="ws-item-more"/.test(workspaceSrc) &&
      workspaceSrc.indexOf('class="ws-item-more"') > workspaceSrc.indexOf('</button>'),
  );
  check(
    'the menu has all four actions',
    [/t\("ws.pin"\)/, /t\("ws.move_group"\)/, /t\("ws.edit"\)/, /data-act="xoa"/].every((re) =>
      re.test(workspaceSrc),
    ),
  );
  check(
    'moving / pinning goes through /capability/meta, NOT POST /agents (that endpoint takes the prompt too)',
    /api\("\/capability\/meta"/.test(workspaceSrc) && !/api\("\/agents",/.test(workspaceSrc),
  );
  check('delete asks first', /confirm\(hoi\)/.test(workspaceSrc));
  check(
    'the menu is position FIXED (the list column scrolls on its own)',
    /\.ws-menu \{ position: fixed/.test(consoleCss),
  );
  check(
    'leaving the page closes the menu (it lives on body)',
    /function roi\(\)[\s\S]{0,240}dongMenu\(\);/.test(workspaceSrc),
  );
  check(
    'touch screens still see the manage button (hover: none)',
    /@media \(hover: none\) \{ \.ws-item-more/.test(consoleCss),
  );
  const MENU_KEYS = [
    'ws.manage',
    'ws.pin',
    'ws.unpin',
    'ws.pinned',
    'ws.move_group',
    'ws.group_new',
    'ws.group_ask',
    'ws.edit',
    'ws.err_meta',
  ];
  for (const key of MENU_KEYS) check('i18n has key ' + key, !!vi[key] && !!en[key]);
}

// ================================================================ right-hand tab order: History, Jobs, Settings
// Decided: day to day people reopen an old chat or open a file; an assistant's settings are edited
// once and left alone.
{
  check(
    'TAB_PHAI puts History first and Settings last (Jobs replaced Folder)',
    /var TAB_PHAI = \["lichsu", "viec", "cai"\]/.test(workspaceSrc),
  );
  check(
    'the default tab is History',
    /tabPhai: "lichsu"/.test(workspaceSrc) &&
      /TAB_PHAI\.indexOf\(r\) >= 0 \? r : "lichsu"/.test(workspaceSrc),
  );
  const tabsAt = workspaceSrc.indexOf('class="cside-tabs ws-rtabs"');
  const tabsBlock = workspaceSrc.slice(tabsAt, tabsAt + 700);
  const historyTab = tabsBlock.indexOf('data-rtab="lichsu"');
  const jobsTab = tabsBlock.indexOf('data-rtab="viec"');
  const settingsTab = tabsBlock.indexOf('data-rtab="cai"');
  check(
    'the drawn BUTTONS follow the same order (lichsu, viec, cai)',
    historyTab < jobsTab && jobsTab < settingsTab,
  );
}

// ================================================================ opening a file in a collaborator chat HIDES the chat
// Decided: a file opened from an agent's chat replaces the chat entirely. The earlier layout kept both
// side by side and laid them out in JS (measuring the middle, folding the right column, stacking),
// but the middle of this page is only ~760px on a 1600px screen, so splitting it left both sides too
// narrow. This replaces the two dropped checks "lay out side by side with no gap" and "the chat is
// never squeezed to a sliver"; both were ways of splitting the middle.
{
  check(
    'opening a file HIDES the chat (no separate @media any more)',
    /\.ws-main\.edit-on > \.ws-slot \{ display: none; \}/.test(consoleCss),
  );
  check(
    'CANARY: no two-column layout while editing a file',
    !/\.ws-main\.edit-on \{ display: grid/.test(consoleCss) && !/edit-doc/.test(consoleCss),
  );
  check(
    'CANARY: no 860px @media rule for .ws-slot while edit-on',
    !/@media \(max-width: 860px\) \{ \.ws-main\.edit-on > \.ws-slot/.test(consoleCss),
  );
  check(
    'the editor is the ONLY thing shown in the middle',
    /\.ws-main\.edit-on > \.ws-edit \{ display: flex; \}/.test(consoleCss),
  );
  check(
    'CANARY: no JS measuring or DOM observing to lay out the editor',
    !/quyetDinhKhungSua|canhKhungSua|theoKhungSua/.test(workspaceSrc),
  );
  check('workspace.js no longer exposes quyetDinhKhungSua', !W.quyetDinhKhungSua);
}

// ================================================================ leaving the page HANDS the chat back to the main brain
// The chat frame is BORROWED: the Collaborators page, the Chat page and the Naota screen share one.
// Leaving without doing anything would leave the assistant conversation sitting in the other two, and
// savedSessionId would still be agent:<slug>, so the next message would land in the ASSISTANT's chat.
{
  // _phienTruoc is declared at the top of the module (next to opening, ready...), outside the cut.
  const handBackCode =
    'var _phienTruoc = null;\n' +
    cutSource('  // ---------- trả khung chat về bộ não chính', '  // ---------- phiên ----------');
  function handBackContext(current, sessionOwners) {
    const sessions = fakeSessions(current);
    return runInSandbox(handBackCode, {
      S: { sessionCuaPhien: sessionOwners },
      window: { NaotaSessions: sessions },
      kho: sessions,
      docViTri: () => null,
    });
  }
  // Simulates moPhien switching the frame to an assistant session after the page was built.
  function openAssistant(ctx, sessionId, owner) {
    ctx.S.sessionCuaPhien[sessionId] = owner;
    ctx.kho._cur = sessionId;
  }

  // 1. An ASSISTANT session is open and the main brain had a chat before: blank first, then reopen it.
  let ctx = handBackContext('chat-cu', {});
  ctx.nhoPhienTruoc(); // when the page is built the frame still holds the main brain's chat
  openAssistant(ctx, 'phien-agent', 'coach');
  ctx.traKhungChat();
  check(
    'leaving: blank FIRST, then reopen the old chat',
    ctx.kho._goi.join(',') === 'new,open:chat-cu',
  );
  check("leaving: the frame is back on the main brain's chat", ctx.kho._cur === 'chat-cu');

  // 2. No chat before (came straight to the Collaborators page): just blank.
  ctx = handBackContext(null, {});
  ctx.nhoPhienTruoc();
  openAssistant(ctx, 'phien-agent', 'coach');
  ctx.traKhungChat();
  check('leaving: no earlier chat means an EMPTY frame', ctx.kho._goi.join(',') === 'new');

  // 3. No assistant session open (no collaborator chosen yet): leave the frame alone.
  ctx = handBackContext('chat-cu', {});
  ctx.nhoPhienTruoc();
  ctx.traKhungChat();
  check(
    'CANARY: no assistant session open means the chat frame is NOT touched',
    ctx.kho._goi.length === 0,
  );

  // 4. The "earlier" chat was itself an assistant session (F5 right on this page): just blank, do not
  //    reopen another assistant's chat.
  ctx = handBackContext('phien-agent-cu', { 'phien-agent-cu': 'coach' });
  ctx.nhoPhienTruoc();
  openAssistant(ctx, 'phien-agent', 'coach2');
  ctx.traKhungChat();
  check('CANARY: another assistant session is not reopened', ctx.kho._goi.join(',') === 'new');

  check(
    'roi() calls traKhungChat',
    /function roi\(\)[\s\S]{0,200}traKhungChat\(\)/.test(workspaceSrc),
  );
  check(
    'the current chat is remembered RIGHT WHEN the page is built',
    /chonTabPhai\(S\.tabPhai\);\s*\n\s*nhoPhienTruoc\(\);/.test(workspaceSrc),
  );
}

// ================================================================ the History tab: ONE list, not two
// Seen before: a workflow's History showed two histories. Each workflow run makes exactly ONE chat,
// so "runs" and "chats" were the same thing listed twice. Only the chat list is left (borrowed from
// the Chat page: search, pin, edit, delete, Show more), and what is SPECIFIC to a run, the avatars of
// the assistants involved and its status, is attached to that chat's row through a decorator.
{
  const historyCode = cutSource(
    '  function veLichSu(item) {',
    '  // ---------- sự kiện quy trình từ WebSocket',
  );
  const historyHost = { innerHTML: '', querySelector: () => ({}) };
  const mounts = [];
  const ctx = runInSandbox(historyCode, {
    S: {
      loai: 'workflow',
      el: { querySelector: (selector) => (selector === '#wsRightHistory' ? historyHost : null) },
      chon: { workflow: 'wf' },
      lanChay: {},
    },
    esc: (value) => String(value == null ? '' : value),
    t: (key) => key,
    avatar: (agent, size) =>
      '<i data-avatar="' + (agent && agent.slug) + '" data-n="' + size + '"></i>',
    agentOf: (slug) => ({ slug }),
    kenh: () => 'workflow:wf',
    dangChon: () => ({ slug: 'wf' }),
    conDangXem: () => true,
    moPhien() {},
    api: async () => ({ runs: [] }),
    brain: () => 'b',
    window: {
      NaotaChatSide: {
        mount: (host, opts) => mounts.push(opts),
        refresh: () => mounts.push('refresh'),
      },
    },
  });

  ctx.veLichSu({ slug: 'wf' });
  check(
    'the History tab holds just ONE list frame',
    countOf(historyHost.innerHTML, /<div /g) === 1 && historyHost.innerHTML.includes('id="wsSess"'),
  );
  check(
    'CANARY: no separate RUNS list any more',
    !historyHost.innerHTML.includes('wsRuns') && !workspaceSrc.includes('id="wsRuns"'),
  );
  check(
    'CANARY: no title pushing the New chat button down the column',
    !historyHost.innerHTML.includes('ws-rtitle'),
  );
  check(
    'a workflow history column gets the decorator',
    typeof mounts[0].trangTri === 'function' && mounts[0].chiHoiThoai === true,
  );

  // The decorator: avatars of the assistants involved + run status, on that session's row.
  ctx.S.lanChay = {
    s1: {
      session_id: 's1',
      status: 'error',
      nhan: 'lỗi',
      steps: [{ agent: 'a1' }, { agent: 'a2' }, { agent: 'a1' }],
    },
  };
  const decor = ctx.trangTriHang({ id: 's1' });
  check(
    'a row with a run wears the assistant avatars',
    /ws-run-avatars/.test(decor.dau) && countOf(decor.dau, /data-avatar/g) === 2,
  );
  check(
    'the run status becomes a small badge',
    /ws-run-badge error/.test(decor.meta) && decor.meta.includes('lỗi'),
  );
  check(
    'CANARY: a row that is not a run gets no decoration',
    ctx.trangTriHang({ id: 'khong-co' }) === null,
  );

  // An assistant has no runs, so no decorator is passed (rather than one returning null per row).
  mounts.length = 0;
  ctx.S.loai = 'agent';
  ctx.veLichSu({ slug: 'ag' });
  check('an assistant needs no decorator', mounts[0].trangTri === null);

  check(
    'sessions-ui takes the trangTri option',
    /hamTrangTri = typeof o\.trangTri === "function"/.test(sessionsUiJs),
  );
  check(
    'the decoration goes into both the title and the meta line',
    /\(tt\.dau \|\| ""\)/.test(sessionsUiJs) && /\(tt\.meta \|\| ""\)/.test(sessionsUiJs),
  );
  check(
    'CANARY: a decorator that throws does NOT break the list',
    /try \{ tt = hamTrangTri\(s\) \|\| \{\}; \} catch \(e\) \{ tt = \{\}; \}/.test(sessionsUiJs),
  );
}

if (failed.length) {
  console.log('\nFAIL:', failed.length, failed);
  process.exit(1);
}
console.log('\nOK - workspace');
