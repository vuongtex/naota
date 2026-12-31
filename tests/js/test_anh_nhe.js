// Chat pictures go out as a lighter copy (chat-upload.js `lighten`).
//
//     node tests/js/test_anh_nhe.js
//
// The canvas is faked here: what is checked is which files are touched, the size asked for, which copy
// wins, and that any trouble sends the original file.
const path = require('path');
const fs = require('fs');

const root = path.resolve(__dirname, '..', '..', 'dashboard');
const Upload = require(path.join(root, 'chat-upload.js'));

const failed = [];
function check(label, passed) {
  console.log((passed ? 'ok   ' : 'FAIL ') + label);
  if (!passed) failed.push(label);
}

let picture = { width: 4000, height: 3000 };
let alpha = 255;
let sizes = { 'image/jpeg': 200_000, 'image/png': 900_000 };
let drawnAt = null;
let decode = async () => ({ ...picture, close() {} });
globalThis.createImageBitmap = (file) => decode(file);
globalThis.document = {
  createElement: () => {
    const canvas = {
      getContext: () => ({
        fillRect() {},
        drawImage: (p, x, y, w, h) => (drawnAt = [w, h]),
        getImageData: () => ({ data: [0, 0, 0, alpha] }),
      }),
      toBlob: (done, type) => done(new Blob([new Uint8Array(sizes[type])], { type })),
    };
    return canvas;
  },
};
const file = (name, type, size, head = '') =>
  new File([head, new Uint8Array(size - head.length)], name, { type });

(async () => {
  let out = await Upload.lighten(file('IMG_1.jpeg', 'image/jpeg', 5_000_000));
  check('a phone photo becomes a small jpg', out.name === 'IMG_1.jpg' && out.size === 200_000);
  check('its long side is 1920', drawnAt.join() === '1920,1440');

  out = await Upload.lighten(file('Ảnh chụp.png', 'image/png', 3_000_000));
  check('a screenshot takes the lighter of png and jpg', out.name === 'Ảnh chụp.jpg');
  sizes = { 'image/jpeg': 200_000, 'image/png': 90_000 };
  out = await Upload.lighten(file('a.png', 'image/png', 3_000_000));
  check('flat colours stay png', out.name === 'a.png' && out.size === 90_000);
  sizes = { 'image/jpeg': 10_000, 'image/png': 90_000 };
  alpha = 0;
  out = await Upload.lighten(file('logo.png', 'image/png', 3_000_000));
  check('a see-through picture never becomes jpg', out.type === 'image/png');
  alpha = 255;

  picture = { width: 1080, height: 9000 };
  await Upload.lighten(file('cuon.png', 'image/png', 3_000_000));
  check('a very long screenshot keeps its size, or the words cannot be read', drawnAt.join() === '1080,9000');

  const same = async (label, f) => check(label, (await Upload.lighten(f)) === f);
  await same('gif untouched', file('a.gif', 'image/gif', 3_000_000));
  await same('svg untouched', file('a.svg', 'image/svg+xml', 900_000));
  await same('a document untouched', file('a.pdf', 'application/pdf', 900_000));
  await same('an animated webp untouched', file('a.webp', 'image/webp', 900_000, 'RIFF....WEBPVP8X..........ANIM'));
  await same('an animated png untouched', file('a.png', 'image/png', 900_000, '\x89PNG....IHDR.....acTL'));
  picture = { width: 800, height: 600 };
  await same('a small light picture untouched', file('a.jpg', 'image/jpeg', 90_000));
  sizes = { 'image/jpeg': 890_000, 'image/png': 890_000 };
  await same('no real gain: the original goes', file('a.jpg', 'image/jpeg', 900_000));
  decode = async () => {
    throw new Error('cannot decode');
  };
  await same('a picture the browser cannot open: the original goes', file('a.jpg', 'image/jpeg', 900_000));

  const read = (name) => fs.readFileSync(path.join(root, name), 'utf8');
  check(
    'main chat, team chat and the inbox side chat all use it',
    ['app.js', 'teams.js', 'inbox-agent-chat.js'].every((name) => /\.lighten\(/.test(read(name))),
  );

  console.log(failed.length ? `\nFAIL - test_anh_nhe: ${failed.join('; ')}` : '\nOK - test_anh_nhe');
  process.exit(failed.length ? 1 : 0);
})();
