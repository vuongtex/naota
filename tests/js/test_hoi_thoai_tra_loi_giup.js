/* "A.I. reply", ô bản nháp và "Ask the A.I. to answer this" trong hộp thư. Phần lớn canh theo cấu trúc mã; hàm dựng
   ô nháp của inbox-v5.js thì chạy thật.

       node tests/js/test_hoi_thoai_tra_loi_giup.js

   Trước kia trên ô soạn có hai nút ("trả lời tin này" và "gợi ý trả lời"). Chatbot v5 thay bằng:
     1. Ô soạn có Send (gửi đúng từng chữ) và "A.I. reply". Chữ đã gõ là LỆNH cho A.I.; để trống thì A.I. tự đọc
        cuộc chat rồi tự viết. Kết quả luôn là bản nháp, không bao giờ tự gửi.
     2. Bản nháp (từ chế độ soạn nháp hoặc từ một lệnh) nằm trong khung viền nét đứt với Discard / Rewrite / Send.
        Rewrite hỏi lại bằng đúng lệnh cũ; chữ chủ đã sửa không mất qua các lần vẽ lại 5 giây; Send đi qua POST /draft.
     3. Dưới tin mà bot đã im: "Ask the A.I. to answer this" trả lời và gửi luôn.
*/
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.join(__dirname, '..', '..');
const src = (f) => fs.readFileSync(path.join(ROOT, f), 'utf8');
const CV = src('dashboard/conversations.js');
const V5SRC = src('dashboard/inbox-v5.js');
const CSS = src('dashboard/inbox-v5.css');
const VI = JSON.parse(src('dashboard/i18n/vi.json'));
const EN = JSON.parse(src('dashboard/i18n/en.json'));

const fails = [];
const check = (name, cond, extra) => {
  console.log((cond ? 'ok   ' : 'FAIL ') + name + (!cond && extra ? '  [' + extra + ']' : ''));
  if (!cond) fails.push(name);
};
const fnBody = (sig) => {
  const i = CV.indexOf(sig);
  if (i < 0) return '';
  const j = CV.indexOf('\n\t}\n', i);
  return CV.slice(i, j);
};

const win = {
  t: (k, v) =>
    k +
    (v
      ? '#' +
        Object.keys(v)
          .map((x) => v[x])
          .join(',')
      : ''),
};
const ctx = { window: win, console, String, Object, Array, Number, JSON };
vm.createContext(ctx);
vm.runInContext(V5SRC, ctx);
const V = win.NaotaInboxV5;

// ---- 1. composer ----
const COMP = fnBody('function composeHtml(conv) {');
check(
  "composer: one box, 'A.I. reply' next to Send (only when a bot is on duty)",
  /class="hthu-cin"/.test(COMP) &&
    /\(hasBot\s*\? '<button type="button" class="s-btn-ghost hthu-hoi hthu-hinh-nut"/.test(COMP) &&
    /class="s-btn hthoai-gui hthu-hinh-nut"/.test(COMP),
);
// The A.I. button had gone from the private composer.
check(
  "'A.I. reply' also in the 'Message privately' composer, with its own hint, and the thread's draft hidden there",
  !/hasBot && !privTarget/.test(COMP) &&
    /t\(privTarget \? 'ht\.priv_ai_t' : 'ib\.ai_reply_t'\)/.test(COMP) &&
    /if \(privTarget\) draftObj = null;/.test(COMP),
);
check(
  "no notes around the reply box; a personal account says 'Send as <name>' in the placeholder",
  !/ib\.send_takes_over|ib\.cmd_hint|ht-compose-note/.test(COMP) &&
    /var accountName = channel\.kind === 'account' \? accLabel\(conv\) \|\| channel\.nhan : '';/.test(
      COMP,
    ) &&
    /t\(hasBot \? 'ib\.cin_ph_as_ai' : 'ib\.cin_ph_as', \{ ten: accountName \}\)/.test(COMP),
);
const AI = fnBody('async function aiReply(conv, instruction, origin) {');
check(
  "'A.I. reply' sends the typed text as the instruction, always as a draft, and asks for the streamed stages",
  /var payload = \{ mode: 'draft', instruction: instruction \|\| '', stream: '1' \};/.test(AI) &&
    /\/ai-reply', \{\s*method: 'POST',\s*body: fd\(payload\),?\s*\}/.test(AI),
);
check(
  "in the private composer it names the comment (private_to) and the answer fills the box, never the thread's draft",
  /var privTarget = origin === 'ask' \? privOn\(conv\) : null;/.test(AI) &&
    /if \(privTarget\) payload\.private_to = privTarget\.cid;/.test(AI) &&
    /if \(result\.private\) \{/.test(AI) &&
    /input\.value = String\(result\.text \|\| ''\)/.test(AI) &&
    /privOn\(conv\) && _conv && _conv\.id === conv\.id/.test(AI),
);
check(
  "the A.I. button passes what is typed; Rewrite passes the draft's own order",
  /aiReply\(conv, input\.value\.trim\(\), 'ask'\)/.test(CV) &&
    /aiReply\(conv, draft\.instruction \|\| '', 'redo'\)/.test(CV),
);
check(
  'while the A.I. writes, its buttons are locked and say so (no double press)',
  /if \(_aiBusy\) return;/.test(AI) &&
    /_aiBusy === 'ask' \? spin\(\) : ic\('sparkles'\)/.test(COMP) &&
    /_aiBusy \? ' disabled' : ''/.test(COMP),
);
check(
  'after a good answer the order leaves the box; an error or a silent A.I. says it in one line',
  /var input = origin === 'ask' && /.test(AI) &&
    /if \(sameBox\) input\.value = ''/.test(AI) &&
    /ht\.act_fail/.test(AI) &&
    /ib\.ai_silent/.test(AI),
);
check(
  'lỗi mạng cũng được báo, không nuốt',
  /catch \(err\) \{\s*failText = err\.message;\s*\}/.test(AI),
);

// ---- 2. draft box ----
const d1 = V.draftHtml({ text: 'Dạ <b>', instruction: 'báo giá sỉ' }, '', null);
// The owner's order is NOT repeated over the draft (owner: it took half the phone screen); the title says
// only that Naota followed the order, and the order itself stays in a hover tooltip.
check(
  'draft box: a short title without the order, the text editable and escaped, Discard / Rewrite / Send',
  /<span title="báo giá sỉ">ib\.dr_cmd<\/span>/.test(d1) &&
    d1.split('báo giá sỉ').length === 2 &&
    /<textarea class="hthu-nhap-chu" rows="3">Dạ &lt;b&gt;<\/textarea>/.test(d1) &&
    /ib-dr-drop/.test(d1) &&
    /ib-dr-redo/.test(d1) &&
    /ib-dr-send/.test(d1),
);
check(
  'a draft of the drafts mode has no order in its title',
  /ib\.dr_ready/.test(V.draftHtml({ text: 'x' })),
);
const d2 = V.draftHtml({ text: 'x' }, 'send', (n) => '[' + n + ']');
check(
  'while sending, the three buttons are disabled and Send spins',
  (d2.match(/ disabled/g) || []).length === 3 && /\[loader\] ib\.dr_send/.test(d2),
);
check(
  'the draft box shows whenever the chat has a waiting draft, whatever the mode',
  /var draftObj = conv\.draft && String\(conv\.draft\.text \|\| ''\)\.trim\(\) \? conv\.draft : null;/.test(
    COMP,
  ) && /draftObj && view\s*\? view\.draftHtml\(draftObj/.test(COMP),
);
check(
  "the owner's edits to the draft survive the 5-second redraw (same draft only)",
  /if \(_draftEdit && _draftEdit\.ts === draft\.ts\) draftEl\.value = _draftEdit\.text;/.test(CV) &&
    /draftEl\.oninput = function \(\) \{\s*_draftEdit = \{ ts: draft\.ts, text: draftEl\.value \};\s*syncLearn\(\);\s*\};/.test(
      CV,
    ),
);
// "Bot học câu này" (owner 2026-11-19): ticked by default; shown with the owner's order, revealed once the owner rewrites.
check(
  "draft box: a ticked 'Bot học câu này', shown when the draft carries the owner's order",
  /<label class="hthu-dr-learn" title="ib\.dr_learn_t"><input type="checkbox" class="ib-dr-learn-c" checked> <span>ib\.dr_learn<\/span><\/label>/.test(
    d1,
  ),
);
check(
  'draft box: hidden on a plain A.I. draft until the owner rewrites it',
  /<label class="hthu-dr-learn" hidden/.test(V.draftHtml({ text: 'x' })) &&
    /learnRow\.hidden = !\(\s*String\(draft\.instruction \|\| ''\)\.trim\(\) \|\|\s*draftEl\.value\.trim\(\) !== String\(draft\.text \|\| ''\)\.trim\(\)\s*\)/.test(
      CV,
    ),
);
check(
  'the tick survives the 5-second redraw (same draft only)',
  /if \(_draftLearn && _draftLearn\.ts === draft\.ts\) learnBox\.checked = _draftLearn\.on;/.test(
    CV,
  ),
);
const SEND = fnBody('async function sendDraft(conv) {');
check(
  'Send posts the edited text to /draft action=send, with learn only when the tick is shown and on',
  /\/draft', \{\s*method: 'POST',\s*body: fd\(\{ action: 'send', text: draftText, learn: learnFlag \}\),?\s*\}/.test(
    SEND,
  ) &&
    /var learnFlag = learnBox && learnRow && !learnRow\.hidden && learnBox\.checked \? '1' : '0';/.test(
      SEND,
    ),
);
check(
  'a learned reply says so in a toast',
  /if \(resp && resp\.learned\) toast\(window\.t\('ib\.t_learned'\)\);/.test(SEND),
);
check(
  'the learn keys are in vi and en, the label short',
  ['ib.dr_learn', 'ib.dr_learn_t', 'ib.t_learned'].every((k) => VI[k] && EN[k]) &&
    // Nhãn ô tick: ngắn, nói về bot (chữ lấy theo khoá, không ghim nguyên văn).
    /\bbot\b/i.test(VI['ib.dr_learn']) &&
    VI['ib.dr_learn'].length <= 20 &&
    /\bbot\b/i.test(EN['ib.dr_learn']) &&
    EN['ib.dr_learn'].length <= 24 &&
    VI['ib.dr_learn_t'].length <= 100 &&
    EN['ib.dr_learn_t'].length <= 100,
);
check(
  'Discard posts action=discard and says so in a toast',
  /\/draft', \{\s*method: 'POST',\s*body: fd\(\{ action: 'discard' \}\),?\s*\}/.test(
    fnBody('async function dropDraft(conv) {'),
  ) && /toast\(window\.t\('ib\.t_dropped'\)\)/.test(CV),
);

// ---- 3. ask the A.I. now ----
const NOW = fnBody('async function askNow(conv) {');
check(
  "'Ask the A.I. to answer this' answers and sends now (mode send)",
  /\/ai-reply', \{\s*method: 'POST',\s*body: fd\(\{ mode: 'send' \}\),?\s*\}/.test(NOW),
);
check(
  'gửi hỏng mà A.I. đã soạn: chữ đổ vào ô nhập để chủ gửi tay, kèm dòng báo lỗi',
  /if \(failText && result\.text\)/.test(NOW) &&
    /input\.value = result\.text/.test(NOW) &&
    /ht\.act_send_failed/.test(NOW),
);
check(
  'gửi xong nói có dạy bot hay không (taught)',
  /result\.taught \? 'ib\.t_sent_taught' : 'ib\.t_sent'/.test(NOW),
);
check('giao diện đọc bot_running từ server', /_running = !!data\.bot_running/.test(CV));
check(
  'đổi cuộc chat thì bỏ dòng ghi chú cũ và bản sửa nháp cũ',
  /_chon = convId;\s*_threadSig = '';\s*_actNote = null;/.test(CV) &&
    /if \(convId !== _chon\) \{[^}]*_draftEdit = null;/.test(CV),
);

// ---- 4. "A.I. is writing" box (owner 2026-11-18: a still button made people think it had broken) ----
check(
  "the page's icon helper passes options, so a loader can spin",
  /var ic = function \(name, options\) \{\s*return window\.ic \? window\.ic\(name, options\) : '';\s*\};/.test(
    CV,
  ) &&
    /var spin = function \(\) \{\s*return ic\('loader', \{ cls: 'ic-spin' \}\);\s*\};/.test(CV) &&
    !/ic\(["']loader["']\)/.test(CV),
);
check(
  'while it writes for this chat, the live box stands where the draft lands',
  /var aiWriting =\s*\(_aiBusy === 'ask' \|\| _aiBusy === 'redo'\) && _aiWork && _aiWork\.conv === conv\.id;/.test(
    COMP,
  ) &&
    /\(aiWriting && view\s*\? view\.workingHtml\(aiWorkView\(\), ic\)\s*: draftObj && view\s*\? view\.draftHtml\(/.test(
      COMP,
    ),
);
check(
  'stages from the stream repaint only the box, a one-second ticker moves the seconds, the ticker stops at the end',
  /evt\.type === 'stage'/.test(AI) &&
    /paintAiWork\(\)/.test(AI) &&
    /startAiTick\(\);/.test(AI) &&
    /stopAiTick\(\);/.test(AI) &&
    /setInterval\(paintAiWork, 1000\)/.test(CV) &&
    !/function startAiTick\(\) \{[^}]*stopAiTick/.test(CV) &&
    CV.indexOf('_aiWork = { stage:') < CV.indexOf('startAiTick();'),
);
const RS = fnBody('async function readAiStream(resp, onChunk) {');
check(
  'the stream reader keeps the final answer, falls back to plain JSON, and says when the stream was cut',
  /parsed\.type === 'done'/.test(RS) &&
    /text\/event-stream/.test(RS) &&
    /await resp\.json\(\)/.test(RS) &&
    /lost: true/.test(RS) &&
    /ib\.aiw_lost/.test(AI),
);
win.t = (k, v) =>
  k +
  (v
    ? '#' +
      Object.keys(v)
        .map((x) => v[x])
        .join(',')
    : '');
const w1 = V.workingHtml(
  { stage: 'Đang <viết>', secs: '7 giây', slow: false, order: 'báo giá' },
  (n, o) => '[' + n + (o ? '+' : '') + ']',
);
check(
  'working box: pulsing sparkle, stage escaped and announced, seconds, the order, three moving lines, slow note hidden',
  /class="hthu-nhap hthu-aiw"/.test(w1) &&
    /\[sparkles\]/.test(w1) &&
    /role="status" aria-live="polite">Đang &lt;viết&gt;</.test(w1) &&
    /class="hthu-aiw-s">7 giây</.test(w1) &&
    /ib\.aiw_order#báo giá/.test(w1) &&
    (w1.match(/<span><\/span>/g) || []).length === 3 &&
    /class="hthu-aiw-cham2" hidden>/.test(w1),
);
check(
  'past the slow mark the calm note shows; no order means no order line',
  /class="hthu-aiw-cham2">ib\.aiw_slow/.test(V.workingHtml({ slow: true })) &&
    !/hthu-aiw-o5/.test(V.workingHtml({ slow: true })),
);
check(
  'sending the draft spins its loader',
  /\[loader\+\] ib\.dr_send/.test(
    V.draftHtml({ text: 'x' }, 'send', (n, o) => '[' + n + (o ? '+' : '') + ']'),
  ),
);
check(
  'CSS: the box moves, and stays still under reduced motion',
  /@keyframes ib-aiw-shimmer/.test(CSS) &&
    /@keyframes ib-aiw-pulse/.test(CSS) &&
    /prefers-reduced-motion: reduce\) \{ \.hthu-aiw-hinh, \.hthu-aiw-lines span \{ animation: none; \} \}/.test(
      CSS,
    ) &&
    /\.hthu-aiw-cham2\[hidden\] \{ display: none; \}/.test(CSS),
);
const wkeys = [
  'ib.aiw_read',
  'ib.aiw_docs',
  'ib.aiw_image',
  'ib.aiw_think',
  'ib.aiw_tool',
  'ib.aiw_write',
  'ib.aiw_send',
  'ib.aiw_secs',
  'ib.aiw_order',
  'ib.aiw_slow',
  'ib.aiw_lost',
];
check(
  'working box keys in vi and en',
  wkeys.every((k) => VI[k] && EN[k]),
  wkeys.filter((k) => !VI[k] || !EN[k]).join(','),
);

// ---- CSS and dictionary ----
check(
  'CSS: dashed draft box, composer row, phone layout puts the box on its own line',
  /\.hthu-nhap \{ border: 1\.5px dashed/.test(CSS) &&
    /\.hthu-cin \{ display: flex;/.test(CSS) &&
    /\.hthu-cin textarea \{ flex-basis: 100%; \}/.test(CSS),
);
const keys = [
  'ib.ai_reply',
  'ib.ai_reply_t',
  'ib.ai_busy',
  'ib.cin_ph_ai',
  'ib.dr_cmd',
  'ib.dr_ready',
  'ib.dr_drop',
  'ib.dr_redo',
  'ib.dr_send',
  'ib.ask_ai_now',
  'ib.ai_silent',
  'ib.t_sent',
  'ib.t_sent_taught',
  'ib.t_dropped',
  'ht.act_fail',
  'ht.act_send_failed',
];
check(
  'the draft title has no {lenh} slot in vi or en',
  !/\{lenh\}/.test(VI['ib.dr_cmd']) && !/\{lenh\}/.test(EN['ib.dr_cmd']),
);
check(
  'khoá có ở cả vi và en',
  keys.every((k) => VI[k] && EN[k]),
  keys.filter((k) => !VI[k] || !EN[k]).join(','),
);
check(
  'the old two buttons and their keys are gone',
  !/renderActions|onAction\(|setActionNote|ht\.act_answer|ht\.act_draft"|ht\.why_/.test(CV) &&
    ['ht.act_answer', 'ht.act_draft', 'ht.act_back', 'ht.why_human', 'ht.act_overwrite'].every(
      (k) => !(k in VI) && !(k in EN),
    ),
);
check(
  'Vietnamese says A.I. with dots on these buttons; the draft button is named Naota (owner 2026-11-19)',
  VI['ib.ai_reply'] === 'Naota soạn' && /A\.I\./.test(VI['ib.ask_ai_now']),
);
check(
  'không dùng em dash trong test này',
  fs.readFileSync(__filename, 'utf8').indexOf(String.fromCharCode(0x2014)) < 0,
);

if (fails.length) {
  console.log('\nĐỎ: ' + fails.length + ': ' + fails.join(' | '));
  process.exit(1);
}
console.log('\nOK - test_hoi_thoai_tra_loi_giup: tất cả pass');
