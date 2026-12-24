# NAOTA - Bắt đầu nhanh

*[English](QUICKSTART.en.md) · **Tiếng Việt** · [简体中文](docs/i18n/zh/QUICKSTART.md) · [Español](docs/i18n/es/QUICKSTART.md) · [日本語](docs/i18n/ja/QUICKSTART.md) · [हिन्दी](docs/i18n/hi/QUICKSTART.md) · [Português](docs/i18n/pt-BR/QUICKSTART.md) · [한국어](docs/i18n/ko/QUICKSTART.md) · [Русский](docs/i18n/ru/QUICKSTART.md) · [Deutsch](docs/i18n/de/QUICKSTART.md) · [Français](docs/i18n/fr/QUICKSTART.md) · [Bahasa Indonesia](docs/i18n/id/QUICKSTART.md)*

Trang này giúp bạn chạy được NAOTA chỉ trong vài phút. Muốn đọc kỹ từng phần thì vào [docs/](docs/README.md).

## Cài trên máy tính của bạn (Windows, macOS)

Naota cài giống một ứng dụng thường: tải một file, mở ra, rồi mỗi ngày bấm vào biểu tượng NAOTA là dùng. Bộ cài tự xem máy còn thiếu gì (Git, Python, Node, các bộ não AI) và cài nốt phần thiếu.

- **Windows 10 hoặc 11:** tải [Naota-Setup.exe](https://github.com/vuongtex/naota/releases/download/desktop/Naota-Setup.exe), bấm đúp vào file, rồi cứ bấm Next cho tới cuối. Cửa sổ Setup hiện từng bước đang cài (mất vài phút), không bật thêm cửa sổ đen nào. Cài xong, biểu tượng NAOTA nằm trên Desktop và trong Start menu.
- **macOS 11 trở lên:** mở **Terminal** (vào Launchpad, gõ chữ Terminal), dán dòng dưới đây rồi bấm Enter. Cài theo cách này thì macOS không hiện cảnh báo:
  ```
  curl -fsSL https://raw.githubusercontent.com/vuongtex/naota/main/packaging/macos/get-naota.sh | bash
  ```
  Dòng lệnh trên tải Naota, chép **NAOTA** vào **Applications** và cài ngay trong cửa sổ Terminal đó. Có thể nó hỏi một lần để đặt tài khoản quản trị Naota và mật khẩu máy Mac. Xong thì mở NAOTA trong Launchpad.

  Muốn tải file thay vì gõ lệnh? Tải [Naota-macOS.dmg](https://github.com/vuongtex/naota/releases/download/desktop/Naota-macOS.dmg), mở file, kéo **NAOTA** thả vào **Applications**, rồi mở trong Launchpad. File này chưa được ký bằng Apple Developer ID, nên lần mở đầu tiên macOS sẽ chặn. Cách mở xem ở phần "Máy chặn file cài" ngay dưới.

Bấm biểu tượng thì Naota mở trong một cửa sổ riêng, không có thanh địa chỉ. Naota tự bật mỗi khi mở máy, và nút **Cập nhật** trong app vẫn dùng bình thường. Dữ liệu của bạn nằm trong thư mục `Naota` ở thư mục người dùng. Gỡ app đi thì thư mục này vẫn còn.

**Windows: cài mà không gặp màn hình cảnh báo (nên dùng cách này).** Bộ cài Windows chưa có chữ ký số, nên tải bằng trình duyệt thì lần đầu máy sẽ chặn. Dán một dòng lệnh thì máy không chặn, mà vẫn ra đúng bộ cài có logo Naota. Bấm Start, gõ `PowerShell`, mở nó lên, dán dòng này rồi bấm Enter:
```
irm https://raw.githubusercontent.com/vuongtex/naota/main/packaging/windows/get-naota.ps1 | iex
```

**Máy chặn file cài** (khi bạn đã tải file bằng trình duyệt):
- Edge hay Chrome báo "Naota-Setup.exe isn't commonly downloaded" và không giữ file: ở ô Downloads, đưa chuột vào dòng của file, bấm dấu ba chấm, chọn **Keep**, rồi bấm **Show more** và **Keep anyway**.
- Windows hiện "Windows protected your PC": bấm **More info**, sau đó bấm **Run anyway**.
- Phần mềm diệt virus xoá file, hoặc Windows chặn mà không có nút **Run anyway** (máy đang bật Smart App Control): cài theo đường không dùng file exe. Cài [Git](https://git-scm.com/download/win), mở PowerShell, dán dòng dưới đây rồi bấm Enter. Cài xong, Naota tự mở ở http://localhost:7777 và tự bật cùng máy:
  ```
  git clone https://github.com/vuongtex/naota.git "$env:USERPROFILE\Naota"; cd "$env:USERPROFILE\Naota"; powershell -ExecutionPolicy Bypass -File install.ps1
  ```
- macOS báo không mở được: vào **System Settings → Privacy & Security**, kéo xuống dưới, bấm **Open Anyway**, rồi mở NAOTA lại.

## Cách 1: VPS Hostinger (Docker Manager, một cú bấm)

> 🛒 **Chưa có VPS?** [Thuê VPS Hostinger ở đây](https://www.hostinger.com?REFERRALCODE=VUONGTEX). VPS này có sẵn Docker Manager, nên cài Naota chỉ cần một cú bấm. Thuê xong thì quay lại làm theo các bước bên dưới.

1. Vào hPanel, chọn VPS, mở **Docker Manager**, chọn **Compose**, rồi **Compose from URL**.
2. Dán địa chỉ này:
   ```
   https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml
   ```
3. Nếu muốn có HTTPS và tên miền (không bắt buộc), ghi vào ô **Environment**:
   ```
   DOMAIN_NAME=naota.<hostname-vps>.hstgr.cloud
   ```
   Hostname xem trong hPanel, mục VPS. Ví dụ: `naota.srv1234567.hstgr.cloud`.
4. Bấm **Deploy** và chờ 1 tới 3 phút. Mở app bằng nút **Open** (hoặc vào `https://<DOMAIN_NAME>`).
5. Lần đầu mở, màn hình hỏi tạo tài khoản admin. Sau đó, đăng nhập Claude Code một lần trong terminal của container: `claude auth login --claudeai`.

VPS cài **Ubuntu 26** hoặc một hệ điều hành trắng, không có Traefik của Hostinger, thì vẫn dán đúng link ở trên. Để trống `DOMAIN_NAME` cũng được: bấm **Open** là Naota tự chuyển sang `https://naota.srvXXXX.hstgr.cloud` hoặc `https://srvXXXX.hstgr.cloud`. Vào **Cài đặt → Chung → Tên miền & SSL** để xem link đã chạy chưa. Container `naota-gateway` đi kèm sẽ tự cấp HTTPS cho `DOMAIN_NAME` khi cổng 80 và 443 còn trống. Nhớ mở hai cổng 80, 443 ở tường lửa.

Lên bản mới: bấm **Cập nhật luôn** trong app (trang Nhật ký cập nhật), hoặc bấm **Redeploy** trong Docker Manager (image `:latest`, `pull_policy: always`). Dữ liệu brain nằm trong volume nên không mất.

## Cách 2: Docker trên máy hay VPS nào cũng được

> 🛒 **Cần thuê VPS?** [VPS Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) cũng chạy được cách này.

Chạy lệnh `docker compose -f docker-compose.yml up -d`, rồi mở http://localhost:7777. Muốn có HTTPS qua Caddy thì thêm `-f docker-compose.https.yml` vào lệnh.

## Cách 3: Chạy thẳng trên Windows (không cần Docker)

1. Cài Python 3.12 và Node 22.
2. Trong thư mục dự án, chạy `setup.bat` một lần. Nó tạo .venv, cài các gói cần thiết và cài sẵn hai engine CLI (Claude Code, Codex).
3. Chạy `start-naota.bat` để Naota chạy nền. Muốn tắt thì chạy `stop-naota.bat`.
4. Mở http://localhost:7777.

## Chạy được rồi thì làm gì tiếp

- **Chọn engine và model** ở trang **Chọn Models**: Claude Code, ChatGPT/Codex, Antigravity CLI, OpenRouter, OpenAI, Google Gemini, Anthropic API, Groq, DeepSeek, Ollama.
- **Nối các nguồn dữ liệu** (POS, quảng cáo, lịch, Zalo...) ở trang **Kết nối dữ liệu** để Naota báo số thật. Xem [docs/09](docs/09-mcp-va-so-lieu.md).
- **Sao lưu brain lên GitHub** ở trang **Ghi nhớ** để khỏi mất dữ liệu. Xem [docs/18](docs/18-sao-luu-github.md).
- **Xem đã dùng bao nhiêu token** ở trang **Cài đặt**, thẻ **Mức dùng**. Xem [docs/23](docs/23-muc-dung-token.md).

## Đọc hướng dẫn đầy đủ

Mở [docs/README.md](docs/README.md): mỗi chức năng một trang (chat và giọng nói, đồ thị tri thức, skills, agents, workflows, việc định kỳ, Kanban, tự học, kết nối, Telegram, Zalo, plugins, bảo mật, sao lưu...).

## Lỗi hay gặp

- **Trên Hostinger, nút cập nhật trong app không chạy**: nút này cần container `naota-watchtower` đi kèm (đã có sẵn). Nếu stack báo "Partially running" thì mở log của container đó. Không sửa được thì cập nhật bằng **Redeploy** trong Docker Manager.
- **ChatGPT/Codex báo "model không hỗ trợ"**: chọn một model Codex hợp lệ ở trang Chọn Models (ví dụ `gpt-5.5`). Đừng chọn `gpt-5-mini` hay `gpt-4o`: đó là model API, tài khoản Codex không chạy được.
- Xem thêm: [docs/17 - Khắc phục sự cố](docs/17-khac-phuc-su-co.md).
