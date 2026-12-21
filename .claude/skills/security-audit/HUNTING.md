# Bước 2: Săn lỗi theo sổ phủ

Người săn tìm **nghi vấn**, chưa kết luận lỗi. Mọi nghi vấn đều phải qua bước 3 (kiểm chứng) do
một tác tử khác làm.

## 2.1 Chia đợt

1. Lấy các ô `planned` trong sổ phủ, xếp ưu tiên: rào quan trọng trước (đăng nhập, tách khách
   thuê, chạy lệnh), cửa vào người lạ gọi được trước cửa vào nội bộ.
2. Mỗi người săn nhận một ô, hoặc vài ô cùng khu vực nếu mã nhỏ. Đặt `agent` là id của người săn,
   `status` là `assigned`, `round` là số đợt hiện tại.
3. Trước khi giao, kiểm ngân sách còn đủ giữ phần cho lượt soát và kiểm chứng (xem SKILL.md).

## 2.2 Lời giao việc cho người săn

Mỗi người săn là một tác tử mới. Lời giao gồm đủ các mục sau, viết thẳng vào lời giao, không bảo
người săn "tự đọc SKILL.md":

```text
Vai: người săn lỗi bảo mật, chỉ phòng thủ.
Ô được giao: <id ô>, đường dẫn: <paths>.
Bản đồ: <đoạn map.md liên quan: cửa vào, hàng rào, điểm kiểm>.
Chuyên đề: <nội dung file chuyên đề đã chọn, hoặc phần liên quan>.
Họ tấn công: <mục tương ứng trong ATTACK-CLASSES.md>.
Không báo lại các lỗi sau (đã biết, mã không đổi): <danh sách id + một dòng mô tả, hoặc "không có">.
Thư mục được ghi: <run>/agents/<id>/scratch/ . Không ghi chỗ nào khác.
Luật an toàn:
  - Đọc mã thoải mái. Chạy mã của repo chỉ trong hộp cát có đủ: không mạng ra ngoài, môi trường rỗng,
    mã chỉ đọc, chỉ ghi vào scratch/, có giới hạn CPU, bộ nhớ, tiến trình, đĩa, thời gian.
    Thiếu rào nào thì không chạy, ghi lại là thiếu rào đó.
  - Không cài gì, không gọi máy chủ thật, chỉ dùng dữ liệu và tài khoản giả.
  - Dừng ở hiệu ứng nhỏ nhất đủ chứng minh. Không viết mã khai thác hoàn chỉnh.
  - Không chép biến môi trường, token, mật khẩu vào kết quả.
Cổng nghi vấn: chỉ báo khi trả lời được đủ: ai tấn công, đưa vào gì, rào nào lẽ ra chặn,
ai bị hại, kết quả cụ thể. Mỗi bước phải có file và số dòng.
Trả kết quả đúng khuôn JSON bên dưới, không thêm văn xuôi.
```

## 2.3 Cách săn

- **Đi hai chiều.** Từ cửa vào đi xuôi tới điểm chìm, và từ điểm chìm đi ngược lên mọi cửa vào gọi
  tới nó. Lối đi ngược hay tìm ra cửa vào bị quên.
- **Tìm điểm kiểm rồi thử phá nó.** Với mỗi hàng rào: điểm kiểm nằm đâu, mọi đường có đi qua nó
  không, nó có kiểm đúng thứ cần kiểm không. Thử trong đầu: bỏ qua, đổi thứ tự bước, mã hoá khác
  (chữ hoa, `%2e`, Unicode tương đương), giá trị biên (rỗng, âm, rất lớn, mảng thay chuỗi), hai
  yêu cầu cùng lúc.
- **Đọc cả nhánh lỗi.** Ngoại lệ bị nuốt, giá trị mặc định khi thiếu cấu hình, đường "tạm thời cho
  qua" khi dịch vụ phụ lỗi.
- **So hai nơi cùng làm một việc.** Bản web và bản API, trang danh sách và trang chi tiết, bản cũ
  và bản mới của cùng route. Nơi nào kiểm ít hơn thì đáng ngờ.
- **Thấy một gốc lỗi nặng thì tìm anh em của nó.** Lỗi `high` hay `critical` thường lặp ở chỗ
  khác dùng cùng mẫu mã (cùng hàm tiện ích, cùng cách lọc, cùng thư viện). Tìm hết trong ô được giao;
  chỗ nằm ngoài ô thì ghi vào `note` để tác tử điều phối mở ô mới, không tự săn ngoài phạm vi.
- **Không đoán phần không thấy.** Kết luận phụ thuộc vào proxy, mây, trình duyệt thì ghi rõ thiếu
  gì; đó là `unproven`, không phải lỗi, cũng không phải "an toàn".

## 2.4 Khi nào được chạy thử

Chỉ khi hộp cát đủ bốn rào. Ưu tiên theo thứ tự: một test có sẵn, một hàm gọi riêng lẻ, một file
đầu vào nhỏ, một test tích hợp với hai tài khoản giả, một máy khách gọi vào 127.0.0.1 trong hộp cát.
Dừng ngay khi thấy kết quả sai (giá trị trả về sai, bản ghi giả của người khác lộ, công cụ kiểm bộ
nhớ báo). File bằng chứng để trong `scratch/` và liệt kê trong kết quả; tác tử điều phối mới là
người chép sang `artifacts/`.

## 2.5 Khuôn kết quả của người săn

```json
{
  "agent": "hunter-03",
  "units": [
    {
      "id": "http-api/shop-to-shop/orders/object-access",
      "status": "candidate",
      "checks": [
        { "path": "api/orders.py", "method": "read", "result": "get_order lọc theo id, không lọc shop_id", "artifact": null },
        { "path": "api/models/order.py", "method": "local", "result": "test hai shop giả trả 200", "artifact": "scratch/test-output.txt" }
      ],
      "note": null
    }
  ],
  "candidates": [
    {
      "id": "api/orders.py:get_order:object-access",
      "title": "Người của shop A đọc được đơn của shop B",
      "boundary": { "attacker": "...", "victim": "...", "control": "..." },
      "claim": "Kết quả cụ thể mà người săn tin là xảy ra",
      "path": [ { "file": "api/orders.py", "line": 12, "note": "..." } ],
      "evidence": [ { "file": "api/orders.py", "line": 18, "note": "..." } ],
      "local_check": "Lệnh và đầu vào đã chạy trong hộp cát, hoặc null"
    }
  ]
}
```

- `status` của ô chỉ là `covered`, `candidate` hay `blocked`. `blocked` phải có `note`.
- Mỗi đường dẫn của ô phải có ít nhất một `checks`.
- Id của nghi vấn sinh từ nội dung: `<file chính>:<hàm hay route>:<họ tấn công>`, chữ thường. Cùng
  một gốc lỗi thì cùng id, dù thấy từ nhiều cửa vào. Id không chứa số dòng, số đợt, tên người săn hay
  kết luận, để lần chạy sau vẫn khớp được.

## 2.6 Gom kết quả

Tác tử điều phối, sau mỗi người săn:

1. Kiểm khuôn JSON. Sai khuôn thì yêu cầu trả lại, không tự đoán.
2. Gộp nghi vấn cùng gốc lỗi về một id; giữ tất cả cửa vào trong `path` hay `evidence`.
3. Chép file bằng chứng được liệt kê từ `scratch/` sang `artifacts/` theo đúng thủ tục trong
   SKILL.md, rồi đổi đường dẫn trong `checks` thành `agents/<id>/artifacts/...`.
4. Cập nhật sổ phủ: `status`, `checks`, `findings`, `note` của từng ô. Chạy
   `validate-coverage-ledger.cjs` sau mỗi lần sửa sổ.

## 2.7 Lượt soát chỗ sót

Sau mỗi đợt, giao một tác tử **mới** đọc `map.md`, sổ phủ và kết quả đã gom (không đọc lý lẽ của
người săn). Nó tìm:

- cửa vào, hàng rào, khu vực trong bản đồ mà chưa có ô;
- ô `covered` mà `checks` mỏng (chỉ đọc một file trong khi đường đi qua nhiều file);
- ô `blocked` có thể gỡ được bằng cách khác;
- họ tấn công hiển nhiên áp dụng mà chưa có ô.

Đề xuất được chấp nhận thì: ô mới vào sổ ở trạng thái `planned`; ô cần làm lại thì chuyển lần làm cũ
vào `history` (đợt, người cũ, trạng thái cũ, lý do), đặt người săn **mới** và đợt mới.

- `standard`, `deep`: lặp đợt săn và lượt soát cho tới khi một lượt soát cuối (do một tác tử khác
  nữa làm) không ra thêm gì.
- `quick`: một đợt săn, một lượt soát. Phần soát ra thêm ghi `deferred` kèm lý do, không săn tiếp.
