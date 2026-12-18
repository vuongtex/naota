/* Saving on the Partners page: the session reopens after a save, an empty list locks the chat box,
   and a save that fails says so instead of pretending it went through.

       node tests/js/test_workspace_save.js */
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const path = require('path');

const repoRoot = path.join(__dirname, '../..');
const readRepo = (rel) => fs.readFileSync(path.join(repoRoot, rel), 'utf8');
const between = (text, start, end) => text.slice(text.indexOf(start), text.indexOf(end));

const workspaceJs = readRepo('dashboard/workspace.js');

// sauLuu() on a narrow and on a wide screen: reopen once, focus once, and fold the settings column
// only where the owner did not ask to keep it.
async function checkAfterSave(narrow) {
  const seen = { collapsed: undefined, focused: 0, opens: 0 };
  let openSucceeds = true;
  const settingsColumn = {
    classList: {
      toggle: (_name, value) => {
        seen.collapsed = value;
      },
    },
  };
  const sandbox = vm.createContext({
    active: true,
    ready: false,
    S: { loai: 'agent', chon: { agent: 'a' }, el: { querySelector: () => settingsColumn } },
    window: { matchMedia: () => ({ matches: narrow }) },
    document: { getElementById: () => ({ focus: () => seen.focused++ }) },
    // Lives outside the extracted slice: syncs the group field of the right-hand form.
    dongBoNhomForm() {},
    // Also outside the slice: on a wide screen the owner chose to keep the right column open.
    manRong: () => !narrow,
    nhoPhaiHien: () => false,
    taiDanhSach: async () => {},
    veTrai() {},
    veGiua() {},
    dangChon: () => ({ slug: 'a' }),
    moPhien: async () => {
      seen.opens++;
      return openSucceeds;
    },
  });
  vm.runInContext(
    between(workspaceJs, '  function thuGonCaiDat(', '  // ---------- cột phải'),
    sandbox,
  );

  await sandbox.sauLuu({ slug: 'a' }, 'agent');
  assert.equal(seen.opens, 1);
  assert.equal(seen.focused, 1);
  assert.equal(seen.collapsed, !narrow);

  openSucceeds = false;
  await sandbox.sauLuu({ slug: 'a' }, 'agent');
  assert.equal(seen.focused, 1);

  sandbox.S.chon.agent = 'b';
  await sandbox.sauLuu({ slug: 'a' }, 'agent');
  assert.equal(seen.opens, 2);
}

// A brand-new brain whose Workflow tab is still empty. If the box stayed enabled, the user could type
// and press send while canSend() quietly returns false: nothing happens and nothing explains why.
async function checkEmptyListLocksChat() {
  const pickDefault = between(
    workspaceJs,
    '  function chonMacDinh(',
    '  // ---------- phiên ----------',
  );
  const drawMiddle = between(workspaceJs, '  function veGiua(', '  function thuGonCaiDat(');
  let items = [];
  let opens = 0;
  const chatInput = { disabled: false, placeholder: 'cũ' };
  const identity = { innerHTML: '' };
  const sandbox = vm.createContext({
    // The list finished loading and really is empty. veGiua() reads this to decide on the welcome
    // screen; the fake DOM has no #wsOnboard, so veKhoiDau() backs out by itself.
    daTai: true,
    S: {
      loai: 'agent',
      chon: { agent: null },
      el: { querySelector: (selector) => (selector === '#wsIdentity' ? identity : null) },
    },
    document: { getElementById: () => chatInput },
    danhSach: () => items,
    dangChon: () => items[0] || null,
    cacBuoc: () => [],
    moPhien: async () => {
      opens++;
      return true;
    },
    chatReady(enabled) {
      chatInput.disabled = !enabled;
    },
    docViTri: () => null,
    taoMoi() {},
    veDanhSach() {},
    vePhai() {},
    avatar: () => '',
    ic: () => '',
    esc: (text) => String(text),
    t: (key) => key,
  });
  vm.runInContext(pickDefault + drawMiddle, sandbox);

  sandbox.chonMacDinh();
  assert.equal(chatInput.disabled, true, 'empty list must disable the chat box');
  assert.equal(opens, 0);
  assert.ok(identity.innerHTML.includes('ws.none_yet'), 'empty list explains itself');
  assert.equal(chatInput.placeholder, 'ws.none_yet');

  items = [{ slug: 'a', name: 'X' }];
  await sandbox.chonMacDinh();
  assert.equal(opens, 1, 'a non-empty list still opens the first session');
}

// studio.js: saving a workflow must behave exactly like saving an assistant.
function checkWorkflowSave() {
  const studioJs = readRepo('dashboard/studio.js');
  const saveHandler = between(
    studioJs,
    'box.querySelector("#saveWf").onclick',
    '    function captureSteps()',
  );
  assert.ok(/nutLuu\.disabled = true/.test(saveHandler), 'saving must lock the button');
  assert.ok(/if \(!saved\.ok\)/.test(saveHandler), 'a failed save must not look like a success');
  assert.ok(
    /alert\(loiLuu\(saved\.error\)\)/.test(saveHandler),
    'server codes go through the dictionary',
  );
  assert.ok(
    /catch \(err\) \{ alert\(t\("ws\.save_failed"\)\)/.test(saveHandler),
    'a thrown save must be reported',
  );
  assert.ok(
    /tuyChon\.onSaved\(saved\)/.test(saveHandler),
    'onSaved needs the response to select the new workflow',
  );
  assert.ok(
    saveHandler.indexOf('editor.classList.remove("open")') > saveHandler.indexOf('if (!saved.ok)'),
    'the editor closes only after the save is confirmed',
  );
  // A machine code from the server (such as "avatar_shape") must never reach an alert as is.
  assert.ok(!/alert\(saved\.error \|\|/.test(studioJs), 'no raw server token in an alert');

  const errorTable = between(studioJs, '  const _MA_LOI_LUU', '  // Bỏ dấu để gõ');
  const sandbox = vm.createContext({ t: (key) => key });
  // A top-level `const` in vm stays lexical and never becomes a context property, so export it by hand.
  vm.runInContext(errorTable + '\nglobalThis.loiLuu = loiLuu;', sandbox);
  assert.equal(sandbox.loiLuu('avatar_shape'), 'ws.err_avatar_shape');
  assert.equal(sandbox.loiLuu('avatar_palette'), 'ws.err_avatar_palette');
  for (const code of ['', undefined, null, 'boom', '__proto__', 'toString'])
    assert.equal(
      sandbox.loiLuu(code),
      'ws.save_failed',
      'unknown codes fall back to the generic line',
    );
}

// Both dictionaries need every key, or the user reads a bare key name.
function checkDictionaries() {
  const keys = ['ws.none_yet', 'ws.err_avatar_shape', 'ws.err_avatar_palette', 'qs.tts_can_mic'];
  for (const lang of ['vi', 'en']) {
    const dictionary = JSON.parse(readRepo('dashboard/i18n/' + lang + '.json'));
    for (const key of keys) assert.ok(dictionary[key], lang + ' thiếu key ' + key);
  }
}

(async () => {
  for (const narrow of [true, false]) await checkAfterSave(narrow);
  await checkEmptyListLocksChat();
  checkWorkflowSave();
  checkDictionaries();
  console.log(
    'OK save retries unavailable session, locks chat when empty, workflow save reports failures',
  );
})().catch((error) => {
  console.error(error);
  process.exit(1);
});
