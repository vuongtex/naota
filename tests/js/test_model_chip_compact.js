// The model chip shows just the model name and stays inside the composer on phones too. While the mouse
// rests on a message's buttons the chat stops following the answer, so Copy does not slide out from under it.
//
//     node tests/js/test_model_chip_compact.js
'use strict';
const fs = require('fs');
const path = require('path');

const dashboardDir = path.join(__dirname, '..', '..', 'dashboard');
const readDashboard = (name) => fs.readFileSync(path.join(dashboardDir, name), 'utf8');
const pickerJs = readDashboard('model-picker.js');
const mobileJs = readDashboard('mobile-chat.js');
const styleCss = readDashboard('style.css');
const consoleCss = readDashboard('console.css');

let failures = 0;
function check(label, passed, detail) {
  const note = !passed && detail ? '  ' + detail : '';
  console.log((passed ? 'ok   ' : 'FAIL ') + label + note);
  if (!passed) failures++;
}

// ---------- model id -> short display name ----------
const prettySource = /function prettyModel\(id\) \{[\s\S]*?\n\t\}/.exec(pickerJs);
check('prettyModel exists', !!prettySource);
const prettyModel = prettySource ? eval('(' + prettySource[0] + ')') : () => '';
const expectedNames = [
  ['claude-opus-4-8-20260101', 'Opus 4.8'],
  ['opus', 'Opus'],
  ['claude-sonnet-4-5', 'Sonnet 4.5'],
  ['claude-opus-5-5', 'Opus 5.5'],
  ['anthropic/claude-sonnet-4.5', 'Sonnet 4.5'],
  ['openai/gpt-4o', 'GPT-4o'],
  ['gpt-5-mini', 'GPT-5 mini'],
  ['gemini-2.5-pro', 'Gemini 2.5 pro'],
  ['grok-4', 'Grok 4'],
  ['qwen3:32b', 'Qwen3 32b'],
];
for (const [modelId, shown] of expectedNames) {
  const actual = prettyModel(modelId);
  check('model name: ' + modelId + ' -> ' + shown, actual === shown, actual);
}

// ---------- chip text and pin ----------
check(
  'chip shows only the model name; provider and pin go to the tooltip',
  /label\.textContent = chipText\(\s*\{ provider: fallbackRoute\.provider, model: fallbackRoute\.model \},\s*runningProvider,\s*\);/.test(
    pickerJs,
  ) &&
    /label\.textContent = chipText\(choice, provider\);/.test(pickerJs) &&
    !/label\.textContent = \(provider \? providerFirstWord/.test(pickerJs) &&
    /const head = provider\s*\? provider\.label \+ ' · '/.test(pickerJs) &&
    /label\.title = head \+ pinTooltip\(\);/.test(pickerJs),
);
// With no model chosen, use the provider's default model when the server reports one, otherwise the
// provider's own name.
check(
  "no model chosen: the default model's name, falling back to the provider name",
  /function chipText\(choice, provider\) \{\s*if \(choice\.model\) return prettyModel\(choice\.model\);\s*if \(knownDefault\(choice\.provider\)\) return prettyModel\(settings\.defaults\[choice\.provider\]\);\s*return provider \? providerFirstWord\(provider\.label\) : 'Model';/.test(
    pickerJs,
  ),
);
// When a fallback card is answering it owns the amber dot (is-fallback); otherwise a broken pin shows.
check(
  'a broken pin is still visible, through the dot colour',
  /classList\.toggle\('is-pin-broken', pinFailed && !fallbackRoute\)/.test(pickerJs) &&
    styleCss.includes('.mauchon-the.is-pin-broken .mauchon-cham { background: var(--warn-ink); }'),
);
check(
  'the session pin stays visible: a pin icon on the chip, spelled out for screen readers',
  /chip\.classList\.toggle\('is-pinned', !!chatPin\)/.test(pickerJs) &&
    /icon\.hidden = !\(chatPin \|\| pinFailed\);/.test(pickerJs) &&
    /icon\.innerHTML = typeof ic === 'function' \? ic\('pin'\)/.test(pickerJs) &&
    /', ' \+ window\.t\('mpick\.pin'\)/.test(pickerJs) &&
    styleCss.includes('.mauchon-ghim[hidden] { display: none; }') &&
    styleCss.includes('.mauchon-the.is-pin-broken .mauchon-ghim { color: var(--warn-ink); }'),
);
check(
  'pinning is unchanged: choosing a model still pins it to the open session',
  /chatPin = \{ provider: provider, model: model \};/.test(pickerJs) &&
    /await postChatModel\(chatId, provider, model\);/.test(pickerJs),
);

// ---------- phone layout ----------
// The chip used to live in the top bar on phones; now it sits in the composer beside the Effort chip just
// like on a computer. mobile-chat.js leaves it alone, the header keeps + on the right, and the picker (still
// a child of the card) is never wider than the screen.
check(
  'phone: chip stays in the composer beside Effort, nothing moves it into the header',
  !/getElementById\(["']mb(Open|Pop)["']\)|insertBefore\(mb(Open|Pop)/.test(mobileJs) &&
    !/#mbOpen|#mbPop/.test(consoleCss) &&
    consoleCss.includes('.man-tren .moi-tro-nut { margin-left: auto; }') &&
    styleCss.includes('.man-giong .mauchon-noi { width: min(340px, calc(100vw - 32px)); }'),
);
check(
  'long model names are cut with ...',
  /#mauchonMohinhChu \{ min-width: 0; overflow: hidden; text-overflow: ellipsis; \}/.test(styleCss) &&
    !styleCss.includes('#hopcCacthe2 .mauchon-the { max-width: 42vw; }'),
);

// Holding the scroll while the mouse aims at a message's button: test_chat_follow.js (H10 to H12).

const longDashes = [String.fromCharCode(0x2014), String.fromCharCode(0x2013)];
check(
  'no em or en dash in the new code',
  ![pickerJs, mobileJs].some((text) => longDashes.some((dash) => text.includes(dash))),
);
process.exit(failures ? 1 : 0);
