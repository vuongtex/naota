/* Saving a workflow keeps the settings of a step the form does not show, such as `tools`.

       node tests/js/test_studio_steps_keep_settings.js

   Runs the real readForm of studio.js on a small stand-in of the form. */
const fs = require('fs');
const path = require('path');

const SRC = fs.readFileSync(path.join(__dirname, '..', '..', 'dashboard', 'studio.js'), 'utf8');
const from = SRC.indexOf('function readForm() {', SRC.indexOf('#wfName') - 400);
const code = SRC.slice(from, SRC.indexOf('\n\t\t}\n', from) + 4);

let fails = 0;
function check(name, ok, seen) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name + (ok ? '' : ' ' + JSON.stringify(seen)));
  if (!ok) fails++;
}
const row = (values) => ({ querySelector: (sel) => ({ value: values[sel] || '' }) });
function read(steps, rows) {
  const box = { querySelector: () => null, querySelectorAll: () => rows.map(row) };
  new Function('box', 'fields', 'steps', code + '\nreadForm();')(box, {}, steps);
  return steps;
}

const steps = read(
  [
    { agent: 'lan', task: 'cũ', tools: ['web_search'], note: 'của chủ', verify_agent: 'minh', max_retries: 2 },
    { agent: 'lan', task: 'hai' },
  ],
  [
    { '.st-agent': 'hong', '.st-task': 'mới' },
    { '.st-agent': 'lan', '.st-task': 'hai', '.st-verify-agent': 'minh', '.st-retries': '3' },
  ],
);
check('what the form shows is saved', steps[0].agent === 'hong' && steps[0].task === 'mới', steps);
check('what it does not show stays', steps[0].tools && steps[0].tools[0] === 'web_search' && steps[0].note === 'của chủ', steps);
check('a reviewer taken off is gone', !('verify_agent' in steps[0]) && !('max_retries' in steps[0]), steps);
check('a reviewer added is there', steps[1].verify_agent === 'minh' && steps[1].max_retries === 3, steps);
process.exit(fails ? 1 : 0);
