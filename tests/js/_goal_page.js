// The goal card and the Auto block of an assistant under Node, with the real words of the app.
'use strict';

const fs = require('fs');
const path = require('path');

const DASHBOARD = path.join(__dirname, '..', '..', 'dashboard');
const words = JSON.parse(fs.readFileSync(path.join(DASHBOARD, 'i18n', 'vi.json'), 'utf8'));

function t(key, vars) {
  return String(words[key] || key).replace(/\{(\w+)\}/g, (whole, name) =>
    vars && vars[name] != null ? String(vars[name]) : whole);
}

// {cards, auto, box(id)}. Requests, events and window.NaotaInfo are the test's own globals, read when needed.
function load() {
  const boxes = {};
  const box = (id) => {
    boxes[id] = boxes[id] || { innerHTML: '', isConnected: true, contains: () => false, querySelectorAll: () => [] };
    return boxes[id];
  };
  const doc = {
    readyState: 'complete', documentElement: { lang: 'vi' }, activeElement: null,
    addEventListener() {}, querySelectorAll: () => [], getElementById: (id) => boxes[id] || null,
  };
  const win = {
    t, document: doc, setTimeout, addEventListener() {},
    get NaotaInfo() { return global.window && global.window.NaotaInfo; },
    dispatchEvent: (event) => global.window && global.window.dispatchEvent && global.window.dispatchEvent(event),
    CustomEvent: class { constructor(type) { this.type = type; } },
    fetch: (url, init) => global.fetch(url, init),
    confirm: () => true,
  };
  const cards = require(path.join(DASHBOARD, 'chat-resonance.js'))(win);
  const auto = require(path.join(DASHBOARD, 'resonance-agent.js'))(win, cards);
  cards.configure({ brain: () => 'brain' });
  return { cards, auto, box };
}

// The side panel of one assistant, as the page shows it.
async function panelHtml(row, session, goals) {
  const { auto, box } = load();
  const given = global.fetch;
  global.fetch = async (url) => ({
    status: 200,
    json: async () => (url.includes('/resonance/goals') ? { ok: true, goals: goals || [] }
      : { ok: true, agents: [row], session, unassigned: 0, orphans: [] }),
  });
  try {
    await auto.mount(box('panel'), { slug: row.slug });
  } finally {
    global.fetch = given;
  }
  return box('panel').innerHTML;
}

// The block on the Settings page.
async function settingsHtml(data) {
  const { auto, box } = load();
  const given = global.fetch;
  box('resonanceTroly2');
  global.fetch = async () => ({ status: 200, json: async () => ({ ok: true, unassigned: 0, orphans: [], ...data }) });
  try {
    await auto.refreshSettings();
  } finally {
    global.fetch = given;
  }
  return box('resonanceTroly2').innerHTML;
}

module.exports = { load, panelHtml, settingsHtml, t };
