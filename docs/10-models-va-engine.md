# Models & engine

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/10-models-and-engines.md)*

Trang **Models** là chỗ chọn "bộ não" cho Naota. Ở đây bạn đăng nhập các nhà cung cấp AI, xếp thứ tự dùng (thẻ trên cùng là model chính, các thẻ sau là dự phòng), chọn model và mức suy nghĩ cho từng nhà, và chọn một model rẻ cho việc chạy nền. Trang này quyết định Naota thông minh tới đâu và tiêu hạn mức của gói nào.

Mới bắt đầu thì đọc trước [Bắt đầu & thiết lập lần đầu](01-bat-dau-thiet-lap.md). Muốn gắn thêm công cụ ngoài cho Naota thì xem [Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md).

## Trang này làm gì

Naota chạy được trên nhiều "engine" (nhà cung cấp AI). Các nhà đã kết nối nằm trong danh sách **Dùng theo thứ tự**: thẻ trên cùng mang nhãn **Chính** (MAIN, model chính cho hội thoại), các thẻ sau là **Thay thế 1, 2...**; thẻ trên hết lượt thì chat tự chuyển xuống thẻ dưới. Thêm hai thứ nữa:

- **Model chạy ngầm**: một model rẻ hơn cho những việc Naota tự làm khi bạn không ngồi đó, gồm loop, việc Kanban, nhắc hẹn, tự học, tiêu hoá nguồn.
- **Mức nghĩ** (Effort, mức suy nghĩ): model nghĩ kỹ cỡ nào trước khi trả lời. Mỗi thẻ nhà cung cấp có mức riêng, model việc nền cũng có mức riêng.

Điều quan trọng nhất: **đổi model KHÔNG làm Naota mất chức năng.** Nhà cung cấp nào cũng được cấp cùng một bộ đồ nghề qua trung tâm kết nối (MCP Hub) của Naota: gọi các kết nối đã nối, đọc và ghi file trong brain, chạy skill, giao việc Kanban (tool `naota_task`), tạo agent, workflow, loop, nhắc hẹn (tool `naota_schedule`).

Mỗi đường gọi được gì (cột cuối là **Chạy lệnh máy (Bash)**):

- **Qua Claude Code** (nhà Claude Code): MCP gốc và skill gốc. Chạy lệnh máy: **có**.
- **Qua Codex** (nhà OpenAI OAuth, tức ChatGPT): MCP qua hub (cả kết nối trên máy như Zalo, Webcake), cộng kho MCP GỐC của Codex (server bạn tự thêm bằng `codex mcp add`), và skill qua router (`naota_use_skill` hoặc đọc file trong `skills/`). Chạy lệnh máy: **có**.
- **Qua Antigravity CLI** (nhà Google Antigravity CLI, lệnh `agy`): MCP qua hub (ghi vào `~/.gemini/config/mcp_config.json`, xem B1b) và skill qua router. Chạy lệnh máy: **có**.
- **Gọi API thẳng**: OpenRouter, OpenAI (API), Anthropic (API), Google Gemini (API) (trang Kết nối dữ liệu cũng thôi báo nhầm), Groq (API), DeepSeek (API), Ollama Cloud. Tất cả có MCP qua hub, tool file của vault và skill qua router. Chạy lệnh máy: không.

### Engine API thiếu đúng bốn thứ

Bản cũ của trang này ghi khác biệt chỉ nằm ở chuyện chạy lệnh máy. Nói vậy gọn nhưng sai. Danh sách thật:

- **Lệnh máy (Bash)**: chạy lệnh trên máy chủ.
- **WebFetch và WebSearch**: tự mở một địa chỉ lạ ra đọc, tự tra web. Engine API muốn lấy dữ liệu bên ngoài thì phải đi qua một MCP đã nối.
- **Task**: sinh agent con chạy song song trong cùng một lượt.
- **Nối lại phiên cũ của CLI**: engine API dựng lại ngữ cảnh mỗi lượt.

Engine API còn một giới hạn thực tế: mỗi lượt có **trần số vòng gọi tool** (vượt thì dừng và báo). Câu trả lời vẫn hiện dần từng chữ như engine CLI, kể cả khi lượt đó **có gọi tool**.

Ngoài mấy thứ trên, mọi năng lực đều như nhau: gọi mọi MCP đã nối, đọc và ghi file trong brain, đọc file bạn vừa đính kèm hay dán vào khung chat, chạy skill, giao việc Kanban, tạo loop và nhắc hẹn, tạo agent, workflow, skill (chúng chỉ là file `.md` trong vault), tạo ảnh, dùng tool của plugin.

> **Đọc file đính kèm trên engine API.** Trước đây `naota_read_file` chỉ thấy được bên trong brain, mà file bạn kéo thả hay dán vào khung chat lại nằm ở `.staging` bên ngoài, nên engine API báo lỗi rồi bảo bạn tự chép file vào thư mục Brain. Nay tool đó nhận cả đường dẫn của file vừa đính kèm. Vẫn CHỈ đúng thư mục nhận file đó và CHỈ để đọc: quyền ghi vẫn khoá trong brain, và chatbot nói chuyện với khách của bạn không thấy những file này.

> **Giao việc Kanban từ engine API.** Trước đây chỉ có một đường là `POST /kanban/task`, mà muốn gọi nó thì phải có Bash và curl, nên chỉ Claude Code với Codex làm được, dù tài liệu vẫn hứa bộ não nào cũng làm được. Nay có tool `naota_task` đi qua hub, nên lời hứa đó đã thành thật.

Nói gọn: **năng lực nằm ở Naota, không nằm ở model.** Ba engine CLI (**Claude Code** với gói Claude, **Codex** với gói ChatGPT, **Antigravity CLI** với gói Google) dùng chính gói thuê bao bạn đang trả và chạy thêm được lệnh máy. Các nhà API chỉ cần một API key và làm được mọi thứ còn lại, kể cả điều phối việc, tạo loop, chạy skill. Agent trong Workflow cũng chọn được model theo nhà cung cấp, xem [Agents & Workflows](07-agents-va-workflows.md).

## Mở ở đâu

1. Mở dashboard Naota (mặc định ở cổng `7777`).
2. Trên thanh bên trái, ở nhóm **Cấu hình**, bấm mục **Chọn Models**.
3. Tab **Model trên mạng** có 2 khối theo thứ tự: **◆ Dùng theo thứ tự** ("các nhà cung cấp bạn đã đăng nhập · thẻ trên cùng là model chính") và **◆ Model chạy ngầm** ("loop · việc Kanban · nhắc hẹn · tự học"). Cuối trang là nút **Thêm nhà cung cấp khác**, bấm vào mới hiện các nhà chưa kết nối. Lần đầu vào, khi chưa có nhà nào đăng nhập, nút này lên **trên cùng** và danh sách các nhà mở sẵn để bắt đầu ngay. Mỗi khối có nút (i) cạnh tên, bấm để đọc giải thích ngắn.

> **Trang Models đã gọn hơn.** Trước đây trang có 4 khối (**◆ Main Model**, **◆ Providers**, **◆ Model việc nền**, **◆ Suy nghĩ**) cộng một ô Model Telegram. Nay Main Model và Providers gộp thành **Dùng theo thứ tự**, mức Suy nghĩ chung được thay bằng chip **Mức nghĩ** trên từng thẻ, còn Telegram đi theo MAIN (muốn ghim model cho riêng một cuộc trò chuyện thì dùng `/model`, xem [Telegram](11-telegram.md)).

## Các nhà cung cấp có sẵn

Nhà **đã kết nối** nằm trong khối **Dùng theo thứ tự** theo thứ tự bạn xếp. Nhà **chưa kết nối** được giấu đi cho đỡ rối: chúng nằm sau nút **Thêm nhà cung cấp khác** ở cuối trang (kèm tên vài nhà đang chờ), bấm vào là hiện thẻ của chúng kèm form đăng nhập hay ô dán key như thường. Kết nối xong, nhà đó vào **cuối** Dùng theo thứ tự.

- **Claude Code**: bấm **Nối Claude** để lấy token dài hạn của gói Claude (dùng 1 năm), không cần key. Đủ MCP, skill, tool máy. Thường là thẻ MAIN mặc định.
- **OpenAI OAuth (ChatGPT)**: đăng nhập gói ChatGPT bằng device code. Chạy qua Codex, nối các kết nối qua hub và dùng skill qua router.
- **xAI Grok Build CLI**: đăng nhập **ngay trên trang Models** (device code), không cần key. Dùng gói **SuperGrok / X Premium+** sẵn có, chạy qua lệnh `grok`. Đủ MCP, skill, tool máy, nối lại được mạch hội thoại. Đây là thẻ CLI **duy nhất đăng nhập được khi Naota chạy trên VPS**, xem [B1a](#b1a-kết-nối-grok-build-cli-dùng-gói-supergrok--x-premium).
- **Google Antigravity CLI**: gõ `agy` **một lần trong terminal**, không cần key. Là bản Google chỉ định thay Gemini CLI, chạy qua lệnh `agy`. Đủ MCP, skill, tool máy, và chọn được **đúng dàn model của Antigravity IDE** (có cả model không phải của Google).
- **OpenRouter**: dán API key. Nhiều model một chỗ; MCP, tool file, skill đi qua hub.
- **Anthropic (API)**: dán API key. MCP, tool file, skill qua hub (từ bản 0.9).
- **OpenAI (ChatGPT API)**: dán API key. MCP, tool file, skill qua hub.
- **Google Gemini (API)**: dán API key. MCP, tool file, skill qua hub.
- **Groq (API)**: dán API key. MCP, tool file, skill qua hub. Trả lời rất nhanh, hợp làm model việc nền. Key này còn mở khoá **ra lệnh bằng ghi âm trên Telegram và Zalo** (Whisper nghe giọng thành chữ), xem [Telegram](11-telegram.md) và [Kênh Zalo Bot](26-kenh-zalo-bot.md); chỉ cần nối key, không bắt buộc đổi model chính sang Groq.
- **DeepSeek (API)**: dán API key lấy ở platform.deepseek.com. MCP, tool file, skill qua hub. Có model `deepseek-flash` (rẻ, nhận ảnh) và `deepseek-v4-pro`. Để **Mức nghĩ** ở **Không nghĩ** thì DeepSeek trả lời thẳng; bật lên thì nó nghĩ trước, và nếu cuộc trò chuyện cũ không hợp với chế độ đó thì Naota tự trả lời ở chế độ thường kèm một dòng báo.
- **Ollama Cloud**: dán API key lấy ở ollama.com. MCP, tool file, skill qua hub. Là các model mã nguồn mở cỡ lớn (gpt-oss, qwen3-coder, deepseek) chạy trên máy chủ của Ollama.

Mỗi thẻ nhà cung cấp có trạng thái **● Kết nối xong** hoặc **○ Chưa nối**, kèm số model dùng được, và một nhãn cạnh tên cho biết thẻ chạy bằng gì: **Dùng gói Claude**, **Dùng gói ChatGPT**, **Dùng gói xAI**, **Dùng gói Google** (biết tên gói thì ghi tên gói), còn nhà API ghi số key, ví dụ **2 khoá**. Trong Dùng theo thứ tự, thẻ trên cùng có nhãn **Chính**, các thẻ sau ghi **Thay thế 1**, **Thay thế 2**... (xem mục D).

> Nhãn của các nhà API trước đây ghi **chat**, làm nhiều người tưởng chúng chỉ biết chat suông. Sai: chúng gọi các kết nối, đọc ghi brain và chạy skill y như hai engine CLI. Nay nhãn chỉ ghi thẻ chạy bằng gói hay bằng key.

## Làm từng bước

### A. Nối Claude Code (lựa chọn mặc định)

Đây là engine mặc định: dùng được toàn bộ công cụ, skill, bộ nhớ, và chạy thêm được lệnh máy. Không bắt buộc: không có gói Claude thì bỏ qua mục này, xuống thẳng mục B (ChatGPT) hoặc C (API key). Naota vẫn đủ chức năng như nhau, chỉ thiếu phần lệnh máy khi đi bằng API key.

Bấm **Nối Claude** là Naota làm **2 bước nối tiếp**:

- **Bước 1, đăng nhập claude.ai đầy đủ** (`claude auth login`). Claude Code chạy bằng phiên này, và phiên mang theo Gmail, Lịch, Drive... mà bạn đã thêm trên claude.ai.
- **Bước 2: token dài hạn để dự phòng** (`claude setup-token`). Phiên đăng nhập có thể hết hạn giữa chừng, báo đã hết thời hạn và không gia hạn được. Khi đó Naota tự chuyển sang token, bot và việc nền không bị dừng.

Không gộp thành một lần đăng nhập được, vì Anthropic chỉ cho token dài hạn quyền chat, không mang theo được kết nối claude.ai. Tới bước 2 thì claude.ai đã đăng nhập sẵn, chỉ cần bấm **Authorize** rồi dán mã. Trên **Mac** (phiên đăng nhập nằm trong Keychain, Naota không đọc được), thẻ chỉ có một đường là token, như trước. Trên **Windows**, **Nối Claude** chỉ là bước 1 đăng nhập claude.ai đầy đủ, không có bước 2 vì Windows không tự chạy được `setup-token`; token dự phòng thì tự lấy bằng lệnh rồi bấm **Dán mã token** (xem dưới).

**Claude Code cũ được tự cập nhật lúc đăng nhập.** Đăng nhập trên thẻ cần Claude Code bản **2.1.126** trở lên (bản đầu tiên nhận mã dán vào khi đăng nhập). Máy còn bản cũ hơn thì thẻ hiện dòng vàng "Claude Code ... của bạn cũ quá", và bấm **Nối Claude** là Naota chạy `claude update` trước (1 tới 2 phút) rồi mới đưa link, dù công tắc **Tự cập nhật Claude Code mỗi ngày** đang tắt. Việc cập nhật chạy nền, thẻ tự hỏi lại vài giây một lần nên không bị đứt giữa chừng. Không cập nhật được (Claude Code cài bằng Homebrew, npm thiếu quyền, máy đặt `NAOTA_CLAUDE_AUTO_UPDATE=0`) thì phần đăng nhập claude.ai dừng lại và thẻ ghi đúng lệnh cần gõ; riêng phần lấy token dài hạn vẫn chạy tiếp, vì `setup-token` dùng được trên bản cũ.

1. Vào **Models**, tìm thẻ **Claude Code** (chưa kết nối thì nó nằm sau nút **Thêm nhà cung cấp khác** ở cuối trang).
2. Chưa kết nối thì thẻ báo **○ Chưa vào tài khoản**, có ô **Tên tài khoản** và các nút **Nối Claude**, **Dán mã token**, **↻ Kiểm lại**. Máy chạy Naota chưa có lệnh `claude` thì thẻ báo **○ Máy chưa có Claude Code**, hiện khung hướng dẫn cài (bản Docker: Naota tự cài Claude Code từ nguồn chính thức của Anthropic lúc khởi động, thẻ báo đang cài; cài không xong thì thẻ đưa một lệnh để chép; bản cài tay: một lệnh để chép) và chỉ có nút **↻ Kiểm lại**.
3. Đặt một cái tên ở ô **Tên tài khoản** (ví dụ "Gmail công việc") để về sau khỏi lẫn, rồi bấm **Nối Claude**. Thẻ hiện "**Bước 1/2: vào tài khoản claude.ai**" kèm đường link.
4. Mở link đó, đăng nhập tài khoản claude.ai của bạn.
5. Trang có hiện **một mã** thì dán mã vào ô "Mã nhận được dán vào đây" rồi bấm **Gửi mã**. Trên máy có trình duyệt, trang có thể không hiện mã: cứ quay lại Naota, thẻ tự chuyển sau vài giây. Mã bị từ chối thì bấm **Xin link mới** để làm lại.
6. Thẻ tự chuyển qua "**Bước 2/2: token dự phòng, hạn 1 năm**" kèm link mới. Mở link, bấm **Authorize**, rồi dán mã giống bước 5. Để làm sau thì bấm **Lúc khác**.
7. Xong thì Naota lưu token (đã mã hoá). Thẻ đổi sang **● Kết nối xong**, bên dưới có dòng **Mã ••••** kèm bốn ký tự cuối của token và dòng **Kết nối claude.ai đang bật**.

Bấm **Lúc khác** ở bước 2 thì Claude Code vẫn chạy, nhưng thẻ hiện dòng vàng **Chưa có token dự phòng** kèm nút **Lấy token phụ**, và chừng 15 tới 25 phút sau Naota nhắc một lần trong chuông. Bước 1 hỏng (không lấy được link, phiên kết thúc, mã bị từ chối) thì cạnh lời báo lỗi có nút **Chuyển qua dùng token**: Claude Code chạy bằng token, chỉ thiếu kết nối claude.ai. Trên Mac, các bước 3 tới 7 chỉ có phần token: thẻ hiện "**1)** Cần token? Bấm link này, vào tài khoản claude.ai là có:". Trên Windows chỉ có bước 1, không có dòng "Bước 1/2".

Đã kết nối bằng token thì thẻ có các nút **Làm token mới**, **Dán mã token** và **Gỡ**. Bấm **Gỡ** là ngắt kết nối và Naota quên luôn token. Nút **↻ Kiểm lại** chỉ có khi chưa kết nối, dùng khi bạn vừa làm gì đó trong terminal và muốn Naota xem lại.

**Dán token làm ở chỗ khác.** Nút nhỏ **Dán mã token** nhận một token bạn đã tạo bằng lệnh `claude setup-token` trên bất kỳ máy nào (token bắt đầu bằng `sk-ant-oat01-`). Dán vào ô rồi bấm **Lưu mã token**. Trên **Windows** Naota không tự lấy được token: mở PowerShell trên chính máy đó, gõ `claude setup-token`, bấm **Authorize** trên trang vừa mở, chép token lệnh in ra rồi bấm **Dán mã token** trên thẻ. (Trước 30/11/2026 thẻ trên Windows vẫn có nút Nối Claude chạy `setup-token`, bấm vào chỉ báo "Máy này không chạy được bước lấy token tự động". Nay nút đó là đăng nhập claude.ai.)

**Token dùng được 1 năm.** Anthropic cho mỗi token chạy một năm, Naota không đổi được. Thẻ hiện ngày hết hạn và số ngày còn lại, chuyển vàng trong hai tuần cuối, và từ một tuần trước Naota để một thông báo mỗi ngày trong chuông. Bấm **Làm token mới** trên thẻ, đăng nhập claude.ai thêm một lần là có thêm một năm. Token vẫn chạy bằng gói Claude của bạn, nên lưu ý về chạy nền trên gói vẫn giữ nguyên.

**Máy còn chạy bằng đăng nhập kiểu cũ.** Máy đăng nhập trước đợt thay đổi này vẫn chạy bình thường cho tới khi phiên đó hết hạn. Thẻ của máy đó hiện **● Kết nối xong** kèm nút **Đổi sang token dùng lâu**: bấm vào là đi đúng các bước link và mã ở trên để lấy token dùng 1 năm.

**Muốn trả tiền theo lượt dùng bằng API key** thì dùng thẻ riêng **Anthropic (API)** (mục C). Thẻ Claude Code không còn lựa chọn **Đang dùng** (gói hay API key). Chỉ máy nào trước đây đặt thẻ Claude chạy bằng API key mới còn thấy lựa chọn cũ đó, để chuyển về gói.

VPS không có màn hình cũng làm được theo cách này. Gõ `claude auth login --claudeai` trong terminal vẫn là một đường lui, có điều đó là kiểu đăng nhập cũ, dễ hết hạn giữa chừng.

### B. Nối ChatGPT bằng gói thuê bao

Dùng gói ChatGPT Plus hay Pro của bạn thay cho API key. Cách này chạy qua Codex, và Naota tự đưa các kết nối của bạn (ví dụ phần mềm bán hàng) sang Codex để ChatGPT cũng gọi được công cụ.

Thẻ **OpenAI OAuth (ChatGPT)** khi chưa kết nối có **hai** nút, ứng với hai đường đăng nhập.

**Đường 1, nút "Đăng nhập bằng ChatGPT" (device code, hợp với hầu hết mọi người):**

1. Bấm **Đăng nhập bằng ChatGPT**. Naota mở trang xác thực của OpenAI và hiện một dòng dạng "Mở &lt;đường link&gt; · nhập mã **XXXX-XXXX** - đang chờ…".
2. Ở trang vừa mở, gõ đúng mã đó.
3. Naota tự chờ và kiểm. Xong thì hiện **✓ Đã kết nối!**, thẻ đổi sang **● Kết nối xong** kèm gói tài khoản.
4. Naota chờ tối đa chừng 16 phút rồi bỏ cuộc với dòng "Đã hết hạn, bạn thử lại." Khi đó bấm **Đăng nhập bằng ChatGPT** lại để lấy mã mới.

**Đường 2, nút "Dùng trình duyệt" (khi workspace của bạn CHẶN device code):**

Có workspace ChatGPT tắt đường device code, bấm nút thứ nhất là báo lỗi. Đừng tưởng hỏng, dùng nút này:

1. Bấm **Dùng trình duyệt**. Naota mở trang đăng nhập ChatGPT ở tab mới.
2. Đăng nhập xong, trình duyệt nhảy sang một địa chỉ **localhost** và rất có thể **báo không tải được trang, chuyện này bình thường**, vì Naota không thật sự mở cổng đó.
3. **Chép nguyên đường dẫn trên thanh địa chỉ** (dạng `http://localhost:1455/auth/callback?code=…`), dán vào ô trong Naota, bấm **Đồng ý**.
4. Naota tách mã trong đường dẫn ra và đổi lấy token. Xong thì hiện **✓ Đã kết nối!**.

Vì chỉ cần dán lại đường dẫn nên đường này chạy được cả khi Naota nằm trên VPS còn trình duyệt ở máy bạn.

Kết nối xong, thẻ ChatGPT vào cuối **Dùng theo thứ tự**. Muốn chat bằng nó thì kéo thẻ lên đầu (hoặc bấm **⇅ Đổi chỗ**) cho nó thành MAIN, rồi chọn model bằng chip model trên thẻ (xem mục D).

Muốn ngắt: bấm **Gỡ** trên thẻ. ChatGPT rời Dùng theo thứ tự; nếu nó đang là MAIN thì thẻ kế tiếp lên làm MAIN để chat không bị đứt.

Lưu ý: đây là kênh thử nghiệm (chạy nền Codex). Cần ổn định nhất thì dùng Claude Code hoặc OpenRouter.

### B1a. Kết nối Grok Build CLI (dùng gói SuperGrok / X Premium+)

Đây là đường **xAI** chạy bằng gói bạn đang trả tiền, không phải mua API key riêng. Khác lớn nhất so với hai thẻ CLI của Google: **đăng nhập xong ngay trên trang Models**, kể cả khi Naota chạy trên VPS không có trình duyệt.

1. Cài CLI một lần trên máy chạy Naota:
   - Linux, macOS: `curl -fsSL https://x.ai/cli/install.sh | bash`
   - Trên Windows, mở PowerShell rồi chạy `irm https://x.ai/cli/install.ps1 | iex`
   - Bản Docker: **bỏ qua bước này**, Naota tự cài lúc khởi động. Đang cài thì thẻ hiện "Naota đang tự cài"; chừng một phút sau bấm **Kiểm lại**.
2. Vào **Models**, bấm **Thêm nhà cung cấp khác** ở cuối trang, tìm thẻ **xAI Grok Build CLI**, bấm **Vào**. Thẻ hiện một link và một mã. Mở link trên máy bạn (điện thoại cũng được), gõ mã, xác nhận. Thẻ tự đổi sang **● Đăng nhập rồi**, không phải bấm thêm gì.
3. Thẻ vừa đăng nhập vào cuối **Dùng theo thứ tự**. Kéo nó lên đầu (hoặc bấm **⇅ Đổi chỗ**) cho nó thành MAIN, rồi chọn model bằng chip model trên thẻ.

**Cần gói gì:** Grok Build đi kèm **SuperGrok** hoặc **X Premium+**. Chỉ có API key `XAI_API_KEY` thì CLI vẫn chạy về mặt kỹ thuật, nhưng quyền dùng Grok Build gắn vào GÓI chứ không gắn vào key. Thẻ báo *"Tài khoản đăng nhập không có quyền dùng Grok Build"* tức là chuyện gói, không phải cấu hình sai. Bấm **Kiểm lại** là biết chắc: nút này chạy thử một lượt chat thật chứ không chỉ xem file.

**Chạy nền cả ngày đêm bằng gói cá nhân:** xAI chưa nói rõ chuyện này, nên rủi ro giống y như lời cảnh báo cho gói Anthropic. Muốn yên tâm thì trỏ model việc nền sang một nhà API.

Mấy điều nên biết:

- **Tool của Naota được nối vào `<brain>/.grok/config.toml`**, mục `[mcp_servers.naota]`. Grok đọc cấu hình theo **thư mục làm việc**, mà Naota luôn chạy nó với thư mục làm việc là gốc brain, nên mỗi brain một hub riêng, và Naota **không đụng vào `~/.grok/config.toml`** riêng của bạn. Kiểm trong 10 giây: bấm **Kiểm lại** trên thẻ; nó ghi lại cấu hình rồi **đọc lại đúng file đó**, và báo *tool của Naota đã đấu*, *chưa đấu được tool của Naota* hoặc *trung tâm kết nối đang tắt*.
- **File `config.toml` của bạn không bị ghi đè hỏng.** Naota giữ nguyên mọi mục khác trong file (`[models]`, `[tools]`...). File đang lỗi cú pháp tới mức Naota không đọc được thì Naota **không ghi đè**: thà chạy thiếu tool còn hơn xoá mất cấu hình của bạn; lúc đó thẻ báo "chưa đấu được tool của Naota" chứ không báo xanh giả.
- **Nối lại được mạch hội thoại của CLI** (khác thẻ Antigravity). `grok` tự sinh mã phiên rồi phát ra trong luồng sự kiện, Naota chỉ đọc lại mã đó chứ không tự đặt, nên không có chuyện lưu nhầm rồi lượt sau nối vào một mạch không có thật. Mạch dài quá ngưỡng thì Naota tự mở mạch mới và mồi lại bằng lịch sử đã lưu.
- **Naota ĐO các cờ của bản CLI đang cài, không đoán.** Trước mỗi lượt nó hỏi `grok --help` (nhớ trong 5 phút) rồi chỉ truyền những cờ mà chương trình tự khai. Bản cũ thiếu cờ nào thì chỉ mất đúng tính năng đó, không làm hỏng cả lượt chat vì "unknown flag".
- **Prompt đi qua file, không đi qua dòng lệnh** (`--prompt-file`), cùng lý do với thẻ Antigravity: Windows giới hạn cả dòng lệnh ở 32767 ký tự, mà system prompt của Naota đã hơn 36.000.
- Danh sách model hỏi thẳng CLI, Naota không giữ bảng chép tay, nên xAI đổi tên model thì bảng chọn cũng không bị cũ.
- **Naota tắt bộ tự cập nhật của CLI** ở mọi lượt (cờ `--no-auto-update` khi bản CLI có, và luôn đặt biến `GROK_DISABLE_AUTOUPDATER=1`). Lý do: Naota chạy `grok` không giao diện trên VPS và trong container; để nó tự tải bản mới giữa lượt thì nó in thêm chữ vào luồng kết quả làm hỏng câu trả lời, hoặc ghi vào chỗ chỉ đọc rồi chết. Muốn nó tự cập nhật thì tự đặt `GROK_DISABLE_AUTOUPDATER=0`, Naota tôn trọng giá trị bạn đặt. Nâng cấp tay lúc nào cũng được: `grok update`.
- Mỗi lượt **không bị giới hạn thời gian** (bấm Dừng để cắt); muốn có trần thì đặt biến môi trường `NAOTA_GROK_TIMEOUT` (tính bằng giây). Chương trình nằm ở chỗ lạ thì trỏ bằng `NAOTA_GROK_BIN`.

### B1b. Nối Antigravity CLI (chạy bằng gói Google của bạn)

Đây là đường **Google chỉ định** sau khi họ cắt Gemini CLI với tài khoản cá nhân (18/06/2026), và Naota đã gỡ hẳn engine Gemini CLI. Lợi lớn nhất: bạn chọn được **đúng dàn model đang có trong Antigravity IDE**, kể cả model không phải của Google.

1. Cài CLI một lần trên máy chạy Naota:
   - Linux, macOS: `curl -fsSL https://antigravity.google/cli/install.sh | bash`
   - Trên Windows, mở PowerShell rồi chạy `irm https://antigravity.google/cli/install.ps1 | iex`
   - Bản Docker: **bỏ qua bước này**, Naota tự cài lúc khởi động. Đang cài thì thẻ hiện "Naota đang tự cài"; chừng một phút sau bấm **Kiểm lại**.
2. Gõ `agy` một lần **trong terminal của máy chạy Naota** (chắc nhất là trang **Dòng lệnh** trong Naota, vì nó chạy đúng user của Naota). Máy để bàn có màn hình thì nó tự mở trình duyệt. Máy chủ không màn hình (VPS, Docker, kể cả Docker trên chính máy Mac của bạn) thì nó in ra một link: mở link đó bằng trình duyệt trên máy bạn, đăng nhập Google xong thì trình duyệt nhảy sang một địa chỉ `http://localhost:...` và **báo không mở được, đó là đúng bước**. Chép nguyên địa chỉ trên thanh URL, dán ngược vào terminal rồi Enter. Phiên được lưu trong keyring của hệ điều hành nên chỉ phải làm một lần.

   > Vì sao phải dán tay: `agy` nhận mã về qua một cổng loopback trên chính máy chạy nó. Trình duyệt của bạn ở máy khác nên không với tới cổng đó. Terminal của Naota tự khai đây là phiên từ xa (`SSH_CONNECTION`) để `agy` hỏi chỗ dán thay vì nằm chờ im lặng. Bản `agy` cũ không hỏi thì mở thêm một phiên terminal và chạy `curl "<địa chỉ localhost vừa chép>"` là xong. Cách bố trí lạ (X11 forwarding, máy để bàn có màn hình) muốn tắt hành vi này thì đặt `NAOTA_TERMINAL_REMOTE=0`.
3. Trở lại trang **Models**, bấm **Thêm nhà cung cấp khác** ở cuối trang, tìm thẻ **Google Antigravity CLI** rồi bấm **Kiểm lại** (nút này chạy thử một lượt chat thật). Thẻ đổi sang **● Đăng nhập rồi**.
4. Thẻ vừa đăng nhập vào cuối **Dùng theo thứ tự**. Kéo nó lên đầu (hoặc bấm **⇅ Đổi chỗ**) cho nó thành MAIN, rồi chọn model bằng chip model trên thẻ.

Danh sách model **hỏi thẳng `agy models`**, Naota không giữ bảng chép tay, nên tài khoản bạn được cấp model nào thì thấy đúng model đó, và Google đổi tên model thì bảng chọn cũng không cũ. Model mới chỉ hiện khi chính `agy` đã lên bản biết model đó, nên Naota tự chạy `agy update` mỗi ngày một lần, cả trong bản Docker (tắt bằng biến môi trường `NAOTA_AGY_AUTO_UPDATE=0`). `agy` đã mới nhất mà vẫn không thấy một model thì tài khoản Google của bạn chưa được cấp model đó.

**Rủi ro tài khoản, đọc trước khi dùng.** FAQ của Google cho gói cá nhân ghi rằng bọc `agy` trong ứng dụng khác và tự xoay vòng tài khoản là không được hỗ trợ. Naota chạy đúng chương trình `agy` chính chủ và không đụng vào token, nhưng vẫn gọi nó ngầm (loop, việc Kanban, nhóm, chatbot khách), nên cách dùng này nằm ở vùng chưa rõ ràng. Tài khoản bị gắn cờ thì mất quyền dùng Antigravity cùng Gemini CLI và Gemini Code Assist, kháng nghị qua form trong email Google gửi; vi phạm lần hai thì bị khoá hẳn. Muốn chắc ăn: cho việc nền và chatbot khách chạy bằng API key (**Google Gemini (API)** hoặc **OpenRouter**), và nếu thêm tài khoản Google phụ (mục D1) thì đừng dùng tài khoản chính.

Mấy điều nói trước cho khỏi hiểu nhầm:

- **Đăng nhập làm trong terminal, dashboard không có nút.** Bản cũ từng dựng một luồng đăng nhập ngay trên trang: Naota mở `agy` trong một terminal giả rồi đứng giữa chuyển thư cho nó và trình duyệt của bạn. Trên Linux thì chạy, nhưng thứ hiện trên trang là một ô terminal bấm vào không ăn, rốt cuộc vẫn phải mở terminal thật; còn Windows không có pseudo-terminal nên chưa từng dùng được. Người dùng `agy` vốn quen terminal, nên gõ một lệnh gọn hơn nhiều so với một luồng giao diện nửa vời. Đổi lại, Naota không giữ token của ai: token nằm trong keyring hệ điều hành.
- **Mức Chỉ đọc ở đây lỏng hơn.** Bên Grok Build, mức `suggest` đi thẳng xuống cờ `--deny` nên chính CLI chặn. `agy` không có nấc tương đương, nên Naota siết bằng `--sandbox` cộng lời dặn trong system prompt. Rào về tiền, đơn hàng, đăng bài vẫn nằm ở MCP Hub như mọi engine.
- **Mức `auto` KHÔNG kèm `--sandbox`.** Đo trên agy 1.2.7: `--sandbox` đi chung với `--dangerously-skip-permissions` làm tool shell của agy chạy như việc nền rồi bị chính agy huỷ sau 5 giây khi thoát chế độ in một lượt, nên việc Kanban, Loop ở mức auto không đọc thư mục hay ghi file được mà không ra một dòng lỗi nào. Bỏ cờ này không mất lớp phòng vệ nào, vì rào hành động ra ngoài nằm ở MCP Hub.
- **Mạch hội thoại của CLI chưa được nối lại.** Lượt nào cũng mở mạch mới và mồi lại bằng lịch sử đã lưu: **ngữ cảnh không mất**, chỉ tốn token hơn.
- Naota không tự cài `agy` lúc cài đặt (khác ba engine npm): trình cài của Google là một script tải về chạy thẳng, nên để bạn tự chạy khi muốn.
- **Trên Windows, prompt không còn đi qua dòng lệnh** (đã sửa). Windows giới hạn cả dòng lệnh ở 32767 ký tự, mà riêng system prompt của Naota trên một brain trống đã hơn 36.000. Tức là bộ não này từng chết hẳn trên Windows, mà câu báo lỗi lại đổ cho "hội thoại quá dài", nên mở chat mới bao nhiêu lần cũng không thoát.
- **Naota ĐO xem bản `agy` của bạn nhận prompt kiểu nào, không đoán.** Bài học này phải trả giá hai lần: bản cũ suy cú pháp từ tài liệu chính chủ (CHANGELOG 1.1.1 nói `agy` đọc stdin khi prompt không đi qua cờ) rồi gửi `--print ""`, và `agy` thật trả về `Error: empty prompt` vì nó kiểm giá trị cờ trước khi nhìn tới stdin. Tài liệu đúng về nguyên lý, sai về cú pháp. Nay lần chạy đầu Naota thử ba cách đưa vào stdin bằng một prompt tí hon có mã riêng; cách nào vọng mã về thì dùng cách đó và nhớ cho các lần sau. Không cách nào ăn thì Naota ghi ngữ cảnh ra file và bảo model tự đọc; model không đọc được thì nó nói thẳng chứ không lặng lẽ trả lời thiếu luật.
- **Tool của Naota được nối vào đâu, và vì sao chỗ đó** (đã sửa). Chỗ này sai ba bản liền mà không bản nào lộ, vì hỏng kiểu này không có câu lỗi nào: `agy` vẫn chạy, vẫn trả lời trôi chảy, chỉ là không có một tool nào của Naota (không MCP, không Kanban, không skill). Có hai lỗi chồng lên nhau:
  - **Sai tên trường.** Naota ghi `httpUrl`, đó là schema của Gemini CLI (engine đã gỡ) chép nguyên sang. `agy` đọc `serverUrl` (tài liệu chuyển đổi của Google nói thẳng trường `url` đã đổi tên thành `serverUrl`). Mục không có trường nào nó hiểu thì server không có địa chỉ, và nó bỏ qua trong im lặng.
  - **Sai chỗ đặt.** Naota ghi vào trong brain. `agy` nạp MCP từ cấu hình **tầng HOME**: `~/.gemini/config/mcp_config.json` (hiện hành, dùng chung với Antigravity 2.0 và IDE) và `~/.gemini/antigravity-cli/mcp_config.json` (đường cũ). Tầng workspace `<brain>/.agents/mcp_config.json` có thật trong tài liệu, nhưng issue #60 của chính repo `antigravity-cli` ghi nhận CLI **tìm thấy rồi bỏ qua** `mcpServers` trong đó. Nay Naota ghi cả hai tầng: HOME để chạy được ngay, workspace để bản nào vá xong issue đó thì tự có cách ly theo brain.

  Hệ quả cần biết: file HOME là **của bạn** và dùng chung với Antigravity IDE, nên IDE cũng sẽ thấy tool của Naota; và hai brain chạy `agy` cùng lúc thì brain sau ghi đè brain trước. Không muốn Naota đụng vào HOME thì đặt `NAOTA_AGY_MCP_HOME=0` (khi đó chỉ còn đường workspace, tức chỉ chạy trên bản `agy` đã vá issue #60). Muốn chỉ định file khác thì đặt `NAOTA_AGY_MCP_CONFIG=/đường/dẫn/mcp_config.json`. Bản `agy` của bạn từ chối cấu hình vì có khoá lạ thì đặt `NAOTA_AGY_MCP_KEY=serverUrl` (hoặc `=url` cho bản 1.0.x cũ) để Naota chỉ ghi đúng một khoá.

  **Tự kiểm trong 10 giây:** vào **Models**, thẻ **Google Antigravity CLI**, bấm **Kiểm lại**. Nó ghi lại cấu hình rồi đọc lại đúng file đó, và báo một trong ba câu: *tool của Naota đã đấu*, *chưa đấu được tool của Naota*, hoặc *trung tâm kết nối đang tắt*. Muốn xem tận file: `cat ~/.gemini/config/mcp_config.json`, phải thấy một mục tên `naota` có `serverUrl` trỏ về `/hub/mcp`.
- **Dấu tiếng Việt không còn vỡ dọc đường.** Triệu chứng cũ: chữ "gồm" thành `g<?><?>m`, mỗi ký tự tiếng Việt 3 byte thành đúng 3 dấu `<?>`. Đó là dấu hiệu của một bên đọc cắt mẩu dữ liệu giữa một ký tự rồi giải mã từng mẩu rời. Đã đo và loại trừ phía Naota (bộ đọc của nó giải mã dần, cắt byte giữa ký tự vẫn ghép lại đúng), nên chỗ vỡ nằm ở bộ đọc của `agy`. Naota không vá được CLI, nhưng chỉnh được chỗ mình cắt: nay nó đưa prompt theo từng mẩu kết thúc đúng biên ký tự, nên bên kia đọc kiểu gì cũng không vỡ. Chữ trả về vẫn có ký tự hỏng thì Naota tự đổi sang đường file rồi hỏi lại một lần; vẫn hỏng thì nó nói thẳng là lỗi nằm trong CLI.
- **Model đã kèm sẵn mức nghĩ thì Naota không gửi thêm Độ sâu suy nghĩ.** `agy models` trả về tên kiểu `gemini-3.8-flash-medium`, tức chọn model cũng là chọn mức nghĩ, và `agy` không chịu chạy nếu nhận thêm mức nghĩ lần nữa: `invalid model selection ... conflicts with --effort=high`, thoát mã 1, mất trắng cả lượt chat chứ không phải chậm hay kém. Nay Naota nhận ra loại tên đó và bỏ phần gửi thừa, còn độ sâu bạn chọn thì chuyển thành một câu nhắc trong prompt. Bản `agy` nào từ chối vì lý do khác thì Naota đọc đúng câu lỗi đó rồi chạy lại ngay trong lượt, không kèm cờ.

**Vẫn gặp lỗi trên Windows** thì đặt biến môi trường `NAOTA_AGY_PROMPT_DAI=file` để ép đi thẳng đường file, rồi báo lại giúp kèm câu lỗi `agy` in ra.

### C. Kết nối nhà cung cấp bằng API key (OpenRouter / Anthropic API / OpenAI API / Gemini / Groq / DeepSeek)

1. Vào **Models**, bấm **Thêm nhà cung cấp khác** ở cuối trang, tìm thẻ của nhà đó.
2. Dán API key vào ô có chữ "Kết nối bằng cách dán API key", rồi bấm **Nối vào**.
3. Thẻ chuyển sang **● Kết nối xong** kèm số model, và vào cuối **Dùng theo thứ tự**. Muốn chat bằng nó thì kéo thẻ lên đầu (hoặc bấm **⇅ Đổi chỗ**) cho nó thành MAIN, rồi chọn model bằng chip model trên thẻ.

Ollama Cloud cũng kết nối đúng như vậy, key lấy ở ollama.com.

**Nhiều API key cho một nhà.** Thẻ của nhà API trong Dùng theo thứ tự (OpenRouter, Anthropic API, OpenAI API, Gemini API, Groq, DeepSeek, Ollama Cloud) có một danh sách key đánh số 1, 2, 3...:

- Dòng nào cũng có số thứ tự, tên key, 4 ký tự cuối của key, và một trong ba trạng thái **Dùng được ngay**, **Đang nghỉ**, **Đã hết lượt, HH:MM mở lại**.
- Đổi thứ tự key bằng mũi tên lên, xuống hoặc kéo dòng. Nút **⋯** cuối dòng có **Tắt đi** / **Mở lên**, **Thay key** (dán key mới rồi **Lưu lại**) và **Bỏ đi**.
- **＋ Thêm một key**: đặt tên cho dễ nhớ (ví dụ "Key dự án B"), dán key, bấm **Lưu lại**. Key mới vào cuối danh sách.
- Naota dùng key **từ trên xuống**: key 1 chạy tới khi hết lượt thì sang key 2, key đang nghỉ thì bỏ qua ngay; dùng hết key của nhà này mới sang thẻ kế. Key 1 hồi lượt thì quay lại dùng nó trước.
- Key đang chạy được tô nổi: xanh lá là **Chat dùng cái này**, tím là **Việc nền dùng key này**.
- Dòng trạng thái của thẻ ghi tóm tắt, ví dụ "Đã kết nối · 3 model · 2/2 key còn dùng được".
- Gỡ key cuối cùng là ngắt nhà đó: Naota hỏi lại ("Không còn key nào khác, nên Naota sẽ không dùng nhà cung cấp này nữa."), đồng ý thì thẻ rời Dùng theo thứ tự, và nếu nó đang là MAIN thì thẻ kế lên làm MAIN.

Riêng các cổng bạn tự khai địa chỉ (OpenAI Compatible, Anthropic Compatible, Ollama Local) thì vẫn là form cũ: một địa chỉ, một key (xem C1 và G).

Chỗ lấy key: OpenRouter ở openrouter.ai (một key gọi được rất nhiều model của nhiều hãng), Anthropic (API) ở console.anthropic.com, OpenAI (ChatGPT API) ở platform.openai.com, Google Gemini (API) ở aistudio.google.com (key Gemini API).

### C1. Kết nối Anthropic Compatible (key mua của bên bán lại)

Dùng khi bạn mua key Claude (hay model khác) của một bên bán lại, và bên đó có **cổng chuẩn Anthropic**. Nhiều bên bán có cả cổng OpenAI lẫn cổng Anthropic, và hay nói cổng Anthropic chạy ổn hơn với Claude. Cổng "anthropic" của DeepSeek, Kimi, MiniMax cũng kết nối đúng cách này.

**Xin bên bán 3 thứ** (của cổng ANTHROPIC, không phải cổng OpenAI):

- **Base URL**: địa chỉ bên bán ghi cho `ANTHROPIC_BASE_URL`, ví dụ `https://api.tenbenban.com` hoặc `https://api.tenbenban.com/anthropic`. Lỡ dán cả đuôi `/v1` hay `/v1/messages` cũng không sao, Naota tự cắt.
- **API key**: chuỗi ký tự bên bán đưa, hay mở đầu bằng `sk-`.
- **Tên model**: như `claude-sonnet-4-6`. Hỏi bên bán xem gói của bạn được những model nào, rồi chép y từng chữ.

**Các bước nối:**

1. Vào **Models**, tab **Model trên mạng**, bấm **Thêm nhà cung cấp khác** ở cuối trang, tìm thẻ **Anthropic Compatible**.
2. Điền lần lượt 3 ô: Base URL, tên model (nhiều model thì ngăn bằng dấu phẩy), API key.
3. Bấm **Nối vào**. Naota gửi thử một tin rất ngắn tới bên bán để kiểm, xong thì thẻ hiện **● Kết nối xong** kèm số model.
4. Đặt làm model chính như mục D: thẻ **Anthropic Compatible** vừa vào cuối Dùng theo thứ tự, kéo nó lên đầu (hoặc bấm **⇅ Đổi chỗ**) rồi chọn tên model bằng chip model trên thẻ. Chat thử một câu; dưới câu trả lời có dòng nhỏ "Anthropic Compatible · tên-model" là đã chạy đúng đường.

Naota chỉ lưu khi kiểm thành công, nên thấy báo lỗi tức là chưa lưu gì. Cần ô tên model vì đa số cổng kiểu này không trả danh sách model, Naota không tự biết bên bán có model nào. Cổng nào có danh sách thì Naota tự nạp thêm.

**Bấm Nối vào mà báo lỗi:**

- **API key không hợp lệ (HTTP 401) hoặc (HTTP 403)**: key sai, hết hạn hoặc bị khoá. Chép lại key (đừng thừa dấu cách), hoặc xin bên bán key mới.
- **Cổng này không trả danh sách model**: chưa điền tên model. Điền tên model bên bán đưa rồi bấm Nối vào thêm lần nữa.
- **Không thấy API ở .../v1/messages**: Base URL chưa đúng. Hỏi lại bên bán địa chỉ cổng Anthropic; hay gặp nhất là lấy nhầm địa chỉ cổng OpenAI.
- **Cổng trả HTTP 400 khi thử model ...**: thường là sai tên model, hoặc gói không có model đó. Xem lại chính tả tên model, hoặc hỏi bên bán tên đúng.
- **Không gọi được ...**: máy chạy Naota không tới được địa chỉ đó. Xem lại Base URL, mạng, hoặc hỏi bên bán cổng còn chạy không.

Đã kết nối mà lúc chat báo **429** hay **529** nghĩa là bên bán đang quá tải hoặc bạn hết hạn mức: chờ một lúc rồi thử lại, hoặc hỏi bên bán về hạn mức của gói.

**Thêm vài điều:**

- Đổi key: điền key mới vào ô API key rồi bấm **Lưu lại**. Để trống ô key thì Naota giữ key cũ.
- Thêm bớt model: sửa ô tên model rồi bấm **Lưu lại**.
- Đổi sang Base URL khác thì phải nhập lại key: Naota không bao giờ gửi key cũ sang một địa chỉ mới.
- Thôi dùng: bấm **Gỡ** (xoá cả địa chỉ, key và tên model). Thẻ rời Dùng theo thứ tự; nếu nó đang là MAIN thì thẻ kế lên làm MAIN.
- Naota gửi key theo cả hai kiểu xác thực (`x-api-key` và `Bearer`), nên bên bán đọc kiểu nào cũng nhận.
- Cổng này có đủ MCP, đọc ghi brain, skill, agent, việc nền và chatbot như các engine API khác. Giống mọi engine API, nó không chạy lệnh máy (xem phần "Engine API thiếu đúng bốn thứ").

### D. Dùng theo thứ tự: MAIN và các thẻ dự phòng

Khối **◆ Dùng theo thứ tự** ở đầu tab Model trên mạng chỉ chứa các nhà **đã đăng nhập hay đã kết nối**, xếp thành từng thẻ theo thứ tự dùng:

- **Thẻ trên cùng là MAIN** (nhãn **Chính**): model chat của bạn.
- Các thẻ sau ghi **Thay thế 1**, **Thay thế 2**... MAIN hết lượt, hoặc lỗi trước khi kịp làm gì, thì chat chuyển xuống thẻ kế. Thẻ dự phòng nào đang gánh chat lúc này có nhãn xanh **ĐANG CHẠY**.
- **Đã làm một bước rồi mới lỗi thì không chuyển.** Engine nào đã gọi công cụ (gửi tin, đăng bài, tạo đơn...) rồi mới hỏng thì Naota dừng lại và báo, không chạy lại bước đó ở nhà khác, để không gửi tin hay đăng bài hai lần.
- Việc chuyển sang dự phòng chỉ đổi đường chạy của riêng lượt đó; thứ tự và model bạn đã lưu thì **giữ nguyên**.

**Muốn đổi thứ tự:**

- **Kéo thẻ**: trên máy tính, giữ chuột ở bất kỳ chỗ nào trên phần đầu thẻ rồi kéo. Trên điện thoại, giữ nút 6 chấm ở đầu thẻ, hoặc nhấn giữ thẻ chừng một phần ba giây rồi kéo.
- Hay bấm nút **⇅ Đổi chỗ** ở giữa hai thẻ kề nhau để hai thẻ đổi chỗ.

Thẻ lên đầu là thành MAIN liền, không cần bấm lưu.

**Model và Mức nghĩ riêng của mỗi thẻ.** Thẻ nào cũng có hai chip y như chip dưới khung chat:

- **Chip model** (chấm xanh, tên model, ▾): mở danh sách model của riêng nhà đó, có ô tìm ở trên. Dòng đầu **theo mặc định** nghĩa là dùng model mặc định của nhà; Naota biết đó là model nào thì ghi tên trong ngoặc, ví dụ **theo mặc định (llama-3.3-70b-versatile)**. Thẻ gói (Claude Code, ChatGPT, Grok, Antigravity) chưa đặt model thì do chính CLI tự chọn theo gói, trang ghi **để CLI tự chọn theo gói**. Danh sách nạp từ chính nhà cung cấp, nên mới đổi tên model là thấy ngay.
- **Chip Mức nghĩ** (mức, ▾): bật thanh trượt có 6 nấc **Không nghĩ**, **Nhẹ**, **Vừa**, **Kỹ**, **Rất kỹ**, **Kỹ nhất** (mục F nói rõ).

Mỗi thẻ nhớ model và Mức nghĩ riêng, nên đổi thứ tự không làm mất lựa chọn của thẻ nào. Mức nghĩ của thẻ MAIN chính là mức đang hiện trên chip Mức nghĩ ở khung chat.

**Liên quan tới khung chat.** Chọn model ở chip model dưới khung chat là ghim **cho riêng cuộc chat đang mở**. Model chính, thứ tự các thẻ và các cuộc chat khác giữ nguyên, kể cả khi bạn chọn model của nhà khác. Muốn đổi model chính cho mọi nơi thì kéo thẻ ở trang Models. Danh sách model ở khung chat nay **chỉ có nhà đã kết nối**.

**Thẻ của nhà chạy bằng gói** (Claude Code, ChatGPT, Grok Build, Antigravity) giữ nguyên phần kết nối ngay trong thẻ: các nút **Nối Claude**, **Làm token mới**, **Dán mã token** và **↻ Nâng bản Claude Code** của thẻ Claude, nút **Kiểm lại**, **Gỡ**... như các mục A, B, B1a, B1b. Thẻ ChatGPT, Grok Build và Claude Code nhận được nhiều tài khoản (xem mục D1); Antigravity chỉ nhận thêm tài khoản Google trên máy Linux và có rủi ro riêng (mục D1); thẻ nhà API thì nhận được nhiều key (xem mục C).

Khi chưa nhà nào đăng nhập, khối này ghi "Bạn chưa đăng nhập nhà cung cấp nào. Hãy chọn một nơi bên dưới để bắt đầu."

Telegram cũng đi theo MAIN: đổi MAIN trên web thì các cuộc trò chuyện Telegram đổi theo, trừ cuộc trò chuyện bạn đã tự ghim bằng `/model` (xem [Telegram](11-telegram.md)).

### D1. Nhiều tài khoản cho một gói

Thẻ của ba nhà chạy bằng gói, **ChatGPT (Codex)**, **Grok Build** và **Claude Code**, nhận được nhiều tài khoản. Tài khoản này hết lượt thì Naota chạy tiếp bằng tài khoản kế của cùng gói, rồi mới sang thẻ dự phòng. Thẻ **Antigravity** cũng nhận thêm tài khoản Google, nhưng chỉ trên máy Linux (VPS, Docker) và rủi ro bị khoá cao hơn: đọc phần **Riêng Antigravity** ở cuối mục này trước khi thêm.

**Tài khoản 1** là đăng nhập có sẵn trên máy, đăng nhập bằng chính các nút ở phần trên của thẻ như mục A, B, B1a. Với nó không có gì thay đổi.

**Cách thêm tài khoản.** Thẻ đã đăng nhập và đang ở trong Dùng theo thứ tự thì bên dưới phần đăng nhập có nút **＋ Thêm một tài khoản**:

1. Bấm **＋ Thêm một tài khoản**, gõ tên cho tài khoản (ví dụ "Gói Pro 2" hay "Gói Max 200").
2. Đọc dòng cảnh báo nhẹ: "Một gói gắn nhiều tài khoản thì có nguy cơ bị khoá. Tới giờ Naota chưa ghi nhận người dùng nào gặp. Lỡ bị khoá, bạn vào mục Issues trên GitHub của Naota kể cho nhà phát triển biết."
3. Bấm **Tạo link đăng nhập**, mở link ở máy nào cũng được, và đăng nhập đúng tài khoản muốn thêm.
   - **ChatGPT** và **Grok Build**: thẻ hiện link kèm một mã. Đăng nhập xong là tự xong: trang kiểm mỗi 3 giây, chờ tối đa 15 phút.
   - **Claude Code**: thẻ hiện link. Đăng nhập xong, dán mã hiện ra vào ô trên thẻ rồi bấm **Đồng ý**. Tài khoản phụ cũng nhận **token dài hạn** như tài khoản 1 (Naota chạy `claude setup-token` riêng cho tài khoản đó), nên không bị đăng xuất giữa chừng. Token được lưu mã hoá trong thư mục của tài khoản; Gỡ tài khoản là xoá luôn token. Tài khoản phụ đăng nhập kiểu cũ vẫn chạy tới khi phiên hết hạn; bấm **Vào lại tài khoản** là chuyển sang token.
4. Bấm **Thôi** nếu muốn bỏ một lần đăng nhập đang dở.

**Danh sách Tài khoản.** Từ 2 tài khoản trở lên, thẻ có thêm khối **Các tài khoản** với nút (i):

- Mỗi dòng đánh số 1, 2, 3... kèm trạng thái: **Đã vào tài khoản**, **Chưa vào tài khoản**, **Đang nghỉ**, **Đã hết lượt, HH:MM mở lại** hoặc **Bị khoá, thẻ tạm ngưng**. Tài khoản Claude chạy bằng token có thêm ngày hết hạn và số ngày còn lại; từ một tuần trước, chuông nhắc mỗi ngày một lần, kèm tên tài khoản.
- Tài khoản nào đang chạy việc thì mang nhãn xanh **Chat dùng cái này** hay nhãn tím **Việc nền dùng key này**.
- Đổi thứ tự bằng mũi tên lên, xuống, hoặc kéo dòng.
- Nút **⋯** cuối dòng: **Tắt đi** / **Mở lên**; tài khoản khác tài khoản 1 có thêm **Vào lại tài khoản** và **Bỏ đi**. Gỡ là xoá thư mục đăng nhập của tài khoản đó trên máy này. Tài khoản 1 không gỡ được ở đây.
- Dòng trạng thái của thẻ có thêm cụm "x/y tài khoản còn dùng được".

**Dùng lần lượt ra sao:**

- Đi từ trên xuống: tài khoản nào báo hết lượt thì nghỉ tới giờ mở lại, tài khoản dưới nó chạy thay; có lượt lại thì nó được ưu tiên dùng trước.
- Phải dùng hết tài khoản của một thẻ thì mới sang thẻ kế trong Dùng theo thứ tự. Một thẻ chỉ bị coi là hết lượt khi không tài khoản nào của nó còn chạy được.
- Chat (web và Telegram) và việc nền đều theo cách này (mỗi tài khoản là một nấc dự phòng riêng).
- **Tài khoản bị khoá thì không xoay tiếp.** Khi nhà cung cấp báo đã khoá một tài khoản (câu kiểu "disabled in this account for violation of Terms of Service" hay `account_deactivated`), Naota ngắt **cả thẻ**: không chạy tiếp bằng tài khoản kế của thẻ đó. Chat, chatbot, workflow và việc nền chuyển sang thẻ kế trong Dùng theo thứ tự, chuông báo một lần. Thẻ chạy lại khi bạn **Tắt đi** hoặc **Bỏ đi** tài khoản bị khoá (nút **⋯**), hoặc chọn lại thẻ làm model chính. Việc ngắt được nhớ qua lần khởi động lại. Với ChatGPT, cầu dao này giữ cả những đường gọi thẳng gói ChatGPT ngoài chat: đọc chữ từ giọng nói, xem ảnh, tạo ảnh và cuộc gọi ChatGPT Live. Khi thẻ đang bị ngắt, các đường đó không gọi tài khoản nào của thẻ mà chuyển sang cách kế (tai nghe khác, đường gọi khác) hoặc báo rõ thẻ đang tạm ngắt.

**Bên dưới.** Mỗi tài khoản thêm có thư mục đăng nhập riêng trên máy (trong thư mục trạng thái của Naota: `accounts/<id>/codex`, `accounts/<id>/grok` hoặc `accounts/<id>/claude`), và CLI được trỏ vào đó (`CODEX_HOME`, `GROK_HOME`, `CLAUDE_CONFIG_DIR`). Naota chép cài đặt của tài khoản 1 sang (cấu hình Codex và hồ sơ hub của Naota, `config.toml` của Grok, `settings.json` của Claude); thông tin đăng nhập thì không bao giờ được chép. Các thư mục này chỉ người dùng đang chạy Naota mở được (quyền 700 trên Linux và macOS), và `server/accounts/` không bao giờ vào git.

**Những giới hạn nên biết:**

- Dòng trạng thái ở đầu thẻ cho biết tên, email và gói của **tài khoản đang chạy** (tài khoản đầu tiên vừa bật, vừa đã đăng nhập, vừa không nghỉ). Tài khoản thêm mà CLI của nó chưa ghi lại email hay gói thì dòng đó chỉ hiện tên bạn đặt.
- Đổi tài khoản giữa cuộc trò chuyện thì lượt đó mở một mạch CLI mới, Naota tự nạp lại lịch sử.
- Đồng hồ hạn mức, tạo ảnh, giọng nói và những đường ChatGPT không đi qua Codex CLI vẫn dùng tài khoản 1. Tài khoản 1 đã tắt vì bị khoá thì các đường này vẫn gọi nó và nhận lỗi (đọc chữ từ giọng nói thì chuyển sang tai nghe khác), nhưng không ngắt lại thẻ đang chạy bằng các tài khoản còn lại.
- Antigravity chỉ thêm được tài khoản trên Linux, vì macOS và Windows chỉ giữ một đăng nhập Google trong keyring của máy.
- Máy nào trước đây đặt thẻ Claude Code chạy bằng API key Anthropic thì thẻ đó không có danh sách tài khoản. Muốn dùng nhiều key Anthropic thì thêm vào thẻ **Anthropic (API)** (mục C).
- Trên macOS, một tài khoản Claude được tính là đã đăng nhập khi Naota thấy bước đăng nhập đã xong (token nằm trong Keychain).

**Riêng Antigravity (rủi ro cao hơn).** Tài khoản Google phụ được thêm bằng một lệnh đăng nhập riêng chạy trong trang Dòng lệnh của Naota, và giữ token trong file ở thư mục riêng (`accounts/<id>/agy`). Trước khi thêm, nên biết:

- FAQ của Google cho gói cá nhân ghi rằng tự xoay vòng tài khoản là không được hỗ trợ. Naota vẫn cho xoay vòng, nhưng đó là rủi ro bạn tự chọn.
- Các tài khoản cùng chạy từ một máy, nên một tài khoản bị khoá thì các tài khoản kia dễ bị khoá theo. Vi phạm lần hai thì bị khoá hẳn.
- Chỉ thêm tài khoản Google mà bạn chịu được việc mất quyền dùng Antigravity. Tài khoản chính đang giữ Gmail, Drive, ảnh thì đừng thêm.
- Một tài khoản bị khoá thì Naota tự ngắt cả thẻ Antigravity (cầu dao ở trên), không chạy tiếp bằng tài khoản Google kế. Việc của bạn: gửi kháng nghị theo email của Google, rồi **Tắt đi** hoặc **Bỏ đi** tài khoản bị khoá. Muốn chắc hơn thì tắt luôn các tài khoản Google còn lại và chuyển việc nền sang thẻ API key trước khi mở lại thẻ.

### D2. Hết lượt ngay trong một lượt chat

Đường đang chạy (một tài khoản hay một key) báo hết lượt **trước khi viết chữ nào hay gọi công cụ nào** thì Naota chạy lại ngay đúng câu hỏi đó bằng đường kế: tài khoản hay key kế của cùng thẻ trước, rồi tới thẻ kế trong Dùng theo thứ tự. Bạn không phải gửi lại.

- Khung chat hiện một dòng nhạt, ví dụ "Đang dùng ChatGPT vì Claude Code hết lượt." hoặc "Đang dùng ChatGPT (tài khoản 2) vì tài khoản 1 hết lượt.", rồi câu trả lời của đường mới hiện bên dưới như thường.
- Mỗi câu hỏi đổi đường tối đa 3 lần. Hết đường thì Naota báo hết lượt và hẹn tự chạy lại như trước.
- **Hết lượt giữa chừng** (đã viết được một đoạn): câu trả lời dừng ở đó, kèm thẻ có nút **Chạy lại liền**. Bấm vào là hỏi lại câu đó bằng đường còn lượt, và câu trả lời dở được thay bằng câu mới. Naota không tự chạy lại trường hợp này.
- **Đã gọi công cụ rồi mới hết lượt**: Naota dừng và báo, không chạy lại ở đường khác, để không gửi tin hay đăng bài hai lần.
- Telegram cũng tự đổi đường như vậy, dòng "Đang dùng..." hiện ở tin trạng thái. Bot chuyên trách nói với khách thì không đổi: nó luôn chạy model của Agent mà nó trỏ tới.
- **Nhóm (Team) cũng xoay tài khoản của cùng thẻ.** Lượt của cộng sự trong nhóm bắt đầu trên tài khoản còn lượt; tài khoản đang chạy báo hết lượt trước khi gọi công cụ nào thì Naota cho nó nghỉ và chạy lại ngay bằng tài khoản kế của cùng gói, tin trả lời ghi thêm dòng "Đang dùng Claude Code (tài khoản 2) vì tài khoản 1 hết lượt." Lượt nhóm không nhảy sang thẻ khác: nó chạy model riêng của cộng sự hoặc MAIN. Mọi tài khoản của gói đều hết thì nhóm báo lỗi như trước, và bước của việc nhóm tự chờ tới giờ gói mở lại.
- **Bước của workflow cũng vậy.** Bước chạy bằng Claude Code hay ChatGPT bắt đầu trên tài khoản còn lượt. Tài khoản báo hết lượt khi bước chưa viết gì và chưa gọi công cụ nào thì Naota cho nó nghỉ rồi chạy lại ngay bước đó bằng tài khoản kế của cùng gói, lần chạy đi tiếp như thường. Bước đã làm dở thì dừng và báo như trước, tài khoản đó vẫn được cho nghỉ, nên bấm chạy lại workflow là sang tài khoản kế. Workflow nền ở chế độ giới hạn công cụ vẫn luôn chạy Claude Code, chỉ đổi tài khoản.
- Đổi đường không sửa thứ tự hay model đã lưu. Lượt sau lại bắt đầu từ MAIN, trừ khi MAIN vẫn đang nghỉ.

### E. Model cho việc nền

Khối **◆ Model chạy ngầm** quyết định model nào làm những việc Naota tự chạy khi bạn không ngồi trước máy: **loop · việc Kanban · nhắc hẹn · tự học · tiêu hoá nguồn**. Đây thường là chỗ đốt hạn mức âm thầm nhất, nên chọn model rẻ ở đây tiết kiệm thấy rõ.

1. Ngay dưới Dùng theo thứ tự là khối **◆ Model chạy ngầm**: dòng cam cỡ lớn là tên model, dòng nhỏ phía dưới là nhà cung cấp. Bên cạnh có chip **Mức nghĩ** riêng của việc nền và nút **Thay model ▾**.
2. Bấm **Thay model ▾**. Trên máy tính, một cửa sổ hai cột (nhà cung cấp | model) mở ra với tiêu đề **MODEL CHẠY NGẦM**. Trên điện thoại (màn hình rộng tới 600px), nó mở một danh sách giống chip model của khung chat: ô tìm ở trên, tên nhà viết hoa bấm để mở hay thu, dấu ✓ ở model đang chọn. Cả hai **chỉ có nhà đã kết nối**.
3. Bấm chọn nhà cung cấp, sau đó chọn model.
4. Chỉnh chip **Mức nghĩ** bên cạnh nếu muốn việc nền nghĩ sâu hơn hay nhanh hơn.

Nút **Về mặc định** đã bỏ. Muốn quay về model mặc định của một nhà thì mở **Thay model ▾** và chọn dòng **theo mặc định** của nhà đó.

Mấy điều nên biết:

- **Mặc định là Tự chọn (từ 11/2026).** Ở chế độ này model nền dùng nhà cung cấp của MAIN, và Naota chọn sẵn hai model trong danh sách của chính nhà đó: một model nhẹ cho việc Naota tự làm (tự học, gợi ý câu tiếp theo, chấm điểm) và một model bậc giữa cho việc bạn giao chạy nền (nhắc hẹn, loop, Kanban). Dòng lớn ghi **Tự chọn**, dòng nhỏ ghi tên hai model đang dùng. Naota chọn bằng cách cho model chính đọc danh sách model của nhà đó một lần, và chỉ chọn lại khi danh sách thay đổi (nhà ra model mới, bạn nâng gói); chưa chọn được thì dùng model của MAIN như trước. Mỗi lần chọn hay đổi, chuông có một thông báo ghi rõ hai model.
- **Mỗi việc nền tự tìm model vừa đủ cho nó.** Hai model trên chỉ là điểm xuất phát. Một nhắc hẹn, một loop hay một loại việc Kanban hỏng vì model yếu thì lần chạy sau tự dùng model mạnh hơn một bậc; chạy tốt nhiều lần liền thì thử model nhẹ hơn, không được thì quay lại. Lỗi do hết hạn mức, mất đăng nhập hay đứt kết nối thì không làm đổi model. Mỗi lần đổi có một thông báo ở chuông ghi lý do.
- **Muốn chỉnh thì nói với Naota, không có nút gạt.** Ví dụ "Tiết kiệm token giúp anh", "việc gửi báo cáo phải thật chắc", "báo cáo sáng nay sai rồi" hay "việc nền đang chạy model gì": Naota ghi lại ý bạn (cho mọi việc hoặc riêng một việc), chỉnh theo, và hoàn lại được một lần đổi khi bạn bảo.
- **Tự chọn thì Naota thôi tự đổi.** Bấm **Thay model ▾** và chọn một model cụ thể thì model nền giữ cố định ở đó, kể cả khi bạn đổi MAIN. Muốn về Tự chọn thì chọn dòng **Tự chọn (nên dùng)** ở đầu danh sách. Máy nâng từ bản cũ: model nền vẫn là cấu hình mặc định Naota đặt sẵn thì chuyển sang Tự chọn; bạn từng chọn model khác thì giữ nguyên.
- **Chọn được MỌI nhà bạn đã kết nối**, không chỉ Claude: Claude Code, ChatGPT/Codex, OpenRouter, OpenAI, Gemini, Anthropic API... Chọn nhà khác thì việc nền chạy bằng gói hay khoá của nhà đó, không ăn vào hạn mức Claude nữa.
- **Hết lượt thì đi theo Dùng theo thứ tự.** Việc nền chạy model nền trước; model nền hết lượt thì sang **MAIN**, rồi lần lượt **Thay thế 1, Thay thế 2...**, mỗi thẻ chạy model và Mức nghĩ bạn đã chọn trên thẻ đó. Thẻ chưa chọn model thì chạy cấu hình mặc định của nhà. Một nhà có nhiều API key thì thử từng key trước khi sang nhà kế, thẻ gói có nhiều tài khoản cũng thử từng tài khoản trước (xem mục D1). Naota không tự chen vào một nhà bạn chưa kết nối.
- **Trang chỉ lên tiếng khi cần.** Chuỗi thứ tự trên không hiện thường xuyên. Chỉ khi model nền hết lượt mới có một dòng, ví dụ "Tạm thời việc nền nhờ ChatGPT · GPT-5.5, vì Haiku 5.5 cạn lượt rồi." Nhà của model nền chưa kết nối thì có dòng cảnh báo "Việc nền sẽ đi từ Dự phòng 1, vì bên này bạn chưa nối." Không còn nhà nào chạy được thì báo "Ngay lúc này, việc nền không có tài khoản nào để chạy."
- **Một việc không bị làm hai lần.** Engine đã gọi công cụ (gửi tin, đăng bài, tạo đơn...) rồi mới hỏng thì việc dừng lại và báo lỗi, chứ không chạy lại bằng engine khác.
- **Công cụ mỗi đường mỗi khác.** Claude Code và Codex đọc ghi file thẳng trong brain. Các model API (OpenRouter, OpenAI, Gemini, Anthropic API) đọc ghi qua công cụ vault của Naota và **không chạy được lệnh máy**, nên hợp với việc đọc, tổng hợp, ghi chép; việc nền nào cần chạy lệnh thì cứ để Claude.
- Với đường API, công cụ ghi file tự khoá khi loop đang ở mức `suggest`, đúng như khi chạy bằng Claude.

### E1. Chỗ nào chạy model nào

Naota có ba chỗ đặt model, và câu hay bị hỏi nhất là "cái nào thắng cái nào". Thứ tự: **model của Agent** (ô Model trong tab Thiết lập của trợ lý) thắng **model chính**, còn **model chạy ngầm** chỉ dùng cho các đường chạy nền.

- **Chat thường trên dashboard hay Telegram**: thẻ MAIN của Dùng theo thứ tự, hết lượt thì xuống Thay thế 1, 2... (hoặc model ghim riêng cho phiên web, hay cho đúng cuộc trò chuyện Telegram đã gõ `/model`).
- **Chat với một trợ lý ở trang Trợ lý**: model của trợ lý đó; để **Mặc định** thì dùng model chính.
- **Chatbot trả lời khách bên ngoài**: model của trợ lý mà bot trỏ tới; để **Mặc định** thì dùng model chính.
- **Một bước trong quy trình (workflow)**: model của trợ lý ở bước đó; để **Mặc định** thì dùng **model chạy ngầm**.
- **Loop, việc Kanban, nhắc hẹn, tự học, tiêu hoá nguồn**: model việc nền.

Nhà mà trợ lý đã chọn bị gỡ key thì Naota lùi về model chính, chứ không để trợ lý hay bot câm luôn.

Ô **Model** trong tab Thiết lập của trợ lý dùng đúng bảng chọn của thanh model dưới khung chat: gõ để tìm, và nhà chưa có API key vẫn hiện kèm ổ khoá, bấm vào là sang trang Models để mở. (Riêng bảng chọn ở khung chat thì nay chỉ có nhà đã kết nối.)

### F. Mức suy nghĩ (Effort)

Tăng mức này để model nghĩ kỹ hơn trước khi trả lời: chính xác hơn, nhưng chậm hơn và tốn token hơn.

1. Trên thẻ nhà cung cấp trong **◆ Dùng theo thứ tự**, bấm chip **Mức nghĩ** (việc nền thì bấm chip Mức nghĩ trong khối **◆ Model chạy ngầm**).
2. Kéo thanh trượt về một nấc: **Không nghĩ**, **Nhẹ**, **Vừa**, **Kỹ**, **Rất kỹ** hoặc **Kỹ nhất**.

Mỗi thẻ nhớ mức riêng đi cùng model của nó. Mức nghĩ của thẻ MAIN là mức trên chip Mức nghĩ ở khung chat, đổi ở chỗ này thì chỗ kia đổi theo. Trợ lý (agent) nào có mức riêng thì giữ mức của nó.

**Mặc định là Kỹ**: thẻ mới nối vào, chat chính, việc nền, Naota Core và trợ lý chưa chọn mức đều chạy Kỹ. Trước đó mặc định là Không nghĩ (trợ lý là Vừa), nên nhiều người chưa từng mở chip này nhận câu trả lời kém. Lần cập nhật đó nâng một lần mọi mức Không nghĩ đang lưu lên Kỹ; sau đó bạn chọn lại Không nghĩ thì Naota giữ nguyên. Model không có mức suy nghĩ thì vẫn chạy như Không nghĩ.

> **Ô Suy nghĩ chung đã bỏ.** Trước đây khối **◆ Suy nghĩ** có 4 nút Tắt, Thấp, Vừa, Cao áp cho mọi engine một lúc. Nay mỗi nhà một mức, nên đổi MAIN sang nhà khác không còn kéo theo một mức không hợp với model mới.

Mấy điều nên biết:

- **Không nghĩ** nghĩa là không gửi tham số suy nghĩ. Model bắt buộc phải nghĩ thì tự chạy mức mặc định của nó; model không có phần suy nghĩ thì chạy như Không nghĩ.
- Model không có đúng nấc bạn chọn thì chạy **nấc gần nhất** nó có (cách đều thì lấy nấc thấp hơn). Lựa chọn đã lưu không bị sửa, nên đổi lại model cũ là về đúng mức cũ.

Mức này áp khác nhau tuỳ engine:

- **Claude API, OpenRouter**: dùng adaptive thinking và mức effort tương ứng.
- **OpenAI**: chỉ áp cho model dòng o (o1, o3, o4) và gpt-5; model thường bỏ qua.
- **Gemini**: chỉ có tác dụng với model 2.5 trở lên (và model có chữ "thinking"). Model cũ hơn thì Naota không gửi tham số này, tránh bị lỗi.
- **Claude Code**: chèn gợi ý suy nghĩ vào câu hỏi (từ mức think tới ultrathink, sâu dần).

### G. Model trên máy: Ollama chạy trên máy bạn hoặc trên VPS

Tab **Model trên máy** (cạnh tab Model trên mạng trên trang Models) nối Naota với một Ollama do bạn tự chạy: model mã nguồn mở, chạy không cần mạng, không tốn lượt. Trong ô chọn model nó tên là **Ollama (Local)**, khác với **Ollama Cloud** ở tab Model trên mạng (bản trả phí qua ollama.com).

**Naota chạy thẳng trên máy (Windows, Mac, Linux):** cài Ollama bằng lệnh có sẵn trên tab, bấm Nối vào với địa chỉ `http://127.0.0.1:11434` đã điền sẵn. Xong.

**Naota chạy trong Docker hay VPS:** ba bước, làm qua SSH trên máy chủ thật, không phải terminal trong Naota (terminal đó nằm trong container, không có quyền root, và mọi thứ cài vào đó mất sạch ở lần cập nhật kế).

1. Trên máy chủ, cài Ollama bằng `curl -fsSL https://ollama.com/install.sh | sh`.
2. Cho Ollama nghe ở địa chỉ cầu nối Docker. Tab Model trên máy đã dò sẵn địa chỉ và sinh sẵn lệnh, chỉ cần chép. Lệnh đó ghi một file override cho systemd với `OLLAMA_HOST=<địa chỉ cầu nối>:11434` rồi restart. Gắn vào đúng địa chỉ này thì chỉ container trên máy đó gọi được, không lộ ra Internet, không cần tường lửa. Chỉ khi Naota không dò ra địa chỉ thì lệnh mới lùi về `0.0.0.0`; lúc đó bắt buộc chặn cổng 11434 ở tường lửa, vì Ollama không có mật khẩu.
3. Địa chỉ đã điền sẵn, chỉ việc bấm **Nối vào**.

Làm đủ ba bước mà không nối được? Trên máy chủ chạy `ss -ltnp | grep 11434`: không ra dòng nào là Ollama chưa chạy (`systemctl status ollama`); ra dòng có `127.0.0.1` là bước 2 chưa ăn.

**Chọn model:** phần **Nên dùng cho máy này** xếp theo cấu hình máy. Máy không có GPU (VPS phổ thông) thì ưu tiên bản **instruct** (ví dụ `qwen3:4b-instruct`): trả lời thẳng. Các bản suy nghĩ dài (qwen3 thường, deepseek-r1) trên CPU có thể mất nhiều phút chỉ để "nghĩ" trước khi ra chữ đầu tiên, tab có ghi rõ ở từng thẻ. Tải xong thì bấm **Đặt làm model chính** ngay trong danh sách đã cài: thẻ **Ollama (Local)** lên đầu Dùng theo thứ tự thành MAIN, và ô chọn model dưới khung chat đổi theo luôn.

## Bên dưới engine Claude là gì

Engine Claude của Naota chạy **chỉ qua Claude Agent SDK** (bộ thư viện chính chủ của Anthropic). Nhánh cũ tự gọi lệnh `claude` như một tiến trình rời đã bị gỡ hẳn. Hai điều người dùng cần biết:

- **Máy vẫn PHẢI có `claude` CLI.** SDK gọi chính CLI đó bên dưới, và mọi phần đăng nhập lẫn MCP gốc đều đi qua nó. Chưa cài CLI thì thẻ Claude Code báo lỗi và engine không chạy, xem [Bắt đầu & thiết lập lần đầu](01-bat-dau-thiet-lap.md).
- **Quyền công cụ ở phiên chạy nền được chặn theo TỪNG LẦN GỌI.** Khi loop hay workflow chạy ở chế độ nền an toàn, mỗi lần Naota định gọi một công cụ ngoài danh sách cho phép là bị từ chối ngay tại chỗ và ghi nhật ký, chứ không chỉ khai danh sách lúc khởi động. Câu từ chối nói rõ đây là rào quyền của phiên nền, **không phải** kết nối MCP bị hỏng; gặp dòng đó thì đừng đi đăng nhập lại connector.

## Claude Code và gọi API thẳng khác nhau ra sao

Đây là chỗ dễ nhầm nhất:

- **MAIN là Claude Code**: mạnh nhất. Đọc ghi file trực tiếp, chạy lệnh máy, gọi MCP, skill gốc, loop tự động, nối lại phiên. Đây là chế độ dùng hết sức NAOTA.
- **MAIN là ChatGPT OAuth (Codex)**: gọi được mọi kết nối (hub tự đưa sang Codex, kể cả kết nối trên máy như Zalo), có tool file của Codex, và dùng skill qua router (Naota đưa danh sách skill vào system prompt cùng tool `naota_use_skill`; Codex chạy với thư mục làm việc là brain nên đọc thẳng `skills/<slug>/SKILL.md`). Codex còn nạp kho MCP GỐC của chính nó (server bạn tự thêm bằng `codex mcp add`, xem trong khối gập "◆ Kết nối sẵn của Claude Code và Codex" ở trang Kết nối dữ liệu), giống cách engine Claude dùng MCP gốc của Claude Code.
- **MAIN là OpenRouter, OpenAI (API), Anthropic (API) hay Gemini**: từ bản 0.9 cả bốn gọi được các kết nối qua vòng gọi tool, có tool đọc ghi file trong vault và bật skill (`naota_use_skill`). **Việc nền cũng chạy được bằng các nhà này** (xem mục E). Chỗ còn khác so với Claude Code: không có tool chạy lệnh máy (Bash), không có WebFetch, và không nối lại được phiên CLI.

Tóm lại: muốn Naota "làm việc" trọn vẹn nhất thì để thẻ **Claude Code** trên cùng (MAIN). Chuyển sang nhà API khi bạn muốn thử một model cụ thể của hãng khác, hay muốn đẩy việc nền sang gói rẻ hơn cho đỡ hạn mức Claude.

## Tiết kiệm token, áp cả cho gói thuê bao

Khối **Chế độ tiết kiệm token** ở đầu tab **Đã dùng bao nhiêu** của trang **Tuỳ chỉnh** cho Naota gửi ít chữ hơn mỗi lượt: chỉ nạp phần bộ nhớ liên quan tới câu hỏi, chỉ nạp skill khi cần thay vì kể hết.

Nó chạy được cho **cả ba loại bộ não**, không riêng loại dùng API key:

- **API key** (OpenRouter, OpenAI, Anthropic, Gemini, Groq): ít token là ít tiền, và tránh được lỗi vượt hạn mức token mỗi phút.
- **Gói Claude** (Claude Code): ít token là mỗi khung 5 tiếng dùng được nhiều lượt hơn.
- **Gói ChatGPT** (Codex): như trên.

Mở trang là thấy ngay khối **Bộ não đang dùng**: nó cho biết bộ não hiện tại thuộc loại nào, đang được bao nhiêu mảng tiết kiệm, và mảng nào không áp cho nó kèm lý do. Có mảng cố ý chỉ chạy với bộ não dùng API key, ví dụ phần gửi lại lịch sử hội thoại, vì Claude Code và Codex vốn tự nhớ mạch hội thoại, gửi thêm là gửi hai lần.

**Gói thuê bao hết lượt** thì chat đi theo **Dùng theo thứ tự** bạn đã xếp: MAIN hết lượt thì lượt đó chạy thẻ Thay thế 1 (với model và Mức nghĩ của thẻ đó), rồi Thay thế 2... Thẻ gói có nhiều tài khoản thì dùng hết tài khoản của nó trước khi chuyển (xem mục D1). Naota chỉ chuyển sang những nhà **chính bạn đã kết nối và xếp vào đó**, vì chuyển là tiêu hạn mức của tài khoản khác, có khi tốn tiền thật. Muốn một nhà không bao giờ được dùng thay thì ngắt nó, hoặc với nhà API thì **Tắt đi** các key của nó. Chuyển như vậy không sửa gì đã lưu: lượt sau Naota lại thử MAIN trước. Không còn thẻ nào chạy được thì Naota nói bằng tiếng Việt: gói nào hết lượt và còn chừng bao lâu. Loại hạn mức này đếm **lượt dùng theo giờ** chứ không đếm độ dài, nên rút ngắn câu hỏi không giúp gì.

Khi nhà cung cấp cho biết **giờ mở lại**, dưới câu báo có thẻ ghi **"Hẹn chạy lại lúc HH:MM"**: tới giờ Naota tự hỏi lại đúng câu đó và trả lời vào cùng hội thoại, dù bạn đã đóng tab hay tắt điện thoại. Riêng **máy đang chạy Naota thì phải còn bật**: Naota cài ngay trên máy tính của bạn mà bạn tắt máy đó thì hẹn mất. Quá giờ mà cuộc chat đang bận việc khác thì thẻ ghi **"Tới giờ hẹn rồi. Đang chờ máy chủ chạy lại..."** Trên thẻ có ô **"Có lượt dùng lại thì tự làm tiếp"** (tắt thì chỉ nhắc giờ, không tự chạy; lựa chọn được nhớ cho lần sau) và nút **"Chạy lại liền"**. Gửi tin mới trong lúc chờ là lịch tự huỷ. Naota chỉ hẹn khi biết giờ, tối đa 3 lần cho một câu hỏi, và không hẹn xa quá một ngày; tắt hay khởi động lại máy chạy Naota thì lịch đang chờ mất, nhưng câu hỏi của bạn và câu báo hết lượt vẫn còn trong hội thoại: chép câu hỏi cũ rồi gửi lại là được.

## Đổi model nhanh

Trên trang Models: kéo thẻ nhà bạn muốn lên đầu **Dùng theo thứ tự** (hoặc bấm **⇅ Đổi chỗ**) và chọn model bằng chip model trên thẻ đó. Thẻ trên cùng thành MAIN ngay. Khối **◆ Model chạy ngầm** có nút **Thay model ▾** riêng (mở bảng **MODEL CHẠY NGẦM**), còn chip **Mức nghĩ** trên từng thẻ có hiệu lực ngay khi chọn.

Chỉ muốn đổi cho một cuộc chat thì không cần mở trang Models: chọn model ở chip model dưới khung chat. Lựa chọn đó chỉ áp dụng cho cuộc chat đang mở.

## Đổi model giữa một cuộc trò chuyện

Đổi model ngay lúc đang chat thì **cuộc trò chuyện vẫn liền mạch**: model mới đọc được mọi điều đã nói trước đó và trả lời tiếp, không hỏi lại từ đầu. Đổi bao nhiêu lần trong một cuộc cũng được.

Bên dưới, Naota làm việc này theo hai cách tuỳ loại bộ não:

- **Bộ não dùng API key** (OpenRouter, OpenAI, Anthropic, Gemini, Groq, Ollama) vốn không tự nhớ gì, nên mỗi lượt Naota gửi lại lịch sử hội thoại cho chúng.
- **Bộ não chạy bằng gói thuê bao** (Claude Code, ChatGPT/Codex, Grok Build) tự giữ mạch hội thoại riêng, và Naota nối lại đúng mạch đó cho rẻ. Nhưng hễ một lượt do bộ não khác trả lời thì mạch cũ đó **thiếu đúng lượt vừa rồi**. Vì vậy sau mỗi lượt, Naota bỏ liên kết mạch của mọi bộ não khác; lần bạn quay lại bộ não đó, nó dựng lại ngữ cảnh từ lịch sử đã lưu thay vì nối tiếp một mạch bị khuyết.

Nói gọn: đổi qua đổi lại vẫn liền mạch, chỉ lượt đầu tiên sau khi đổi tốn thêm chút ít vì phải gửi lại lịch sử.

Trước đây có lỗi ở đúng chỗ này: chỉ mạch của ChatGPT/Codex được bỏ liên kết, còn các engine giữ mạch khác thì không, nên quay lại một trong số đó là chúng nói như chưa hề có mấy lượt ở giữa.

## Tra nhanh nút và trạng thái

Dùng theo thứ tự:

- **Chính** (MAIN, thẻ trên cùng): nhà này đang là model chính của chat.
- **Thay thế 1**, **Thay thế 2**... (các thẻ sau): thứ tự chat chuyển xuống khi thẻ trên hết lượt.
- **ĐANG CHẠY** (xanh, trên thẻ dự phòng): chat đang chạy tạm trên thẻ này vì thẻ trên không chạy được.
- **⇅ Đổi chỗ** (giữa hai thẻ): đổi chỗ hai thẻ đó.
- Nút 6 chấm (đầu thẻ, trên điện thoại): giữ để kéo thẻ hoặc kéo dòng key.
- Chip model và chip **Mức nghĩ** (trên từng thẻ): chọn model (dòng **theo mặc định** là model mặc định của nhà), chọn mức suy nghĩ của thẻ đó.
- **● Kết nối xong** / **○ Chưa nối** (thẻ nhà cung cấp): trạng thái, kèm số model dùng được (nhà nhiều key ghi thêm kiểu "2/2 key còn dùng được").
- **Thêm nhà cung cấp khác** (cuối trang): hiện các nhà chưa kết nối để đăng nhập hay dán key.

Key của nhà API:

- **Dùng được ngay** / **Đang nghỉ** / **Đã hết lượt, HH:MM mở lại**: trạng thái của từng key.
- **Chat dùng cái này** (xanh) / **Việc nền dùng key này** (tím): key đang gánh chat hay việc nền lúc này.
- **⋯** (cuối dòng key): Tắt đi / Mở lên, Thay key, Bỏ đi.
- **＋ Thêm một key**: thêm một key có tên, vào cuối danh sách.
- **Nối vào** (thẻ nhà API chưa kết nối): lưu key đầu tiên, nhà đó vào cuối Dùng theo thứ tự.
- **Lưu lại** / **Gỡ** (thẻ OpenAI Compatible, Anthropic Compatible): lưu địa chỉ, key, model; hoặc xoá hết và rời Dùng theo thứ tự.

Tài khoản của thẻ gói:

- **＋ Thêm một tài khoản** (thẻ ChatGPT, Grok Build, Claude Code đã đăng nhập): thêm một tài khoản nữa cho cùng gói (xem mục D1).
- **Tạo link đăng nhập** (ô thêm tài khoản): lấy link (ChatGPT, Grok kèm mã) để đăng nhập tài khoản cần thêm; Claude Code thì dán mã rồi bấm **Đồng ý**.
- Danh sách **Các tài khoản** (thẻ gói có từ 2 tài khoản): dùng lần lượt từ trên xuống; trạng thái **Đã vào tài khoản** / **Chưa vào tài khoản** / **Đang nghỉ** / **Đã hết lượt, HH:MM mở lại**; **⋯** để Tắt đi / Mở lên, Vào lại tài khoản, Bỏ đi.

Thẻ Claude Code:

- **○ Chưa vào tài khoản**: Claude Code chưa được kết nối trên máy này.
- **○ Máy chưa có Claude Code**: máy chạy Naota chưa có lệnh `claude`, làm theo khung hướng dẫn cài trên thẻ.
- **Nối Claude** (chưa kết nối): bước 1 đăng nhập claude.ai đầy đủ (mang theo kết nối claude.ai), bước 2 lấy token dài hạn dùng 1 năm để dự phòng. Mac chỉ có phần token, Windows chỉ có bước 1. Claude Code cũ hơn 2.1.126 thì Naota cập nhật trước.
- **Chuyển qua dùng token** (khi bước 1 hỏng): bỏ qua đăng nhập claude.ai, lấy token dài hạn (chạy được, chỉ thiếu kết nối claude.ai).
- **Lấy token phụ** / **Lúc khác** (đã đăng nhập, chưa có token): lấy token dài hạn dự phòng cho phiên đăng nhập; Lúc khác là bỏ qua bước này, thẻ hiện dòng vàng nhắc.
- **Gửi mã** (sau khi bấm Nối Claude): gửi mã trang claude.ai đưa cho bạn.
- **Dán mã token** / **Lưu mã token**: dán token làm bằng `claude setup-token` ở chỗ khác (bắt đầu bằng `sk-ant-oat01-`) rồi lưu.
- **Mã ••••** (đã kết nối bằng token): đang chạy bằng token dài hạn, kèm ngày hết hạn và số ngày còn lại.
- **Làm token mới** (đã kết nối bằng token): đăng nhập claude.ai thêm một lần để có token mới, dùng thêm 1 năm.
- **Đổi sang token dùng lâu** (máy còn đăng nhập kiểu cũ): lấy token dài hạn thay cho phiên đăng nhập cũ có thể hết hạn giữa chừng.
- **Gỡ**: ngắt kết nối, Naota quên luôn token.
- **↻ Kiểm lại** (chỉ khi chưa kết nối): hỏi lại trạng thái kết nối.

Thẻ ChatGPT và việc nền:

- **Đăng nhập bằng ChatGPT** (thẻ OpenAI OAuth): đăng nhập bằng mã device code.
- **Dùng trình duyệt** (thẻ OpenAI OAuth): đường dự phòng khi workspace chặn device code.
- **Thay model ▾** (Model chạy ngầm): mở bảng chọn model việc nền (**MODEL CHẠY NGẦM** trên máy tính, danh sách kiểu khung chat trên điện thoại).

## Mấy mẹo nhỏ

- Chỉ cần Naota nhớ và làm việc trơn tru thì cứ để thẻ Claude Code trên cùng (MAIN). Các nhà khác dành cho nhu cầu riêng.
- Xếp ít nhất một thẻ dự phòng dưới MAIN (ví dụ một nhà API key) để gói chính hết lượt thì chat vẫn chạy tiếp, không phải đứng chờ.
- Có nhiều API key cho cùng một nhà thì thêm hết vào thẻ đó bằng **＋ Thêm một key**: Naota tự dùng lần lượt, key nào nghỉ thì bỏ qua.
- Có hơn một tài khoản ChatGPT, Grok hay Claude thì thêm vào thẻ đó bằng **＋ Thêm một tài khoản** (xem mục D1): tài khoản trên hết lượt thì tài khoản dưới chạy tiếp, chưa phải sang nhà khác. Đọc kỹ dòng cảnh báo về nguy cơ bị khoá trước khi thêm.
- Đặt **Model chạy ngầm** là model rẻ để loop, việc Kanban, nhắc hẹn, tự học và tiêu hoá nguồn không ăn hết hạn mức của gói chính. Muốn biết chỗ nào đốt nhiều nhất thì xem [Mức dùng: token & chi phí](23-muc-dung-token.md).
- Kéo chip **Mức nghĩ** lên Vừa hay Kỹ khi hỏi việc khó (phân tích, chiến lược); để Không nghĩ hay Nhẹ khi chỉ hỏi nhanh cho đỡ chờ.
- OpenRouter tiện khi muốn thử nhiều model của nhiều hãng chỉ với một key.
- Muốn ChatGPT gọi được công cụ bán hàng của bạn: gắn kết nối ở trang [Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md) trước, Naota sẽ tự đưa sang Codex.

## Khi gặp trục trặc

- **Thẻ Claude Code báo "Claude CLI chưa cài"**: máy chưa cài Claude Code CLI. Engine Claude bắt buộc phải có nó (SDK gọi chính CLI này bên dưới). Cài xong bấm **↻ Kiểm lại**. Xem [Bắt đầu & thiết lập lần đầu](01-bat-dau-thiet-lap.md).
- **Đăng nhập ChatGPT không ra mã, hoặc báo lỗi ngay**: có thể workspace của bạn đã chặn device code. Dùng nút **Dùng trình duyệt** ở mục B.
- **Đăng nhập ChatGPT báo "Đã hết hạn, bạn thử lại."**: Naota chờ chừng 16 phút rồi bỏ cuộc. Bấm **Đăng nhập bằng ChatGPT** lại để lấy mã mới.
- **Bấm chip model mà danh sách trống**: nhà đó chưa trả được danh sách model, hoặc chưa có model nào. Bấm **Kiểm lại** hay kết nối lại nhà đó, hoặc thêm model vào `settings.json` (mục `model.catalog`). Xem [Cấu hình .env](16-cau-hinh-env.md).
- **Dùng theo thứ tự thiếu một nhà**: nhà đó chưa được kết nối (hoặc Claude Code chưa đăng nhập). Bấm **Thêm nhà cung cấp khác** ở cuối trang.
- **Model trả về rỗng**: thử lại hoặc chọn model khác bằng chip model trên thẻ MAIN. Với Anthropic API, câu báo còn kèm lý do (ví dụ hết max_tokens: nhắn "tiếp tục" để model viết tiếp).
- **Trang Kết nối dữ liệu hiện dòng vàng "⚠ Model chính hiện là ... - model này không gọi tool được. Sửa ở trang Chọn Models."**: **không nhà có sẵn nào** làm hiện dòng này nữa. Trước đó Google Gemini bị sót khỏi danh sách nên báo nhầm, dù bên dưới vẫn chạy MCP qua hub bình thường. Dòng vàng nay chỉ để chặn nhà lạ. Sáu nhà Claude Code, OpenRouter, OpenAI, Anthropic API, Gemini và Groq hiện thẻ XANH; riêng ChatGPT OAuth có thẻ xanh riêng nói rõ nó chạy qua Codex CLI.
- **Banner đỏ "⚠ Bộ não claude mất đăng nhập" trên máy chưa từng cài Claude**: đã sửa. Đèn báo não giữ trạng thái trong RAM và không ai dọn, nên đèn đỏ bật hồi Claude còn là Main Model cứ treo mãi sau khi bạn đổi sang OpenRouter. Nay đèn chỉ tính những bộ não bạn THẬT SỰ chọn (Main Model, và model việc nền khi có đặt rõ nhà cung cấp), và tự tắt ngay khi bạn đổi sang nhà khác, không phải chờ vòng quét 10 phút.
- **Bấm Gỡ (hay gỡ key cuối) của nhà đang là MAIN**: nhà đó rời Dùng theo thứ tự và thẻ kế lên làm MAIN để chat không bị đứt. Đây là cố ý, không phải lỗi.
- **Chat trả lời bằng một nhà khác MAIN**: MAIN đang hết lượt (hoặc mọi key của nó đang nghỉ), nên lượt đó chạy thẻ dự phòng, và thẻ đó có nhãn **ĐANG CHẠY**. Lượt sau Naota lại thử MAIN trước.
- **ChatGPT OAuth báo chưa cài Codex CLI**: kênh này cần Codex CLI trên máy. Hai engine CLI npm (Claude Code, Codex) đều được cài lúc cài Naota (`install.sh` lẫn `setup.bat`; bản Docker có sẵn Codex, còn Claude Code thì container tự cài lúc khởi động), nên báo thiếu thường là do bản cài cũ: **cập nhật Naota** một lần là có. Cài tay cũng được: `npm i -g @openai/codex`.

## Đọc thêm

- [Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md): nối nguồn dữ liệu và công cụ cho mọi engine dùng chung.
- [Mức dùng: token & chi phí](23-muc-dung-token.md): xem model nào, việc nào đang đốt nhiều nhất.
- [Agents & Workflows](07-agents-va-workflows.md): chọn model riêng cho từng agent.
- [Bắt đầu & thiết lập lần đầu](01-bat-dau-thiet-lap.md): cài Claude Code CLI và Codex CLI.

Vẫn kẹt thì xem [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md).
