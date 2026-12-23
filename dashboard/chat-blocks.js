/* What travels with the owner's words: build the context blocks, and take them
   off again wherever people read. Pure text, no page. */
(function (root, make) {
  const base = typeof require === 'function' ? require('./chat-base.js') : root.NaotaChatBase;
  const api = make(base);
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.NaotaChatBlocks = api;
})(typeof window !== 'undefined' ? window : globalThis, function (base) {
  'use strict';

  const OPEN_FILE = '[FILE ĐANG MỞ trong trình sửa của Naota:';
  const FILES = '[File đính kèm';
  const SCREEN = '[NGỮ CẢNH GIAO DIỆN:';
  const GATE = '[GỬI QUA NAOTA GATE:';
  const OPENERS = [OPEN_FILE, FILES, SCREEN, '[SKILL: ', '[CHẾ ĐỘ KẾ HOẠCH:', '[MỤC TIÊU:', '[CUSTOMER CHAT:', GATE];
  const CLIP = '\u{1F4CE}';
  const BLOCK_END = /\][ \t]*\r?\n[ \t]*\r?\n/;
  const IMAGE = /\.(png|jpe?g|gif|webp|bmp)$/i;

  // The only place with words for the AI. No "]" inside: the server names a chat
  // by cutting at the first one.
  const AI = {
    openFile: 'Đây là file chủ đang mở và đang làm. Hãy đọc file này trước khi trả lời. '
      + 'Khi chủ bảo sửa mà không nêu file nào thì hiểu là file này.',
    readFiles: 'Chỉ đọc các file này rồi trả lời, không tự lưu vào bộ não. Chỉ khi chủ bảo lưu thì mới '
      + 'chuyển nội dung thành ghi chú trong thư mục Sources="{sources}", ảnh gốc để vào Attachments="{attachments}".',
    fileOnly: 'Đọc file đính kèm rồi tóm tắt các ý chính giúp tôi.',
  };
  // Sentences an app wrote for a message that had files and no words.
  const fileOnlySentences = [AI.fileOnly];

  function setWords(words) {
    Object.assign(AI, words);
    if (words.fileOnly) knowFileOnly(words.fileOnly);
  }
  function knowFileOnly(...sentences) {
    sentences.forEach((s) => { if (!fileOnlySentences.includes(s)) fileOnlySentences.push(s); });
  }

  // Leading blocks and what is left. null when a block never closes.
  function peel(text) {
    let rest = String(text == null ? '' : text);
    const blocks = [];
    for (;;) {
      const lead = blocks.length ? rest.replace(/^\s+/, '') : rest;
      const opener = OPENERS.find((o) => lead.startsWith(o));
      if (!opener) return { blocks, rest: blocks.length ? lead : rest };
      const end = BLOCK_END.exec(lead);
      if (!end) return null;
      blocks.push({ opener, text: lead.slice(0, end.index + 1) });
      rest = lead.slice(end.index + end[0].length);
    }
  }

  function strip(text) {
    const p = peel(text);
    return p ? p.rest : String(text == null ? '' : text);
  }

  const baseName = (path) => String(path).split(/[\\/]/).filter(Boolean).pop() || String(path);
  function fileFromPath(path) {
    const name = baseName(path);
    const kind = IMAGE.test(name) ? 'image' : 'file';
    return { name, kind, url: `/upload/raw?name=${encodeURIComponent(name)}`, staged: path };
  }

  function filesOfBlock(text) {
    const lines = text.replace(/\]$/, '').split(/\r?\n/); // older blocks close right behind the last path
    const files = [];
    for (let i = 1; i < lines.length && lines[i].startsWith('- '); i += 1) {
      const path = lines[i].slice(2).trim();
      if (path) files.push(fileFromPath(path));
    }
    const folder = (name) => { const m = new RegExp(`${name}="([^"]*)"`).exec(text); return m ? m[1] : ''; };
    const sources = folder('Sources');
    const attachments = folder('Attachments');
    if (sources || attachments) files.forEach((f) => Object.assign(f, { sources, attachments }));
    return files;
  }

  // Closing lines of an extra message: clip sign, space, path.
  function splitClips(text) {
    const lines = text.replace(/\s+$/, '').split('\n');
    let from = lines.length;
    while (from > 0 && lines[from - 1].startsWith(`${CLIP} `) && /[\\/]/.test(lines[from - 1])) from -= 1;
    const alone = from === 0;
    if (from === lines.length || (!alone && lines[from - 1].trim() !== '')) return { words: text, files: [] };
    const files = lines.slice(from).map((l) => fileFromPath(l.slice(CLIP.length).trim()));
    return { words: lines.slice(0, from).join('\n').replace(/\s+$/, ''), files };
  }

  /* A stored owner message: words to show, files, `said` (what the server sees as
     the owner's words, when that differs from what is shown), gate source. */
  function parse(content) {
    const text = String(content == null ? '' : content);
    const p = peel(text);
    if (!p) return { words: text, files: [], said: '', via: '' };
    let files = [];
    let via = '';
    p.blocks.forEach((b) => {
      if (b.opener === FILES) files = files.concat(filesOfBlock(b.text));
      if (b.opener === GATE) via = base.cut(b.text.slice(GATE.length).replace(/\]$/, '').split('.')[0].trim(), 40).replace(/…$/, '');
    });
    const clips = splitClips(p.rest);
    files = files.concat(clips.files);
    let words = clips.words;
    let said = '';
    if (files.length && fileOnlySentences.includes(words.trim())) { said = words.trim(); words = ''; }
    return { words, files, said, via };
  }

  // ---- building -------------------------------------------------------------
  const clean = (text) => String(text || '').replace(/[[\]\s]+/g, ' ').trim();
  const block = (text) => (text ? `${text}]\n\n` : '');

  function screenBlock({ page, selection, interruptedAt, voice } = {}) {
    const parts = [];
    const where = clean(page);
    if (where && where !== 'chat' && where !== 'home') parts.push(`trang=${where}`);
    const picked = base.cut(clean(selection), 600);
    if (picked) parts.push(`chọn="${picked}"`);
    const broken = base.cut(clean(interruptedAt), 240);
    if (broken) parts.push(`ngắt_lời="${broken}"`);
    if (voice) parts.push('kênh=giọng');
    return block(parts.length ? `${SCREEN} ${parts.join('; ')}` : '');
  }

  const openFileBlock = (abs) => block(abs ? `${OPEN_FILE} ${abs}\n${AI.openFile}` : '');

  function filesBlock(files, forSkill) {
    if (!files || !files.length) return '';
    const from = files.find((f) => f.sources || f.attachments) || {};
    const sources = from.sources || '';
    const attachments = from.attachments || '';
    const lines = files.map((f) => `- ${f.staged}`).join('\n');
    if (forSkill) return block(`${FILES} (đường dẫn), Sources="${sources}", Attachments="${attachments}":\n${lines}\n`);
    const words = AI.readFiles.replace('{sources}', () => sources).replace('{attachments}', () => attachments);
    return block(`${FILES} để ĐỌC (đường dẫn):\n${lines}\n${words}`);
  }

  // core: the owner's words, with a ready-made skill, plan or goal block before them.
  function compose({ openFile, screen, files, skill, core }) {
    return openFileBlock(openFile) + screenBlock(screen) + filesBlock(files, skill) + core;
  }
  function steerMessage(core, files) {
    const lines = (files || []).map((f) => `${CLIP} ${f.staged}`).join('\n');
    return lines ? `${core}\n\n${lines}` : core;
  }

  // ---- hidden blocks of an answer -------------------------------------------
  const HIDDEN = /<!--\s*NAOTA_[A-Z_]+[\s\S]*?-->/g;
  const HIDDEN_OPEN = /<!--\s*(?:N(?:A(?:O(?:T(?:A(?:_[\s\S]*)?)?)?)?)?)?$/;
  // Also hides a block still being written, or one that never closes.
  function visible(text) {
    return String(text || '').replace(HIDDEN, '').replace(HIDDEN_OPEN, '');
  }
  function jobBlock(title) {
    const json = JSON.stringify({ kind: 'voice', status: 'giao', title: base.cut(String(title), base.N.TITLE) });
    return `\n\n<!-- NAOTA_VIEC: ${json.replace(/>/g, '\\u003e')} -->`;
  }

  return {
    AI, CLIP, SCREEN_PREFIX: SCREEN, setWords, knowFileOnly, strip, parse, peel, fileFromPath, baseName,
    screenBlock, openFileBlock, filesBlock, compose, steerMessage, visible, jobBlock,
  };
});
