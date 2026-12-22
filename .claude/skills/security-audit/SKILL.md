---
name: Security Audit
name_en: "Security Audit"
description: "Kiểm bảo mật mã nguồn: tìm lỗ hổng có bằng chứng, một tác tử khác kiểm lại từng lỗi, báo cáo kèm cách sửa."
description_en: "Security review of source code: find vulnerabilities with evidence, have a second agent re-check each one, report with fixes."
group: Security
---

# Kiểm bảo mật mã nguồn

Mục tiêu: tìm chỗ mã nguồn để một người **vượt qua hàng rào** mà lẽ ra họ không qua được, rồi
đưa cho chủ mã: bằng chứng trong mã, cách tái hiện an toàn, mức nặng nhẹ và cách sửa nhỏ nhất.
Skill này chỉ dùng để **phòng thủ**: kiểm mã mà người dùng sở hữu hoặc được phép kiểm.

## Khi nào dùng

Hai cách dùng:


- **Hỏi nhanh** (mặc định): người dùng hỏi về một đoạn mã, một lỗi nghi ngờ, cách kiểm một loại
  lỗi. Chỉ đọc phần liên quan của skill, trả lời trong chat. Không tạo thư mục, không ghi file.
- **Kiểm trọn**: người dùng nói rõ "kiểm bảo mật cả repo", "pen-test mã này", "rà toàn bộ và xuất
  báo cáo". Chạy đủ 5 bước bên dưới và ghi đủ file.

Không rõ người dùng muốn cách nào thì hỏi lại một câu trước khi tạo file.

## Luật an toàn (cả hai cách đều giữ)

1. **Đọc mã thì thoải mái, chạy mã thì phải có hộp cát.** Mã của repo đang kiểm (build, test,
   script, trình duyệt, máy ảo) chỉ được chạy khi có đủ bốn rào do hệ điều hành ép:
   - không có mạng ra ngoài (chỉ cho vòng lặp nội bộ 127.0.0.1 riêng của hộp cát);
   - biến môi trường rỗng, chỉ thêm biến cần thiết với giá trị giả; `HOME`, thư mục tạm, bộ đệm
     đều nằm trong thư mục nháp;
   - mã và công cụ chỉ đọc; tiến trình chỉ được ghi vào thư mục `scratch/` của chính nó;
   - giới hạn CPU, bộ nhớ, số tiến trình, dung lượng file, dung lượng đĩa và thời gian.
   Thiếu một rào thì **không chạy**. Ghi lỗi đó là `unproven`, nói rõ thiếu rào nào và kế hoạch kiểm.
2. Không cài thêm thư viện, không để build tự tải về. Chỉ dùng thứ đã có trên máy.
3. Chỉ dùng tài khoản giả, dữ liệu giả, khoá giả. **Không đụng hệ thống đang chạy thật**: không gọi
   máy chủ thật, không dò dịch vụ bên ngoài, không đọc dữ liệu người khác, không tốn tiền API,
   không thử làm sập dịch vụ dùng chung, không phát hành hay sửa bản phát hành.
4. Dừng ở **hiệu ứng nhỏ nhất** đủ chứng minh: một giá trị trả về sai, một bản ghi giả của tài khoản
   khác lộ ra, một cảnh báo của công cụ kiểm bộ nhớ. Không viết mã khai thác hoàn chỉnh, không cài
   cửa hậu, không xoá dấu vết.
5. Không chép biến môi trường của máy, mật khẩu, token, cookie vào bất kỳ file nào.
6. Kiểm xong **không sửa mã của repo**. Skill chỉ mô tả cách sửa.

## Thế nào mới là một lỗi

Một lỗi thật phải trả lời đủ năm câu:

| Câu hỏi | Ví dụ |
| --- | --- |
| Ai tấn công, quyền thấp hơn ai? | Người dùng đã đăng nhập của shop A |
| Họ đưa vào cái gì, làm hành động gì? | Gọi `GET /orders/2` |
| Hàng rào nào lẽ ra chặn? | Mỗi shop chỉ xem đơn của mình |
| Ai hay cái gì bị hại? | Đơn hàng của shop B |
| Kết quả cụ thể là gì? | Trả về đầy đủ đơn của shop B |

Thiếu một câu thì đó **chưa phải lỗi**. Không gọi là lỗi những thứ sau:

- thiếu một "thói quen tốt" (header, cấu hình) mà không ai vượt rào được nhờ nó;
- đoán hành vi của proxy, nhà cung cấp mây, trình duyệt mà mã không cho thấy;
- tự làm hại chính mình (người dùng xoá dữ liệu của chính họ);
- một lần crash của trình đọc file mà không gây hại cho ai khác.

Rào nằm ngoài repo (proxy, tường lửa, cấu hình mây, chính sách đăng nhập) vẫn là rào thật. Mã
không cho thấy thì **không đoán có, cũng không đoán không**: ghi `unproven`, nói đúng sự thật còn
thiếu và cách để chủ hệ thống tự kiểm.

## Ba trạng thái của một kết quả

- `confirmed`: đã thấy đường đi trong mã, **đã chạy thử trên bản sao cục bộ với dữ liệu giả và
  thấy tận mắt kết quả** (ghi trong `proof.observed`), và một tác tử khác đã kiểm lại. Lập luận từ
  mã dù chắc đến đâu mà chưa chạy thử được thì vẫn là `unproven`. Chỉ trạng thái này có mức nặng nhẹ.
- `unproven`: nghi ngờ có cơ sở trong mã nhưng sự thật quyết định nằm ngoài chỗ được phép kiểm.
  Đây **không phải** "lỗi nhẹ", nên không có mức nặng nhẹ.
- `refuted`: đã kiểm và bác bỏ. Giữ lại để lần sau không đuổi theo lại.

## Mức nặng nhẹ (chỉ cho `confirmed`)

- **critical**: người chưa đăng nhập chạy được mã trên máy chủ, đọc được toàn bộ kho dữ liệu, hoặc
  chiếm được tài khoản bất kỳ.
- **high**: phá hẳn một hàng rào quan trọng: vượt đăng nhập, đọc hoặc ghi dữ liệu của khách khác,
  chèn script chạy ở máy người khác, người đã đăng nhập chạy được mã, người lạ làm dừng dịch vụ
  dùng chung từ xa.
- **medium**: vượt rào thật nhưng phạm vi hẹp, điều kiện hiếm, hoặc chỉ hại một nhóm nhỏ.
- **low**: lộ thông tin nội bộ không bí mật, hoặc phải cố rất nhiều mà được rất ít.
- **info**: đúng là có, nhưng tác hại rất nhỏ; thường chỉ là một mắt xích của lỗi khác.

Phân biệt high và medium: kết quả **phá hẳn** một rào cho hành động có hậu quả thật, hay chỉ
**làm yếu** nó? Không nói được thiệt hại cụ thể thì mức thật thấp hơn cảm giác. Mức chung không
được cao hơn mức tác hại đã chứng minh (`validate-findings.cjs` chặn việc này).

## Cách sửa

Với mỗi lỗi `confirmed`, nói rõ **điều luôn phải đúng** (ví dụ: "đơn chỉ trả cho thành viên của
shop sở hữu đơn"), rồi chỉ ra chỗ sửa hẹp nhất tại điểm quyết định cuối cùng còn đáng tin, kèm một
test chặn lỗi quay lại. Tránh lời khuyên chung chung kiểu "nên tăng cường bảo mật".

## Quy trình kiểm trọn

| Bước | Làm gì | Đọc |
| --- | --- | --- |
| 1. Khảo sát | Vẽ bản đồ mã, các hàng rào, cách build; chọn chuyên đề; lập sổ phủ | [RECONNAISSANCE.md](RECONNAISSANCE.md) |
| 2. Săn lỗi | Giao từng ô trong sổ phủ cho người săn riêng; gom kết quả; soát chỗ sót | [HUNTING.md](HUNTING.md), [ATTACK-CLASSES.md](ATTACK-CLASSES.md), file chuyên đề |
| 3. Kiểm chứng | Mỗi nghi vấn giao cho một người kiểm **khác** người tìm ra | [VALIDATION-AND-REPORTING.md](VALIDATION-AND-REPORTING.md) |
| 4. Ghi kết quả | Ghi `findings.json`, chạy hai file kiểm, rồi một lượt kiểm lại cuối bằng tác tử mới | như trên |
| 5. Báo cáo | Viết `report.md` và `to-check.md` từ đúng dữ liệu trong `findings.json` | như trên |

Lần chạy chỉ được kết thúc ở một trong hai cách: (a) đủ file báo cáo và cả hai file kiểm đều báo
`OK`; hoặc (b) ghi `"status": "incomplete"` trong `run.json` kèm lý do, và báo cáo nói rõ phần còn
thiếu. Không bỏ dở giữa một bước.

## Thư mục của một lần chạy

- Đặt **ngoài** repo đang kiểm. Trong NAOTA mặc định là `exports/security-audit/<repo>/run-<N>` của
  brain (`<N>` là số kế tiếp chưa dùng), trừ khi người dùng chỉ chỗ khác. Chỉ đặt trong repo khi
  người dùng chọn và cả thư mục đã bị git bỏ qua.
- Tác tử điều phối là người **duy nhất** ghi các file chung: `run.json`, `map.md`,
  `coverage-ledger.json`, `findings.json`, `report.md`, `to-check.md`.
- Mỗi tác tử săn hay kiểm có thư mục riêng `agents/<id>/` gồm `scratch/` (nó được ghi) và
  `artifacts/` (chỉ tác tử điều phối chép vào sau khi hộp cát đã tắt). `<id>` viết thường, khớp
  `^[a-z0-9][a-z0-9_-]{0,63}$`, không trùng tên thiết bị của Windows (`con`, `nul`, `com1`...).
- Không dùng `/tmp` hay thư mục nhà làm chỗ ghi dự phòng.

`run.json` ghi trước khi giao việc: `repo`, `target` (đường dẫn tuyệt đối), `commit`, `dirty`,
`profile`, `scope`, `budget` (hoặc `null`), `topics` đã chọn, đường dẫn các lần chạy trước,
`status` (`in_progress`, `done` hoặc `incomplete`) và `reason` khi chưa xong.

### Chép bằng chứng ra khỏi hộp cát

Chỉ tác tử điều phối làm, sau khi mọi tiến trình trong hộp cát đã dừng. Trước khi chạy, nó ghi
sẵn danh sách file được phép lấy và giới hạn dung lượng từng file, tổng dung lượng. Rồi với từng
file trong danh sách:

1. Đường dẫn phải tương đối, không rỗng, không có bước `.` hay `..`.
2. Đi từng thư mục từ gốc `scratch/` bằng thao tác không đi theo liên kết; gặp liên kết là bỏ.
   Giữ tay cầm (file descriptor) của thư mục đã mở và mở bước kế tiếp **từ tay cầm đó**, không ghép
   lại đường dẫn đầy đủ.
3. Mở file một lần, không đi theo liên kết, rồi kiểm **trên chính tay cầm vừa mở**: file thường, đúng
   một liên kết cứng, không quá giới hạn. Kiểm tên rồi mở lại theo đường dẫn là để hở một khoảng
   cho kẻ khác tráo file giữa hai bước. Đọc xong kiểm lại kích thước, khác đi là bỏ.
4. Tạo file đích mới trong `artifacts/` (không ghi đè, không đi theo liên kết) rồi chép đúng số byte
   đã đọc từ tay cầm đã kiểm, không mở file nguồn lần thứ hai.
5. Không chép cả thư mục, không giải nén vào `artifacts/`, không lấy file thiết bị, ống, socket.
6. Không làm được một bước nào thì bỏ file đó. Nếu file đó là bằng chứng quyết định, ghi lỗi
   `unproven` và nói rõ vì sao không lấy được.

Lệnh tái hiện chỉ ghi: lệnh, dữ liệu vào, giới hạn hộp cát, tên và giá trị giả của các biến môi
trường cần. Chạy từ môi trường rỗng ngay từ đầu, không chạy xong rồi mới che.

## Mức chạy, phạm vi, ngân sách

Chọn theo lời người dùng, hoặc đề xuất theo cỡ repo và mức rủi ro. Mặc định là `standard`.

- `quick`: lượt nhanh cho repo nhỏ hay kiểm lại. Ô trong sổ phủ gộp thô (mỗi mặt tiếp xúc × hàng
  rào × họ tấn công, phần khu vực ghi `all`). Một đợt săn, một lượt soát cuối, mỗi nghi vấn một
  người kiểm. Chỗ soát ra thêm ghi `deferred`. Luôn tự nhận là **kiểm một phần**.
- `standard`: làm đúng như mô tả.
- `deep`: cho repo lớn hay rủi ro cao. Chia ô theo từng khu vực và từng giai đoạn vòng đời, soát đến
  khi không còn chỗ sót, kiểm chứng và kiểm lại cuối do hai tác tử mới khác nhau làm.

Kiểm một phần (vài thư mục, một chuyên đề, hay phần khác nhau giữa hai commit): chỉ lập ô cho
phần trong phạm vi, phần còn lại ghi `out_of_scope`, không bao giờ ghi `covered`.

Mức chạy chỉ đổi **độ rộng**, không hạ chuẩn bằng chứng. Bước kiểm chứng độc lập, luật hộp cát và
hai file kiểm luôn giữ.

**Ngân sách** tính bằng số lần gọi tác tử. Một ô trong sổ phủ tốn khoảng một người săn; một nghi vấn
tốn một hay hai người kiểm. Trước mỗi đợt săn, giữ sẵn phần cho lượt soát sau đợt, lượt soát cuối
và việc kiểm chứng (không chắc thì giữ 30% phần còn lại). Không đủ tiền cho khảo sát cộng phần giữ
lại thì không chạy gì, hỏi người dùng tăng ngân sách hay thu hẹp phạm vi. Hết ngân sách giữa chừng
thì dừng săn, kiểm các nghi vấn theo thứ tự id tới đâu hay tới đó, ghi `incomplete` kèm lý do.
Nghi vấn chưa kiểm **không** được đưa vào `findings.json` và không được đổi thành `unproven`.
Không bao giờ âm thầm vượt ngân sách người dùng đặt.

## Chuyên đề

File chung luôn đọc ở bước 2: [ATTACK-CLASSES.md](ATTACK-CLASSES.md). Bước 1 chọn thêm file chuyên đề
theo thứ repo thật sự có:

| Repo có | Đọc |
| --- | --- |
| HTTP, cookie, đăng nhập, OAuth, OIDC, SAML, khoá API | [WEB-PROTOCOL-AND-AUTH.md](WEB-PROTOCOL-AND-AUTH.md) |
| Giao diện chạy trong trình duyệt, service worker, postMessage | [CLIENT-SIDE.md](CLIENT-SIDE.md) |
| Nhiều khách dùng chung, xuất nhập, sao lưu, xoá dữ liệu | [DATA-ISOLATION-AND-LIFECYCLE.md](DATA-ISOLATION-AND-LIFECYCLE.md) |
| gRPC, WebSocket, hàng đợi, giao thức tự viết | [PROTOCOLS-RPC-AND-MESSAGING.md](PROTOCOLS-RPC-AND-MESSAGING.md) |
| Mô hình AI, tác tử, công cụ, MCP, RAG | [AI-AND-LLM.md](AI-AND-LLM.md) |
| Cấu hình mây, container, Kubernetes, IAM | [CLOUD-AND-DEPLOYMENT.md](CLOUD-AND-DEPLOYMENT.md) |
| CI, phụ thuộc, đóng gói, cập nhật tự động | [SUPPLY-CHAIN-AND-RELEASE.md](SUPPLY-CHAIN-AND-RELEASE.md) |
| Ứng dụng máy tính, điện thoại, giao tiếp giữa tiến trình cục bộ | [DESKTOP-MOBILE-AND-LOCAL-IPC.md](DESKTOP-MOBILE-AND-LOCAL-IPC.md) |
| C, C++, Rust `unsafe`, FFI, nhân hệ điều hành, đọc file nhị phân | [MEMORY-SAFETY-AND-BINARY.md](MEMORY-SAFETY-AND-BINARY.md) |
| Đầu vào lớn, regex, nén, hàng đợi, giới hạn tốc độ | [RESOURCE-EXHAUSTION-AND-AVAILABILITY.md](RESOURCE-EXHAUSTION-AND-AVAILABILITY.md) |

## Chạy trong NAOTA

- Claude Code, Codex, Grok Build có công cụ Task để chạy nhiều tác tử song song: mỗi người săn,
  mỗi người kiểm là một tác tử con riêng.
- Engine dạng API không có Task: chạy lần lượt từng vai. Người kiểm vẫn phải là **lượt mới**, không
  mang ghi chú hay kết luận của người săn.
- Hai file kiểm cần Node (ảnh Docker của NAOTA đã có sẵn):
  `node <skill>/validate-findings.cjs <run>/findings.json` và
  `node <skill>/validate-coverage-ledger.cjs <run>/coverage-ledger.json --findings <run>/findings.json`.

## Lỗi hay mắc

1. Đưa một dòng trong danh sách kiểm (checklist) ra làm lỗ hổng.
2. Khuyên "phòng thủ nhiều lớp" khi không ai vượt được rào nào.
3. Thử trên hệ thống thật vì ngại dựng bản cục bộ.
4. Đoán cấu hình proxy, mây, trình duyệt mà mã không cho thấy.
5. Coi việc người dùng tự làm với dữ liệu của mình là vượt rào.
6. Nói tác hại lớn hơn cái đã thấy.
7. Người săn trả kết quả bằng văn xuôi, không gom hay kiểm lại được.
8. Báo lại lỗi cũ đã xác nhận mà mã không đổi, hoặc dùng lỗi cũ làm mẫu khiến người săn chỉ nhìn
   một hướng.
9. Gán mức nặng nhẹ cho lỗi `unproven`.
10. Viết báo cáo trước khi kiểm chứng, hoặc để chữ trong báo cáo lệch với `findings.json`.

Nguồn tham khảo: skill security-audit của Cloudflare (MIT License, Copyright (c) 2025-2026 Cloudflare, Inc.).
