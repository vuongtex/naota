// Theo dõi trang web: canh một trang giùm chủ, không tốn token.
//
// Phần nặng nằm ở server/watch_desk.py: máy chủ tải trang theo lịch, so chữ với lần trước và chỉ báo khi có
// chuyện đáng báo (trang đổi, hiện ra một cụm chữ, giá xuống dưới mức đặt). File này chỉ lo phần nhìn.
//
// Hai cách gắn:
// - mountForm: chỉ có biểu mẫu thêm mục (kèm ô chọn Đăng nhập). Trang Việc cần làm mở nó trong một hộp
//   từ nút "Theo dõi trang web" ở mục Lặp lại; danh sách và các nút canh ngay / tạm dừng / xoá đã có sẵn
//   ở chính mục Lặp lại nên không vẽ lại lần nữa.
// - mount: biểu mẫu cộng danh sách mục kèm nút, cho chỗ nào cần đủ cả hai trong một khung.
//
// watchHtml và formHtml là hàm thuần, chạy được trong node để test; mount mới gọi API.
// Quy ước chung của dự án: không dùng gạch ngang dài trong chữ.
(() => {
  'use strict';

  const ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
  const COND_LABEL = { change: 'ww.cond_change', contains: 'ww.cond_contains', price_below: 'ww.cond_price' };
  const STATE_LABEL = { active: 'ww.st_active', paused: 'ww.st_paused', stopped: 'ww.st_stopped' };

  // window có thể chưa có (test chạy trong node), nên hỏi lại mỗi lần dùng.
  const win = () => (typeof window !== 'undefined' ? window : null);

  // Dịch một khoá; chưa có window.t thì trả về chính khoá. {tên} trong chuỗi được thay bằng vars.
  const tw = (key, vars) => {
    const w = win();
    const text = w && w.t ? w.t(key, vars) : key;
    if (!vars) return text;
    return String(text).replace(/\{(\w+)\}/g, (whole, name) =>
      (Object.prototype.hasOwnProperty.call(vars, name) ? String(vars[name]) : whole));
  };
  const esc = (v) => String(v == null ? '' : v).replace(/[&<>"']/g, (ch) => ESCAPES[ch]);
  const say = (key, vars) => esc(tw(key, vars));
  const ic = (name) => { const w = win(); return w && w.ic ? w.ic(name) : ''; };

  // Nút "i" và khung giải thích dùng chung (NaotaInfo); chưa nạp thì vẫn có khung chữ thường.
  const info = () => { const w = win(); return w && w.NaotaInfo; };
  const infoBtn = () => (info() ? info().btn(tw('info.more')) : '');
  const infoBody = (html) => (info() ? info().body(html) : `<div class="chuthich-than">${html}</div>`);

  // Giờ:phút ngày/tháng theo giờ máy; chưa canh lần nào thì "-".
  const two = (n) => String(n).padStart(2, '0');
  const fmtTime = (ts) => {
    if (!ts) return '-';
    const d = new Date(ts * 1000);
    return `${two(d.getHours())}:${two(d.getMinutes())} ${two(d.getDate())}/${two(d.getMonth() + 1)}`;
  };

  const ghost = (act, label, extra) =>
    `<button class="s-btn-ghost${extra || ''}" data-act="${act}">${label}</button>`;

  /* Thẻ của một mục theo dõi, trả về HTML đã escape. Mục không ở trạng thái active coi như đang dừng. */
  function watchHtml(w) {
    const paused = w.status !== 'active';
    const cond = tw(COND_LABEL[w.cond] || 'ww.cond_change') + (w.value ? `: "${w.value}"` : '');
    const meta = [
      esc(cond),
      say('ww.every', { n: w.interval_min }),
      say(STATE_LABEL[w.status] || 'ww.st_active'),
      say('ww.checked', { n: w.checks || 0, t: fmtTime(w.last_at) }),
    ];
    if (w.summarize) meta.push(say('ww.ai_on'));
    if (w.login_id) meta.push(`${ic('key')} ${say('ww.login')}`);
    const url = esc(w.url);
    const parts = [
      `<div class="quytrinh-the3 canh-the3" data-id="${esc(w.id)}">`,
      `<b>${ic(paused ? 'circle-stop' : 'eye')} ${esc(w.title)}</b>`,
      `<div class="canh-diachi"><a href="${url}" target="_blank" rel="noopener noreferrer">${url}</a></div>`,
      `<div class="canh-phu">${meta.join(' · ')}</div>`,
    ];
    if (w.last_alert) parts.push(`<div class="canh-bao">${esc(String(w.last_alert).slice(0, 300))}</div>`);
    if (w.last_error) parts.push(`<div class="canh-loi">${say('ww.last_error')} ${esc(String(w.last_error).slice(0, 200))}</div>`);
    parts.push(
      '<div class="quytrinh-lam canh-lam">',
      ghost('check_now', say('ww.check_now')),
      ghost(paused ? 'resume' : 'pause', say(paused ? 'ww.resume' : 'ww.pause')),
      ghost('delete', say('ww.delete'), ' canh-xoa2'),
      '</div></div>',
    );
    return parts.join('');
  }

  const field = (label, inner) => `<div class="dong-truong"><label>${label}</label>${inner}</div>`;
  const chip = (c, key, on) => `<button class="dong-the${on ? ' sel' : ''}" data-c="${c}">${say(key)}</button>`;
  const noLogin = () => `<option value="">${say('ww.login_none')}</option>`;

  function formHtml() {
    return [
      '<div class="canh-phieu">',
      field(say('ww.url'), `<input id="wwUrl" type="url" placeholder="${say('ww.url_ph')}">`),
      // Trang cần đăng nhập thì chọn một tài khoản trong Kho đăng nhập. Ô này chỉ hiện khi kho có tài khoản.
      `<div class="dong-truong" id="wwLoginWrap" hidden><label>${say('ww.login')}</label>`,
      `<select id="wwLogin" class="canh-login">${noLogin()}</select></div>`,
      field(say('ww.cond'), '<div class="dong-hang" id="wwCond">' + chip('change', 'ww.cond_change', true)
        + chip('contains', 'ww.cond_contains') + chip('price_below', 'ww.cond_price') + '</div>'),
      `<div class="dong-truong" id="wwValWrap" hidden><label id="wwValLabel">${say('ww.value_text')}</label>`,
      '<input id="wwVal"></div>',
      '<div class="dong-hang canh-hang">',
      field(say('ww.title'), `<input id="wwTitle" placeholder="${say('ww.title_ph')}">`),
      field(say('ww.interval'), '<input id="wwEvery" type="number" min="5" max="10080" value="60">'),
      '</div>',
      `<label class="canh-kiem"><input type="checkbox" id="wwAi"> ${say('ww.ai')}</label>`,
      `<div class="dong-lam"><button class="s-btn" id="wwSave">${say('ww.save')}</button>`,
      '<span class="canh-tin" id="wwMsg"></span></div>',
      '</div>',
    ].join('');
  }

  // GET khi không có body, POST JSON khi có. Lỗi mạng trả về một kết quả lỗi thay vì ném ra ngoài.
  async function api(url, body) {
    const opts = body === undefined ? undefined
      : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    try {
      return await (await fetch(url, opts)).json();
    } catch (e) {
      return { ok: false, error: tw('ww.err_net') };
    }
  }

  // opts.formOnly: không vẽ danh sách. opts.onSaved(watch): gọi sau khi tạo xong, thay cho việc tự tải lại.
  function mount(box, brainFn, opts) {
    if (!box) return;
    const o = opts || {};
    const q = (sel) => box.querySelector(sel);
    const brain = () => {
      try { return (brainFn && brainFn()) || 'brain'; } catch (e) { return 'brain'; }
    };
    let cond = 'change';

    // Trong hộp thoại, tên hộp đã là "Theo dõi trang web" nên phần giới thiệu là một đoạn chữ thường.
    box.innerHTML = (o.formOnly
      ? ['<div class="ww-sheet">', `<p class="ww-intro">${say('ww.intro')}</p>`]
      : ['<div class="lp-group">',
        `<div class="canh-dau"><span>${ic('eye')} ${say('ww.head')}${infoBtn()}</span></div>`,
        infoBody(say('ww.intro'))]
    ).concat([
      '<div class="canh-canh" id="wwWarn" hidden></div>',
      formHtml(),
      o.formOnly ? '' : '<div id="wwList"></div>',
      '</div>',
    ]).join('');

    // Chọn điều kiện: "trang đổi" không cần ô giá trị, hai loại kia cần chữ hoặc giá.
    const pickCond = (btn) => {
      cond = btn.dataset.c;
      box.querySelectorAll('#wwCond .dong-the').forEach((other) => other.classList.toggle('sel', other === btn));
      const price = cond === 'price_below';
      q('#wwValWrap').hidden = cond === 'change';
      q('#wwValLabel').textContent = tw(price ? 'ww.value_price' : 'ww.value_text');
      q('#wwVal').placeholder = price ? tw('ww.value_price_ph') : tw('ww.value_text_ph');
    };
    box.querySelectorAll('#wwCond .dong-the').forEach((btn) => { btn.onclick = () => pickCond(btn); });

    const runAction = async (btn) => {
      const act = btn.dataset.act;
      if (act === 'delete' && !confirm(tw('ww.confirm_delete'))) return;
      btn.disabled = true; // chặn bấm hai lần trong lúc chờ máy chủ
      const res = await api('/watch/action', { id: btn.closest('[data-id]').dataset.id, action: act });
      btn.disabled = false;
      if (res.ok) load();
      else alert(res.error || tw('ww.err_net'));
    };

    async function load() {
      const data = await api('/watch?brain=' + encodeURIComponent(brain()));
      const warn = q('#wwWarn');
      // Chưa có kênh nào để báo kết quả thì nói rõ ngay trên đầu tab.
      if (warn) {
        warn.hidden = !data.channels_missing;
        warn.textContent = data.channels_missing ? tw('ww.no_channel', { why: data.channels_missing }) : '';
      }
      const list = q('#wwList');
      if (!list) return;
      const watches = data.watches || [];
      list.innerHTML = watches.length ? watches.map(watchHtml).join('') : `<div class="empty">${say('ww.empty')}</div>`;
      list.querySelectorAll('.canh-lam button[data-act]').forEach((btn) => { btn.onclick = () => runAction(btn); });
    }

    // Tài khoản trong Kho đăng nhập mà chủ cho AI dùng. /logins cần phiên đăng nhập dashboard;
    // gặp lỗi gì thì cứ để ô chọn ẩn.
    const fillLogins = async () => {
      const data = await api('/logins');
      const usable = (data && data.ok && data.logins || []).filter(function (x) { return x.allow_ai; });
      const select = q('#wwLogin');
      if (!select || !usable.length) return;
      const opts = usable.map((x) =>
        `<option value="${esc(x.id)}">${esc(x.name)} (${esc((x.domains || []).slice(0, 2).join(', '))})</option>`);
      select.innerHTML = noLogin() + opts.join('');
      q('#wwLoginWrap').hidden = false;
    };
    fillLogins();

    const save = async () => {
      const msg = q('#wwMsg');
      const btn = q('#wwSave');
      btn.disabled = true;
      msg.textContent = '';
      const loginBox = q('#wwLogin');
      const res = await api('/watch', {
        brain: brain(),
        url: q('#wwUrl').value.trim(),
        cond,
        value: q('#wwVal').value.trim(),
        title: q('#wwTitle').value.trim(),
        interval_min: Number(q('#wwEvery').value || 60),
        summarize: q('#wwAi').checked,
        login_id: (loginBox && loginBox.value) || '',
      });
      btn.disabled = false;
      if (!res.ok) {
        msg.textContent = res.error || tw('ww.err_net');
        return;
      }
      for (const sel of ['#wwUrl', '#wwVal', '#wwTitle']) q(sel).value = '';
      if (o.onSaved) {
        o.onSaved(res.watch);
        return;
      }
      msg.textContent = tw('ww.saved');
      load();
    };
    q('#wwSave').onclick = save;
    load(); // ở chế độ chỉ biểu mẫu, lượt này chỉ để hiện dòng cảnh báo thiếu kênh báo
  }

  const mountForm = (box, brainFn, onSaved) => mount(box, brainFn, { formOnly: true, onSaved });

  const exported = { mount, mountForm, watchHtml, formHtml };
  if (win()) window.NaotaWebWatch = exported;
  if (typeof module !== 'undefined' && module.exports) module.exports = exported;
})();
