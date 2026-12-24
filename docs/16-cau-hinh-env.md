# Cấu hình .env

***Tiếng Việt** · [English](en/16-env-configuration.md)*

Trang này kể ra các biến môi trường NAOTA đọc khi khởi động: biến đó để làm gì, mặc định là gì, khi nào nên đổi. Nội dung lấy từ file `env.example` và từ chỗ server thật sự gọi `os.getenv(...)` trong mã (`server/config.py`, `server/main.py`, `server/web_security.py`, `server/claude_cli.py`, `server/sessions.py`, `server/plugins_host.py`...).

Điều cần nhớ nhất: **để trống mọi dòng thì Naota vẫn chạy**. Trên máy cá nhân, hầu như bạn không phải mở file `.env`. File này chủ yếu cần khi bạn đưa Naota lên VPS hay server công khai, hoặc muốn đổi giọng đọc, cổng, chỗ để dữ liệu.

Nếu bạn cài bằng **Docker Manager của Hostinger** thì không cần đọc hết danh sách nâng cao phía dưới. Compose Hostinger chỉ đưa ra ô Environment 3 trường cho người dùng: `DOMAIN_NAME`, `NAOTA_ADMIN_USER`, `NAOTA_ADMIN_PASSWORD`, thêm một trường không bắt buộc là `NAOTA_AUTO_UPDATE`. Các biến nội bộ về cổng, state, brain và thư mục làm việc đã nằm sẵn trong Docker image.

## .env là gì

`.env` là một file chữ đặt ở **thư mục gốc của dự án** (chỗ có `env.example`, `docker-compose.yml` và thư mục `server/`). Mỗi dòng ghi một biến theo kiểu `TÊN_BIẾN=giá trị`. Lúc khởi động, Naota đọc các biến này để biết: nghe ở cổng nào, có bắt đăng nhập không, dữ liệu Second Brain để ở đâu, giọng đọc mặc định là giọng nào.

Có 3 chỗ cấu hình khác nhau, đừng nhầm:

- **File `.env`**: thiết lập của cả hệ thống, chỉ đọc một lần khi khởi động. Sửa xong phải khởi động lại Naota thì mới ăn.
- **Bảng ⚙ Cài đặt trong app** (các trang Tài khoản của bạn, Chọn Models, Kênh của tôi...): thiết lập đổi ngay trên giao diện, lưu vào `settings.json`, không phải sửa file. Ví dụ: đổi model, khoá API OpenRouter, token Telegram, tên miền riêng, logo. Đọc thêm ở [Models & engine](10-models-va-engine.md), [Bảo mật & tài khoản](14-bao-mat-tai-khoan.md), [Thương hiệu & tên miền](15-thuong-hieu-ten-mien.md).
- **Vài khoá trong `settings.json` chưa có giao diện**: hiện chỉ có khối `media` (luật dọn ảnh và tệp tạm). Muốn đổi thì phải mở file ra sửa tay, xem mục riêng ở dưới.

Tóm lại: `.env` lo chuyện "chạy ở đâu, ai được vào, dữ liệu để đâu". Bảng Cài đặt lo chuyện "dùng model nào, khoá nào, giọng nào". `settings.json` là chỗ hai bên gặp nhau, và vài khoá ít dùng chỉ sửa được ở đó.

## Sửa .env ở đâu

Dashboard không có nút nào cho `.env`. Bạn tự tạo và sửa nó bằng một trình soạn thảo chữ (Notepad, VS Code...).

Tạo file `.env` lần đầu:

1. Mở thư mục gốc của dự án (chỗ bạn tải hay giải nén Naota). Với bản Docker, mã nằm ở `/app` trong image, còn `.env` thì đặt cạnh `docker-compose.yml` trên máy chủ.
2. Tìm file mẫu `env.example`. Tên này cố ý KHÔNG có dấu chấm ở đầu, để Docker Manager của Hostinger không tự quét file `.env*` rồi đưa cả dòng chú thích vào ô Environment.
3. Chép file đó ra một bản và đặt tên bản chép là `.env` (CÓ dấu chấm ở đầu, không có đuôi `.txt`).
4. Mở `.env` bằng trình soạn thảo, xoá dấu `#` ở đầu dòng của biến muốn bật, rồi điền giá trị.
5. Lưu file và khởi động lại Naota.

Chép nhanh bằng lệnh (chạy trong thư mục dự án): trên Windows PowerShell gõ `Copy-Item env.example .env`; trên Git Bash, Linux hay macOS gõ `cp env.example .env`.

Về dấu `#`: dòng bắt đầu bằng `#` là chú thích, Naota bỏ qua. Muốn bật một biến đang bị chú thích thì xoá dấu `#` đầu dòng. Ví dụ sửa `# NAOTA_PORT=7777` thành `NAOTA_PORT=8080`.

## Các biến, theo nhóm

Mỗi biến ghi: nó làm gì, mặc định (giá trị dùng khi bạn để trống hay không khai), và khi nào nên đổi. Nhóm 1 tới 5 là những biến người dùng hay động tới. Nhóm 6 và 7 là biến nâng cao, gần như không phải sửa.

### Nhóm 1: Tên hiển thị

- `WORKSPACE_NAME`: tên không gian làm việc hiện trên dashboard. Mặc định `NAOTA`. Đổi khi muốn đặt tên riêng. Nếu bạn đã đặt tên trong app thì app dùng tên đã lưu, biến này chỉ để dự phòng.
- `USER_NAME`: tên của bạn hiện trên giao diện. Mặc định `Bạn`. Đổi khi muốn Naota gọi bạn bằng tên thay vì "Bạn".

### Nhóm 2: Mạng (địa chỉ và cổng nghe)

- `NAOTA_HOST`: địa chỉ server nghe. `127.0.0.1` nghĩa là chỉ máy này vào được; `0.0.0.0` nghĩa là nghe ở mọi nơi (công khai, ai biết địa chỉ cũng vào được). Mặc định `127.0.0.1` (Docker image đặt sẵn `0.0.0.0`). Chỉ đổi sang `0.0.0.0` khi chạy trên VPS hay server và cần vào từ máy khác; khi đó phải bật đăng nhập (xem nhóm 3).
- `NAOTA_PORT`: cổng của dashboard. Mặc định `7777`. Đổi khi cổng `7777` đã bị chiếm hoặc bạn muốn cổng khác; đổi xong nhớ mở đúng cổng mới trên trình duyệt.

Một điểm quan trọng về `NAOTA_HOST`: Naota theo nguyên tắc "mặc định là an toàn". Khi địa chỉ nghe KHÔNG phải loopback (tức không phải `127.0.0.1`, `localhost`, `::1`), server coi như đang chạy công khai và **tự bắt buộc đăng nhập**, để người chưa có tài khoản không vào được. Lý do: bộ não AI có toàn quyền trên máy, để hở là nguy hiểm.

### Nhóm 3: Đăng nhập và bảo mật

- `NAOTA_REQUIRE_LOGIN`: ép bật hoặc tắt việc bắt đăng nhập. `1`/`true`/`yes`/`on` là bật, `0`/`false`/`no`/`off` là tắt. Mặc định tự động (bật khi nghe công khai). Chạy ở localhost rồi đưa ra ngoài qua tunnel (Cloudflare, ngrok...) thì đặt `NAOTA_REQUIRE_LOGIN=1` để chặn người lạ.
- `NAOTA_ADMIN_USER`: tên đăng nhập admin được tạo sẵn khi deploy. Mặc định `admin`. Đặt cùng `NAOTA_ADMIN_PASSWORD` để có sẵn tài khoản, server công khai không lúc nào thiếu admin.
- `NAOTA_ADMIN_PASSWORD`: mật khẩu admin được tạo sẵn khi deploy. Mặc định để trống. Deploy công khai thì đặt một mật khẩu mạnh ở đây. Có biến này mà chưa có admin, Naota tạo admin ngay lúc khởi động và đóng luôn màn tạo tài khoản (an toàn nhất khi chạy công khai).
- `NAOTA_RESET_2FA`: gỡ xác thực 2 lớp MỘT lần lúc khởi động, dùng khi bị khoá vì mất điện thoại hoặc 2FA do người lạ cài. Nó đăng xuất mọi phiên và ghi vào nhật ký bảo mật. Mặc định để trống. Cách dùng: đặt `1`, Redeploy, đăng nhập, bật 2FA mới rồi xoá biến. Mỗi giá trị chỉ có tác dụng một lần, nên lỡ quên biến cũ cũng không xoá 2FA mới; lần sau cần thì đặt giá trị khác (ví dụ ngày hôm đó). Xem [Khi nghi bị chiếm quyền](14-bao-mat-tai-khoan.md#khi-nghi-bị-chiếm-quyền).
- `NAOTA_SETUP_2FA`: mở sẵn màn quét QR để bật xác thực 2 lớp ở trang Tài khoản. `1` là mở sẵn, mặc định tắt. Dùng khi muốn bật 2FA ngay lần đăng nhập đầu. Cờ này chỉ là **lời nhắc**, nó KHÔNG tự bật 2FA: phải quét QR và nhập đúng một mã thì 2FA mới bật thật, vì bật trước khi bạn chứng minh app tạo đúng mã là tự khoá mình ở ngoài. Bật hay tắt 2FA lúc nào cũng làm được ngay ở Dashboard → Tài khoản, không cần biến này.
- `NAOTA_SECURE_COOKIE`: chỉ gửi cookie qua HTTPS. `1`/`true`/`yes`/`on` là bật, mặc định tắt. Chỉ bật khi CHẮC CHẮN chạy HTTPS từ đầu tới cuối (tên miền riêng có SSL). Bật nhầm khi proxy đang chạy HTTP thì bị kẹt vòng đăng nhập: gõ đúng mật khẩu vẫn bị đẩy về trang login.
- `NAOTA_ALLOWED_HOSTS`: thêm tên máy được phép gọi Naota (chống CSRF và DNS-rebinding), nhiều tên thì cách nhau bằng dấu phẩy. Mặc định để trống. Dùng khi chạy sau reverse proxy với tên miền chưa khai trong app, chưa đặt mật khẩu, và bị báo 403 "host không được phép". Mặc định đã cho phép `localhost`, `127.0.0.1`, `::1` và tên miền bạn đặt trong Cài đặt.
- `NAOTA_ENABLE_USER_PLUGINS`: công tắc tắt hẳn plugin do bạn cài; đặt `false` là không nạp. Mặc định bật. Plugin bạn cài được nạp sẵn, nhưng mỗi plugin chỉ chạy khi bạn bật nó trong app. Đặt `false` khi muốn chặn hẳn trên máy này (plugin của người dùng chạy CODE PYTHON THẬT trong tiến trình server). Tên cũ vẫn nhận: `NAOTA_ENABLE_VAULT_PLUGINS`. Plugin đi kèm app (bundled) không chịu công tắc này. Xem [Plugins](20-plugins.md).
- `NAOTA_BLOCK_BOTS`: trả 403 cho bot AI, máy tìm kiếm, công cụ SEO và máy quét tự khai tên, để link quản trị lỡ lộ ra cũng không bị đọc hay lên Google. Webhook, cửa OAuth và link chia sẻ `/s/` thì không bao giờ bị chặn. `0`/`false`/`no`/`off` là tắt, mặc định bật. Tắt khi một dịch vụ bạn dùng bị chặn nhầm vì tên trùng danh sách. Tắt chỉ bỏ lớp 403; header `noindex` và `/robots.txt` vẫn còn. Xem [Chặn công cụ tìm kiếm và bot AI](14-bao-mat-tai-khoan.md#chặn-công-cụ-tìm-kiếm-và-bot-ai).
- `NAOTA_TERMINAL`: công tắc tắt hẳn Dòng lệnh (nhóm Nâng cao). `0`/`off`/`false`/`no` là tắt, mặc định bật. Dùng khi không muốn trình duyệt mở được bất kỳ dòng lệnh nào. Terminal vốn chỉ mở cho trình duyệt ĐÃ ĐĂNG NHẬP (token API không vào được), nhưng nhiều người vẫn muốn khoá cứng ngay ở máy chủ. Xem [Terminal](27-tab-code-terminal.md).
- `NAOTA_TERMINAL_SHELL`: shell mà Terminal chạy. Mặc định `$SHELL`, không có thì `bash` hoặc `sh`; trên Windows là `powershell.exe` rồi tới `cmd.exe`. Đổi khi muốn dùng shell khác (`zsh`, `fish`, `cmd.exe`).
- `NAOTA_TERMINAL_CWD`: thư mục trang Terminal mở ra. Mặc định là HOME của user chạy Naota. Đổi khi muốn shell mở sẵn ở gốc brain hay một thư mục dự án khác.
- `NAOTA_AUTO_INSTALL_CLIS`: bản Docker tự cài Antigravity CLI (`agy`) và Grok Build (`grok`) lúc khởi động nếu máy chưa có. Mặc định `1` (bật). Đặt `0` khi máy chủ không ra được Internet hoặc bạn không muốn có hai CLI này. Chỉ cài một lần và giữ qua mọi lần cập nhật; nhật ký cài nằm ở `/data/home/.cli-auto-install/install.log`. Biến này không đụng tới Claude Code, nó có công tắc riêng ngay dưới.
- `NAOTA_AUTO_INSTALL_CLAUDE`: bản Docker tự tải Claude Code từ nguồn chính thức của Anthropic lúc khởi động, vì ảnh không được phép mang sẵn. Mặc định `1` (bật). Đặt `0` khi bạn không dùng Claude, hoặc muốn tự cài. Bản mới tải riêng, chạy thử được rồi mới thay bản đang dùng; tải hỏng thì bản cũ vẫn chạy và Naota thử lại mỗi giờ. Naota giữ bản đang dùng và một bản trước đó trong `/data/home/.naota-claude`.
- `NAOTA_NPM_REGISTRY`: địa chỉ kho npm dùng thay cho `registry.npmjs.org`, ví dụ `https://npm.congty.vn/`. Mặc định để trống. Dùng khi máy chủ chỉ được ra một kho npm nội bộ. Claude Code và các kết nối chạy bằng `npx` tải qua kho này. Kho npm không ra được thì Naota thử tiếp `downloads.claude.ai`, nơi chính thức của Anthropic. Đi qua proxy thì đặt `HTTPS_PROXY` và `NO_PROXY` như thường.
- `NAOTA_CLAUDE_BIN`: đường dẫn tới một `claude` bạn tự cài. Mặc định để trống (Naota tự tìm). Đặt rồi thì cả thẻ Claude Code lẫn lượt chat đều chạy đúng tệp đó, và bản Docker không tải bản khác nữa.
- `NAOTA_CLAUDE_INSTALL_WAIT_S`: số giây một lượt chat hay một câu trả lời của bot chờ Claude Code cài xong ở lần khởi động đầu. Nhắc việc, việc Kanban và vòng lặp thì không đứng chờ: chúng lùi lại 2, 5, 10 rồi 15 phút một lần cho tới khi có Claude, mỗi việc chỉ chạy một lần. Mặc định `1200` (20 phút). Quá hạn thì lượt đó báo rõ là Claude chưa cài xong.
- `NAOTA_TERMINAL_REMOTE`: báo cho các CLI trong Terminal rằng người dùng đang ngồi ở MÁY KHÁC (đặt `SSH_CONNECTION`). Mặc định tự đoán: bật khi máy chủ không có màn hình (VPS, Docker), tắt trên Windows hay macOS chạy thẳng và Linux có màn hình. Bật (`1`) khi đăng nhập `agy`, `claude`, `codex`... in link rồi đứng im, vì chúng tưởng trình duyệt nằm cùng máy; bật lên thì chúng hỏi chỗ dán mã. Tắt (`0`) nếu máy chủ thật sự mở được trình duyệt cho bạn (ví dụ có X11 forwarding). Xem [Terminal](27-tab-code-terminal.md).
- `NAOTA_BROWSER`: công tắc của trang Trình duyệt. `0` là tắt hẳn trên máy này, mặc định bật. Dùng khi máy yếu, hoặc không muốn dashboard mở được trình duyệt nào. Xem [Trình duyệt](38-trinh-duyet.md).
- `NAOTA_BROWSER_PATH`: đường dẫn tới Chromium, Chrome hoặc Edge cho trang Trình duyệt. Mặc định dùng bản tải ở trang Công cụ, rồi tới Chrome hay Edge có sẵn. Đổi khi muốn dùng bản trình duyệt khác bản Naota tự tìm.
- `NAOTA_BROWSER_IDLE_MIN`: số phút không ai xem trang Trình duyệt thì trình duyệt tự tắt. Mặc định `10`. Tăng để giữ lâu hơn, giảm để trả RAM sớm hơn.
- `NAOTA_BROWSER_MAX_TABS`: số tab nhiều nhất của trang Trình duyệt. Mặc định `6`. Máy nhiều RAM thì tăng, máy yếu thì giảm.
- `NAOTA_BROWSER_MAX_DOWNLOAD_MB`: cỡ lớn nhất của một file tải về từ trang Trình duyệt, tính bằng MB. Mặc định `200`. Tăng khi cần tải file lớn hơn vào brain.
- `NAOTA_BROWSER_SEARCH`: địa chỉ tìm kiếm của ô địa chỉ, `%s` là chỗ điền chữ cần tìm. Mặc định Google. Đổi khi muốn tìm bằng công cụ khác, ví dụ `https://duckduckgo.com/?q=%s`.

Về tài khoản admin lần đầu: chạy công khai mà chưa có admin thì lần đầu mở app chỉ hỏi tên đăng nhập và mật khẩu, nghĩa là **ai mở link trước thì tạo được admin**. Vì thế nên đặt sẵn `NAOTA_ADMIN_USER` và `NAOTA_ADMIN_PASSWORD` (`install.sh` đã hỏi sẵn hai biến này) để server bật lên là có admin, hoặc tạo tài khoản ngay khi deploy xong. Đăng nhập xong thì bật xác thực 2 lớp (2FA). Xem thêm ở [Bảo mật & tài khoản](14-bao-mat-tai-khoan.md).

Về tên miền riêng và HTTPS: trên VPS dùng Caddy, bạn gõ tên miền ngay ở **Cài đặt → Chung → ĐỊA CHỈ WEB & SSL** rồi bấm **Bật SSL**. Với Hostinger, trang hướng dẫn tạo sẵn biến `DOMAIN_NAME` để bạn chép sang Docker Manager rồi Redeploy. Khi bạn vào đúng tên miền qua HTTPS, server tự bật cookie Secure, nên không phải đặt `NAOTA_SECURE_COOKIE` bằng tay. Chi tiết ở [Thương hiệu & tên miền](15-thuong-hieu-ten-mien.md).

### Nhóm 4: Chỗ để dữ liệu (Second Brain và state)

- `CLAUDE_CWD`: thư mục dự phòng cho vài việc phụ của engine Claude (nhập nguồn, terminal lúc chưa chọn brain). **Chat thì luôn chạy trong thư mục của brain đang chọn** và không đọc biến này nữa, nên file Naota tạo từ chat nằm đúng trong brain. Mặc định là thư mục gốc dự án (Docker: `/app`). Gần như không phải đặt.
- `BRAINS_DIR`: thư mục cha chứa mọi brain, mỗi thư mục con là một Second Brain. Brain mặc định là `<BRAINS_DIR>/Brain Default`. Mặc định `brains/` trong dự án (Docker: `/brains`). Đổi khi muốn để các brain ở chỗ khác (ví dụ một ổ dữ liệu riêng, hay chỗ gắn bản sao lưu git).
- `OBSIDIAN_VAULT_PATH`: đường dẫn tới vault Second Brain chính. Mặc định `vault/` trong dự án (Docker: `/data/vault`). Trên server đã có vault Obsidian thật thì trỏ biến này vào đó. Để trống thì Naota dùng vault mẫu trong repo (máy mới chạy được ngay).
- `BRAIN_PATH`: thư mục brain kiểu cũ, từ thời mỗi máy một brain, nay chỉ còn để chuyển dữ liệu cũ. Mặc định `brain/` trong dự án (Docker: `/data/brain`). Gần như không phải đụng, đừng dùng cho bản cài mới.
- `SOURCES_PATH`: chỗ lưu file đính kèm từ chat (làm nguồn cho Second Brain). Mặc định `brain/01 - Sources/` trong dự án. Đổi khi muốn để thư mục nguồn ở chỗ khác.
- `NAOTA_STATE_DIR`: chỗ Naota ghi trạng thái riêng: `settings.json`, phiên đăng nhập, cấu hình việc định kỳ, khoá mã hoá `.secret_key`, cơ sở dữ liệu hội thoại. Mặc định `server/` (Docker: `/data/state`). Trên Docker hay VPS phải trỏ vào một volume ghi được, vì mã nguồn trong container chỉ đọc. Máy cá nhân để trống là được.
- `NAOTA_SESSIONS_DB`: đường dẫn tới file cơ sở dữ liệu lưu phiên hội thoại (`conversations.db`). Mặc định nằm trong `NAOTA_STATE_DIR`. Đổi khi muốn để lịch sử phiên ở chỗ khác. Xem [Phiên hội thoại](04-phien-hoi-thoai.md).
- `NAOTA_FILES_ROOT`: giới hạn trên của trang Tài liệu (không bấm "Lên một cấp" quá chỗ này được). `brain` hoặc `vault` là khoá trong brain; `drive` hoặc `root` là cả ổ đĩa chứa brain; một `<đường dẫn>` là một thư mục cụ thể (phải chứa brain). Mặc định: chạy localhost thì cả ổ đĩa, nghe công khai thì khoá trong brain. Chạy công khai (VPS) mà vẫn muốn xem rộng thì đặt `drive` hay một thư mục cha; chạy local mà muốn khoá chặt trong brain thì đặt `brain`.

Ghi chú về Second Brain: `BRAINS_DIR` mới là thư mục thật chứa các brain của bạn (không phải `brain/` ở gốc repo, đó là đường dẫn kiểu cũ). Để trống thì chạy được ngay với dữ liệu mẫu trong repo. Cách bộ nhớ vận hành xem ở [Second Brain: bộ nhớ, Wiki, INGEST](13-second-brain-bo-nho-wiki.md) và [Đồ thị tri thức](03-do-thi-tri-thuc.md).

**Cẩn thận với `.secret_key`:** trong thư mục `NAOTA_STATE_DIR` có một tệp nhỏ tên `.secret_key`. Đây là khoá để mã hoá các trường bí mật trong `settings.json` (API key OpenRouter, Anthropic, OpenAI, Gemini, token đăng nhập ChatGPT, token Telegram, token GitHub để sao lưu, key ElevenLabs). Chép `settings.json` sang máy khác mà quên `.secret_key` thì **mất trắng mọi khoá**: Naota không giải mã được nên trả về chuỗi rỗng, bạn phải nhập lại từng khoá. Sao lưu thì sao lưu cả hai. Nếu máy thiếu thư viện `cryptography`, Naota không mã hoá được: bí mật bị lưu với tiền tố `plain:` và log có một dòng cảnh báo; cài `pip install cryptography` rồi khởi động lại là xong. Chi tiết ở [Bảo mật & tài khoản](14-bao-mat-tai-khoan.md).

### Nhóm 5: Giọng đọc (TTS)

- `TTS_VOICE`: giọng đọc mặc định (Edge TTS miễn phí). Mặc định `en-US-EmmaMultilingualNeural`. Đổi khi muốn giọng khác, ví dụ giọng nam tiếng Việt hay giọng tiếng nước ngoài.
- `TTS_RATE`: tốc độ đọc, ghi bằng phần trăm cộng hoặc trừ. Mặc định `+5%`. Thấy nhanh quá thì giảm (ví dụ `+0%` hay `-10%`), muốn nhanh hơn thì tăng (ví dụ `+15%`).

Hai biến TTS này chỉ áp cho giọng Edge TTS miễn phí mặc định. Nếu bạn dùng nhà cung cấp giọng khác (OpenAI TTS hay ElevenLabs) thì cấu hình nằm trong bảng Cài đặt của app, không qua `.env`. Cách trò chuyện và bật giọng nói xem ở [Trò chuyện & giọng nói](02-tro-chuyen-va-giong-noi.md).

### Nhóm 6: Deploy, tên miền và cập nhật

- `DOMAIN_NAME`: tên miền mà reverse proxy (Traefik của Hostinger) đưa về Naota. Naota đọc nó để so với tên miền bạn gõ trong app và biết có cần Redeploy không. Mặc định để trống (compose Hostinger đặt `localhost`). Deploy Hostinger thì đặt bằng tên miền của bạn trong Docker Manager rồi Redeploy; trang hướng dẫn trong app có nút **Sao chép biến** để chép sẵn dòng này.
- `NAOTA_DEPLOY_TARGET`: nói rõ Naota đang chạy ở đâu: `hostinger`, `vps`, `native` hoặc `windows`. Mặc định tự đoán (hostname `.hstgr.cloud` là hostinger, chạy Docker là vps). Gần như không phải đặt tay, compose Hostinger đã đặt sẵn `hostinger`. Chỉ đặt khi Naota đoán sai và trang tên miền hiện sai hướng dẫn.
- `WATCHTOWER_TOKEN`: token để nút "Cập nhật luôn" (trang **Cập nhật**) gọi Watchtower khi chạy Docker. Trong `docker-compose.yml` mặc định là `naota-update`; ngoài Docker thì để trống (không có biến thì Naota coi như Watchtower không chạy). Muốn chặt hơn thì đổi thành một chuỗi ngẫu nhiên và đặt cùng giá trị cho cả app lẫn service watchtower.
- `NAOTA_AUTO_UPDATE`: cho Watchtower TỰ dò bản mới rồi dựng lại container, không phải bấm nút. Mặc định `false`, và tắt là có chủ ý: bật lên thì app tự khởi động lại bất kỳ lúc nào có bản mới, cắt ngang việc nền và phiên chat đang chạy. Đặt trong `.env` (Hostinger: ô Environment) rồi dựng lại stack.
- `NAOTA_AUTO_UPDATE_INTERVAL`: Watchtower bao lâu dò bản mới một lần, tính bằng GIÂY. Mặc định `86400` (24 giờ). Chỉ có tác dụng khi `NAOTA_AUTO_UPDATE=true`. Đừng đặt quá ngắn, vì mỗi lần có bản mới là app khởi động lại một lần.
- `NAOTA_RESUME_AFTER_RESTART`: việc đang dở lúc máy chủ khởi động lại (việc team, lượt chat, việc nền) tự chạy tiếp. Mặc định `1`. Đặt `0` để về cách cũ: việc bị cắt nằm chờ bạn bấm Làm tiếp hoặc Thử lại. Bước nào đã kịp làm một việc ra bên ngoài (gửi, đăng) thì luôn dừng lại hỏi, không tự làm lại.

### Nhóm 7: Biến nâng cao (ít khi phải đụng)

Thời gian chờ và trần chạy:
- `NAOTA_MINIFY`: máy chủ tự nén gọn JS/CSS của giao diện trước khi gửi cho trình duyệt (bỏ chú thích và khoảng trắng thừa, giữ nguyên số dòng). `0` là gửi bản gốc. Mặc định `1`. Chỉ tắt khi gỡ lỗi giao diện và cần xem đúng mã nguồn trong công cụ của trình duyệt; tắt thì lần mở đầu nặng hơn khoảng 40%.
- `NAOTA_CLAUDE_IDLE_TIMEOUT`: thời gian chờ tối đa (giây) khi engine đã trả lời rồi lặng đi giữa chừng mà KHÔNG có tool nào đang chạy. `0` là không giới hạn, và mặc định là `0`. Lý do bỏ trần: engine im không có nghĩa là treo (model nghĩ ở mức nỗ lực cao, hay đang soạn một file dài để ghi ra, đều có thể im hàng phút). Chỉ đặt số dương khi bạn thật sự muốn tự cắt lượt.
- `NAOTA_CLAUDE_FIRST_TIMEOUT`: thời gian chờ tối đa (giây) cho chữ ĐẦU TIÊN của một lượt. `0` là không giới hạn, mặc định `0`. Cùng lý do như trên: hội thoại dài thì lượt đầu phải nạp lại cả ngữ cảnh nên lâu.
- `NAOTA_CLAUDE_TOOL_TIMEOUT`: thời gian chờ tối đa (giây) khi một TOOL của Claude Code hay Codex đang chạy dở (dựng video, tách nền, build...). Mặc định `0`, không giới hạn. Đặt số dương nếu muốn tự cắt tool chạy quá lâu. Nút Dừng lúc nào cũng cắt được.
- `NAOTA_BG_MAX_WALL_S`: thời gian tối đa (giây) của một lần chạy việc nền (Kanban, nhắc hẹn, bước workflow). Mặc định `0`, không giới hạn. Đặt số dương nếu muốn việc nền tự dừng sau chừng đó giây. Ở trang Việc, bạn dừng tay lúc nào cũng được.
- `NAOTA_TEAM_TURN_TIMEOUT` / `NAOTA_TEAM_STEP_TIMEOUT`: thời gian tối đa (giây) của một lần trả lời trong Nhóm và của một bước trong việc nhóm. Mặc định `0`, không giới hạn. Đặt số dương để có trần trở lại (thấp nhất là 30 và 60 giây).

Codex (ChatGPT) và rào sandbox:
- `NAOTA_CODEX_SANDBOX`: việc nền chạy bằng Codex (ChatGPT) có dùng rào sandbox riêng của Codex không. `auto` là có, theo mức quyền của việc (suggest thành read-only, auto thành workspace-write); `off` là không đặt rào riêng. Mặc định `auto`, nhưng **ảnh Docker đặt sẵn `off`**, và `install.sh` ghi `off` vào `.env` khi dò thấy máy chặn.
  - Vì sao: Codex bọc lệnh đọc, ghi file bằng bubblewrap, mà bubblewrap không khởi động được trong container (user thường, không có CAP_SYS_ADMIN, Ubuntu 24.04 còn chặn user namespace bằng AppArmor). Khi đó rào không chặt hơn mà chết hẳn: mọi việc nền chạy bằng ChatGPT không đọc nổi một file nào.
  - Cài thẳng lên máy (không Docker) cũng có thể gặp y như vậy, vì Ubuntu 24.04 mặc định chặn user namespace bằng AppArmor; VPS chạy Ubuntu 24.04 thường cũng cần `off`. `install.sh` tự dò (chạy thử `codex sandbox -- true` bằng đúng tài khoản chạy Naota) và chỉ ghi `off` khi rào hỏng; giá trị chủ máy đã đặt thì giữ nguyên. Máy cài trước bản này: tự thêm dòng `NAOTA_CODEX_SANDBOX=off` vào `.env` rồi khởi động lại.
  - Muốn giữ rào trên Ubuntu 24.04 thì phải nới chính máy: `sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0`, ghi vào `/etc/sysctl.d/` để còn sau khi khởi động lại. Đổi lại, mọi chương trình trên máy đều tạo được user namespace.
  - Cái giá của `off`: Codex không có danh sách cho phép theo từng lần gọi như Claude, nên ở mức `suggest` không còn gì chặn nó ghi file. Rào tiền, đơn hàng, đăng bài, gửi tin KHÔNG bị ảnh hưởng, vì chúng nằm ở MCP Hub.
  - Thêm một hệ quả: Team ở chế độ **Cần chủ duyệt** từ chối thành viên chạy bằng ChatGPT, vì không có sandbox thì Naota không chặn được lệnh máy của Codex trước khi nó chạy. Muốn giữ ChatGPT trong nhóm cần duyệt trên Docker: đặt `NAOTA_CODEX_SANDBOX=auto` và cho container chạy được bubblewrap (thường là `security_opt: [apparmor:unconfined, seccomp:unconfined]` trong compose, tức nới rào của chính container), rồi khởi động lại. Không thì chuyển thành viên đó sang Claude Code hoặc một bộ não dùng API key.
- `NAOTA_CODEX_BIN`: đường dẫn tuyệt đối tới file chạy `codex`. Mặc định tự dò trong PATH và những chỗ cài quen. Đặt khi Codex CLI cài ở chỗ lạ mà Naota không tìm thấy.

Antigravity CLI và Grok Build:
- `NAOTA_AGY_PROMPT_DAI`: ép cách Naota đưa prompt cho Antigravity CLI khi prompt dài quá trần của dòng lệnh: `stdin` (bơm qua ống dẫn), `file` (ghi ra file rồi bảo model tự đọc), `argv` (nhét thẳng vào dòng lệnh). Mặc định để trống, Naota tự chọn: thử stdin trước, hỏng thì lui về file. Chỉ đặt khi máy bạn gặp ca lạ. Windows giới hạn cả dòng lệnh ở 32767 ký tự, trong khi system prompt của Naota đã hơn 36.000, nên `argv` ở đó chắc chắn hỏng. Xem [Models & engine](10-models-va-engine.md).
- `NAOTA_AGY_TIMEOUT`: thời gian tối đa (giây) của một lượt chạy Antigravity CLI. Naota truyền luôn số này xuống `--print-timeout` của CLI. Mặc định `0`, không giới hạn. Để trống hay `0` là không có trần ở mức `full` và `auto`; mức `suggest` vẫn giữ lưới 15 phút vì nó không tự duyệt tool. Đặt số dương khi muốn tự cắt lượt dài. Naota luôn truyền một con số cho `agy`, vì không truyền thì nó tự cắt ở phút thứ 5.
- `NAOTA_AGY_MCP_HOME`: Naota có được ghi cấu hình MCP vào HOME của bạn không (`~/.gemini/config/mcp_config.json`, chỗ `agy` THẬT SỰ nạp MCP). `0` là không, chỉ ghi `<brain>/.agents/mcp_config.json`. Mặc định để trống, tức là có ghi. Đặt `0` nghĩa là chấp nhận Antigravity **mất hết tool của Naota** trên mọi bản `agy` chưa vá issue #60 (bản đó thấy cấu hình workspace rồi bỏ qua). Chỉ đặt khi bạn không muốn Naota đụng vào file dùng chung với Antigravity IDE.
- `NAOTA_AGY_MCP_CONFIG`: ghi cấu hình MCP cho `agy` vào ĐÚNG file này, thay cho hai đường HOME mặc định. Mặc định để trống. Dùng khi bản `agy` của bạn để cấu hình ở chỗ khác.
- `NAOTA_AGY_MCP_KEY`: tên khoá địa chỉ Naota ghi vào mục MCP: `serverUrl` (bản hiện hành) hay `url` (bản 1.0.x cũ). Mặc định để trống, tức là ghi cả hai. Chỉ đặt khi bản `agy` của bạn từ chối mục có khoá lạ. Ghi cả hai để bản nào cũng nhận ra; máy dựng Naota không tải được `agy` nên chỗ này chưa đo trực tiếp được.
- `NAOTA_GROK_BIN`: đường dẫn thẳng tới file chạy `grok` (Grok Build CLI). Mặc định để trống, Naota tự tìm trong PATH và `~/.local/bin`. Chỉ đặt khi máy cài nó ở chỗ lạ.
- `GROK_DISABLE_AUTOUPDATER`: tắt bộ tự cập nhật của Grok Build CLI. Naota TỰ đặt `1` cho mọi lượt nó chạy `grok`, nhưng tôn trọng giá trị bạn đặt sẵn. Đặt `0` nếu muốn CLI tự nâng cấp, dù không nên: Naota chạy nó không có màn hình, bộ cập nhật chen vào giữa lượt sẽ in thêm chữ vào kết quả hoặc ghi vào chỗ chỉ đọc. Muốn nâng cấp thì chạy tay `grok update`.
- `NAOTA_GROK_TIMEOUT`: thời gian tối đa (giây) của một lượt chạy Grok Build CLI. Mặc định `0`, không giới hạn. Để trống hay `0` là không có trần. Riêng bản CLI không có cờ `--permission-mode` thì vẫn giữ lưới 900 giây: Naota không truyền được cờ đó, một lượt không màn hình dừng lại xin duyệt sẽ treo im mãi, và lưới này là thứ duy nhất gỡ ra được.

Bot và vòng gọi tool:
- `NAOTA_BOT_MAX_IMAGES`: số ảnh nhiều nhất một bot chăm khách gửi kèm MỘT câu trả lời (Zalo, Messenger, Telegram...), trong khoảng 1 tới 20. Mặc định `4`. Tăng khi cần cho khách xem nhiều ảnh một lượt (phòng cho thuê, mẫu sản phẩm). Mỗi ảnh là một tin gửi đi dưới tên bạn, nên đừng đặt cao quá mức cần. Đổi xong khởi động lại Naota.
- `NAOTA_MAX_TOOL_ROUNDS`: số vòng gọi tool nhiều nhất trong MỘT lượt trả lời của **bot nói chuyện với khách** khi chạy bằng API key (OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama), trong khoảng 1 tới 120. Mặc định `30`. Việc của chính bạn (khung chat, trang Code, việc nền) không theo trần này mà theo `NAOTA_MAX_TOOL_ROUNDS_CODING` ngay dưới. Giữ thấp để người lạ nhắn bot không bắt Naota đốt hàng trăm vòng token. Claude Code và Codex KHÔNG theo trần này, chúng tự quản vòng lặp của mình.
- `NAOTA_MAX_TOOL_ROUNDS_CODING`: số vòng gọi tool nhiều nhất trong MỘT lượt **việc của bạn** chạy bằng API key: mọi khung chat của bạn, trang Code, và việc nền (task, loop, workflow, team). Tối đa 2000, `0` là không đặt trần. Mặc định `500`. Phanh chính để model khỏi kẹt là phát hiện vòng lặp không tiến (gọi y hệt mà kết quả y hệt thì dừng ở vòng thứ 5; chờ một việc đang chạy thì tối đa 30 lần; xoay vòng A-B-A-B thì dừng). Việc dài như điền cả trăm dòng sheet hay dựng video vẫn chạy được tới cuối. Tên biến giữ từ hồi chỉ trang Code dùng.
- `NAOTA_TOOL_LOOP_BUDGET_CHARS`: số ký tự kết quả tool được giữ trong MỘT lượt chạy bằng API key. Vượt thì các kết quả cũ bị rút về đoạn đầu, kết quả mới nhất giữ nguyên. Mặc định `200000`. Để lượt dài không tràn ngữ cảnh của model và không đắt dần qua mỗi vòng. Model có cửa sổ lớn (1 triệu token) thì tăng; model cửa sổ nhỏ hay báo quá hạn mức giữa chừng thì giảm. `0` là tắt.

Làm gọn kết quả tool:
- `NAOTA_TOOL_RESULT_SHAPING`: bật tắt việc làm gọn kết quả tool trước khi model đọc. Kết quả lớn được cất nguyên vẹn (có mã hoá), model nhận phần gọn kèm mã tham chiếu và đọc lại bằng `naota_query`. `0` là tắt, `1` là bật kể cả khi bạn để mức tiết kiệm Tắt. Mặc định bật, trừ khi bạn tự chọn mức tiết kiệm Tắt. Tắt khi cần so với cách chạy cũ. Cũng chỉnh được bằng `mcp.result_shaping` (`"auto"`, `true`, `false`) trong `settings.json`.
- `NAOTA_TOOL_RESULT_INLINE_CHARS`: kết quả tool dài tới số ký tự này (sau khi bỏ thụt dòng và trường rỗng) thì đưa thẳng cho model, dài hơn thì cất đi và đưa phần gọn, trong khoảng 2.000 tới 200.000. Mặc định `8000`. Model có cửa sổ ngữ cảnh rộng và bạn muốn ít vòng gọi hơn thì tăng, nhưng tăng là tốn token hơn.
- `NAOTA_TOOL_RESULT_PREVIEW_CHARS`: cỡ phần gọn mà model nhận thay cho một kết quả lớn. Mặc định `6000`. Ít khi phải đổi.
- `NAOTA_TOOL_RESULT_TTL_HOURS`: bản đầy đủ của kết quả tool được giữ bao nhiêu giờ rồi tự xoá, trong khoảng 1 tới 336. Mặc định `24`. Việc kéo dài nhiều ngày mà cần đọc lại kết quả cũ thì tăng.
- `NAOTA_TOOL_RESULT_STORE_MB`: dung lượng tối đa của kho kết quả tool (`tool_results.sqlite3` trong thư mục state). Đầy thì bản cũ nhất bị xoá trước. Mặc định `256`. VPS ít đĩa thì giảm.
- `NAOTA_RESULT_REPEAT_REFS`: trong một lượt (với mọi bộ não), kết quả y hệt của cùng công cụ, cùng tham số được đưa cho model thành một dòng tham chiếu tới bản đã có. Công cụ vẫn chạy lại thật. `0` là tắt, `1` là bật kể cả khi bạn để mức tiết kiệm Tắt. Mặc định bật, trừ khi bạn tự chọn mức tiết kiệm Tắt. Tắt khi cần so trước và sau bằng `tools/quality_eval.py`. Cũng chỉnh được bằng `mcp.result_repeat_refs` (`"auto"`, `true`, `false`) trong `settings.json`.

Nạp skill, prompt nền và các công cụ phụ:
- `NAOTA_SKILL_SECTIONS`: nạp có chọn lọc những skill dài kiểu thực đơn (Naota chọn phần cần trước khi nạp, không chắc thì nạp đủ). `1` là bật cho mọi phiên chat của chủ, `0` là tắt hẳn. Mặc định chạy ở khoảng 10% phiên chat của chủ, tắt khi bạn chọn mức Tắt. Tăng tỉ lệ bằng `context_runtime.skill_sections.allocation_basis_points` (10000 là mọi phiên). Thêm skill tự viết bằng dòng `sections: select` ở phần đầu SKILL.md, hoặc bằng danh sách `context_runtime.skill_sections.skills` trong `settings.json`.
- `NAOTA_BG_LEAN_PROMPT`: việc chạy nền (việc Kanban, việc lặp, nhắc hẹn có làm việc) trên bộ não dùng khoá API mang một bộ luật việc nền ngắn thay cho CLAUDE.md. Mọi luật về hành động vẫn giữ; gói thuê bao (Claude Code, ChatGPT, Grok, Antigravity) không đổi gì. `1` là bật cho mọi việc, `0` là tắt hẳn. Mặc định chạy ở khoảng 10% việc nền, tắt khi bạn chọn mức Tắt. Tăng tỉ lệ bằng `context_runtime.background_prompt.allocation_basis_points` (10000 là mọi việc).
- `NAOTA_QUERY_MAX_PAGES`: số trang nhiều nhất `naota_query` tự lật khi gom dữ liệu từ một tool đọc, trong khoảng 1 tới 500. Mặc định `200`. Nguồn dữ liệu giới hạn tần suất gắt thì giảm.
- `NAOTA_SCOUT`: bật tắt trinh sát (`naota_scout`): model chính giao việc đọc dữ liệu nặng cho model việc nền và chỉ nhận lại kết luận. `0` là tắt, mặc định bật. Tắt nếu không muốn model nền bị gọi giữa lượt chat. Cũng chỉnh được bằng `mcp.scout` trong `settings.json`.
- `NAOTA_SCOUT_MAX_WALL_S` / `NAOTA_SCOUT_MAX_PARALLEL`: thời gian tối đa của một lượt trinh sát (giây) và số trinh sát chạy cùng lúc trên cả máy. Mặc định `300` và `2`. Model nền chậm thì tăng thời gian. Hết giờ hay hết chỗ thì model chính tự làm như cũ.
- `NAOTA_CODE_MODE`: bật tắt `naota_code`: model viết một đoạn Python gọi nối nhiều tool rồi chỉ trả về phần in ra. Chỉ được đọc, trừ lệnh ghi qua thẻ API tuỳ chỉnh có Toàn quyền. `0` là tắt, mặc định bật. Cũng chỉnh được bằng `mcp.code_mode` trong `settings.json`.
- `NAOTA_CODE_MODE_MAX_CALLS` / `NAOTA_CODE_MODE_MAX_WALL_S` / `NAOTA_CODE_MODE_CPU_S` / `NAOTA_CODE_MODE_MEM_MB`: trần số lần gọi tool, thời gian (giây), giây CPU và bộ nhớ (MB) của một lượt `naota_code`. Mặc định `40`, `120`, `30` và `1024`. Vượt trần thì lượt đó dừng, model tự gọi tool như cũ.
- `NAOTA_CODE_MODE_MAX_WRITES`: số lời gọi ghi tối đa qua thẻ API tuỳ chỉnh trong một lượt `naota_code`. `0` là không cho script ghi. Mặc định `10`. Cũng chỉnh được bằng `mcp.code_mode_max_writes` trong `settings.json` (0 tới 200).
- `NAOTA_CODE_MODE_WRITES_PER_10MIN`: số lời gọi ghi tối đa từ script cho mỗi kết nối trong 10 phút, cộng dồn mọi lượt. Mặc định `30`. Chạm trần thì script bị từ chối ghi, model vẫn gọi tool trực tiếp được.
- `NAOTA_RECIPES`: bật tắt "công thức" của việc định kỳ: sau hai lần chạy giống nhau ở hai ngày khác nhau, Naota tự lấy sẵn dữ liệu trước khi model chạy. `0` là tắt, mặc định bật. Tắt nếu muốn lần nào model cũng tự dò từ đầu. Cũng chỉnh được bằng `mcp.recipes`. Muốn bỏ một công thức thì xoá file của nó trong `<brain>/Naota/recipes/`.

Chạy song song (Kanban và Team):
- `NAOTA_KANBAN_MAX_WORKERS`: số việc Kanban chạy cùng lúc, trong khoảng 1 tới 8. Mặc định `2`. VPS khoẻ mà hàng việc dài thì tăng; máy yếu hay bị nghẽn thì để `1`. Xem [Việc / Kanban](21-viec-kanban.md).
- `NAOTA_TEAM_PARALLEL`: số team chạy việc cùng lúc trên cả máy, trong khoảng 1 tới 64. Mặc định `4`. Nhiều team cùng có việc mà team sau cứ phải chờ thì tăng; máy yếu hay muốn tiết kiệm lượt của gói thì giảm. Mỗi team chạy tối đa `NAOTA_TEAM_JOBS` việc một lúc.
- `NAOTA_TEAM_JOBS`: số việc MỘT team chạy cùng lúc, khi các việc thuộc những cộng sự khác nhau. Thấp nhất là 1. Mặc định `3`. Từ 12/11/2026, hai cộng sự có hai việc khác nhau thì làm song song. Việc của cùng một cộng sự, và việc ghi rõ "sau khi ... xong", vẫn làm lần lượt. Đặt `1` để mỗi team làm từng việc một như trước.
- `NAOTA_TEAM_CLI_SLOTS`: số lượt team gọi model CÙNG LÚC trên mỗi engine dùng gói đăng ký (Claude Code, ChatGPT qua Codex, Grok Build, Antigravity CLI), trong khoảng 1 tới 64. Mặc định `3`. Một cộng sự có thể làm ở nhiều team cùng lúc, nên đây là cái phanh. Nên để thấp: chạy cả chục tiến trình một lúc trên một tài khoản gói dễ dính giới hạn tốc độ hoặc bị khoá tài khoản. Lượt vượt trần thì chờ, không mất.
- `NAOTA_TEAM_API_SLOTS`: giống như trên nhưng cho mỗi engine dùng API key (OpenRouter, OpenAI, Anthropic, Gemini, Groq, DeepSeek, Ollama...). Mặc định `6`. Gói API của bạn cho nhiều lời gọi song song thì tăng; hay gặp lỗi 429 thì giảm.
- `NAOTA_TEAM_JOB_PARALLEL`: số bước Làm của MỘT việc team chạy cùng lúc (mỗi cộng sự một bước), trong khoảng 1 tới 64. Mặc định `3`. Trưởng nhóm chia việc cho 3 người thì 3 người làm cùng lúc rồi mới tổng hợp. Đặt `1` để làm lần lượt như trước.
- `NAOTA_TEAM_TOOL_SLOTS`: số lượt có công cụ (đọc ghi file, MCP) chạy cùng lúc trong MỘT thư mục làm việc. Team đã ghim thư mục riêng thì tính riêng, chưa ghim thì tính chung cả brain. Mặc định `3`. Đặt `1` nếu muốn chặt như trước: trong một thư mục chỉ một cộng sự ghi file một lúc, không ai ghi đè ai, đổi lại chậm hơn.

Bộ nhớ và Wiki:
- `NAOTA_MEMORY_INDEX_MAX`: số ký tự tối đa của chỉ mục bộ nhớ (`MEMORY.md`) nạp vào mọi lượt chat. Vượt thì Naota rút gọn dần phần mô tả chứ không bỏ ký ức. Mặc định `20000`. Bộ nhớ quá dày làm mỗi lượt chat tốn token; muốn siết thì hạ số này. Xem [Second Brain](13-second-brain-bo-nho-wiki.md).
- `NAOTA_WIKI_RECALL`: công cụ `naota_wiki`: Naota tìm trong `wiki/` và `sources/` bằng chỉ mục (file `wiki_recall.db` trong thư mục state) thay vì đọc cả `wiki/index.md` rồi đọc nguyên từng trang. `0` là tắt, mặc định bật. Tắt nếu muốn Naota đọc Wiki kiểu cũ. Xoá `wiki_recall.db` thì lần hỏi sau nó tự lập lại. Xem [Second Brain](13-second-brain-bo-nho-wiki.md).

Engine Claude, Lượng dùng và tạo ảnh:
- `NAOTA_CLAUDE_ENGINE`: (đã cũ) engine Claude giờ luôn chạy qua Agent SDK chính chủ, biến này không còn tác dụng; đặt `cli` hay `sdk-loops` sẽ bị bỏ qua kèm một dòng log. Mặc định `sdk`. Không phải đụng. Engine Claude trục trặc thì báo lỗi kèm log của server.
- `CLAUDE_CONFIG_DIR`: thư mục cấu hình của Claude Code (chỗ có `.credentials.json`). Đặt biến này là ĐÈ hẳn, giống cách Claude Code xử lý. Mặc định `~/.claude`. Đặt khi bạn đã tự đổi thư mục cấu hình của Claude Code.
- `CLAUDE_CODE_OAUTH_TOKEN`: token dài hạn của Claude Code (tạo bằng `claude setup-token`). Claude Code đọc biến này trước cả phiên đăng nhập của nó. Mặc định để trống. Thường không phải đặt: bấm **Kết nối Claude** ở trang Chọn Models là Naota tự lấy token, lưu có mã hoá và đưa cho Claude Code. Chỉ đặt tay khi muốn mọi tiến trình `claude` trên máy dùng chung một token.
- `NAOTA_CLAUDE_PROJECTS_DIR`: chỗ Naota đọc log phiên Claude Code để tính **Mức dùng**. Mặc định `~/.claude/projects`. Đặt khi log Claude Code nằm chỗ khác. Xem [Mức dùng: token & chi phí](23-muc-dung-token.md).
- `NAOTA_CODEX_SESSIONS_DIR`: chỗ Naota đọc log phiên Codex để tính **Mức dùng**. Mặc định `~/.codex/sessions`. Đặt khi log Codex nằm chỗ khác.
- `NAOTA_YOUTUBE_PROXY`: proxy RIÊNG cho phần đọc phụ đề YouTube, dạng `http://user:mat-khau@may-chu:cong`. Chỉ lưu lượng đi YouTube mới qua đây. Mặc định để trống (đi thẳng). Dùng khi Naota cứ báo "YouTube nghi máy chủ này là robot". Gốc của lỗi này là **uy tín của địa chỉ IP**: YouTube đánh dấu các dải IP của nhà cung cấp máy chủ (AWS, Google Cloud, Azure, VPS giá rẻ), nên cùng một đoạn mã chạy ở nhà thì êm mà chạy trên VPS thì bị hỏi giấy. Đi qua một proxy dân cư là đứng ở chỗ khác trên Internet. Đừng dùng `HTTPS_PROXY` của hệ thống cho việc này: nó đẩy **toàn bộ** lưu lượng của Naota qua đó, cả gọi model lẫn MCP, vừa chậm vừa lộ dữ liệu cho bên thứ ba. Xem [Trò chuyện](02-tro-chuyen-va-giong-noi.md).
- `NAOTA_IMAGE_HOST_MODEL`: ghim cứng model chat "chủ" dùng để gọi tool tạo ảnh qua gói ChatGPT. Mặc định để trống, Naota tự chọn: `gpt-5.5` nếu gói có, không thì một model khác trong danh sách model ChatGPT của tài khoản. Đặt khi muốn ép đúng một model. Không đặt thì Naota tự đổi model khi gói báo "model is not supported".
- `NAOTA_IMAGE_MODEL`: model thật sự vẽ ảnh. Mặc định `gpt-image-2`. Đặt khi muốn ép model, như trên.

Ghi chú: `NAOTA_ENABLE_USER_PLUGINS` cũng là biến nâng cao, nhưng nó là một rào bảo mật nên được đặt ở nhóm 3.

## Khối `media` trong settings.json (chưa có giao diện)

Thư mục `attachments/` và `inbox/` của mỗi brain là **chỗ để tạm**, không phải kho tri thức: ảnh chỉ là nguyên liệu đi qua, đọc xong rút ra `.md` là đủ. Vì vậy Naota tự dọn chúng theo tuổi và theo dung lượng, cứ sáu tiếng quét một lần. Thư mục stage tạm (nơi tệp bạn dán vào khung chat rơi xuống) có hạn riêng, ngắn hơn nhiều.

Luật dọn này **chưa có ô nào trong Cài đặt**. Muốn đổi thì mở `settings.json` trong thư mục state (máy cá nhân: `server/settings.json`; Docker: `/data/state/settings.json`) rồi sửa khối `media`:

```json
"media": {"enabled": true, "max_mb": 300, "max_age_days": 30, "staging_days": 3}
```

Các khoá trong khối:
- `enabled`: `false` là không dọn gì cả. Mặc định `true`.
- `max_age_days`: tệp media cũ hơn số ngày này thì bị xoá. Đặt `0` hay số âm là tắt luật theo tuổi. Mặc định `30`.
- `max_mb`: dung lượng tối đa của vùng media trong mỗi brain, tính bằng MB. Đặt `0` hay số âm là tắt luật theo dung lượng. Mặc định `300`.
- `staging_days`: hạn riêng cho thư mục stage tạm trong thư mục state. Mặc định `3`.

Sửa xong phải khởi động lại Naota. Ảnh đã bị dọn mà hội thoại cũ còn nhắc tới thì hiện thành một ô xám báo ảnh đã hết hạn, không phải biểu tượng vỡ. Muốn giữ ảnh lâu dài thì nối một kho bên ngoài (ví dụ Drive) ở trang **Kết nối dữ liệu**, đừng để Naota ôm.

## Về ANTHROPIC_API_KEY

Naota lấy chính **gói thuê bao** bạn đang trả làm bộ não (Claude Code cho gói Claude, Codex cho gói ChatGPT), nên **không cần** biến `ANTHROPIC_API_KEY` trong `.env`. MCP nào bạn đã cài vào Claude Code thì Naota tự dùng theo. Muốn dùng model qua nhà cung cấp API (OpenRouter, OpenAI API, Anthropic API, Google Gemini API, Groq API) thì nhập khoá trong app ở trang **Chọn Models**, không đặt trong `.env`. Khoá nhập ở đó được mã hoá trước khi lưu vào `settings.json`. Xem [Models & engine](10-models-va-engine.md).

## Hai file .env mẫu

Máy cá nhân, chỉ muốn đổi tên và tốc độ đọc, phần còn lại để nguyên:

```
WORKSPACE_NAME=Trợ lý của Lan
USER_NAME=Lan
TTS_RATE=+0%
```

Deploy công khai trên VPS, có sẵn admin và cho vào từ bên ngoài:

```
NAOTA_HOST=0.0.0.0
NAOTA_ADMIN_USER=admin
NAOTA_ADMIN_PASSWORD=doi-mat-khau-that-manh-o-day
OBSIDIAN_VAULT_PATH=/data/vault
NAOTA_STATE_DIR=/data/state
NAOTA_ALLOWED_HOSTS=naota.tencuaban.com
```

Ở file thứ hai, `NAOTA_HOST=0.0.0.0` (công khai) nên Naota tự bắt đăng nhập. Đã có `NAOTA_ADMIN_PASSWORD` nên bạn đăng nhập ngay bằng tài khoản đó, server không lúc nào thiếu admin.

## Mẹo

1. Luôn giữ `env.example` làm bản gốc để tra. Chỉ sửa `.env`.
2. Đổi biến trong `.env` xong phải khởi động lại Naota thì mới ăn. Bảng Cài đặt trong app thì khác: đổi là ăn ngay.
3. Không chắc một biến làm gì thì cứ để nguyên dấu `#` (chú thích) cho an toàn. Mặc định đã chạy tốt.
4. Với các biến bật tắt (`NAOTA_REQUIRE_LOGIN`, `NAOTA_SECURE_COOKIE`, `NAOTA_ENABLE_USER_PLUGINS`), giá trị bật nhận `1`, `true`, `yes`, `on`; giá trị tắt nhận `0`, `false`, `no`, `off`.
5. File `.env` có mật khẩu và cấu hình nhạy cảm. Đừng đưa nó lên chỗ công khai. Trên máy dùng chung, đặt quyền đọc hạn chế. Tệp `.secret_key` trong thư mục state cũng vậy, mà còn quan trọng hơn: mất nó là mất luôn mọi API key đã lưu.
6. Plugin do bạn cài chạy code Python thật trong tiến trình server. Naota nạp sẵn chúng nhưng chỉ chạy plugin bạn đã bật. Chỉ bật plugin khi biết rõ nó từ đâu tới, và đặt `NAOTA_ENABLE_USER_PLUGINS=false` nếu máy này không nên chạy plugin nào.

## Lỗi hay gặp

**Sửa .env rồi mà không thấy đổi gì.** Bạn chưa khởi động lại Naota. `.env` chỉ được đọc lúc khởi động, nên hãy tắt server rồi mở lại.

**Đổi cổng xong thì không vào được app.** Trình duyệt vẫn đang mở cổng cũ. Ví dụ đổi `NAOTA_PORT=8080` thì phải mở `http://localhost:8080`, không phải `7777` nữa.

**Gõ đúng mật khẩu mà cứ bị đẩy về trang login.** Nhiều khả năng bạn đã bật `NAOTA_SECURE_COOKIE=1` trong khi đang vào bằng HTTP (không phải HTTPS). Cookie Secure chỉ đi qua HTTPS nên trình duyệt không giữ được phiên. Xoá dòng đó hoặc đặt về tắt, rồi khởi động lại.

**Thao tác nào cũng bị 403 "host không được phép".** Bạn vào Naota bằng một tên miền chưa có trong danh sách cho phép, lúc chưa đặt mật khẩu. Thêm tên miền vào `NAOTA_ALLOWED_HOSTS` (hoặc gõ nó ở Cài đặt → Tên miền & SSL), hoặc đơn giản là đặt mật khẩu.

**Đã bật plugin trong app mà nó vẫn không chạy.** Xem `.env` có dòng `NAOTA_ENABLE_USER_PLUGINS=false` không. Có thì bỏ dòng đó (hoặc đặt `true`) rồi khởi động lại. Khi bạn bật một plugin đang bị tắt kiểu này, app cũng ghi rõ lý do.

**Đặt tên workspace trong .env mà app hiện tên khác.** App ưu tiên tên đã lưu trong Cài đặt hơn biến `WORKSPACE_NAME`. Sửa tên trong bảng Cài đặt của app, hoặc xoá tên đã lưu để app dùng lại giá trị trong `.env`.

**Trỏ OBSIDIAN_VAULT_PATH vào vault thật mà Naota không thấy dữ liệu.** Kiểm đường dẫn có đúng không, và Naota có quyền đọc thư mục đó không. Trên Docker thì phải gắn đúng volume vào đường dẫn bạn khai. Sửa xong thì khởi động lại và dựng lại đồ thị (xem [Đồ thị tri thức](03-do-thi-tri-thuc.md)).

**Khôi phục bản sao lưu xong thì mọi API key trống trơn.** Bạn đã chép `settings.json` mà không chép `.secret_key` trong cùng thư mục. Không lấy lại được, phải nhập lại key ở trang Chọn Models và Kênh của tôi.

Còn vướng thì đọc thêm [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md).

## Đọc thêm

- [Bắt đầu & thiết lập lần đầu](01-bat-dau-thiet-lap.md): cài đặt và chạy lần đầu.
- [Bảo mật & tài khoản](14-bao-mat-tai-khoan.md): mật khẩu, 2FA, khoá bí mật.
- [Thương hiệu & tên miền riêng](15-thuong-hieu-ten-mien.md): tên miền và HTTPS.
- [Models & engine](10-models-va-engine.md): chọn bộ não, nhập API key.
- [Plugins](20-plugins.md): plugin và công tắc của nó.
- [Mức dùng: token & chi phí](23-muc-dung-token.md): xem đã tiêu bao nhiêu.
