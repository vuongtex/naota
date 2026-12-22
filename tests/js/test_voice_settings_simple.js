/* Thẻ Giọng nói gọn (voice-call-spec mục 5).

   Mic giờ là nút gọi Naota, vì thế trang Cài đặt chỉ giữ lại: dòng "Đang dùng" và Giọng Naota
   (danh sách thay theo đường gọi); mục Nâng cao gồm Đường gọi, Bộ não trả lời nhanh (đã đưa lại),
   Tốc độ đọc, ElevenLabs. Ô nào cũng tự lưu, bỏ hẳn nút Lưu. Những thứ máy tự xử lý (ngôn ngữ
   nghe, im bao lâu thì gửi, ngắt lời, nhịp nói, nghe lại tai nghe, đọc câu trả lời, key OpenAI)
   không còn ô để nhập.

   Phần 1 đọc khung HTML tĩnh và các chỗ nối; phần 2 gọi renderVoiceCard() thật trên một DOM giả
   với từng đường gọi trong ba đường, rồi xem mỗi lần đổi một ô thì thứ gì được lưu.

   Chạy: node tests/js/test_voice_settings_simple.js
   Lưu ý: file này không chứa ký tự gạch dài (em dash). */
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const { khoiTheoId, cacLuaChon } = require('./_khoi_html');

const root = path.join(__dirname, '..', '..');
const doc = (p) => fs.readFileSync(path.join(root, p), 'utf8');
const html = doc('dashboard/index.html');
const cs = doc('dashboard/console.js');
const app = doc('dashboard/app.js');
const vi = JSON.parse(doc('dashboard/i18n/vi.json'));
const en = JSON.parse(doc('dashboard/i18n/en.json'));

let fails = [];
function check(name, cond) {
  console.log((cond ? 'ok   ' : 'FAIL ') + name);
  if (!cond) fails.push(name);
}

// ---- 1. Khung tĩnh: đúng ba ô và Nâng cao, các ô cũ đã gỡ hẳn (không chỉ ẩn) ----
const card = khoiTheoId(html, 'voiceCard');
for (const id of [
  'giongNay',
  'giongGiong',
  'giongThu2',
  'giongAdvanced',
  'giongMay',
  'giongNaoHop',
  'giongNao',
  'giongNaoMohinhHang',
  'giongNaoMohinh',
  'rateChon2',
  'giongEleven',
  'giongElKhoa',
  'giongElGiong',
  'giongDocHang',
  'giongDocGiong',
  'giongDocThu2',
  'giongElGiongChon2',
  'giongElMohinh',
  'giongTthai',
  'v2LastErr',
  'voiceSel',
])
  check(`thẻ Giọng nói có #${id}`, card.includes(`id="${id}"`));
// Đọc từng <option> của ô #giongMay (nằm trong thẻ, đã kiểm ở trên) theo tên thuộc tính: đúng bốn giá trị,
// đúng thứ tự hiện ra, ba mục có nhãn từ điển, ChatGPT Live là tên riêng nên không dịch.
const engineOpts = cacLuaChon(khoiTheoId(card, 'giongMay'));
check(
  'Đường gọi có đủ bốn lựa chọn',
  JSON.stringify(engineOpts.map((o) => o.attrs.value)) === JSON.stringify(['auto', 'chatgpt', 'api', 'basic']) &&
    JSON.stringify(engineOpts.map((o) => o.attrs['data-i18n'] || '')) ===
      JSON.stringify(['settings.vc_engine_auto', '', 'settings.vc_engine_api', 'settings.vc_engine_basic']),
);
check(
  'tên đường gọi viết ChatGPT Live, không có chữ song công',
  card.includes('>ChatGPT Live<') && !/song công/i.test(card + JSON.stringify(vi)),
);
for (const id of [
  'qsTts',
  'recLangSel',
  'endpointSel',
  'qsBarge',
  'adaptiveMode',
  'adaptivePace',
  'adaptiveReset',
  'adaptiveExport',
  'qsMicHome',
  'qsMicFields',
  'vpV2Host',
  'ttsProviderHost',
  'vpSave',
  'testVoiceBtn',
  'vpOaKey',
])
  check(`ô cũ #${id} đã gỡ khỏi index.html`, !html.includes(`id="${id}"`));
check('không còn nút Lưu trong thẻ', !/<button[^>]*>[^<]*Lưu/.test(card));
check(
  'kho giọng Edge #voiceSel ẩn và nằm trong thẻ',
  /<select id="voiceSel" name="voice" hidden/.test(card),
);

// ---- 2. Dây nối ----
check(
  'console.js: thẻ đọc /voice/options?brains=0 (không chờ agy models)',
  /fetch\('\/voice\/options\?brains=0'/.test(cs),
);
check(
  'console.js: mở tab Giọng nói là vẽ lại thẻ',
  /if \(tabName === 'voice'\) renderVoiceCard\(\);/.test(cs),
);
check('console.js: không còn hàm thẻ V2 cũ', !/renderVoiceV2Card/.test(cs));
check(
  'app.js: ngôn ngữ nghe theo ngôn ngữ giao diện',
  /function speechLangForUi\(\)/.test(app) &&
    /const speechLang = speechLangForUi\(\);/.test(app),
);
check(
  'app.js: đổi ngôn ngữ giao diện thì đổi ngôn ngữ nghe',
  /addEventListener\('naota:i18n', \(\) => \{\s*\n\s*const langCode = speechLangForUi\(\);/.test(
    app,
  ),
);
check(
  'app.js: ngắt lời bằng giọng luôn bật',
  /voice\.bargeEnabled = true;/.test(app) &&
    !/getItem\("naota\.bargeIn"\)/.test(app) &&
    !/getItem\('naota\.bargeIn'\)/.test(app),
);
check(
  'app.js: im lặng rồi gửi mặc định 1,2 giây, giữ mức cũ hợp lệ',
  /turnTaker\.opts\.minDelay = \[500, 800, 1200\]\.includes\(endpointMs\) \? endpointMs : 1200;/.test(app) &&
    /minDelay: parseInt\(localStorage\.getItem\('naota\.endpoint'\) \|\| '1200', 10\) \|\| 1200,/.test(
      app,
    ),
);
check(
  'app.js: nút Nghe thử của đường Cơ bản đi qua window.NaotaVoiceSample',
  /window\.NaotaVoiceSample = \(\) => voice\.speak\(/.test(app),
);
check(
  'công tắc Tập trung đã gỡ (im 30 giây thì ngắt, nói là nối lại)',
  !card.includes('id="vcFocus"') && !/vcFocus/.test(cs),
);
for (const k of [
  'settings.vc_title',
  'settings.vc_voice',
  'settings.vc_advanced',
  'settings.vc_engine',
  'settings.vc_engine_auto',
  'settings.vc_engine_api',
  'settings.vc_engine_basic',
  'settings.vc_hear_call',
  'settings.vc_hear_read',
  'settings.vc_hear_basic',
  'settings.vc_now_brain',
  'settings.vc_reason_auto_api',
  'settings.vc_reason_auto_basic',
  'settings.vc_reason_chosen_unavailable',
  'settings.vc_detail_no_cli',
  'settings.vc_detail_no_login',
  'settings.vc_detail_old_cli',
  'settings.vc_saved',
  'settings.vc_group_edge',
  'settings.vc_eleven_opt',
  'settings.vc_read_voice',
  'settings.vc_read_info',
  'settings.vc_el_info',
  'settings.vc_el_voice',
  'settings.vc_el_mine',
  'settings.vc_el_premade',
  'settings.vc_el_loading',
  'settings.vc_el_load_fail',
  'settings.vc_el_custom',
  'settings.vc_el_model',
  'settings.vc_el_model_flash',
  'settings.vc_el_model_v3',
  'settings.vc_el_model_turbo',
  'settings.vc_el_model_v2',
  'settings.vc_openai_note',
  'settings.v2_last_error',
  'settings.vc_brain',
  'settings.vc_brain_hint',
  'settings.vc_brain_auto',
  'settings.vc_brain_auto_pick',
  'settings.vc_brain_main',
  'settings.vc_brain_unavailable',
  'settings.vc_brain_model',
  'settings.vc_brain_model_default',
  'settings.vc_brain_model_default_named',
  'settings.vc_brain_model_missing',
  'settings.vc_brain_model_loading',
])
  check(`i18n vi+en có ${k}`, typeof vi[k] === 'string' && typeof en[k] === 'string');
check(
  'câu lỗi làn nhanh không còn bảo chọn bộ não khác rồi Lưu',
  !/rồi Lưu/.test(vi['settings.v2_last_error']),
);

// ---- 3. Chạy renderVoiceCard() thật trên DOM giả ----
const start = cs.indexOf('\tconst OPENAI_TTS_VOICES');
const end = cs.indexOf('\n\t}\n', cs.indexOf('async function renderVoiceCard()')) + 3;
const src = cs.slice(start, end);

class El {
  constructor(id) {
    this.id = id;
    this.hidden = false;
    this.value = '';
    this.checked = false;
    this.open = false;
    this.textContent = '';
    this._html = '';
    this.options = [];
    this.focused = false;
    this.events = [];
    const cls = new Set();
    this.classList = {
      add: (c) => cls.add(c),
      remove: (c) => cls.delete(c),
      contains: (c) => cls.has(c),
      toggle: (c, on) =>
        on === undefined
          ? cls.has(c)
            ? cls.delete(c)
            : cls.add(c)
          : on
            ? cls.add(c)
            : cls.delete(c),
    };
  }
  set innerHTML(v) {
    this._html = v;
    this.options = [...v.matchAll(/<option value="([^"]*)"( selected)?>([^<]*)<\/option>/g)].map(
      (m) => ({ value: m[1], selected: !!m[2], textContent: m[3] }),
    );
    const sel = this.options.find((o) => o.selected) || this.options[0];
    this.value = sel ? sel.value : '';
  }
  get innerHTML() {
    return this._html;
  }
  focus() {
    this.focused = true;
  }
  dispatchEvent(e) {
    this.events.push(e.type);
  }
}

async function run(options, edgeVoice = 'vi-VN-HoaiMyNeural', models = null) {
  const els = {};
  const $ = (id) => els[id] || (els[id] = new El(id));
  $('voiceCard');
  const edge = $('voiceSel');
  edge.options = ['en-US-EmmaMultilingualNeural', 'vi-VN-HoaiMyNeural'].map((v) => ({
    value: v,
    textContent: v,
  }));
  edge.value = edgeVoice;
  const saves = [],
    refreshes = [];
  const ctx = {
    document: { getElementById: $ },
    _renderGen: 0,
    _settings: {},
    WARN_ICON: '!',
    esc: (s) => String(s),
    t: (k, p) => (p ? k + JSON.stringify(p) : k),
    // /voice/brain-models trả danh sách model của một bộ não, mọi URL khác là /voice/options.
    fetch: async (url) => ({
      json: async () => {
        ctx.urls.push(url);
        if (url.startsWith('/voice/brain-models')) return models || { ok: true, models: [] };
        if (url.startsWith('/voice/elevenlabs/voices'))
          return ctx.elVoices || { ok: false, error: 'no key' };
        ctx.lastUrl = url;
        return options;
      },
    }),
    urls: [],
    saveSetting: async (section, data) => {
      saves.push([section, data]);
      return { ok: true };
    },
    window: {
      NaotaVoiceMode: { refresh: () => refreshes.push(1) },
      NaotaVoiceCatalog: require('../../dashboard/voice-catalog.js'),
    },
    setTimeout: () => 0,
    clearTimeout: () => {},
    Event: class {
      constructor(type) {
        this.type = type;
      }
    },
    Audio: class {
      constructor(src) {
        ctx.played = src;
      }
      play() {
        return Promise.resolve();
      }
      pause() {}
    },
    Date,
    Math,
    Number,
    Array,
    String,
    JSON,
    Promise,
  };
  vm.createContext(ctx);
  vm.runInContext(src + '\nthis.renderVoiceCard = renderVoiceCard;', ctx);
  await ctx.renderVoiceCard();
  return { ctx, els, saves, refreshes };
}
const LIVE = [
  { id: 'chatgpt', voices: ['juniper', 'maple', 'cove'], default_voice: 'juniper' },
  { id: 'gemini', voices: ['Puck', 'Kore'], default_voice: 'Puck' },
];
const base = (call, extra = {}) =>
  Object.assign(
    {
      ok: true,
      call,
      live_providers: LIVE,
      chatgpt_voice: 'juniper',
      voice: { focus_mode: true, live_voice: '' },
      tts: {
        provider: 'edge',
        openai_voice: 'alloy',
        openai_key_set: false,
        elevenlabs_voice: '',
        elevenlabs_key_set: false,
      },
      voice_brain: { id: '', label: '' },
      last_error: {},
    },
    extra,
  );

(async () => {
  // 3a. ChatGPT Live: chín giọng của gói, nghe thử phát mẫu thu sẵn, đổi giọng lưu chatgpt_voice.
  let r = await run(
    base({
      engine: 'chatgpt',
      live_provider: 'chatgpt',
      setting: 'auto',
      reason: 'auto',
      detail: '',
    }),
  );
  const $ = (id) => r.els[id];
  check(
    'ChatGPT Live: đọc options không kèm danh sách bộ não',
    r.ctx.lastUrl === '/voice/options?brains=0',
  );
  // the top lines say what you will hear: the call path and its voice, then the reading voice.
  check(
    'ChatGPT Live: dòng nghe ghi đường gọi kèm giọng (nam/nữ) và giọng đọc',
    $('giongNay').innerHTML.includes(
      'settings.vc_hear_call{"engine":"ChatGPT Live","voice":"Juniper · settings.vc_g_f"}',
    ) && $('giongNay').innerHTML.includes('settings.vc_hear_read'),
  );
  check(
    'ChatGPT Live: ô giọng là giọng của gói, chọn sẵn juniper',
    $('giongGiong').options.length === 3 && $('giongGiong').value === 'juniper',
  );
  check('ChatGPT Live: tốc độ đọc ẩn (chỉ đường Cơ bản)', $('giongRateHang').hidden === true);
  check('ChatGPT Live: Đường gọi hiện Tự động', $('giongMay').value === 'auto');
  $('giongGiong').value = 'maple';
  await $('giongGiong').onchange();
  check(
    'ChatGPT Live: đổi giọng tự lưu chatgpt_voice',
    JSON.stringify(r.saves.at(-1)) === '["voice",{"chatgpt_voice":"maple"}]',
  );
  check(
    'tự lưu xong thì đường gọi của nút mic nạp lại',
    r.refreshes.length === 1 && $('giongTthai').textContent === 'settings.vc_saved',
  );
  // Hear a voice: made on demand by the owner's own ChatGPT session (voice-sample.js).
  const tried = [];
  let letGo;
  r.ctx.window.NaotaLiveSample = {
    play: (voice, hooks) => {
      tried.push(voice);
      hooks.onFetch();
      return new Promise((resolve, reject) => (letGo = { resolve, reject }));
    },
  };
  const breathe = () => new Promise((resolve) => setTimeout(resolve, 5));
  $('giongThu2').onclick();
  check(
    'ChatGPT Live: Nghe thử nhờ phiên ChatGPT đọc giọng đang chọn, nút khoá lại khi chờ',
    tried.join() === 'maple' &&
      $('giongThu2').disabled === true &&
      $('giongThu2').textContent === 'settings.vc_try_busy' &&
      $('giongSampleNote').textContent === 'settings.vc_try_first',
  );
  letGo.resolve();
  await breathe();
  check(
    'ChatGPT Live: nghe xong thì nút mở lại, dòng báo tắt',
    $('giongThu2').disabled === false &&
      $('giongThu2').textContent === 'qs.test_voice' &&
      $('giongSampleNote').hidden === true,
  );
  const saysWhy = async (code, key) => {
    $('giongThu2').onclick();
    letGo.reject(Object.assign(new Error(code), { code }));
    await breathe();
    check(
      `ChatGPT Live: lỗi ${code} thì báo ${key} và nút mở lại`,
      $('giongSampleNote').textContent === key &&
        $('giongSampleNote').hidden === false &&
        $('giongThu2').disabled === false,
    );
  };
  await saysWhy('no_login', 'settings.vc_detail_no_login');
  await saysWhy('quota', 'settings.vc_detail_quota');
  await saysWhy('timeout', 'settings.vc_try_timeout');
  await saysWhy('something new', 'settings.vc_try_failed');
  $('giongMay').value = 'basic';
  await $('giongMay').onchange();
  check(
    'Đường gọi: đổi là tự lưu call_engine',
    r.saves.some((s) => s[1].call_engine === 'basic'),
  );

  // 3b. Live qua API, rơi xuống vì chưa nối ChatGPT: giọng của nhà cung cấp, không có nghe thử.
  r = await run(
    base(
      {
        engine: 'api',
        live_provider: 'gemini',
        setting: 'auto',
        reason: 'auto_api',
        detail: 'no_login',
      },
      { voice: { focus_mode: false, live_voice: 'Kore' } },
    ),
  );
  const now = r.els.giongNay.innerHTML;
  check(
    'Live API: dòng Đang dùng ghi tên nhà cung cấp, lý do rơi xuống và cách bật ChatGPT Live',
    now.includes('call.engine_api{\\"provider\\":\\"Gemini\\"}') &&
      now.includes('settings.vc_reason_auto_api') &&
      now.includes('settings.vc_detail_no_login'),
  );
  check(
    'Live API: ô giọng là giọng Gemini, giữ giọng đã lưu',
    r.els.giongGiong.options.length === 2 && r.els.giongGiong.value === 'Kore',
  );
  check('Live API: không có nút nghe thử', r.els.giongThu2.hidden === true);
  r.els.giongGiong.value = 'Puck';
  await r.els.giongGiong.onchange();
  check(
    'Live API: đổi giọng tự lưu live_voice',
    JSON.stringify(r.saves.at(-1)) === '["voice",{"live_voice":"Puck"}]',
  );

  // 3c. Cơ bản: giọng Edge (+ OpenAI khi có key) + ElevenLabs; chọn giọng là chọn nhà cung cấp.
  r = await run(
    base(
      { engine: 'basic', live_provider: '', setting: 'basic', reason: 'chosen', detail: 'no_cli' },
      {
        voice_brain: { id: 'antigravity', label: 'Antigravity' },
        last_error: { error: 'hết hạn mức', label: 'Antigravity', at: Date.now() / 1000 },
      },
    ),
  );
  const b = r.els;
  check(
    'Cơ bản: Đang dùng kèm bộ não trả lời nhanh, không nhắc ChatGPT Live khi đã chọn Cơ bản',
    b.giongNay.innerHTML.includes('settings.vc_now_brain') && !b.giongNay.innerHTML.includes('vc_detail'),
  );
  check(
    'Cơ bản: giọng Edge đang dùng được chọn sẵn',
    b.giongGiong.value === 'edge:vi-VN-HoaiMyNeural',
  );
  check(
    'Cơ bản: chưa có key OpenAI thì không có giọng OpenAI, có lời nhắc trang Models',
    !b.giongGiong.options.some((o) => o.value.startsWith('openai:')) &&
      b.giongOpenaiGhi.hidden === false,
  );
  check(
    'Cơ bản: có giọng ElevenLabs riêng',
    b.giongGiong.options.some((o) => o.value === 'elevenlabs'),
  );
  check('Cơ bản: tốc độ đọc hiện', b.giongRateHang.hidden === false);
  check(
    'lỗi làn nhanh gần nhất hiện ra',
    b.v2LastErr.hidden === false && b.v2LastErr.innerHTML.includes('settings.v2_last_error'),
  );
  b.giongGiong.value = 'edge:en-US-EmmaMultilingualNeural';
  await b.giongGiong.onchange();
  check(
    'Cơ bản: đổi giọng Edge ghi vào kho #voiceSel (app.js lưu localStorage)',
    b.voiceSel.value === 'en-US-EmmaMultilingualNeural' && b.voiceSel.events.includes('change'),
  );
  // the Edge voice is saved on the server too, so the phone and voice notes use the same voice.
  check(
    'Cơ bản: giọng Edge cũng lưu lên máy chủ',
    JSON.stringify(r.saves.at(-1)) ===
      '["voice",{"tts_provider":"edge","edge_voice":"en-US-EmmaMultilingualNeural"}]',
  );
  b.giongGiong.value = 'elevenlabs';
  await b.giongGiong.onchange();
  // the ElevenLabs block sits right under the list, out of Advanced.
  check(
    'Cơ bản: chọn ElevenLabs là lưu tts_provider, hiện khối ElevenLabs ngay dưới, trỏ vào ô key',
    JSON.stringify(r.saves.at(-1)) === '["voice",{"tts_provider":"elevenlabs"}]' &&
      !(b.giongAdvanced && b.giongAdvanced.open) &&
      b.giongEleven.hidden === false &&
      b.giongElKhoa.focused,
  );
  b.giongElKhoa.value = ' sk_test ';
  await b.giongElKhoa.onchange();
  check(
    'ElevenLabs: key mới tự lưu rồi xoá khỏi ô',
    JSON.stringify(r.saves.at(-1)) === '["voice",{"elevenlabs_key":"sk_test"}]' &&
      b.giongElKhoa.value === '',
  );
  const n = r.saves.length;
  b.giongElKhoa.value = '';
  await b.giongElKhoa.onchange();
  check('ElevenLabs: ô key để trống thì không gửi gì (giữ key cũ)', r.saves.length === n);

  r = await run(
    base(
      {
        engine: 'basic',
        live_provider: '',
        setting: 'auto',
        reason: 'auto_basic',
        detail: 'no_cli',
      },
      {
        tts: {
          provider: 'openai',
          openai_voice: 'nova',
          openai_key_set: true,
          elevenlabs_voice: '',
          elevenlabs_key_set: false,
        },
      },
    ),
  );
  check(
    'Cơ bản tự rơi xuống: nói lý do và cách bật ChatGPT Live',
    r.els.giongNay.innerHTML.includes('settings.vc_reason_auto_basic') &&
      r.els.giongNay.innerHTML.includes('settings.vc_detail_no_cli'),
  );
  check(
    'Cơ bản + OpenAI: giọng OpenAI đang dùng được chọn sẵn',
    r.els.giongGiong.value === 'openai:nova' && r.els.giongOpenaiGhi.hidden === true,
  );
  r.els.giongGiong.value = 'openai:coral';
  await r.els.giongGiong.onchange();
  check(
    'Cơ bản + OpenAI: đổi giọng lưu cả nhà cung cấp lẫn giọng',
    JSON.stringify(r.saves.at(-1)) ===
      '["voice",{"tts_provider":"openai","openai_tts_voice":"coral"}]',
  );

  // 3c2. On ChatGPT Live the reading voice gets its own row.
  const settle0 = () => new Promise((res) => setImmediate(res));
  r = await run(
    base(
      { engine: 'chatgpt', live_provider: 'chatgpt', setting: 'auto', reason: 'auto', detail: '' },
      {
        tts: {
          provider: 'edge',
          openai_voice: 'alloy',
          openai_key_set: false,
          elevenlabs_voice: '',
          elevenlabs_key_set: false,
          elevenlabs_model: '',
          elevenlabs_models: [
            { id: 'eleven_flash_v2_5', vi: true },
            { id: 'eleven_multilingual_v2', vi: false },
          ],
        },
      },
    ),
  );
  const c = r.els;
  check(
    'ChatGPT Live: row Giọng đọc tin nhắn shows with Edge and ElevenLabs, live voices stay above',
    c.giongDocHang.hidden === false &&
      c.giongDocGiong.options.some((o) => o.value === 'elevenlabs') &&
      c.giongDocGiong.value === 'edge:vi-VN-HoaiMyNeural' &&
      c.giongGiong.value === 'juniper',
  );
  check(
    'ChatGPT Live: the Edge note about multilingual voices stays hidden',
    c.giongGiongGhi.hidden === true,
  );
  check(
    'ElevenLabs model list: Flash v2.5 first and picked when nothing is saved',
    c.giongElMohinh.value === 'eleven_flash_v2_5' &&
      c.giongElMohinh.options[0].textContent === 'settings.vc_el_model_flash' &&
      c.giongElMohinh.options[1].textContent === 'settings.vc_el_model_v2',
  );
  c.giongDocGiong.value = 'elevenlabs';
  await c.giongDocGiong.onchange();
  check(
    'ChatGPT Live: picking ElevenLabs as reading voice saves tts_provider, not chatgpt_voice, shows the block',
    JSON.stringify(r.saves.at(-1)) === '["voice",{"tts_provider":"elevenlabs"}]' &&
      c.giongEleven.hidden === false &&
      c.giongElKhoa.focused,
  );
  r.ctx.elVoices = {
    ok: true,
    voices: [
      { id: 'mine1', name: 'Lan clone', category: 'cloned', gender: '', accent: '' },
      { id: '21m00', name: 'Rachel', category: 'premade', gender: 'female', accent: 'american' },
    ],
  };
  c.giongElKhoa.value = 'sk_x';
  await c.giongElKhoa.onchange();
  await settle0();
  await settle0();
  check(
    "ElevenLabs: after the key is saved the account's voices load by name, own voices first",
    r.ctx.urls.includes('/voice/elevenlabs/voices') &&
      c.giongElGiongChon2.hidden === false &&
      c.giongElGiong.hidden === true &&
      c.giongElGiongChon2.options.map((o) => o.value).join() === 'mine1,21m00' &&
      c.giongElGiongChon2.options[1].textContent === 'Rachel · female, american',
  );
  c.giongElGiongChon2.value = '21m00';
  await c.giongElGiongChon2.onchange();
  check(
    'ElevenLabs: picking a voice saves its id',
    JSON.stringify(r.saves.at(-1)) === '["voice",{"elevenlabs_voice":"21m00"}]',
  );
  c.giongElMohinh.value = 'eleven_v3';
  await c.giongElMohinh.onchange();
  check(
    'ElevenLabs: picking a model saves it',
    JSON.stringify(r.saves.at(-1)) === '["voice",{"elevenlabs_model":"eleven_v3"}]',
  );
  r = await run(
    base(
      { engine: 'basic', live_provider: '', setting: 'basic', reason: 'chosen', detail: '' },
      {
        tts: {
          provider: 'elevenlabs',
          openai_voice: 'alloy',
          openai_key_set: false,
          elevenlabs_voice: 'oldid',
          elevenlabs_key_set: true,
          elevenlabs_model: 'eleven_multilingual_v2',
          elevenlabs_models: [
            { id: 'eleven_flash_v2_5', vi: true },
            { id: 'eleven_multilingual_v2', vi: false },
          ],
        },
      },
    ),
  );
  await settle0();
  await settle0();
  check(
    'Basic: no separate reading row, ElevenLabs block open, list failure falls back to the Voice ID box',
    r.els.giongDocHang.hidden === true &&
      r.els.giongEleven.hidden === false &&
      r.els.giongElGiongChon2.hidden === true &&
      r.els.giongElGiong.hidden === false &&
      r.els.giongElGiong.value === 'oldid' &&
      r.els.giongElGiongTin.textContent === 'no key',
  );
  check(
    'Basic: a saved Multilingual v2 is shown as saved',
    r.els.giongElMohinh.value === 'eleven_multilingual_v2',
  );

  // 3f. Live voices carry male/female,
  // grouped; a call voice of the other gender than the reading voice is flagged with a one-click fix.
  r = await run(
    base(
      { engine: 'chatgpt', live_provider: 'chatgpt', setting: 'auto', reason: 'auto', detail: '' },
      { chatgpt_voice: 'cove' },
    ),
  );
  const m = r.els;
  check(
    'live voices grouped female first, each labelled',
    m.giongGiong.innerHTML.indexOf('settings.vc_grp_f') > -1 &&
      m.giongGiong.innerHTML.indexOf('settings.vc_grp_f') <
        m.giongGiong.innerHTML.indexOf('settings.vc_grp_m') &&
      m.giongGiong.options.some((o) => o.textContent === 'Cove · settings.vc_g_m'),
  );
  check(
    'the first row is named the call voice on ChatGPT Live',
    m.giongGiongNhan2.textContent === 'settings.vc_voice_call',
  );
  check(
    'male call voice with a female reading voice is flagged',
    m.giongMismatch.hidden === false &&
      m.giongMismatchFix.textContent ===
        'settings.vc_mismatch_fix{"voice":"Juniper · settings.vc_g_f"}',
  );
  m.giongMismatchFix.onclick();
  await settle0();
  check(
    'one click picks a female call voice, saves it and clears the warning',
    JSON.stringify(r.saves.at(-1)) === '["voice",{"chatgpt_voice":"juniper"}]' &&
      m.giongMismatch.hidden === true,
  );
  check(
    "'saved' shows right beside the field that changed",
    m.giongGiongDaluu.classList.contains('on') &&
      m.giongGiongDaluu.textContent.includes('settings.vc_saved_short'),
  );
  m.giongDocGiong.value = 'edge:en-US-EmmaMultilingualNeural';
  await m.giongDocGiong.onchange();
  check(
    "reading voice saved on the server with its own 'saved' mark",
    JSON.stringify(r.saves.at(-1)) ===
      '["voice",{"tts_provider":"edge","edge_voice":"en-US-EmmaMultilingualNeural"}]' &&
      m.giongDocDaluu.classList.contains('on'),
  );
  r = await run(
    base(
      { engine: 'basic', live_provider: '', setting: 'basic', reason: 'chosen', detail: '' },
      {
        tts: {
          provider: 'edge',
          edge_voice: 'en-US-EmmaMultilingualNeural',
          openai_voice: 'alloy',
          openai_key_set: false,
          elevenlabs_voice: '',
          elevenlabs_key_set: false,
        },
      },
    ),
  );
  check(
    "the Edge voice saved on the server wins over this browser's copy",
    r.els.giongGiong.value === 'edge:en-US-EmmaMultilingualNeural' &&
      r.els.giongMismatch.hidden === true &&
      r.els.giongGiongNhan2.textContent === 'settings.vc_voice' &&
      r.els.giongNay.innerHTML.includes('settings.vc_hear_basic'),
  );

  // 3d. Bộ não trả lời nhanh (theo yêu cầu trả lại ô này để tự chỉnh).
  const CHOICES = [
    { id: 'antigravity', label: 'Antigravity', available: false },
    { id: 'codex', label: 'ChatGPT', available: true },
    { id: 'groq', label: 'Groq', available: false },
  ];
  r = await run(
    base(
      { engine: 'chatgpt', live_provider: 'chatgpt', setting: 'auto', reason: 'auto', detail: '' },
      { brain_choices: CHOICES, brain_auto: 'codex', voice: { mode: 'fast', brain_provider: '' } },
    ),
  );
  const br = r.els.giongNao;
  // đường đang dùng là ChatGPT Live thì cả khối bộ não + Model ẩn, không tải danh sách model.
  check(
    'ChatGPT Live: khối Bộ não trả lời nhanh ẩn, không tải danh sách model',
    r.els.giongNaoHop.hidden === true &&
      !r.ctx.urls.some((u) => u.startsWith('/voice/brain-models')),
  );
  check(
    'Bộ não: Tự động ghi bộ não máy đang chọn, được chọn sẵn',
    br.value === 'auto' &&
      br.options[0].textContent === 'settings.vc_brain_auto_pick{"brain":"ChatGPT"}',
  );
  check(
    'Bộ não: có Bộ não chính và đủ các bộ não, cái chưa sẵn được đánh dấu',
    br.options.map((o) => o.value).join() === 'auto,main,antigravity,codex,groq' &&
      br.options[2].textContent === 'settings.vc_brain_unavailable{"brain":"Antigravity"}' &&
      br.options[3].textContent === 'ChatGPT',
  );
  br.value = 'codex';
  await br.onchange();
  check(
    'Bộ não: chọn một bộ não là lưu làn nhanh với bộ não đó',
    JSON.stringify(r.saves.at(-1)) === '["voice",{"mode":"fast","brain_provider":"codex"}]',
  );
  br.value = 'main';
  await br.onchange();
  check(
    'Bộ não: chọn Bộ não chính là lưu chế độ Chuẩn',
    JSON.stringify(r.saves.at(-1)) === '["voice",{"mode":"standard","brain_provider":""}]',
  );
  br.value = 'auto';
  await br.onchange();
  check(
    'Bộ não: chọn Tự động là xoá bộ não đã chọn',
    JSON.stringify(r.saves.at(-1)) === '["voice",{"mode":"fast","brain_provider":""}]',
  );
  r = await run(
    base(
      { engine: 'basic', live_provider: '', setting: 'basic', reason: 'chosen', detail: '' },
      {
        brain_choices: CHOICES,
        brain_auto: '',
        voice: { mode: 'standard', brain_provider: 'codex' },
      },
    ),
  );
  check('Cơ bản: khối Bộ não trả lời nhanh hiện', r.els.giongNaoHop.hidden === false);
  check('basic path: the Live-only box stays hidden', r.els.giongSongHop.hidden === true);
  check(
    'Bộ não: chế độ Chuẩn đã lưu hiện Bộ não chính; không gói nào sẵn thì Tự động không kèm tên',
    r.els.giongNao.value === 'main' &&
      r.els.giongNao.options[0].textContent === 'settings.vc_brain_auto',
  );
  r = await run(
    base(
      { engine: 'basic', live_provider: '', setting: 'basic', reason: 'chosen', detail: '' },
      {
        brain_choices: CHOICES,
        brain_auto: 'codex',
        voice: { mode: 'fast', brain_provider: 'groq' },
      },
    ),
  );
  check('Bộ não: bộ não chọn tay từ bản cũ được giữ', r.els.giongNao.value === 'groq');
  r = await run(
    base(
      {
        engine: 'api',
        live_provider: 'gemini',
        setting: 'auto',
        reason: 'auto_api',
        detail: 'no_login',
      },
      {
        brain_choices: CHOICES,
        brain_auto: 'codex',
        voice: { mode: 'fast', brain_provider: 'codex', live_voice: 'Kore' },
      },
    ),
  );
  check('Live qua API: khối Bộ não trả lời nhanh cũng ẩn', r.els.giongNaoHop.hidden === true);
  check(
    'Live over an API key: TV filter and reply pace show, defaults on/normal',
    r.els.giongSongHop.hidden === false &&
      r.els.giongSongProactive.value === 'on' &&
      r.els.giongSongTurn.value === 'normal',
  );
  r.els.giongSongTurn.value = 'fast';
  await r.els.giongSongTurn.onchange();
  check(
    'reply pace saves live_turn',
    JSON.stringify(r.saves.at(-1)) === '["voice",{"live_turn":"fast"}]',
  );
  r.els.giongSongProactive.value = 'off';
  await r.els.giongSongProactive.onchange();
  check(
    'TV filter saves live_proactive',
    JSON.stringify(r.saves.at(-1)) === '["voice",{"live_proactive":false}]',
  );
  r = await run(
    base(
      {
        engine: 'basic',
        live_provider: '',
        setting: 'auto',
        reason: 'auto_basic',
        detail: 'no_cli',
      },
      { brain_choices: CHOICES, brain_auto: 'codex', voice: { mode: 'fast', brain_provider: '' } },
    ),
  );
  check(
    'Tự động mà đang rơi xuống Cơ bản: khối Bộ não trả lời nhanh hiện (nó đang được dùng thật)',
    r.els.giongNaoHop.hidden === false,
  );

  // 3e. Model của bộ não: mỗi bộ não nhớ model riêng, danh sách tải riêng cho đúng bộ não.
  const settle = () => new Promise((res) => setImmediate(res));
  const MODELS = {
    ok: true,
    models: [
      { id: 'gpt-a', label: 'GPT A' },
      { id: 'gpt-b', label: 'GPT B' },
    ],
  };
  r = await run(
    base(
      { engine: 'basic', live_provider: '', setting: 'basic', reason: 'chosen', detail: '' },
      {
        brain_choices: CHOICES,
        brain_auto: 'codex',
        voice: {
          mode: 'fast',
          brain_provider: '',
          brain_models: { codex: 'gpt-b', groq: 'llama' },
        },
      },
    ),
    undefined,
    MODELS,
  );
  await settle();
  await settle();
  const ms = r.els.giongNaoMohinh;
  check(
    'Model: Tự động thì chỉnh model của bộ não máy đang chọn, tải đúng danh sách của nó',
    r.els.giongNaoMohinhHang.hidden === false &&
      r.ctx.urls.includes('/voice/brain-models?provider=codex'),
  );
  check(
    'Model: có Mặc định rồi đủ danh sách, model đã lưu được chọn sẵn',
    ms.options.map((o) => o.value).join() === ',gpt-a,gpt-b' &&
      ms.value === 'gpt-b' &&
      ms.options[0].textContent === 'settings.vc_brain_model_default',
  );
  ms.value = 'gpt-a';
  await ms.onchange();
  check(
    'Model: đổi model là lưu kèm tên bộ não',
    JSON.stringify(r.saves.at(-1)) ===
      '["voice",{"brain_model_for":"codex","brain_model":"gpt-a"}]',
  );
  ms.value = '';
  await ms.onchange();
  check(
    'Model: chọn Mặc định là lưu chuỗi rỗng cho bộ não đó',
    JSON.stringify(r.saves.at(-1)) === '["voice",{"brain_model_for":"codex","brain_model":""}]',
  );
  r = await run(
    base(
      { engine: 'basic', live_provider: '', setting: 'basic', reason: 'chosen', detail: '' },
      {
        brain_choices: [{ id: 'claude', label: 'Claude', available: true, default_model: 'haiku' }],
        brain_auto: '',
        voice: { mode: 'fast', brain_provider: 'claude', brain_models: { claude: 'opus-cu' } },
      },
    ),
    undefined,
    { ok: true, models: [{ id: 'sonnet', label: 'Sonnet' }] },
  );
  await settle();
  await settle();
  const mc = r.els.giongNaoMohinh;
  check(
    'Model: Mặc định ghi tên model mặc định của hãng',
    mc.options[0].textContent === 'settings.vc_brain_model_default_named{"model":"haiku"}',
  );
  check(
    'Model: model đã lưu mà danh sách không còn vẫn hiện, được đánh dấu',
    mc.value === 'opus-cu' &&
      mc.options[1].textContent === 'settings.vc_brain_model_missing{"model":"opus-cu"}',
  );
  r = await run(
    base(
      { engine: 'basic', live_provider: '', setting: 'basic', reason: 'chosen', detail: '' },
      {
        brain_choices: CHOICES,
        brain_auto: 'codex',
        voice: { mode: 'standard', brain_provider: '' },
      },
    ),
    undefined,
    MODELS,
  );
  await settle();
  check(
    'Model: Bộ não chính thì ẩn ô Model và không tải danh sách',
    r.els.giongNaoMohinhHang.hidden === true &&
      !r.ctx.urls.some((u) => u.startsWith('/voice/brain-models')),
  );

  if (fails.length) {
    console.log('\nFAIL:', fails.length, fails);
    process.exit(1);
  }
  console.log('\nOK - thẻ Giọng nói gọn');
})().catch((e) => {
  console.error(e);
  process.exit(1);
});
