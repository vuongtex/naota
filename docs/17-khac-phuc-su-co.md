# Khắc phục sự cố & FAQ

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/17-troubleshooting.md)*

Trang này gom những trục trặc hay gặp khi dùng NAOTA, kèm cách xử lý từng bước. Đa số sự cố chỉ cần một trong hai việc: khởi động lại máy chủ, hoặc tải lại trình duyệt bằng Ctrl+Shift+R. Cuối trang có phần Câu hỏi thường gặp (FAQ).

Mới cài Naota lần đầu thì xem trước [Bắt đầu & thiết lập lần đầu](01-bat-dau-thiet-lap.md). Đang chỉnh biến môi trường thì xem [Cấu hình .env](16-cau-hinh-env.md).

## Hai việc cứu hộ nên thử đầu tiên

Rất nhiều lỗi biến mất sau một trong hai việc này, nên hãy thử trước khi lo:

1. **Khởi động lại máy chủ** (khi bạn hoặc bản cập nhật vừa đổi code Python `.py`).
   - **Windows**: chạy `stop-naota.bat` để tắt, rồi chạy `start-naota.vbs` (chạy ngầm) hoặc `setup.bat` (hiện cửa sổ) để bật lại.
   - **Docker hoặc VPS**: `docker compose restart`.
   - **Linux (systemd)**: `sudo systemctl restart naota`.
2. **Tải lại giao diện, bỏ bộ nhớ đệm** (khi màn hình hiện sai, thiếu nút, hoặc giao diện vừa đổi). Bấm **Ctrl+Shift+R** trên trình duyệt (Mac: Cmd+Shift+R). Đây là "hard refresh": trình duyệt buộc phải tải lại toàn bộ file giao diện thay vì dùng bản cũ trong cache.

> Cách nhớ: đổi phần lõi (file `.py`) thì **khởi động lại máy chủ**; giao diện hiện sai thì **Ctrl+Shift+R**.

## Các sự cố hay gặp, xử lý nhanh

- **Sửa code (hoặc vừa cập nhật) mà không thấy gì đổi.** Đổi file `.py` thì **khởi động lại máy chủ** (Windows: `stop-naota.bat` rồi `start-naota.vbs`; Docker: `docker compose restart`). Chỉ đổi giao diện thì bấm **Ctrl+Shift+R**.
- **Cổng 7777 bị chiếm, bản mới không lên.** Tắt tiến trình cũ TRƯỚC rồi mới bật lại. Windows: chạy `stop-naota.bat`, hoặc `taskkill /F /PID <pid>` với PID đang giữ cổng. Docker: `docker compose down` rồi `docker compose up -d`.
- **Hostinger không kéo được image.** Đặt package GHCR ở chế độ **Public** (GitHub, repo, mục Packages, chọn `naota`, Package settings, Visibility = Public). Rồi đợi GitHub Action build xong (xem tab Actions của repo) và Deploy lại.
- **Máy chủ công khai mà mở app ra màn tạo tài khoản admin.** Chưa có admin, nên ai mở link trước là tạo được admin. Tạo tài khoản ngay (mật khẩu ít nhất 8 ký tự), hoặc lần sau đặt sẵn env `NAOTA_ADMIN_USER` và `NAOTA_ADMIN_PASSWORD` lúc deploy để vào là đăng nhập luôn. Vào được rồi thì bật 2FA.
- **Claude báo chưa đăng nhập** (Naota không trả lời được). Nối lại "bộ não" Claude một lần. Trong app: mở **Chọn Models**, ở thẻ Claude Code bấm **Nối Claude**, mở link, dán mã nếu trang hiện mã rồi bấm **Gửi mã**. Đường lui bằng lệnh: `claude auth login --claudeai` (Docker: chạy trong App terminal), nhưng kiểu đăng nhập này có thể hết hạn giữa chừng.
- **Token Claude sắp hết hạn hoặc đã hết hạn.** Token dài hạn của Claude dùng được 1 năm. Mở **Chọn Models**, ở thẻ Claude Code bấm **Làm token mới** rồi đăng nhập claude.ai thêm một lần là có thêm một năm.
- **Trang Tài liệu báo lỗi ở chỗ "Đang tải...".** Máy chủ chưa có endpoint Tài liệu (lỗi 404). **Khởi động lại máy chủ** để nạp endpoint mới, rồi bấm **Ctrl+Shift+R**.
- **Ảnh trong hội thoại cũ hiện ô xám "Ảnh đã hết hạn".** Đúng như thiết kế: `attachments/` và `inbox/` là vùng cache, file quá 30 ngày (hoặc khi vượt trần 300MB) sẽ bị dọn. Xem phần "Ảnh và file cũ biến mất" bên dưới để biết cách giữ lại hay tắt hẳn.
- **Không bật được giọng nói hay micro.** Trình duyệt chỉ cho dùng micro trên **HTTPS** (hoặc localhost). Mở qua `http://<ip>:7777` thì luôn bị chặn. Hãy dùng địa chỉ `https://` (Hostinger `*.hstgr.cloud`, Cloudflare Tunnel, hoặc tên miền riêng có SSL). Xem [Thương hiệu & tên miền riêng](15-thuong-hieu-ten-mien.md).
- **Cập nhật trong app xong mà phiên bản không đổi.** Đợi thêm một lát. Vẫn báo bản cũ thì xem log cập nhật: `update.log` trong thư mục state (`server/update.log` khi chạy trên máy, `/data/state/update.log` trên Docker), hoặc `docker compose logs`.
- **`naota` báo 401 hoặc "token không hợp lệ".** Token sai hoặc đã bị thu hồi. Tạo token mới ở **Tích hợp > Token API để dùng CLI** rồi chạy lại `naota login <địa-chỉ>`. Xem [Naota CLI](24-cli-terminal.md).
- **`naota task add` hay `naota brain ls` báo 403.** Token của bạn là loại **chỉ để chat**. Các lệnh này cần token **được làm hết**, hãy tạo thêm một cái ở Tích hợp > Token API để dùng CLI.
- **`naota up` báo không thấy bản cài Naota.** Đúng như nó nói: gói CLI KHÔNG có máy chủ bên trong. Đặt `NAOTA_HOME` trỏ tới thư mục Naota, chạy lệnh từ trong thư mục đó, hoặc `naota login <địa-chỉ>` để nối tới một Naota đang chạy ở nơi khác.

Các phần dưới đây nói kỹ hơn về từng mục trên.

## Sửa code mà không thấy đổi

Naota có hai phần chạy theo hai cách khác nhau, nên cách làm mới cũng khác:

1. **Đổi phần lõi (file Python `.py` trong `server/`)**: máy chủ đang chạy vẫn giữ bản cũ trong bộ nhớ. Bạn phải **tắt rồi bật lại máy chủ**:
   - Windows: chạy `stop-naota.bat`, đợi vài giây, rồi chạy `start-naota.vbs`.
   - Docker hoặc VPS: `docker compose restart`.
   - Linux systemd: `sudo systemctl restart naota`.
2. **Đổi phần giao diện (HTML/CSS/JS trong `dashboard/`)**: máy chủ không cần khởi động lại, nhưng trình duyệt hay giữ bản cũ trong cache. Bấm **Ctrl+Shift+R** để tải lại sạch.

Làm cả hai mà vẫn không đổi thì xem bạn có đang mở đúng cổng và đúng brain không.

## Cổng 7777 bị chiếm, bản mới không lên

Cổng mặc định của Naota là **7777**. Một tiến trình cũ chưa tắt hẳn mà bạn bật bản mới thì bản mới báo lỗi vì cổng đang bận. Làm theo thứ tự:

1. Tắt tiến trình cũ trước. Windows: chạy `stop-naota.bat`; vẫn còn thì tìm PID đang giữ cổng rồi `taskkill /F /PID <pid>`. Docker: `docker compose down`.
2. Bật lại. Windows: `start-naota.vbs`. Docker: `docker compose up -d`.

Muốn đổi sang cổng khác (khi 7777 đụng phần mềm khác), đặt biến `NAOTA_PORT` trong file `.env`, xem [Cấu hình .env](16-cau-hinh-env.md).

## Hostinger không kéo được image

Deploy bằng Hostinger Docker Manager mà nó không tải được image thì thường do một trong hai lý do:

1. **Image đang ở chế độ riêng tư (Private).** Vào GitHub, mở repo, chọn mục **Packages**, chọn `naota`, vào **Package settings**, đặt **Visibility = Public**. Có vậy Hostinger mới kéo được mà không cần đăng nhập registry.
2. **Image chưa build xong.** Mỗi lần đẩy code mới lên nhánh `main`, GitHub Action mới bắt đầu build. Mở tab **Actions** của repo, đợi lượt build gần nhất xong (dấu tick xanh), rồi bấm Deploy lại trên Hostinger.

## Máy chủ công khai mà mở app ra màn tạo tài khoản admin

Naota chạy công khai (Docker, VPS, Hostinger) mà chưa có admin thì lần đầu mở app sẽ ra màn tạo tài khoản, chỉ hỏi tên đăng nhập và mật khẩu. Nghĩa là **ai mở link trước thì tạo được admin**, mà engine lại chạy toàn quyền trên máy. Vì vậy:

1. **Đặt sẵn admin lúc deploy (nên làm)**: hai env `NAOTA_ADMIN_USER` và `NAOTA_ADMIN_PASSWORD` trong compose hoặc `.env`. Khi đó mở app là đăng nhập luôn.
2. **Không đặt env**: tạo tài khoản ngay sau khi deploy, mật khẩu ít nhất 8 ký tự.
3. **Vào được rồi**: bật xác thực 2 lớp (2FA) ở trang **Tài khoản của bạn**.

Chi tiết về bảo mật và cách đặt mật khẩu xem [Bảo mật & tài khoản](14-bao-mat-tai-khoan.md).

## Claude báo chưa đăng nhập

Khi dùng engine Claude, Naota chạy Claude Code bằng một **token dài hạn** lấy từ thẻ Claude Code: nối một lần là dùng được 1 năm, giữ qua mọi lần khởi động lại hay cập nhật, và không bị đăng xuất giữa chừng. Nếu Naota không trả lời hoặc báo chưa đăng nhập:

1. **Trong giao diện:** mở **Chọn Models** (nhóm **Cấu hình** ở thanh điều hướng bên trái). Ở thẻ Claude Code, dòng trạng thái sẽ là **○ Chưa vào tài khoản**. Bấm **Nối Claude**, app hiện một link. Mở link để đăng nhập claude.ai. Trang có hiện mã thì dán vào ô rồi bấm **Gửi mã** (máy có trình duyệt có thể không hiện mã, thẻ tự xong sau vài giây). Xong thì trạng thái đổi thành **● Kết nối xong**. Nút **↻ Kiểm lại** để làm mới trạng thái.
2. **Dán token làm ở nơi khác:** chạy `claude setup-token` trên một máy bất kỳ (trên Windows, muốn có token dài hạn thì làm cách này, trong PowerShell). Rồi ở thẻ Claude Code bấm **Dán mã token**, dán token (bắt đầu bằng `sk-ant-oat01-`) và bấm **Lưu mã token**.
3. **Đường lui bằng lệnh:** chạy `claude auth login --claudeai` một lần (trên Docker thì chạy trong **App terminal**), mở link, dán mã. Đây là kiểu đăng nhập cũ, có thể hết hạn giữa chừng.

**Bấm Kết nối Claude mà báo "Máy này không chạy được bước lấy token tự động"** (máy Windows): hãy cập nhật Naota. Từ bản đã sửa, trên Windows nút này đăng nhập claude.ai đầy đủ thay vì chạy `setup-token`.

**Thẻ hiện "Claude Code bản ... đã cũ"**, hoặc đăng nhập mãi không xong dù đã dán đúng mã: Claude Code trên máy cũ hơn bản 2.1.126. Bấm **Nối Claude**, Naota tự cập nhật rồi mới đưa link (1 đến 2 phút). Thẻ báo không cập nhật được thì mở terminal trên máy chạy Naota (Windows: PowerShell), gõ `claude update` (cài bằng npm thì `npm install -g @anthropic-ai/claude-code@latest`), xong bấm lại **Nối Claude**. Bản Docker thì cập nhật Naota: ảnh mới ghim bản Claude Code mới, và container tự cài bản đó lúc khởi động.

**Bản Docker: thẻ báo máy chủ không kết nối được tới `registry.npmjs.org`, hoặc ổ đĩa gần đầy.** Từ bản 1.175.0, ảnh Docker không mang sẵn Claude Code nên container phải tải nó lần đầu, cần khoảng 800 MB trống. Máy chủ chặn mạng ra ngoài thì chọn một cách:

- Mở cho máy chủ đi ra `https://registry.npmjs.org` hoặc `https://downloads.claude.ai`. Chỉ cần một trong hai.
- Có kho npm nội bộ: đặt `NAOTA_NPM_REGISTRY`. Có proxy: đặt `HTTPS_PROXY`. Thêm dòng đó vào mục `environment` của Naota trong file compose rồi chạy lại `docker compose up -d`.
- Tải tệp `claude` cho Linux trên máy khác, gắn vào container, ví dụ thêm `- ./claude:/opt/claude:ro` vào `volumes`, rồi đặt `NAOTA_CLAUDE_BIN=/opt/claude`.
- Dùng bộ não khác (ChatGPT, API key...) ở trang **Chọn Models** trong lúc chờ.

Đăng nhập Claude không mất. Việc hẹn giờ cần Claude được giữ lại và tự chạy khi Claude cài xong.

Máy vẫn đang chạy kiểu đăng nhập cũ thì thẻ hiện nút **Đổi sang token dùng lâu**: bấm vào để khỏi bị dừng giữa chừng. Naota lưu token (đã mã hoá) trong cài đặt của chính nó, nên không mất khi cập nhật. Xem thêm [Models & engine](10-models-va-engine.md).

**Token sắp hết hạn hoặc đã hết hạn.** Anthropic cho mỗi token dùng 1 năm. Thẻ Claude Code luôn hiện ngày hết hạn, và chuyển màu vàng trong hai tuần cuối. Từ một tuần trước hạn, mỗi ngày Naota để một thông báo trong chuông. Bấm **Lấy token mới** trên thẻ, đăng nhập claude.ai thêm một lần là có thêm một năm.

## Trang Tệp tin báo lỗi ở "Đang tải..."

Vào **Tài liệu** (mục **Kiến thức**) mà chỗ danh sách file báo lỗi thay vì hiện danh sách, thường là do máy chủ đang chạy bản cũ chưa có endpoint Tài liệu (lỗi 404). Chính giao diện sẽ nhắc: hãy **khởi động lại máy chủ** (Windows: `stop-naota.bat` rồi `start-naota.vbs`) rồi **tải lại trang** bằng Ctrl+Shift+R.

Nếu hiện dòng báo phiên đăng nhập hết hạn (lỗi 401) thì chỉ cần tải lại trang và đăng nhập lại. Cách dùng trang Tài liệu đầy đủ ở [Quản lý tệp tin](05-quan-ly-tep-tin.md).

## Ảnh và file cũ biến mất (ô xám "Ảnh đã hết hạn")

Cuộn lại một hội thoại cũ mà chỗ ảnh chỉ còn một ô xám ghi **Ảnh đã hết hạn**, hay file bạn từng gửi không mở được nữa: đây là cố ý, không phải lỗi.

Hai thư mục `attachments/` và `inbox/` của brain (ảnh Naota tạo, file bạn gửi qua chat hay Telegram) được xem là **vùng cache**, không phải tri thức. Tri thức là các file `.md`. Naota tự dọn vùng cache theo các luật sau:

- **Tuổi file**: mặc định 30 ngày. File trong `attachments/` và `inbox/` cũ hơn mức này bị xoá.
- **Trần dung lượng**: mặc định 300 MB. Tổng vùng cache vượt trần thì xoá từ cũ tới mới cho tới khi xuống dưới trần.
- **Thư mục tạm**: mặc định 3 ngày. Đây là nơi file bạn dán hay tải lên khung chat nằm chờ trước khi engine đọc (`.staging` trong thư mục state). Ở đây file `.md` cũng bị dọn.

Lượt dọn chạy nền **6 tiếng một lần**. File `.md` nằm lạc trong `attachments/` và `inbox/` thì **không bao giờ bị xoá** (chỉ thư mục tạm mới dọn cả `.md`).

**Muốn giữ lâu dài:** đừng để ảnh nằm trong vùng cache. Đọc xong thì rút nội dung ra một note `.md` trong brain, hoặc chuyển file sang thư mục khác của brain (chỉ `attachments/`, các biến thể của nó, và `inbox/` mới bị dọn), hoặc lưu ở kho ngoài.

**Muốn tắt hẳn việc dọn:** mở file `settings.json` trong thư mục state (`server/settings.json` khi chạy trên máy, `/data/state/settings.json` trên Docker) và thêm khối `media`:

```json
"media": { "enabled": false }
```

Đặt `"enabled": false` là không dọn gì cả. Muốn nới thay vì tắt thì chỉnh số: `"max_age_days": 90`, `"max_mb": 2000`, `"staging_days": 7`. Đặt `max_age_days` hoặc `max_mb` bằng 0 là tắt riêng luật đó. Sửa xong thì **khởi động lại máy chủ**.

Nếu đang bật đồng bộ GitHub thì lưu ý: `attachments/` và `inbox/` VẪN nằm trong phạm vi đồng bộ, nên việc dọn cũng lan sang repo sao lưu và sang máy khác ở lần đồng bộ sau. Xem [Sao lưu brain lên GitHub](18-sao-luu-github.md).

## Nhà cung cấp báo vượt hạn mức

Gói miễn phí của các nhà cung cấp API (rõ nhất là Groq) giới hạn **bốn thứ cùng lúc**, và mỗi thứ cần một cách xử lý khác hẳn. Naota đọc câu báo lỗi rồi tự phân loại, nên đọc thông báo trong chat là biết mình đang vướng cái nào:

- **Token mỗi phút, lượt này quá to.** Naota tự rút gọn ngữ cảnh rồi gửi lại. Vẫn không vừa thì bật mức **Tối ưu** ở đầu trang Lượng dùng, hoặc hỏi câu ngắn hơn.
- **Token mỗi phút, cửa sổ đang đầy.** Các lượt trước chưa trôi qua. Naota tự chờ đúng số giây nhà cung cấp báo rồi gửi lại. Rút gọn câu hỏi không giúp gì.
- **Số lượt mỗi phút.** Gọi dày quá. Đợi một lát rồi hỏi lại.
- **Hạn mức theo NGÀY** (token hoặc số lượt). Đã hết hạn mức trong ngày, rút gọn câu hỏi hoàn toàn vô ích. Phải đợi sang ngày mới, tạm đổi sang bộ não khác ở trang **Chọn Models**, hoặc nâng gói với nhà cung cấp.

Naota không nhận ra loại nào thì nó **đưa nguyên văn câu báo lỗi của nhà cung cấp** thay vì đoán. Gửi nguyên câu đó khi báo lỗi thì dễ tìm ra nguyên nhân hơn nhiều.

Mẹo để ít gặp hẳn: chọn mức **Tối ưu** hoặc **Siêu tiết kiệm** ở đầu trang **Lượng dùng** (máy mới mặc định là Siêu tiết kiệm). Sau lần đầu bị từ chối, Naota nhớ luôn hạn mức thật của tài khoản đó (do chính nhà cung cấp báo) và tự giữ ngữ cảnh dưới ngưỡng cho các lượt sau, bạn không phải khai gì.

### Nhà cung cấp lỗi chớp nhoáng thì Naota tự hỏi lại

Lượt gọi model hỏng vì lỗi **tạm thời** (429 gọi dày quá, 5xx quá tải, mạng chập chờn) được tự chạy lại tối đa ba lần, cách nhau vài giây. Nhà cung cấp có gửi kèm `Retry-After` thì Naota đợi đúng số giây đó. Thường bạn không thấy gì, chỉ là câu trả lời tới chậm hơn một hai giây.

Hai trường hợp Naota **cố ý không** chạy lại:

- **Câu trả lời đã bắt đầu hiện ra.** Chạy lại thì bạn sẽ đọc câu trả lời hai lần.
- **Lượt đó đã chạy công cụ** (gửi tin, ghi file, đặt lịch). Chạy lại cả vòng là làm những việc đó lần thứ hai. Thà báo lỗi còn hơn.

Thử đủ ba lần vẫn hỏng thì Naota báo nguyên văn lỗi của nhà cung cấp, kèm chữ *(đã thử lại 3 lần)* để bạn biết đây không phải sự cố thoáng qua. Lỗi **không** tạm thời (sai khoá, sai tên model, hết hạn mức ngày, vượt kích thước ngữ cảnh) thì báo ngay từ lần đầu, vì thử lại y nguyên chỉ tốn thêm một lượt gọi để nhận lại đúng lỗi đó.

## Xem nhật ký (log) ở đâu

Tuỳ loại thông tin mà xem nhật ký ở các chỗ khác nhau:

1. **Nhật ký việc Naota tự chạy nền**: mở nhóm **Công việc** ở thanh bên trái, bấm **Việc cần làm**, ở tab **Việc của Naota** chọn mục **Sổ ghi**. Đây là nơi ghi lại những lượt Naota tự thức dậy làm nhiệm vụ, mới nhất ở trên; gõ tên việc vào ô tìm để lọc. Xem [Việc định kỳ và nhắc hẹn](08-viec-dinh-ky.md).
2. **Nhật ký tự học**: trang **Ghi nhớ** (mục **Kiến thức**) có hai khung riêng là **NAOTA đã tự học gì (commit gần nhất)** và **Những lần đã học**. Xem [Tự học](22-tu-hoc.md).
3. **Trang Có gì mới** (mở từ nút phiên bản ở chân thanh bên, tiêu đề trang là **Lịch sử cập nhật**): nơi xem phiên bản đang chạy và lịch sử tính năng mới theo từng bản. Không còn trang "Logs" hay "Nhật ký hoạt động" riêng nào nữa; mục `logs` trên thanh bên chính là trang này.
4. **Log kỹ thuật của máy chủ** (khi cần soi lỗi kỹ):
   - Windows chạy ngầm bằng `start-naota.vbs`: log ghi ở `server\naota.log`.
   - Docker hoặc VPS: `docker compose logs naota` (thêm `-f` để xem trực tiếp: `docker compose logs -f`).
   - Linux systemd: `journalctl -u naota -f`.
5. **Log cập nhật** khi bấm nút cập nhật trong app: file `update.log` nằm trong thư mục state, tức `server/update.log` khi chạy trên máy và `/data/state/update.log` trên Docker (đường dẫn theo biến `NAOTA_STATE_DIR`). Thường bạn không phải mở file này: khi cập nhật lỗi, giao diện đã hiện thông báo, và app cũng đọc 50 dòng cuối của file để báo trạng thái.

## Câu hỏi thường gặp (FAQ)

### Cập nhật có làm mất dữ liệu không?

Không, nếu chạy bằng Docker. Mọi ghi chú, brain, cài đặt, và cả token đăng nhập Claude nằm trong **Docker volume** (`naota-data`, `claude-auth`), tách khỏi image. Khi bạn cập nhật (bấm **⬆ Cập nhật luôn** trong **Có gì mới**, Redeploy trên Hostinger, hoặc chạy `./update.sh` trên VPS), image được thay mới nhưng volume giữ nguyên, nên dữ liệu **không mất**. Với bản cài thẳng lên máy, dữ liệu nằm trong thư mục `brains/` của repo, `git pull` cũng không xoá.

### Cập nhật trong app chạy thế nào?

Mở trang **Có gì mới** (nút phiên bản ở chân thanh bên). Thẻ **NAOTA** hiện phiên bản đang chạy và tự kiểm tra bản mới trên GitHub. Có bản mới thì dòng trạng thái hiện **🆕 Đã có bản mới** kèm khung **Bản này có gì mới**, và nút **⬆ Cập nhật luôn** xuất hiện nếu môi trường hỗ trợ. Bấm nút, xác nhận, app chạy qua 6 bước hiện trên thanh tiến trình (Sửa soạn, Lấy code mới, Cài các thư viện, Mở lại, Xem máy chạy ổn chưa, Hoàn tất) rồi tự tải lại trang. Bản mới bị lỗi thì Naota **tự quay về bản cũ** và báo **↩ Bản mới bị lỗi nên Naota đã lùi về bản trước**. Dưới thẻ là dòng thời gian nhật ký cập nhật của các bản đã ra.

Bản cài thẳng lên máy (Windows, Linux, macOS) lúc nào cũng tự cập nhật được. Bản Docker chỉ cập nhật tại chỗ được khi container **Watchtower** đang chạy.

Watchtower **có sẵn** trong cả compose VPS lẫn compose Hostinger, nên cài mới là có nút. Thiếu nút nghĩa là stack đang chạy bằng file compose cũ: trước đây Watchtower nằm trong `profiles: ["update"]` (lệnh `docker compose up -d` không bật nó), còn stack Hostinger thì không có nó. Cách sửa là lấy compose mới rồi dựng lại:
- VPS: chạy `curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml` rồi `docker compose up -d --pull always`.
- Hostinger: bấm **Redeploy** trong Docker Manager.
- Chưa muốn đổi file thì bật riêng Watchtower bằng `docker compose --profile update up -d`.

Khung Cập nhật tự cho biết máy bạn rơi vào trường hợp nào.

**Muốn khỏi phải bấm nút, để Naota tự cập nhật**: thêm `NAOTA_AUTO_UPDATE=true` vào `.env` (Hostinger: ô Environment) rồi dựng lại stack. Mặc định là tắt, vì tự cập nhật nghĩa là app tự khởi động lại bất cứ khi nào có bản mới, cắt ngang việc nền đang chạy. Chu kỳ mặc định 24 giờ, đổi bằng `NAOTA_AUTO_UPDATE_INTERVAL` (tính bằng giây).

**Stack báo "Partially running" sau khi cập nhật compose**: gần như luôn là do container `<tên>-watchtower` không truy cập được Docker socket của máy chủ (Hostinger từng gặp đúng lỗi này). App Naota KHÔNG bị ảnh hưởng, vì nó là container riêng và vẫn chạy bình thường; chỉ là nút "Cập nhật luôn" không dùng được và bạn quay lại cách Redeploy. Xem lý do thật trong log: `docker logs naota-watchtower`.

**Cập nhật xong thì tên miền báo 404 và container Naota biến mất khỏi Docker**: Watchtower dừng Naota, xoá container cũ, rồi mới dựng bản mới. Trên VPS có ổ đĩa chậm, bước xoá có thể kéo dài quá thời gian chờ của Watchtower (log `naota-watchtower` có dòng `Failed to remove container ... context deadline exceeded`). Khi đó Watchtower bỏ dở, không dựng bản mới, còn Docker vẫn xoá xong container cũ.
- Từ bản có container `naota-guard`, chuyện này tự lành: thấy Naota biến mất hay bị dừng giữa chừng quá 2 phút là `naota-guard` dựng lại (lên đúng bản mới) hoặc bật lại. Xem nó đã làm gì bằng `docker logs naota-guard`.
- Máy chưa có `naota-guard` thì bấm **Redeploy** một lần (VPS: lấy compose mới như trên rồi `docker compose up -d --pull always`) là Naota lên lại, kèm luôn `naota-guard` cho những lần sau.
- Dữ liệu nằm trong volume nên không mất.

**Gõ lệnh compose mà báo `not found`**: có ba kiểu, do ba nguyên nhân khác hẳn nhau.

- `no configuration file provided: not found`: bạn đang đứng sai thư mục. Tên thư mục tuỳ lúc clone: `naota` nếu theo đúng lệnh trong DEPLOY.md, `naota` nếu clone thẳng không đổi tên. Hãy `cd` vào đúng thư mục chứa `docker-compose.yml`. Không nhớ nó ở đâu thì hỏi Docker: `docker ps --format '{{.Names}}\t{{.Label "com.docker.compose.project.working_dir"}}'`
- `docker: command not found`: bạn đang gõ **bên trong** container Naota (terminal của app), không phải trên máy chủ. Hãy SSH vào VPS rồi gõ.
- `docker: 'compose' is not a docker command`: Compose bản cũ (v1). Viết có gạch nối: `docker-compose --profile update up -d`

### Chạy được nhiều brain (second brain) không?

Được. Naota quản lý nhiều brain trong thư mục `brains/`. Ở ô chọn brain trên giao diện, bạn có thể:

1. Tạo brain mới: bấm nút thêm brain, đặt tên khi được hỏi.
2. Chuyển brain: chọn brain khác trong danh sách. Mọi thao tác ở trang Tài liệu, đồ thị và bộ nhớ sẽ theo brain đang chọn.
3. Xoá brain: chọn brain cần xoá rồi bấm nút xoá. Giao diện bắt **gõ chính xác tên brain** để xác nhận (tránh xoá nhầm). **Brain mặc định** thì không xoá được.

Chi tiết ở [Second Brain: bộ nhớ, Wiki, INGEST](13-second-brain-bo-nho-wiki.md).

### Lỡ xoá brain thì cứu được không?

Được, trong 30 ngày. Xoá brain không phải xoá vĩnh viễn: Naota chuyển cả thư mục brain vào **thùng rác trên máy** `brain-trash`, nằm trong thư mục state (`server/brain-trash` khi chạy trên máy, `/data/state/brain-trash` trên Docker), đặt tên dạng `<tên brain>__<ngày giờ>`. Bản này được giữ 30 ngày rồi mới bị dọn, và **không** được đẩy lên repo đồng bộ. Muốn cứu thì chép thư mục đó trở lại `brains/` rồi tải lại trang.

Ngược lại, việc xoá sẽ **lan sang các máy khác** đang đồng bộ chung repo (Naota ghi một "giấy báo tử" để máy kia không hồi sinh brain đã xoá). Nên muốn phục hồi thì làm sớm, và làm trên máy còn giữ bản trong thùng rác.

### Ảnh và file gửi lên có được giữ mãi không?

Không. `attachments/` và `inbox/` là vùng cache: mặc định file quá **30 ngày**, hoặc phần vượt trần **300 MB**, sẽ bị dọn; thư mục tạm thì **3 ngày**. Ảnh đã bị dọn hiện thành ô xám **Ảnh đã hết hạn** trong hội thoại cũ. Cách giữ lại hoặc tắt hẳn xem phần "Ảnh và file cũ biến mất" ở trên.

### Đổi giọng nói của Naota thế nào?

Giọng đọc mặc định là `en-US-EmmaMultilingualNeural` (Edge TTS đa ngôn ngữ), tốc độ `+5%`. Muốn đổi thì đặt hai biến trong file `.env` rồi khởi động lại máy chủ:

- `TTS_VOICE`: tên giọng đọc. Mặc định `en-US-EmmaMultilingualNeural`.
- `TTS_RATE`: tốc độ đọc. Mặc định `+5%`.

Cách đặt biến xem ở [Cấu hình .env](16-cau-hinh-env.md). Lưu ý: nút loa trên giao diện chỉ để **bật hoặc tắt** việc đọc câu trả lời thành tiếng, không phải để đổi giọng. Cách dùng giọng nói khi trò chuyện xem [Trò chuyện & giọng nói](02-tro-chuyen-va-giong-noi.md).

### Truy cập từ xa mà không bật được micro?

Trình duyệt bắt buộc **HTTPS** mới cho dùng micro (trừ localhost). Mở app qua IP trần `http://<ip>:7777` thì micro luôn bị chặn và không có cách nào tự bật. Cách giải: dùng địa chỉ `https://` qua Hostinger (`*.hstgr.cloud`), Cloudflare Tunnel (cho địa chỉ dạng `https://...trycloudflare.com`), hoặc tên miền riêng có SSL. Xem [Thương hiệu & tên miền riêng](15-thuong-hieu-ten-mien.md).

## Vẫn chưa xử lý được?

1. Lấy log máy chủ (xem phần "Xem nhật ký (log) ở đâu" ở trên) để biết lỗi cụ thể.
2. Thử lần lượt: khởi động lại máy chủ, rồi Ctrl+Shift+R.
3. Xem các biến môi trường trong `.env` đã đặt đúng chưa, xem [Cấu hình .env](16-cau-hinh-env.md).
4. Xem "bộ não" còn đăng nhập không (mục **Chọn Models**, thẻ engine bạn đang dùng phải hiện **● Kết nối xong**).
