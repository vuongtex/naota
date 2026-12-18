/* Dashboard translation guard.
 *
 *     python tests/run.py i18n
 *
 * Two jobs. First, the Vietnamese and English dictionaries must stay in step (same keys, same
 * {placeholders}, plain text, really translated). Second, and the reason this file exists at all:
 * runnable dashboard code must not drift back to Vietnamese literals. Moving 3,500+ strings into
 * the dictionaries took many rounds, and every unrelated feature fix is a chance to paste a
 * Vietnamese string straight into a file that was already clean. Without a guard nobody notices,
 * and a few months later the file is as dirty as before.
 *
 * The guard used to watch only an opt-in list of migrated files. Now every file under dashboard/
 * must be clean, except the ones in NGOAI_LE_DU_LIEU, where the Vietnamese left is DATA (phrases
 * people say or type, instructions sent to the AI, filter keys). Those files get an exact line
 * budget instead of a free pass.
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const REPO = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../..');
const DASHBOARD = path.join(REPO, 'dashboard');

const readText = (...parts) => fs.readFileSync(path.join(REPO, ...parts), 'utf8');
const readDictionary = (name) => JSON.parse(readText('dashboard', 'i18n', name));

let failures = 0;
function check(label, passed, detail = '') {
  const status = passed ? 'ok  ' : 'FAIL';
  console.log(`${status} ${label}${passed ? '' : '  ' + detail}`);
  if (!passed) failures++;
}

// Short previews for failure messages: the first few offending keys or snippets.
const preview = (items, limit, sep = ', ') => items.slice(0, limit).join(sep);
const keysOf = (pairs) => pairs.map(([key]) => key);

const vi = readDictionary('vi.json');
const en = readDictionary('en.json');
const dictionaries = [
  ['vi.json', vi],
  ['en.json', en],
];
const viKeys = Object.keys(vi).sort();
const enKeys = Object.keys(en).sort();

// Every runnable .js directly under dashboard/ (vendor/ is third party and lives in a subfolder).
const dashboardScripts = fs
  .readdirSync(DASHBOARD)
  .filter((name) => name.endsWith('.js'))
  .sort();

// Letters only Vietnamese uses. Brand names like "Naota" or "Telegram" carry none of them.
const DAU_VIET = /[ăđơưảãạằắẳẵặầấẩẫậẻẽẹềếểễệỉĩịỏõọồốổỗộờớởỡợủũụừứửữựỳỷỹỵ]/i;

/* ---------- Part 1: the two dictionaries agree ---------- */
{
  const missingInEn = viKeys.filter((key) => !(key in en));
  const strayInEn = enKeys.filter((key) => !(key in vi));

  check('vi.json has real content', viKeys.length > 20);
  // A missing translation only falls back to Vietnamese, so it is not fatal, but it is still
  // reported hard so the translator sees what is owed.
  check('en.json has every key of vi.json', missingInEn.length === 0, preview(missingInEn, 8));
  // An extra key is worse: either a key deleted from the source or a typo, and both are text
  // that can never appear on screen.
  check('en.json has no key unknown to vi.json', strayInEn.length === 0, preview(strayInEn, 8));
}

/* ---------- Part 2: entries are plain text, never markup ---------- */
{
  const withMarkup = (dict) =>
    Object.entries(dict).filter(([, text]) => /<[a-z/!]/i.test(String(text)));
  check(
    'vi.json holds no HTML tags',
    withMarkup(vi).length === 0,
    keysOf(withMarkup(vi)).join(', '),
  );
  check(
    'en.json holds no HTML tags',
    withMarkup(en).length === 0,
    keysOf(withMarkup(en)).join(', '),
  );
}

/* ---------- Part 3: {placeholder} names line up ---------- */
{
  const placeholderSignature = (text) => (String(text).match(/\{(\w+)\}/g) || []).sort().join(',');
  const mismatched = viKeys.filter(
    (key) => key in en && placeholderSignature(vi[key]) !== placeholderSignature(en[key]),
  );
  check(
    '{ten} placeholders match between vi and en',
    mismatched.length === 0,
    preview(mismatched, 6),
  );
}

/* ---------- Part 4: no em dash (project-wide rule) ---------- */
const EM_DASH = '\u2014';
for (const [fileName, dict] of dictionaries) {
  const offenders = Object.entries(dict).filter(([, text]) => String(text).includes(EM_DASH));
  check(`${fileName} has no em dash`, offenders.length === 0, keysOf(offenders).join(', '));
}

/* ---------- Part 5: the English file is actually English ---------- */
// Copying Vietnamese into en.json keeps the key check green while users still read Vietnamese.
// Vietnamese-only letters give it away.
{
  const untranslated = Object.entries(en).filter(([, text]) => DAU_VIET.test(String(text)));
  check(
    'en.json contains no Vietnamese text',
    untranslated.length === 0,
    preview(keysOf(untranslated), 6),
  );
}

/* ---------- Part 6: address the reader as "bạn", never "anh" ---------- */
// Naota serves many people. Calling the reader "anh" guesses gender and relationship, and the
// guess is wrong for most readers; this came up after "anh" slipped into freshly added strings.
// Only the standalone pronoun counts. Language and country names ("tiếng Anh", "nước Anh",
// "giọng Anh") are fine and are blanked out before testing, so nobody has to dodge the rule.
{
  const PRONOUN_ANH = /(?<![\p{L}])[Aa]nh(?![\p{L}])/u;
  const COUNTRY_OR_LANGUAGE = /(tiếng|nước|người|giọng)\s+[Aa]nh|[Aa]nh\s+ngữ|toàn\s+Anh/iu;
  const usesAnh = (text) => PRONOUN_ANH.test(String(text).replace(COUNTRY_OR_LANGUAGE, ''));
  for (const [fileName, dict] of dictionaries) {
    const offenders = Object.entries(dict).filter(([, text]) => usesAnh(text));
    check(
      `${fileName} speaks to the reader as "bạn", not "anh"`,
      offenders.length === 0,
      keysOf(offenders).join(', '),
    );
  }
}

/* ---------- Part 6b: static Vietnamese in index.html carries data-i18n ---------- */
// Every Vietnamese text node and title/placeholder/aria value in index.html is tied to a
// dictionary key. This keeps a newly added HTML line from silently staying untranslated.
// Exempt: proper names, and the buttons in SELF_LABELLED_IDS. Those show a TWO-STATE label set by
// JS; a static data-i18n would be wrong because applyDom() re-scans the DOM on every language
// switch and would overwrite the live label, leaving the button wrong half of the time.
//   themeToggle: theme.js sets its title for light or dark.
//   sslToggle:   branding.js sets "Bật SSL" or "Kích hoạt lại" from the certificate state.
{
  const markup = readText('dashboard', 'index.html').replace(
    /<script[\s\S]*?<\/script>|<style[\s\S]*?<\/style>|<!--[\s\S]*?-->/g,
    '',
  );
  const NAME_TEXTS = ['by NAOTA', '1.10×'];
  const SELF_LABELLED_IDS = ['themeToggle', 'sslToggle'];
  const isSelfLabelled = (attrs) =>
    SELF_LABELLED_IDS.some((id) => attrs.includes('id="' + id + '"'));

  const TAG_THEN_TEXT = /<([a-zA-Z0-9]+)((?:[^<>"]|"[^"]*")*)>([^<>]*)/g;
  const untaggedText = [];
  for (const [, , attrs, text] of markup.matchAll(TAG_THEN_TEXT)) {
    const needsKey =
      DAU_VIET.test(text) &&
      !attrs.includes('data-i18n') &&
      !isSelfLabelled(attrs) &&
      !NAME_TEXTS.some((name) => text.includes(name));
    if (needsKey) untaggedText.push(text.trim().slice(0, 50));
  }
  check(
    'index.html: each Vietnamese text node has data-i18n',
    untaggedText.length === 0,
    preview(untaggedText, 5, ' | '),
  );

  // Attribute name -> the companion attribute that ties it to the dictionary.
  const ATTRIBUTE_PAIRS = [
    ['title', 'data-i18n-title'],
    ['placeholder', 'data-i18n-ph'],
    ['aria-label', 'data-i18n-aria'],
  ];
  const OPENING_TAG = /<[a-zA-Z0-9]+((?:[^<>"]|"[^"]*")*)>/g;
  const untaggedAttributes = [];
  for (const [, attrs] of markup.matchAll(OPENING_TAG)) {
    if (isSelfLabelled(attrs)) continue; // JS owns these labels, see SELF_LABELLED_IDS
    for (const [attribute, companion] of ATTRIBUTE_PAIRS) {
      const found = attrs.match(new RegExp('(?<![-\\w])' + attribute + '="([^"]*)"'));
      if (found && DAU_VIET.test(found[1]) && !attrs.includes(companion)) {
        untaggedAttributes.push(`${attribute}=${found[1].slice(0, 40)}`);
      }
    }
  }
  check(
    'index.html: each Vietnamese title/placeholder/aria has data-i18n-*',
    untaggedAttributes.length === 0,
    preview(untaggedAttributes, 5, ' | '),
  );

  // A misspelled key is worse than none: applyDom puts the wrong key itself on screen, and no
  // other test would notice.
  const KEY_ATTRIBUTE = /data-i18n(?:-title|-ph|-aria)?="([^"]+)"/g;
  const unknownKeys = [...markup.matchAll(KEY_ATTRIBUTE)]
    .map((match) => match[1])
    .filter((key) => !(key in vi));
  check(
    'every data-i18n key in index.html exists in vi.json',
    unknownKeys.length === 0,
    preview(unknownKeys, 6),
  );
}

/* ---------- Part 6c: a stale dictionary must not outlive an update ---------- */
// vi.json is fetched without ?v=, so without these guards the browser's heuristic cache keeps an
// old copy: new code asks for a new key and the screen shows the raw key, e.g.
// `models.st_connected`. Three layers, one canary each.
{
  const loader = readText('dashboard', 'i18n', 'index.js');
  check(
    'index.js fetches dictionaries with cache: no-cache (always revalidate, a 304 is cheap)',
    /fetch\("\/static\/i18n\/" \+ ma \+ "\.json", \{ cache: "no-cache" \}\)/.test(loader),
  );
  check(
    'applyDom leaves existing text alone when a translation is missing (no raw key shown)',
    loader.includes('v === el.getAttribute(attr) ? null : v'),
  );

  const server = readText('server', 'main.py');
  check(
    'server sends Cache-Control: no-cache for /static/i18n/*.json',
    server.includes('startswith("/static/i18n/")') &&
      server.includes('resp.headers["Cache-Control"] = "no-cache"'),
  );

  // i18n/index.js itself is served immutable for a year behind ?v=. Changing it without a bump
  // leaves old clients on the old copy forever; this cache fix shipped as v=2, so v >= 2 from now.
  const version = readText('dashboard', 'index.html').match(/\/static\/i18n\/index\.js\?v=(\d+)/);
  check(
    'index.html loads i18n/index.js with v >= 2',
    version && parseInt(version[1], 10) >= 2,
    version ? version[0] : 'không thấy',
  );
}

/* ---------- Part 6d: every key used from JS exists in vi.json ---------- */
// The JS mirror of 6b. An undeclared key makes t() fall back to the key itself, and nothing but a
// user would see it.
// The scan covers the wrapper functions too, not just t(). Modules that node tests require()
// (chat-render, dataview, file-editor, chat-ask, background-strip, chat-acts, task-suggest,
// chat-slash, editor-cmds, graph) cannot call window.t directly, so they go through a wrapper:
// tw(), dich() or graphTw(). A pattern that only knows t( misses them, because after the t of tw(
// comes a w, not a bracket. Scanning the whole folder means new files are covered automatically.
{
  const TRANSLATE_CALL = /(?<![\w.$])(?:window\.)?(?:graphTw|dich|tw|t)\(\s*"([a-z0-9_.]+)"/g;
  // Plain arguments such as "ok" or "vi" have no dot; dictionary keys always do.
  const keysCalledIn = (name) =>
    [...readText('dashboard', name).matchAll(TRANSLATE_CALL)]
      .map((match) => match[1])
      .filter((key) => key.includes('.'));

  let keysSeen = 0;
  const undeclared = [];
  for (const name of dashboardScripts) {
    for (const key of keysCalledIn(name)) {
      keysSeen++;
      if (!(key in vi)) undeclared.push(`${name}:${key}`);
    }
  }
  check(
    'every t(...)/tw(...) key in JS exists in vi.json',
    undeclared.length === 0,
    preview(undeclared, 6),
  );
  // Canary for the scan itself: a broken pattern finds zero keys and stays green forever.
  check(
    'the scan really finds keys in JS (pattern not broken)',
    keysSeen > 500,
    `${keysSeen} khoá`,
  );
  // A total alone would stay green if the tw|dich|graphTw branch were dropped, so look at files
  // that only use the wrappers.
  const wrappersSeen = ['chat-render.js', 'dataview.js', 'graph.js'].every(
    (name) => keysCalledIn(name).length > 0,
  );
  check('keys called through tw()/dich()/graphTw() are found too', wrappersSeen);
}

/* ---------- Part 7: no Vietnamese back in runnable code ---------- */
// Every .js directly under dashboard/, plus i18n/index.js, must keep its runnable code free of
// Vietnamese. Files listed here are the exception: what remains in them is data the feature needs
// (phrases users say or type, text sent to the AI, filter keys). Translating that would break the
// feature, since people still say "naota ơi" with the interface in English.
//
// `tran` is the number of such lines measured today, and it works as a ratchet in BOTH directions:
//   more lines: someone put on-screen text into a data file. Move it to the dictionary.
//   fewer lines: also red, until the budget is lowered to the new count. Leaving slack would
//     reopen exactly that room for an on-screen string to slip in unnoticed.
//   zero lines: remove the file from the table; from then on it must be fully clean.
//
// Folding accents like `.replace(/[đĐ]/g, "d")` needs no entry: writing the letters as escapes
// keeps the behaviour and the file clean (chat-render.js, studio.js and others already do so).
const NGOAI_LE_DU_LIEU = Object.fromEntries(
  [
    [
      'app.js',
      12,
      'context blocks sent to the AI (attached files, the open file) and the prefixes that strip them from the bubble',
    ],
    [
      'chat-slash.js',
      5,
      'the instruction that tells the AI to use a skill, plus accent folding of skill names',
    ],
    [
      'console.js',
      8,
      'keywords that classify the changelog, time units people type, category names used as filter keys, accent folding',
    ],
    [
      'packs.js',
      11,
      'store group names are the data-kho-nhom filter keys; the visible labels already go through tw()',
    ],
    [
      'ui-context.js',
      4,
      'the [NGỮ CẢNH GIAO DIỆN: ...] block for the AI; the server reads these exact labels',
    ],
    ['voice-adaptive-ui.js', 1, 'pattern that picks out the spoken wake phrase "naota ơi"'],
    [
      'voice-chunker.js',
      1,
      'Vietnamese conjunctions used to split sentences for the reading voice',
    ],
    [
      'voice-lang.js',
      2,
      'Vietnamese letters used to recognise the language of the text being read',
    ],
    [
      'voice-turn-policy.js',
      5,
      'patterns that sort what the user says (wait, call, command, not finished yet)',
    ],
    [
      'voice-turn.js',
      13,
      'spoken word lists: asking to wait, asking to stop, particles, conjunctions',
    ],
  ].map(([fileName, tran, vi_sao]) => [fileName, { tran, vi_sao }]),
);

// Comments are welcome to explain things in Vietnamese (a house habit here); only runnable code
// has to be clean. Block comments become empty lines rather than vanishing, so the reported line
// numbers still match the file.
function runnableVietnameseLines(source) {
  const withoutBlockComments = source.replace(/\/\*[\s\S]*?\*\//g, (block) =>
    block.replace(/[^\n]/g, ''),
  );
  const found = [];
  withoutBlockComments.split('\n').forEach((line, index) => {
    if (line.trim().startsWith('//')) return;
    // Trailing comments are cut too. The "not after a colon" condition keeps a URL such as
    // "https://..." intact, where the two slashes are data and not a comment.
    const code = line.replace(/(^|[^:])\/\/.*$/, '$1');
    if (DAU_VIET.test(code)) found.push([index + 1, code]);
  });
  return found;
}

{
  const targets = dashboardScripts.map((name) => ['dashboard/' + name, name]);
  targets.push(['dashboard/i18n/index.js', null]);

  let dataLineTotal = 0;
  for (const [relPath, name] of targets) {
    const hits = runnableVietnameseLines(readText(relPath));
    const sample = preview(
      hits.map(([lineNo, code]) => `${lineNo}: ${code.trim().slice(0, 60)}`),
      3,
      ' | ',
    );
    const allowance = name && NGOAI_LE_DU_LIEU[name];
    if (!allowance) {
      check(
        `${relPath} has no Vietnamese in runnable code`,
        hits.length === 0,
        `${hits.length} dòng (chữ hiện ra thì đưa vào vi.json/en.json) ${sample}`,
      );
      continue;
    }
    dataLineTotal += hits.length;
    check(
      `${relPath}: remaining Vietnamese is data only, at most ${allowance.tran} lines`,
      hits.length <= allowance.tran,
      `${hits.length} dòng - dòng mới là chữ hiện ra thì đưa vào từ điển. ${sample}`,
    );
    let advice = `chỉ còn ${hits.length} dòng: hạ tran xuống ${hits.length}`;
    if (hits.length === 0) advice = 'đã sạch hẳn: bỏ file khỏi NGOAI_LE_DU_LIEU';
    check(
      `${relPath}: budget ${allowance.tran} equals the measured count, no slack`,
      hits.length >= allowance.tran,
      advice,
    );
  }

  // A renamed or deleted file must leave the table, or readers think it is still exempt.
  const staleEntries = Object.keys(NGOAI_LE_DU_LIEU).filter(
    (name) => !dashboardScripts.includes(name),
  );
  check(
    'NGOAI_LE_DU_LIEU names only files that exist',
    staleEntries.length === 0,
    staleEntries.join(', '),
  );
  check(
    'every exception states its reason',
    Object.values(NGOAI_LE_DU_LIEU).every((entry) => String(entry.vi_sao || '').length > 10),
  );
  // Canary for the scanner: a broken pattern or comment stripper finds nothing and stays green.
  // The voice files certainly still hold Vietnamese, so they must be counted.
  check(
    'the scan really finds Vietnamese in the data files (scanner not broken)',
    dashboardScripts.length > 40 && dataLineTotal > 30,
    `${dashboardScripts.length} file, ${dataLineTotal} dòng`,
  );
}

console.log('');
if (failures) {
  console.log(`ĐỎ ${failures} mục`);
  process.exit(1);
}
console.log('Tất cả xanh.');
