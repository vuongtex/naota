// Ngăn kéo menu trên điện thoại.
//
// Chạy:  node tests/js/test_ngan_keo_dien_thoai.js
//
// Lỗi gặp trên iPhone: "đang mở menu thì nó tắt luôn và hiện màn hình tối hơn, không mở được menu cứ
// hiện rồi tắt luôn". Ngăn kéo trượt ra rồi mất, chỉ còn lớp nền mờ. Ba điều được giữ:
//   1. Trên điện thoại ngăn kéo không dùng backdrop-filter. Một khung vừa làm mờ, vừa trượt, vừa cuộn thì có lúc
//      Safari thôi không vẽ. Ngăn kéo đã nằm trên lớp mờ rồi, nên dùng nền đặc là đủ.
//   2. Lớp nền mờ chỉ bật theo trạng thái ngăn kéo (body.nav-open), không theo một thuộc tính `hidden` riêng. Hai thứ
//      mà lệch nhau thì ra màn hình tối không có menu.
//   3. Trên iPhone một lần chạm có thể thành hai cú bấm; cú thứ hai không được đóng ngăn kéo vừa mở.
var fs = require('fs');
var path = require('path');
var vm = require('vm');
var ROOT = path.resolve(__dirname, '..', '..');
var CSS = fs.readFileSync(path.join(ROOT, 'dashboard', 'console.css'), 'utf8');
var SRC = fs.readFileSync(path.join(ROOT, 'dashboard', 'mobile-chat.js'), 'utf8');

var fails = [];
function check(name, ok) {
  console.log((ok ? 'ok   ' : 'FAIL ') + name);
  if (!ok) fails.push(name);
}

var m = CSS.match(
  /@media \(max-width: 860px\) \{[\s\S]*?\/\* Rail: từ thanh đáy → ngăn kéo trượt từ trái \*\/\s*\.rail \{([^}]*)\}/,
);
var rail = m ? m[1] : '';
check('tìm thấy luật ngăn kéo trên điện thoại', !!rail);
check(
  'ngăn kéo không làm mờ nền (cả bản -webkit-)',
  /\bbackdrop-filter: none;/.test(rail) && /-webkit-backdrop-filter: none;/.test(rail),
);
check('ngăn kéo có nền đặc', /background: var\(--bg\);/.test(rail));
// (iPhone: the drawer showed mid-slide, then only the dim screen stayed). No transform layer on
// the drawer: it slides on `left`, is hidden while shut, and is the only scroller inside it.
check(
  'ngăn kéo không trượt bằng transform',
  /transform: none;/.test(rail) &&
    /will-change: auto;/.test(rail) &&
    /left: calc\(-1 \* min\(280px, 82vw\)\);/.test(rail),
);
check(
  'ngăn kéo đóng thì ẩn hẳn',
  /visibility: hidden;/.test(rail) &&
    /body\.nav-open \.rail \{ left: 0; visibility: visible;/.test(CSS),
);
check(
  'danh sách menu không tự cuộn bên trong ngăn kéo',
  /\.cot-dh \{ flex-direction: column; overflow: visible;/.test(CSS),
);
// iPhone 13 Safari: the "System" group spilled over the language picker. The desktop rule
// gives the nav list `min-height: 0`, so inside the drawer (which scrolls itself) a long menu was squeezed below its
// content. Nothing in the drawer may shrink.
var mobile = (CSS.match(
  /@media \(max-width: 860px\) \{[\s\S]*?\/\* Rail: từ thanh đáy[\s\S]*?\.dieuh-backdrop, /,
) || [''])[0];
check(
  'drawer: the nav list grows but never shrinks below its content',
  /\.cot-dh \{ flex-direction: column; overflow: visible;[^}]*flex: 1 0 auto;/.test(mobile),
);
check(
  'drawer: no child of the drawer shrinks (language picker, System block, version row)',
  /\.rail > \* \{ flex-shrink: 0; \}/.test(mobile),
);
// Same day, same iPhone (app added to the home screen from Chrome): opened, it looked frozen, taps did nothing. On a
// slid page iOS hit-tests fixed layers away from where it draws them, so the page is slid back whenever nobody types.
check(
  'page is slid back to the top on scroll, touch, pageshow and return from background',
  /function pageToTop\(\)/.test(SRC) &&
    /addEventListener\('scroll', pageToTop/.test(SRC) &&
    /addEventListener\('touchstart', pageToTop, \{ capture: true, passive: true \}\)/.test(SRC) &&
    /addEventListener\('pageshow'/.test(SRC) &&
    /visibilitychange[\s\S]{0,80}pageToTop/.test(SRC),
);
check(
  'slide-back leaves the page alone while the keyboard is up',
  /function pageToTop\(\) \{\s*if \(!phone\.matches \|\| isTyping\(\)\) return;/.test(SRC),
);
check(
  'nền mờ mặc định ẩn, kể cả khi thiếu thuộc tính hidden',
  /\.dieuh-backdrop, \.dieuh-backdrop\[hidden\] \{[^}]*display: none;/.test(CSS),
);
check(
  'nền mờ chỉ hiện khi ngăn kéo mở',
  /body\.nav-open \.dieuh-backdrop \{ display: block; \}/.test(CSS),
);

// ---- Hành vi: chạy phần ngăn kéo của mobile-chat.js trên một DOM giả ----
function El(id) {
  this.id = id;
  this.hidden = true;
  this.listeners = {};
  this.classList = {
    _s: {},
    add: function (c) {
      this._s[c] = 1;
    },
    remove: function (c) {
      delete this._s[c];
    },
    contains: function (c) {
      return !!this._s[c];
    },
    toggle: function (c, on) {
      if (on === undefined) on = !this._s[c];
      if (on) this._s[c] = 1;
      else delete this._s[c];
      return on;
    },
  };
}
El.prototype.addEventListener = function (t, f) {
  (this.listeners[t] = this.listeners[t] || []).push(f);
};
El.prototype.fire = function (t, ev) {
  (this.listeners[t] || []).forEach(function (f) {
    f(
      ev || {
        target: {
          closest: function () {
            return null;
          },
        },
      },
    );
  });
};
var els = { dieuhBat: new El('dieuhBat'), dieuhBackdrop: new El('dieuhBackdrop') };
var body = new El('body');
var now = 1000;
var mqListeners = [];
var mq = {
  matches: true,
  addEventListener: function (t, f) {
    mqListeners.push(f);
  },
};
var docListeners = {};
var sandbox = {
  window: {
    matchMedia: function () {
      return mq;
    },
    t: function (k) {
      return k;
    },
    addEventListener: function () {},
    visualViewport: null,
  },
  document: {
    readyState: 'complete',
    body: body,
    documentElement: { style: { setProperty: function () {}, removeProperty: function () {} } },
    getElementById: function (id) {
      return els[id] || null;
    },
    querySelector: function () {
      return null;
    },
    querySelectorAll: function () {
      return [];
    },
    addEventListener: function (t, f) {
      (docListeners[t] = docListeners[t] || []).push(f);
    },
    createElement: function () {
      return new El('x');
    },
    activeElement: null,
  },
  Date: {
    now: function () {
      return now;
    },
  },
  setTimeout: function () {},
  clearTimeout: function () {},
  console: console,
};
sandbox.window.document = sandbox.document;
try {
  vm.runInNewContext(SRC, sandbox);
} catch (e) {
  check('chạy được mobile-chat.js trên DOM giả: ' + e.message, false);
}
var open = function () {
  return body.classList.contains('nav-open');
};

els.dieuhBat.fire('click');
check('bấm nút menu: ngăn kéo mở, nền mờ hiện', open() && els.dieuhBackdrop.hidden === false);
now += 80;
els.dieuhBat.fire('click');
els.dieuhBackdrop.fire('click');
check('cú bấm thứ hai của cùng một chạm (80ms sau) không đóng ngăn kéo', open());
now += 500;
els.dieuhBackdrop.fire('click');
check('chạm nền mờ sau đó thì đóng như thường', !open() && els.dieuhBackdrop.hidden === true);
els.dieuhBat.fire('click');
now += 500;
els.dieuhBat.fire('click');
check('bấm lại nút menu thì đóng', !open());
els.dieuhBat.fire('click');
now += 10;
(docListeners.keydown || []).forEach(function (f) {
  f({ key: 'Escape' });
});
check('phím Esc đóng ngay, không chờ', !open());
els.dieuhBat.fire('click');
now += 500;
mqListeners.forEach(function (f) {
  f();
});
check('trình duyệt báo đổi khổ mà vẫn là điện thoại: ngăn kéo không tự đóng', open());
mq.matches = false;
mqListeners.forEach(function (f) {
  f();
});
check('sang màn rộng thì đóng', !open());

// Bấm gì trong ngăn kéo thì đóng nó. Lỗi đã gặp (03/11/2026, điện thoại): bấm nút Cập nhật ở đáy, trang Cập nhật mở
// ra nhưng menu vẫn che. Nút đó không phải .cot-muc nên lọt khỏi bộ chọn đóng ngăn kéo.
var sel =
  (SRC.match(
    /var picked = e\.target\.closest\('([^']+)'\);\s*if \(picked && phone\.matches\) closeNav\(\)/,
  ) || [])[1] || '';
check('tìm thấy bộ chọn đóng ngăn kéo', !!sel);
function khop(cls) {
  // đủ cho dạng ".a" và ".a:not(.b)" mà bộ chọn này dùng
  return sel.split(',').some(function (p) {
    var m = p.trim().match(/^\.([\w-]+)(?::not\(\.([\w-]+)\))?$/);
    return !!m && cls.indexOf(m[1]) >= 0 && !(m[2] && cls.indexOf(m[2]) >= 0);
  });
}
check('bấm một mục trên menu thì đóng', khop(['cot-muc']));
check('bấm nút Cập nhật ở đáy thì đóng', khop(['rf-upd']));
check('bấm Nâng cao (chỉ bung danh sách con) thì KHÔNG đóng', !khop(['cot-muc', 'rail-adv-btn']));

if (fails.length) {
  console.log('\nFAIL ' + fails.length + ': ' + fails.join(', '));
  process.exit(1);
}
console.log('\nOK - test_ngan_keo_dien_thoai: all pass');
