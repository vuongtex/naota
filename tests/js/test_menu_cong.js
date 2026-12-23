/* Composer "+" menu: when it looks at the connections, and where Ctrl+U works.

       node tests/js/test_menu_cong.js

   Order of the entries, keyboard, files of the brain, commands and partners are held by
   test_chat_composer.js ("4 ...", "ex.3 4", "ex.7 4") and test_composer_menu_details.js ("N28"). */
'use strict';
const { openTab, Event } = require('./chat_frame_kit.js');

const fails = [];
function check(name, cond) {
  console.log((cond ? 'ok   ' : 'FAIL ') + name);
  if (!cond) fails.push(name);
}

async function main() {
  let page = 'chat';
  const tab = await openTab({ hosts: { page: { current: () => page } } });
  const { server } = tab;

  let picks = 0;
  tab.$('fileInput').addEventListener('click', () => { picks += 1; });
  const ctrlU = () => {
    const event = new Event('keydown', { key: 'u', ctrlKey: true, bubbles: true });
    tab.win.document.body.dispatchEvent(event);
    return event.defaultPrevented;
  };
  check('Ctrl+U picks a file on the chat page and blocks the browser default', ctrlU() && picks === 1);
  page = 'settings';
  check('Ctrl+U does nothing where the composer is not on screen', !ctrlU() && picks === 1);
  page = 'chat';

  let health = { 1: { ok: false, message: 'hết hạn' } };
  server.routes['/connect/health'] = () => ({ body: { health } });
  server.routes['/connect/catalog'] = () => ({ body: { catalog: [], connections: [{ id: 1, label: 'Kho' }] } });
  const hint = () => {
    const row = tab.$('plusMenu').querySelector('[data-id="connections"]');
    const el = row.querySelector('.hopc-mi-nhac');
    return el ? el.textContent : '';
  };
  tab.$('plusBtn').click();
  await tab.tick(0);
  check('a broken connection is counted in the menu', hint() === 'cp.conn_bad 1');
  tab.win.NaotaComposerMenu.close();
  health = { 1: { ok: true } };
  tab.$('plusBtn').click();
  await tab.tick(0);
  check('the count is refreshed each time the menu opens', hint() === '');

  if (fails.length) {
    console.log('\nFAIL - test_menu_cong: ' + fails.length);
    process.exit(1);
  }
  console.log('\nOK - test_menu_cong: all pass');
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
