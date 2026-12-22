/* Đọc chữ giao diện từ dashboard/i18n/vi.json và en.json theo khoá.

   Test kiểm chữ hiện ra trên trang thì lấy chữ từ đây theo khoá, không chép nguyên văn vào test: đổi lời
   trong file i18n thì test vẫn kiểm đúng phần tử, đúng khoá. Khoá thiếu thì ném lỗi để test đỏ rõ ràng,
   không lặng lẽ so với chuỗi rỗng. */
'use strict';

const fs = require('fs');
const path = require('path');

const ROOT = path.join(__dirname, '..', '..');
const cache = {};

function bang(lang) {
  if (!cache[lang]) {
    cache[lang] = JSON.parse(
      fs.readFileSync(path.join(ROOT, 'dashboard', 'i18n', lang + '.json'), 'utf8'),
    );
  }
  return cache[lang];
}

// Chữ của một khoá, điền {chỗ trống} bằng vars. lang mặc định 'vi'.
function chu(key, vars, lang) {
  const table = bang(lang || 'vi');
  if (!Object.prototype.hasOwnProperty.call(table, key)) {
    throw new Error('i18n thiếu khoá ' + key + ' trong ' + (lang || 'vi') + '.json');
  }
  return String(table[key]).replace(/\{(\w+)\}/g, (whole, slot) =>
    vars && vars[slot] != null ? String(vars[slot]) : whole,
  );
}

const chuVi = (key, vars) => chu(key, vars, 'vi');

// Chữ có ít nhất một chữ cái tiếng Việt có dấu (ă â đ ê ô ơ ư hoặc dấu thanh), tức không phải viết không dấu.
const DAU_VIET = /[àáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ]/i;
const coDauViet = (text) => DAU_VIET.test(String(text || ''));
const chuEn = (key, vars) => chu(key, vars, 'en');

module.exports = { bang, chu, chuVi, chuEn, coDauViet };
