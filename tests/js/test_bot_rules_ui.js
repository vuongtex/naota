// Built-in bot rules in the bot form: each rule can be switched off per bot, except "ai_truth"
// (Vietnam's AI law binds the maker of the software, so only its wording can change). Turning a
// rule off asks first and Cancel puts the switch back; an OFF rule shows a visible "Off" marker.
// Runs the "bot rules" block of chatbots.js itself in a vm with tiny stand-ins.
//
//     node tests/js/test_bot_rules_ui.js
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.resolve(__dirname, '..', '..');
const SRC = fs.readFileSync(path.join(ROOT, 'dashboard', 'chatbots.js'), 'utf8');
const VI = JSON.parse(fs.readFileSync(path.join(ROOT, 'dashboard', 'i18n', 'vi.json'), 'utf8'));
const EN = JSON.parse(fs.readFileSync(path.join(ROOT, 'dashboard', 'i18n', 'en.json'), 'utf8'));

let fails = 0;
function check(name, cond, extra) {
  console.log((cond ? 'ok   ' : 'FAIL ') + name + (cond || extra === undefined ? '' : '  ' + JSON.stringify(extra)));
  if (!cond) fails++;
}

const start = SRC.indexOf('\t// ---- bot rules (start)');
const end = SRC.indexOf('\t// ---- bot rules (end)');
check('the rules block exists in chatbots.js', start > 0 && end > start);

const ORDER = [
  'ai_truth', 'ai_first_message', 'reply_language', 'zalo_personal_quiet', 'group_quiet',
  'call_owner', 'honest_delivery', 'send_images', 'split_messages', 'reactions',
];

const ctx = {
  window: { t: (k, o) => k + (o ? JSON.stringify(o) : '') },
  escHtml: (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;'),
  ic: (n) => '<i ' + n + '>',
  infoToggle: () => '<button class="i"></button>',
  infoPanel: (h) => '<div class="chuthich-than">' + h + '</div>',
  sectionHeader: (icon, key) => '<div class="bot-sec-dauh">' + key + '</div>',
  withTrailing: (h) => h,
  postForm: () => Promise.reject(new Error('no net')),
  confirm: () => true,
  setTimeout,
  clearTimeout,
};
vm.createContext(ctx);
vm.runInContext(
  SRC.slice(start, end) +
    '\nthis.api = { BOT_RULES, rulesOffOf, formRulesSection, wireRulesSection, readRulesOff, rulesOffChip, formHonestySection, wireHonestySection };',
  ctx,
);
const api = ctx.api;

// ---- order and ids
check(
  'rule ids and order match the server contract',
  JSON.stringify(api.BOT_RULES.map((r) => r.id)) === JSON.stringify(ORDER),
  api.BOT_RULES.map((r) => r.id),
);
check('only ai_truth is locked', api.BOT_RULES.filter((r) => r.locked).map((r) => r.id).join() === 'ai_truth');

// ---- form html
const html = api.formRulesSection({ rules_off: ['reactions', 'ai_truth', 'unknown'] });
check('every switchable rule has a checkbox', ORDER.slice(1).every((id) => html.includes(`data-rule="${id}"`)));
check('the locked rule has no checkbox, only the "always on" badge', !html.includes('data-rule="ai_truth"') && html.includes('cb.rule_locked') && html.includes('<i lock>'));
check('an OFF rule is drawn unticked with its marker visible', /id="cbRule_reactions" data-rule="reactions">/.test(html) && /data-rule-off="reactions">/.test(html));
check('an ON rule is ticked with its marker hidden', /data-rule="send_images" checked>/.test(html) && /data-rule-off="send_images" hidden>/.test(html));
check('rulesOffOf drops ai_truth and unknown ids', JSON.stringify(api.rulesOffOf({ rules_off: ['reactions', 'ai_truth', 'unknown'] })) === '["reactions"]');
check('every rule has its explanation inside the (i) panel', ORDER.every((id) => html.includes(`<div class="chuthich-than">cb.rule_${id}_info</div>`)));
check('a new bot (null) has every rule on', !/is-off/.test(api.formRulesSection(null)));

// ---- card chip
check('card chip is empty when every rule is on', api.rulesOffChip({ rules_off: [] }) === '' && api.rulesOffChip({}) === '');
check('card chip counts the rules off', api.rulesOffChip({ rules_off: ['reactions', 'send_images'] }).includes('cb.rules_off_count{&quot;count&quot;:2}'));

// ---- fake DOM for the switches
function fakeBox(offIds) {
  const ticks = ORDER.slice(1).map((id) => {
    const handlers = {};
    return {
      id,
      checked: offIds.indexOf(id) < 0,
      getAttribute: () => id,
      addEventListener: (ev, fn) => (handlers[ev] = fn),
      fire: (ev) => handlers[ev] && handlers[ev](),
    };
  });
  const rows = {};
  const markers = {};
  ORDER.slice(1).forEach((id) => {
    const classes = new Set(offIds.indexOf(id) >= 0 ? ['is-off'] : []);
    rows[id] = { classList: { toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)), has: (c) => classes.has(c) } };
    markers[id] = { hidden: offIds.indexOf(id) < 0 };
  });
  return {
    ticks,
    rows,
    markers,
    querySelectorAll: () => ticks,
    querySelector: (sel) => {
      let m = /data-rule-row="([^"]+)"/.exec(sel);
      if (m) return rows[m[1]];
      m = /data-rule-off="([^"]+)"/.exec(sel);
      if (m) return markers[m[1]];
      return null;
    },
  };
}

const box = fakeBox([]);
const asked = [];
let answer = false;
api.wireRulesSection(box, (text) => {
  asked.push(text);
  return answer;
});
const tick = box.ticks.find((t) => t.id === 'call_owner');
tick.checked = false;
tick.fire('change');
check('turning a rule off shows that rule\'s warning', asked.length === 1 && asked[0].startsWith('cb.rule_call_owner_off') && asked[0].includes('cb.rule_off_ask'));
check('Cancel puts the switch back on, marker stays hidden', tick.checked === true && box.markers.call_owner.hidden === true);
answer = true;
tick.checked = false;
tick.fire('change');
check('OK keeps it off and shows the marker', tick.checked === false && box.markers.call_owner.hidden === false && box.rows.call_owner.classList.has('is-off'));
tick.checked = true;
tick.fire('change');
check('turning back on asks nothing and hides the marker', asked.length === 2 && box.markers.call_owner.hidden === true);

const box2 = fakeBox(['reactions', 'split_messages']);
check('readRulesOff returns the full OFF list', JSON.stringify(api.readRulesOff(box2)) === '["split_messages","reactions"]');
check('readRulesOff is [] when all on', JSON.stringify(api.readRulesOff(fakeBox([]))) === '[]');

// ---- save path
check('save sends rules_off as JSON in the honesty fields', /rules_off: JSON\.stringify\(readRulesOff\(box\)\)/.test(SRC));
check('save no longer sends ai_disclosure', !/ai_disclosure: flag/.test(SRC) && !SRC.includes('cbAiDisclose'));
check('the form draws and wires the rules section', SRC.includes('formRulesSection(bot) +') && SRC.includes('wireRulesSection(form.box);'));
check('the bot card shows the rules-off chip', SRC.includes('rulesOffChip(bot) +'));

// ---- wording box
const honest = api.formHonestySection({ name: 'Shop A', ai_disclosure_text: 'x', ai_disclosure_text_problem: 'no AI word' });
check('stored invalid wording shows its reason on open', /id="cbAiCheck" role="status">cb\.ai_text_problem/.test(honest) && honest.includes('no AI word'));
check('no problem: the check line starts hidden', /id="cbAiCheck" role="status" hidden>/.test(api.formHonestySection({ name: 'A' })));
check('"Use the sample" button is there', honest.includes('id="cbAiReset"'));

(async () => {
  const handlers = {};
  const text = { value: '', addEventListener: (ev, fn) => (handlers['t' + ev] = fn) };
  const note = { textContent: 'old', hidden: false };
  const reset = { addEventListener: (ev, fn) => (handlers['r' + ev] = fn) };
  const hbox = { querySelector: (sel) => ({ '#cbAiText': text, '#cbAiCheck': note, '#cbAiReset': reset })[sel] };
  const sent = [];
  api.wireHonestySection(hbox, async (fields) => {
    sent.push(fields.text);
    return fields.text === 'bad' ? { ok: true, valid: false, reason: 'R' } : { ok: true, valid: true, reason: '' };
  });
  text.value = 'ba';
  handlers.tinput();
  text.value = 'bad';
  handlers.tinput();
  await new Promise((r) => setTimeout(r, 500));
  check('typing is debounced into one check', sent.length === 1 && sent[0] === 'bad', sent);
  check('an invalid sentence shows the reason', note.hidden === false && note.textContent.includes('cb.ai_text_bad') && note.textContent.includes('R'));
  text.value = 'Em là trợ lý AI';
  handlers.tinput();
  await new Promise((r) => setTimeout(r, 500));
  check('a valid sentence hides the line', note.hidden === true);
  text.value = 'bad';
  handlers.tinput();
  handlers.rclick();
  await new Promise((r) => setTimeout(r, 500));
  check('"Use the sample" empties the box and cancels the pending check', text.value === '' && note.hidden === true && sent.length === 2);

  // ---- dictionary
  const keys = new Set();
  const re = /'(cb\.(?:rule|rules|s_rules|hint_rules|ai_text)[a-z_]*)'/g;
  let m;
  const block = SRC.slice(start, end);
  while ((m = re.exec(block))) keys.add(m[1]);
  ORDER.forEach((id) => {
    keys.add('cb.rule_' + id);
    keys.add('cb.rule_' + id + '_sub');
    keys.add('cb.rule_' + id + '_info');
    if (id !== 'ai_truth') keys.add('cb.rule_' + id + '_off');
  });
  keys.delete('cb.rule_'); // the prefix itself
  const missing = [...keys].filter((k) => !(k in VI) || !(k in EN));
  check('every key is in vi.json and en.json', missing.length === 0, missing);
  const subs = ORDER.map((id) => 'cb.rule_' + id + '_sub');
  const long = subs.filter((k) => (VI[k] || '').length > 100 || (EN[k] || '').length > 100);
  check('the line shown outside the (i) stays at 100 characters or less', long.length === 0, long);
  check('the old switch keys are gone', !('cb.ai_disclose' in VI) && !('cb.ai_off_warn' in VI));
  check('no em dash in the new text', ![...keys].some((k) => (VI[k] + EN[k]).includes('\u2014')));

  console.log(fails ? `\n${fails} FAIL` : '\nall ok');
  process.exit(fails ? 1 : 0);
})();
