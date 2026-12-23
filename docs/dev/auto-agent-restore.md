# Trợ lý mất file rồi có lại: lúc nào Auto tự nối tiếp, lúc nào phải hỏi

Tài liệu này nói thêm về hợp đồng A1, chỗ quy định mã `missing` phải được chủ dự án xác nhận.

Mã nằm ở:

- `server/agent_registry.py`, hàm `AgentRegistry.reconcile`;
- `server/agent_roster.py` (đọc file trợ lý trong bộ não) và `server/routes/resonance_agents.py`;
- `pack_content.PackContent.placed_agents`.

Test đi kèm: `tests/python/test_pack_reinstall_auto.py` và `tests/js/test_pack_confirm_ui.js`.

## Chuyện gì đã xảy ra

Ở brain PSC Advisor có gói "ECC: Đội lập trình", gồm 17 trợ lý. Người dùng gỡ gói, rồi cài lại từ Store.
Kết quả: cả 17 thẻ đều hiện "Auto: Cần xác nhận". Họ phải mở từng thẻ và bấm "Đúng trợ lý cũ". Cài lại lần
nữa thì lại phải bấm đủ 17 lần.

Vì sao? Khi gỡ gói, file trợ lý bị xoá trên đĩa. Sổ Auto thấy file biến mất nên đổi mã sang `missing`. Khi file
cùng tên quay lại, mã không tự mở ra. Lý do là luật A1: một file khác mang tên cũ không được hưởng Auto đang chạy.
Luật này đúng. Chỗ thiếu là nó không tách được hai chuyện: gói đặt lại chính trợ lý của nó, và một file lạ tình
cờ trùng tên.

## Cách làm bây giờ

Có hai trường hợp không cần ai quyết. Khi đó host tự chuyển mã `missing` về `active` và GIỮ NGUYÊN mã, y như chủ
vừa bấm "Đúng trợ lý cũ".

1. **File đến từ đúng nguồn cũ.** Khi mã còn `active`, host ghi lại file đó từ đâu ra. Nếu gói đặt file vào và
   chưa ai sửa thì ghi `pack:<mã gói>`. Nếu là file người dùng viết thì để rỗng. Sau này mã `missing` thấy file
   quay lại, và file đó đúng là bản gốc của chính gói đã ghi, thì nhận lại luôn. Công tắc, mục tiêu và cuộc trò
   chuyện chạy tiếp. Mục tiêu được hẹn giờ thức dậy như lúc chủ đã xác nhận.
2. **Không có gì đang mở.** Auto của mã đang tắt, và mã không còn mục tiêu nào mở. Xác nhận cách nào thì cũng
   chẳng có gì tự chạy. Sau đó nếu chủ bật Auto thì đó là chủ tự quyết với file đang có.

Những trường hợp còn lại vẫn hỏi như trước. Cụ thể là khi Auto đang bật hoặc còn mục tiêu mở, mà file quay lại
KHÔNG phải bản gốc của gói đã ghi. Ví dụ: file người dùng tự viết, file của gói nhưng đã bị sửa, file của một gói
khác, hoặc gói đặt file đè lên tên một trợ lý vốn do người dùng viết.

Mỗi lần nhận lại, host ghi một sự kiện `restored`, kèm lý do `same_origin` hoặc `nothing_open`, và tăng
`config_version`. Nhờ vậy cổng nào đang giữ version cũ cũng thấy có thay đổi. Việc ghi nguồn gốc là sự kiện
`origin`, sự kiện này không làm đổi version.

## Mã chạy ở đâu

Chỉ có MỘT chỗ làm cả ba việc (chốt `missing`, ghi nguồn gốc, nhận lại): `AgentRegistry.reconcile`, gọi qua `AgentPage.sync`.
Nó được gọi ở ba nơi:

- `GET /resonance/agents`, dùng cho trang Cộng sự và trang Cài đặt. Trước đây chỗ này đã chốt `missing` rồi.
- `POST /packs/install`, gọi ngay sau khi gói đặt file xong. Nhờ vậy nhóm và mục tiêu dùng lại được trợ lý mà
  không cần ai mở trang Cộng sự.
- `POST /packs/uninstall`, gọi hai lần: một lần TRƯỚC khi xoá file (để ghi nguồn gốc cho mã nào chưa có), một lần
  sau khi xoá.

Khi trạng thái thay đổi, hai route của gói báo cho các tab đang mở qua gói WS `resonance_agents`.

## Xác nhận một lần cho cả gói

Máy nâng cấp từ bản cũ có thể còn giữ mã `missing` chưa bao giờ được ghi nguồn gốc. Mã nào Auto tắt và không còn
mục tiêu mở thì tự quay về theo trường hợp 2 ở trên. Các mã khác vẫn phải hỏi, nhưng chỉ hỏi một lần cho cả gói:

- `GET /resonance/agents` trả thêm hai trường `pack` và `pack_name` cho trợ lý nào đang có file bản gốc của một gói.
- Trên trang Cộng sự, gói nào có từ hai trợ lý đang chờ thì ngay dưới thanh lọc hiện một dòng "N trợ lý của gói X
  cần xác nhận Auto", kèm nút "Đúng trợ lý cũ, xác nhận tất cả". Nếu chỉ có một trợ lý chờ thì vẫn trả lời ngay
  trên thẻ của nó.
- Nút này gửi `POST /resonance/agents/confirm` với `{pack, same: true}`. Server tự tìm các mã cần xác nhận (đang
  `missing`, file đã có lại, và là bản gốc của gói đó). Server không nhận danh sách mã từ trình duyệt. Nút chỉ có
  một nghĩa là "đúng trợ lý cũ". Muốn coi là trợ lý mới thì phải quyết riêng từng trợ lý, trên bảng của trợ lý đó.

Bấm xác nhận xong, nguồn gốc đã được ghi. Những lần cài lại sau sẽ không hỏi nữa.

## Chưa làm được

- Gói đổi mã (`replaces`): nếu gỡ gói mã cũ rồi cài thẳng gói mã mới, nguồn gốc sẽ không khớp nên vẫn hỏi. Chỉ hỏi
  một lần và có nút cho cả gói. Còn nếu cập nhật tại chỗ qua `replaces` thì file không hề mất, nên chẳng có gì để
  hỏi.
- File của gói mà người dùng đã sửa thì không còn tính là "của gói". Khi gỡ gói, file đó được giữ lại và mã vẫn
  `active`. Nếu sau này file đó mất rồi có lại, host hỏi như với file của người dùng.
