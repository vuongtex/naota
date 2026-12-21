/* Tìm khối HTML của một phần tử trong index.html theo id.

   Test đọc cấu trúc trang nên tìm phần tử bằng id rồi đếm thẻ mở, thẻ đóng cùng tên để tới đúng thẻ đóng
   của nó, thay vì bám vào một câu chú thích hay một chuỗi chép nguyên trong file. Chú thích ở giữa bị bỏ
   qua khi đếm. Không thấy id thì trả chuỗi rỗng. */
'use strict';

const VOID_TAGS = new Set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'source', 'track', 'wbr']);

function khoiTheoId(html, id) {
  const opening = new RegExp(`<([a-zA-Z][\\w-]*)\\b[^>]*\\sid="${id}"[^>]*>`).exec(html);
  if (!opening) return '';
  const tag = opening[1].toLowerCase();
  if (VOID_TAGS.has(tag)) return opening[0];
  const scan = new RegExp(`<!--[\\s\\S]*?-->|<(/?)${tag}\\b[^>]*>`, 'gi');
  scan.lastIndex = opening.index + opening[0].length;
  let depth = 1;
  for (let hit = scan.exec(html); hit; hit = scan.exec(html)) {
    if (hit[0].startsWith('<!--')) continue;
    depth += hit[1] ? -1 : 1;
    if (depth === 0) return html.slice(opening.index, hit.index + hit[0].length);
  }
  return '';
}

module.exports = { khoiTheoId };
