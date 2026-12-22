// Team chat (dashboard/teams.js): words typed for one team stay with that team. Opening another team, or another page,
// and coming back shows them again, and a message that failed to go out while the owner was elsewhere is still there
// with its Try again button.
//
//     node tests/js/test_team_draft_kept.js
const fs = require('fs');
const path = require('path');

let fails = 0;
function check(name, ok) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) fails++;
}
const src = fs.readFileSync(path.join(__dirname, '../../dashboard/teams.js'), 'utf8');
const take = (name) => {
  const at = src.indexOf('\n\tfunction ' + name + '(') + 1;
  return at ? src.slice(at, src.indexOf('\n\t}\n', at) + 4) : '';
};
const names = ['selectTeam', 'renderComposer', 'sendOutboxEntry', 'keepTeamDraft', 'takeTeamDraft', 'render'];
const posts = [];

// The composer box: its textarea is rebuilt from the markup, as in the browser.
function composer() {
  let html = '';
  let field = null;
  return {
    hidden: false,
    get innerHTML() {
      return html;
    },
    set innerHTML(value) {
      html = value;
      const m = /<textarea class="doi-o"[^>]*>([\s\S]*?)<\/textarea>/.exec(value);
      field = m ? { value: m[1], focus() {} } : null;
    },
    querySelector: (sel) => (sel === '.doi-o' ? field : null),
  };
}
function pageNode() {
  const box = composer();
  return {
    box,
    querySelector: (sel) => (sel === '.doi-composer' ? box : sel === '.doi-o' ? box.querySelector(sel) : null),
    addEventListener() {},
    classList: { add() {} },
  };
}
const fresh = (el) => ({ el, activeId: '', team: null, outbox: [], atts: [], teams: [], dictState: 'idle', replyTo: null });

// Everything teams.js calls that does not matter here is a function that does nothing.
const nothing = () => undefined;
const env = {
  state: null,
  TEAM_DRAFTS: {},
  escapeHtml: (x) => String(x == null ? '' : x),
  tr: (k) => k,
  iconSvg: () => '',
  composerTopMarkup: () => '',
  plusMenuMarkup: () => '',
  suggestTeams: null,
  columnResize: () => null,
  window: undefined,
  freshNow: fresh,
  teamPath: (p) => '/teams/' + env.state.activeId + p,
  request: (method, url, body) =>
    new Promise((resolve, reject) => posts.push({ url, body, resolve, reject })),
  fetchTeam: async () => {
    env.state.team = { status: 'active', members: [] };
    env.renderComposer();
  },
  fetchQueue: async () => {},
  fetchMessages: async () => {},
  renderAll: () => env.renderComposer(),
  Promise,
  Object,
  String,
  Array,
  Date,
  undefined,
};
env.env = env;
const scope = new Proxy(env, {
  has: () => true,
  get: (target, key) => (key === Symbol.unscopables ? undefined : key in target ? target[key] : nothing),
});
const declared = names.filter(take);
new Function(
  'scope',
  'env',
  'with (scope) {' + declared.map(take).join('\n') + declared.map((n) => `env.${n} = ${n};`).join('') + '}',
)(scope, env);

const settle = async () => {
  for (let i = 0; i < 10; i++) await new Promise((resolve) => setImmediate(resolve));
};
const field = () => env.state.el.querySelector('.doi-o');

(async () => {
  const node = pageNode();
  env.state = fresh(node);
  env.selectTeam('sales');
  await settle();
  field().value = 'Gửi báo giá cho anh Hùng trước 5 giờ';
  env.selectTeam('care');
  await settle();
  check('another team opens with an empty box', field().value === '');
  field().value = 'Gọi lại chị Mai';
  env.selectTeam('sales');
  await settle();
  check('the first team still has what was typed there', field().value === 'Gửi báo giá cho anh Hùng trước 5 giờ');
  env.renderComposer();
  check('and a redraw keeps it', field().value === 'Gửi báo giá cho anh Hùng trước 5 giờ');
  field().value = '';
  env.renderComposer();
  check('words deleted by the owner do not come back', field().value === '');
  env.selectTeam('care');
  await settle();
  check('each team has its own', field().value === 'Gọi lại chị Mai');

  // Another page and back: the Teams page is drawn anew.
  const next = pageNode();
  try {
    env.render(next);
  } catch (e) {
    /* the rest of the page is not drawn here */
  }
  if (env.state.el !== next) env.state = fresh(next);
  env.selectTeam('care');
  await settle();
  check('also after leaving the Teams page', field().value === 'Gọi lại chị Mai');

  // Sent, then the owner moves on before the server answers.
  const entry = { cid: 'c1', body: { text: 'Chốt đơn 12' }, atts: [], state: 'sending', err: '' };
  env.state.outbox.push(entry);
  env.sendOutboxEntry(entry);
  env.selectTeam('sales');
  posts[posts.length - 1].reject(new Error('net'));
  await settle();
  check('the other team does not show it', env.state.outbox.length === 0);
  env.selectTeam('care');
  await settle();
  check(
    'a message that did not go out is back in its own team, marked as failed',
    env.state.outbox.length === 1 && env.state.outbox[0].cid === 'c1' && env.state.outbox[0].state === 'failed',
  );
  env.sendOutboxEntry(env.state.outbox[0]);
  env.selectTeam('sales');
  posts[posts.length - 1].resolve({ code: 200, j: { message_id: 5 } });
  await settle();
  env.selectTeam('care');
  await settle();
  check('one that did go out is not shown a second time', env.state.outbox.length === 0);

  console.log(fails ? fails + ' FAIL' : 'ALL OK');
  process.exit(fails ? 1 : 0);
})();
