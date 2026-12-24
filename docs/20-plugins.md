# Plugins: thêm công cụ native cho mọi engine

***Tiếng Việt** · [English](en/20-plugins.md)*

Plugin giúp Naota có thêm **công cụ mới** mà bạn không phải sửa mã nguồn. Bạn thả một thư mục
Python vào đúng chỗ, Naota tự nạp nó. Từ lúc đó, engine nào cũng gọi được công cụ ấy: Claude Code,
ChatGPT/Codex, OpenRouter, OpenAI, Anthropic, Gemini.

Trang này chỉ bạn cách xem danh sách plugin trên dashboard, bật tắt từng cái, biết các plugin có sẵn
làm gì, và tự cài plugin của riêng mình. Phần rào an toàn ở dưới nên đọc kỹ trước khi cài.

## Plugin là gì

Mỗi plugin là **một thư mục** có 2 file:

- `plugin.yaml` khai báo plugin: tên, slug, mô tả, phiên bản, đang bật hay tắt, mức quyền thấp nhất
  cần có, danh sách tool và hook.
- `plugin.py` là mã Python. File này phải có hàm `register(ctx)`. Trong hàm đó, gọi
  `ctx.register_tool(...)` để thêm tool, gọi `ctx.register_hook(...)` để thêm hook, hoặc cả hai.

Plugin đem lại cho Naota hai loại thứ:

- **Tool** là công cụ mà engine gọi được. Ví dụ `naota_now` cho biết bây giờ là mấy giờ theo giờ Việt
  Nam, `naota_generate_image` tạo ảnh. Tool của plugin đi qua MCP Hub, nên **engine nào cũng dùng
  được**, không chỉ Claude Code.
- **Hook** là đoạn mã chạy **trước và sau mỗi lần gọi tool**. Bản hiện tại có hai sự kiện kiểu này:
  `pre_tool_call` chạy trước khi tool chạy, `post_tool_call` chạy sau khi tool xong. Nếu không plugin
  nào đăng ký hook thì Naota không bọc thêm gì, nên không tốn thêm chút nào. Còn một sự kiện thứ ba,
  `chatbot_turn_context`: nó chạy một lần trong mỗi lượt của bot chuyên trách và cho plugin thêm một
  dòng ngữ cảnh (xem [bên dưới](#hook-ngữ-cảnh-lượt-chatbot-chatbot_turn_context)).

Tool của plugin chịu **đúng 3 mức quyền** của Naota như mọi tool khác. Ví dụ một loop đang ở chế độ
chỉ đọc thì không tự gọi được tool ghi của plugin.

## Plugin, Skill và MCP khác nhau ra sao

Ba thứ này hay bị nhầm. Cách phân biệt: tự hỏi "mình đang thiếu cái gì?"

| Đang thiếu | Chọn | Nó là gì |
|---|---|---|
| Naota chưa biết **làm một loại việc theo cách của bạn** | **Skill** | Một file `SKILL.md` ghi hướng dẫn. Không chạy mã, chỉ dạy AI làm đúng các bước. Xem [Skills](06-skills.md). |
| Cần một **việc làm thật** bằng Python (tính toán, đổi dạng dữ liệu, gọi một API đơn giản, đọc ghi file theo luật riêng) mà chưa có nguồn nào làm sẵn | **Plugin** | Mã Python chạy thật, thêm tool hay hook cho mọi engine. |
| Cần **nguồn dữ liệu bên ngoài** đã có server sẵn (POS, quảng cáo, lịch, email, ghi chú...) | **Kết nối (MCP)** | Nối server có sẵn ở trang Kết nối, không phải viết mã. Xem [Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md). |

Tóm lại: skill là **kiến thức về cách làm**, plugin là **mã chạy thật**, MCP là **nguồn dữ liệu có
sẵn**. Việc bạn cần đã có MCP lo rồi thì đừng viết plugin.

## Tìm trang Plugins ở đâu

Mở dashboard (mặc định ở cổng 7777). Ở thanh bên trái, mở mục **Nâng cao** ở cuối nhóm **Hệ thống**, rồi bấm
**Plugin**. Đầu trang có tiêu đề **Plugin** và dòng phụ "Công cụ và hook trong Naota cho mọi model AI".

Dưới tiêu đề có ba khối giới thiệu:

1. Một dòng mô tả: "Plugin thêm **tool** (công cụ engine gọi được) và **hook** native cho Naota mà không sửa lõi - dùng được ở MỌI engine (Claude Code, Codex, API) qua hub, tôn trọng 3 mức quyền như tool khác."
2. Một khung cảnh báo màu cam, chỉ hiện khi máy này đang tắt plugin người dùng: "**⚠ Plugin do bạn cài đang bị tắt trên máy này.** Máy này đặt biến môi trường `NAOTA_ENABLE_USER_PLUGINS=false` nên plugin toàn cục/brain không chạy. Bỏ biến đó (hoặc đặt true) rồi khởi động lại Naota. Plugin có sẵn (bundled) vẫn chạy bình thường."
3. Một dòng chỉ đường màu xám: "Thả plugin TOÀN CỤC (dùng cho MỌI brain) vào `<đường dẫn thật trên máy bạn>` · mỗi plugin gồm `plugin.yaml` + `plugin.py`. Hoặc bảo Naota trong khung chat: "tạo plugin ..."."

Đường dẫn ở dòng thứ 3 là đường dẫn **thật** trên máy đang chạy Naota. Hãy chép nó từ màn hình, đừng
gõ tay theo tài liệu.

Phía dưới là các thẻ plugin, xếp theo nguồn: Có sẵn trước, rồi Toàn cục, rồi Bộ não này. Trong mỗi
nhóm, thẻ xếp theo tên. Chưa có plugin nào thì trang hiện dòng "Chưa có plugin nào. Thả một thư mục
plugin vào `<đường dẫn>` rồi tải lại."

## Cách đọc một thẻ plugin

Mỗi plugin có một thẻ. Đọc từ trên xuống như sau.

**Bên trái dòng đầu:** biểu tượng 🧩, tên hiển thị của plugin, rồi **slug** in nhỏ và mờ (cũng là tên
thư mục), rồi một nhãn cho biết plugin đến từ đâu:

| Nhãn | Ý nghĩa | Đặt ở đâu |
|---|---|---|
| **Có sẵn** (xanh lá) | Đi kèm app, do Naota phát hành, tin được | `system/plugins/<slug>/` trong thư mục cài đặt |
| **Toàn cục** (xanh dương) | Bạn tự cài, **mọi brain** dùng chung | Thư mục state của Naota, `<NAOTA_STATE_DIR>/plugins/<slug>/` |
| **Bộ não này** (cam) | Bạn tự cài, chỉ **một brain** dùng | `<brain>/plugins/<slug>/` (brain cũ có thể là `<brain>/Naota/plugins/<slug>/`) |

Hai plugin trùng slug thì nguồn đứng sau đè nguồn đứng trước. Ví dụ plugin `datetime-vn` ở nhãn
"Bộ não này" sẽ thay chỗ bản "Có sẵn" cùng tên.

**Bên phải dòng đầu:** trạng thái lúc này (xem bảng ở mục "Bảng tra nhanh nút và trạng thái").

**Dòng mô tả:** lấy từ trường `description` trong `plugin.yaml`.

**Dòng thông tin:** gồm "quyền tối thiểu: ...", phiên bản (`v1.0.0`) và tác giả, cách nhau bằng dấu
chấm giữa. Ví dụ: "quyền tối thiểu: chỉ đọc · v1.0.0 · Naota (bundled)".

**Hàng chip:** mỗi tool của plugin là một chip có 🔧 kèm tên tool, mỗi hook là một chip có 🪝 kèm tên
sự kiện. Đó đúng là những cái tên engine sẽ gọi. Muốn nhờ Naota dùng một tool cụ thể thì cứ nhắc tên
ghi trên chip.

**Nút ở cuối thẻ:** **Bật** hoặc **Tắt**, đổi theo trạng thái hiện tại.

Plugin không chạy thì thẻ hiện mờ. Plugin bị lỗi thì lý do lỗi hiện bằng chữ đỏ ngay dưới hàng chip.

## Dùng từng bước

### Bước 1: Xem plugin nào đang chạy

Vào **Nâng cao > Plugin** và nhìn trạng thái ở bên phải mỗi thẻ. Chỉ thẻ ghi **● đang chạy** mới thật
sự đưa tool tới engine. Thẻ mờ là lúc này không dùng được.

### Bước 2: Bật hay tắt một plugin

1. Tìm thẻ của plugin muốn đổi.
2. Bấm **Bật** (hoặc **Tắt**) ở cuối thẻ.
3. Danh sách tự tải lại và trạng thái đổi ngay.

Plugin **Có sẵn** thì Naota không sửa file của app. Lựa chọn bật tắt được ghi vào file `plugins.json`
trong thư mục state. Nhờ vậy, khi cập nhật Naota lên bản mới, lựa chọn của bạn **vẫn còn nguyên**.

Plugin **Toàn cục** và **Bộ não này** thì Naota ghi thẳng `enabled: true/false` vào `plugin.yaml` của
plugin đó.

Bật tắt có tác dụng ngay, không phải khởi động lại. Naota làm mới bộ nhớ đệm của hub, nên tool hiện ra
hoặc biến mất từ lượt chat kế tiếp. Chỉ mục năng lực `Naota/index.md` của brain cũng được dựng lại.

Chỉ có một ngoại lệ. Nếu bạn bật một plugin **Toàn cục** hoặc **Bộ não này** trên máy có đặt
`NAOTA_ENABLE_USER_PLUGINS=false`, Naota sẽ hiện hộp thoại: "Đã bật trong manifest NHƯNG máy này đang tắt plugin do người dùng cài bằng NAOTA_ENABLE_USER_PLUGINS=false. Bỏ biến đó (hoặc đặt true) rồi khởi động lại để chạy." Lúc đó thẻ chuyển sang **⚠ đang bị tắt trên máy này**.

### Bước 3: Kiểm xem tool đã tới engine chưa

Mở khung trò chuyện rồi hỏi thẳng. Ví dụ hỏi "bây giờ mấy giờ" để thử plugin `datetime-vn`, hay
"liệt kê các Trang Facebook của tôi" để thử plugin `meta-pages-graph`. Naota biết plugin nào đang
chạy, vì mỗi lượt chat đều được đưa sẵn danh sách "Plugins đang chạy" kèm tên tool.

Tool bị chặn vì mức quyền thì câu trả lời chứa nguyên dòng lỗi mở đầu bằng
`ERROR: tool '<tên>' cần mức quyền cao hơn`. Tool cần một kết nối chưa có thì lỗi nói rõ phải vào
trang nào để nối.

## Những plugin có sẵn

Đây là các plugin đi kèm app (nhãn **Có sẵn**). Tất cả đều bật sẵn, chỉ trừ `tool-audit`.

| Tên trên thẻ | slug | Tool | Quyền tối thiểu | Mặc định |
|---|---|---|---|---|
| Thời gian & ngày (múi giờ chọn ở Cài đặt) | `datetime-vn` | `naota_now`, `naota_date_add` | chỉ đọc | Bật |
| Đặt việc định kỳ & nhắc hẹn | `naota-schedule` | `naota_schedule` | ghi (safe) | Bật |
| Giao việc Kanban | `naota-task` | `naota_task` | ghi (safe) | Bật |
| Quản lý nhóm chat | `naota-team` | `naota_team` | ghi (safe), chỉ chủ | Bật |
| Đấu thêm MCP | `naota-connect` | `naota_add_mcp` | ghi (safe) | Bật |
| Tạo và xem ảnh (ChatGPT) | `image-chatgpt` | `naota_generate_image`, `naota_describe_image` | ghi (safe); riêng xem ảnh: chỉ đọc | Bật |
| Đọc video YouTube | `youtube-read` | `naota_youtube_read` | chỉ đọc | Bật |
| Meta Ads (Graph API) | `meta-ads-graph` | `meta_ads_accounts`, `meta_ads_insights`, `meta_ads_campaigns`, `meta_ads_get` | chỉ đọc | Bật |
| Facebook Trang (Graph API) | `meta-pages-graph` | `fb_pages_list`, `fb_page_posts`, `fb_page_comments`, `fb_page_scheduled`, `fb_page_post`, `fb_page_photo`, `fb_page_album`, `fb_page_video`, `fb_page_edit`, `fb_page_delete`, `fb_page_reply` | toàn quyền | Bật |
| Theo dõi Facebook (Apify) | `fb-monitor-apify` | `fb_monitor` | chỉ đọc | Bật |
| Nhật ký dùng tool | `tool-audit` | `naota_tool_stats` cộng hook `post_tool_call` | chỉ đọc | **Tắt** |

Mỗi plugin làm được gì:

- **Giao việc Kanban.** Từ khung chat, bạn đưa được một việc nền vào hàng đợi (`op=add`) và xem việc
  đang chạy tới đâu (`op=list`). Trước kia, cách duy nhất để giao việc là gọi `POST /kanban/task`. Muốn
  gọi được nó thì phải chạy được lệnh trên máy, nên chỉ Claude Code và Codex làm nổi, dù tài liệu vẫn
  hứa bộ não nào cũng làm được. Tool này gọi thẳng vào hàng đợi trong tiến trình, không mở thêm cửa
  HTTP nào. Việc giao đi mặc định ở mức `full`, tức tự làm việc ra bên ngoài như lúc chat. Muốn việc
  chỉ ghi nháp thì nói rõ là `auto`, chỉ đọc thì nói `suggest`. (Bản cũ của tool từ chối mức full và
  mặc định là `suggest`.) Chuyển cột hay duyệt việc chờ phê duyệt vẫn làm ở trang Việc. Huỷ việc thì
  làm được ngay trong chat (`op=cancel`). Tool còn nhận `route`: `auto` để một worker chung làm, hoặc
  `wf:<slug>` để chạy đúng một quy trình có thật. Slug sai thì bị từ chối. Còn nếu route là auto mà
  tên việc lại nhắc tới một quy trình có thật, tool sẽ cảnh báo.
- **Quản lý nhóm chat.** Nhờ Naota ngay trong chat để tạo nhóm chat, đổi tên, thêm bớt trợ lý, chọn
  trưởng nhóm, lưu trữ hoặc xoá nhóm. Cũng làm được một lần cả việc tạo trợ lý mới với model riêng
  rồi ghép vào nhóm ("tạo nhóm thử gồm ba trợ lý, mỗi người một model"). Tool dùng chung bộ thao tác
  với trang Nhóm, nên luật y như khi bạn tự bấm. Lệnh xoá chỉ nhận nhóm đã lưu trữ, và chỉ khi bạn nói
  rõ là xoá. File của trợ lý không bị xoá theo. Bot chăm khách không thấy tool này. Ngoài ra tool còn
  **giao một việc cho Team có sẵn** (op `dispatch`) và đọc lại trạng thái cùng kết quả nghiệm thu của
  việc đó (op `job`). Kết quả tự báo về khung chat đã giao việc.
- **Đấu thêm MCP.** Nhờ Naota trong chat nối một nguồn MCP mới, và nguồn đó **hiện ra ở trang Kết
  nối dữ liệu**, khu "Đã nối", giống tài khoản bạn tự thêm tay, mọi bộ não dùng chung. Trước khi có plugin
  này, Naota không có cách nào ghi vào kho kết nối nên chỉ biết chạy `claude mcp add`. Server khi đó
  nằm trong cấu hình riêng của Claude Code, sáu bộ não còn lại không thấy. Trên trang Kết nối dữ liệu nó cũng
  không nằm ở "Đã nối" mà rơi xuống khu gập "Nguồn Claude Code và Codex đã nối sẵn" (mặc định đóng),
  nên nhìn vào cứ tưởng chưa có gì được thêm. Plugin có ba lớp an toàn. Một: mức quyền mặc định là
  **chỉ đọc**; muốn cho ghi thì bạn tự nâng ở trang Kết nối dữ liệu. Hai: nguồn chạy bằng **lệnh trên máy**
  (stdio) được thêm ở trạng thái **tắt**, để bạn đọc lệnh trước rồi mới bật. Ba: dịch vụ đã có trong
  Kho kết nối (Gmail, Lịch, POS...) thì Naota chỉ bạn sang đúng thẻ của nó, không tự khai thêm một bản
  song song. Thử kết nối mà hỏng thì mục đó **vẫn ở lại** trang Kết nối dữ liệu kèm lý do, không biến mất lặng
  lẽ.
- **Zalo mở rộng (gói `naota.zalo` trên Naota Store).** Các tool Zalo bù cho phần MCP chuẩn còn thiếu
  nay không còn đi sẵn trong app, để ai không dùng Zalo thì không phải mang theo. Gói này có: gửi ảnh
  và file (`zalo_send_image`); tag đúng người, ghi chú, nhắc hẹn, bình chọn trong nhóm
  (`zalo_group_members`, `zalo_send_mention`, `zalo_create_note`, `zalo_create_reminder`,
  `zalo_create_poll`); và đọc ảnh trong nhóm (`zalo_read_images`). Quét QR Zalo xong là Naota mời cài
  gói. Máy đã dùng Zalo từ trước thì trang Kết nối dữ liệu có nút cài. Chi tiết ở [Zalo](12-zalo.md).
- **Thời gian & ngày (VN).** Cho Naota biết hôm nay ngày mấy, mấy giờ, thứ mấy theo giờ Việt Nam
  (UTC+7), và tính được ngày tương đối ("3 ngày nữa", "tuần trước"). Chỉ dùng thư viện chuẩn, không cần
  mạng. Đây cũng là plugin mẫu dễ đọc nhất nếu bạn muốn tự viết plugin.
- **Đặt việc định kỳ & nhắc hẹn.** Tạo, liệt kê, huỷ việc định kỳ và nhắc hẹn **bằng một câu chat**,
  không phải gõ YAML tay. Việc lặp lại và chạy lâu dài được ghi ra `Naota/loops/<slug>.md` (mở sửa được
  bằng Obsidian). Nhắc một lần hoặc lịch cron thì vào kho nhắc hẹn. Chi tiết ở
  [Việc định kỳ & Nhắc hẹn](08-viec-dinh-ky.md).
- **Tạo ảnh (ChatGPT).** Tạo ảnh từ lời mô tả bằng chính **gói ChatGPT** bạn đã đăng nhập (OAuth),
  không cần khoá API của OpenAI. Ảnh được lưu vào `attachments/` của brain rồi chèn thẳng vào câu trả
  lời. Phải kết nối ChatGPT ở trang **Chọn Models** trước. Chưa kết nối thì tool trả về câu "Chưa kết nối ChatGPT (OAuth). Vào trang Model đăng nhập ChatGPT rồi thử lại...".
- **Đọc video YouTube.** Dán link video vào chat rồi nhờ tóm tắt. Plugin lấy **phụ đề thật** của video
  (cùng đường mà trình phát YouTube dùng), nên Naota đọc được lời nói trong video chứ không đoán theo
  tiêu đề. Không cần khoá API, không cần đăng nhập YouTube, chạy được trên **mọi engine**, kể cả engine
  API vốn không tự mở được URL. Khi YouTube chặn máy chủ, plugin lần lượt thử sáu kiểu trình phát rồi
  mới nhờ tới yt-dlp, nên qua được phần lớn trường hợp bị nghi là robot. Video không có phụ đề, video
  riêng tư hay bị YouTube chặn thì tool nói thẳng lý do, để Naota không bịa. Video dài bị cắt bớt thì
  nhờ "đọc tiếp", nó sẽ đọc đoạn sau. Chi tiết ở [Trò chuyện](02-tro-chuyen-va-giong-noi.md).
- **Hai plugin Zalo cũ đã bỏ** (đặt luật cho từng cuộc chat Zalo, và gửi tin Zalo có khoá an toàn).
  Zalo giờ đi qua MCP của CLI riêng `naota-zalo` cùng gói `naota.zalo` ở trên. Xem
  [Kênh Zalo](12-zalo.md).
- **Meta Ads (Graph API).** Đọc số liệu quảng cáo Facebook và Instagram: danh sách tài khoản quảng
  cáo, chiến dịch, hiệu quả. **Chỉ đọc, không tiêu tiền.** Phải nối kết nối "Meta Ads (Facebook &
  Instagram)" ở trang Kết nối dữ liệu trước.
- **Facebook Trang (Graph API).** Quản lý Trang (Fanpage). Đọc danh sách Trang, bài viết và bình luận
  là việc chỉ đọc. Còn đăng bài, đăng ảnh, đăng album, đăng video, sửa chữ, xoá bài, trả lời bình luận
  là hành động **thật, công khai**, cần mức toàn quyền. Plugin dùng Fanpage đã nối ở thẻ Facebook
  Messenger trên trang Kết nối dữ liệu (hoặc kết nối "Facebook Trang" trong Kho, nếu bạn đã cài từ trước).
- **Theo dõi Facebook (Apify).** Theo dõi các Trang và Nhóm **công khai** để tìm bài được chia sẻ
  nhiều, qua dịch vụ Apify. Chỉ đọc, không đụng tới tài khoản cá nhân, chạy được trên VPS. Phải dán
  Personal API token của apify.com vào kết nối "Theo dõi Facebook (Apify)".
- **Nhật ký dùng tool.** Đếm xem **từng** tool được engine gọi bao nhiêu lần (qua hook
  `post_tool_call`), rồi cho xem tool nào hay dùng nhất. Plugin này để minh hoạ cách hook chạy, nên mặc
  định tắt. Muốn thử thì bật ở trang Plugin, chat vài lượt có gọi tool, rồi hỏi Naota "tool nào hay
  dùng nhất".

Về cột "Quyền tối thiểu": đó là mức khai cho **cả plugin**, cũng là mức hiện trên thẻ. Từng tool bên
trong vẫn có mức riêng. Ví dụ thẻ `meta-pages-graph` ghi "Toàn quyền", nhưng ba tool đọc bài và bình
luận của nó chỉ cần chỉ đọc. Chỉ các tool đăng và xoá mới cần toàn quyền.

## Plugin đi theo một Gói

Một **Gói** cài ở trang **Chợ ứng dụng** (nhóm **Kết nối**) có thể mang theo plugin, tức là mang theo cả công cụ
mới, chứ không chỉ dịch vụ kết nối. Thẻ của các plugin này hiện trên trang Plugin với nhãn nguồn
**Theo gói**.

Chúng khác ba nguồn kia ở ba điểm:

- **Bật, tắt và gỡ đều làm ở Chợ ứng dụng**, không làm ở trang này. Plugin đi cùng cả gói, tách ra bật
  lẻ chỉ dễ nhầm. Thẻ trên trang này có nút dẫn thẳng sang Chợ ứng dụng.
- **Biến môi trường `NAOTA_ENABLE_USER_PLUGINS` không áp cho gói.** Gói phải qua trình cài: bạn đã xem
  màn hình liệt kê từng tệp mã rồi mới bấm đồng ý, và chữ ký mã được kiểm lại mỗi lần nạp.
- **Mã trong gói bị khoá theo nội dung.** Lúc cài, Naota ghi lại dấu vân tay của toàn bộ mã trong gói.
  Mỗi lần nạp, nó tính lại và so: lệch dù chỉ một byte là plugin **không chạy**, và thẻ ghi rõ "mã trong gói đã đổi so với lúc bạn đồng ý cài". Muốn dùng tiếp thì cài lại ở Chợ ứng dụng để xem và đồng ý lại.

Lưu ý nếu tự sửa: chỉ cần mở `plugin.py` của một gói bằng trình soạn thảo trên Windows rồi lưu là dấu
vân tay đã lệch, vì nhiều trình soạn thảo tự đổi ký tự xuống dòng. Đó không phải lỗi, chỉ là tệp thật
sự đã khác. Muốn sửa plugin thì sửa trong thư mục plugin của bạn, đừng sửa trong gói.

Gói **không được** chứa plugin trùng tên với plugin có sẵn của Naota. Trình cài từ chối ngay và báo
tên bị trùng, để không gói nào lặng lẽ thay được công cụ lõi.

## Gỡ hẳn một plugin khỏi danh sách

Nút **Tắt** vẫn để thẻ lại cho bạn thấy. Nút **Gỡ** thì đưa thẻ ra khỏi danh sách chính. Cả hai đều làm
tool của plugin biến khỏi mọi bộ não. Khác nhau ở chỗ bạn còn định dùng lại hay không.

Gỡ **không xoá tệp** nào trong bản cài. Naota chỉ ghi nhớ lựa chọn đó vào thư mục state. Vì vậy cập
nhật Naota lên bản mới không làm plugin hiện lại, còn muốn cài lại thì chỉ cần một cú bấm ở mục **Đã
gỡ** cuối trang (mặc định gập lại).

Cách này áp cho cả plugin **Có sẵn** đi kèm Naota. Đây là cách dọn bộ mặc định cho gọn nếu bạn không
dùng tới.

## Mức quyền tối thiểu và chế độ chạy

Mỗi tool của plugin khai một mức quyền thấp nhất nó cần. Mỗi lượt chạy của Naota lại có một mức quyền
cao nhất được phép. Tool chỉ chạy khi mức cao nhất của lượt đủ tới mức tool cần.

| Mức tối thiểu của tool (nhãn trên thẻ) | Nghĩa là | Chạy được ở chế độ |
|---|---|---|
| `readonly` - "Chỉ xem" | Chỉ đọc hoặc tính toán, không thay đổi gì | Mọi chế độ |
| `safe` - "Ghi file" | Có ghi file hoặc tiêu hạn mức | Ghi nháp và Toàn quyền |
| `full` - "Toàn quyền" | Làm việc thật ra bên ngoài (đăng bài, xoá, gửi) | Chỉ Toàn quyền |

Khung chat bạn tự gõ chạy ở mức đầy đủ, nên gọi được cả ba loại. Còn một
[việc định kỳ](08-viec-dinh-ky.md) đang ở chế độ **Đề xuất** thì chỉ gọi được tool chỉ đọc. Gặp tool
cần mức cao hơn, nó trả về `ERROR: tool '<tên>' cần mức quyền cao hơn (...)` và dừng lại chứ không làm
liều. Đây là chốt chặn cứng nằm trong mã, không phải lời dặn trong prompt, nên model không thể "nói
khéo" để lách qua.

## Tự cài plugin

### Bước 1: Chọn chỗ đặt

Có hai chỗ, tuỳ bạn muốn plugin dùng chung hay dùng riêng:

- **Toàn cục** (nên chọn): `<NAOTA_STATE_DIR>/plugins/<slug>/`. Brain nào cũng thấy plugin này, engine
  nào cũng gọi được. Đường dẫn thật đã hiện sẵn ở dòng chỉ đường trên trang Plugin, cứ chép từ đó.
  Mặc định `NAOTA_STATE_DIR` là thư mục `server/` của dự án; trên Docker hay VPS thường là
  `/data/state`.
- **Riêng một brain**: `<brain>/plugins/<slug>/`. Chỉ brain đó dùng được. Hợp khi plugin gắn chặt với
  dữ liệu của một brain.

`<slug>` là tên thư mục. Nó phải là chữ thường ASCII không dấu, bắt đầu bằng chữ cái hoặc chữ số, và
chỉ gồm chữ, số, dấu chấm, gạch dưới, gạch nối. Đặt sai kiểu thì Naota bỏ qua plugin và báo "slug không
hợp lệ".

### Bước 2: Viết plugin.yaml

```yaml
slug: tinh-tien-ship
name: Tính tiền ship
description: Báo phí ship của một đơn, dựa vào số ký và vùng giao trong bảng giá riêng của shop.
version: 1.0.0
author: Bạn
enabled: false            # tạo ra thì để TẮT; đọc lại mã xong mới tự bật
min_mode: readonly        # một trong: readonly, safe, full
tools: [tinh_tien_ship]
hooks: []                 # có hook thì ghi tên sự kiện, ví dụ [post_tool_call]
```

Hai trường `tools` và `hooks` ở đây chỉ dùng để **hiện chip trên thẻ**. Thứ thật sự sinh ra tool là
mã trong `plugin.py`, nên giữ hai danh sách này khớp với mã cho khỏi rối.

### Bước 3: Viết plugin.py

```python
def register(ctx):
    def tinh_phi(args, ctx):
        # args là một dict. Trả về chuỗi; có lỗi thì trả chuỗi mở đầu bằng "ERROR: ".
        can_nang = float((args or {}).get("kg") or 0)
        return f"Phí ship: {int(can_nang * 5000)} đồng"

    tham_so = {
        "type": "object",
        "properties": {"kg": {"type": "number", "description": "Cân nặng kiện hàng"}},
        "required": ["kg"],
    }
    ctx.register_tool(
        name="tinh_tien_ship",
        description="Tính phí giao hàng theo cân nặng (kg). Dùng khi khách hỏi phí ship.",
        handler=tinh_phi,
        min_mode="readonly",
        schema=tham_so,
    )
```

Mấy điều cần nhớ khi viết:

- Tên tool phải mở đầu bằng chữ thường, và chỉ gồm chữ thường, số, gạch dưới.
- `description` là thứ engine đọc để quyết định **lúc nào** gọi tool. Viết rõ tình huống dùng và các
  tham số. Mô tả mơ hồ thì tool nằm yên, chẳng ai gọi.
- Handler là hàm thường hay hàm `async` đều được. Trả về chuỗi là gọn nhất; trả về dict thì Naota tự
  đổi sang JSON.
- `ctx` có sẵn `ctx.slug`, `ctx.vault_root` (brain đang làm việc) và `ctx.data_dir`. `ctx.data_dir` là
  thư mục riêng để plugin cất dữ liệu, **không** nằm trong brain, nên không làm rối ghi chú của bạn.
- Muốn gọi một tool khác của Naota (tool lõi, tool của kết nối, tool của plugin khác) thì trong handler
  `async` dùng `await ctx.call_tool("inbox_reply", {"conversation_id": 1, "text": "..."})`. Handler sự
  kiện webhook viết bằng hàm thường thì dùng `ctx.call_tool_sync(...)`. Lời gọi đi qua đúng cổng quyền
  như khi AI gọi, ở mức của lượt đang chạy, nhưng không vượt `min_mode` của tool hay handler đang chạy.
  Ví dụ tool khai `readonly` thì không gửi tin được qua một tool khác. Tên tool lạ bị từ chối. Kết quả
  là chuỗi; lỗi mở đầu bằng `ERROR:`.
- Muốn tool tự từ chối khi chưa đủ điều kiện (chưa đăng nhập, thiếu khoá), truyền thêm `check_fn=`. Đó
  là một hàm trả về `None` khi đã sẵn sàng, hoặc một câu tiếng Việt giải thích khi chưa.
- Một plugin lỗi **không làm sập** Naota. Mọi bước nạp, mọi lần gọi tool hay hook đều được bọc lại;
  lỗi chỉ hiện trên thẻ của chính plugin đó.

### Bước 4: Bật plugin

Theo mặc định, Naota **có nạp plugin do bạn cài**. Plugin nào có `enabled: true` (tức bạn đã bấm
**Bật** trên thẻ) là chạy, không cần đặt biến môi trường nào.

Muốn chặn hẳn plugin người dùng trên một máy (ví dụ máy chủ dùng chung):

1. Mở file `.env` ở thư mục gốc của dự án (chưa có thì tạo, xem [Cấu hình .env](16-cau-hinh-env.md)).
2. Thêm dòng này: `NAOTA_ENABLE_USER_PLUGINS=false`
3. Lưu file rồi **khởi động lại Naota**.

Các giá trị để tắt là `0`, `false`, `no` hoặc `off`, không phân biệt hoa thường. Tên cũ
`NAOTA_ENABLE_VAULT_PLUGINS` vẫn dùng được, nhưng đặt cả hai thì tên mới được tính.

## Rào an toàn (đọc trước khi cài plugin lạ)

Phần này quan trọng nhất trên cả trang.

- **Plugin do bạn cài chạy mã Python thật, ngay trong tiến trình server của Naota.** Nó có mọi quyền
  của tiến trình đó: đọc ghi file, gọi mạng, đọc biến môi trường. Chủ dự án đã chọn **cho nạp theo mặc
  định**, nên chốt chặn còn lại là công tắc **Bật** của từng plugin (`enabled: true` trong
  `plugin.yaml`).
- **Chỉ bật plugin khi bạn đã tự đọc mã của nó.** Nên nhớ: ai ghi được vào thư mục `plugins/` thì cũng
  ghi được `enabled: true`, kể cả model, vì model ghi được vào brain. Máy chủ dùng chung, hoặc máy chạy
  bot cho người lạ, thì nên đặt `NAOTA_ENABLE_USER_PLUGINS=false`.
- **Plugin có sẵn (nhãn "Có sẵn") không bị công tắc này chặn**, vì chúng đi theo bản phát hành của
  Naota. Máy có đặt `false` thì chúng vẫn chạy bình thường.
- **Plugin Naota tạo qua chat luôn ở trạng thái tắt** (`enabled: false`) và ở mức `readonly`. Naota
  không tự bật giúp; bạn phải đọc mã rồi tự bấm **Bật**.
- **Đừng viết plugin để làm việc dính tới tiền, tạo đơn, gửi tin hay đăng bài.** Những việc đó nên đi
  qua kết nối MCP và hệ mức quyền, nơi đã có chốt chặn và nhật ký. Plugin nên để `min_mode: readonly`,
  trừ khi bạn cố ý cần mức khác.
- **Đừng chép plugin có sẵn vào brain.** Chúng đi theo app và tự được cập nhật. Bản chép trong brain sẽ
  đè mất bản gốc và không bao giờ được cập nhật nữa.

## Nhờ Naota tạo plugin bằng lời

Bạn không phải tự gõ hai file. Mở khung trò chuyện và nói thẳng, ví dụ: "Tạo cho tôi một plugin tính
phí ship theo cân nặng, bảng giá 5 nghìn một ký, dưới 1 ký tính tròn."

Trước hết Naota tự chọn loại năng lực cho hợp: nếu chỉ cần hướng dẫn thì nó tạo skill, nếu đã có nguồn
dữ liệu sẵn thì nó khuyên nối MCP. Nó cũng kiểm xem brain đã có thứ giống vậy chưa, rồi mới ghi thư
mục plugin. Tạo xong, nó báo tên file và nhắc bạn rằng plugin đang ở trạng thái tắt.

Sau đó bạn tự làm 3 việc. Một: mở `plugin.py` đọc lại mã (dùng trang **Tài liệu** nếu plugin nằm trong
brain). Hai: kiểm máy này không đặt `NAOTA_ENABLE_USER_PLUGINS=false`. Ba: vào **Plugin** bấm **Bật**.

## Hook: chạy quanh mỗi lần gọi tool

Ngoài tool, plugin còn đăng ký được hook. Bản hiện tại có hai sự kiện quanh lần gọi tool:

| Sự kiện | Chạy lúc nào | Được nhận |
|---|---|---|
| `pre_tool_call` | Ngay trước khi bất kỳ tool nào chạy | `tool_name`, `args`, `mode`, `vault_root`, `turn` |
| `post_tool_call` | Ngay sau khi tool chạy xong | các khoá trên, thêm `result` |

`turn` cho hook biết **ai đang nói** trong lượt gọi tool đó. Nó gồm: `kenh` (kênh), `sender_id` (mã
người gửi tin này; trong nhóm vẫn là người gửi, không phải nhóm), `chat_type` (`private` hoặc `group`),
`chat_id` (cuộc trò chuyện) và `la_chu` (`true` ở dashboard và kênh quản trị của chủ, còn với bot
chuyên trách thì luôn là `false`). Nếu không biết được (việc nền, hoặc engine chưa mang theo được khoá
lượt) thì `turn` là `None`. Hook nào cần biết danh tính thì phải hiểu `None` là "không có ai", đừng
coi đó là chủ máy.

Hook bọc **mọi** lần gọi tool, kể cả tool của MCP và tool lõi, không riêng gì tool của plugin đó. Hook
hợp để ghi nhật ký, đếm, cảnh báo. Không plugin nào đăng ký hook thì Naota không bọc gì cả, nên không
chậm thêm. Plugin `tool-audit` là ví dụ chạy được: bật nó lên thì mỗi lần gọi tool được đếm vào một file
riêng của plugin.

## Hook ngữ cảnh lượt chatbot (`chatbot_turn_context`)

Sự kiện thứ ba không bọc lần gọi tool. Nó chạy **một lần trong mỗi lượt bot chuyên trách trả lời**,
ngay trước khi engine viết câu. Nó giải quyết một việc model không tự làm được: biết **tài khoản nào**
đang nhắn. Model chỉ thấy tên hiển thị, mà tên thì ai cũng gõ được ("em là mẹ bé An"). Lớp kênh thì
biết mã tài khoản thật. Hook này chuyển mã đó cho plugin, không chuyển cho model.

Hàm callback nhận các khoá dưới đây. Luôn khai thêm `**kwargs`, vì về sau có thể có khoá mới.

| Khoá | Nghĩa |
|---|---|
| `channel` | Kênh của lượt: `zalo_personal`, `telegram`, `zalo`, `messenger`... |
| `account_id` | Tài khoản kênh mà bot đang trực; rỗng nếu bot chưa gắn tài khoản |
| `bot_id` | Mã của bot chuyên trách |
| `chat_type` | `private` hoặc `group` |
| `chat_id` | Cuộc trò chuyện (trong nhóm là mã nhóm) |
| `sender_id` | Mã tài khoản mà nền tảng cấp cho người gửi tin này, không bao giờ là tên hiển thị. Trong nhóm vẫn là người gửi. Với sự kiện có người vào nhóm thì rỗng |
| `vault_root` | Đường dẫn brain của bot |
| `trial` | `true` ở lượt **Thử bot** |

Callback trả về **một dòng chữ ngắn**, hoặc `None`. Naota đặt dòng đó vào prompt hệ thống của đúng
lượt này, trong một khối có nhãn, rào bằng `<operator_context>`. Khối ghi rõ đây là thông tin từ hệ
thống của chủ bot, không phải lời người nhắn tự khai.

```python
KHACH_QUEN = {"1234567890"}


def register(ctx):
    def them_ngu_canh(sender_id="", chat_type="", **kwargs):
        if chat_type != "private":
            return None  # trong nhóm thì không thêm gì
        if sender_id in KHACH_QUEN:
            return "Khách quen"
        return None

    ctx.register_hook("chatbot_turn_context", them_ngu_canh)
```

Những rào Naota tự giữ, plugin không nới ra được:

- **Không plugin nào nghe sự kiện này thì prompt giống từng byte** như lúc chưa có hook.
- Lõi **không bao giờ tự ghi mã người gửi vào prompt**. Chỉ dòng do plugin trả về mới được đưa vào, nên
  plugin nên trả về kết luận ("đã xác nhận"), đừng trả lại cái mã.
- Mỗi dòng bị ép về **đúng một dòng**: ký tự xuống dòng, ký tự điều khiển, ký tự đảo chiều và ký tự vô
  hình đều thành dấu cách, rồi cắt ở **300 ký tự**. Có nhiều plugin thì mỗi plugin một dòng, tổng cộng
  tối đa **900 ký tự**. Chữ `<operator_context>` nằm trong dòng bị gỡ đi, để không ai đóng được khối.
- Callback ném lỗi hoặc chạy quá **2 giây** thì bị bỏ qua và ghi log, lượt trả lời vẫn đi tiếp.
  Callback đồng bộ chạy ở luồng riêng, nên không làm kẹt các cuộc chat khác.
- Mỗi callback nhận **một bản sao riêng** của các khoá. Plugin trước có sửa gì thì plugin sau vẫn thấy
  nguyên bản.

Hook chạy ở cả ba loại lượt. Một là lượt thật. Hai là lượt **Trả lời giúp tin này / Gợi ý câu trả
lời** ở Hộp thư (người gửi là người nhắn tin cuối cùng của cuộc chat). Ba là lượt **Thử bot**. Lượt
thử mang `trial: true` cùng người gửi giả của trang thử (`naota-try-user`, cuộc chat `naota-try`); đó
cũng là người gửi giả mà lượt thử vẫn dùng cho mọi phép kiểm theo người. Mã giả này không trùng ai
thật, nên một plugin kiểu sổ danh sách sẽ đi vào nhánh "người lạ". Muốn xử lý lượt thử khác đi thì
plugin tự đọc `trial`.

Plugin dùng hook này vẫn chịu rào chung: plugin người dùng tự cài chỉ chạy khi máy không đặt
`NAOTA_ENABLE_USER_PLUGINS=false` và plugin đã được bật; plugin của Gói phải qua trình cài; và nên khai
`min_mode: readonly` nếu plugin chỉ đọc.

## Trang riêng và đường HTTP

Plugin có thể mở đường web của riêng nó, nằm dưới `/ext/<slug>/`. Dùng cho trang cài đặt, hoặc cho dịch
vụ bên ngoài gọi vào (webhook, cửa OAuth). Gói **Naota Gate** (`naota.gate`) trong kho là một ví dụ đang
chạy thật.

```python
def register(ctx):
    # Trang cài đặt: phải đăng nhập dashboard mới mở được.
    ctx.register_http("", trang_cai_dat)
    # Máy chủ bên ngoài gọi vào: không cần đăng nhập, không mang cookie.
    ctx.register_http("webhook", nhan_tin, methods=("POST",), public=True, no_cookie=True)
    # Đường /.well-known/...
    ctx.register_well_known("oauth-authorization-server", meta)
```

- **Mặc định phải đăng nhập bằng trình duyệt.** Token API không mở được trang của plugin.
- **`public=True`**: vào được mà không cần đăng nhập, plugin tự lo xác thực (chữ ký, token). Chỉ áp cho
  đúng các method đã khai.
- **`no_cookie=True`** (dùng cùng `public`): miễn chặn CSRF, và Naota gỡ hết cookie trước khi đưa
  request cho plugin.
- **`register_well_known`**: chỉ nhận GET, công khai, không cookie. Hai plugin xin cùng một tên thì
  plugin nạp trước giữ tên đó.
- Khai `page: ""` trong `plugin.yaml` thì thẻ plugin có nút **Mở trang**.
- Chỉ plugin đi kèm app, plugin của gói đã cài và plugin toàn cục mới được mở đường. **Plugin trong
  brain thì không**, vì model ghi được vào brain.

## Naota Gate: AI bên ngoài nhắn vào khung chat

Gói **Naota Gate** (`naota.gate`) mở một cửa MCP có OAuth cho ChatGPT, Claude và các AI khác. Ngoài bộ
công cụ Naota đã có, cửa này còn có thêm những công cụ chỉ AI bên ngoài mới thấy
(`server/chat_bridge.py`):

| Công cụ | Làm gì | Mức quyền |
|---|---|---|
| `naota_chat_find` | Tìm hội thoại theo tên (không phân biệt dấu) hoặc theo nội dung | Mọi mức |
| `naota_chat_read` | Đọc các tin cuối của một hội thoại | Mọi mức |
| `naota_chat_send` | Nhắn vào hội thoại như chủ tự gõ (không đưa `id` thì mở hội thoại mới), rồi chờ câu trả lời | Chỉ Toàn quyền |
| `naota_chat_result` | Đọc câu trả lời khi Naota làm lâu | Mọi mức |
| `naota_chat_note` | Ghi lại cuộc chat bên ngoài: chủ đã nói gì, đã chốt gì | Ghi nháp, Toàn quyền |
| `naota_sync_setup` | Bật Naota Sync trên máy của AI viết code: trả về một lệnh cài để AI tự chạy | Ghi nháp, Toàn quyền |
| `naota_brains` | Liệt kê các brain: tên, đường dẫn, brain mặc định, brain dùng gần nhất | Mọi mức |

- **Chọn brain.** claude.ai không gửi được header, nên không tự chọn được brain. Vì vậy mọi công cụ đọc
  hay ghi brain ở cửa Gate (file, ghi chép, việc, nhắc hẹn...) nhận thêm tham số `brain` tuỳ chọn. Giá
  trị là tên brain (không phân biệt hoa thường, có dấu hay không) hoặc đường dẫn, và chỉ khớp với brain
  có thật trên máy; tên lạ bị từ chối kèm danh sách tên đúng. Không đưa `brain` thì dùng **Bộ não mặc
  định cho Naota Gate** mà chủ chọn ở thẻ Naota Gate trên trang Kết nối dữ liệu. Nếu chủ để "Bộ não dùng gần
  nhất" thì như cũ, tức brain của cuộc chat vừa đụng tới. Kết quả ghi nào cũng nói đã ghi vào brain
  nào, và lời dặn của cửa Gate bảo AI hỏi chủ chọn brain trước khi ghi nếu máy có nhiều brain. Luật nằm
  ở `server/gate_brain.py`.
- **Tin nhắn chạy y như chủ tự gõ.** Nó đi qua đúng vòng chat của dashboard, nên chữ chạy trên mọi tab
  đang mở, có nút Dừng, được lưu vào Lịch sử, ghi vào `memory/conversations` và vào vòng tự học. Bong
  bóng tin có nhãn **từ ChatGPT** hoặc **từ Claude**.
- **Hội thoại đang trả lời dở** thì tin mới thành tin gõ thêm, giống khi chủ gõ thêm lúc Naota đang
  làm.
- **Chỉ hội thoại của chủ** (khung Trò chuyện, chat với Cộng sự). Hội thoại của khách và nhóm chat thì
  không đọc được, không nhắn được.
- **Ghi chép không làm Naota chạy.** `naota_chat_note` chỉ lưu lại, không tốn hạn mức bộ não của Naota.
  Nhưng nó đi qua đúng đường lưu lượt chat, nên vẫn vào Lịch sử, nhật ký và vòng tự học. Mỗi cuộc chat
  bên ngoài có một hội thoại riêng tên **Từ ChatGPT: <tên>** (hoặc **Từ Claude: ...**). Đưa `id` thì ghi
  thẳng vào hội thoại đó của Naota. Naota không đọc được lịch sử chat của ChatGPT hay Claude, nên đây là
  cách để AI bên ngoài tự gửi sang những gì đáng giữ.
- Các công cụ này **không bao giờ** nằm trong bộ công cụ của chính Naota. Chúng chỉ hiện khi cửa của
  gói gọi `mcp_hub.tra_loi_jsonrpc(..., gate={"source": "<tên AI>"})`.

### Tự lưu hội thoại Claude Code và Codex (Naota Sync)

AI viết code mải làm việc nên hầu như không tự gọi `naota_chat_note`. **Naota Sync**
(`tools/naota-sync/naota_sync.py`) làm việc đó tự động. Nó chạy trên máy có Claude Code hoặc Codex,
đóng vai **Stop hook** của Claude Code và chương trình **notify** của Codex. Mỗi lượt xong, nó gửi câu
anh gõ và câu trả lời cuối của AI lên `POST /chat/external` của Naota. Các bước gọi công cụ ở giữa
thì không gửi.

- Mỗi phiên bên ngoài là một hội thoại riêng: **Từ Claude Code: <thư mục dự án>: <câu đầu>** hoặc
  **Từ Codex: ...**. Nó đi đúng đường lưu lượt chat, nên vào Lịch sử, `memory/conversations` và vòng
  tự học. Naota không chạy model nào, không tốn hạn mức.
- API key lỡ nằm trong câu chữ được che đi trước khi lưu. Câu quá dài thì bị cắt, kèm một dòng ghi còn
  bao nhiêu ký tự.
- Naota tắt hay mất mạng thì các lượt chưa gửi được giữ lại để lần sau gửi bù. Lượt nào Naota đã có thì
  bỏ qua, không bị trùng.
- Hook không bao giờ làm hỏng Claude Code hay Codex: có lỗi thì chỉ ghi vào `~/.naota-sync/sync.log`.

**Cài đặt: chỉ cần nối Gate.** Claude Code hay Codex vừa nối vào Naota Gate là được Gate dặn hỏi anh
một câu: "Bật Naota Sync không?". Anh đồng ý thì nó tự gọi tool `naota_sync_setup`, tự chạy lệnh cài
trên máy, xong thì báo lại. Không phải gõ lệnh, không phải chép token. Muốn bật vào lúc khác thì nhắn
nó "bật Naota Sync".

- Tool đó tạo một token loại **chỉ lưu hội thoại**. Token này chỉ vào được đúng `/chat/external`,
  không chạy được lượt chat nào, không đọc được gì. Token hiện ở trang **Tích hợp**, tab **Token API (cho CLI)**,
  tên "Naota Sync (Claude Code)", và thu hồi cũng ở đó.
- Cần mức Ghi nháp hoặc Toàn quyền của cửa Gate. Địa chỉ Naota lấy từ tên miền trong **Cài đặt**
  (hoặc `DOMAIN_NAME`). Chưa đặt thì AI tự lấy từ địa chỉ Gate nó đang nối.
- Máy đó cần Python 3.8 trở lên. Phiên đang mở sẽ nhận hook sau khi khởi động lại Claude Code hoặc
  Codex.

Cài tay (cho máy không nối Gate): tạo token ở trang **Tích hợp**, tab **Token API (cho CLI)**, rồi chạy:

```bash
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/tools/naota-sync/naota_sync.py
python3 naota_sync.py install --url https://<tên-miền-naota> --token jvs_...
```

Lệnh `install` thử kết nối trước; URL hay token sai thì không cài gì cả. Nó chép script vào
`~/.naota-sync/`, thêm hook vào `~/.claude/settings.json` và thêm dòng `notify` vào
`~/.codex/config.toml` (có lưu bản `.bak`). Nếu Codex đang có một chương trình notify khác thì chương
trình đó vẫn chạy tiếp. Chỉ muốn cài cho một bên thì thêm `--claude` hoặc `--codex`.

- Lượt đầu tiên của một phiên Claude Code gửi bù cả phần đã nói trước lúc cài.
- Xem tình trạng: `python3 ~/.naota-sync/naota_sync.py status`. Gỡ: `... uninstall` (trả lại chương
  trình notify cũ cho Codex).
- Không muốn gửi một thư mục nào đó: thêm đường dẫn của nó vào `"exclude"` trong
  `~/.naota-sync/config.json`. Tạm tắt cho một cửa sổ: `NAOTA_SYNC_OFF=1`.

## Bảng tra nhanh nút và trạng thái

| Trên màn hình | Nghĩa là gì, làm gì |
|---|---|
| **● đang chạy** (xanh lá) | Plugin đã nạp, tool của nó đang có cho engine dùng |
| **⚠ đang bị tắt trên máy này** (cam) | Bạn đã bật plugin nhưng máy này đặt `NAOTA_ENABLE_USER_PLUGINS=false` |
| **⚠ lỗi** (đỏ) | Manifest hỏng hoặc mã không nạp được; lý do hiện ngay dưới hàng chip |
| **○ tắt** (xám) | Plugin có đó nhưng đang tắt, không đưa ra tool nào |
| **● bật (chưa chạy lần nào)** (cam) | Ít gặp: đã bật nhưng chưa nạp được vì lý do khác. Tải lại trang; vẫn vậy thì xem log server |
| Nhãn **Có sẵn** / **Toàn cục** / **Bộ não này** | Plugin đến từ đâu (app / thư mục chung cho mọi brain / một brain) |
| Chip **🔧 tên** | Một tool của plugin; engine gọi đúng tên này |
| Chip **🪝 tên** | Một hook plugin đã đăng ký (`pre_tool_call`, `post_tool_call` hoặc `chatbot_turn_context`) |
| "cần quyền: chỉ xem / được ghi file / toàn quyền" | Mức quyền thấp nhất để tool của plugin được chạy |
| Nút **Bật** | Bật plugin (khi thẻ đang tắt) |
| Nút **Tắt** | Tắt plugin (khi thẻ đang bật) |
| Thẻ hiện mờ | Plugin không chạy |
| Khung cảnh báo cam ở đầu trang | Máy này đang tắt plugin người dùng; plugin có sẵn vẫn chạy |

## Mẹo

- Trước khi viết plugin, tự hỏi lại: cái mình thiếu là **cách làm** hay **việc làm**? Thiếu cách làm
  thì viết skill, rẻ hơn và dễ sửa hơn nhiều.
- Đọc `system/plugins/datetime-vn/plugin.py` để bắt đầu. File ngắn, chỉ dùng thư viện chuẩn, đủ để thấy
  một tool đọc chạy ra sao. Muốn xem mẫu có hook thì đọc `tool-audit`.
- Đặt plugin ở **Toàn cục**, trừ khi có lý do rõ để buộc nó vào một brain. Toàn cục không phụ thuộc
  brain, nên đổi brain vẫn dùng được.
- Plugin không dùng nữa thì **tắt**, đừng xoá thư mục, để lần sau bật lại là xong.
- Tắt bớt plugin không dùng cũng làm danh sách tool đưa cho model gọn hơn, giúp model chọn tool đúng
  hơn.
- Muốn biết Naota đang thấy những năng lực nào (agent, skill, workflow, loop, plugin) thì mở file
  `Naota/index.md` trong brain bằng trang **Tài liệu**. File này tự dựng lại mỗi lần bạn bật tắt plugin.

## Sự cố hay gặp

- **Thẻ ghi "⚠ đang bị tắt trên máy này".** Máy này đặt `NAOTA_ENABLE_USER_PLUGINS=false`. Bỏ dòng đó trong `.env`
  (hoặc đổi thành `true`) rồi khởi động lại Naota. Biến này chỉ được đọc lúc khởi động.
- **Đã sửa biến môi trường mà vẫn bị chặn.** Kiểm file `.env` có nằm đúng thư mục gốc dự án không, dòng
  biến có bị dấu `#` ở đầu không, và giá trị có phải `true` (hoặc `1`/`yes`/`on`) không. Trên Docker thì
  đặt biến ở phần Environment của container, không phải trong một file trên máy chủ.
- **Thả plugin mới vào mà trang không hiện.** Thư mục phải nằm **ngay** trong thư mục plugins, không
  lồng thêm cấp nào, và bên trong phải có `plugin.py` (hoặc `__init__.py`). Thiếu thì Naota không coi
  đó là plugin. Tên thư mục cũng phải là slug hợp lệ (chữ thường không dấu).
- **Thẻ ghi "⚠ lỗi" kèm "thiếu plugin.py".** Thư mục mới có `plugin.yaml`. Thêm file mã vào.
- **Thẻ ghi "⚠ lỗi" kèm "manifest lỗi: ...".** `plugin.yaml` sai cú pháp YAML. Hay gặp nhất là mô tả có
  dấu hai chấm mà không đặt trong dấu nháy.
- **Thẻ ghi "⚠ lỗi" kèm "thiếu hàm register(ctx)".** `plugin.py` chưa có hàm `register`, hoặc hàm bị đặt
  tên khác. Hàm phải tên đúng là `register` và nhận một tham số.
- **Thẻ ghi "⚠ lỗi" kèm tên một lỗi Python (ví dụ `ModuleNotFoundError`).** Mã plugin dùng một thư viện
  chưa cài trong môi trường Python của Naota. Cài thư viện đó vào đúng môi trường ảo Naota đang chạy,
  rồi khởi động lại.
- **Plugin đang chạy nhưng engine không thấy tool.** Nhiều khả năng tên tool **trùng** với một tool đã
  có của MCP hay của lõi. Naota không cho plugin chiếm chỗ tool lõi: nó bỏ qua tool trùng và ghi một
  dòng vào log server. Đổi tên tool trong `plugin.py` (thêm tiền tố riêng là chắc nhất). Các tên lõi
  không được dùng lại: `naota_connections`, `naota_read_file`, `naota_list_dir`, `naota_write_file`,
  `naota_use_skill`.
- **Tool trả về `ERROR: tool '<tên>' cần mức quyền cao hơn`.** Lượt chạy đang bị giới hạn mức quyền. Nếu
  đó là việc định kỳ thì nâng chế độ của việc (xem [Việc định kỳ & Nhắc hẹn](08-viec-dinh-ky.md)). Nếu
  là plugin của bạn thì xem lại `min_mode` đã khai trong `register_tool`.
- **Tool trả về "Chưa kết nối ...".** Plugin cần một kết nối bạn chưa nối. Làm theo câu hướng dẫn trong
  lỗi, thường là vào trang **Kết nối dữ liệu** (hoặc **Chọn Models** với plugin tạo ảnh).
- **Bấm Bật mà báo "không tìm thấy plugin".** Danh sách trên màn hình đã cũ so với trên đĩa (bạn vừa xoá
  hay đổi tên thư mục). Tải lại trang.
- **Bấm Bật mà báo "ghi manifest lỗi".** Naota không ghi được vào `plugin.yaml`, thường vì quyền thư mục,
  hoặc file đang bị một chương trình khác giữ. Xem thêm [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md).

## Đọc thêm

- [Skills](06-skills.md): khi thứ bạn thiếu là kiến thức về cách làm, không phải mã chạy.
- [Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md): nối nguồn dữ liệu bên ngoài; các plugin Meta
  Ads, Facebook Trang và Apify lấy token từ đây.
- [Models & engine](10-models-va-engine.md): vì sao engine nào cũng gọi được tool của plugin.
- [Việc định kỳ & Nhắc hẹn](08-viec-dinh-ky.md): ba mức quyền của việc chạy nền, và plugin
  `naota-schedule`.
- [Zalo Agent MCP](12-zalo.md): Zalo giờ dùng MCP của CLI riêng `naota-zalo`, không còn plugin riêng.
- [Cấu hình .env](16-cau-hinh-env.md): cách đặt biến môi trường và khởi động lại.
- [Agents & Workflows](07-agents-va-workflows.md): các loại năng lực khác của Naota.
