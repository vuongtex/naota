/* An image pasted into the chat box must stay viewable afterwards, and say plainly when it has expired.

       node tests/js/test_anh_dinh_kem_trong_chat.js

   The report: an image sent to Naota for reading was not kept in the chat thread, and a pasted image
   could not be zoomed either.

   The user's bubble drew the image with `URL.createObjectURL(file)`, a URL that lives only in the open
   tab, and `clearAttachments()` revoked it RIGHT after sending. On top of that, history stored only
   `{name, kind}`, nothing to point back at. So a freshly sent image was already broken, a reload lost
   it for good leaving only the file name, and it could not be zoomed since it was a bare <img>, outside
   the `a.nt-img-link` the lightbox listens for.

   The chat pane that draws the bubbles now is chat-view.js; lost pictures, long names and HTML in a
   name are held by test_chat_turns.js. This file sends a picture through the whole pane and looks at
   where it points, right after sending and again after a reload, and keeps the contract with the
   lightbox, the dictionary and the CSS. */
const fs = require('fs');
const path = require('path');
const { openTab } = require('./chat_frame_kit.js');

const repoRoot = path.join(__dirname, '..', '..');
const readDashboard = (file) => fs.readFileSync(path.join(repoRoot, 'dashboard', file), 'utf8');
const styleCss = readDashboard('style.css');
const indexHtml = readDashboard('index.html');
const renderJs = readDashboard('chat-render.js');
const viDictionary = JSON.parse(readDashboard(path.join('i18n', 'vi.json')));

const failed = [];
function check(label, passed, detail) {
  const note = !passed && detail ? '  [' + detail + ']' : '';
  console.log((passed ? 'ok   ' : 'FAIL ') + label + note);
  if (!passed) failed.push(label);
}

// ---------- a picture sent for real: where the bubble points, now and after a reload ----------
async function checkSentPicture() {
  const served = '/upload/raw?name=anh.png';
  const body = { ok: true, staged: '/tam/anh.png', name: 'anh.png', kind: 'image', size: 9, url: served };
  const tab = await openTab({
    hosts: { upload: { send: async () => ({ answered: true, status: 200, body }) } },
  });
  tab.win.NaotaAttach.upload({ name: 'anh.png', type: 'image/png', size: 9 });
  await tab.tick(0);
  const thumb = tab.$('attachBar').querySelector('a.the-anhnho');
  check(
    'the attachment bar thumbnail can be zoomed too',
    !!thumb && thumb.classList.contains('nt-img-link') && thumb.getAttribute('href') === served,
  );
  await tab.send('xem ảnh này');
  const picture = (where) => {
    const link = where.all('.tin-nguoi2 a.nt-img-link.kem-anh')[0];
    return link
      ? [link.getAttribute('href'), link.querySelector('img').getAttribute('src'), link.getAttribute('data-img-ten')].join(' ')
      : 'no link';
  };
  const wanted = `${served} ${served} anh.png`;
  check('the bubble points at the server, not at a blob: URL', picture(tab) === wanted, picture(tab));
  const link = tab.all('.tin-nguoi2 a.kem-anh')[0];
  check(
    'the zoom tooltip is fixed when the dictionary arrives late',
    !!link && link.getAttribute('data-i18n-title') === 'chat.att_zoom',
  );
  // The network is gone: only what this browser kept is left to draw from.
  tab.server.down();
  const again = await tab.reload();
  check('a reload still shows the picture (history keeps the url)', picture(again) === wanted, picture(again));

  const el = tab.app.voice.addUser('cũ', { atts: [{ name: 'cu.png', kind: 'image' }] });
  const gone = el.querySelector('.kem-mat3-ghi');
  check(
    'the missing-image frame carries data-i18n so applyDom fixes it when the dictionary arrives late',
    !!gone && gone.getAttribute('data-i18n') === 'chat.att_gone',
  );
}

// ---------- 5. contract with the rest of the dashboard ----------
check(
  'the lightbox reads data-img-ten instead of guessing the name from the path',
  /getAttribute\('data-img-ten'\)/.test(renderJs),
);
check(
  "the lightbox's Download button also knows /upload/raw",
  /\(files\|upload\)\\\/raw/.test(renderJs),
  (renderJs.match(/link\.href = .*/) || [''])[0],
);
check('CSS styles the .kem-mat3 frame', /\.tin-dinh \.kem-mat3\b/.test(styleCss));
check('CSS gives attached images a zoom-in cursor', /\.kem-anh\s*\{[^}]*zoom-in/.test(styleCss));

// ---------- 6. new text is in the dictionary and survives a late dictionary ----------
for (const key of ['chat.att_zoom', 'chat.att_gone', 'chat.att_gone_hint']) {
  check(
    'vi.json has key ' + key,
    typeof viDictionary[key] === 'string' && viDictionary[key].length > 0,
  );
}
check(
  'index.html bumps app.js so the browser drops the old copy',
  /app\.js\?v=(9[89]|\d{3,})/.test(indexHtml),
  (indexHtml.match(/app\.js\?v=\d+/) || [])[0],
);

checkSentPicture()
  .catch((err) => check('the chat pane ran', false, String((err && err.stack) || err)))
  .then(() => {
    console.log();
    if (failed.length) {
      console.log('FAIL ' + failed.length + ': ' + failed.join('; '));
      process.exit(1);
    }
    console.log('Tất cả xanh.');
  });
