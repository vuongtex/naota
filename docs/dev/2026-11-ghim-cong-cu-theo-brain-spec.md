# Mỗi brain tự ghim những công cụ nó hay dùng

Spec ngày 10/11/2026. Đây là bước tiếp theo của `2026-11-vong-cai-tien-naota-core-spec.md`, mục 6.3. Chủ repo đã
chốt: "Nên làm ngay: ghim sẵn công cụ hay dùng theo từng brain".

## 1. Chuyện cần giải quyết

Brain nối nhiều nguồn thì hub giấu bớt công cụ cho mỗi request nhẹ hơn. Các công cụ bị giấu chỉ gọi được qua hai
công cụ `naota_search_tools` và `naota_run_tool`. Đổi lại, một công cụ dùng hằng ngày lần nào cũng tốn thêm MỘT
VÒNG gọi model: tìm trước, gọi sau. Mỗi vòng là đọc lại cả ngữ cảnh, nên rất đắt. Loop chịu thiệt nhất: vòng lặp nào
cũng là phiên mới, nên lần nào cũng phải tìm lại từ đầu.

## 2. Cách làm

Có ba phần:

1. **Bộ đếm.** Mỗi brain đếm xem công cụ nào trong nhóm bị giấu được gọi, và bao nhiêu lần phải tìm trước khi gọi.
   Mã: `tool_pins.note_run`, `note_search`. Chỗ móc vào: `mcp_hub._lazy_tools_and_route`.
2. **Danh sách ghim.** Vài công cụ brain gọi nhiều nhất được hiện thẳng, đứng cạnh nhóm công cụ lõi. Mã:
   `tool_pins.pick`, `tick`, và `mcp_hub._apply_lazy`.
3. **Núm chỉnh.** `tools.pin_limit` quy định mỗi brain ghim được tối đa mấy công cụ: từ 0 đến 8, mặc định 4, đặt 0 là
   tắt. Núm được đăng ký ở `main.py`, thuộc `core_loop`.

### Chọn công cụ nào để ghim

Mã thuần, nằm ở `tool_pins.pick`:

- Muốn được ghim, công cụ phải có đủ lượt gọi gần đây (từ 5 trở lên, có tính trọng số) VÀ chiếm từ 3% lượt gọi của
  brain trở lên.
- Ngày nào không được gọi thì các lượt gọi cũ nhẹ đi 10%. Khoảng một tuần là còn một nửa. Thói quen cũ cứ thế phai
  dần.
- Công cụ đã ghim thì giữ chỗ cho tới khi tụt xuống dưới NỬA ngưỡng vào. Nhờ vậy danh sách không nhảy qua nhảy lại.
- Hết chỗ thì công cụ mới chỉ chiếm được chỗ khi nó được gọi nhiều gấp đôi công cụ ghim yếu nhất. Chưa đủ thì nó
  "chờ chỗ".
- Mỗi brain chỉ đổi danh sách tối đa một lần một ngày. Thứ tự cũ giữ nguyên, công cụ mới đứng cuối. Lý do: danh sách
  công cụ nằm ở đầu prompt, đổi một lần là nhà cung cấp phải đọc lại phần đã lưu đệm.

### Núm tự chỉnh thế nào

Luật nằm ở `tool_pins.limit_rule`, chạy trong vòng của Naota Core, mỗi ngày đổi nhiều nhất một bước:

- Có brain nào đang có công cụ "chờ chỗ" thì thêm một chỗ, không quá 8.
- Núm đang cao hơn mặc định mà không brain nào dùng hết chỗ thì bớt một chỗ.
- Núm bằng 0 là chủ đã tắt. Luật không tự bật lại.

### Hai giới hạn cứng

Không luật nào được nới hai giới hạn này. Chúng được kiểm ở MỌI request, không chỉ lúc chọn:

- một công cụ (tên, mô tả, schema) không quá 2.000 ký tự;
- tổng các công cụ ghim của một brain không quá 5.000 ký tự, khoảng 1.400 token.

Như vậy model có hạn mức chặt nhất vẫn chứa vừa.

## 3. An toàn

- Công cụ ghim vẫn đi qua đúng lớp quyền, audit và hook như trước. Route của nó chỉ được bọc thêm bộ đếm.
- Nếu mức quyền hiện tại không cho dùng công cụ đó thì nó không hiện. Ví dụ loop chỉ được đọc thì công cụ ghi không
  hiện.
- Công cụ ghim vẫn có trong nhóm tìm được. Cách cũ (tìm rồi gọi) vẫn chạy.
- Chat của chủ và việc nền của một brain dùng chung một danh sách. Chatbot trả lời khách của brain đó có danh sách
  riêng, để những thứ khách hay hỏi không chiếm chỗ ghim của chủ.
- Brain ít công cụ, nhóm công cụ không bị giấu, thì không có gì thay đổi. Mọi công cụ vốn đã hiện thẳng.

## 4. Người dùng thấy gì

Không thêm màn hình hay ô cài đặt nào.

- **Chuông thông báo.** Khi brain có công cụ mới được ghim, chuông hiện một thông báo mức thấp: tên brain, tên công cụ
  và câu để tắt.
- **Hỏi Naota.** Câu "Đang ghim công cụ nào" chạy `naota_tune op=status`, mục `pinned_tools`, cho biết danh sách ghim,
  số lượt gọi thẳng, số lượt còn phải tìm trước. Câu "Đừng ghim công cụ nữa" chạy
  `naota_tune op=set knob=tools.pin_limit value=0`.
- Giá trị do chủ tự đặt thì luật không đụng tới trong 30 ngày. Đây là luật mới của vòng cải tiến, áp cho mọi núm.

## 5. Tốn bao nhiêu

- Mỗi lượt gọi công cụ chỉ thêm một phép cộng trong bộ nhớ. Không ghi đĩa trong lượt gọi.
- `tool_pins.tick` chạy ở luồng phụ, 10 phút một lần, cùng nhịp với vòng của Naota Core. Nó chỉ ghi một file JSON nhỏ
  (`STATE_DIR/tool-pins.json`) khi có gì thay đổi. Mỗi brain theo dõi tối đa 120 công cụ.
- Lượt chat đọc danh sách ghim bằng cách tra một dict trong bộ nhớ. Danh sách ghim là một phần khoá cache của hub,
  nên đổi ghim không cần xoá cache hay đóng kết nối MCP.
- Không có chỗ nào gọi model.

## 6. Còn thiếu và chưa kiểm

- Con số "vòng tìm đã bớt" được suy ra từ số lượt gọi thẳng. Một lần tìm có thể dùng cho nhiều lượt gọi trong cùng
  một lượt chat, nên số thật chỉ bằng hoặc thấp hơn. Chưa đo token trước và sau trên máy thật.
- Chưa có chuyện tự quay lại cách cũ dựa trên số đo (mục 6.2 của spec vòng cải tiến).
- Hub không biết engine nào đang hỏi, nên giới hạn ký tự là một mức chung cho mọi engine.
- Bộ đếm của plugin `tool-audit` (mặc định tắt, không tách theo brain) không được dùng làm điểm xuất phát. Sau khi cập
  nhật, bộ đếm mới bắt đầu từ 0. Công cụ dùng thường xuyên sẽ được ghim sau vài lượt gọi.
