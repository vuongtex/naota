/* Partners page: opening a WORKFLOW lands the right column on the Settings tab (that is where
   the Run workflow button lives), while an assistant still opens on History as agreed. Each
   kind remembers its own tab, and the workflow tab is never written to localStorage: the
   request was "always start on Settings", so surviving an F5 would be the opposite.

   Run: node tests/js/test_tab_quy_trinh_cai_dat.js */
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const workspacePath = path.join(__dirname, '..', '..', 'dashboard', 'workspace.js');
const workspaceSource = fs.readFileSync(workspacePath, 'utf8');

const failed = [];
function check(label, passed) {
  console.log((passed ? 'ok   ' : 'FAIL ') + label);
  if (!passed) failed.push(label);
}

// ---- Source shape: two separate tab memories with the right defaults
check(
  'S keeps a tab per kind: workflow defaults to Settings, assistant to History',
  /tabCua: \{ agent: "lichsu", workflow: "cai" \}/.test(workspaceSource),
);
check(
  'on page load the assistant tab comes from localStorage, the workflow tab is always Settings',
  /S\.tabCua = \{ agent: S\.tabPhai, workflow: "cai" \};\s*\n\s*S\.tabPhai = S\.tabCua\[S\.loai\] \|\| S\.tabPhai;/.test(
    workspaceSource,
  ),
);
check(
  'CANARY: the assistant default is still History (that decision stands)',
  /tabPhai: "lichsu"/.test(workspaceSource) &&
    /TAB_PHAI\.indexOf\(r\) >= 0 \? r : "lichsu"/.test(workspaceSource),
);
const perKindCalls = workspaceSource.match(/chonTabPhai\(tabTheoLoai\(\)\)/g) || [];
check(
  'the right column picks its tab by the kind on screen (with or without an item)',
  perKindCalls.length >= 2 &&
    /function tabTheoLoai\(\) \{ return \(S\.tabCua && S\.tabCua\[S\.loai\]\) \|\| S\.tabPhai; \}/.test(
      workspaceSource,
    ),
);
check(
  'only the assistant tab is persisted to localStorage',
  /if \(S\.loai !== "workflow"\) \{ try \{ localStorage\.setItem\("naota_ws_rtab", S\.tabPhai\); \}/.test(
    workspaceSource,
  ),
);

// ---- Behaviour: run the real chonTabPhai
const pickerStart = workspaceSource.indexOf('  function chonTabPhai(tab) {');
const pickerEnd = workspaceSource.indexOf('\n  }\n', pickerStart) + 4;
const pickerSource = workspaceSource.slice(pickerStart, pickerEnd);
check(
  'chonTabPhai cut out of workspace.js',
  pickerStart > 0 &&
    /function chonTabPhai/.test(pickerSource) &&
    /traCayThuMuc\(\)/.test(pickerSource),
);

// A page sandbox for one kind ("agent" or "workflow"); `saved` exposes the fake localStorage.
function pageFor(kind, tabMemory) {
  const saved = {};
  const tabButtons = [];
  const tabPanes = [];
  const byQuery = { '[data-rtab]': tabButtons, '[data-rpane]': tabPanes };
  const sandbox = {
    S: {
      loai: kind,
      el: { querySelectorAll: (query) => byQuery[query] || [], querySelector: () => null },
      tabPhai: 'lichsu',
      tabCua: tabMemory,
    },
    TAB_PHAI: ['lichsu', 'files', 'cai'],
    localStorage: {
      getItem: (key) => (key in saved ? saved[key] : null),
      setItem(key, value) {
        saved[key] = String(value);
      },
    },
    window: {
      NaotaVaultPanel: {
        borrow() {
          return true;
        },
        giveBack() {},
      },
    },
    traCayThuMuc() {},
    // Draws the red dots on the History and Jobs tabs; lives outside the cut function.
    drawRtabDots() {},
    // Jobs tab state that chonTabPhai clears on leaving that tab; also outside the cut.
    _congViec: null,
    saved,
  };
  vm.createContext(sandbox);
  vm.runInContext(pickerSource, sandbox);
  return sandbox;
}

const defaultMemory = () => ({ agent: 'lichsu', workflow: 'cai' });

// Workflow: the choice is remembered for this visit (S.tabCua.workflow) but never persisted.
const workflowPage = pageFor('workflow', defaultMemory());
workflowPage.chonTabPhai('lichsu');
check(
  'workflow: switching to History is remembered in S.tabCua.workflow',
  workflowPage.S.tabCua.workflow === 'lichsu' && workflowPage.S.tabPhai === 'lichsu',
);
check(
  'workflow: naota_ws_rtab is not written (F5 returns to Settings)',
  !('naota_ws_rtab' in workflowPage.saved),
);
check('workflow: the assistant slot is untouched', workflowPage.S.tabCua.agent === 'lichsu');

// Assistant: persisted through localStorage as before.
const assistantPage = pageFor('agent', defaultMemory());
assistantPage.chonTabPhai('files');
check(
  'assistant: switching tabs writes naota_ws_rtab as before',
  assistantPage.saved['naota_ws_rtab'] === 'files' && assistantPage.S.tabCua.agent === 'files',
);
check('assistant: the workflow slot stays on Settings', assistantPage.S.tabCua.workflow === 'cai');

// Older setups without S.tabCua must keep working.
const legacyPage = pageFor('agent', undefined);
let thrown = null;
try {
  legacyPage.chonTabPhai('cai');
} catch (err) {
  thrown = err;
}
check('no S.tabCua: still no exception', !thrown && legacyPage.S.tabPhai === 'cai');

if (failed.length) {
  console.log('\nFAIL:', failed.length, failed);
  process.exit(1);
}
console.log('\nOK - workflows open on the Settings tab');
