/* Inbox: a file send that stopped halfway. What arrived leaves the reply box, what did not stays,
   so the next press of Send never repeats the words the customer already read.

   Run:  node tests/js/test_inbox_send_halfway.js */
'use strict';
const fs = require('fs');
const path = require('path');

const source = fs
  .readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'conversations.js'), 'utf8')
  .replace(/\r\n/g, '\n');
const take = (head) => {
  const start = source.indexOf(head);
  if (start < 0) throw new Error('not found: ' + head);
  return source.slice(start, source.indexOf('\n\t}\n', start) + 4);
};
const code = ['function clearSent(', 'async function api(', 'function dropSentFile(', 'async function sendReply(']
  .map((head) => take('\t' + head))
  .join('\n');

async function run(answer) {
  const input = { value: 'Báo giá', disabled: false, focus() {}, getAttribute: () => 'box' };
  const box = { querySelector: (sel) => (sel.includes('textarea') ? input : { disabled: false }) };
  const pending = { 7: [{ file: 'a.pdf' }] };
  const alerts = [];
  const scope = {
    window: { t: (key) => key },
    URL: {},
    alert: (text) => alerts.push(text),
    fetch: async () => ({ ok: false, status: 400, json: async () => answer }),
    _host: { querySelector: (sel) => (sel === '.hthoai-luong' ? box : input) },
    _boxText: { box: 'Báo giá' },
    _pendingByConv: pending,
    fd: (fields) => fields,
    dictOn: () => false,
    privOn: () => null,
    replyTargetOf: () => null,
    fileMode: () => true,
    queuedFiles: () => pending[7] || [],
    loadThread: async () => {},
    load: () => {},
  };
  const names = Object.keys(scope);
  const make = new Function(
    ...names,
    'var _sending = false, _threadSig = "", _privFor, _cmtReply, _dict, _dictState, _dictSend;\n' +
      code +
      '\nreturn sendReply;',
  );
  await make(...names.map((name) => scope[name]))({ id: 7 });
  return { words: input.value, kept: scope._boxText.box || '', files: (pending[7] || []).length, alerts };
}

let failed = 0;
function check(label, passed, detail) {
  console.log((passed ? 'ok   ' : 'FAIL ') + label + (passed ? '' : '  ' + JSON.stringify(detail)));
  if (!passed) failed++;
}
(async () => {
  const error = 'nói rõ phần nào';
  let r = await run({ ok: false, error, arrived: { text: 'delivered', file: 'not delivered' } });
  check('words in, file out: only the file stays', !r.words && !r.kept && r.files === 1, r);
  check('the owner reads the reason', r.alerts.length === 1 && r.alerts[0].includes(error), r);
  r = await run({ ok: false, error, arrived: { text: 'not delivered', file: 'delivered' } });
  check('picture in, words out: only the words stay', r.words === 'Báo giá' && r.files === 0, r);
  r = await run({ ok: false, error, arrived: { text: 'unknown', file: 'not delivered' } });
  check('unknown words are left for the owner to decide', r.words === 'Báo giá' && r.files === 1, r);
  r = await run({ ok: false, error });
  check('a plain failure keeps everything, as before', r.words === 'Báo giá' && r.files === 1, r);
  process.exit(failed ? 1 : 0);
})();
