/* Assistant lists ask for the LIGHT payload; the editor fetches the system prompt itself.

       node tests/js/test_danh_sach_tro_ly_nhe.js

   Why (measured, see tests/python/test_agents_danh_sach_nhe.py): GET /agents on a brain with
   14 assistants returned 366 KB, 363 KB of it the per-assistant system prompts that the left
   column never displays. Every list request must therefore send `prompt=0`.

   That opens a silent DATA-LOSS trap. List entries no longer carry `prompt`, so an editor that
   simply copied the entry into the textarea would show it EMPTY, exactly like an assistant
   with no prompt yet. Rename it, press Save, and the real prompt is overwritten with nothing.
   Hence the editor calls /agents/get, and if that call fails the form must NOT open. */
const fs = require('fs');
const path = require('path');

const repoRoot = path.join(__dirname, '..', '..');
const readDashboard = (name) => fs.readFileSync(path.join(repoRoot, 'dashboard', name), 'utf8');
const studioSource = readDashboard('studio.js');
const workspaceSource = readDashboard('workspace.js');
const chatbotsSource = readDashboard('chatbots.js');
const viStrings = JSON.parse(readDashboard('i18n/vi.json'));
const enStrings = JSON.parse(readDashboard('i18n/en.json'));

const failed = [];
function check(label, passed) {
  console.log((passed ? 'ok   ' : 'FAIL ') + label);
  if (!passed) failed.push(label);
}

// ---- Every place that loads a LIST asks for the light payload
// workspace.js also asks for Naota Core first (system=1).
check(
  'workspace.js (Partners left column) sends prompt=0',
  /api\("\/agents\?brain=" \+ b \+ "&prompt=0&system=1"\)/.test(workspaceSource),
);
check(
  'studio.js loadAgents (card grid) sends prompt=0',
  /\/agents\?brain=\$\{encodeURIComponent\(brain\(\)\)\}&prompt=0`\);\s*\n\s*_agState\.agents/.test(
    studioSource,
  ),
);
check(
  'studio.js editWorkflow (per-step agent picker) sends prompt=0',
  /\/agents\?brain=\$\{encodeURIComponent\(brain\(\)\)\}&prompt=0`\);\s*\n\s*agentsCache/.test(
    studioSource,
  ),
);
check(
  'chatbots.js (bot agent picker) sends prompt=0',
  /"\/agents\?brain=" \+ encodeURIComponent\(br \|\| "brain"\) \+ "&prompt=0"/.test(chatbotsSource),
);

// CANARY: any /agents list call that forgets prompt=0 pulls the 366 KB back in. Look at the
// whole call line rather than stopping at the closing quote: workspace and chatbots build the
// URL with +, so "&prompt=0" sits in a later piece and a quote cut would flag them wrongly.
const LIST_URL = '/agents?brain=';
function callsMissingLightFlag(fileName, source) {
  const offenders = [];
  for (let at = source.indexOf(LIST_URL); at !== -1; at = source.indexOf(LIST_URL, at + 1)) {
    const callLine = source.slice(at, at + 160).split('\n')[0];
    // `/resonance/agents?brain=` is a different endpoint (team chat resonance state) that never
    // includes system prompts.
    const isResonance = source.slice(Math.max(0, at - 10), at) === '/resonance';
    if (!isResonance && callLine.indexOf('prompt=0') === -1) {
      offenders.push(fileName + ': ' + callLine.slice(0, 90));
    }
  }
  return offenders;
}
const missingFlag = [
  ...callsMissingLightFlag('studio.js', studioSource),
  ...callsMissingLightFlag('workspace.js', workspaceSource),
  ...callsMissingLightFlag('chatbots.js', chatbotsSource),
];
check(
  'CANARY: no /agents list call left without prompt=0  [' + missingFlag.join(' | ') + ']',
  missingFlag.length === 0,
);

// ---- The editor loads the prompt itself, and on failure the form stays closed
const fetchStart = studioSource.indexOf('async function layAgentDay(');
const fetchSource = studioSource.slice(fetchStart, studioSource.indexOf('\n  }', fetchStart));
check('layAgentDay() exists', fetchStart !== -1);
check(
  'layAgentDay calls /agents/get with the slug and the brain',
  /\/agents\/get\?slug=\$\{encodeURIComponent\(a\.slug\)\}&brain=\$\{encodeURIComponent\(brain\(\)\)\}/.test(
    fetchSource,
  ),
);
check(
  'a new assistant (no slug yet) makes no network call',
  /if \(!a \|\| !a\.slug\) return null;/.test(fetchSource),
);
check(
  'a caller already holding the full record gets it back without a refetch',
  /if \(typeof a\.prompt === "string"\) return a;/.test(fetchSource),
);
check(
  'CANARY: failure returns false, never an empty string (that is how prompts get lost)',
  /return false;/.test(fetchSource) &&
    fetchSource.indexOf('prompt: ""') === -1 &&
    fetchSource.indexOf('|| ""') === -1,
);

const editStart = studioSource.indexOf('async function editAgent(');
const editSource = studioSource.slice(editStart, studioSource.indexOf('\n  function ', editStart));
check(
  'editAgent loads form data and prompt IN PARALLEL (no extra network round trip)',
  /Promise\.all\(\[duLieuForm\(\), layAgentDay\(a\)\]\)/.test(editSource),
);
const failureBranch = editSource.slice(
  editSource.indexOf('if (day === false) {'),
  editSource.indexOf('if (day) a = day;'),
);
check(
  'CANARY: a failed fetch stops before the form is built',
  /if \(day === false\) \{/.test(editSource) && failureBranch.indexOf('return;') !== -1,
);
check('a retry button keeps the user from getting stuck', /editAgent\(a, opts\)/.test(editSource));
check('the form is built from the full record', /if \(day\) a = day;/.test(editSource));

// ---- The error text comes from the dictionary in both languages
check(
  'studio.ag_load_err exists in vi.json and en.json',
  !!viStrings['studio.ag_load_err'] && !!enStrings['studio.ag_load_err'],
);
check(
  'editAgent uses that key instead of hard-coded text',
  /t\("studio\.ag_load_err"\)/.test(editSource),
);

console.log();
if (failed.length) {
  console.log('FAILED ' + failed.length + ': ' + failed.join(', '));
  process.exit(1);
}
console.log('OK - assistant lists use the light payload');
