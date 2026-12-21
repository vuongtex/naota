# Bước 1: Khảo sát và lập sổ phủ

Mục tiêu của bước này: hiểu repo đủ để chia việc, chưa đi tìm lỗi. Kết quả là `map.md` (bản đồ)
và `coverage-ledger.json` (sổ phủ: danh sách ô việc). Chỉ đọc mã, chưa chạy gì của repo.

## 1.1 Bốn việc khảo sát

Giao bốn tác tử đọc mã song song (engine không có Task thì làm lần lượt). Mỗi tác tử chỉ đọc, trả
về danh sách có đường dẫn file và số dòng, không kết luận lỗi.

1. **Cửa vào.** Mọi chỗ dữ liệu từ bên ngoài đi vào: route HTTP, handler RPC, consumer hàng đợi,
   lệnh dòng lệnh, file được đọc, webhook, tác vụ định kỳ, công cụ mà mô hình AI gọi được, tin
   nhắn giữa các tiến trình. Ghi kèm ai gọi được (người lạ, người đã đăng nhập, quản trị, máy khác).
2. **Danh tính và quyền.** Ai là ai: phiên đăng nhập, token, khoá API, vai trò, chủ sở hữu bản ghi,
   khách thuê (tenant). Chỗ nào quyết định "được hay không": middleware, decorator, câu `WHERE` theo
   chủ, kiểm vai trò. Chỗ nào **không** đi qua các điểm đó.
3. **Dữ liệu và chỗ nguy hiểm.** Kho dữ liệu, file, bộ đệm, bí mật. Các "điểm chìm" nơi dữ liệu gây
   hại nếu bị điều khiển: câu SQL, lệnh shell, đường dẫn file, template, HTML, giải tuần tự hoá,
   yêu cầu mạng đi ra, eval, cấp quyền.
4. **Build, chạy, triển khai.** Cách build và chạy test cục bộ, file CI, Dockerfile, cấu hình mây,
   phụ thuộc và cách khoá phiên bản, những gì phụ thuộc vào hạ tầng không có trong repo.

## 1.2 Lần chạy trước

Tìm các thư mục `run-*` cũ của cùng repo. Có thì đọc `coverage-ledger.json` và `findings.json` của
chúng trước khi lập sổ mới. Luật:

- Commit cũ khác commit mới **không** chứng minh mã liên quan đã đổi hay chưa đổi. So chính đoạn mã.
- Lỗi cũ `confirmed`, mã liên quan **không đổi**: đưa vào danh sách nghi vấn của lần này, gắn vào
  một ô `planned` với `prior: "same_source"`, giữ nguyên id. Báo cho người săn **chỉ đúng lỗi đó**
  để họ không báo lại, rồi vẫn cho qua bước kiểm chứng như nghi vấn mới.
- Lỗi cũ `confirmed`, mã **đã đổi**: tạo ô `prior: "changed_source"` để kiểm lại. Không đưa vào danh
  sách cần tránh. Chỉ giữ `confirmed` nếu lần này kiểm lại vẫn thấy.
- Lỗi cũ `unproven`, ô cũ `deferred`, `blocked`, `out_of_scope`: đều là việc của lần này, không được
  coi là đã xong.
- Lỗi cũ `refuted`: chỉ bỏ qua đúng lời khẳng định đã bị bác, ô chứa nó vẫn phải kiểm.
- Lần trước là `quick` hay kiểm một phần thì chỉ có giá trị ở phần đã ghi, không ngầm hiểu "phần còn
  lại ổn".

Lần chạy cũ làm bằng bản skill trước (file `findings.json` và `coverage-ledger.json` là một mảng,
không có trường `format`): vẫn đọc được, chỉ không chạy hai file kiểm mới trên chúng. Đổi trạng
thái cũ sang mới: `needs_validation` là `unproven`, `rejected` là `refuted`, `confirmed` giữ nguyên.

Không có lần chạy trước thì ghi rõ điều đó trong báo cáo. Không bao giờ nói một lần chạy đã vét hết.

## 1.3 Viết `map.md`

Ngắn, đủ để người săn hiểu ngay:

- Repo làm gì, viết bằng gì, chạy ở đâu (theo những gì mã cho thấy).
- Bảng **mặt tiếp xúc** (surface): tên ngắn, cửa vào chính, ai gọi được.
- Bảng **hàng rào** (boundary): bên nào sang bên nào, điểm kiểm đặt ở đâu (file:dòng).
- Các **khu vực** (area) của mã: tên ngắn, thư mục.
- Điểm chìm quan trọng, bí mật, kho dữ liệu.
- Những điều mã **không** cho thấy mà kết luận sẽ phụ thuộc vào (proxy, IAM, cấu hình mây...).
- Chuyên đề đã chọn và vì sao; chuyên đề đã loại và vì sao.
- Lệnh build và test cục bộ, và hộp cát hiện có đủ bốn rào chưa.

## 1.4 Chọn chuyên đề

Dựa vào bảng trong SKILL.md, chọn file chuyên đề theo thứ **thật sự có** trong repo, không chọn
cho đủ. Ghi tên file đã chọn (bỏ đuôi `.md`, ví dụ `WEB-PROTOCOL-AND-AUTH`) vào `run.json` và vào
trường `topics` của từng ô liên quan.

## 1.5 Lập sổ phủ

Một **ô** là một tổ hợp: mặt tiếp xúc × hàng rào × khu vực × họ tấn công (lấy tên họ ở
ATTACK-CLASSES.md). Mỗi phần viết bằng slug thường (`a-z`, `0-9`, `-`). Id của ô là bốn phần nối
bằng `/`, ví dụ `http-api/shop-to-shop/orders/object-access`. Id sinh ra từ nội dung nên chạy lại
vẫn ra đúng id cũ, so được giữa các lần chạy.

- Chỉ lập ô có ý nghĩa: họ tấn công phải áp được vào mặt tiếp xúc đó. Tổ hợp vô nghĩa thì không lập,
  hoặc lập rồi ghi `not_applicable` kèm lý do nếu người đọc dễ thắc mắc.
- Mức `quick`: phần khu vực ghi `all`. Mức `deep`: chia khu vực nhỏ hơn và thêm giai đoạn vòng đời
  vào tên khu vực (ví dụ `orders-export`, `orders-delete`).
- Sắp các ô theo id. Tác tử điều phối là người duy nhất sửa sổ.

Khung của file:

```json
{
  "format": "naota-security-coverage/1",
  "run": { "profile": "standard", "claim": "partial", "round": 1 },
  "units": [
    {
      "id": "http-api/shop-to-shop/orders/object-access",
      "surface": "http-api",
      "boundary": "shop-to-shop",
      "area": "orders",
      "attack": "object-access",
      "paths": ["api/orders.py", "api/models/order.py"],
      "topics": ["DATA-ISOLATION-AND-LIFECYCLE"],
      "prior": "new",
      "status": "planned",
      "round": 1,
      "agent": null,
      "checks": [],
      "findings": [],
      "note": null,
      "history": []
    }
  ]
}
```

Ý nghĩa các trạng thái của ô:

| `status` | Nghĩa | Có người giữ? | Cần `note`? |
| --- | --- | --- | --- |
| `planned` | Chưa giao | không | không |
| `assigned` | Đang có người săn | có | không |
| `covered` | Đã kiểm hết đường dẫn, không thấy gì | có | không |
| `candidate` | Đã kiểm hết đường dẫn, có nghi vấn (ghi id trong `findings`) | có | không |
| `blocked` | Không kiểm được (thiếu hộp cát, thiếu mã) | có | có |
| `deferred` | Để lần sau (hết ngân sách, mức `quick`) | không | có |
| `not_applicable` | Ô không áp dụng | không | có |
| `out_of_scope` | Ngoài phạm vi người dùng chọn | không | có |

`run.claim` chỉ được là `complete` khi mọi ô đã là `covered`, `candidate` hay `not_applicable`, và
mức chạy không phải `quick`. `validate-coverage-ledger.cjs` kiểm các luật này.

## 1.6 Ước lượng trước khi săn

Đếm số ô, suy ra số người săn, cộng các lượt soát bắt buộc và phần giữ cho kiểm chứng. Có ngân sách
thì so với ngân sách. Không đủ thì nói thẳng và đề xuất thu hẹp phạm vi hay hạ mức chạy, không âm
thầm làm mỏng bằng chứng.
