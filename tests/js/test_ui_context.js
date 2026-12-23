/*
 * The [NGỮ CẢNH GIAO DIỆN: ...] block: what the chat pane writes is what the server takes off.
 *
 *   node tests/js/test_ui_context.js
 *
 * From section 5 of the Voice V1 spec. What goes in (page, selection, interruption, voice), the cuts and
 * the cleaned brackets are held by test_chat_sending.js, "7 the screen block" and "7 14.2 taking blocks
 * off". Here: the server names a chat by its first message, so its own rule in server/sessions.py has to
 * match the block as it is really built, or every chat starts with machine text.
 */
const fs = require('fs');
const path = require('path');
const blocks = require('../../dashboard/chat-blocks.js');

const sessionsPy = fs.readFileSync(path.join(__dirname, '..', '..', 'server', 'sessions.py'), 'utf8');

const failures = [];
function check(label, passed) {
  console.log(`${passed ? 'ok   ' : 'FAIL '}${label}`);
  if (!passed) failures.push(label);
}

const rule = /_KHOI_NGU_CANH_UI = re\.compile\(r'([^']+)'\)/.exec(sessionsPy);
check('sessions.py has a rule for the block', !!rule);
check('... and uses it for titles', /_PREFIX_BLOCKS = \([^)]*_KHOI_NGU_CANH_UI/.test(sessionsPy));
const onServer = (text) => text.replace(new RegExp(rule[1]), '');

const samples = {
  'a page': { page: 'kanban' },
  'a selection with brackets, quotes and lines': { page: 'files', selection: 'a [b] "c"\nd ]\n\ne' },
  'an interruption by voice': { interruptedAt: 'Doanh thu [tháng này]', voice: true },
  'everything, cut': { page: 'files', selection: 'x'.repeat(700), interruptedAt: 'y'.repeat(300), voice: true },
};
for (const [name, fields] of Object.entries(samples)) {
  const block = blocks.screenBlock(fields);
  check(`${name}: the server is left with the owner's words`, block !== '' && onServer(`${block}Tóm tắt giúp`) === 'Tóm tắt giúp');
  check(`${name}: so is the bubble`, blocks.strip(`${block}Tóm tắt giúp`) === 'Tóm tắt giúp');
}

if (failures.length) {
  console.log('\nFAIL:', failures.length, failures);
  process.exit(1);
}
console.log('\nOK - ui-context');
