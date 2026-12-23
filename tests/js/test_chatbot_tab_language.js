/* The tab strip of the Chatbot page when the language changes while the page is open.

       node tests/js/test_chatbot_tab_language.js

   `drawTabs` and `relabelTabs` of conversations.js run for real, with the real dictionaries, over a small stand-in
   of the page. */
'use strict';
const assert = require('assert');
const fs = require('fs');
const path = require('path');

const DASHBOARD = path.join(__dirname, '..', '..', 'dashboard');
const read = (name) => fs.readFileSync(path.join(DASHBOARD, name), 'utf8');
const PAGE = read('conversations.js');
const WORDS = { vi: JSON.parse(read('i18n/vi.json')), en: JSON.parse(read('i18n/en.json')) };
const TAB_KEYS = { inbox: 'ib.tab_inbox', bot: 'ht.tab_bot', kenh: 'ib.tab_kenh', thongke: 'ib.tab_stats' };

/** The source of one function of the page's outer scope (closed by a brace one tab in). */
function sourceOf(name) {
  const from = PAGE.indexOf(`\tfunction ${name}(`);
  assert.ok(from >= 0, `conversations.js has no ${name}`);
  return PAGE.slice(from, PAGE.indexOf('\n\t}\n', from) + 3);
}

/** The page with one tab open. The strip is markup in, buttons out; the open tab only counts who touches it. */
function chatbotPage({ open = 'thongke', waiting = 3 } = {}) {
  const page = { lang: 'vi', onScreen: true, active: null, chosen: [], paneWrites: 0 };
  const title = { textContent: WORDS.vi['page.conversations.label'] };
  const strip = {
    buttons: [],
    set innerHTML(html) {
      if (strip.buttons.includes(page.active)) page.active = null; // the browser drops the focus of a removed button
      strip.buttons = [...html.matchAll(/<button([^>]*)>(.*?)<\/button>/g)].map(([, attrs, inside]) => ({
        dataset: { t: /data-t="(\w+)"/.exec(attrs)[1] },
        current: /aria-current="page"/.test(attrs),
        tip: /title="([^"]*)"/.exec(attrs)[1],
        label: /<span class="ht-tab-t">([^<]*)/.exec(inside)[1],
        count: (/<span class="hthoai-huy"[^>]*>(\d+)/.exec(inside) || [])[1],
        focus() { page.active = this; },
      }));
    },
    querySelectorAll: () => strip.buttons,
    querySelector: (selector) => strip.buttons.find((b) => selector === `[data-t="${b.dataset.t}"]`),
    contains: (el) => strip.buttons.includes(el),
  };
  const pane = { set innerHTML(html) { page.paneWrites++; } };
  const host = { querySelector: (selector) => ({ '.ht-tabs': strip, '.hthoai-tde span': title, '.ht-tab-body': pane })[selector] };
  const code = ['drawTabs', 'relabelTabs'].map(sourceOf).join('\n');
  const names = ['window', 'document', '_host', '_tab', '_whoCounts', '_accounts', 'TABS', 'esc', 'ic', 'selectTab'];
  const made = new Function(...names, `${code}\nreturn { drawTabs, relabelTabs };`)(
    { t: (key) => WORDS[page.lang][key] || key },
    { body: { contains: () => page.onScreen }, get activeElement() { return page.active; } },
    host, open, { you: waiting }, [], Object.keys(TAB_KEYS), (text) => text, () => '<svg></svg>', (tab) => page.chosen.push(tab),
  );
  made.drawTabs();
  return Object.assign(page, { title, strip, speak: (lang) => { page.lang = lang; made.relabelTabs(); } });
}

let red = 0;
function test(name, run) {
  try {
    run();
    console.log('ok   ' + name);
  } catch (err) {
    red++;
    console.log('FAIL ' + name + '\n     ' + err.message);
  }
}

test('the title, the four names and their tooltips follow the language, there and back', () => {
  const page = chatbotPage();
  for (const lang of ['en', 'vi']) {
    page.speak(lang);
    const names = Object.values(TAB_KEYS).map((key) => WORDS[lang][key]);
    assert.deepStrictEqual(page.strip.buttons.map((b) => b.label), names);
    assert.deepStrictEqual(page.strip.buttons.map((b) => b.tip), names);
    assert.strictEqual(page.title.textContent, WORDS[lang]['page.conversations.label']);
  }
});

test('the open tab, the count and what a press does stay the same, and the open tab is not drawn again', () => {
  const page = chatbotPage({ open: 'kenh', waiting: 7 });
  page.speak('en');
  assert.deepStrictEqual(page.strip.buttons.filter((b) => b.current).map((b) => b.dataset.t), ['kenh']);
  assert.strictEqual(page.strip.buttons[0].count, '7');
  page.strip.buttons[1].onclick();
  assert.deepStrictEqual(page.chosen, ['bot']);
  assert.strictEqual(page.paneWrites, 0);
});

test('the focus stays on the tab button that had it, and is never taken from elsewhere', () => {
  const page = chatbotPage();
  page.strip.buttons[2].focus();
  page.speak('en');
  assert.strictEqual(page.active, page.strip.buttons[2]);
  const typing = { dataset: {} };
  page.active = typing;
  page.speak('vi');
  assert.strictEqual(page.active, typing);
});

test('another page is showing: nothing is touched', () => {
  const page = chatbotPage();
  const before = page.strip.buttons;
  page.onScreen = false;
  page.speak('en');
  assert.strictEqual(page.strip.buttons, before);
});

test('one listener for the life of the dashboard, not one for each opening of the page', () => {
  assert.strictEqual((PAGE.match(/'naota:i18n'/g) || []).length, 1);
  assert.ok(PAGE.includes("\n\tif (window.addEventListener) window.addEventListener('naota:i18n', relabelTabs);"));
});

process.exitCode = red ? 1 : 0;
