/* A video opened in Files plays in the page; one the browser cannot play still offers the download.

       node tests/js/test_files_play_video.js   */
const fs = require('fs');
const path = require('path');
const src = fs.readFileSync(path.join(__dirname, '../../dashboard/console.js'), 'utf8');

let fails = 0;
const check = (name, cond) => {
  console.log((cond ? 'ok   ' : 'FAIL ') + name);
  if (!cond) fails++;
};

const list = /const VT_VIDEO_EXTS = (\[[^\]]*\]);/.exec(src);
const exts = list ? eval(list[1]) : [];
check('mp4, webm, mov and m4v', ['.mp4', '.webm', '.mov', '.m4v'].every((e) => exts.includes(e)));
check(
  'both the file list and the search results open them in the page',
  (src.match(/= (?:entry\.type === 'file' && )?viewable\((?:fileInfo|entry)\.ext\);/g) || []).length === 2 &&
    /const viewable = \(ext\) =>[^;]*VT_VIDEO_EXTS\.includes\(ext\)/.test(src),
);
const branch = src.slice(src.indexOf('if (VT_VIDEO_EXTS.includes(ext)) {'));
const body = branch.slice(0, branch.indexOf('return;\n\t\t}\n\t\tif (VT_FRAME_EXTS'));
check('a player with its own controls', /<video src="\$\{_vtRaw\(rel\)\}" controls playsinline/.test(body));
check(
  'a file it cannot play falls back to the download, unless another file was opened meanwhile',
  /onerror = \(\) => \{\s*if \(_neOpenRel !== \(rel \|\| ''\)\) return;[\s\S]*_neRenderDownload\(/.test(body),
);
process.exit(fails ? 1 : 0);
