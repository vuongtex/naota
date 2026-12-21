# Sổ điểm cho việc nền: việc nào cũng tự tìm model vừa sức nó

Spec ngày 10/11/2026, viết tiếp `2026-11-naota-nhe-token-spec.md`. Chủ repo chốt hướng đi bằng ba câu:

- "Naota là hệ thống tự học, tự cải tiến cả cách nó tự học nữa."
- "Nó phải tự điều chỉnh các model nền cho được việc hoặc tiết kiệm token theo ý định của người dùng, chứ không thể
  cố định theo khung anh nghĩ được."
- "Nhớ tối ưu performance, và tối giản nhất cho người dùng, không cần phải cài đặt nhiều."

Từ đó, không còn ai gán model cho việc nền, mã cũng không. Mã chỉ trao cho Naota ba thứ: ý định của chủ, một cái
thang model, và một cuốn sổ điểm.

Mục 1 tới 6 đã làm xong trong cùng PR. Mục 7 là việc còn lại, xếp theo mức đáng làm.

## 1. Ba thứ mã trao cho Naota

**Ý định.** Chủ nói trong chat mình muốn gì. Có ba mức: `save` (tiết kiệm), `balanced` (để Naota tự cân, là mức mặc
định), `sure` (chắc ăn). Ý định áp cho mọi việc nền, hoặc cho riêng một việc. Mã: `job_scorecard.intent`,
`set_intent`, và tool `naota_tune`.

**Thang.** Là các model chat của nhà cung cấp, xếp từ nhẹ nhất lên tới model của MAIN. Model chính đọc danh sách model
của chính nhà cung cấp đó rồi xếp một lần. Chỉ khi danh sách đổi mới xếp lại. Trong mã không có bảng tên model nào.
Mã: `auto_background.build_prompt`, `parse` (khoá `ladder`).

**Sổ điểm.** Mỗi lần một việc chạy để lại một dòng: dùng model nào, được việc hay không, tốn bao nhiêu. Dựa vào đó
việc tự leo lên hay tự xuống bậc. Mã: `server/job_scorecard.py`, dữ liệu ở `STATE_DIR/scorecard.sqlite3`.

Mỗi nhắc hẹn, mỗi loop, mỗi loại việc Kanban (tính theo `route`) và việc tự học đều có **bậc riêng**. Bậc của việc
này không kéo theo việc khác.

## 2. Khi nào đổi bậc

Luật nằm ở `job_scorecard.step`. Đây là mã thuần, không gọi model.

- **Hỏng vì model** (trả về rỗng, sai khuôn, không qua bước tự kiểm, nhà cung cấp từ chối đúng model đó): lần chạy
  KẾ TIẾP leo lên một bậc. Cao nhất là model của MAIN.
- **Hỏng không vì model** (hết hạn mức, mất đăng nhập, đứt kết nối, đang chờ chủ trả lời): giữ nguyên bậc.
- **Chạy tốt đủ số lần liên tiếp**: lần kế tiếp thử xuống một bậc. Mức `balanced` cần 6 lần, `save` cần 3 lần,
  `sure` thì không bao giờ thử xuống.
- **Lần thử xuống chạy tốt**: ở lại bậc thấp.
- **Lần thử xuống hỏng vì model**: quay lên. Bậc thấp đó thành "sàn" trong 30 ngày, để không thử lại ngay.
- **Không kết luận được** (chủ bấm dừng, việc chưa kịp chạy): không ghi gì.

Thêm hai luật chắn:

- Có những việc chỉ có một tín hiệu là "không lỗi": nhắc hẹn, bước của workflow, việc phụ. Những việc này **không tự
  xuống bậc**, trừ khi chủ đã nói `save`. Hạ bậc chỉ dựa vào một tín hiệu yếu là làm giảm chất lượng mà không ai hay.
- Sổ điểm **không bao giờ cho chạy lại** một việc. Việc đã gửi tin hay tạo đơn thì không làm lần hai. Bậc mới chỉ có
  hiệu lực từ lần chạy sau.

Việc chưa có lịch sử bắt đầu ở đâu:

- việc Naota tự làm bắt đầu ở bậc thấp nhất;
- việc chủ giao bắt đầu ở bậc mà model chính đã đánh dấu là "điểm giữa" lúc xếp thang;
- `save` đẩy việc chủ giao xuống một bậc, `sure` đẩy mọi việc lên một bậc.

## 3. Mỗi loại việc biết "được việc" bằng cách nào

- **Tự học**, khoá `learn`. Được việc khi mẻ học trả về đúng khuôn JSON. Hỏng vì model khi câu trả lời không đọc
  được thành JSON. Tín hiệu mạnh.
- **Loop**, khoá `loop:<slug>@<brain>`. Được việc khi bước tự kiểm của loop báo đạt, hỏng khi bước đó báo chưa đạt.
  Tín hiệu mạnh.
- **Kanban**, khoá `kanban:<route>`. Được việc khi bước nghiệm thu (`ai` hoặc `heuristic`) báo đạt, hỏng khi nghiệm
  thu báo chưa đạt. Tín hiệu mạnh.
- **Nhắc hẹn có việc làm**, khoá `reminder:<id>`. Được việc khi có nội dung trả về, hỏng khi chạy xong mà không trả
  gì. Tín hiệu yếu.
- **Mọi việc**: chủ khen hay chê qua `naota_tune op=feedback`. Tín hiệu này đúng bằng lời chủ.

Nơi ghi điểm: `learn.LearnFeature.run_once`, `self_improve` (bao quanh `_run_cycle_inner`), `tasks._run_worker`,
`reminders._fire`. Bước nghiệm thu Kanban dùng một engine riêng và chạy NGOÀI khối của việc. Như vậy model yếu vừa
làm việc không tự chấm cho chính nó.

**Biết model nào thật sự trả lời.** Việc nền đi qua một chuỗi dự phòng (`aux_engine._FallbackChain`). Giờ chuỗi báo
cho sổ điểm mắt nào đã trả lời, mắt nào hỏng và vì sao. Ví dụ model Naota chọn bị nhà cung cấp từ chối và model của
MAIN làm thay: việc vẫn xong, nhưng bậc đó bị ghi một lần hỏng. Nếu model kia chỉ hết hạn mức thì không ghi.

## 4. Người dùng thấy gì

Không thêm màn hình nào, không thêm ô cài đặt nào.

- **Nói chuyện với Naota.** Ví dụ: "Tiết kiệm token giúp anh", "việc gửi báo cáo phải thật chắc", "báo cáo sáng nay
  sai rồi", "việc nền đang chạy model gì". Model chat gọi tool `naota_tune`, thuộc plugin hệ thống `naota-tune`, chỉ
  phiên của chủ mới thấy. Tool có các lệnh `status`, `intent {level, job?}`, `feedback {job, good}`, `undo {id}`. Tên
  việc lấy theo lời chủ. Có nhiều việc cùng khớp thì Naota hỏi lại.
- **Chuông thông báo.** Mỗi khi một việc đổi model, chuông có một thông báo mức thấp: việc nào, đổi từ model nào sang
  model nào, vì sao, và câu để quay lại như cũ.
- **Trang Models.** Vẫn chỉ một khối "Model việc nền", ghi "Tự động". Nếu chọn tay một model ở đó thì cả cơ chế này
  tắt, việc nền chạy đúng model đã chọn.

## 5. Tốn bao nhiêu

- Không thêm lượt gọi model nào trước, trong hay sau một việc. Luật đổi bậc là mã thuần.
- Lượt chat không đi qua sổ điểm.
- Đọc bậc của một việc là tra một dict trong bộ nhớ. SQLite chỉ mở khi cần, và chỉ mở một lần.
- Mỗi lần chạy xong ghi đúng một lần vào SQLite (chế độ WAL). Nếu đang ở event loop thì việc ghi được đẩy sang luồng
  phụ.
- Mỗi việc giữ nhiều nhất 200 dòng lịch sử.
- Thang chỉ xếp lại khi danh sách model của nhà cung cấp đổi. Mỗi ngày so chữ ký một lần, không tốn token.

## 6. Dựa trên những gì đã có

- **Chuỗi dự phòng của việc nền** (`aux_engine._FallbackChain`). Chỉ ở đây mới biết mắt nào trả lời, nên móc vào đây.
- **Cách chuỗi phân loại lỗi** (`aux_engine.cooldown_for`). Nó tách "hết hạn mức, mất quyền, sập" ra khỏi lỗi của
  chính model.
- **Bước tự kiểm của loop và bước nghiệm thu của Kanban.** Đã có sẵn, nay dùng làm tín hiệu cho sổ điểm.
- **Khuôn plugin hệ thống chỉ dành cho chủ** (`naota-memory`, `OWNER_ONLY_TOOLS`). Dùng cho `naota_tune`.
- **Kênh báo của Naota Core** (`_notify_owner`, nhóm `cost`, mức `info`).

## 7. Việc còn lại, xếp theo mức đáng làm

Cập nhật: mục 2 bên dưới và phần luật bằng mã của mục 1 đã làm ở bước sau, xem
`2026-11-vong-cai-tien-naota-core-spec.md`. Phần Naota Core dùng model mạnh để suy xét thì vẫn chưa làm.

1. **Model mạnh tự soát lại CÁCH HỌC.** Làm theo khuôn của `chatbot_reply_policy_review.py`. Gom báo cáo từ sổ điểm và
   nhật ký học, đưa cho model chính. Model được đề nghị vài thay đổi, chỉ trong một danh sách núm cố định (thời gian
   chờ yên, học loại gì, ngưỡng thử xuống bậc). Mỗi thay đổi phải kèm bằng chứng, và tự quay lại nếu số đo xấu đi.
   Đây mới là "tự cải tiến cả cách tự học" theo nghĩa đầy đủ. Phần đã làm mới chỉnh MODEL, chưa chỉnh nhịp và nội
   dung học.
2. **Bài học về cách học.** Cho mẻ học đọc và ghi thêm vào kho bài học có phạm vi (`agent_lessons.py`). Ví dụ chủ xoá
   một ghi nhớ sai (`naota_memory op=forget`) thì việc đó thành một bài học, và tính là một lần "hỏng vì model" của
   việc `learn`.
3. **Thêm tín hiệu.** Cảm xúc chủ thả vào kết quả việc nền (`feedback_projector.py`). Tin nhắn kế tiếp của chủ sau một
   kết quả (như cách `auto_learning.py` đang làm). Gợi ý câu tiếp theo có được dùng hay không.
4. **Tính đủ chi phí.** Hiện token chỉ được cộng khi việc chạy qua chuỗi dự phòng, hoặc khi đó là mẻ học. Engine đơn
   (không qua chuỗi) của Grok và Antigravity không báo token.
5. **Hiện bậc trên từng thẻ việc** ở trang Nhiệm vụ. Hiện giờ chỉ xem được qua chat.
6. **Việc phụ chỉ ra chữ** (gợi ý câu tiếp, phân loại sự cố) chưa có cách kết luận được việc hay không. Vì thế chúng
   đứng yên ở bậc khởi đầu.

## 8. Chưa kiểm trên máy thật

Máy viết mã không có `claude` hay `codex` đã đăng nhập. Cần xem trên một máy đang chạy thật:

- Model chính có xếp được một cái thang hợp lý từ danh sách model thật của từng gói không. Xem bằng
  `naota_tune op=status`.
- Câu lỗi thật của nhà cung cấp khi từ chối một model có được xếp đúng vào nhóm "vì model" không
  (`aux_engine._score_link`).
- Khi chủ nói "tiết kiệm token", model chat có tìm thấy `naota_tune` không. Tool này nằm sau `naota_search_tools`.

Đường lui nào cũng giữ cách chạy cũ. Không có thang, không chọn được, hay sổ điểm lỗi, thì việc nền chạy model khởi
đầu của bậc nó. Nếu model đó bị từ chối thì chạy model của MAIN.
