<div align="center">

# 🧠 NAOTA

**Trợ lý AI agentic đổi được bộ não, đi kèm Second Brain. Bạn chọn model nào cũng chạy: Claude Code, ChatGPT/Codex, Antigravity CLI, OpenRouter, OpenAI, Gemini, Anthropic API, Groq, Ollama. Có giọng nói, có đồ thị tri thức, và càng dùng càng khôn.**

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

> 🌍 Trang này là hướng dẫn đầy đủ bằng tiếng Việt. Muốn đọc nhanh thì xem trang đầu [README.md](../../../README.md). Bản tiếng Anh đầy đủ nằm ở [README.en.md](../../../README.en.md). Hướng dẫn chi tiết từng chức năng bằng tiếng Việt nằm trong [docs/](../../README.md).

---

## Nhờ chính AI của bạn cài giúp

Mở **Claude Code** hoặc **Codex** trên máy, đưa nó link repo này rồi nói "cài NAOTA giúp tôi". Nó chỉ phải chạy **đúng một lệnh**:

| Máy | Lệnh cài |
|---|---|
| **Windows** | `powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Linux / macOS** | `chmod +x install.sh && ./install.sh` |

Lệnh này lo hết mọi thứ:

- Python và các thư viện.
- **Bốn bộ não CLI chạy bằng gói thuê bao bạn đang trả** (`claude`, `codex`, `agy`, `grok`).
- File `.env`.
- Bật server ở `http://localhost:7777`.

Xong thì bạn đăng nhập từng bộ não **ngay trên trang Models** của dashboard. Không phải gõ lệnh nào nữa.

> ⚠️ Naota đang chạy mà bạn cài thêm một CLI thì phải **khởi động lại Naota**. Lý do: tiến trình đang chạy chỉ biết PATH của lúc nó mới bật, nên nó chưa thấy CLI mới.

<p align="center">
<img src="../../../docs/assets/diagrams/install-terminal.svg" width="100%" alt="Terminal động: lệnh cài một dòng dựng Python, bốn bộ não CLI chạy bằng gói thuê bao và file .env, rồi báo Naota đang chạy ở http://localhost:7777">
</p>

---

## Naota là gì?

NAOTA **không phải** chatbot. Đây là một **AI agentic bạn tự chạy** trên máy tính hay VPS của mình. Nó đọc và ghi file, gọi công cụ qua MCP, chạy skill, giao việc chạy nền và tự đặt lịch. Mọi thứ gom vào một **dashboard điều khiển được bằng giọng nói**. Đi kèm là một **Second Brain** (bộ nhớ và wiki) giữ lại tri thức qua thời gian.

**Bạn tự chọn bộ não, đổi lúc nào cũng được.** Có 15 đường dùng được ngay:

- **Claude Code**, **ChatGPT/Codex**, **Grok Build**, **Antigravity CLI**: chạy bằng chính gói thuê bao bạn đang trả, không phải mua API riêng.
- **OpenRouter, OpenAI API, Google Gemini, Anthropic API, Groq, DeepSeek, Ollama Cloud**: chỉ cần API key.
- **Ollama chạy ngay trên máy bạn**.
- **Mọi endpoint tương thích OpenAI hoặc Anthropic**.
- **Muse** của Meta qua Muse Gateway: dán cookie tài khoản, đây là đường không chính thức.

<p align="center">
<img src="../../../docs/assets/diagrams/swappable-brain.svg" width="100%" alt="Hình động: lõi Naota ở giữa, bộ đồ nghề (MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins) bao quanh, 12 bộ não lần lượt lắp vào mà mọi công cụ vẫn sáng nguyên">
</p>

> **Cho gói thuê bao chạy việc nền thì cần biết điều này.** Anthropic chỉ tính gói Claude Pro/Max cho việc dùng Claude Code **cá nhân, bình thường**. Ba kiểu sau nằm ngoài phạm vi đó: chạy nền liên tục (loop, nhắc hẹn, việc Kanban, chatbot), chạy trên VPS, và nhiều người dùng chung một tài khoản. Làm vậy thì có nguy cơ **bị khoá tài khoản**, dù tới giờ Naota chưa nghe ai gặp. Nếu bạn gặp, hãy báo nhà phát triển qua [Issues](https://github.com/vuongtex/naota/issues/new/choose). Naota không đọc token đăng nhập của bạn: nó chạy đúng binary `claude`. Nhưng chạy như vậy không biến việc nền 24/7 thành hợp lệ. Muốn yên tâm thì vào trang **Models**, cho Claude Code chạy bằng **API key**, hoặc chuyển **model việc nền** sang nhà cung cấp khác. Xem `server/claude_auth.py`.

> Cách nghĩ của Naota: **năng lực nằm ở Naota, không nằm ở model.** Bộ não nào cũng nhận cùng một bộ đồ nghề qua trung tâm kết nối chung (MCP Hub): các MCP đã nối, tool đọc ghi brain, skill, việc Kanban, agent, workflow, loop và nhắc hẹn. Bộ não API cũng có dòng lệnh thật (`naota_terminal`) và tìm, đọc web. Chỗ khác nhau chỉ còn: các engine CLI chia được việc cho tác tử phụ chạy song song và nối lại phiên cũ. Đổi từ Claude sang Gemini không làm Naota mất chức năng nào khác.

<p align="center">
<img src="../../../docs/assets/diagrams/chat-to-action.svg" width="100%" alt="Hình động: một câu chat đi vào Naota, Naota chọn công cụ nhỏ nhất đủ làm xong việc, từ trả lời thẳng, xếp việc, tới tạo agent, workflow, nhắc hẹn hay loop">
</p>

Bạn nối **kết nối** của riêng mình vào: bán hàng (POS), quảng cáo, lịch, email, Zalo, ghi chú... Naota tự nhận ra chúng, rồi **báo cáo việc kinh doanh và cuộc sống** bằng số thật, nói chuyện như người.

### Cái bẫy ít ai nói trước: bị trói vào một hãng AI

Thử dùng một app AI mỗi ngày suốt một năm. Rồi nhìn lại xem trong nó đã có những gì:

- **Hàng trăm cuộc trò chuyện**, chứa quyết định và bối cảnh bạn đã mất công nghĩ cùng nó.
- **Trí nhớ về bạn**: bạn là ai, làm việc ra sao, bán cái gì.
- **Hướng dẫn riêng, trợ lý, dự án**: những cách làm bạn ngồi chỉnh hàng giờ mới ra.
- **Tự động hoá và agent** chỉ chạy được trên đúng nền tảng đó.

Tất cả nằm trên máy chủ của hãng, theo định dạng của hãng. Rồi một hãng khác ra model tốt hơn. Bạn dùng thử được, nhưng không mang việc cũ sang được. App mới không biết gì về bạn. Hướng dẫn cũ không chuyển qua được. Lịch sử thì nằm lại. Dù có nút xuất dữ liệu, thứ bạn nhận về thường chỉ là một đống log chat, công cụ khác không dùng làm trí nhớ được.

Thế là bạn ở lại. Không phải vì model cũ còn tốt nhất, mà vì đi thì phải làm lại từ đầu. Tới lúc hãng tăng giá, siết giới hạn, bỏ model hay khoá tài khoản, bạn không có đường lùi.

### Naota làm ngược lại: model là đồ thuê, bộ não là của bạn

Trong Naota, model chỉ là một món thay được. Mọi thứ bạn tích luỹ nằm trong tay bạn, dưới dạng file mở ra đọc được:

| Bạn tích luỹ | Cất ở đâu | Dạng file |
|---|---|---|
| **Lịch sử trò chuyện** | `conversations.db` trên máy hay VPS của bạn, một chỗ chung cho mọi bộ não | SQLite, tìm được toàn văn |
| **Trí nhớ về bạn** | Thư mục `memory/` của brain: file `MEMORY.md` và mỗi điều nhớ một file | Markdown |
| **Tri thức** | Thư mục Wiki và Sources của brain | Markdown, Obsidian mở được |
| **Skill** | `skills/<tên>/SKILL.md` | Markdown |
| **Agent và workflow** | `agents/*.md`, `workflows/*.md` | Markdown có front matter |
| **Loop và nhắc hẹn** | `Naota/loops/*.md`, `Naota/reminders.json` | Markdown, JSON |

Nhờ vậy bạn được mấy điều này:

- **Có model mới thì đổi ở trang Models rồi làm tiếp.** Model mới đọc cùng trí nhớ, chạy cùng skill, agent, workflow, và gọi cùng các kết nối qua MCP Hub. Không phải chuyển dữ liệu, không phải dựng lại gì.
- **Chạy nhiều bộ não cùng lúc.** Model mạnh để trò chuyện, model rẻ để chạy việc nền, Ollama trên máy cho ghi chú riêng tư. Tất cả cùng làm trên một brain.
- **Không có Naota vẫn đọc được.** Brain là một thư mục markdown. Obsidian hay trình soạn thảo nào cũng mở được. Lỡ một ngày Naota không còn, tri thức của bạn vẫn nằm đó, bằng chữ thường.
- **Có lịch sử phiên bản, mang đi đâu cũng được.** Mỗi lần Naota tự học là một commit git, hoàn tác bằng một chạm. Cả brain đồng bộ được lên repo GitHub riêng tư của bạn, dùng chung giữa laptop và VPS.
- **Dữ liệu ở trên máy bạn.** Không có máy chủ Naota nào đứng giữa. Mỗi yêu cầu chỉ đi tới đúng hãng model bạn chọn. Dùng Ollama trên máy thì dữ liệu không ra khỏi máy.

### Naota khác chatbot thường ở đâu

| | Chatbot thường | **NAOTA** |
|---|---|---|
| Bộ não | Một model cố định, mỗi câu gọi API riêng lẻ | **Đổi được** giữa 15 nhà cung cấp, cái nào cũng có đủ tool, MCP, skill, phiên. Kể cả model chạy ngay trên máy bạn qua Ollama |
| Trí nhớ | Hết phiên là quên | **Second Brain sống**: nhớ bạn, dày thêm sau mỗi lần nói chuyện |
| Số liệu | Bịa ra hoặc không có | **Số thật** từ các kết nối bạn nối vào (POS, quảng cáo, lịch, Zalo...) |
| Tự tiến bộ | Không | **Vòng lặp chạy nền** và hàng đợi việc do AI tự vận hành |
| Giao diện | Một khung chat | Dashboard, đồ thị tri thức, **nói chuyện rảnh tay**, Telegram |
| Việc bạn đã làm | Nằm trên máy chủ của hãng, theo định dạng của hãng | **File thường trên máy bạn**: lịch sử, trí nhớ, skill, agent, workflow đều mang sang model mới được |
| Cách chạy | Trói vào một hãng | **Tự chạy**: [Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) một cú bấm, Docker, hay VPS bất kỳ |

> 💡 **Cách nghĩ:** Naota *chép một lần* tri thức từ ghi chú thô sang Wiki, rồi *giữ cho nó sống* mỗi khi có nguồn mới. Tri thức **cộng dồn**, không phải mỗi lần lại tìm lại từ đầu.

---

## ✨ Làm được những gì

<p align="center">
<img src="../../../docs/assets/diagrams/second-brain-grows.svg" width="100%" alt="Đồ thị tri thức động: ghi chú và liên kết lần lượt mọc ra, Second Brain lớn dần từ vài ghi chú lên hơn một nghìn">
</p>

- 🎙️ **Nói chuyện rảnh tay**: bạn nói, Naota nghe và đáp bằng giọng. Chọn được giọng đọc của Edge TTS (miễn phí, mặc định), OpenAI hoặc ElevenLabs.
- 🌌 **Đồ thị tri thức**: brain của bạn hiện thành một mạng ghi chú nối nhau qua `[[wikilink]]`. Vẽ bằng canvas nhẹ, chạy được khi mất mạng.
- 💬 **Phiên hội thoại**: lưu, mở lại và **tìm toàn văn** mọi cuộc trò chuyện cũ. Phiên dài được nén thành tóm tắt chứ không bị cắt mất trí nhớ.
- 🗂️ **Quản lý tệp tin**: duyệt thư mục, **sửa thẳng file `.md`/`.txt`** trong trình duyệt, tìm file theo tên hay nội dung, tải lên tải về.
- 🧩 **Skills**: chia nhóm, tìm, **bật tắt từng skill**, thêm sửa xoá, nhập xuất cả gói. Skill mới được Naota tự xếp vào đúng nhóm.
- 🧰 **Plugins**: thả vào một thư mục Python là có thêm **tool hay hook gốc** cho MỌI engine, không phải sửa lõi.
- 🤖 **Agents và Workflows**: tạo trợ lý chuyên một việc (có bộ nhớ riêng) và chuỗi tự động nhiều bước, có bước tự kiểm.
- ♻️ **Việc định kỳ và nhắc hẹn**: nhiều vòng lặp chạy nền cùng lúc. Mỗi vòng làm đúng một việc bạn tả rồi tự kiểm lại. Có cả nhắc hẹn theo giờ cố định hay theo cron.
- 🗃️ **Việc (Kanban)**: bạn giao một mục tiêu bằng lời. AI tự viết rõ đầu việc, chọn người làm, chạy nền, và chỉ gọi bạn khi có chuyện bất thường.
- 🧠 **Tự học**: sau mỗi cuộc trò chuyện, Naota tự rút ra điều cần nhớ, viết thành Wiki và kỹ năng. Mỗi lần học là một commit git nên **hoàn tác được bằng một chạm**.
- 🔌 **Kho kết nối nhiều tài khoản**: Pancake POS, Zalo, quảng cáo Meta, Google, TikTok, Google Workspace, Slack, Webcake, Substack... Một dịch vụ nối được nhiều tài khoản, mỗi tài khoản một mức quyền. Thao tác nào vượt quyền thì Naota **chặn hẳn**.
- 📱 **Telegram và Zalo**: hỏi Naota qua Telegram. Đọc, tìm lịch sử và gửi tin Zalo bằng MCP của `naota-zalo`, bản CLI Zalo riêng của Naota.
- 💬 **Slack và WhatsApp**: chat với Naota và đặt bot trả lời khách trên Slack (không cần tên miền) và WhatsApp (API chính thức của Meta). Hướng dẫn ở [docs/29](../../../docs/29-slack-whatsapp.md).
- 🎨 **Tạo ảnh** bằng gói ChatGPT đã đăng nhập, không cần API key riêng.
- 📊 **Mức dùng**: Naota tự đếm token vào ra và chi phí theo ngày, theo nhà cung cấp. Phần bạn gõ tay và phần Naota tự chạy nền được tách riêng.
- ⇅ **Sao lưu brain lên GitHub**: đồng bộ hai chiều mọi brain lên một repo riêng tư, dùng chung giữa máy nhà và VPS.
- 🔄 **Nhiều engine, đổi không mất chức năng**: Claude Code, ChatGPT (Codex), Grok Build, Antigravity CLI, OpenRouter, OpenAI API, Google Gemini, Anthropic API, Groq và các đường khác. Đổi ở trang **Models** bằng một cú bấm. Bộ não nào cũng gọi được MCP của Naota, tool file trong brain và skill.
- 🔐 **An toàn khi đưa lên VPS**: chạy công khai thì tự bắt đăng nhập, chống chiếm tài khoản, giới hạn số lần thử, chặn CSRF, mã hoá khoá bí mật trong cấu hình.


<p align="center">
<img src="../../../docs/assets/diagrams/background-work.svg" width="100%" alt="Bảng Kanban động trong đêm: việc tự đi từ Queued sang Running, Review rồi Done, sáng ra báo cáo bay về Telegram">
</p>

---

## 🚀 Cài đặt

> ⚠️ **Lưu ý bảo mật:** bộ não AI của Naota có **toàn quyền** trên máy. Vì vậy khi chạy công khai (Docker, VPS, Hostinger), Naota **tự bắt đăng nhập**. Mở app ra là gặp màn tạo tài khoản hay đăng nhập. Chưa có mật khẩu thì không ai điều khiển được.

> 💻 **Cài lên máy Windows hay Mac của bạn?** Naota cài như mọi ứng dụng khác. Nó tự xem máy còn thiếu gì (Git, Python, Node, các bộ não AI), tự cài vào, rồi để lại biểu tượng NAOTA cho bạn bấm.
>
> - **Windows 10/11:** tải [Naota-Setup.exe](https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe) rồi mở file.
> - **macOS 11 trở lên:** mở **Terminal** (vào Launchpad, gõ Terminal), dán dòng dưới rồi nhấn Enter. Cài kiểu này thì macOS không hiện cảnh báo:
>   ```
>   curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
>   ```
>   Muốn tải file thì dùng [Naota-macOS.dmg](https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg), ra đúng app đó. File này chưa ký bằng Apple Developer ID. Lần mở đầu macOS sẽ chặn, bạn vào **System Settings → Privacy & Security** rồi bấm **Open Anyway**.
>
> Từng bước có ở [QUICKSTART.md](../../../QUICKSTART.md).

### Cách 1: Docker Manager của Hostinger (có tên miền và HTTPS) ⚡

> 🛒 **Chưa có VPS?** [Thuê VPS Hostinger ở đây](https://www.hostinger.com?REFERRALCODE=VUONGTEX). VPS này có sẵn Docker Manager, cài Naota chỉ một cú bấm. Thuê xong thì quay lại làm theo các bước dưới.

Trên VPS Hostinger, vào **Docker Manager → Compose → URL**, dán **link file Hostinger** dưới đây rồi bấm **Deploy**:
```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```
Ô **Environment** của mẫu này chỉ còn 3 trường cần điền: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`,
`NAOTA_ADMIN_PASSWORD`. Thêm một trường không bắt buộc là `NAOTA_AUTO_UPDATE`: đặt `true` thì
Naota tự cập nhật mỗi ngày, để trống thì bạn cập nhật bằng nút trong app. Các biến kỹ thuật
(cổng, thư mục state, brain, thư mục chạy) đã được giấu đi, vì Docker image tự đặt đúng.

`DOMAIN_NAME` là để Traefik của Hostinger cấp HTTPS:
- **Link miễn phí** (khỏi mua tên miền): `DOMAIN_NAME=naota.<hostname-vps>.hstgr.cloud`.
  Hostname xem ở hPanel → VPS, ví dụ `naota.srv1234567.hstgr.cloud`.
- **Tên miền của bạn:** `DOMAIN_NAME=tenmien.com`, rồi trỏ bản ghi DNS A về IP của VPS.

Bấm Deploy, chờ 1 tới 3 phút để Traefik cấp SSL, rồi mở `https://<DOMAIN_NAME>`. Chi tiết và cách gỡ lỗi ở [DEPLOY.md](../../../DEPLOY.md).

> Chỉ muốn chạy nhanh qua `http://<ip>:7777`, chưa cần tên miền? Dùng `docker-compose.yml` ở Cách 2.

**Ba việc làm một lần:**
1. **Để image GHCR ở chế độ công khai:** GitHub → repo → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Tạo tài khoản admin**, chọn một trong hai:
   - *Nên làm:* điền luôn `NAOTA_ADMIN_USER` và `NAOTA_ADMIN_PASSWORD` trong ô Environment. Mở app là **đăng nhập được ngay**.
   - *Hoặc:* để trống, rồi mở app **ngay khi deploy xong** để tự đặt tên đăng nhập và mật khẩu (ít nhất 8 ký tự). Chú ý: khi chưa có admin thì ai mở link trước sẽ tạo được tài khoản, nên đừng để trống lâu.
   - Vào được rồi thì **bật 2FA**, xem [Bảo mật & tài khoản](../../../docs/14-bao-mat-tai-khoan.md).
3. **Đăng nhập bộ não:** mở App terminal, chạy `claude auth login --claudeai`, mở link rồi dán code. Dùng gói ChatGPT thì mở app rồi đăng nhập ở trang **Models**.

### Cách 2: Docker trên VPS bất kỳ (kéo image về, không cần clone)

> 🛒 **Cần thuê VPS?** [VPS Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) chạy được cả cách này.

```bash
# Máy phải có Docker. Chưa có thì chạy: curl -fsSL https://get.docker.com | sh
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

# Đăng nhập Claude, chỉ làm một lần
docker compose run --rm naota claude auth login --claudeai
# Kéo image về và chạy
docker compose up -d
```
Mở `http://<ip-vps>:7777`, bạn sẽ thấy màn tạo tài khoản admin. Đặt tên đăng nhập và mật khẩu (ít nhất 8 ký tự) ngay sau khi chạy, vì ai mở link trước sẽ tạo được admin. Hoặc đặt sẵn `NAOTA_ADMIN_USER` và `NAOTA_ADMIN_PASSWORD` trong env. Vào được rồi thì bật 2FA.

### Cách 3: Cài thẳng lên Linux hoặc macOS (không dùng Docker)

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```
Script tự cài Python, Node và bốn bộ não CLI (Claude Code, Codex, Antigravity CLI, Grok Build), tạo venv, đăng ký dịch vụ systemd để Naota tự chạy khi máy bật, rồi in ra địa chỉ để mở. Nếu báo Claude chưa đăng nhập thì chạy một lần `claude auth login --claudeai`.

> 🍎 **macOS, mở như một app:** cài xong thì bấm đúp `NAOTA.app` (hoặc `Start NAOTA.command`) để bật server và mở dashboard. `./install.sh` còn cho Naota tự chạy và tự mở dashboard mỗi lần bạn đăng nhập máy. Muốn tắt thì chạy `./bin/naota-autostart.sh uninstall`. Chi tiết ở [bin/README.md](../../../bin/README.md).

### Cách 4: Windows (máy cá nhân)

**Một lệnh cài hết:**

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` làm trọn một lượt:

- Cài Python, venv và thư viện.
- Cài **cả bốn bộ não CLI chạy bằng gói thuê bao** (`claude`, `codex`, `agy`, `grok`).
- Tạo `.env`, giải phóng cổng 7777 và bật server.
- Cuối cùng in ra một bảng: bộ não nào đã sẵn sàng.

Đăng nhập từng bộ não ngay trên **trang Models** của dashboard, không cần gõ lệnh.

Máy không có `winget` để tự cài Python và Node thì cài tay trước: Python 3.12 (nhớ tick "Add python.exe to PATH") và Node.js LTS, rồi chạy lại lệnh trên.

```
Chạy có cửa sổ, xem log tại chỗ:   setup.bat
Từ lần sau chạy ngầm:              start-naota.vbs   (log nằm ở server\naota.log)
Dừng:                              stop-naota.bat
Mở dashboard:                      http://localhost:7777
```

> ⚠️ **Naota đang chạy mà cài thêm một CLI thì phải khởi động lại Naota** (`stop-naota.bat` rồi `start-naota.vbs`). Tiến trình đang chạy chỉ biết PATH của lúc nó mới bật, nên không thấy CLI vừa cài. Khi đó trang Models vẫn báo "CLI chưa cài" dù CLI đã nằm trên ổ đĩa.

> 🪟 **Windows, mở như một app:** sau lần đầu chạy `setup.bat`, từ đó chỉ cần bấm đúp **`NAOTA.bat`**. Server tự chạy ngầm (không có cửa sổ đen), dashboard tự mở thành **cửa sổ riêng**, không có thanh địa chỉ, có ô riêng trên thanh taskbar. Bộ cài cũng cho Naota tự chạy và tự mở dashboard mỗi lần bạn đăng nhập máy. Muốn tắt thì chạy `naota-autostart.bat uninstall` hoặc bấm nút trong Cài đặt.

### Nhiều bản Naota trên cùng một VPS (mỗi bản một link)

Chạy bao nhiêu bản cũng được. Brain, cài đặt và tài khoản của từng bản tách riêng hẳn.
Giữa các bản chỉ cần khác nhau ba giá trị: `NAOTA_NAME`, `NAOTA_HOST_PORT`, `DOMAIN_NAME`.

- **Hostinger:** deploy `docker-compose.hostinger.yml` thêm một stack nữa và điền ba ô đó.
- **VPS bạn tự quản:** chạy proxy chung `docker-compose.proxy.yml` **một lần cho cả máy**. Sau đó
  mỗi bản nằm trong một thư mục riêng, dùng kèm `docker-compose.multi.yml`. Proxy tự thấy bản mới
  và tự xin SSL, nên thêm bản không phải sửa gì ở proxy.
- **Cài thẳng (native):** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Để trống các biến này thì mọi thứ y như cách cài cũ. Hướng dẫn từng bước: **[DEPLOY.md](../../../DEPLOY.md)**.

📄 Các cách khác (tunnel có tên với URL cố định, build từ mã nguồn...) cũng nằm trong **[DEPLOY.md](../../../DEPLOY.md)**.

---

## 🎬 Lần đầu mở Naota

Mở Naota lên, bộ cài đặt sẽ dẫn bạn qua bốn bước:

1. **Tài khoản admin**: đặt mật khẩu. Chạy công khai thì bắt buộc, để người lạ không vào được.
2. **Chọn bộ não**:
   - Đi bằng gói thuê bao thì đăng nhập một lần, không cần API key. Claude Code cất token trong `~/.claude` (trên Docker là một volume riêng nên cập nhật không mất). ChatGPT/Codex đăng nhập ngay trên trang **Models**.
   - Đi bằng API key thì chỉ cần dán key OpenRouter, OpenAI, Gemini hay Anthropic.
   - Thẻ Claude Code có ô **"Chạy bằng"**: giữ gói đang đăng nhập, hoặc chuyển sang API key Anthropic. Hai cách có cùng năng lực, chỉ khác ai trả tiền và ai chịu rủi ro (xem lưu ý ở trên).
3. **Chọn model**: mặc định là Claude Code. Đổi sang nhà cung cấp nào trong **Models** cũng được, và **không mất chức năng nào** ngoài hai thứ chỉ engine CLI có: tác tử phụ chạy song song và nối lại phiên cũ.
4. **Nối kết nối** (không bắt buộc): vào **Kết nối dữ liệu**, chọn dịch vụ trong kho, dán key hoặc quét QR. Từ đó Naota báo cáo bằng số thật của dịch vụ đó.

---

## 📖 Dùng Naota

> 📚 **Hướng dẫn chi tiết:** xem thư mục **[docs/](../../../docs/README.md)**. Mỗi trang nói một chức năng: mở ở đâu, bấm gì, dùng ra sao. Bảng dưới đây là bản đồ nhanh, cột **Chi tiết** dẫn tới trang hướng dẫn.

Thanh bên trái chia các trang thành **6 nhóm**. Nhóm **Nâng cao** gập lại sẵn, bấm tên nhóm để mở:

| Nhóm | Trang | Dùng để | Chi tiết |
|---|---|---|---|
| **Bộ não** | **Bản đồ bộ não** | Màn chính khi mở app: đồ thị tri thức, khung chat (gõ hay nói), cây thư mục brain bên trái. | [Trò chuyện & giọng nói](../../../docs/02-tro-chuyen-va-giong-noi.md) · [Đồ thị tri thức](../../../docs/03-do-thi-tri-thuc.md) |
| | **Trò chuyện** | Khung chat rộng cả màn hình, kèm cột lịch sử hội thoại. | [Phiên hội thoại](../../../docs/04-phien-hoi-thoai.md) |
| | **Tài liệu** | Duyệt brain, **sửa thẳng `.md`/`.txt`**, tìm file theo tên hay nội dung, tải lên tải về. | [Quản lý tệp tin](../../../docs/05-quan-ly-tep-tin.md) |
| | **Ghi nhớ** | Naota tự học vào ghi nhớ, Wiki và kỹ năng sau mỗi cuộc trò chuyện; hoàn tác được. | [Tự học](../../../docs/22-tu-hoc.md) |
| **Đội ngũ** | **Trợ lý** | Trò chuyện với từng trợ lý, chạy quy trình, xem lại lịch sử. | [Agents & Workflows](../../../docs/07-agents-va-workflows.md) |
| | **Team** | Nhiều cộng sự cùng làm trong một team chat. | [Agents & Workflows](../../../docs/07-agents-va-workflows.md) |
| | **Chatbot** | Hòm thư khách, các bot trả lời khách và kênh của chúng, ở cùng một chỗ. | [Chatbot](../../../docs/25-chatbot.md) · [Hội thoại khách](../../../docs/28-hoi-thoai-khach.md) |
| | **Kỹ năng** | Chia nhóm, tìm, **bật tắt**, thêm sửa xoá, nhập xuất skill. | [Skills](../../../docs/06-skills.md) |
| | **Trình duyệt** | Lướt web ngay trên máy đang chạy Naota. | [Trình duyệt](../../../docs/38-trinh-duyet.md) |
| **Công việc** | **Việc cần làm** | Việc Naota làm (hàng đợi do AI tự viết và tự chạy) và việc của bạn. | [Việc (Kanban)](../../../docs/21-viec-kanban.md) · [Việc định kỳ & Nhắc hẹn](../../../docs/08-viec-dinh-ky.md) |
| | **Văn phòng** | Nhân sự số của từng phòng đang làm gì, hỏng ở đâu. | |
| **Kết nối** | **Kết nối dữ liệu** | Kho dịch vụ ngoài, một dịch vụ nối nhiều tài khoản, ba mức quyền. | [Kết nối & số liệu](../../../docs/09-mcp-va-so-lieu.md) |
| | **Chợ ứng dụng** | Trợ lý, kỹ năng, quy trình và công cụ làm sẵn. | |
| | **Kênh của tôi** | Nói chuyện với Naota qua Telegram, Zalo, Slack, WhatsApp trên điện thoại. | [Kênh Telegram](../../../docs/11-telegram.md) · [Kênh Zalo](../../../docs/12-zalo.md) · [Slack và WhatsApp](../../../docs/29-slack-whatsapp.md) |
| | *(terminal)* | `pip install naota-cli` rồi gõ `naota "..."`: thêm một kênh nữa, vẫn cùng một Naota. | [Naota CLI](../../../docs/24-cli-terminal.md) |
| **Nâng cao** | **Terminal** | **Dòng lệnh thật** của máy chạy Naota, mở ngay trong trình duyệt, khỏi cần SSH. | [Terminal](../../../docs/27-tab-code-terminal.md) |
| | **Plugin** | Thêm tool hay hook gốc cho mọi engine bằng một thư mục Python. | [Plugins](../../../docs/20-plugins.md) |
| | **Tích hợp** | Webhook và token API để app khác gọi Naota. | [Bảo mật & tài khoản](../../../docs/14-bao-mat-tai-khoan.md) |
| | **Phiên đăng nhập** | Cookie đăng nhập để Naota dùng lại. | [Kho đăng nhập](../../../docs/33-kho-dang-nhap.md) |
| | **Link chia sẻ** | Mọi link công khai đang mở, thu hồi lúc nào cũng được. | |
| **Hệ thống** | **Chọn Models** | Model chính, các nhà cung cấp, mức suy nghĩ, model cho việc nền. | [Models & engine](../../../docs/10-models-va-engine.md) |
| | **Cài đặt** | Tình trạng hệ thống, giao diện và brain, giọng nói, thương hiệu, tên miền. | [Bắt đầu & thiết lập](../../../docs/01-bat-dau-thiet-lap.md) |
| | **Tài khoản** | Đăng nhập, workspace, bảo mật. | [Bảo mật & tài khoản](../../../docs/14-bao-mat-tai-khoan.md) |
| | **Cập nhật** | Phiên bản đang chạy và tính năng mới. | [Khắc phục sự cố](../../../docs/17-khac-phuc-su-co.md) |

Trang **Mức dùng** (token và chi phí theo ngày, theo nhà cung cấp, theo nguồn) có hướng dẫn ở [Mức dùng](../../../docs/23-muc-dung-token.md).

**Mục lục đủ mọi trang:** [docs/README.md](../../../docs/README.md). Trong đó còn có [Second Brain: bộ nhớ / Wiki / INGEST](../../../docs/13-second-brain-bo-nho-wiki.md), [Sao lưu brain lên GitHub](../../../docs/18-sao-luu-github.md), [Task & Dataview trong note](../../../docs/19-task-va-dataview.md), [Thương hiệu & tên miền riêng](../../../docs/15-thuong-hieu-ten-mien.md), [Cấu hình .env](../../../docs/16-cau-hinh-env.md).

### Mấy việc hay làm

- **Hỏi số:** *"Doanh thu hôm nay thế nào? So với hôm qua?"* Naota gọi đúng kết nối, trả số thật và gợi ý nên làm gì.
- **Nạp tri thức (INGEST):** thả file hay ghi chú vào. Naota tóm tắt, rút ý chính, ghi vào Wiki và gợi ý việc cần làm.
- **Giao việc chạy nền:** vào **Việc cần làm**, giao một mục tiêu bằng lời (ví dụ *"tổng hợp bán hàng tuần này, tìm hàng bán chậm, soạn 3 caption đẩy hàng"*). AI tự viết rõ đầu việc rồi chạy, kết quả gửi về Telegram.
- **Việc định kỳ:** thêm một *việc lặp* (mỗi N phút) hoặc một *nhắc hẹn* (ví dụ 8h30 mỗi sáng).
- **Giọng nói:** bấm mic, nói, Naota đáp bằng giọng.

---

## ⚙️ Cấu hình (`.env`)

Để trống mọi dòng thì Naota vẫn chạy. Chép `env.example` thành `.env`, rồi thêm biến nào bạn cần.

File mẫu **chỉ có dòng `TÊN=giá trị`, không có dòng chú thích nào**, và đó là cố ý. Các nền tảng deploy (như Docker Manager của Hostinger) tự đọc file cấu hình trong repo, rồi biến mọi dòng có dấu `=` thành một biến. Một dòng chú thích sẽ thành biến tên `#`, và cả bảng Environment báo đỏ. **Danh sách đủ mọi biến, có giải thích từng biến: [docs/16-cau-hinh-env.md](../../../docs/16-cau-hinh-env.md).**

| Biến | Dùng để | Mặc định |
|---|---|---|
| `NAOTA_HOST` | Địa chỉ nghe. `127.0.0.1` là chỉ máy này; `0.0.0.0` là công khai | `127.0.0.1` |
| `NAOTA_PORT` | Cổng | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1` hay `0` để ép bật hay tắt việc bắt đăng nhập (mặc định: bật khi nghe công khai) | *(tự chọn)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Tạo sẵn admin khi deploy (nên dùng khi chạy công khai) | - |
| `NAOTA_ALLOWED_HOSTS` | Thêm tên máy vào danh sách được phép (chống CSRF và DNS-rebinding) | localhost và tên miền đã đặt |
| `NAOTA_SECURE_COOKIE` | Ép cookie `Secure`. Chỉ bật khi chắc chắn HTTPS từ đầu tới cuối | *(tự theo tên miền)* |
| `NAOTA_STATE_DIR` | Nơi ghi state (cài đặt, phiên, khoá mã hoá, cấu hình việc định kỳ) | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Thư mục CHA chứa mọi brain | `brains/` (Docker: `/brains`) |
| `OBSIDIAN_VAULT_PATH` | Vault Second Brain có sẵn ở ngoài (nếu bạn đã có) | `vault/` (Docker: `/data/vault`) |
| `CLAUDE_CWD` | Thư mục dự phòng của bộ não Claude (chat vẫn chạy trong thư mục brain) | gốc repo |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` để tắt plugin bạn tự cài (chúng chạy mã Python thật trong server) | *(bật)* |
| `WATCHTOWER_TOKEN` | Token cho nút "Cập nhật ngay" ở bản Docker | `naota-update` |
| `TTS_VOICE` / `TTS_RATE` | Giọng đọc và tốc độ (Edge TTS) | `en-US-EmmaMultilingualNeural` / `+5%` |

Đủ mọi biến: [docs/16 - Cấu hình .env](../../../docs/16-cau-hinh-env.md).

---

## 🔐 Bảo mật

- Chạy công khai thì **phải đăng nhập** trước khi dùng bất cứ chức năng nào, vì bộ não có toàn quyền trên máy.
- Màn chạy lần đầu chỉ hỏi tên đăng nhập và mật khẩu. Trên server công khai, **ai mở link trước khi có admin sẽ tạo được admin**. Vì vậy hãy đặt sẵn admin qua env (`NAOTA_ADMIN_USER` và `NAOTA_ADMIN_PASSWORD`) hoặc tạo tài khoản ngay khi deploy xong, rồi **bật 2FA** (TOTP).
- **Giới hạn số lần đăng nhập** (sai nhiều lần thì khoá tạm), mật khẩu từ 8 ký tự, cookie `secure` khi có HTTPS, phiên hết hạn sau 30 ngày.
- **Chặn CSRF và DNS-rebinding**: request ghi nào mang Origin lạ đều bị từ chối.
- **Khoá bí mật được mã hoá** trong `settings.json` (API key, token OAuth, token bot Telegram, token sao lưu), bằng khoá riêng của máy ở `NAOTA_STATE_DIR/.secret_key`.
- **Plugin bạn tự cài được nạp mặc định, nhưng từng plugin vẫn tắt cho tới khi bạn bật nó trong app.** Muốn tắt hết thì đặt `NAOTA_ENABLE_USER_PLUGINS=false`.
- Vào từ xa thì nên đi qua **HTTPS** (Hostinger `*.hstgr.cloud` hoặc Cloudflare Tunnel). Đừng mở cổng trần ra ngoài.

---

## 🔄 Cập nhật

```bash
# Trên máy bạn, sau khi sửa code: đẩy lên GitHub, CI sẽ tự build image mới lên GHCR
git add -A && git commit -m "..." && git push

# Trên VPS: kéo image mới về và khởi động lại (dữ liệu trong volume KHÔNG mất)
cd naota && ./update.sh
```

Trong app: bấm ô tài khoản ở đáy thanh bên, mở **Cập nhật**, rồi bấm **⬆ Cập nhật ngay** nếu máy hỗ trợ. Có thanh tiến trình, và có nút quay về bản cũ nếu bản mới hỏng.

## 🌐 Vào từ xa (VPS không phải Hostinger)

```bash
docker compose --profile tunnel up -d
# Tìm dòng có link https://xxx.trycloudflare.com
docker compose logs tunnel | grep trycloudflare
```

---

## 🏗️ Bên trong Naota

Đường đi của một yêu cầu:

- **Cửa vào:** trình duyệt (giọng nói và đồ thị), Telegram, Zalo qua MCP.
- **Server:** FastAPI trong `server/`.
- **Bộ não:** Claude Agent SDK (gói Claude), Codex CLI (gói ChatGPT), Grok Build, Antigravity CLI, hoặc các engine API (OpenRouter, OpenAI, Gemini, Anthropic...).
- **MCP Hub:** kho Kết nối dùng chung cho MỌI engine.
- **Second Brain:** vault markdown gồm Memory, Wiki và Sources.

Mã nguồn chia như sau:

- **Backend:** Python FastAPI trong `server/`.
  - Bộ não và engine: `claude_sdk_engine.py` (engine Claude qua Claude Agent SDK), `claude_cli.py` (dựng engine và xác thực cho Claude, Codex), `engine.py` (các engine API cùng vòng gọi tool MCP), `aux_engine.py` (chọn engine cho việc nền và đường dự phòng khi một engine hỏng).
  - Công cụ: `mcp_hub.py`, `mcp_store.py`, `mcp_client.py`, `mcp_catalog.py`, `plugins_host.py`, `oauth_mcp.py`.
  - Việc nền: `self_improve.py` (việc định kỳ), `reminders.py` (nhắc hẹn), `tasks.py` và `task_store.py` (Kanban), `learn.py` (tự học).
  - Dữ liệu: `sessions.py`, `compaction.py`, `git_brain.py`, `media_gc.py`, `usage_index.py` và `usage_store.py`.
  - Kênh: `telegram_bot.py`, `channel_context.py`; Zalo đi qua MCP Hub.
  - Nền móng: `main.py`, `routes/` (tên miền, đồ thị), `config.py`, `web_security.py`, `secrets_store.py`.
- **Frontend:** HTML, CSS, JS thuần trong `dashboard/`. Không dùng framework, nên nhẹ cho VPS.
- **Second Brain:** vault markdown trong `brains/<tên brain>/`, gồm bộ nhớ sống và Wiki cộng dồn.

---

## 🩺 Gặp sự cố

| Hiện tượng | Làm gì |
|---|---|
| Sửa code mà không thấy thay đổi | Sửa file `.py` thì **khởi động lại server** (Windows: `stop-naota.bat` rồi `start-naota.vbs`). Sửa giao diện thì nhấn **Ctrl+Shift+R**. |
| Cổng 7777 bị chiếm, bản mới không lên | Tắt tiến trình cũ TRƯỚC (`stop-naota.bat`, hoặc `taskkill /F /PID <pid>`), rồi bật lại. |
| Hostinger không kéo được image | Để package GHCR ở chế độ **Public**, và chờ GitHub Action build xong (xem tab Actions). |
| Bộ não báo chưa đăng nhập | Vào **Models**, chọn thẻ nhà cung cấp đó, bấm đăng nhập. Hoặc chạy một lần `claude auth login --claudeai` (trên Docker thì chạy trong App terminal). |
| Ảnh cũ trong hội thoại thành ô xám | Đúng như thiết kế: `attachments/` là vùng cache, hết hạn sau 30 ngày hoặc khi chạm 300MB. Xem [Khắc phục sự cố](../../../docs/17-khac-phuc-su-co.md). |

---

## 📂 Các thư mục chính

```
naota/
├── server/              # Backend FastAPI: engine, kết nối, việc nền, kênh, bộ nhớ...
│   └── routes/          # Các route tách riêng (tên miền, đồ thị)
├── dashboard/           # Frontend: giọng nói, đồ thị, bảng điều khiển, mức dùng
│   └── i18n/            # Chữ trên giao diện, mỗi ngôn ngữ một file JSON
├── brains/              # MỌI second brain (brain mặc định: brains/Brain Default)
├── system/              # Đi kèm app: plugin có sẵn, skill hệ thống, kho kết nối mẫu
├── tests/               # Bộ test
├── docs/                # Hướng dẫn chi tiết và mục lục (bản tiếng Anh ở docs/en/)
├── Dockerfile           # Image gồm Python, Node và Claude CLI
├── docker-compose.yml   # Chạy thật (kéo image GHCR), VPS thường, vào qua http://<ip>:7777
├── docker-compose.hostinger.yml  # Cho Hostinger: tên miền và HTTPS qua Traefik (đặt DOMAIN_NAME)
├── docker-compose.https.yml      # HTTPS tự động bằng Caddy cho VPS thường (dùng kèm file trên)
├── install.sh           # Cài thẳng lên Linux/macOS
├── update.sh            # Cập nhật trên VPS
├── env.example          # Mẫu biến môi trường
├── VERSION · CHANGELOG.md
├── QUICKSTART.md        # Bắt đầu nhanh (bản tiếng Anh: QUICKSTART.en.md)
├── DEPLOY.md            # Hướng dẫn deploy chi tiết
└── CLAUDE.md            # "System prompt" và quy ước cho AI agent
```

---

## 🤝 Góp sức

Mọi báo lỗi, góp ý, bản dịch và Pull Request đều được chào đón, viết tiếng Việt hay tiếng Anh đều được.
Trước khi bắt đầu, hãy đọc [hướng dẫn đóng góp](CONTRIBUTING.md) (cách dựng môi trường, chạy test, quy ước code).
Bạn ở nước ngoài thì có [ARCHITECTURE.md](../../../ARCHITECTURE.md) và
[Quy tắc ứng xử](../../../CODE_OF_CONDUCT.md). Lỗi bảo mật thì báo riêng theo [SECURITY.md](../../../SECURITY.md).

---

## 🙏 Nguồn cảm hứng

- **Bộ não:** [Claude Code](https://claude.com/claude-code) và [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) của Anthropic, [Codex CLI](https://developers.openai.com/codex/cli) của OpenAI, cùng API của [OpenRouter](https://openrouter.ai), OpenAI, [Google Gemini](https://ai.google.dev), Anthropic và [Groq](https://groq.com).
- **Chuẩn công cụ:** [Model Context Protocol](https://modelcontextprotocol.io). Cả kho Kết nối của Naota chạy trên chuẩn này.
- Cách làm Second Brain và Bullet Journal bản số.

---

## 📄 Giấy phép

Bản quyền © 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Bảo lưu mọi quyền. Thành viên cộng đồng NAOTA được tải về, cài và dùng miễn phí. Xem [LICENSE](../../../LICENSE).


<div align="center">

Làm bằng ☕ bởi **[Hoàng Ngọc Vương](https://vuong.ai)** · Repo: `github.com/vuongtex/naota`

</div>
