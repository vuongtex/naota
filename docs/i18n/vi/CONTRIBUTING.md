# Cách góp sức cho NAOTA

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](../../../CONTRIBUTING.md)*

Cảm ơn bạn đã muốn giúp. Bản chính của hướng dẫn này là bản tiếng Anh ở thư mục gốc của repo, để người ở nước nào cũng đọc được. Bản tiếng Việt này đi kèm và nói đúng những điều đó.

Khi tham gia, bạn đồng ý làm theo [Quy tắc ứng xử](../../../CODE_OF_CONDUCT.md). Lỗi bảo mật thì báo theo cách ghi trong [SECURITY.md](../../../SECURITY.md). Đừng bao giờ đưa lỗi bảo mật lên Issue công khai.

## Bạn có thể giúp gì

- **Thấy lỗi, hoặc muốn có tính năng mới:** mở một [Issue](https://github.com/vuongtex/naota/issues/new/choose) theo mẫu có sẵn.
- **Dịch:** đưa giao diện, tài liệu hay kho Kết nối sang thứ tiếng của bạn (xem mục [Dịch thuật](#dịch-thuật)). Đây là cách dễ nhất để bắt đầu.
- **Làm thêm cho Naota:** thêm một kết nối vào kho Kết nối, viết một **plugin** (tool Python mà bộ não nào cũng gọi được), hay một **skill** (cách làm việc viết trong file markdown).
- **Sửa code:** đọc [ARCHITECTURE.md](../../../ARCHITECTURE.md) trước (bản tiếng Anh).

Nếu việc bạn định làm lớn hơn một chỗ sửa nhỏ, hãy mở Issue trước để thống nhất hướng đi. Như vậy bạn không mất công viết xong rồi mới thấy không khớp với dự án.

## Dựng bản để làm việc

```bash
git clone https://github.com/<bạn>/naota.git && cd naota
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt pytest
.venv/bin/python -m uvicorn main:app --app-dir server --port 7777   # mở http://localhost:7777
```

Muốn cài đủ cả app, gồm các bộ não CLI, thì chạy `install.sh` trên Linux hoặc macOS, `install.ps1` trên Windows. Để thử nghiệm mà không đụng dữ liệu thật, hãy trỏ `NAOTA_STATE_DIR` và `BRAINS_DIR` vào một thư mục nháp.

## Chạy test

```bash
python tests/run.py          # chạy cả bộ, Python và JS, mất chừng 7 phút
python tests/run.py --py     # chỉ các file Python
python tests/run.py --js     # chỉ các file JS (cần có node)
python tests/run.py i18n     # chỉ các file có chữ "i18n" trong tên
```

`tests/run.py` tự tìm `.venv`, đứng ở thư mục nào trong repo cũng chạy được. Mỗi test là một script bình thường, in ra các dòng `ok` và `FAIL`. Muốn xem kỹ một file thì chạy thẳng nó: `python tests/python/test_<tên>.py`. Mỗi PR, CI đều chạy đúng bộ test này.

## Các bước từ lúc làm tới lúc merge

1. **Fork** repo. Đặt tên nhánh theo việc đang làm, ví dụ `fix-mobile-zoom` hay `add-spanish-ui`.
2. Sửa xong thì tự chạy test trên máy. PR bỏ qua bước này hay vấp lỗi vặt mà chỉ CI mới bắt ra.
3. Mở PR vào nhánh `main` của `vuongtex/naota`. Mẫu PR hỏi **vì sao** cần thay đổi. Còn thay đổi **cái gì** thì xem diff là thấy.
4. CI phải xanh. Người giữ repo tự đọc từng PR. PR từ bên ngoài không bao giờ được merge tự động.

**Số phiên bản và nhật ký thay đổi:** mỗi lần merge vào `main` là ra một phiên bản mới. Tức là tăng số trong `VERSION` và thêm một mục vào hai nhật ký: [CHANGELOG.md](../../../CHANGELOG.md) bằng tiếng Việt và [CHANGELOG.en.md](../../../CHANGELOG.en.md) bằng tiếng Anh. Người đóng góp từ bên ngoài đừng đụng vào ba file này. Người giữ repo sẽ tăng số và viết nhật ký lúc merge.

## Cách viết code

- **Chỉ làm đúng việc của PR.** Không sửa lan sang chỗ khác, không thêm tính năng ngoài lề.
- **Comment nói vì sao:** một ràng buộc khó thấy, một cách lách, một lỗi từng gặp. Comment không nhắc lại điều dòng code bên dưới đã nói rõ.
- **Không dùng em dash (U+2014) hay en dash (U+2013)** ở bất cứ đâu: trong code, tài liệu hay chuỗi. Thay bằng gạch nối, dấu phẩy hoặc dấu hai chấm. Hai dấu này làm giọng đọc TTS bị khựng, và có test dò chữ Naota hiện lên hay đọc ra để bắt chúng.
- **Code viết bằng tiếng gì:** module, tên hàm, comment MỚI thì viết tiếng Anh. Sửa một file có sẵn thì theo tiếng mà file đó đang dùng cho đồng bộ. Không cần dịch phần code mình không sửa.
- **Chữ hiện trên màn hình không được viết cứng một thứ tiếng:**
  - Dashboard: thêm khoá vào cả `dashboard/i18n/vi.json` và `dashboard/i18n/en.json`, rồi gọi `t("khoa.cua.ban")`. `tests/js/test_i18n.mjs` sẽ báo đỏ nếu mã JS đang chạy có chữ tiếng Việt.
  - Server: viết `localefmt.chu("tiếng Việt", "English")`. Ai không viết được tiếng Việt thì để chữ tiếng Anh ở cả hai chỗ và ghi rõ trong PR, người giữ repo sẽ dịch.
  - Prompt và mô tả tool gửi cho model AI thì khác: giữ nguyên tiếng Việt. Model đọc hiểu tốt và vẫn trả lời theo tiếng của người dùng.
- **Commit message và mô tả PR:** nên viết bằng tiếng Anh.

Quy tắc làm việc riêng của người giữ repo (giữ chỗ số phiên bản, cách merge, cách viết nhật ký) nằm ở [docs/quy-uoc-dev.md](../../quy-uoc-dev.md).

## Dịch thuật

Naota vốn đã **trả lời** bằng đúng thứ tiếng người dùng viết. Một bản dịch còn đem giao diện, tài liệu và giọng đọc sang thứ tiếng đó. Có ba mức để góp, từ nhỏ tới lớn:

1. **README.** README và hướng dẫn cài nhanh trong `docs/i18n/<mã>/` (tiếng Trung, Tây Ban Nha, Nhật, Hindi, Bồ Đào Nha, Hàn, Nga, Đức, Pháp, Indonesia) là bản máy dịch. Người bản xứ sửa lại thì rất quý. Chỉ cần giữ dòng đánh dấu `translated-from` ở đầu file. Muốn thêm một thứ tiếng mới:
   - dịch [README.en.md](../../../README.en.md) và [QUICKSTART.en.md](../../../QUICKSTART.en.md) vào `docs/i18n/<mã>/`, ví dụ `docs/i18n/fr/README.md`;
   - sửa các link tương đối, nhớ lùi ba cấp: `../../../`;
   - thêm một dòng cho thứ tiếng đó vào `LANGS` trong `tools/check_translations.py`, và ảnh cờ `docs/assets/flags/<mã nước>.svg`;
   - chạy `python tools/check_translations.py --bars` để viết lại thanh chọn ngôn ngữ và hàng lá cờ ở mọi README và hướng dẫn cài nhanh;
   - đặt `<!-- translated-from: README.en.md sha256:000000 -->` làm dòng đầu của trang (trang cài nhanh thì ghi `QUICKSTART.en.md`), rồi chạy `python tools/check_translations.py --stamp <file>` để lệnh điền đúng giá trị;
   - chạy `python tests/python/test_translated_pages.py`. Không cần cài gì thêm; lệnh liệt kê link chết và mục còn thiếu.
2. **Giao diện.** Chép `dashboard/i18n/en.json` thành `dashboard/i18n/<mã>.json`, rồi dịch phần giá trị. Không dịch khoá. Dịch dở cũng được: khoá nào chưa dịch thì hiện tiếng Anh.
3. **Trọn một thứ tiếng.** Đăng ký nó trong `server/lang_registry.py` để giọng đọc, cách viết ngày và tiền tệ cũng theo. Nếu muốn, thêm `system/mcp-catalog.<mã>.json` cho kho Kết nối.

README và hướng dẫn cài nhanh được viết bằng tiếng Anh trước. Khi một trong hai file đó đổi, workflow **Translations** liệt kê những bản dịch đã bị cũ. Đó chỉ là cảnh báo, không bao giờ làm build đỏ. Dịch lại xong thì chạy `python tools/check_translations.py --stamp <file>`.

Server, giọng đọc và cuốn hướng dẫn đầy đủ chỉ có tiếng Anh và tiếng Việt. Dù vậy, một bản dịch giao diện (mức 2) vẫn đáng làm. Ai dùng trình duyệt cài thứ tiếng đó sẽ thấy nó, và nó hiện trong ô chọn ngôn ngữ. Với những người này, mọi thứ server nói ra (Telegram, việc nền, giọng đọc) vẫn bằng tiếng Anh.

## Cần hỏi gì

Hỏi trong Issue, hoặc bình luận ngay trên PR bạn đang làm. Hỏi bằng tiếng Việt hay tiếng Anh đều được.
