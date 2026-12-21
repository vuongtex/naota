# Bước 3 đến 5: Kiểm chứng, ghi kết quả, báo cáo

Nguyên tắc xuyên suốt: **người kiểm không phải người tìm ra**. Người kiểm là tác tử mới, chỉ nhận
lời khẳng định và chỗ trong mã, không nhận lý lẽ hay ghi chú của người săn. Việc của họ là cố **bác
bỏ** nghi vấn; không bác được mới là lỗi.

## Bước 3: Kiểm chứng từng nghi vấn

### 3.1 Lời giao cho người kiểm

```text
Vai: người kiểm chứng bảo mật, độc lập, chỉ phòng thủ.
Nghi vấn: <id>, <title>.
Lời khẳng định: <boundary: attacker / victim / control> và <claim>.
Chỗ trong mã: <path và evidence: file, dòng, một dòng mô tả>.
Bản đồ: <đoạn map.md về hàng rào này>.
Chuyên đề: <phần "Trước khi báo lỗi" của file chuyên đề liên quan>.
Thư mục được ghi: <run>/agents/<id người kiểm>/scratch/ .
Luật an toàn: <giống lời giao cho người săn>.
Việc phải làm:
  1. Tự đọc lại từng file và dòng; đường đi có thật không, có chỗ nào chặn trước không.
  2. Tìm lý do để bác: điểm kiểm nằm ở tầng khác (middleware, ORM, proxy trong repo), cửa vào không
     ai bên ngoài gọi được, hành vi là chủ ý, người bị hại chính là người làm.
  3. Nếu hộp cát đủ bốn rào, chạy kiểm cục bộ nhỏ nhất để thấy kết quả.
  4. Kết luận đúng một trong ba: confirmed, unproven, refuted.
Trả về đúng một bản ghi theo khuôn findings.json của trạng thái đã chọn, không thêm văn xuôi.
```

### 3.2 Chọn trạng thái

- `confirmed`: tự lần lại được cả đường đi, không tìm thấy chỗ chặn, và kết quả **đã thấy khi chạy
  thử** trên bản sao cục bộ, trong hộp cát, với dữ liệu giả. Chỉ đọc mã thì chưa đủ, dù lập luận chắc
  đến đâu. Ghi `proof` (cách dựng, dữ liệu vào, từng bước, điều đã thấy), `severity`, `confidence`,
  `fix`.
- `unproven`: đường đi có trong mã, nhưng sự thật quyết định nằm ngoài chỗ được phép kiểm (cấu hình
  thật, proxy, IAM), hoặc chưa chạy thử được trên máy cục bộ (không dựng được hộp cát, thiếu phụ
  thuộc, lần chạy không ra kết quả rõ). Ghi đúng điều còn thiếu trong `missing` và ít nhất một
  kế hoạch trong `plan`: `local` (cách kiểm khi có hộp cát) hoặc `owner` (việc chủ hệ thống tự xem,
  ví dụ "mở trang cấu hình X xem giá trị Y"), không phải cách tấn công hệ thống thật.
- `refuted`: tìm thấy chỗ chặn, hoặc kết quả không xảy ra, hoặc không ai vượt rào nào. Ghi `reason`.

Không rõ giữa `confirmed` và `unproven` thì chọn `unproven`. Không được nâng một `unproven` lên
`confirmed` chỉ vì "khả năng cao".

### 3.3 Chấm mức (chỉ `confirmed`)

- `severity.impact`: tác hại **đã chứng minh**, theo thang trong SKILL.md, kèm lý do.
- `severity.likelihood`: dễ hay khó xảy ra với điều kiện đã ghi trong `conditions`, kèm lý do.
- `severity.level`: mức chung, không cao hơn `impact.level`.
- `confidence`: `high` khi lần chạy thử cho thấy đúng kết quả đã mô tả và điều kiện giống thật;
  `medium` khi chạy thử thấy kết quả nhưng phải giả lập một phần môi trường (ghi phần nào trong
  `conditions`); `low` hiếm khi hợp lý cho `confirmed`, thấy thấp vậy thì nên là `unproven`.

## Bước 4: Ghi `findings.json` và kiểm lại cuối

### 4.1 Ghi file

Tác tử điều phối ghi một file duy nhất:

```json
{
  "format": "naota-security-findings/1",
  "target": { "repo": "shop-api", "commit": "a1b2c3d", "dirty": false },
  "findings": [ ]
}
```

- Mỗi phần tử là một bản ghi `confirmed`, `unproven` hoặc `refuted` theo `report-schema.json`.
  Mỗi trạng thái chỉ có trường của nó: bản ghi `unproven` không có `severity`, `refuted` không có
  `fix`...
- Sắp theo `id`, không trùng id. Id giữ nguyên từ lúc người săn đặt.
- `path` theo thứ tự: bước đầu là chỗ dữ liệu của kẻ tấn công đi vào, bước cuối là chỗ gây hại.
  `evidence` là các dòng phụ chứng minh thêm (có thể rỗng).
- Đường dẫn file luôn tương đối với gốc repo, dùng `/`.
- Nghi vấn chưa kịp kiểm chứng **không** vào file này.

Chạy hai lệnh, sửa tới khi cả hai báo `OK`:

```bash
node <skill>/validate-findings.cjs <run>/findings.json
node <skill>/validate-coverage-ledger.cjs <run>/coverage-ledger.json --findings <run>/findings.json
```

Lệnh thứ hai còn kiểm hai chiều: id nào trong sổ phủ cũng phải có trong `findings.json`, và bản ghi
nào cũng thuộc về một ô.

### 4.2 Kiểm lại cuối

Giao một tác tử **mới** (mức `deep` thì khác cả người kiểm ở bước 3) đọc `findings.json` và mã:

- mở lại từng file và dòng, mô tả có khớp mã ở commit đang kiểm không;
- mức nặng nhẹ có đúng với tác hại đã chứng minh không;
- cách sửa có chặn đúng gốc lỗi không, test đề xuất có bắt được lỗi không;
- bản ghi `unproven` có nói đúng điều còn thiếu không.

Sửa chữ nhỏ (số dòng lệch, câu chưa rõ) thì tác tử điều phối tự sửa. Thay đổi **lớn** (đổi trạng
thái, đổi mức, đổi đường đi) thì giao thêm một người kiểm mới cho riêng bản ghi đó, rồi chạy lại hai
lệnh kiểm.

## Bước 5: Báo cáo

Viết từ `findings.json` và sổ phủ, **không** thêm điều gì không có trong đó. Không ghi cách tấn công
hệ thống đang chạy thật; tái hiện chỉ trên bản cục bộ với dữ liệu giả.

### `report.md`

1. **Nếu lần chạy chưa xong**: đoạn đầu tiên nói rõ lý do (`run.json`), những id chưa kiểm chứng và
   những ô còn dở.
2. **Tóm tắt**: repo, commit, mức chạy, phạm vi, số lỗi theo mức nặng nhẹ, số `unproven`, số
   `refuted`. Câu về độ phủ lấy từ sổ phủ: bao nhiêu ô `covered`, `candidate`, `blocked`,
   `deferred`, `out_of_scope`. Có hay không có lần chạy trước. Không bao giờ nói "đã kiểm hết".
3. **Bảng lỗi đã xác nhận**: id, tiêu đề, mức, file chính. Sắp từ nặng tới nhẹ.
4. **Từng lỗi đã xác nhận**: hàng rào bị vượt (ai, bị hại gì, rào nào), gốc lỗi, đường đi (file:dòng),
   điều kiện, cách tái hiện cục bộ, mức và lý do, cách sửa (điều luôn phải đúng, chỗ sửa, test).
5. **Ô bị chặn và để lần sau**: id ô và lý do.
6. **Nghi vấn đã bác**: một dòng mỗi cái, để lần sau khỏi đuổi lại.

### `to-check.md`

Mỗi bản ghi `unproven` một mục: tiêu đề, đường đi trong mã, **điều còn thiếu**, kế hoạch `local`
và `owner`. Viết sao cho chủ hệ thống tự kiểm được bằng cách xem cấu hình hay chạy bản thử của họ.

Viết xong thì đổi `run.json` sang `"status": "done"` (hoặc `incomplete` kèm `reason`) và báo người
dùng: số lỗi theo mức, đường dẫn ba file chính.
