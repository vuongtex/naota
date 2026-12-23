# Quy ước cho người sửa mã NAOTA (các phiên Claude Code trên repo này)

Các luật này không nằm trong `CLAUDE.md` là có chủ ý. `CLAUDE.md` được gửi kèm vào từng lượt
chat của Naota và bị giới hạn độ dài (xem `tests/python/test_prompt_budget.py`). Người dùng
Naota không cần biết luật làm mã. Đặt chúng ở đây thì viết dài bao nhiêu cũng không làm lượt chat
nào nặng thêm.

## Làm nhánh, mở PR, gộp vào main

- Mỗi việc làm trên một nhánh riêng, rồi mở PR như mọi khi.
- CI báo xanh là **gộp luôn vào `main`**, không chờ người duyệt tay. Dùng rebase hoặc squash cho
  lịch sử đi thành một đường thẳng. Repo này không dùng merge commit. Gộp sớm để bản mới lên VPS
  thử được ngay, không phải hỏi lại từng lần.
- **CI còn đỏ thì không gộp.** Sửa cho xanh trước đã.
- **Gộp vào `main` là ra một số bản mới.** Cùng PR đó phải tăng `VERSION` và ghi `CHANGELOG.md`,
  để các máy khác biết có bản cập nhật. Trước khi gộp, so số mới với `VERSION` đang có trên
  `origin/main`: số mới phải lớn hơn. Gộp xong thì xem luồng dựng và phát hành bản đã chạy xong
  chưa. Bản mới chưa xuất bản thì chưa gọi là phát hành xong, dù mã đã vào `main`.
- **Máy khách chỉ lên bản mới khi chính khách bấm Cập nhật.** Anh Vương chốt luật này ngày
  21/12/2026. Cấm thêm bất kỳ đường nào đưa mã mới tới máy khách khi khách chưa bấm: không bật tự
  cập nhật làm mặc định, không ghi đè ảnh Docker hay tag số bản đã phát hành. Luồng
  `docker-publish.yml` không dựng lại khi tag số bản đó đã có trên GHCR. Vì vậy một lần gộp không
  tăng `VERSION` sẽ không tới tay khách.

## Giữ số bản (xí chỗ) TRƯỚC khi viết mã

Vì sao có luật này: đã nhiều lần liền hai PR trùng số bản. PR nào gộp trước thì lấy mất số. Lần
gần nhất, PR bị trùng đã xanh hết CI mà vẫn phải rebase và đánh lại số từ đầu.

Gốc của chuyện này: repo thường có vài phiên Claude Code chạy cùng lúc. Đợi làm xong mới chọn số
là chọn theo thông tin đã cũ.

Các bước:

1. Chạy `git fetch origin main` rồi xem `VERSION` trên `origin/main`.
2. Xem mọi PR **còn mở** và đọc số bản ghi trong tiêu đề. Số nào nằm ở đó thì coi như **đã có
   người giữ**, kể cả khi `main` chưa tới số đó.
3. Chọn số còn trống ngay sau tất cả các số trên.
4. **Ngay đầu nhánh**, đẩy một commit tăng `VERSION` và thêm khối mới trong `CHANGELOG.md`, rồi mở
   PR nháp có số đó trong tiêu đề. Bước này mới thật sự giữ số, vì phiên khác sẽ thấy nó ở bước 2.
   Nội dung nhật ký viết sau cũng được.
5. Giữ số xong mới bắt tay viết mã.

Hai trường hợp hay gặp:

- **`main` đã vượt qua số mình giữ.** Rebase rồi đánh lại số. Chỉ có `VERSION` và `CHANGELOG.md`
  xung đột, nên chỉ mất một nhịp, phần mã không phải làm lại.
- **Một PR đang mở mang số đã cũ**, ví dụ PR cũ còn giữ số mà PR khác đã phát hành. Số đó chỉ cho
  biết "có người định dùng", không có nghĩa là "vẫn dùng được". Phiên của PR đó phải tự đánh lại
  số trước khi gộp.

Luật này làm ít va chạm hơn chứ không xoá hẳn được. Hai phiên mở cách nhau vài giây vẫn có thể
cùng đọc `main` và chọn trùng một số. Thứ nó tránh được là va chạm vào phút chót, khi PR đã xanh và
mọi việc đã xong.

## Làm giao diện: đọc `docs/dev/design-style.md` trước

File `docs/dev/design-style.md` gom luật giao diện của NAOTA: chữ, điện thoại, màu, bố cục, nút,
câu chữ, trang của gói Store và cách làm việc. File có danh sách kiểm trước khi gửi và bảng các
chỗ hay bị làm ngược. Hai luật luôn đứng đầu: không tự bỏ tính năng, và giữ màu thương hiệu.

- Việc có giao diện (dashboard, trang HTML của một gói trong `naota-store`): đọc file đó trước khi
  vẽ, và chạy mục 0 "Kiểm trước khi gửi" trước khi báo xong.
- Màn mới hoặc vẽ lại một màn: làm bản HTML cho chủ duyệt trước rồi mới viết mã, trừ khi chủ bảo
  làm thẳng.
- Chủ chốt thêm luật thiết kế nào thì ghi vào file đó, đúng mục, viết thành luật bằng lời thường,
  trong cùng PR với thay đổi.

## Chữ hiện lên màn hình

Ai dùng trình duyệt tiếng Anh thì thấy giao diện tiếng Anh. Vì vậy chữ MỚI viết ra màn hình không
được để tiếng Việt trơn:

- **Dashboard (JS, HTML):** thêm khoá vào CẢ HAI file `dashboard/i18n/vi.json` và `en.json`, rồi
  gọi `t("...")`, hoặc hàm bọc `tw()` của file đó. `tests/js/test_i18n.mjs` báo đỏ khi một file JS
  có chữ Việt trong mã chạy mà không nằm trong danh sách dữ liệu được miễn.
- **Server:** chữ trả về màn hình (lỗi, thông báo, nhãn) viết bằng `localefmt.chu("tiếng Việt",
  "English")`. Khi không có request (Telegram, việc nền), hàm này theo `ui_lang` của máy.
- **Prompt gửi model viết tiếng Anh, CHỈ MỘT bản dùng cho mọi ngôn ngữ** (từ 15/11/2026). Prompt
  không đi qua i18n và không dịch ra từng thứ tiếng. Model tự trả lời đúng ngôn ngữ người dùng nhờ
  khối `# === NGÔN NGỮ ===`. Luật mới và mô tả tool mới viết tiếng Anh. Đoạn cũ còn tiếng Việt thì
  dịch khi có PR đụng vào. Không đổi các tiêu đề dạng `# === ... ===`, vì chúng là mốc để đếm
  token. Cũng không đổi những tên mà chương trình tự ghi hay tự đọc, như `[Phiên chat: ...]`,
  `[NGỮ CẢNH GIAO DIỆN: ...]`. `tests/python/test_core_prompt_english.py` canh các khối lõi.
- **KHÔNG dịch:** regex bắt câu người dùng gõ hay nói, log, và nội dung ghi vào brain của người
  dùng.

## Chữ giải thích gập vào nút (i)

Lời giải thích dài phải cất trong nút (i), không bày hết ra trang. Luật này áp cho MỌI màn hình
của dashboard:

- **Bên ngoài chỉ để thứ cần nhìn và cần bấm:** tiêu đề, nhãn, trạng thái, số liệu, ô nhập, nút.
  Được để ngoài thêm một dòng phụ ngắn (một câu, khoảng 100 ký tự trở xuống) nếu thiếu nó người
  dùng không biết phải bấm gì.
- **Lời giải thích dài hơn mức đó** (vì sao, lưu ý, các bước, rủi ro, hai lựa chọn khác nhau ra
  sao) **nằm trong nút (i)**. Cách dùng trong `dashboard/info-tip.js`: đặt
  `NaotaInfo.btn(t("info.more"))` cạnh tiêu đề hoặc nhãn, ngay sau đó là `NaotaInfo.body(...)`.
  Khi không có tiêu đề để đứng cạnh thì dùng `NaotaInfo.pair(html, nhãn)`. Trang HTML tĩnh dùng
  cùng hai lớp `chuthich-i` và `chuthich-than`, có mẫu ở đầu file đó. Người dùng bấm thì mới mở, trong một
  popup cạnh nút (trên điện thoại là bảng trượt từ dưới lên), không xổ ra giữa trang. Khối
  `chuthich-than` chỉ chứa chữ cho popup và lúc nào cũng ẩn.
- **Những thứ không gập:** lỗi và câu xác nhận hiện ra sau khi bấm (người dùng đang chờ đúng câu
  đó), placeholder, và nội dung người dùng chủ động mở ra đọc (nhật ký cập nhật, nội dung chat,
  ghi chú). Cảnh báo về tiền hay mất dữ liệu thì để ngoài một câu ngắn nói rủi ro, phần giải thích
  vẫn vào (i).
- **Mô tả do server gửi xuống** (plugin, kênh): thẻ chỉ hiện tối đa hai dòng, bản đầy đủ nằm trong
  (i).
- `tests/python/test_info_tip_rule.py` báo đỏ khi một chuỗi dài hơn 100 ký tự được vẽ ra ngoài
  khối (i). Chuỗi dài mà hợp lệ (lỗi, xác nhận...) thì ghi vào `tests/python/info_tip_allow.json`
  kèm lý do. Không được ghi một lời giải thích vào đó chỉ để test qua.

## Tiêu đề trang chỉ có một lần

Tiêu đề lặp lại chỉ chiếm chỗ. Mỗi trang đã có sẵn thanh tiêu đề chung ở trên cùng (`.cview-head`,
chữ lấy từ `page.<id>.title` và `page.<id>.sub`). Vì vậy:

- **Phần thân trang không viết lại tên trang**, kể cả khi thêm một câu khẩu hiệu. Ví dụ sai: dưới
  tiêu đề "Webhook" lại có dòng "Webhook: sự kiện bên ngoài gọi Naota làm việc". Mở trang ra là
  thấy ngay thứ cần dùng: số liệu, danh sách, nút bấm.
- Nút (i) trước đây đứng cạnh tiêu đề thừa thì chuyển sang cạnh nút hành động chính. Hoặc dùng
  `NaotaInfo.pair(html, nhãn)` với nhãn nói đúng thứ bên trong, ví dụ "Cách lấy cookie".
- Tiêu đề của thẻ bên trong trang phải cho thêm thông tin (một con số, một trạng thái), không nhắc
  lại tên trang hay tên tab.
- Trang tự ẩn `.cview-head` (Nhiệm vụ, Hội thoại, Nhóm, Chat) được phép có tiêu đề riêng, vì không
  còn gì để trùng.
- Nói chung là tiết kiệm chỗ: phần tổng quan đầu trang chỉ cao một hàng. Thứ gì phải bấm mới cần
  thì mở trong popup, không xổ xuống đẩy cả trang.

## Khung chat: sửa một chỗ là rà và đồng bộ mọi màn

Đổi giao diện khung chat ở một màn thì rà lại mọi màn có khung chat và đồng bộ luôn. Lý do: sửa
nút mic ở ô chat chính mà quên trang Nhóm và trang Hội thoại thì các màn lệch nhau, và chủ lại phải
nhắc thêm một lượt.

- Thay đổi nào về hình dáng hay cách chạy của khung chat (ô nhập, nút mic, nút gửi, đính kèm, phím
  Enter, trích dẫn, thẻ tin nhắn...) thì **trong cùng PR** phải làm luôn cho mọi màn có khung chat
  giống vậy, không đợi chủ nhắc.
- Các màn đang có: chat chính (`app.js`, `composer-dictate.js`), Nhóm (`teams.js`), Hội thoại và
  Chatbot (`inbox-reply.js` cho ô trả lời khách, `inbox_agent_chat.js` cho ô bàn với trợ lý). Mic đọc thành chữ dùng chung `dictate.js`. Tìm mọi chỗ gọi bằng
  `grep -n "NaotaDictate" dashboard/*.js`. Có thêm màn chat mới thì ghi tên vào danh sách này.
- Tự đánh số tiếp khi xuống dòng (`numbered_lines.js`, từ 11/11/2026) chạy bằng MỘT bộ nghe dùng chung.
  Bộ này biết các ô chat qua danh sách `BOXES` trong file đó. Có ô chat mới thì thêm selector của
  nó vào `BOXES`, kèm một dòng kiểm trong `tests/js/test_numbered_lines_wiring.js`.
- Màn nào cố ý để khác thì ghi lý do trong mô tả PR và báo rõ cho chủ.
- Mỗi màn đã đổi phải có test, để lần sau lệch nhau là CI đỏ.

## Tool Zalo mới đặt trong plugin `zalo-extras`, không mở plugin mới

Tính năng Zalo mới thì cho vào plugin Zalo đang có, không tạo plugin mới. Trước đây mỗi tính năng
Zalo lại sinh thêm một plugin (gửi ảnh, nhóm, đọc ảnh, kết bạn). Trang Plugin vì vậy có bốn mục
cho một thứ mà chủ xem là một. Gói `naota.zalo` 2.0.0 (trong kho `naota-store`) đã gộp cả bốn
lại thành MỘT plugin.

- Tool Zalo mới mà MCP của naota-zalo chưa có thì viết trong gói `naota.zalo` của `naota-store`,
  ở plugin `packs/naota.zalo/plugins/zalo-extras/`. Thêm hàm vào module đúng mảng
  (`send_media.py`, `group.py`, `read_images.py`, `friend.py`). Hoặc tạo module mới đặt cạnh đó
  rồi thêm tên vào `_PARTS` trong `plugin.py`. Ghi tên tool vào mục `tools` của `plugin.yaml`, và
  tăng số bản của plugin cùng với số bản của gói.
- **Không tạo thư mục plugin Zalo thứ hai**, cả trong gói đó lẫn trong `system/plugins/` của lõi.
  Test `tests/naota.zalo/test_zalo_extras.py` của kho báo đỏ khi gói có thêm thư mục plugin, thiếu
  một tool, hoặc một tool bị đổi mức quyền.
- Mỗi tool tự khai mức quyền lúc đăng ký (`min_mode`): chỉ đọc là `readonly`, ghi vào brain là
  `safe`, gửi hay thay đổi gì trên Zalo là `full`.
- Luật này không áp cho phần lõi của kênh Zalo (đăng nhập bằng QR, vòng đọc Hộp thư, bot trả lời).
  Phần đó vẫn ở `server/zalo_*.py` như cũ. Luật chỉ nói về tool mới để model gọi.

## Bộ não có lỗ về quyền: siết quyền ngay trên bộ não đó, không đổi model

Khi một bộ não hở về quyền hay về cách ly (ví dụ bot khách chạy Antigravity CLI với tới được hub
của chủ), cách sửa là giới hạn quyền của CHÍNH bộ não đó, đúng trên đường bị hở. Như vậy nó vẫn
chạy được, chỉ với quyền vừa đủ.

- **Không làm:** từ chối bộ não người dùng đã chọn, hay lặng lẽ chuyển lượt sang model khác cho
  khỏi lỗi. Người dùng chọn model là có lý do.
- **Làm:** tìm chỗ chặn thật sự có trong chính bộ não đó và dựng rào tại đó. Nên thử theo thứ tự:
  1. Cấu hình riêng cho từng lượt mà engine chấp nhận: cờ, file cấu hình riêng, tham số phiên
     (như `mcpServers` của `agy acp`). Không dùng file cấu hình chung của máy.
  2. Cổng duyệt từng lần gọi công cụ mà Naota trả lời (`can_use_tool` của Claude,
     `session/request_permission` của ACP), từ chối mọi thứ vượt mức quyền.
  3. Thư mục làm việc trống riêng, HOME riêng, môi trường không chứa bí mật.
  4. Lưới cuối cùng (tripwire): thấy công cụ ngoài phạm vi trong luồng sự kiện thì cắt lượt ngay,
     bỏ phần chữ đã sinh, báo cho chủ. Vẫn chạy trên cùng model đó.
- **Chỗ nào chưa đo được trên CLI thật** thì ghi rõ "chưa đo" trong chú thích và mô tả PR. Không
  lấy chuyện chưa đo làm lý do chặn bộ não.
- **Luật này không áp cho** đường dự phòng khi hết hạn mức hay quá tải mà CHỦ đã tự bật
  (`quota_fallback` của bot).

## Viết CHANGELOG.md

Nhật ký cập nhật được đọc trên màn hình dọc. Hãy viết cho người cầm ĐIỆN THOẠI đọc, không phải cho
lập trình viên đọc diff:

- **Ghi đủ hết:** mỗi tính năng mới, mỗi lỗi đã sửa, mỗi thay đổi người dùng nhìn thấy là một gạch
  riêng, dài 1 đến 2 câu. Không gộp nhiều việc vào một gạch, không bỏ sót việc nhỏ. Việc nội bộ
  như test, CI thì không ghi.
- Kể NGƯỜI DÙNG THẤY GÌ KHÁC ĐI, không kể tên hàm hay đường dẫn file. Chi tiết kỹ thuật để trong
  thân commit và mô tả PR.
- Dùng `**` và dấu nháy ngược ở mức vừa phải. Trang có hiển thị markdown, nhưng một dòng dày đặc
  ký hiệu thì đọc trên màn hẹp rất mệt.
- **Viết HAI bản:** khối tiếng Việt trong `CHANGELOG.md` (bản gốc), và khối tiếng Anh cùng số bản
  trong `CHANGELOG.en.md`, có cùng số nhóm `###`. Trang Cập nhật hiện bản tiếng Anh cho máy đọc
  tiếng Anh. `tests/python/test_nhat_ky_song_ngu.py` báo đỏ khi một số bản thiếu bản tiếng Anh. Vì
  vậy khối giữ số bản cũng phải có mặt ở cả hai file.

## Ngôn ngữ của commit, PR và code

Repo mở cho người đóng góp ở khắp nơi, nên phần NGƯỜI NGOÀI đọc phải viết tiếng Anh:

- **Lời commit, tiêu đề PR và mô tả PR:** tiếng Anh.
- **Mọi đoạn mã mới đều viết tiếng Anh:** tên module, hàm, biến, trường dữ liệu, chú thích,
  docstring, tên test và câu in trong `check(...)`. Kể cả khi thêm vào một file cũ đang viết tiếng
  Việt. Phần mã cũ không đụng tới thì không dịch lại. Chữ cho người dùng xem đi qua i18n (`vi.json`
  có dấu, và `en.json`). Bảng tra tên tiếng Việt cũ cho người nước ngoài nằm ở GLOSSARY, kiến trúc
  nằm ở `ARCHITECTURE.md`.
- **Luật cứng cho tên mới:** `tests/python/test_english_identifiers.py` báo đỏ khi có tên tiếng
  Việt MỚI (hàm, lớp, biến, tham số, tên file) trong `server/`, `tools/`, `cli/`, `dashboard/`. Tên
  cũ được liệt kê trong `tests/python/english_identifiers_baseline.json` và được để yên cho tới khi
  có PR đụng tới cụm đó. **Tuyệt đối không thêm tên mới vào file mốc cho test xanh**, hãy đặt tên
  tiếng Anh. Đổi tên xong thì không cần sửa file mốc.
- **Phần vẫn viết tiếng Việt:** `CHANGELOG.md` (bản gốc), chính file quy ước này, và các spec trong
  `docs/dev/`. Prompt gửi model thì viết tiếng Anh từ 15/11/2026 (xem mục "Chữ hiện lên màn hình").
- PR của người ngoài không cần sửa `VERSION` hay CHANGELOG. Người gộp PR sẽ tăng số và viết nhật
  ký.

## README và hướng dẫn cài nhanh ở nhiều thứ tiếng

- Bản gốc là bản tiếng Anh: `README.en.md` và `QUICKSTART.en.md`. Bản tiếng Việt
  (`docs/i18n/vi/README.md` và `QUICKSTART.md`) vẫn sửa tay cùng lúc như trước.
- Các bản trong `docs/i18n/<mã>/` còn lại (Trung, Tây Ban Nha, Nhật, Hindi, Bồ Đào Nha, Hàn, Nga,
  Đức, Pháp, Indonesia) là bản MÁY DỊCH. Thanh chọn ngôn ngữ được sinh ra từ danh sách `LANGS` trong
  `tools/check_translations.py` bằng lệnh `--bars`, đừng sửa tay từng file. Dòng đầu mỗi file ghi
  tên file gốc và hash của nó lúc dịch. Sửa README tiếng Anh xong thì KHÔNG bắt buộc dịch lại ngay:
  workflow **Translations** sẽ cảnh báo bản nào đã cũ. Khi dịch lại thì chạy
  `python tools/check_translations.py --stamp <file>` để cập nhật hash.
- Hình động trong README nằm ở `docs/assets/diagrams/*.svg`. Chữ trong hình là tiếng Anh và mọi bản
  dịch dùng chung. Riêng chú thích (alt) của hình thì dịch theo từng bản.
- `tests/python/test_translated_pages.py` canh link chết, anchor lệch và dấu gạch dài trong các
  bản dịch. Dịch lại xong phải chạy test này. `tests/python/test_docs_bilingual.py` canh các cặp
  trang Việt và Anh: chương mới phải có đủ hai bản, link sang nhau ở đầu trang.
- Server, giọng đọc và bộ tài liệu hướng dẫn đầy đủ chỉ có tiếng Anh và tiếng Việt. Chỉ thêm một
  thứ tiếng ĐẦY ĐỦ (lang_registry) khi có người dùng thật cần. Bản dịch CHỈ CHO DASHBOARD
  (`dashboard/i18n/xx.json`) thì được nhận riêng: nó hiện cho trình duyệt dùng thứ tiếng đó và có
  trong ô chọn ngôn ngữ. Khi đó server lưu `ui_lang` là tiếng Anh (`uiLangForServer` trong
  console.js), để Telegram, việc nền và giọng đọc ra tiếng Anh, không rơi về tiếng Việt.
