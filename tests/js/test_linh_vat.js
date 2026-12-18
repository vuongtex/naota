/* Linh vật Naota (dashboard/pet.js): canh những chỗ nối hỏng mà không ai thấy.

       node tests/js/test_linh_vat.js

   Khi pet sai, console không báo gì cả. Nó chỉ ngồi im, nhìn thẳng thay vì liếc, hay giữ nguyên
   một nét mặt trong lúc Naota đang nghĩ. Nhìn màn hình thì dễ bỏ sót, nên các điều sau được khoá
   bằng test:

     1. Lớp trạng thái nào app.js gửi qua setOrbState cũng phải có mục trong STATES; thiếu là pet
        lặng lẽ về "idle", đang lỗi mà mặt vẫn tỉnh bơ.
     2. Dáng liếc là nét riêng của nhân vật: lúc nghỉ mắt lệch lên trên về một bên, và độ đảo mắt
        ngẫu nhiên phải nhỏ hơn chính dáng liếc, không thì có lúc nó gần như nhìn thẳng.
     3. Khi nép vào mép, hai mắt dồn sang nửa thân còn nhìn thấy.
     4. Chỗ logo nhường cho logo riêng của người dùng.
     5. Trang "pet" có mặt ở đủ bốn sổ đăng ký, không thì ra lệnh bằng lời sẽ gọi hụt.

   Không dùng ký tự em dash. */
const fs = require('fs');
const path = require('path');

const REPO = path.join(__dirname, '..', '..');
const readRepo = (rel) => fs.readFileSync(path.join(REPO, rel), 'utf8');

const petJs = readRepo('dashboard/pet.js');
const appJs = readRepo('dashboard/app.js');
const indexHtml = readRepo('dashboard/index.html');
const styleCss = readRepo('dashboard/style.css');
const consoleJs = readRepo('dashboard/console.js');
const consoleCss = readRepo('dashboard/console.css');
const uiActionsJs = readRepo('dashboard/ui-actions.js');
const brandingJs = readRepo('dashboard/branding.js');
const uiTargetsPy = readRepo('server/ui_targets.py');
const vi = JSON.parse(readRepo('dashboard/i18n/vi.json'));
const en = JSON.parse(readRepo('dashboard/i18n/en.json'));

const failed = [];
function check(label, passed) {
  console.log((passed ? 'ok   ' : 'FAIL ') + label);
  if (!passed) failed.push(label);
}

const translatedInBoth = (key) => typeof vi[key] === 'string' && typeof en[key] === 'string';
function checkTranslated(keys) {
  for (const key of keys) check('i18n vi+en có ' + key, translatedInBoth(key));
}
// Số đứng sau `pattern` trong pet.js, ra NaN khi không tìm thấy.
const petNumber = (pattern) => +(petJs.match(pattern) || [])[1];

// ================================================================ 1. trạng thái
check(
  'app.js chuyển trạng thái orb sang cho pet',
  /NaotaPet\.setState\(petState \|\| state \|\| "idle"\)/.test(appJs),
);
// Pet phân biệt "đã nghe thấy giọng" (user_speaking) với "đang chờ nghe"; orb thì gộp làm một.
check(
  'mic nghe thấy giọng thì pet chuyển sang hearing',
  /setOrbState\(cls, label, cls === "listening" && turn\.state === "user_speaking" \? "hearing" : cls\)/.test(
    appJs,
  ),
);
check(
  'app.js nhắc pet gật khi có chữ, viết khi chữ đổ về, vui khi xong',
  ['nghe', 'viet', 'xong'].every((cue) => new RegExp('petReact\\("' + cue + '"\\)').test(appJs)),
);

// Danh sách lớp lấy thẳng từ ORB_LABEL của app.js. Chép tay một bản ở đây là có thêm chỗ để lệch.
const orbTable = appJs.slice(appJs.indexOf('const ORB_LABEL = {'));
const orbClasses = Array.from(
  orbTable.slice(0, orbTable.indexOf('\n};')).matchAll(/:\s*\["([a-z_]*)"/g),
  (hit) => hit[1] || 'idle',
);
check('lấy được các lớp orb từ app.js (' + orbClasses.length + ')', orbClasses.length >= 8);
const petStatesBlock = petJs.slice(petJs.indexOf('var STATES = {'));
for (const cls of orbClasses) {
  check(
    "STATES của pet có '" + cls + "'",
    new RegExp('^\\s*' + cls + ':\\s*\\{', 'm').test(petStatesBlock),
  );
}

// ================================================================ 2. dáng liếc
const glanceX = petNumber(/var LIEC_X = (-?[\d.]+)/);
const glanceY = petNumber(/LIEC_Y = (-?[\d.]+)/);
const reachX = petNumber(/var TAM_X = (-?[\d.]+)/);
const reachY = petNumber(/TAM_Y = (-?[\d.]+)/);
check('khai báo dáng liếc LIEC_X / LIEC_Y', Number.isFinite(glanceX) && Number.isFinite(glanceY));
check('chân dung tĩnh liếc về bên PHẢI (LIEC_X > 0)', glanceX > 0);
check('lúc nghỉ mắt liếc LÊN (LIEC_Y < 0)', glanceY < 0);
// Tầm đưa mắt hẹp hơn dáng liếc thì con trỏ không kéo nổi mắt về phía bên kia.
check('tầm đưa mắt rộng hơn dáng liếc', reachX > Math.abs(glanceX) && reachY > Math.abs(glanceY));
// Thân bán kính 78 quanh tâm 160; nửa khoảng cách hai mắt 15; mắt to nhất có bán trục ngang 9.2.
check('mắt đưa hết tầm vẫn nằm gọn trong thân', reachX + 15 + 9.2 < 78 && reachY + 22.5 < 78);
// Dáng nghỉ tính từ dáng liếc, không gõ lại số, và trục ngang đổi dấu theo mép đang nép để mắt
// luôn hướng vào trong màn hình. Phần chạy thật nằm ở tests/js/test_pet_huong_liec.js.
check(
  'hướng liếc lúc nghỉ đổi dấu theo mép đang nép',
  /function nghiX\(\) \{ return \(cfg\.side === "left" \? LIEC_X : -LIEC_X\) \/ TAM_X; \}/.test(
    petJs,
  ),
);
check('dáng nghỉ tính từ dáng liếc, không gõ lại số', /NGHI_Y = LIEC_Y \/ TAM_Y;/.test(petJs));
const wobble = Array.from(
  petJs.matchAll(
    /liecDich[XY] = kep\((?:nghiX\(\)|NGHI_Y) \+ \(Math\.random\(\) \* 2 - 1\) \* ([\d.]+)/g,
  ),
  (hit) => +hit[1],
);
check(
  'độ đảo mắt nhỏ hơn dáng nghỉ (vẫn giữ nét riêng)',
  wobble.length === 2 &&
    wobble[0] < Math.abs(glanceX / reachX) &&
    wobble[1] < Math.abs(glanceY / reachY),
);
check(
  'chuột rời đi thì mắt trôi về dáng liếc, không về chính giữa',
  /if \(ranh\) \{\s*\n\s*if \(now > liecLuc\)/.test(petJs),
);
// Chân dung nhận được hướng liếc khác (ô xem thử lớn của trợ lý liếc trái xuống), nhưng khi không
// truyền gì thì phải là dáng liếc riêng, kẻo mọi avatar cùng đổi hướng nhìn.
check(
  'chân dung tĩnh mặc định dùng đúng dáng liếc',
  /o\.liecX === undefined \? LIEC_X/.test(petJs) &&
    /o\.liecY === undefined \? LIEC_Y/.test(petJs) &&
    /var ex = 160 \+ lx, ey = 160 \+ ly;/.test(petJs),
);

// ================================================================ 3. nép ở mép
check(
  'nép bên phải thì mắt dồn sang trái, nép bên trái thì ngược lại',
  /var tam = cfg\.side === "right" \? -34 : 34;/.test(petJs),
);
check(
  'đang nép thì thu hẹp tầm mắt',
  /var ghim = el\.dataset\.out === "1" \? 1 : 0\.45;/.test(petJs),
);
check(
  'mỗi biểu cảm vẽ MỘT con mắt quanh gốc, không vẽ cả cặp',
  !/EYES = \{[\s\S]{0,200}cx="145"/.test(petJs),
);

// ================================================================ 4. ra vào và menu là hai chuyện
check(
  'data-out và data-menu là hai trạng thái riêng',
  /el\.dataset\.out = ra \? "1" : "0";/.test(petJs) &&
    /el\.dataset\.menu = mo \? "1" : "0";/.test(petJs),
);
check(
  'bấm ra ngoài chỉ đóng menu, không kéo pet ra',
  /if \(!el \|\| el\.hidden \|\| el\.dataset\.menu !== "1"\) return;\s*\n\s*if \(!el\.contains\(e\.target\)\) moMenu\(false\);/.test(
    petJs,
  ),
);
check(
  'chỉ khi ném sát mép thì pet mới nép vào',
  /raNgoai\(mep > el\.getBoundingClientRect\(\)\.width \* 0\.5\);/.test(petJs),
);
check(
  'css: nép nửa người theo data-out',
  /\.pet\[data-out="0"\]\[data-side="right"\]/.test(styleCss),
);
check(
  'css: [hidden] thắng display:flex',
  /\.pet\[hidden\], \.pet-menu\[hidden\] \{ display: none; \}/.test(styleCss),
);
check(
  'css: menu định vị tuyệt đối, không chen vào hàng flex 56px',
  /\.pet-menu \{[^}]*position: absolute;/.test(styleCss),
);

// ================================================================ 5. chỗ logo
// Từ NAOTA 1.0.0 chỗ logo luôn là chữ NAOTA; linh vật không thay vào nữa.
check(
  'linh vật không chiếm chỗ logo NAOTA',
  /function dungDauAn\(\) \{ return false && !!cfg\.enabled && !_logoRieng; \}/.test(petJs),
);
check(
  'tắt dấu ấn thì trả lại thẻ <img> ban đầu',
  /o\.innerHTML = o\.dataset\.brandGoc;/.test(petJs),
);
// Chữ "NAOTA" đứng cạnh dấu ấn trong cùng khối .rail-brand. Thay ruột cả khối thì mỗi lần đổi hình
// hay màu là chữ mất theo, nên pet.js chỉ đụng vào ô .brand-mark, và index.html phải có sẵn ô đó.
check(
  'dấu ấn chỉ thay ruột ô .brand-mark, không thay cả khối thương hiệu',
  /var LO_DAU_AN = "\.rail-brand \.brand-mark, \.brand \.brand-icon";/.test(petJs),
);
check(
  'index.html: .rail-brand có ô dấu ấn riêng và chữ NAOTA',
  /<div class="rail-brand"><span class="brand-mark">/.test(indexHtml) &&
    /<span class="rail-brand-text">NAOTA<\/span>/.test(indexHtml),
);
check(
  'css: thanh bên thu gọn thì ẩn chữ, chỉ còn dấu ấn',
  /\.rail\.collapsed \.rail-brand-text \{ display: none; \}/.test(consoleCss),
);
// filter đặt ở khối cha thì lan xuống mọi con và không gỡ được; để ở .rail-brand là chữ cũng
// phát sáng cam. Quầng sáng vì thế thuộc về ô dấu ấn.
check(
  'css: quầng sáng đặt trên .brand-mark, không trên .rail-brand',
  /\.rail-brand \.brand-mark \{[\s\S]{0,120}drop-shadow/.test(consoleCss) &&
    !/\.rail-brand \{[^}]*drop-shadow/.test(consoleCss),
);
check('branding.js báo pet biết khi đổi logo', /NaotaPet\.setLogoRieng\(rieng\)/.test(brandingJs));
check(
  'branding.js gửi true khi tải logo lên, false khi khôi phục',
  /bustLogos\(true\);/.test(brandingJs) && /bustLogos\(false\);/.test(brandingJs),
);
check(
  'css: chỗ logo mang mặt linh vật thì không có quầng sáng cam',
  /\.brand-pet \{ filter: none !important; \}/.test(styleCss),
);

// ================================================================ 6. trang "pet" ở mọi sổ đăng ký
// Hỏi "có pet trong danh sách không", không hỏi "pet có đứng cuối không". Bản trước ghim cả mục
// đứng cạnh (/"usage", "pet",\n\]/), nên thêm trang mới nào phía sau cũng làm test đỏ oan, như
// lúc thêm trang Chia sẻ. Danh sách JS đóng bằng `]`, tuple Python (ui_targets.py) đóng bằng `)`.
function listedIn(source, anchor, name) {
  const start = source.indexOf(anchor);
  if (start < 0) return false;
  const window900 = source.slice(start, start + 900);
  const closers = [window900.indexOf(']'), window900.indexOf(')')].filter((at) => at >= 0);
  if (closers.length === 0) return false;
  const listText = window900.slice(0, Math.min(...closers) + 1);
  return new RegExp('"' + name + '"').test(listText);
}
check('console.js: pet có trong RAIL_ITEMS', listedIn(consoleJs, 'const RAIL_ITEMS', 'pet'));
// Việc chuyển sang thẻ linh vật được kiểm ở test_settings_tabs.js.
check('console.js: pet có trong VIEW_META', listedIn(consoleJs, 'const VIEW_META', 'pet'));
check(
  'console.js: renderPage dẫn id pet tới renderPetPage',
  /if \(id === "pet"\) return renderPetPage\(el\);/.test(consoleJs),
);
check('ui-actions.js: pet có trong PAGES', listedIn(uiActionsJs, 'PAGES', 'pet'));
check('ui_targets.py: pet có trong PAGES', listedIn(uiTargetsPy, 'PAGES', 'pet'));
check("ui_targets.py: tên gọi 'linh vat' dẫn về pet", /"linh vat": "pet"/.test(uiTargetsPy));
check('ui_targets.py: không còn nhóm tro_ly', !/"tro_ly", "bo_nao"/.test(uiTargetsPy));
check(
  "ui_targets.py: tên gọi 'tro ly' của nhóm nay dẫn sang bo_nao",
  /"tro ly": "bo_nao"/.test(uiTargetsPy),
);

// ================================================================ 7. thanh bên một tầng
check('console.js: không còn nhóm tro_ly', !/id: "tro_ly"/.test(consoleJs));
check(
  'console.js: home và chat thuộc nhóm Bộ não',
  /ids: \["home", "chat", "files", "learn"\]/.test(consoleJs),
);
check(
  'i18n: không còn khoá nhóm tro_ly',
  vi['nav.group.tro_ly'] === undefined && en['nav.group.tro_ly'] === undefined,
);
// Chốt 03/11/2026: chỉ thanh bên đổi tên, tiêu đề trang vẫn như bản 1.2.1.
check(
  'i18n: thanh bên gọi home là Bản đồ bộ não / Brain map',
  vi['rail.lbl.home'] === 'Bản đồ bộ não' && en['rail.lbl.home'] === 'Brain map',
);

// ================================================================ 8. thứ tự nạp và từ điển
const loadedAt = (src) => indexHtml.indexOf(src);
const petLoadedAt = loadedAt('/static/pet.js');
check('index.html nạp pet.js', petLoadedAt > 0);
check(
  'index.html nạp pet.js sau app.js và console.js',
  petLoadedAt > loadedAt('/static/app.js') && petLoadedAt > loadedAt('/static/console.js'),
);
const PET_PAGE_KEYS = ['page.pet.label', 'page.pet.title', 'page.pet.sub'];
const PET_SETTING_KEYS = [
  'pet',
  'pet_desc',
  'pet_hint',
  'pet_on',
  'pet_off',
  'pet_shape',
  'pet_color',
  'pet_missing',
  'pet_save',
  'pet_saved',
  'pet_save_fail',
  'pet_saving',
].map((suffix) => 'settings.' + suffix);
const PET_MENU_KEYS = ['chat', 'agent', 'workflow', 'mic_on', 'mic_off', 'settings'].map(
  (item) => 'pet.menu.' + item,
);
checkTranslated([...PET_PAGE_KEYS, ...PET_SETTING_KEYS, ...PET_MENU_KEYS]);
// Hình dáng hay bảng màu nào thiếu nhãn dịch thì ô chọn hiện nguyên mã khoá.
const shapeAndPalette = petJs.slice(petJs.indexOf('var SHAPES = {'), petJs.indexOf('var MAC_DINH'));
checkTranslated(
  Array.from(shapeAndPalette.matchAll(/key: "(pet\.(?:shape|color)\.[a-z]+)"/g), (hit) => hit[1]),
);

// ================================================================ 9. cỡ pet
const sizeRows = [...petJs.matchAll(/^\s+(\w+):\s*\{ key: "pet\.size\.\w+",\s*px: (\d+) \}/gm)];
check('có bảng cỡ pet (' + sizeRows.length + ' cỡ)', sizeRows.length >= 3);
// Cỡ tính bằng px của thanh trượt; mặc định 72 (nấc "vua"), không phải nấc nhỏ nhất.
check(
  'cỡ mặc định không phải cỡ nhỏ nhất',
  /size: 72, /.test(petJs) && /vua:\s*\{ key: "pet\.size\.vua",\s*px: 72 \}/.test(petJs),
);
// Bản đầu 56px và còn co xuống 46px trên màn hẹp, trên iPhone nhìn bé xíu. Ngón tay to hơn con
// trỏ chuột, nên màn hẹp không được thu pet lại.
check('màn hẹp không còn co pet xuống', !/\.pet, \.pet-body \{ width: 46px/.test(styleCss));
check(
  'cỡ truyền qua biến CSS --pet-size',
  /width: var\(--pet-size/.test(styleCss) && /setProperty\("--pet-size"/.test(petJs),
);
// Trần trên điện thoại cố định 100px (đã thử 150px, quá to). Khoá đúng số để không ai nới thầm.
check(
  'điện thoại: linh vật to nhất đúng 100px',
  /@media \(max-width: 700px\) \{\s*\n\s*\.pet \{ width: min\(var\(--pet-size, 72px\), 100px\); height: min\(var\(--pet-size, 72px\), 100px\); \}/.test(
    styleCss,
  ),
);
const serverMainPy = readRepo('server/main.py');
check(
  'server nhận các khoá size, màu mắt và cỡ mắt',
  /for k in \("shape", "palette", "side", "size", "eye", "eyeSize"\)/.test(serverMainPy),
);
// "rat_lon" có gạch dưới. Bộ lọc cũ chỉ cho qua gạch ngang nên cỡ lớn nhất bị bỏ thầm: chọn xong
// màn hình đổi ngay nhờ localStorage, F5 thì về cỡ cũ, không một dòng lỗi.
check(
  'server không loại cỡ có gạch dưới (rat_lon)',
  /v\.replace\("-", ""\)\.replace\("_", ""\)\.isalnum\(\)/.test(serverMainPy),
);
checkTranslated(Array.from(petJs.matchAll(/key: "(pet\.size\.\w+)"/g), (hit) => hit[1]));

// ================================================================ 10. tin nhắn không mất khi rớt WebSocket
// Đã xảy ra trên iPhone: chuyển khung chat, nói một câu, nhận chữ đúng mà khung chat trống trơn.
// Hai nguyên nhân cùng lúc: sendMessage `return` luôn khi socket đứt, và dòng "ĐANG KẾT NỐI LẠI"
// lại nằm trên orb, mà orb bị ẩn ở trang Trò chuyện.
check(
  'socket đứt thì giữ tin lại, không return luôn',
  /if \(!ws \|\| ws\.readyState !== WebSocket\.OPEN\) \{[^\n]*giuTinKhiDutMang\(msg\); return; \}/.test(
    appJs,
  ),
);
check('không còn nhánh bỏ tin không báo', !/WebSocket\.OPEN\) return;/.test(appJs));
check(
  'nối lại xong thì gửi các tin đang chờ',
  /guiTinDutMang\(\);/.test(appJs) &&
    /turn\.wsUp\(\)\);[\s\S]{0,80}baoDutMang\(false\);/.test(appJs),
);
check(
  'chờ mãi không nối lại được thì trả chữ về ô nhập',
  /function traTinDutMang\(\)[\s\S]{0,400}chatInput\.value = ds\.concat/.test(appJs),
);
check(
  'hàng đợi có giới hạn, không phình mãi',
  /if \(_tinDutMang\.length >= 5\) _tinDutMang\.shift\(\);/.test(appJs),
);
check(
  'mất mạng được báo ngay trong khung chat (orb bị ẩn ở trang Trò chuyện)',
  /function baoDutMang\(dut\)/.test(appJs) &&
    /showActivity\(Icons\.warn\(window\.t\("app\.ws_mat_ket_noi"\)\)\)/.test(appJs),
);
check('chờ một nhịp rồi mới báo, khỏi chớp khi iOS ẩn trang', /\}, 2500\);/.test(appJs));
check(
  'ws.onclose gọi baoDutMang',
  /ws\.onclose = \(e?\) => \{[\s\S]{0,320}baoDutMang\(true\);/.test(appJs),
);
checkTranslated(['app.ws_mat_ket_noi', 'app.ws_giu_tin', 'app.ws_tra_tin']);

// ================================================================ 9b. màu mắt người dùng chọn
// Màu mắt từng được suy tự động theo độ sáng của thân; nay người dùng tự chọn, mặc định đen. Đường
// tự động chỉ còn cho avatar trợ lý, vì đó là những nhân vật khác.
//
// Bản trước khoá nguyên văn dòng khai báo hai màu, và khi có yêu cầu thêm màu thì chính test chặn
// tính năng nó canh. Nay chỉ khoá hình dạng của bảng (mỗi màu có khoá i18n và mã màu), không khoá
// số màu; đủ màu, đủ đậm, đủ nhãn là việc của test_pet_bang_mau.js.
check(
  'bảng màu mắt: mỗi màu có khoá i18n và mã màu',
  /var MAU_MAT = \{\s*\n\s*den:\s*\{ key: "pet\.eye\.den",\s*mau: "#201e1e" \},/.test(petJs),
);
check(
  'vẫn có đủ đen và trắng',
  /trang:\s*\{ key: "pet\.eye\.trang",\s*mau: "#ffffff" \}/.test(petJs),
);
check('màu mặc định là ĐEN', /size: 72, eye: "den", eyeSize: 1,/.test(petJs));
check(
  'khoá màu lạ thì về mặc định',
  /if \(!MAU_MAT\[c\.eye\] && c\.eye !== "custom"\) c\.eye = MAC_DINH\.eye;/.test(petJs),
);
check(
  'pet mang màu mắt đã chọn, không suy theo thân nữa',
  /setProperty\("--pet-eye", mauMatCfg\(\)\)/.test(petJs),
);
check(
  'dấu ấn trên thanh bên cũng theo màu mắt đã chọn',
  /markSvg: function \(\) \{ return chanDung\(cfg\.shape, cfg\.palette, optsCfg\(\)\); \}/.test(
    petJs,
  ) &&
    /function optsCfg\(\) \{ return \{ mau: cfg\.color, mat: cfg\.eye, mauMat: cfg\.eyeColor, coMat: cfg\.eyeSize(, anh: cfg\.image)? \}; \}/.test(
      petJs,
    ),
);
// Avatar trợ lý dùng màu mắt của chính nó, không bao giờ lấy của pet; trợ lý cũ chưa chọn màu thì
// đi đường tự động. Bỏ chốt này là đổi màu mắt pet kéo cả danh sách trợ lý đổi theo.
const agentAvatarJs = readRepo('dashboard/agent-avatar.js');
check(
  'avatar trợ lý không đọc màu mắt của pet, chưa chọn thì suy tự động',
  /var mat = mauMatCua\(o\.mat, o\.mauMat\) \|\| mauMatTuDong\(tone\[0\]\);/.test(petJs) &&
    !/cfg\.eye|NaotaPet\.get\(\)/.test(agentAvatarJs),
);
check(
  'trang Linh vật dùng bộ chỉnh chung của pet.js',
  /P\.editorHtml\(cur, OPTS_ED\)/.test(consoleJs) &&
    /P\.editorBind\(host\.querySelector\("\[data-pet-editor\]"\), cur, \(patch, tam\) => P\.setCfg\(patch, tam\), OPTS_ED\)/.test(
      consoleJs,
    ),
);
check(
  'ô xem thử hình dáng vẽ đúng màu mắt đang chọn',
  /chanDung\(k, v\.palette, Object\.assign\(\{ vanh: !!o\.vanh(, anh: o\.image \? v\.image : "")? \}, anhCua\(v\)\)\)/.test(
    petJs,
  ),
);
check('Đặt lại đưa màu mắt về đen', /eye: "den", eyeSize: 1, enabled: true/.test(consoleJs));
checkTranslated(['settings.pet_eye', 'pet.eye.den', 'pet.eye.trang']);

// ================================================================ 9c. trang Linh vật một cột
// Lưới hai hàng hai ô rất khó xem trên điện thoại, mà trang này mở trên điện thoại nhiều nhất.
// Hình dáng đứng đầu, khối nút Lưu ở cuối.
check(
  'trang Linh vật không còn lưới hai cột',
  /pet-page-body" id="petPageBody"/.test(consoleJs) &&
    !/settings-two-col" id="petPageBody"/.test(consoleJs),
);
check(
  'css: một cột ở mọi cỡ màn hình',
  /\.pet-page-body \{ display: flex; flex-direction: column;/.test(consoleCss),
);
{
  const cardStart = consoleJs.indexOf('function renderPetCard');
  const cardBody = consoleJs.slice(consoleJs.indexOf('const ve = () => {', cardStart));
  const editorAt = cardBody.indexOf('editorHtml');
  check(
    'hình dáng ở trên, khối nút Lưu ở cuối',
    editorAt > 0 && editorAt < cardBody.indexOf('setPetSave'),
  );
}

// ================================================================ 9d. đang nghĩ thì mắt đổi dáng
// Đã chốt: dáng hai gạch ngang được thích nhất, chạy luân phiên với dáng liếc tìm trí nhớ có sẵn.
// Giữ một dáng suốt ba chục giây thì đôi mắt trông như hình dán.
check(
  'có danh sách dáng mắt khi nghĩ: lục trí nhớ, lim dim, gồng sức',
  /var NGHI_MAT = \["thinking", "nghi", "gang"\];/.test(petJs),
);
check(
  "dáng 'gang' đúng là >< (hai mũi nhọn chụm vào giữa)",
  /gang:\s*\['<path class="pet-line" d="M-8 -9 L6 0 L-8 9"\/>', '<path class="pet-line" d="M8 -9 L-6 0 L8 9"\/>'\]/.test(
    petJs,
  ),
);
// "nghi" là hai gạch ngang; sửa sang hình khác là yêu cầu mất đi không ai hay, nên khoá luôn hình.
// Nó cũng phải khác dáng chớp mắt: giống nhau thì một cái chớp giữa lúc nghĩ trông như máy đứng.
check(
  "dáng 'nghi' đúng là HAI GẠCH NGANG",
  /nghi:\s*'<path class="pet-line" d="M-7 -1 H7"\/>'/.test(petJs),
);
check(
  'dáng nghĩ khác dáng chớp mắt',
  /blink:\s*'<path class="pet-line" d="M-9 0 H9"\/>'/.test(petJs),
);
check(
  'vòng vẽ đổi dáng mắt theo nhịp khi state là thinking',
  /if \(state === "thinking" && NGHI_MAT\.length > 1 && !dangChop && now > nghiLuc\)/.test(petJs),
);
check(
  'đổi trạng thái thì đặt lại nhịp, không đổi dáng ngay khi vừa vào',
  /nghiPha = 0;\s*\n\s*nghiLuc = .*NGHI_LAU\[0\]/.test(petJs),
);
// Dáng đầu của NGHI_MAT phải trùng mắt khai ở STATES.thinking; lệch nhau thì vừa vào trạng thái
// màn hình vẽ một dáng mà bộ đếm lại tưởng đang ở dáng khác.
{
  const thinkingEye = (/thinking:\s*\{ eye: "(\w+)"/.exec(petJs) || [])[1];
  const firstThinkingPose = (/var NGHI_MAT = \["(\w+)"/.exec(petJs) || [])[1];
  check('dáng đầu trùng mắt khai ở STATES.thinking', thinkingEye === firstThinkingPose);
  const holdList = (/var NGHI_LAU = \[([\d, ]+)\]/.exec(petJs) || [])[1] || '';
  check(
    'mỗi dáng giữ ít nhất một giây (đổi nhanh hơn là giật)',
    holdList.split(',').every((ms) => +ms >= 1000) && /var NGHI_LAU = \[[\d, ]+\]/.test(petJs),
  );
}

// ================================================================ 10a. vành quỹ đạo khi đang làm việc
// Đã gặp: vành "nhỏ và mờ quá", đổi trạng thái mà không nhận ra. Lúc nghỉ vành cố tình mảnh và
// nhạt; mọi trạng thái khác phải đổi sang màu chính và dày lên.
{
  const busyRule = styleCss.slice(styleCss.indexOf('.pet[data-state]:not([data-state="idle"])'));
  const busyBody = busyRule.slice(0, busyRule.indexOf('}'));
  check('css: khác nghỉ thì vành đổi sang MÀU CHÍNH', /stroke: var\(--pet-face/.test(busyBody));
  // Dày hơn lúc nghỉ nhưng vẫn mảnh. Từng để 13 cho dễ thấy, xem bản thật thì thành một vòng chấm
  // to chạy quanh người. Độ nổi dựa vào màu là chính.
  const idleWidth = +(/\.pet-ring \{[\s\S]{0,800}?stroke-width: (\d+)/.exec(styleCss) || [])[1];
  const busyWidth = +(/stroke-width: (\d+)/.exec(busyBody) || [])[1];
  check('css: lúc nghỉ nét mảnh (<= 6)', idleWidth > 0 && idleWidth <= 6);
  check('css: lúc làm việc dày hơn mà vẫn mảnh (<= 9)', busyWidth > idleWidth && busyWidth <= 9);
  check(
    'css: vành cách thân một chút (phóng > 1,1)',
    /transform: scale\(1\.1[2-9]\)/.test(styleCss),
  );
  check(
    "css: loại cả 'paused' ra, vì đó là lúc pet ngủ chứ không phải đang làm",
    /:not\(\[data-state="paused"\]\)/.test(busyRule.slice(0, busyRule.indexOf('{'))),
  );

  // Nét đậm mà opacity 0,6 thì vẫn chỉ là một vệt mờ, nên độ đục đi cùng.
  const statesBlock = petJs.slice(petJs.indexOf('var STATES = {'), petJs.indexOf('var el = null'));
  const opacity = Array.from(statesBlock.matchAll(/^\s+(\w+):\s*\{[^}]*mo: ([\d.]+)/gm), (hit) => [
    hit[1],
    +hit[2],
  ]);
  const isResting = (name) => name === 'idle' || name === 'paused';
  check(
    'mọi trạng thái làm việc đều đục hẳn (mo = 1)',
    opacity.filter(([name]) => !isResting(name)).every(([, value]) => value === 1),
  );
  check(
    'trạng thái nghỉ vẫn nhạt để còn thấy khác biệt',
    opacity.filter(([name]) => isResting(name)).every(([, value]) => value < 0.5),
  );
  // Ít vệt mà vệt dài. "4 11" trên pathLength 360 là 24 vệt, ở cỡ lớn thành vòng chấm lấm tấm chạy
  // quanh, nhìn rối mắt. Tối đa 8 vệt.
  const dashes = Array.from(statesBlock.matchAll(/dash: "(\d+) (\d+)"/g), (hit) => [
    +hit[1],
    +hit[2],
  ]);
  check(
    'đọc được kiểu vệt của mọi trạng thái (' + dashes.length + ')',
    dashes.length === opacity.length,
  );
  check(
    'không kiểu vệt nào quá 8 vệt quanh người',
    dashes.every(([on, off]) => 360 / (on + off) <= 8),
  );
  check(
    'vệt nào cũng đủ dài thành quỹ đạo, không thành chấm',
    dashes.every(([on]) => on >= 20),
  );
}

// ================================================================ 10b. menu nhanh
// Menu cũ chỉ có Trò chuyện / Việc / Cài đặt / Ẩn, mà "Cài đặt pet" lại mở trang Cài đặt chung
// chứ không phải trang Linh vật. "Ẩn pet" đã nhường chỗ cho công tắc mic; muốn tắt pet thì vào
// trang Linh vật, cách menu này một bước.
{
  const menuStart = petJs.indexOf('var muc = [');
  const menuSrc = petJs.slice(menuStart, petJs.indexOf('];', menuStart));
  const menuIds = Array.from(menuSrc.matchAll(/\{ id: "([a-z]+)"/g), (hit) => hit[1]);
  // Hàng cuối là chat nhóm.
  check(
    'menu nhanh có đúng 6 mục theo thứ tự đã chốt',
    menuIds.join(',') === 'chat,agent,workflow,mic,pet,teams',
  );
  check(
    'Trợ lý / Quy trình đi qua openTab của trang Cộng sự',
    /window\.NaotaWorkspace\.openTab\(id\)/.test(petJs),
  );
  // Mục mic bấm hộ nút mic thật thay vì làm đường riêng: nút đó còn lo loa, chế độ Live và các câu
  // báo lỗi mic, hai đường song song thì sớm muộn sẽ nói hai kiểu.
  check(
    'mục mic bấm hộ đúng nút mic của ô nhập',
    /var nutMic = document\.getElementById\("voiceBtn"\);\s*\n\s*if \(nutMic\) nutMic\.click\(\);/.test(
      petJs,
    ),
  );
  check(
    'trạng thái mic đọc từ lớp của nút thật, không giữ cờ riêng',
    /b\.classList\.contains\("handsfree"\)/.test(petJs),
  );
  check(
    'nhãn mic đổi theo trạng thái (Bật mic / Tắt mic)',
    /mic \? t\("pet\.menu\.mic_off"[\s\S]{0,60}pet\.menu\.mic_on/.test(petJs),
  );
  // Mic còn bật tắt được từ nút dưới ô nhập, nên nhãn chỉ đúng khi menu được vẽ lại mỗi lần mở.
  check(
    'mở menu là vẽ lại, không chỉ vẽ lần đầu',
    /if \(mo\) veMenu\(\);/.test(petJs) && !/if \(mo && !menu\.childElementCount\)/.test(petJs),
  );
  check('menu không còn mục Ẩn pet', menuIds.indexOf('hide') < 0);
  // Nhưng vẫn phải tắt được: nút "Tắt linh vật" ở trang Linh vật gọi setEnabled.
  check(
    'vẫn tắt được linh vật ở trang Linh vật',
    /setEnabled: setEnabled,/.test(petJs) && /P\.setEnabled\(!cur\.enabled\)/.test(consoleJs),
  );
  // Menu cao quá 200px trong khi pet đứng được sát mép trên hay dưới; không ghìm lại thì mục đầu
  // hoặc mục cuối rơi ra ngoài màn hình và không bấm được.
  check(
    'menu được ghìm trong màn hình khi pet đứng sát mép',
    /function ghimMenuTrongMan\(\)/.test(petJs) &&
      /menu\.style\.marginTop = Math\.round\(dich\)/.test(petJs),
  );
  const workspaceJs = readRepo('dashboard/workspace.js');
  check(
    'workspace.js có openTab và đưa nó ra ngoài',
    /function openTab\(kind\)/.test(workspaceJs) && /openTab: openTab/.test(workspaceJs),
  );
}

// ================================================================ 10c. nút Lưu của trang Linh vật
// Nút này gửi lên rồi đọc lại /settings và so từng khoá, vì phía server lọc từng khoá và bỏ thầm
// khoá lạ.
check(
  'pet.js có hàm luu() đọc lại để đối chiếu',
  /function luu\(\)/.test(petJs) &&
    /return fetch\("\/settings"\);/.test(petJs) &&
    /luu: luu,/.test(petJs),
);
check(
  'trang Linh vật có nút Lưu và ô trạng thái',
  /id="setPetSave"/.test(consoleJs) && /id="setPetStatus"/.test(consoleJs),
);
check('lưu hỏng thì nêu tên khoá không lưu được', /r\.lech\.join\(", "\)/.test(consoleJs));

// ================================================================ 10d. icon trang Linh vật
{
  const iconsJs = readRepo('dashboard/icons.js');
  check('icons.js có icon riêng naota-pet', /"naota-pet":/.test(iconsJs));
  check(
    'naota-pet có vành cam và mắt liếc lên phải',
    /stroke="#F28C28"/.test(iconsJs) && /cy="10\.74"/.test(iconsJs),
  );
  check(
    'bodyOf tra bảng icon riêng trước Lucide',
    /if \(RIENG\[name\]\) return RIENG\[name\];/.test(iconsJs),
  );
  check(
    'console.js: trang Avatar dùng icon chân dung',
    /pet: "user-square-rounded",/.test(consoleJs),
  );
}

// ================================================================ 10e. hình ngôi sao và cỡ mắt
// Hai chỗ này hỏng thầm theo hai kiểu:
//   - hình sao thiếu khoá dịch thì ô chọn hiện trơ "pet.shape.star";
//   - cỡ mắt thiếu trong danh sách lọc của server thì chọn xong đổi ngay trên màn, F5 lại về cỡ
//     cũ, không báo lỗi, đúng như cỡ "rat_lon" trước đây.
{
  const agentAvatarPy = readRepo('server/agent_avatar.py');
  check(
    'pet.js có hình sao trong bảng hình dáng',
    /star:\s*\{ key: "pet\.shape\.star"/.test(petJs),
  );
  // Sao phải vẽ bằng đường cong mới có dáng tròn trịa; toàn lệnh L là chưa bo góc nào.
  const starPath =
    (petJs.match(/star:\s*\{ key: "pet\.shape\.star",\s*d: "([^"]+)"/) || [])[1] || '';
  check(
    'đường sao có bo góc (lệnh Q) và khép kín',
    (starPath.match(/Q/g) || []).length >= 10 && /Z\s*$/.test(starPath),
  );
  check('agent_avatar.py nhận hình sao cho avatar trợ lý', /"star"/.test(agentAvatarPy));
  check('tên hình sao có đủ hai thứ tiếng', !!vi['pet.shape.star'] && !!en['pet.shape.star']);

  check('pet.js có bảng cỡ mắt', /var EYE_SIZES = \{/.test(petJs));
  check(
    'cỡ mắt có trong cấu hình mặc định và được chuẩn hoá',
    /eyeSize: 1,/.test(petJs) && /c\.eyeSize = heSo\(c\.eyeSize\);/.test(petJs),
  );
  // Hệ số phải dùng thật ở cả hai đường vẽ. Quên ở mắt sống thì chọn cỡ xong pet ngoài mép không
  // đổi; quên ở chân dung tĩnh thì ô xem thử và dấu ấn thanh bên nói khác con pet thật.
  check(
    'cỡ mắt được nhân vào mắt SỐNG (veMat)',
    /function veMat\([\s\S]{0,2600}heSoMat\(\)/.test(petJs),
  );
  check(
    'cỡ mắt được nhân vào chân dung TĨNH (chanDung)',
    /function chanDung\([\s\S]{0,2200}7\.2 \* k/.test(petJs),
  );
  check('mắt to thì giãn khoảng cách hai mắt cho khỏi chạm', /function cachMat\(/.test(petJs));
  check(
    'NaotaPet đưa danh sách cỡ mắt ra cho trang cài đặt',
    /eyeSizes: function \(\)/.test(petJs),
  );
  check(
    'bộ chỉnh có thanh trượt cỡ mắt',
    /truot\("data-pet-eye-size"/.test(petJs) && /settings\.pet_eye_size/.test(petJs),
  );
  check('nút Đặt lại đưa cỡ mắt về mặc định', /eyeSize: 1, enabled: true/.test(consoleJs));
  const eyeSizeKeys = [
    'settings.pet_eye_size',
    'pet.eyesize.thuong',
    'pet.eyesize.to',
    'pet.eyesize.rat_to',
  ];
  for (const key of eyeSizeKeys)
    check('khoá dịch ' + key + ' có đủ hai thứ tiếng', !!vi[key] && !!en[key]);
}

// ================================================================ 11. menu không dùng emoji
// test_icons cũng bắt chỗ này; bắt thêm ở đây để đọc ra được lý do.
check(
  'menu dùng icon lucide, không dùng emoji',
  /var icon = function \(ten\) \{ return window\.ic \? window\.ic\(ten\) : ""; \};/.test(petJs) &&
    /ic: icon\("message-circle"\)/.test(petJs),
);

if (failed.length) {
  console.log('\nFAIL:', failed.length, failed);
  process.exit(1);
}
console.log('\nOK - linh vật Naota');
