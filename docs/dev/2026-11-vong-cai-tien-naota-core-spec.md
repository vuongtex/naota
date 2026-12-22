# Vòng cải tiến của Naota Core: một vòng, nhiều núm

Bản spec này có từ ngày 10/11/2026 và nối tiếp `2026-11-so-diem-viec-nen-spec.md`. Nó bắt đầu từ lời chủ repo: "đề xuất cải tiến cùng Naota Core để có khả năng tự động scale và không ảnh hưởng đến performance, trở thành cả một hệ thống tự cải tiến theo thời gian và cách dùng của người sử dụng".

Ý chính rất gọn. Không phần nào của Naota được tự xây bộ máy chỉnh riêng cho mình. Phần nào cần tự cải tiến thì **đăng ký một núm chỉnh** với Naota Core. Sau đó Naota Core cho mọi núm chạy chung một vòng.

Phần đã xong nằm ở mục 1 đến 5. Phần còn treo nằm ở mục 6.

## 1. Các núm và vòng tự chỉnh (`server/core_loop.py`)

Khi đăng ký, một núm nêu rõ mã, tên, khoảng giá trị cho phép, giá trị mặc định, cách đọc và cách ghi giá trị. Núm có thể kèm một **luật**, nếu muốn. Luật là mã thuần: nó xem những con số mà phần đó đã tự ghi sẵn, rồi trả về giá trị nên dùng cùng lý do.

Mọi việc còn lại do vòng lo, và vòng đối xử với núm nào cũng như nhau:

| Luật của vòng | Vì sao |
|---|---|
| Mỗi lần, luật chỉ đẩy núm đi đúng MỘT bước, và núm luôn nằm trong khoảng cho phép | Vài con số lẻ không đủ để gây ra một cú nhảy lớn |
| Trong một ngày, luật dời một núm tối đa một lần | Lần dời sau không đuổi theo lần dời trước |
| Khi chủ đang tự giữ núm (`frozen`), luật không chạm vào | Chủ chọn tay thì chủ thắng |
| Lần dời nào cũng được ghi lại: ai dời, lý do, giá trị cũ và mới; chủ được báo đúng một lần | Lúc nào cũng giải thích được |
| Chủ hoàn lại một lần dời bằng mã số của nó; từ lúc đó luật bỏ qua núm này 14 ngày | Điều chủ vừa gạt đi không bị làm lại ngay |
| Chủ nói một giá trị trong chat (`naota_tune op=set`) thì luật bỏ qua núm đó 30 ngày, kể cả khi máy khởi động lại giữa chừng | Lời chủ đã nói phải giữ được |
| Luật này hỏng thì các luật kia vẫn chạy | Một phần lỗi không kéo cả vòng chết theo |

Có ba loại tác nhân, xếp từ rẻ đến đắt:

- `rule`: đoạn mã đọc các bộ đếm, chạy trong `core_loop.tick` ở luồng phụ, cứ 10 phút một lần. Không dùng tới model.
- `core`: Naota Core tự suy xét rồi đề nghị, trong hạn mức mỗi ngày của nó. **Chưa làm** (xem mục 6).
- `owner`: điều chủ nói trong chat (`naota_tune op=set`). Tác nhân này luôn thắng và được nhảy qua nhiều bước một lúc.

Họ núm đầu tiên chính là sổ điểm việc nền. Mỗi việc nền là một núm, và luật riêng của nó là `job_scorecard.step`. Sổ điểm vẫn giữ bảng của riêng nó, vì nó dời sau mỗi lần chạy chứ không theo nhịp của vòng. Dù vậy, `status` và `undo` của vòng đọc và hoàn lại được cả hai nguồn, nên chủ chỉ phải xem một danh sách. Cách phân biệt: mã thay đổi chỉ gồm số là của sổ điểm, còn mã kiểu `k12` là của núm.

## 2. `learn.min_turns`: núm đầu tiên không chọn model

Núm này quy định hàng chờ phải gom đủ bao nhiêu lượt đáng học thì mới mở một mẻ tự học tự động. Giá trị nằm từ 1 đến 4, mặc định là 1.

- Bằng chứng: sau mỗi mẻ tự động, Naota ghi 1 nếu mẻ đó học được ít nhất một điều, ghi 0 nếu không được gì. Danh sách chỉ giữ 12 mẻ mới nhất, nằm ở `_state.yield` trong `learn_config.json`. Mẻ do chủ bấm tay thì không được ghi vào.
- Luật (`learn.LearnFeature.min_turns_rule`): khi chưa đủ 6 mẻ, luật im lặng. Nếu ít nhất ba phần tư số mẻ là rỗng, núm tăng một. Nếu ít nhất ba phần tư số mẻ có ích và núm đang ở trên mức mặc định, núm giảm một. Mỗi lần núm dời, danh sách bằng chứng bị xoá trắng để đếm lại từ đầu.
- Không lượt nào bị bỏ: lượt chưa đủ ngưỡng thì vẫn nằm chờ, rồi được học chung với những lượt đến sau. Khi chủ nói "ghi nhớ giúp", hoặc khi đã chờ tới mốc tối đa 2 giờ, núm này không có tác dụng.

Hiệu quả ngoài đời: ai hay hỏi nhanh một hai câu về số liệu thì mẻ học thường rỗng, nên Naota tự bớt mở mẻ cho kiểu trò chuyện đó. Ai hay trao đổi dài thì núm cứ đứng ở mức 1.

## 3. Thêm một tín hiệu: chủ xoá ghi nhớ

Khi xoá một ghi nhớ, `memory_control.forget_memory` gọi người nghe (`on_forget`) và gửi kèm cờ `learned`. Cờ này cho biết ghi nhớ đó do vòng tự học tạo ra (`origin: naota-learned`), hay do chủ hoặc một lượt chat tạo ra.

Chủ xoá một ghi nhớ Naota tự học thì sổ điểm ghi cho việc `learn` một lần "hỏng do model". Nhờ vậy mẻ học sau sẽ chạy model cao hơn một bậc. Còn ghi nhớ bị xoá mà do chủ tự viết thì việc đó không nói lên điều gì về người học.

## 4. Bài học về cách học do Naota Core giữ

- Chỗ lưu là kho bài học có phạm vi đã có từ trước (`agent_lessons`). Đó là bài học của Naota Core trong brain đó, phạm vi `*`, mang nhãn `learning` để tách khỏi các bài học về cách nói chuyện.
- Chủ dặn bằng lời qua `naota_tune op=teach {text}`, ví dụ: "đừng ghi doanh thu từng ngày thành ghi nhớ".
- Mẻ tự học nào cũng đọc những bài học này TRƯỚC TIÊN, rồi mới tới phần hướng dẫn có sẵn (`LearnDeps.learning_lessons`).
- Muốn xem hay thu hồi thì làm giống bài học của bất kỳ trợ lý nào: `naota_memory op=lessons|lesson_revoke agent=naota-core`. Danh sách trợ lý của tool đó nay có thêm Naota Core.
- Khối vai trò của Naota Core (`system/agents/naota-core.md`) có thêm một dòng, nói rằng việc nền và tự học đi qua `naota_tune`. Dòng này chỉ có mặt khi chat với Naota Core. Prompt của lượt chat thường không chứa nó.

## 5. Tốc độ và tài nguyên

- Vòng chỉ gồm mã, nên không thêm một lượt gọi model nào.
- `tick` chạy ở luồng phụ, mỗi 10 phút một lần. Luật chỉ đọc những bộ đếm đã có, không lục lại lịch sử.
- Mỗi lần dời tốn đúng một dòng SQLite, ghi chung tệp với sổ điểm.
- Bài học về cách học được đọc một lần cho mỗi mẻ học, cũng ở luồng phụ.
- Lượt chat hoàn toàn không đi qua vòng này.

## 6. Phần còn để lại

1. **Tác nhân `core`: Naota Core suy xét bằng model mạnh.** Phần này sẽ gắn vào nhịp có sẵn của Naota Core, dưới dạng một loại lý do mới (`agent_pulse_host.register_reason_handler`). Nó dùng chung hạn mức 6 lượt mỗi ngày và đứng ở mức ưu tiên thấp nhất. Nó đọc một bản báo cáo gọn lấy từ sổ điểm, các núm và nhật ký học. Nó được phép đề nghị vài thay đổi, nhưng chỉ với các núm đã đăng ký, và được viết bài học về cách học bằng lời. Đề nghị nào cũng phải dẫn bằng chứng. Chỉ khi mục 1 đến 4 đã gom được vài ngày dữ liệu thật thì một lượt gọi model mới đáng tiền.
2. **Tự hoàn tác theo số đo.** Vòng tự soát của chatbot biết hoàn tác cả lần soát khi tỉ lệ sai xấu đi. Các núm ở đây chưa có một số đo chung như thế. Hiện tại chúng chỉ dựa vào bước dời nhỏ, nhịp một ngày và việc chủ tự hoàn lại.
3. **Thêm núm:** mức suy nghĩ cho từng việc nền, những ghi nhớ luôn được nạp, và bật lại việc học skill khi thấy một quy trình lặp lại. Riêng núm "công cụ ghim sẵn theo brain" thì ĐÃ LÀM ở bước sau, xem `2026-11-ghim-cong-cu-theo-brain-spec.md`.
4. **Thêm tín hiệu:** cảm xúc chủ thả vào kết quả việc nền, tin nhắn chủ gửi ngay sau một kết quả, và câu gợi ý tiếp theo có được chủ dùng hay không.
5. **Gom hai vòng đang có về chung vòng này:** mức thông báo (`notify_policy`) và ngưỡng lên tiếng của chatbot (`chatbot_reply_policy_review`).

## 7. Phần chưa thử trên máy thật

- Khi chủ dặn một điều về cách học, model chat có thật sự gọi `naota_tune op=teach` hay không.
- Ngoài thực tế, tỉ lệ mẻ học rỗng là bao nhiêu, nghĩa là núm `learn.min_turns` có bao giờ dời không.
