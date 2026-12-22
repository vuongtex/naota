<div align="center">

# 🧠 NAOTA

**Một trợ lý AI tự làm việc, thay được bộ não, kèm theo một Second Brain (bộ não thứ hai) ngày càng hiểu bạn hơn. Bạn muốn dùng model nào cũng được: Claude Code, ChatGPT/Codex, Grok Build, Antigravity CLI, OpenRouter, OpenAI, Gemini, Anthropic API, Groq, Ollama. Bạn nói chuyện với nó bằng giọng, và xem kiến thức của mình hiện thành đồ thị.**

<!-- flags:start -->
<p align="center">
<b>🌐 Có 12 thứ tiếng</b><br><br>
<a href="../../../README.en.md"><img src="../../assets/flags/gb.svg" width="30" alt="English" title="English"></a>
<img src="../../assets/flags/vn.svg" width="30" alt="Tiếng Việt" title="Tiếng Việt">
<a href="../zh/README.md"><img src="../../assets/flags/cn.svg" width="30" alt="简体中文" title="简体中文"></a>
<a href="../es/README.md"><img src="../../assets/flags/es.svg" width="30" alt="Español" title="Español"></a>
<a href="../ja/README.md"><img src="../../assets/flags/jp.svg" width="30" alt="日本語" title="日本語"></a>
<a href="../hi/README.md"><img src="../../assets/flags/in.svg" width="30" alt="हिन्दी" title="हिन्दी"></a>
<a href="../pt-BR/README.md"><img src="../../assets/flags/br.svg" width="30" alt="Português" title="Português"></a>
<a href="../ko/README.md"><img src="../../assets/flags/kr.svg" width="30" alt="한국어" title="한국어"></a>
<a href="../ru/README.md"><img src="../../assets/flags/ru.svg" width="30" alt="Русский" title="Русский"></a>
<a href="../de/README.md"><img src="../../assets/flags/de.svg" width="30" alt="Deutsch" title="Deutsch"></a>
<a href="../fr/README.md"><img src="../../assets/flags/fr.svg" width="30" alt="Français" title="Français"></a>
<a href="../id/README.md"><img src="../../assets/flags/id.svg" width="30" alt="Bahasa Indonesia" title="Bahasa Indonesia"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · 🇻🇳 **Tiếng Việt** · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 Giúp dịch](CONTRIBUTING.md#dịch-thuật)

</div>

> 🌍 Đây là bản hướng dẫn tiếng Việt đầy đủ. Cần xem lướt thì mở trang đầu [README.md](../../../README.md). Bản tiếng Anh đủ ý có ở [README.en.md](../../../README.en.md). Mỗi chức năng có một trang hướng dẫn tiếng Việt riêng trong [docs/](../../README.md).

---

## Để AI của bạn cài hộ

Cách dễ nhất là nhờ một AI đã có sẵn trên máy. Bạn mở **Claude Code** hoặc **Codex**, gửi cho nó link repo này, rồi nói "cài NAOTA giúp tôi". Nó chỉ cần chạy **một lệnh duy nhất**:

| Máy | Lệnh cài |
|---|---|
| **Windows** | `powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Linux / macOS** | `chmod +x install.sh && ./install.sh` |

Một lệnh đó làm hết các việc sau:

- Cài Python cùng thư viện cần dùng.
- Cài **bốn bộ não CLI dùng gói thuê bao bạn đã có** (`claude`, `codex`, `agy`, `grok`).
- Tạo file `.env`.
- Mở server tại `http://localhost:7777`.

Sau đó bạn vào **trang Models** trên dashboard để đăng nhập từng bộ não. Bạn không phải gõ thêm lệnh nào.

> ⚠️ Bạn cài thêm một CLI trong lúc Naota đang chạy? Hãy **khởi động lại Naota**. Naota chỉ nhớ PATH (danh sách chỗ tìm chương trình) từ lúc nó mới bật. Vì thế nó không nhìn thấy CLI cài sau.

<p align="center">
<img src="../../../docs/assets/diagrams/install-terminal.svg" width="100%" alt="Hình terminal chuyển động: một dòng lệnh cài Python, bốn bộ não CLI dùng gói thuê bao và file .env, rồi báo Naota đã chạy ở http://localhost:7777">
</p>

---

## Naota là gì?

NAOTA **không chỉ là** một khung chat. Nó là một **AI tự làm việc, chạy trên máy của chính bạn**: máy tính ở nhà hoặc một VPS (máy chủ thuê). Nó đọc và ghi file. Nó gọi công cụ qua MCP (chuẩn chung để AI nối với phần mềm khác). Nó chạy skill, nhận việc làm ngầm và tự lên lịch. Bạn điều khiển mọi thứ trên một **dashboard nghe được giọng nói**. Đi kèm là **Second Brain**: phần trí nhớ và wiki, giữ kiến thức của bạn lâu dài.

**Bộ não do bạn chọn, muốn đổi lúc nào cũng được.** Hiện có 15 lựa chọn:

- **Claude Code**, **ChatGPT/Codex**, **Grok Build**, **Antigravity CLI**: dùng luôn gói thuê bao bạn đang trả tiền, không mua API thêm.
- **OpenRouter, OpenAI API, Google Gemini, Anthropic API, Groq, DeepSeek, Ollama Cloud**: chỉ cần một API key (mã khoá để gọi dịch vụ).
- **Ollama chạy trên chính máy bạn**: miễn phí.
- **Bất kỳ địa chỉ nào nói cùng kiểu với OpenAI hoặc Anthropic**: trả theo cách mà nơi đó yêu cầu.
- **Muse** của Meta, đi qua Muse Gateway: bạn dán cookie tài khoản vào. Đây là cách không chính thức.

<p align="center">
<img src="../../../docs/assets/diagrams/swappable-brain.svg" width="100%" alt="Hình chuyển động: lõi Naota nằm giữa, các công cụ (MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins) xếp quanh, từng bộ não thay nhau cắm vào mà công cụ nào cũng vẫn sáng">
</p>

> **Đọc trước khi để gói thuê bao làm việc ngầm.** Anthropic chỉ cho gói Claude Pro/Max dùng Claude Code theo kiểu **cá nhân, thông thường**. Có ba kiểu dùng vượt ra ngoài: chạy ngầm không nghỉ (loop, nhắc hẹn, việc Kanban, chatbot), chạy trên VPS, và nhiều người chung một tài khoản. Khi đó tài khoản có thể **bị khoá**. Tới nay chưa người dùng Naota nào báo gặp chuyện này. Nếu bạn gặp, xin báo cho người làm Naota qua [Issues](https://github.com/vuongtex/naota/issues/new/choose). Naota không đọc token đăng nhập của bạn, nó chỉ gọi đúng chương trình `claude`. Dù vậy, chạy ngầm suốt ngày đêm vẫn không vì thế mà thành đúng luật. Muốn chắc ăn, bạn vào trang **Models** và cho Claude Code chạy bằng **API key**. Hoặc bạn giao **model làm việc ngầm** cho một hãng khác. Gói của xAI cũng nên cẩn thận như vậy. Xem thêm `server/claude_auth.py`.

> Ý chính của Naota: **sức mạnh nằm ở Naota, không nằm ở model.** Bộ não nào cũng được phát cùng một bộ đồ nghề, qua một trạm nối chung tên là MCP Hub. Trong đó có: các MCP bạn đã nối, công cụ đọc ghi brain, skill, việc Kanban, agent, workflow, loop và nhắc hẹn. Bộ não dùng API cũng có dòng lệnh thật (`naota_terminal`) và tìm, đọc được trang web. Chỉ các bộ não CLI mới làm thêm được hai việc: chia việc cho nhiều trợ lý phụ chạy cùng lúc, và nối tiếp một phiên cũ. Bạn đổi Claude sang Gemini thì Naota không mất chức năng nào khác.

<p align="center">
<img src="../../../docs/assets/diagrams/chat-to-action.svg" width="100%" alt="Hình chuyển động: một tin nhắn đi vào Naota, Naota chọn công cụ nhẹ nhất đủ làm xong, từ trả lời luôn, xếp việc, tới tạo agent, workflow, nhắc hẹn hoặc loop">
</p>

Bạn nối **các kết nối** của mình vào: phần mềm bán hàng (POS), quảng cáo, lịch, email, Zalo, ghi chú... Naota tự thấy chúng. Rồi nó **kể cho bạn nghe chuyện kinh doanh và chuyện đời** bằng số thật, giọng như người.

### Cái bẫy không ai báo trước: bị giữ chân ở một hãng AI

Giả sử bạn dùng một app AI ngày nào cũng dùng, suốt một năm. Giờ mở ra xem trong đó đã dồn lại những gì:

- **Cả trăm cuộc nói chuyện**, có những quyết định và bối cảnh bạn đã cùng nó nghĩ ra.
- **Những gì nó nhớ về bạn**: bạn là ai, làm việc kiểu gì, bán món gì.
- **Lời dặn riêng, trợ lý riêng, dự án**: những thứ bạn ngồi sửa nhiều giờ mới vừa ý.
- **Việc tự động và agent** chỉ chạy được trên đúng app đó.

Tất cả nằm trên máy chủ của hãng, cất theo kiểu của hãng. Rồi một hãng khác tung ra model hay hơn. Bạn thử được, nhưng không mang đồ cũ qua được. App mới không biết bạn là ai. Lời dặn cũ không theo sang. Lịch sử bị bỏ lại phía sau. Có hãng cho tải dữ liệu về, nhưng thường đó chỉ là một mớ tin nhắn cũ. Công cụ khác không dùng nó làm trí nhớ được.

Vậy là bạn ở lại. Không phải vì model cũ vẫn hay nhất. Mà vì đi là phải bắt đầu lại từ số không. Tới khi hãng tăng giá, bớt lượt dùng, khai tử model hay khoá tài khoản, bạn không còn đường nào khác.

### Naota đảo lại: model là đi thuê, bộ não là của bạn

Với Naota, model chỉ là một bộ phận thay ra thay vào. Mọi thứ bạn gây dựng đều ở trong tay bạn, là file bạn tự mở ra đọc được:

| Thứ bạn gây dựng | Nằm ở đâu | Kiểu file |
|---|---|---|
| **Các cuộc nói chuyện** | `conversations.db` trên máy hoặc VPS của bạn, chung một chỗ dù bộ não nào trả lời | SQLite, tìm được theo chữ |
| **Điều Naota nhớ về bạn** | Thư mục `memory/` trong brain: file `MEMORY.md`, cộng mỗi điều nhớ là một file | Markdown |
| **Kiến thức** | Hai thư mục Wiki và Sources trong brain | Markdown, mở bằng Obsidian được |
| **Kỹ năng (skill)** | `skills/<tên>/SKILL.md` | Markdown |
| **Agent và workflow** | `agents/*.md`, `workflows/*.md` | Markdown có phần đầu khai báo |
| **Loop và nhắc hẹn** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

Bạn được lợi những gì:

- **Ra model mới? Đổi ở trang Models rồi làm tiếp.** Model mới đọc đúng trí nhớ cũ, chạy đúng skill, agent, workflow cũ, gọi đúng các kết nối cũ qua MCP Hub. Không có gì phải chuyển. Không có gì phải làm lại.
- **Dùng nhiều bộ não một lúc.** Một model giỏi để nói chuyện. Một model rẻ để làm việc ngầm. Một model Ollama trên máy để ghi chép riêng tư. Cả ba cùng làm trên một brain.
- **Không cần Naota vẫn đọc được.** Brain chỉ là một thư mục file markdown. Mở bằng Obsidian hay phần mềm soạn chữ nào cũng được. Giả sử mai Naota biến mất, kiến thức của bạn vẫn nằm đó, bằng chữ bình thường.
- **Có lưu từng đời, đem đi đâu cũng được.** Mỗi lần Naota tự học là một lần lưu git (một mốc ghi lại thay đổi). Bấm một cái là quay về. Cả brain còn đồng bộ được lên một kho GitHub riêng tư của bạn, dùng chung giữa laptop và VPS.
- **Dữ liệu nằm trên máy bạn.** Không có máy chủ Naota nào chen vào giữa. Mỗi câu hỏi chỉ đi tới đúng hãng model bạn đã chọn cho nó. Dùng Ollama trên máy thì dữ liệu không đi đâu cả.

### So Naota với một chatbot bình thường

| | Chatbot bình thường | **NAOTA** |
|---|---|---|
| Bộ não | Gắn chặt một model, mỗi tin nhắn là một lần gọi rời rạc | **Thay được** giữa 15 nhà cung cấp. Bên nào cũng đủ công cụ, MCP, skill và phiên, cả model chạy trên máy bạn qua Ollama |
| Trí nhớ | Xong phiên là quên | **Second Brain sống**: nhớ bạn và dày thêm sau mỗi lần nói chuyện |
| Số liệu | Tự bịa, hoặc không có | **Số thật** lấy từ các kết nối bạn nối vào (bán hàng, quảng cáo, lịch, email, nhắn tin) |
| Làm việc | Trả lời xong rồi ngồi chờ | **Loop chạy ngầm, nhắc hẹn và hàng việc do AI tự lo**, làm xong thì báo bạn |
| Giao diện | Một khung chat | Dashboard, đồ thị kiến thức, **nói chuyện không cần chạm tay**, Telegram, Slack, WhatsApp, Zalo, dòng lệnh |
| Công sức của bạn | Nằm trên máy chủ của hãng, cất theo kiểu của hãng | **File bình thường trên máy bạn**: lịch sử, trí nhớ, skill, agent, workflow đều theo bạn sang model mới |
| Chạy ở đâu | Trên máy chủ của người khác | **Bạn tự chạy**: [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) bấm một lần, Docker, hoặc VPS nào cũng được |

> 💡 **Cách Naota giữ kiến thức:** ghi chú thô được Naota *chép một lần* sang Wiki. Sau đó, mỗi khi có nguồn mới, nó *cập nhật tiếp* trang Wiki đó. Kiến thức **dồn dần lên**, không phải lần nào cũng đi tìm lại từ đầu.

---

## ✨ Naota làm được gì

<p align="center">
<img src="../../../docs/assets/diagrams/second-brain-grows.svg" width="100%" alt="Đồ thị kiến thức chuyển động: ghi chú và đường nối hiện ra từng cái, Second Brain lớn dần từ vài ghi chú lên hơn một nghìn">
</p>

- 🎙️ **Nói chuyện không cần chạm tay**: bạn nói, Naota nghe rồi đáp lại bằng giọng. Giọng đọc lấy từ Edge TTS (miễn phí, dùng sẵn), OpenAI hoặc ElevenLabs.
- 🌌 **Đồ thị kiến thức**: các ghi chú trong brain hiện thành một mạng lưới, nối nhau bằng `[[wikilink]]`. Hình vẽ nhẹ, mất mạng vẫn xem được.
- 💬 **Phiên trò chuyện**: lưu lại, mở lại, và **tìm theo chữ** trong mọi cuộc nói chuyện cũ. Phiên dài được rút gọn thành bản tóm tắt, không bị cắt mất phần đầu.
- 🗂️ **Quản lý file**: xem các thư mục, **sửa ngay file `.md`/`.txt`** trên trình duyệt, tìm file theo tên hoặc theo nội dung, tải lên và tải xuống.
- 🧩 **Kỹ năng (skill)**: xếp theo nhóm, tìm kiếm, **bật hoặc tắt từng cái**, thêm, sửa, xoá, xuất và nhập cả gói. Skill mới được Naota tự xếp vào nhóm hợp.
- 🧰 **Plugin**: bỏ vào một thư mục Python là có thêm **công cụ hoặc hook gốc** cho MỌI bộ não, không phải đụng vào lõi.
- 🤖 **Agent và workflow**: tạo trợ lý chuyên một việc, có trí nhớ riêng. Nối chúng thành chuỗi nhiều bước, có bước tự kiểm tra.
- ♻️ **Việc lặp lại và nhắc hẹn**: nhiều loop chạy ngầm cùng lúc. Mỗi loop làm đúng việc bạn đã tả, rồi tự kiểm lại kết quả. Nhắc hẹn đặt theo giờ cố định, theo khoảng thời gian, hoặc theo cron (cách ghi lịch lặp).
- 🗃️ **Việc (Kanban)**: bạn nói một mục tiêu bằng lời thường. AI tự ghi rõ đầu việc, chọn ai làm, cho chạy ngầm. Nó chỉ gọi bạn khi có chuyện lạ.
- 🧠 **Tự học**: sau mỗi cuộc nói chuyện, Naota tự lọc ra điều cần nhớ, viết vào Wiki và thành kỹ năng. Mỗi lần học là một lần lưu git, nên **bấm một cái là bỏ được**.
- 🔌 **Kho kết nối nhiều tài khoản**: Pancake POS, Zalo, quảng cáo Meta, Google, TikTok, Google Workspace, Slack, Webcake, Substack... Một dịch vụ nối được nhiều tài khoản. Mỗi tài khoản có mức quyền riêng. Việc nào vượt quyền thì Naota **chặn đứng**.
- 📱 **Telegram và Zalo**: nhắn hỏi Naota qua Telegram. Đọc, tìm tin cũ và gửi tin Zalo qua MCP của `naota-zalo`, công cụ Zalo do Naota tự làm.
- 💬 **Slack và WhatsApp**: chat với Naota, và đặt bot trả lời khách trên Slack (không cần tên miền) và WhatsApp (dùng API chính thức của Meta). Cách cài xem ở [docs/29](../../../docs/29-slack-whatsapp.md).
- 🎨 **Vẽ ảnh** bằng gói ChatGPT bạn đã đăng nhập, không cần API key riêng.
- 📊 **Mức dùng**: Naota tự đếm token và tiền theo từng ngày, từng nhà cung cấp. Phần bạn tự gõ và phần Naota tự chạy ngầm được tính riêng.
- ⇅ **Sao lưu brain lên GitHub**: đồng bộ hai chiều mọi brain lên một kho riêng tư, dùng chung giữa máy ở nhà và VPS.
- 🔄 **Đổi bộ não không mất chức năng**: Claude Code, ChatGPT (Codex), Grok Build, Antigravity CLI, OpenRouter, OpenAI API, Google Gemini, Anthropic API, Groq và các cách khác. Bạn đổi ở trang **Models**, bấm một cái là xong. Bộ não nào cũng gọi được MCP của Naota, công cụ file trong brain và skill.
- 🌍 **Nói tiếng gì cũng được**: bạn viết bằng tiếng nào, Naota trả lời bằng tiếng đó. Giao diện có sẵn tiếng Anh và tiếng Việt.
- 🔐 **Yên tâm khi đưa lên VPS**: chạy công khai thì tự đòi đăng nhập, chặn người lạ chiếm tài khoản, giới hạn số lần đoán mật khẩu, chặn CSRF, mã hoá các khoá bí mật trong file cấu hình.


<p align="center">
<img src="../../../docs/assets/diagrams/background-work.svg" width="100%" alt="Bảng Kanban chuyển động lúc đêm: việc tự đi từ Queued qua Running, Review rồi tới Done, sáng ra có báo cáo gửi về Telegram">
</p>

---

## 🚀 Cài đặt

> ⚠️ **Về an toàn:** bộ não AI của Naota được **làm mọi thứ** trên máy. Nên khi chạy công khai (Docker, VPS, Hostinger), Naota **tự đòi đăng nhập**. Mở app lên là thấy màn hình tạo tài khoản hoặc đăng nhập. Không có mật khẩu thì không ai điều khiển được.

> 💻 **Muốn cài lên máy Windows hoặc Mac của bạn?** Naota cài giống mọi phần mềm khác. Nó tự xem máy còn thiếu gì (Git, Python, Node, các bộ não AI), tự cài phần còn thiếu, rồi để lại biểu tượng NAOTA cho bạn bấm mở.
>
> - **Windows 10/11:** tải [Naota-Setup.exe](https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe) về rồi mở ra.
> - **macOS 11 trở lên:** mở **Terminal** (vào Launchpad, gõ chữ Terminal). Dán dòng bên dưới vào rồi nhấn Enter. Cài theo cách này thì macOS không hiện lời cảnh báo:
>   ```
>   curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
>   ```
>   Thích tải file hơn thì dùng [Naota-macOS.dmg](https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg). Bạn sẽ được đúng app đó. File này chưa có chữ ký Apple Developer ID. Lần mở đầu tiên macOS sẽ chặn lại. Khi đó bạn vào **System Settings → Privacy & Security**, rồi bấm **Open Anyway**.
>
> Hướng dẫn từng bước ở [QUICKSTART.md](../../../QUICKSTART.md).

### Cách 1: Docker Manager của Hostinger (có tên miền và HTTPS) ⚡

> 🛒 **Chưa có VPS?** [Thuê một VPS Hostinger tại đây](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Loại VPS này có sẵn Docker Manager, nên cài Naota chỉ cần bấm một lần. Thuê xong thì quay về làm tiếp các bước bên dưới.

Trên VPS Hostinger, bạn mở **Docker Manager → Compose → URL**. Dán **link file dành cho Hostinger** này vào, rồi bấm **Deploy**:
```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```
Với file này, ô **Environment** chỉ còn 3 trường phải điền: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`.
Có thêm một trường điền hay không cũng được: `NAOTA_AUTO_UPDATE`. Ghi `true` thì mỗi ngày Naota tự lên bản mới. Bỏ trống thì bạn tự bấm nút cập nhật trong app.
Những biến kỹ thuật (cổng, thư mục lưu trạng thái, thư mục brain, thư mục chạy) đã được ẩn đi, vì Docker image tự đặt sẵn cho đúng.

`DOMAIN_NAME` giúp Traefik của Hostinger cấp HTTPS (khoá an toàn cho trang web):
- **Link miễn phí** (không phải mua tên miền): `DOMAIN_NAME=naota.<hostname-vps>.hstgr.cloud`.
  Hostname xem trong hPanel → VPS, ví dụ `naota.srv1234567.hstgr.cloud`.
- **Tên miền riêng của bạn:** `DOMAIN_NAME=tenmien.com`. Sau đó trỏ bản ghi DNS loại A về địa chỉ IP của VPS.

Bấm Deploy xong, đợi chừng 1 tới 3 phút cho chứng chỉ HTTPS được cấp, rồi mở `https://<DOMAIN_NAME>`. VPS không có Traefik (ví dụ máy Ubuntu 26 trống trơn)? Vẫn dùng đúng link trên. Khi cổng 80/443 còn trống, bộ `naota-gateway` (Caddy) đi kèm sẽ tự xin chứng chỉ. Chi tiết và cách sửa lỗi ở [DEPLOY.md](../../../DEPLOY.md).

> Chỉ muốn chạy thử nhanh qua `http://<ip>:7777`, chưa cần tên miền? Dùng `docker-compose.yml` ở Cách 2.

**Ba việc chỉ làm một lần:**
1. **Cho image GHCR ở chế độ ai cũng tải được:** GitHub → repo → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Tạo tài khoản admin**, chọn một trong hai cách:
   - *Nên làm:* điền sẵn `NAOTA_ADMIN_USER` và `NAOTA_ADMIN_PASSWORD` trong ô Environment. Mở app là **đăng nhập được liền**.
   - *Hoặc:* bỏ trống, rồi mở app **ngay sau khi deploy xong** để tự đặt tên đăng nhập và mật khẩu (từ 8 ký tự trở lên). Lưu ý: lúc chưa có admin, ai mở link đầu tiên sẽ tạo được tài khoản. Vì vậy đừng bỏ trống lâu.
   - Vào được rồi thì **bật 2FA** (đăng nhập hai lớp), xem [Bảo mật & tài khoản](../../../docs/14-bao-mat-tai-khoan.md).
3. **Đăng nhập bộ não** ở trang **Models**.

### Cách 2: Docker trên VPS nào cũng được (tải image về, không cần clone)

> 🛒 **Cần thuê VPS?** [VPS Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) cũng chạy được cách này.

```bash
# Máy cần có Docker trước. Nếu chưa có: curl -fsSL https://get.docker.com | sh
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

# Đăng nhập Claude một lần (không bắt buộc)
docker compose run --rm naota claude auth login --claudeai
# Tải image về rồi cho chạy
docker compose up -d
```
Mở `http://<ip-vps>:7777`, màn hình tạo tài khoản admin sẽ hiện ra. Hãy đặt tên đăng nhập và mật khẩu (từ 8 ký tự) ngay lập tức, vì ai mở link trước sẽ tạo được admin. Bạn cũng có thể ghi sẵn `NAOTA_ADMIN_USER` và `NAOTA_ADMIN_PASSWORD` vào phần biến môi trường. Vào được rồi thì bật 2FA.

Muốn vào từ xa mà chưa có tên miền, xem phần [Vào từ xa](#-vào-từ-xa-vps-không-phải-hostinger) bên dưới.

### Cách 3: Cài thẳng lên Linux hoặc macOS (không cần Docker)

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```
Script tự cài Python, Node và bốn bộ não CLI (Claude Code, Codex, Antigravity CLI, Grok Build). Nó tạo venv (môi trường Python riêng), đăng ký một dịch vụ để Naota tự bật khi mở máy, rồi in ra địa chỉ để bạn mở. Nếu thấy báo Claude chưa đăng nhập thì chạy một lần `claude auth login --claudeai`.

> 🍎 **macOS, mở giống một app:** cài xong, bạn bấm đúp vào `NAOTA.app` (hoặc `Start NAOTA.command`). Server sẽ bật và dashboard mở ra. `./install.sh` còn cài để mỗi lần bạn đăng nhập máy, Naota tự bật và tự mở dashboard. Muốn bỏ thì chạy `./bin/naota-autostart.sh uninstall`. Xem thêm [bin/README.md](../../../bin/README.md).

### Cách 4: Windows (máy dùng riêng)

**Một lệnh là cài xong:**

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` làm hết trong một lần chạy:

- Cài Python, venv và thư viện.
- Cài **đủ bốn bộ não CLI dùng gói thuê bao** (`claude`, `codex`, `agy`, `grok`).
- Tạo `.env`, dọn trống cổng 7777, rồi bật server.
- Cuối cùng hiện một bảng cho biết bộ não nào đã dùng được.

Bạn đăng nhập từng bộ não ngay trên **trang Models** của dashboard, không phải gõ lệnh.

Nếu máy không có `winget` để tự cài Python và Node, bạn cài bằng tay trước: Python 3.12 (nhớ đánh dấu ô "Add python.exe to PATH") và Node.js LTS. Xong thì chạy lại lệnh trên.

```
Chạy có cửa sổ, xem log trực tiếp:  setup.bat
Những lần sau chạy ngầm:            start-naota.vbs   (log ở server\naota.log)
Tắt:                                stop-naota.bat
Mở dashboard:                       http://localhost:7777
```

> ⚠️ **Cài thêm CLI trong lúc Naota đang chạy thì phải khởi động lại Naota** (`stop-naota.bat` rồi `start-naota.vbs`). Naota đang chạy chỉ nhớ PATH từ lúc nó mới bật, nên không thấy CLI vừa cài. Lúc đó trang Models vẫn báo "CLI chưa cài", dù CLI đã có trên ổ đĩa.

> 🪟 **Windows, mở giống một app:** sau lần chạy `setup.bat` đầu tiên, từ đó bạn chỉ cần bấm đúp **`NAOTA.bat`**. Server tự chạy ngầm, không hiện cửa sổ đen. Dashboard tự mở trong **một cửa sổ riêng**, không có thanh địa chỉ, có biểu tượng riêng dưới thanh taskbar. Bộ cài còn cho Naota tự bật và mở dashboard mỗi lần bạn đăng nhập máy. Muốn bỏ thì chạy `naota-autostart.bat uninstall`, hoặc bấm nút trong Cài đặt.

### Chạy nhiều bản Naota trên một VPS (mỗi bản một link)

Bạn chạy bao nhiêu bản cũng được. Mỗi bản có brain, cài đặt và tài khoản riêng, không dính gì nhau.
Giữa các bản chỉ cần đổi khác ba giá trị: `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger:** deploy lại `docker-compose.hostinger.yml` thành thêm một stack nữa, rồi điền ba ô đó.
- **VPS bạn tự lo:** chạy proxy dùng chung `docker-compose.proxy.yml` **đúng một lần cho cả máy**.
  Sau đó mỗi bản để trong một thư mục riêng, đi cùng `docker-compose.multi.yml`. Proxy tự nhận ra
  bản mới và tự xin SSL. Vì vậy thêm bản mới không phải sửa gì ở proxy.
- **Cài thẳng (không Docker):** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Bỏ trống mấy biến này thì mọi thứ vẫn y như cách cài thường. Hướng dẫn từng bước: **[DEPLOY.md](../../../DEPLOY.md)**.

📄 Những cách khác (tunnel có tên với link cố định, tự build từ mã nguồn...) cũng có trong **[DEPLOY.md](../../../DEPLOY.md)**.

---

## 🎬 Mở Naota lần đầu

Lần đầu mở Naota, một trình hướng dẫn sẽ dắt bạn qua bốn bước, bằng đúng ngôn ngữ của trình duyệt:

1. **Tài khoản admin**: đặt mật khẩu. Chạy công khai thì bắt buộc, để người lạ không lọt vào.
2. **Chọn bộ não**:
   - Dùng gói thuê bao thì đăng nhập một lần, không cần API key. Claude Code giữ token trong `~/.claude` (trên Docker đây là một volume riêng, nên cập nhật bản mới không bị mất). ChatGPT/Codex đăng nhập luôn trên trang **Models**.
   - Dùng API key thì chỉ việc dán key của OpenRouter, OpenAI, Gemini hoặc Anthropic.
   - Ô Claude Code có công tắc **"Chạy bằng"**: chọn gói đang đăng nhập, hoặc API key Anthropic. Hai cách làm được y như nhau. Chỉ khác ai trả tiền và ai chịu rủi ro (xem lời dặn phía trên).
3. **Chọn model**: mặc định là Claude Code. Bạn đổi sang nhà cung cấp nào trong **Models** cũng được, **không mất chức năng gì**. Chỉ có hai thứ riêng của bộ não CLI: trợ lý phụ chạy cùng lúc và nối tiếp phiên cũ.
4. **Nối kết nối** (không bắt buộc): mở **Kết nối dữ liệu**, chọn một dịch vụ trong kho, dán key hoặc quét mã QR. Từ lúc đó Naota báo cáo bằng số thật của dịch vụ ấy.

---

## 📖 Cách dùng Naota

> 📚 **Hướng dẫn kỹ:** mở thư mục **[docs/](../../../docs/README.md)**. Mỗi trang nói về một chức năng: nằm ở đâu, bấm nút gì, dùng thế nào. Bảng dưới đây là tấm bản đồ nhanh. Cột **Chi tiết** dẫn tới trang hướng dẫn.

Thanh bên trái gom các trang thành **6 nhóm**. Nhóm **Nâng cao** được thu gọn sẵn, bấm vào tên nhóm để mở ra:

| Nhóm | Trang | Để làm gì | Chi tiết |
|---|---|---|---|
| **Bộ não** | **Bản đồ bộ não** | Màn hình chính khi mở app: đồ thị kiến thức, khung chat (gõ hoặc nói), cây thư mục brain bên trái. | [Trò chuyện & giọng nói](../../../docs/02-tro-chuyen-va-giong-noi.md) · [Đồ thị tri thức](../../../docs/03-do-thi-tri-thuc.md) |
| | **Trò chuyện** | Khung chat rộng hết màn hình, có cột lịch sử các cuộc nói chuyện. | [Phiên hội thoại](../../../docs/04-phien-hoi-thoai.md) |
| | **Tài liệu** | Xem brain, **sửa ngay `.md`/`.txt`**, tìm file theo tên hoặc nội dung, tải lên và tải xuống. | [Quản lý tệp tin](../../../docs/05-quan-ly-tep-tin.md) |
| | **Ghi nhớ** | Sau mỗi cuộc nói chuyện, Naota tự học vào ghi nhớ, Wiki và kỹ năng; bỏ lại được. | [Tự học](../../../docs/22-tu-hoc.md) |
| **Đội ngũ** | **Trợ lý** | Nói chuyện với từng trợ lý, chạy quy trình, xem lại những gì đã làm. | [Agents & Workflows](../../../docs/07-agents-va-workflows.md) |
| | **Team** | Nhiều trợ lý cùng làm chung trong một nhóm chat. | [Agents & Workflows](../../../docs/07-agents-va-workflows.md) |
| | **Chatbot** | Hộp thư của khách, các bot trả lời khách và kênh của từng bot, gom về một chỗ. | [Chatbot](../../../docs/25-chatbot.md) · [Hội thoại khách](../../../docs/28-hoi-thoai-khach.md) |
| | **Kỹ năng** | Xếp nhóm, tìm, **bật hoặc tắt**, thêm, sửa, xoá, nhập và xuất skill. | [Skills](../../../docs/06-skills.md) |
| | **Trình duyệt** | Lướt web ngay trên máy đang chạy Naota. | [Trình duyệt](../../../docs/38-trinh-duyet.md) |
| **Công việc** | **Việc cần làm** | Việc của Naota (hàng việc do AI tự ghi và tự chạy) và việc của chính bạn. | [Việc (Kanban)](../../../docs/21-viec-kanban.md) · [Việc định kỳ & Nhắc hẹn](../../../docs/08-viec-dinh-ky.md) |
| | **Văn phòng** | Xem nhân sự số ở từng phòng đang làm gì, chỗ nào đang hỏng. | |
| **Kết nối** | **Kết nối dữ liệu** | Kho các dịch vụ bên ngoài. Một dịch vụ nối được nhiều tài khoản, có ba mức quyền. | [Kết nối & số liệu](../../../docs/09-mcp-va-so-lieu.md) |
| | **Chợ ứng dụng** | Trợ lý, kỹ năng, quy trình và công cụ làm sẵn để lấy về dùng. | |
| | **Kênh của tôi** | Nói chuyện với Naota trên điện thoại qua Telegram, Zalo, Slack, WhatsApp. | [Kênh Telegram](../../../docs/11-telegram.md) · [Kênh Zalo](../../../docs/12-zalo.md) · [Slack và WhatsApp](../../../docs/29-slack-whatsapp.md) |
| | *(dòng lệnh)* | Cài `pip install naota-cli`, rồi gõ `naota "..."`. Thêm một lối vào nữa, vẫn là cùng một Naota. | [Naota CLI](../../../docs/24-cli-terminal.md) |
| **Nâng cao** | **Terminal** | **Dòng lệnh thật** của máy đang chạy Naota, mở ngay trong trình duyệt, không cần SSH. | [Terminal](../../../docs/27-tab-code-terminal.md) |
| | **Plugin** | Thêm công cụ hoặc hook gốc cho mọi bộ não bằng một thư mục Python. | [Plugins](../../../docs/20-plugins.md) |
| | **Tích hợp** | Webhook và token API để phần mềm khác gọi tới Naota. | [Bảo mật & tài khoản](../../../docs/14-bao-mat-tai-khoan.md) |
| | **Phiên đăng nhập** | Cookie đăng nhập cất lại để Naota dùng tiếp. | [Kho đăng nhập](../../../docs/33-kho-dang-nhap.md) |
| | **Link chia sẻ** | Tất cả link công khai đang mở. Muốn thu hồi lúc nào cũng được. | |
| **Hệ thống** | **Chọn Models** | Model chính, các nhà cung cấp, mức suy nghĩ, model làm việc ngầm. | [Models & engine](../../../docs/10-models-va-engine.md) |
| | **Cài đặt** | Tình trạng hệ thống, giao diện và brain, giọng nói, thương hiệu, tên miền. | [Bắt đầu & thiết lập](../../../docs/01-bat-dau-thiet-lap.md) |
| | **Tài khoản** | Đăng nhập, không gian làm việc, bảo mật. | [Bảo mật & tài khoản](../../../docs/14-bao-mat-tai-khoan.md) |
| | **Cập nhật** | Bản đang chạy và những tính năng mới. | [Khắc phục sự cố](../../../docs/17-khac-phuc-su-co.md) |

Trang **Mức dùng** (token và tiền theo ngày, theo nhà cung cấp, theo nguồn) có hướng dẫn riêng ở [Mức dùng](../../../docs/23-muc-dung-token.md).

**Danh sách đủ mọi trang:** [docs/README.md](../../../docs/README.md). Ở đó còn có [Second Brain: bộ nhớ / Wiki / INGEST](../../../docs/13-second-brain-bo-nho-wiki.md), [Sao lưu brain lên GitHub](../../../docs/18-sao-luu-github.md), [Task & Dataview trong note](../../../docs/19-task-va-dataview.md), [Thương hiệu & tên miền riêng](../../../docs/15-thuong-hieu-ten-mien.md), [Cấu hình .env](../../../docs/16-cau-hinh-env.md).

### Vài việc nên thử

- **Hỏi con số:** *"Hôm nay bán được bao nhiêu, so với hôm qua thì sao?"* Naota gọi đúng kết nối, trả lời bằng số thật và gợi ý nên làm gì.
- **Đưa kiến thức vào (INGEST):** thả một file hoặc một ghi chú vào. Naota tóm tắt, lấy ra ý chính, ghi vào Wiki và đề xuất việc nên làm.
- **Giao việc làm ngầm:** mở **Việc cần làm**, nói một mục tiêu bằng lời (ví dụ *"tổng kết bán hàng tuần này, tìm món bán chậm, viết 3 caption để đẩy hàng"*). AI tự ghi rõ đầu việc, cho chạy, rồi gửi kết quả về Telegram.
- **Đặt lịch:** thêm một *việc lặp* (cứ N phút một lần) hoặc một *nhắc hẹn* (ví dụ 8 giờ 30 mỗi sáng), ngay trong chat hoặc ở trang **Việc định kỳ**.
- **Dùng giọng nói:** bấm nút micro (hoặc bật chế độ không chạm tay), nói ra, Naota đáp lại bằng giọng.

---

## ⚙️ Cấu hình (`.env`)

Mọi dòng đều có thể để trống, Naota vẫn chạy. Bạn chép `env.example` thành `.env`, rồi thêm biến nào mình cần.

File mẫu **chỉ gồm các dòng `TÊN=giá trị`, không có dòng ghi chú nào**. Làm vậy là có chủ ý. Một số nơi deploy (như Docker Manager của Hostinger) tự đọc file cấu hình trong repo. Dòng nào có dấu `=` đều bị coi là một biến. Một dòng ghi chú sẽ biến thành biến tên `#`, và cả bảng Environment báo lỗi đỏ. **Danh sách đủ mọi biến, có giải thích từng cái: [docs/16-cau-hinh-env.md](../../../docs/16-cau-hinh-env.md).**

| Biến | Để làm gì | Mặc định |
|---|---|---|
| `NAOTA_HOST` | Địa chỉ Naota lắng nghe. `127.0.0.1` nghĩa là chỉ máy này dùng; `0.0.0.0` nghĩa là mở ra ngoài | `127.0.0.1` |
| `NAOTA_PORT` | Cổng | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1` hoặc `0` để buộc bật hay tắt việc đòi đăng nhập (mặc định: bật khi mở ra ngoài) | *(tự chọn)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Tạo sẵn admin lúc deploy (nên dùng khi chạy công khai) | - |
| `NAOTA_ALLOWED_HOSTS` | Thêm tên máy vào danh sách được vào (chống CSRF và DNS-rebinding, hai kiểu tấn công qua trình duyệt) | localhost và tên miền bạn đặt |
| `NAOTA_SECURE_COOKIE` | Buộc cookie dùng chế độ `Secure`. Chỉ bật khi chắc đường đi có HTTPS từ đầu tới cuối | *(theo tên miền)* |
| `NAOTA_STATE_DIR` | Chỗ lưu trạng thái (cài đặt, phiên, khoá mã hoá, cấu hình việc định kỳ) | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Thư mục MẸ chứa tất cả brain | `brains/` (Docker: `/brains`) |
| `OBSIDIAN_VAULT_PATH` | Vault Second Brain bạn đã có sẵn ở bên ngoài (nếu có) | `vault/` (Docker: `/data/vault`) |
| `CLAUDE_CWD` | Thư mục dự phòng cho bộ não Claude (chat vẫn chạy trong thư mục brain) | gốc repo |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` để tắt các plugin bạn tự cài (chúng chạy mã Python thật bên trong server) | *(bật)* |
| `WATCHTOWER_TOKEN` | Token cho nút "Cập nhật ngay" ở bản Docker | `naota-update` |
| `TTS_VOICE` / `TTS_RATE` | Giọng đọc và tốc độ đọc (Edge TTS) | `en-US-EmmaMultilingualNeural` / `+5%` |

Xem đủ các biến: [docs/16 - Cấu hình .env](../../../docs/16-cau-hinh-env.md).

---

## 🔐 Giữ an toàn

- Khi chạy công khai, **phải đăng nhập** rồi mới dùng được bất cứ chức năng nào. Lý do: bộ não được làm mọi thứ trên máy.
- Màn hình lần đầu chỉ hỏi tên đăng nhập và mật khẩu. Trên máy chủ công khai, **lúc chưa có admin, ai mở link trước sẽ tạo được admin**. Nên bạn hãy ghi sẵn admin vào biến môi trường (`NAOTA_ADMIN_USER` và `NAOTA_ADMIN_PASSWORD`), hoặc tạo tài khoản ngay khi deploy xong. Sau đó **bật 2FA** (TOTP, mã đổi liên tục trên điện thoại).
- **Giới hạn số lần đăng nhập** (sai nhiều lần thì bị khoá một lúc), mật khẩu từ 8 ký tự, cookie `secure` khi có HTTPS, phiên tự hết hạn sau 30 ngày.
- **Chặn CSRF và DNS-rebinding**: yêu cầu ghi nào đến từ một trang lạ đều bị từ chối.
- **Các khoá bí mật được mã hoá** trong `settings.json` (API key, token OAuth, token bot Telegram, token sao lưu). Khoá dùng để mã hoá là khoá riêng của từng máy, nằm ở `NAOTA_STATE_DIR/.secret_key`.
- **Plugin bạn tự cài được nạp sẵn, nhưng từng cái vẫn tắt cho tới khi bạn tự bật trong app.** Muốn tắt tất cả thì đặt `NAOTA_ENABLE_USER_PLUGINS=false`.
- **Quyền của từng kết nối do trạm nối giữ, không do model giữ**: tài khoản chỉ được đọc thì không thể dùng để gửi tin, trả tiền hay đăng bài.
- Vào từ xa thì nên đi qua **HTTPS** (Hostinger `*.hstgr.cloud` hoặc Cloudflare Tunnel). Đừng mở cổng trần ra Internet.

Thấy lỗ hổng bảo mật? Xin làm theo [SECURITY.md](../../../SECURITY.md), đừng mở issue công khai.

---

## 🔄 Lên bản mới

Trong app: bấm ô tài khoản ở cuối thanh bên, mở **Cập nhật**, rồi bấm **⬆ Cập nhật ngay** nếu máy của bạn hỗ trợ. Có thanh chạy cho biết tiến độ, và có nút quay về bản cũ nếu bản mới bị lỗi.

```bash
# Trên máy của bạn, sau khi sửa code: đẩy lên GitHub, CI tự build image mới lên GHCR
git add -A && git commit -m "..." && git push

# Trên VPS: tải image mới và khởi động lại (dữ liệu trong volume vẫn còn nguyên)
cd naota && ./update.sh
```

## 🌐 Vào từ xa (VPS không phải Hostinger)

Chưa có tên miền mà vẫn muốn vào từ xa thì bật tunnel. Lệnh thứ hai in ra một link HTTPS:

```bash
docker compose --profile tunnel up -d
# Tìm dòng chứa link https://xxx.trycloudflare.com
docker compose logs tunnel | grep trycloudflare
```

---

## 🏗️ Naota hoạt động thế nào

Một yêu cầu đi qua những chặng sau:

- **Lối vào:** trình duyệt (giọng nói và đồ thị), Telegram, Zalo và các kênh bot, dòng lệnh Naota CLI.
- **Server:** FastAPI trong `server/`, có bộ chia việc chọn bộ não cho từng yêu cầu.
- **Bộ não:** các CLI dùng gói thuê bao (Claude Code, Codex, Grok Build, Antigravity CLI), hoặc các bộ não API (OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama).
- **MCP Hub:** hộp đồ nghề chung cho MỌI bộ não. Nó nối tới brain và tới các máy chủ MCP của bạn (bán hàng, quảng cáo, lịch, email...).
- **Second Brain:** vault markdown gồm Memory, Wiki và Sources.
- **Việc ngầm** (Tasks, loop, nhắc hẹn) cũng gửi yêu cầu vào đúng đường đó.

Mã nguồn được chia như sau:

- **Phần chạy phía sau (backend):** viết bằng Python FastAPI, nằm trong `server/`.
  - Bộ não: `claude_sdk_engine.py`, `claude_cli.py`, `antigravity_cli.py`, `engine.py` (các bộ não API và vòng gọi công cụ MCP), `aux_engine.py` (chọn bộ não cho việc ngầm, và đường dự phòng khi một bộ não hỏng).
  - Công cụ: `mcp_hub.py`, `mcp_store.py`, `plugins_host.py`.
  - Việc ngầm: `tasks.py` (Kanban), `self_improve.py` (việc định kỳ), `reminders.py` (nhắc hẹn), `learn.py` (tự học).
  - Ngôn ngữ và định dạng theo vùng: `lang.py`, `lang_registry.py`, `localefmt.py`.
- **Frontend:** HTML, CSS, JS thuần trong `dashboard/`. Không dùng framework, không có bước build, nên chạy nhẹ trên VPS nhỏ. Chữ trên giao diện nằm trong `dashboard/i18n/`.
- **Second Brain:** vault markdown trong `brains/<tên brain>/`, gồm trí nhớ sống và Wiki dồn dần lên.

---

## 🩺 Khi gặp lỗi

| Bạn thấy gì | Làm gì |
|---|---|
| Trang Models báo chưa cài CLI, dù đã cài rồi | **Khởi động lại Naota**: Naota đang chạy chỉ nhớ PATH từ lúc nó bật. |
| Sửa code mà không thấy khác đi | Sửa file `.py` thì **khởi động lại server** (Windows: `stop-naota.bat` rồi `start-naota.vbs`). Sửa giao diện thì nhấn **Ctrl+Shift+R**. |
| Cổng 7777 đang bị chiếm, bản mới không chạy | Tắt chương trình cũ TRƯỚC (`stop-naota.bat`, hoặc `taskkill /F /PID <pid>`), rồi bật lại. |
| Hostinger không tải được image | Cho package GHCR ở chế độ **Public**, và đợi GitHub Action build xong (xem ở tab Actions). |
| Bộ não báo chưa đăng nhập | Mở **Models**, chọn ô của nhà cung cấp đó, bấm đăng nhập. Hoặc chạy một lần `claude auth login --claudeai` (trên Docker thì chạy trong App terminal). |
| Ảnh cũ trong cuộc nói chuyện hiện thành ô xám | Không phải lỗi: `attachments/` là chỗ để tạm, tự xoá sau 30 ngày hoặc khi đầy 300MB. Xem [Khắc phục sự cố](../../../docs/17-khac-phuc-su-co.md). |

---

## 📂 Các thư mục chính

```
naota/
├── server/              # Backend FastAPI: bộ não, kết nối, việc ngầm, kênh, trí nhớ...
│   └── routes/          # Các route để riêng (tên miền, đồ thị)
├── dashboard/           # Frontend: giọng nói, đồ thị, bảng điều khiển, mức dùng
│   └── i18n/            # Chữ trên giao diện, mỗi thứ tiếng một file JSON
├── brains/              # TẤT CẢ second brain (brain mặc định: brains/Brain Default)
├── system/              # Đi cùng app: plugin có sẵn, skill hệ thống, kho kết nối mẫu
├── tests/               # Bộ kiểm thử (python tests/run.py)
├── docs/                # Hướng dẫn chi tiết và mục lục (bản tiếng Anh ở docs/en/)
├── Dockerfile           # Image có Python, Node và Claude CLI
├── docker-compose.yml   # Chạy thật (tải image GHCR), VPS thường, vào bằng http://<ip>:7777
├── docker-compose.hostinger.yml  # Cho Hostinger: tên miền và HTTPS qua Traefik (đặt DOMAIN_NAME)
├── docker-compose.https.yml      # HTTPS tự động bằng Caddy cho VPS thường (dùng cùng file trên)
├── install.sh           # Cài thẳng lên Linux/macOS
├── update.sh            # Lên bản mới trên VPS
├── env.example          # Mẫu các biến môi trường
├── VERSION · CHANGELOG.md
├── QUICKSTART.md        # Bắt đầu nhanh (bản tiếng Anh: QUICKSTART.en.md)
├── DEPLOY.md            # Hướng dẫn deploy kỹ
└── CLAUDE.md            # Lời dặn hệ thống mà Naota chạy theo
```

---

## 🌍 Ngôn ngữ

| Phần nào | Hiện có những tiếng |
|---|---|
| **Naota trả lời** | Tiếng gì cũng được: bạn viết tiếng nào thì nó đáp tiếng đó, hoặc theo tiếng bạn ghim trong Cài đặt |
| **Dashboard và tin báo của server** | 🇬🇧 English · 🇻🇳 Tiếng Việt, theo từng máy: mỗi trình duyệt có tiếng riêng cho tới khi bạn chọn |
| **Kho kết nối, plugin, file khởi đầu của brain mới** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **README và trang bắt đầu nhanh** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Tài liệu đầy đủ** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Thêm một thứ tiếng là thêm dữ liệu, không phải sửa code: một dòng trong `server/lang_registry.py`, một file `dashboard/i18n/<code>.json`, và nếu muốn thì thêm `system/mcp-catalog.<code>.json`. Phần nào chưa dịch sẽ hiện bằng tiếng Anh. Muốn giúp dịch thì xem [hướng dẫn đóng góp](CONTRIBUTING.md#dịch-thuật).

---

## 🤝 Cùng góp tay

Báo lỗi, góp ý, bản dịch hay Pull Request đều rất được hoan nghênh, viết bằng tiếng Việt hoặc tiếng Anh đều được.
Trước khi bắt tay vào làm, hãy đọc [hướng dẫn đóng góp](CONTRIBUTING.md) (cách dựng môi trường, chạy kiểm thử, quy ước viết code).
Muốn hiểu các phần ghép với nhau ra sao thì đọc [ARCHITECTURE.md](../../../ARCHITECTURE.md). Xin giữ đúng
[Quy tắc ứng xử](../../../CODE_OF_CONDUCT.md). Lỗi bảo mật thì báo kín theo [SECURITY.md](../../../SECURITY.md).

Nếu Naota giúp được bạn, một ⭐ cho repo sẽ giúp người khác dễ tìm thấy nó hơn.

---

## 🙏 Lời cảm ơn

- **Bộ não:** [Claude Code](https://claude.com/claude-code) và [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) (Anthropic), [Codex CLI](https://developers.openai.com/codex/cli) (OpenAI), [Grok Build](https://x.ai) (xAI), [Antigravity](https://antigravity.google) (Google), và API của [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic, [Groq](https://groq.com), [Ollama](https://ollama.com).
- **Chuẩn công cụ:** [Model Context Protocol](https://modelcontextprotocol.io). Toàn bộ kho kết nối của Naota chạy trên chuẩn này.
- Ý tưởng Second Brain và sổ Bullet Journal dạng số.

---

## 📄 Giấy phép sử dụng

© 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Giữ mọi quyền. Thành viên cộng đồng NAOTA được tải về, cài đặt và dùng NAOTA miễn phí. Xem [LICENSE](../../../LICENSE).


<div align="center">

Làm tại Việt Nam cùng ly ☕, bởi **[Hoàng Ngọc Vương](https://vuong.ai)** · Repo: `github.com/vuongtex/naota`

</div>
