<div align="center">

<img src="../../../dashboard/logo.svg" width="88" alt="Logo NAOTA">

# NAOTA

### Một AI làm việc thay bạn, chạy trên máy của chính bạn, đổi được bộ não lúc nào cũng được. Ghi chú và trí nhớ là của bạn.

Làm bởi **[Hoàng Ngọc Vương](https://vuong.ai)** · [naota.vuong.ai](https://naota.vuong.ai)

[![GitHub stars](https://img.shields.io/github/stars/vuongtex/naota?style=flat&logo=github&label=stars)](https://github.com/vuongtex/naota/stargazers)
[![Last commit](https://img.shields.io/github/last-commit/vuongtex/naota?color=f97316)](https://github.com/vuongtex/naota/commits/main)
[![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab?logo=python&logoColor=white)](../../../requirements.txt)
[![Docker](https://img.shields.io/badge/docker-ghcr.io-2496ed?logo=docker&logoColor=white)](https://github.com/vuongtex/naota/pkgs/container/naota)
[![MCP](https://img.shields.io/badge/tools-Model%20Context%20Protocol-8b5cf6)](https://modelcontextprotocol.io)

<!-- flags:start -->
<p align="center">
<strong>🌐 Có 12 thứ tiếng</strong><br><br>
<a href="../../../README.en.md" title="English"><img src="../../assets/flags/gb.svg" alt="English" width="30"></a>
<img src="../../assets/flags/vn.svg" alt="Tiếng Việt" title="Tiếng Việt" width="30">
<a href="../zh/README.md" title="简体中文"><img src="../../assets/flags/cn.svg" alt="简体中文" width="30"></a>
<a href="../es/README.md" title="Español"><img src="../../assets/flags/es.svg" alt="Español" width="30"></a>
<a href="../ja/README.md" title="日本語"><img src="../../assets/flags/jp.svg" alt="日本語" width="30"></a>
<a href="../hi/README.md" title="हिन्दी"><img src="../../assets/flags/in.svg" alt="हिन्दी" width="30"></a>
<a href="../pt-BR/README.md" title="Português"><img src="../../assets/flags/br.svg" alt="Português" width="30"></a>
<a href="../ko/README.md" title="한국어"><img src="../../assets/flags/kr.svg" alt="한국어" width="30"></a>
<a href="../ru/README.md" title="Русский"><img src="../../assets/flags/ru.svg" alt="Русский" width="30"></a>
<a href="../de/README.md" title="Deutsch"><img src="../../assets/flags/de.svg" alt="Deutsch" width="30"></a>
<a href="../fr/README.md" title="Français"><img src="../../assets/flags/fr.svg" alt="Français" width="30"></a>
<a href="../id/README.md" title="Bahasa Indonesia"><img src="../../assets/flags/id.svg" alt="Bahasa Indonesia" width="30"></a>
</p>
<!-- flags:end -->

[🇬🇧 English](../../../README.en.md) · 🇻🇳 **Tiếng Việt** · [🇨🇳 简体中文](../zh/README.md) · [🇪🇸 Español](../es/README.md) · [🇯🇵 日本語](../ja/README.md) · [🇮🇳 हिन्दी](../hi/README.md) · [🇧🇷 Português](../pt-BR/README.md) · [🇰🇷 한국어](../ko/README.md) · [🇷🇺 Русский](../ru/README.md) · [🇩🇪 Deutsch](../de/README.md) · [🇫🇷 Français](../fr/README.md) · [🇮🇩 Bahasa Indonesia](../id/README.md) · [🌍 Giúp dịch](CONTRIBUTING.md#dịch-thuật)

</div>

> Đây là hướng dẫn đầy đủ bằng tiếng Việt. Trang đầu ngắn gọn nằm ở [README.md](../../../README.md), bản tiếng Anh ở [README.en.md](../../../README.en.md). Hướng dẫn từng chức năng nằm trong [docs/](../../README.md).

## Cài đặt

Chọn dòng hợp với máy của bạn, dán vào cửa sổ lệnh. Một dòng đó làm hết mọi việc.

| Máy của bạn | Dán dòng này |
|---|---|
| **Windows** | `git clone https://github.com/vuongtex/naota.git naota; cd naota; powershell -ExecutionPolicy Bypass -File install.ps1` |
| **Linux hoặc macOS** | `git clone https://github.com/vuongtex/naota.git naota && cd naota && chmod +x install.sh && ./install.sh` |
| **Docker** | `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml && docker compose up -d` |

Ngại gõ lệnh? Mở Claude Code hoặc Codex, đưa nó link repo này rồi nói *"cài NAOTA giúp tôi"*. Nó sẽ chạy đúng dòng đó.

Cài xong thì mở **http://localhost:7777**. Bộ cài mang về Python, file `.env` và bốn bộ não chạy bằng gói thuê bao bạn có thể đang trả sẵn: `claude`, `codex`, `agy` và `grok`. Bạn đăng nhập từng bộ não ngay trên trang **Chọn Models**. Không phải gõ lệnh nào nữa.

Muốn có biểu tượng app như mọi phần mềm khác? Bộ cài cho Windows và macOS nằm trong [QUICKSTART.md](../../../QUICKSTART.md).

> **Nên biết:** Naota đang chạy mà bạn cài thêm một CLI thì phải **khởi động lại Naota**. Chương trình đang chạy chỉ biết PATH của lúc nó mới bật, nên chưa thấy CLI mới cho tới khi bật lại.

![Cửa sổ lệnh chạy dòng cài: Python, bốn bộ não chạy bằng gói thuê bao và file .env lần lượt vào máy, rồi NAOTA báo đã chạy ở http://localhost:7777](../../assets/diagrams/install-terminal.svg)

## Naota là gì?

NAOTA không phải một khung chat. Nó là một AI làm ra việc. Nó đọc và ghi file. Nó gọi các dịch vụ bạn đã nối. Nó chạy kỹ năng. Nó nhận việc chạy nền, và tự đặt lịch được.

Bạn dùng nó trên một bảng điều khiển. Gõ chữ hay nói đều được. Phía sau là một **Second Brain**: một thư mục ghi chú, trí nhớ và trang wiki, dày lên sau mỗi lần dùng.

Ba ý chạy xuyên suốt:

- **Bạn chọn bộ não, đổi ngày nào cũng được.** Dùng gói Claude, ChatGPT, Grok hay Google bạn đang có, hoặc chỉ cần một API key.
- **Công cụ đi theo Naota: năng lực nằm ở Naota, không nằm ở model.** Bộ não nào cũng nhận cùng một bộ công cụ. Đổi bộ não không mất gì.
- **Chỉ dùng số thật.** Nối app bán hàng, quảng cáo, lịch hay email, Naota báo cáo từ đó. Nguồn nào chưa nối thì nó nói thẳng là chưa có, không đoán.

![Một câu chat đi vào NAOTA, NAOTA chọn cách nhẹ nhất để xong việc: trả lời thẳng, xếp một việc, tạo agent, workflow, nhắc hẹn hay vòng lặp](../../assets/diagrams/chat-to-action.svg)

## Việc của bạn vẫn là của bạn

Phần lớn app AI giữ lại mọi thứ bạn dựng bên trong nó. Lịch sử chat, trí nhớ về bạn, hướng dẫn riêng và các tự động hoá đều nằm trên máy chủ của hãng. Có model tốt hơn ở chỗ khác thì bạn phải làm lại từ đầu. Hãng tăng giá hay bỏ model thì bạn không có đường lùi.

NAOTA làm ngược lại. Model là đồ thuê. Bộ não là của bạn. Mọi thứ bạn dựng là file trên ổ đĩa của bạn:

| Bạn tích luỹ | Cất ở đâu | Dạng file |
|---|---|---|
| Lịch sử trò chuyện | `conversations.db` trên máy hay VPS của bạn, mọi bộ não dùng chung | SQLite, tìm được toàn văn |
| Trí nhớ về bạn | `memory/` trong brain: `MEMORY.md` và mỗi điều nhớ một file | Markdown |
| Tri thức | Thư mục Wiki và Sources của brain | Markdown, Obsidian mở được |
| Kỹ năng | `skills/<tên>/SKILL.md` | Markdown |
| Agent và workflow | `agents/*.md` và `workflows/*.md` | Markdown có front matter |
| Vòng lặp và nhắc hẹn | `Naota/loops/*.md` và `Naota/reminders.json` | Markdown và JSON |

Nhờ vậy:

- **Có model mới thì đổi ở trang Chọn Models rồi làm tiếp.** Bộ não mới đọc cùng trí nhớ, chạy cùng kỹ năng, agent và workflow.
- **Trộn nhiều bộ não.** Model mạnh để trò chuyện, model rẻ cho việc nền, Ollama trên máy cho ghi chú riêng tư. Tất cả cùng làm trên một brain.
- **Không có Naota vẫn đọc được.** Đó là markdown thường. Lỡ mai Naota không còn, ghi chú của bạn vẫn nằm đó.
- **Mọi thay đổi đều hoàn tác được.** Mỗi lần tự học là một commit git. Cả brain đồng bộ được lên repo GitHub riêng tư của bạn, laptop và VPS dùng chung.
- **Không có máy chủ Naota nào đứng giữa.** Yêu cầu chỉ đi tới đúng hãng model bạn chọn. Dùng Ollama trên máy thì không gì ra khỏi máy.

## Các bộ não cắm vào được

Hiện NAOTA chạy được với **15 nhà cung cấp**. Bạn chọn ở trang **Chọn Models**.

![Lõi NAOTA ở giữa, bộ công cụ bao quanh: MCP Hub, Skills, Second Brain, Tasks, Schedules, Plugins. Các bộ não lần lượt cắm vào mà công cụ nào cũng vẫn sáng](../../assets/diagrams/swappable-brain.svg)

**Chạy bằng gói bạn đang trả** (không phải mua API key):

- **Claude Code**: gói Claude của bạn, hoặc API key Anthropic nếu muốn.
- **ChatGPT qua Codex**: gói ChatGPT của bạn.
- **Grok Build**: gói SuperGrok hoặc X Premium+.
- **Antigravity CLI**: gói Google của bạn, cùng danh sách model với Antigravity IDE, có cả model Claude.

**Chỉ cần API key:** OpenRouter (hàng trăm model sau một key), OpenAI API, Anthropic API, Google Gemini, Groq, DeepSeek và Ollama Cloud.

**Đường khác:** Ollama chạy ngay trên máy bạn (miễn phí), mọi endpoint nói chuẩn OpenAI hoặc Anthropic, và Muse của Meta qua Muse Gateway (đường không chính thức, dán cookie tài khoản).

Bộ não nào cũng dùng được các kết nối, đọc ghi brain, chạy kỹ năng, xếp việc, tạo agent, workflow, vòng lặp và nhắc hẹn. Bộ não API có dòng lệnh thật và tìm web qua công cụ riêng của Naota. Bộ não CLI có thêm dòng lệnh gốc, công cụ web, tác tử phụ chạy song song, và nối lại được phiên cũ.

> ⚠️ **Trước khi cho gói thuê bao chạy việc suốt ngày.** Anthropic bán gói Claude Pro và Max cho việc dùng cá nhân bình thường. Chạy nền liên tục (vòng lặp, nhắc hẹn, hàng đợi việc, chatbot), chạy trên VPS, hay nhiều người dùng chung một tài khoản là vượt ra ngoài phạm vi đó. Tài khoản có thể bị khoá, dù tới giờ chưa người dùng Naota nào báo gặp. Nếu bạn gặp, hãy báo qua [Issues](https://github.com/vuongtex/naota/issues/new/choose). Naota không đọc token đăng nhập của bạn, nó chạy đúng chương trình `claude`. Nhưng như vậy vẫn không biến việc chạy 24/7 thành được phép. Muốn yên tâm thì vào trang Chọn Models, cho Claude Code chạy bằng **API key**, hoặc chuyển việc nền sang nhà cung cấp khác. Gói của xAI cũng nên cẩn thận như vậy. Xem `server/claude_auth.py`.

## Làm được những gì

![Đồ thị tri thức lớn dần: ghi chú và liên kết lần lượt hiện ra, Second Brain đi từ vài ghi chú lên hơn một nghìn](../../assets/diagrams/second-brain-grows.svg)

**Trò chuyện với nó**

- Bạn nói, nó đáp bằng giọng, rảnh cả hai tay. Edge TTS miễn phí và bật sẵn; giọng OpenAI và ElevenLabs cũng dùng được.
- Cuộc trò chuyện được lưu, mở lại được, tìm được theo từng chữ. Cuộc dài thì được tóm lại chứ không bị cắt.
- Gọi cùng một Naota từ bảng điều khiển web, Telegram, Slack, WhatsApp, Zalo hay cửa sổ lệnh ([cài Slack và WhatsApp](../../29-slack-whatsapp.md)).
- Bạn viết tiếng gì nó đáp tiếng đó. Màn hình có tiếng Anh và tiếng Việt.

**Ghi nhớ**

- Brain là một thư mục markdown có trí nhớ dài hạn, Wiki và nguồn thô (Sources). Obsidian mở được.
- Đồ thị tri thức cho thấy ghi chú nối nhau qua `[[wikilink]]`. Mất mạng vẫn chạy.
- Sau mỗi cuộc trò chuyện, Naota ghi lại điều đáng giữ: trí nhớ, trang wiki, kỹ năng. Mỗi lần là một commit git, nên một chạm là hoàn tác.
- Sao lưu mọi brain lên repo GitHub riêng tư, đồng bộ hai chiều.

**Làm việc khi bạn vắng mặt**

- **Việc cần làm**: tả mục tiêu bằng lời thường. AI tự viết rõ đầu việc, chọn người làm, chạy nền, chỉ gọi bạn khi có gì bất thường.
- **Vòng lặp và nhắc hẹn**: việc chạy theo chu kỳ, theo giờ cố định hay theo lịch cron. Việc nào cũng tự kiểm kết quả.
- **Agent và workflow**: trợ lý có trí nhớ riêng, nối thành chuỗi bước kiểm lẫn nhau.
- **Chatbot**: đặt một agent tiếp khách trên Telegram, Slack, WhatsApp, Lark hay Zalo. Tin của khách về chung một hòm thư, bạn vào nói thay lúc nào cũng được.

**Nối công cụ của bạn**

- Một kho kết nối. Một dịch vụ giữ được nhiều tài khoản, mỗi tài khoản một mức quyền, việc nào vượt quyền thì Naota chặn hẳn.
- Thêm cách làm thành kỹ năng (skill), hoặc thêm công cụ Python thật thành plugin. Bộ não nào cũng dùng được cả hai.
- Tạo ảnh bằng gói ChatGPT bạn đã đăng nhập.
- Xem token và chi phí theo ngày, theo nhà cung cấp, tách riêng phần bạn gõ và phần chạy nền.

![Bảng việc trong đêm: thẻ tự đi từ Queued sang Running, Review rồi Done, sáng ra báo cáo đã nằm trên Telegram](../../assets/diagrams/background-work.svg)

**Các phần nối với nhau thế nào**

```mermaid
flowchart TB
    In["Bạn: bảng điều khiển, giọng nói, Telegram, Zalo, CLI"] --> Core["Server NAOTA (FastAPI)"]
    Jobs["Việc, vòng lặp, nhắc hẹn"] --> Core
    Core --> Pick{"Bộ não nào?"}
    Pick --> Plans["CLI chạy bằng gói: Claude Code, Codex, Grok Build, Antigravity"]
    Pick --> Keys["Bộ não API: OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama"]
    Plans --> Hub["MCP Hub: một bộ công cụ cho mọi bộ não"]
    Keys --> Hub
    Hub --> Brain[("Second Brain: trí nhớ, wiki, nguồn")]
    Hub --> Apps["Dịch vụ của bạn: bán hàng, quảng cáo, lịch, email"]
```

Server nằm trong `server/`. Bảng điều khiển là HTML, CSS và JavaScript thuần trong `dashboard/`, không có bước build, nên nhẹ trên VPS nhỏ. Chữ trên màn hình nằm trong `dashboard/i18n/`. Mỗi brain là một thư mục trong `brains/<tên brain>/`.

## Các cách cài khác

> 🔒 Bộ não AI có **toàn quyền** trên máy nó chạy. Vì vậy khi NAOTA mở ra internet (Docker, VPS, Hostinger), nó **luôn bắt đăng nhập**. Màn đầu tiên sẽ mời bạn tạo tài khoản hoặc đăng nhập.

### Docker Manager của Hostinger: có tên miền và HTTPS sau một cú bấm

> 🛒 **Chưa có VPS?** [Thuê VPS Hostinger ở đây](https://www.hostinger.com?REFERRALCODE=VUONGTEX). VPS có sẵn Docker Manager nên cài NAOTA chỉ một cú bấm.

Trên VPS, mở **Docker Manager → Compose → URL**, dán link này rồi bấm **Deploy**:

```
https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
```

Ô **Environment** chỉ còn 3 trường cần điền: `DOMAIN_NAME`, `NAOTA_ADMIN_USER` và `NAOTA_ADMIN_PASSWORD`. Muốn Naota tự cập nhật mỗi ngày thì thêm `NAOTA_AUTO_UPDATE=true`.

`DOMAIN_NAME` giúp Traefik của Hostinger cấp HTTPS:

- **Địa chỉ miễn phí:** `DOMAIN_NAME=naota.<hostname-vps>.hstgr.cloud`. Hostname xem ở hPanel → VPS, ví dụ `naota.srv1234567.hstgr.cloud`.
- **Tên miền của bạn:** `DOMAIN_NAME=tenmien.com`, rồi trỏ bản ghi A về IP của VPS.

Chờ một tới ba phút để có chứng chỉ, rồi mở `https://<DOMAIN_NAME>`. VPS Ubuntu trơn không có Traefik vẫn dùng được link đó: `naota-gateway` (Caddy) đi kèm sẽ tự xin chứng chỉ khi cổng 80 và 443 còn trống.

Ba việc làm một lần:

1. **Để image ở chế độ công khai:** GitHub → repo → **Packages** → `naota` → *Package settings* → Visibility = **Public**.
2. **Tạo admin:** điền `NAOTA_ADMIN_USER` và `NAOTA_ADMIN_PASSWORD`, hoặc mở app ngay khi deploy xong để tự tạo. Chưa có admin thì ai mở link trước sẽ tạo được. Vào rồi thì bật 2FA ([Bảo mật và tài khoản](../../14-bao-mat-tai-khoan.md)).
3. **Nối một bộ não:** mở trang **Chọn Models** rồi đăng nhập.

Thêm chi tiết: [DEPLOY.md](../../../DEPLOY.md).

### Docker trên VPS bất kỳ, không cần clone

> 🛒 **Cần VPS?** [VPS Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) cũng chạy được cách này.

```bash
# Cần có Docker. Chưa có thì chạy:  curl -fsSL https://get.docker.com | sh
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml

docker compose run --rm naota claude auth login --claudeai   # không bắt buộc: đăng nhập Claude một lần
docker compose up -d                                          # kéo image về và chạy
```

Mở `http://<ip-vps>:7777` và đặt ngay tên đăng nhập, mật khẩu admin (từ 8 ký tự). Cũng có thể đặt sẵn `NAOTA_ADMIN_USER` và `NAOTA_ADMIN_PASSWORD`. Sau đó bật 2FA.

Chưa có tên miền mà muốn vào từ ngoài? Chạy `docker compose --profile tunnel up -d`, rồi `docker compose logs tunnel | grep trycloudflare` sẽ in ra một link HTTPS.

### Linux hoặc macOS không dùng Docker

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

Script cài Python, Node và các bộ não CLI, tạo venv, cho Naota tự chạy khi bật máy, rồi in ra địa chỉ để mở.

🍎 **Trên Mac, mở như một app:** bấm đúp `NAOTA.app` (hoặc `Start NAOTA.command`). `./install.sh` còn cho Naota tự chạy và mở bảng điều khiển mỗi lần bạn đăng nhập máy. Muốn tắt: `./bin/naota-autostart.sh uninstall`. Chi tiết ở [bin/README.md](../../../bin/README.md).

### Windows, trên máy của bạn

```powershell
git clone https://github.com/vuongtex/naota.git naota; cd naota
powershell -ExecutionPolicy Bypass -File install.ps1
```

`install.ps1` làm trọn một lượt: Python, venv và thư viện, bốn bộ não chạy bằng gói (`claude`, `codex`, `agy`, `grok`), file `.env`, giải phóng cổng 7777 và bật server. Cuối cùng nó in một bảng cho biết bộ não nào đã sẵn sàng. Máy không có `winget` thì tự cài Python 3.12 (nhớ tick "Add python.exe to PATH") và Node.js LTS trước, rồi chạy lại.

```
Chạy có cửa sổ, xem log tại chỗ:   setup.bat
Từ lần sau chạy ngầm:              start-naota.vbs   (log ở server\naota.log)
Dừng:                              stop-naota.bat
Bảng điều khiển:                   http://localhost:7777
```

🪟 **Mở như một app:** sau lần chạy đầu, bấm đúp **`NAOTA.bat`**. Server chạy ngầm, bảng điều khiển mở trong **cửa sổ riêng** có ô riêng trên thanh taskbar. Bộ cài cũng cho Naota tự chạy mỗi lần bạn đăng nhập máy. Muốn tắt thì chạy `naota-autostart.bat uninstall` hoặc bấm nút trong Cài đặt.

### Nhiều bản Naota trên cùng một VPS

Mỗi bản giữ brain, cài đặt và tài khoản riêng. Giữa các bản chỉ khác ba giá trị: `NAOTA_NAME`, `NAOTA_HOST_PORT` và `DOMAIN_NAME`.

- **Hostinger:** deploy `docker-compose.hostinger.yml` thêm một stack nữa và điền ba ô đó.
- **VPS bạn tự quản:** chạy proxy chung `docker-compose.proxy.yml` một lần cho cả máy. Rồi mỗi bản một thư mục riêng, dùng kèm `docker-compose.multi.yml`. Proxy tự thấy bản mới và tự xin SSL.
- **Không dùng Docker:** `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`.

Hướng dẫn từng bước nằm trong [DEPLOY.md](../../../DEPLOY.md).

## Lần đầu mở Naota

Lần đầu mở NAOTA, một trình hướng dẫn ngắn dẫn bạn qua bốn bước, theo ngôn ngữ của trình duyệt:

1. **Tài khoản admin.** Bắt buộc khi chạy công khai, để người lạ không vào được.
2. **Chọn bộ não.** Đăng nhập một lần bằng gói thuê bao, hoặc dán API key. Thẻ Claude Code có công tắc **Đang dùng**: gói đang đăng nhập, hoặc API key Anthropic.
3. **Chọn model.** Sau này đổi nhà cung cấp vẫn giữ đủ mọi tính năng.
4. **Nối kết nối** nếu muốn. Mở **Kết nối dữ liệu**, chọn dịch vụ, dán key hoặc quét mã QR. Từ đó Naota báo cáo bằng số thật của dịch vụ đó.

## Đi lại trong app

Các trang hay dùng nằm trên cùng của thanh bên trái, dưới đó là **6 nhóm**. Hai trang ít dùng (Phiên đăng nhập, Link chia sẻ) nằm trong mục **Nâng cao** ở cuối. Muốn xếp khác thì bấm **Sắp xếp menu** ở cuối thanh: kéo để đổi chỗ, bấm hình con mắt để ẩn hoặc hiện. Trang nào cũng có hướng dẫn trong [docs/](../../README.md).

| Nhóm | Các trang | Đọc thêm |
|---|---|---|
| Hằng ngày (trên cùng) | Bản đồ bộ não, Trò chuyện, Chatbot, Việc cần làm | [Trò chuyện và giọng nói](../../02-tro-chuyen-va-giong-noi.md) · [Đồ thị tri thức](../../03-do-thi-tri-thuc.md) · [Phiên hội thoại](../../04-phien-hoi-thoai.md) · [Chatbot](../../25-chatbot.md) · [Hội thoại khách](../../28-hoi-thoai-khach.md) · [Việc (Kanban)](../../21-viec-kanban.md) · [Việc định kỳ và nhắc hẹn](../../08-viec-dinh-ky.md) |
| **Đội ngũ** | Trợ lý, Team, Kỹ năng, Văn phòng | [Agents và Workflows](../../07-agents-va-workflows.md) · [Skills](../../06-skills.md) |
| **Kiến thức** | Tài liệu, Ghi nhớ | [Quản lý tệp tin](../../05-quan-ly-tep-tin.md) · [Tự học](../../22-tu-hoc.md) |
| **Kết nối** | Kết nối dữ liệu, Kênh của tôi, Chợ ứng dụng, Plugin, Tích hợp | [Kết nối và số liệu](../../09-mcp-va-so-lieu.md) · [Telegram](../../11-telegram.md) · [Zalo](../../12-zalo.md) · [Plugins](../../20-plugins.md) |
| **Công cụ** | Trình duyệt, Terminal | [Trình duyệt](../../38-trinh-duyet.md) · [Terminal](../../27-tab-code-terminal.md) |
| **Hệ thống** | Chọn Models, Cài đặt, Tài khoản | [Models và engine](../../10-models-va-engine.md) · [Bắt đầu và thiết lập](../../01-bat-dau-thiet-lap.md) · [Bảo mật và tài khoản](../../14-bao-mat-tai-khoan.md) · [Mức dùng](../../23-muc-dung-token.md) · [Naota CLI](../../24-cli-terminal.md) |
| **Nâng cao** | Phiên đăng nhập, Link chia sẻ | [Kho đăng nhập](../../33-kho-dang-nhap.md) |

Nên xem thêm: [Second Brain: bộ nhớ, Wiki và INGEST](../../13-second-brain-bo-nho-wiki.md) · [Sao lưu lên GitHub](../../18-sao-luu-github.md) · [Task và Dataview trong ghi chú](../../19-task-va-dataview.md) · [Thương hiệu và tên miền riêng](../../15-thuong-hieu-ten-mien.md) · [Khắc phục sự cố](../../17-khac-phuc-su-co.md)

Mấy việc thử ngay ngày đầu:

- **Hỏi số:** *"Doanh thu hôm nay so với hôm qua thế nào?"* Naota hỏi đúng kết nối, trả số thật kèm một hai gợi ý.
- **Đưa nó một file:** thả vào một tài liệu hay ghi chú. Naota tóm tắt, rút ý chính, ghi vào Wiki và gợi ý bước tiếp.
- **Giao một việc:** ở trang **Việc cần làm**, bấm **Giao việc cho Naota** rồi viết kiểu *"tổng hợp bán hàng tuần này, tìm hàng bán chậm, soạn ba bài đẩy hàng"*. Nó tự lên kế hoạch, chạy rồi báo lại.
- **Đặt nhắc hẹn:** *"8h30 sáng các ngày trong tuần, nhắc tôi xem ngân sách quảng cáo"*. Nói trong chat là được; nhắc hẹn hiện trong danh sách việc lặp ở trang Việc cần làm.
- **Dùng giọng nói:** bấm mic, hoặc bật chế độ rảnh tay, rồi cứ nói.

## Cấu hình trong .env

Để trống mọi dòng thì Naota vẫn chạy. Chép `env.example` thành `.env` rồi chỉ thêm thứ bạn cần. Mọi biến đều có giải thích ở [docs/16-cau-hinh-env.md](../../16-cau-hinh-env.md).

| Biến | Dùng để | Mặc định |
|---|---|---|
| `NAOTA_HOST` | Địa chỉ nghe. `127.0.0.1` là chỉ máy này, `0.0.0.0` là mở ra mạng | `127.0.0.1` |
| `NAOTA_PORT` | Cổng | `7777` |
| `NAOTA_REQUIRE_LOGIN` | `1` hay `0` để ép bật hay tắt bắt đăng nhập (mặc định bật khi server công khai) | *(tự chọn)* |
| `NAOTA_ADMIN_USER` / `NAOTA_ADMIN_PASSWORD` | Tạo sẵn admin khi deploy | - |
| `NAOTA_ALLOWED_HOSTS` | Thêm tên máy được chấp nhận (chống CSRF và DNS rebinding) | localhost và tên miền của bạn |
| `NAOTA_STATE_DIR` | Nơi cất cài đặt, phiên và khoá mã hoá | `server/` (Docker: `/data/state`) |
| `BRAINS_DIR` | Thư mục chứa mọi brain | `brains/` (Docker: `/brains`) |
| `NAOTA_ENABLE_USER_PLUGINS` | `false` để tắt plugin bạn tự thêm (chúng chạy mã Python thật trong server) | *(bật)* |
| `TTS_VOICE` / `TTS_RATE` | Giọng Edge TTS nào đọc, và đọc nhanh cỡ nào | `en-US-EmmaMultilingualNeural` / `+5%` |

## Giữ an toàn

- Trên server công khai, chưa đăng nhập thì không chức năng nào chạy, vì bộ não có toàn quyền trên máy.
- 2FA bằng app xác thực, giới hạn số lần đăng nhập sai, mật khẩu từ 8 ký tự, cookie `Secure` khi có HTTPS, phiên hết hạn sau 30 ngày.
- Yêu cầu ghi đến từ nguồn lạ đều bị từ chối (chống CSRF và DNS rebinding).
- API key, token OAuth và token bot trong `settings.json` được mã hoá bằng khoá riêng của từng máy.
- Plugin bạn tự thêm được nạp sẵn, nhưng từng cái vẫn tắt cho tới khi bạn bật trong app. `NAOTA_ENABLE_USER_PLUGINS=false` tắt hết.
- Mức quyền của kết nối do chính Naota giữ, không phó mặc cho model. Tài khoản chỉ đọc thì không gửi, không trả tiền, không đăng bài được.

Thấy lỗ hổng bảo mật? Hãy làm theo [SECURITY.md](../../../SECURITY.md) thay vì mở issue công khai.

## Cập nhật

Trong app, bấm số phiên bản ở đáy cột bên trái để mở **Cập nhật**, rồi bấm **Cập nhật ngay**. Có thanh tiến trình, và quay về bản cũ được nếu bản mới có vấn đề. Trên VPS: `cd naota && ./update.sh` kéo image mới về rồi khởi động lại. Dữ liệu trong volume vẫn giữ nguyên.

## Khi có trục trặc

| Bạn thấy gì | Làm gì |
|---|---|
| Trang Chọn Models báo thiếu CLI dù bạn đã cài | **Khởi động lại Naota.** Chương trình đang chạy vẫn giữ PATH cũ. |
| Cổng 7777 bị chiếm, bản mới không lên | Tắt bản cũ trước (`stop-naota.bat`, hoặc tắt tiến trình đó), rồi bật lại. |
| Hostinger không kéo được image | Để package GHCR ở chế độ **Public** và chờ GitHub build xong. |
| Bộ não báo chưa đăng nhập | Vào **Chọn Models**, mở thẻ của nhà cung cấp đó và đăng nhập. |

Thêm cách gỡ ở [docs/17-khac-phuc-su-co.md](../../17-khac-phuc-su-co.md).

## Trong repo có gì

```
naota/
├── server/          # Phần lõi: bộ não, kết nối, việc nền, kênh, trí nhớ
├── dashboard/       # Màn hình (JavaScript thuần, không build)
│   └── i18n/        # Chữ trên màn hình, mỗi ngôn ngữ một file JSON
├── brains/          # Mọi Second Brain (brain đầu tiên là brains/Brain Default)
├── system/          # Đi kèm app: plugin có sẵn, kỹ năng hệ thống, danh sách kết nối
├── docs/            # Hướng dẫn: tiếng Việt ở docs/, tiếng Anh ở docs/en/, bản dịch ở docs/i18n/
├── tests/           # Test Python và JavaScript (python tests/run.py)
├── install.sh, install.ps1, update.sh   # script cài và cập nhật
├── Dockerfile, docker-compose*.yml      # phần dựng container
└── CLAUDE.md        # System prompt mà NAOTA chạy theo
```

## Ngôn ngữ

| Phần | Ngôn ngữ |
|---|---|
| **Câu trả lời của Naota** | Mọi ngôn ngữ. Bạn viết tiếng gì nó đáp tiếng đó, hoặc theo tiếng bạn đặt trong Cài đặt |
| **Màn hình và thông báo của server** | 🇬🇧 English · 🇻🇳 Tiếng Việt, mỗi thiết bị một lựa chọn cho tới khi bạn chọn |
| **Danh sách kết nối, plugin, file mẫu của brain mới** | 🇬🇧 English · 🇻🇳 Tiếng Việt |
| **Trang này và trang bắt đầu nhanh** | 🇬🇧 English · 🇻🇳 Tiếng Việt · 🇨🇳 简体中文 · 🇪🇸 Español · 🇯🇵 日本語 · 🇮🇳 हिन्दी · 🇧🇷 Português · 🇰🇷 한국어 · 🇷🇺 Русский · 🇩🇪 Deutsch · 🇫🇷 Français · 🇮🇩 Bahasa Indonesia |
| **Hướng dẫn đầy đủ** | 🇬🇧 English · 🇻🇳 Tiếng Việt |

Thêm một ngôn ngữ là thêm dữ liệu, không phải sửa mã: một dòng trong `server/lang_registry.py` và một file `dashboard/i18n/<mã>.json`, muốn thì thêm `system/mcp-catalog.<mã>.json`. Chỗ nào chưa dịch thì hiện tiếng Anh. Muốn giúp dịch? Xem [hướng dẫn góp sức](CONTRIBUTING.md#dịch-thuật).

## Góp sức

Báo lỗi, góp ý, bản dịch và Pull Request đều được chào đón, viết tiếng Việt hay tiếng Anh đều được.

- [Hướng dẫn góp sức](CONTRIBUTING.md): dựng bản để làm việc, chạy test (`python tests/run.py`), cách viết code.
- [ARCHITECTURE.md](../../../ARCHITECTURE.md): các phần nối với nhau ra sao, kèm bản đồ các module của server.
- [Mẫu issue](https://github.com/vuongtex/naota/issues/new/choose): báo lỗi, xin tính năng, nhận dịch.

Hãy giữ đúng [Quy tắc ứng xử](../../../CODE_OF_CONDUCT.md), và báo lỗi bảo mật riêng như [SECURITY.md](../../../SECURITY.md) hướng dẫn.

Thấy NAOTA có ích thì bấm ⭐ cho repo, người khác sẽ dễ tìm thấy hơn.

[![Star History Chart](https://api.star-history.com/svg?repos=vuongtex/naota&type=Date)](https://star-history.com/#vuongtex/naota&Date)

## Giấy phép

Bản quyền © 2026 Hoàng Ngọc Vương ([vuong.ai](https://vuong.ai)). Bảo lưu mọi quyền. Thành viên cộng đồng NAOTA được tải về, cài và dùng miễn phí. Xem [LICENSE](../../../LICENSE).

NAOTA làm việc cùng bộ não và công cụ của các hãng khác: [Claude Code](https://claude.com/claude-code) và [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) của Anthropic, [Codex CLI](https://developers.openai.com/codex/cli) của OpenAI, [Grok Build](https://x.ai) của xAI, [Antigravity](https://antigravity.google) của Google, cùng API của [OpenRouter](https://openrouter.ai), [Google Gemini](https://ai.google.dev), [Groq](https://groq.com) và [Ollama](https://ollama.com). Mọi kết nối chạy trên [Model Context Protocol](https://modelcontextprotocol.io).

<p align="center">Làm bằng ☕ tại Việt Nam bởi <b><a href="https://vuong.ai">Hoàng Ngọc Vương</a></b></p>
