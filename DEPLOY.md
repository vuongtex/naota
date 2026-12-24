# Đưa NAOTA lên server hoặc VPS

*Bản này bằng **Tiếng Việt** · [English](DEPLOY.en.md)*

NAOTA là trợ lý AI cá nhân đi kèm một Second Brain. Bộ não mặc định là **Claude Code CLI**, đăng nhập bằng gói Claude bạn đang có, không phải mua API key. Có bốn cách chạy, chọn cách hợp với máy của bạn:

| Cách | Hợp với ai |
|---|---|
| 1. Docker Manager của Hostinger | Đang thuê VPS Hostinger, muốn bấm vài nút là xong |
| 2. Docker trên VPS bất kỳ | Có VPS ở đâu cũng được, quen gõ vài lệnh |
| 3. Cài thẳng lên Linux hoặc macOS | Không muốn dùng Docker |
| 4. Windows | Chạy trên máy tính cá nhân |

> ⚠️ **Đọc trước về an toàn.** Naota cho Claude quyền làm mọi việc trên máy. Vì vậy khi Naota chạy ở chỗ người khác truy cập được (Docker, VPS, Hostinger), nó **bắt buộc đăng nhập**: lần đầu mở app bạn sẽ gặp ngay màn **tạo tài khoản admin hoặc đăng nhập**, chưa có mật khẩu thì không ai điều khiển được máy. Chỉ khi chạy trong mạng nội bộ và thật sự muốn bỏ bước này mới đặt `NAOTA_REQUIRE_LOGIN=0`.

## Cách 1: Docker Manager của Hostinger ⚡

> 🛒 **Chưa có VPS?** [Thuê VPS Hostinger tại đây](https://www.hostinger.com?REFERRALCODE=VUONGTEX). Gói VPS này có sẵn Docker Manager, nên cài Naota gần như chỉ là bấm nút. Thuê xong quay lại đây làm tiếp.

Trong VPS Hostinger, mở **Docker Manager**, chọn **Compose**, chọn **URL**, dán đường dẫn này rồi bấm **Deploy**:

`https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml`

Hostinger tự tải image và chạy. Mở `http://<ip-vps>:7777` (IP nằm trong hPanel, mục VPS) là gặp màn **tạo tài khoản admin**.

> 🌐 **Muốn một link HTTPS riêng** (bỏ được đuôi `:7777`, dùng được mic và giọng nói) mà không mua tên miền? Dán `docker-compose.hostinger.yml` thay cho file trên và đặt `DOMAIN_NAME=naota.<hostname-vps>.hstgr.cloud`. Chi tiết ở mục [Tên miền và HTTPS trên Hostinger](#tên-miền-và-https-trên-hostinger) bên dưới. File `docker-compose.yml` ở trên chỉ vào được bằng IP:7777.

**Ba việc làm một lần là xong:**

1. **Để image trên GHCR ở chế độ Public.** Trên GitHub, mở repo `naota`, vào **Packages**, chọn `naota`, vào *Package settings* và đặt Visibility là **Public**. Hostinger nhờ đó tải image mà không cần đăng nhập registry. Mỗi lần có mã mới lên `main`, CI tự dựng lại image (xem mục Cập nhật).
2. **Tạo tài khoản admin.** Claude chạy với toàn quyền, nên đừng để ai cũng tạo được tài khoản:
   - **Nên làm:** compose Hostinger có sẵn hai ô `NAOTA_ADMIN_USER` và `NAOTA_ADMIN_PASSWORD`. Điền vào thì tài khoản có ngay lúc khởi động, mở app là **đăng nhập luôn**.
   - **Hoặc:** để trống hai ô, rồi mở app **ngay sau khi Deploy** để tự đặt tên đăng nhập và mật khẩu (từ 8 ký tự). Lưu ý: khi máy chưa có admin, **ai mở link trước người đó tạo được admin**, đừng để máy công khai lâu trong trạng thái này.
   - Vào được rồi thì bật **2FA** ở trang **Tài khoản** cho chắc.
3. **Đăng nhập Claude (bộ não).** Mở **App terminal**, chạy `claude auth login --claudeai`, mở link và dán mã. Token nằm trong volume nên cập nhật không làm mất.

## Cách 2: Docker trên VPS bất kỳ

> 🛒 **Cần VPS?** [VPS Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) cũng chạy được cách này.

Cách này chỉ tải image, không cần mã nguồn. Máy phải có Docker; chưa có thì cài bằng `curl -fsSL https://get.docker.com | sh`. Rồi chạy:

```bash
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml
docker compose run --rm naota claude auth login --claudeai   # đăng nhập Claude một lần: mở link, dán mã
docker compose up -d                                          # tải image từ GHCR và chạy
```

Mở `http://<ip-vps>:7777` (hoặc đi qua tunnel, xem bên dưới) là gặp màn tạo tài khoản admin.

Muốn dựng image từ mã nguồn thay vì tải về: lấy `docker-compose.build.yml` bằng `curl -O .../docker-compose.build.yml`, rồi chạy `docker compose -f docker-compose.build.yml up -d --build`.

Lệnh hay dùng:

- Xem Naota đang làm gì: `docker compose logs -f`
- Khởi động lại: `docker compose restart`
- Tắt: `docker compose down`
- Cập nhật: `docker compose build --pull && docker compose up -d`

Ghi chú, vault và cài đặt nằm trong Docker volume (`naota-data`, `claude-auth`), nên khởi động lại hay cập nhật **không mất gì**.

## Cách 3: Cài thẳng lên Linux hoặc macOS (không Docker)

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

Script lo hết: cài Python, Node, Claude CLI, tạo venv, cài thư viện, đăng ký dịch vụ tự chạy khi bật máy (systemd), rồi in địa chỉ để mở. Nó báo Claude chưa đăng nhập thì chạy `claude auth login --claudeai` một lần.

Xem log: `journalctl -u naota -f`. Khởi động lại: `sudo systemctl restart naota`.

## Cách 4: Windows (máy cá nhân)

Bấm đúp `setup.bat` (có cửa sổ) hoặc `start-naota.vbs` (chạy ngầm). Dừng bằng `stop-naota.bat`. Dùng ở http://localhost:7777.

## 🔒 HTTPS

> ⚠️ **Mic và giọng nói chỉ chạy trên HTTPS.** Trình duyệt chỉ mở micro, camera cho trang `https://` (hoặc localhost). Vào bằng `http://<ip>:7777` thì mic bị chặn, bật tay cũng không được. Không nơi nào cấp chứng chỉ HTTPS cho một địa chỉ IP trần, nên muốn dùng mic thì cần tên miền hoặc tunnel như dưới đây.

**Nhanh nhất, không cần tên miền: Cloudflare Tunnel.** Chạy `docker compose --profile tunnel up -d`, lấy link bằng `docker compose logs tunnel | grep trycloudflare`, mở link `https://...trycloudflare.com` là mic và giọng nói dùng được. Link này đổi mỗi lần khởi động lại; muốn link cố định thì xem mục [Cloudflare Tunnel](#vào-naota-từ-xa-bằng-cloudflare-tunnel).

### Tên miền và HTTPS trên Hostinger

Hostinger cho sẵn **wildcard DNS** `*.<hostname-vps>.hstgr.cloud` và **Traefik** tự cấp SSL, nên bạn có link HTTPS riêng mà không mua tên miền. Một điều đã kiểm thật: compose dán bằng tay **không** được Hostinger đưa biến `TRAEFIK_HOST` (biến này chỉ có cho app cài từ Catalog), vì vậy **bạn phải tự đặt `DOMAIN_NAME`**.

1. Xem **hostname của VPS** trong hPanel, mục VPS (ví dụ `srv1234567.hstgr.cloud`).
2. Trong Docker Manager, chọn Compose, chọn URL, dán `https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml`
3. Ô **Environment** giờ chỉ còn 3 trường có ý nghĩa:
   - `DOMAIN_NAME`: `naota.<hostname-vps>.hstgr.cloud` (ví dụ `naota.srv1234567.hstgr.cloud`), hoặc tên miền riêng đã có bản ghi A trỏ về IP của VPS.
   - `NAOTA_ADMIN_USER`: tên đăng nhập; để trống là `admin`.
   - `NAOTA_ADMIN_PASSWORD`: mật khẩu mạnh của bạn. Để trống thì phải tự tạo tài khoản ở màn chạy lần đầu ngay sau khi Deploy (ai mở link trước người đó tạo được admin).
   - Thêm một trường tuỳ chọn, `NAOTA_AUTO_UPDATE`: đặt `true` để Naota TỰ cập nhật mỗi ngày. Để trống thì cập nhật bằng nút **Cập nhật luôn** trong app; stack Hostinger có sẵn Watchtower nên nút này có từ lần cài đầu.

   Các trường kỹ thuật cũ (`NAOTA_HOST`, `NAOTA_PORT`, đường dẫn state và brain, `CLAUDE_CWD`) đã rời khỏi form. Image vẫn tự dùng giá trị mặc định đúng cho chúng.
4. Bấm **Deploy**, đợi 1 đến 3 phút cho Traefik cấp SSL, rồi mở `https://<DOMAIN_NAME>`.

**VPS không có Traefik** (Ubuntu 26 cài trắng hoặc hệ điều hành trắng khác): vẫn dán ĐÚNG link ở bước 2, không đổi gì. Compose này có thêm container `naota-gateway` chạy Caddy. Thấy cổng 80 và 443 còn trống thì nó tự xin và tự gia hạn chứng chỉ Let's Encrypt cho `DOMAIN_NAME`; máy đã có Traefik của Hostinger thì nó nằm yên để Traefik làm. Hai điều cần có: máy đã cài Docker (Docker Manager cài sẵn, hoặc chạy `curl -fsSL https://get.docker.com | sh`), và tường lửa mở cổng 80, 443. Trước khi Deploy, kiểm tên miền đã trỏ đúng chưa: `ping naota.<hostname-vps>.hstgr.cloud` phải ra IP của VPS (tên miền riêng thì tạo bản ghi A về IP VPS). Gateway đang làm gì thì xem log của `naota-gateway`.

**Để trống `DOMAIN_NAME` trên VPS không có Traefik** cũng được: gateway đọc tên VPS (`srvXXXX.hstgr.cloud`) và tự cấp HTTPS cho cả `naota.srvXXXX.hstgr.cloud` lẫn `srvXXXX.hstgr.cloud`; tên nào đang trỏ về máy thì tên đó có chứng chỉ. Xem link đã chạy hay còn chờ chứng chỉ ở **Cài đặt → Chung → Tên miền & SSL**. Nút **Open** của Hostinger mở `http://<ip>:7777`, và trang tự chuyển sang link HTTPS ngay khi link đó chạy và đúng là Naota này; muốn ở lại link IP thì thêm `?stay=1`. App cài từ Catalog (ví dụ `omniroute-xxxx.srv....hstgr.cloud`) được Hostinger báo tên VPS lúc cài, còn "Compose from URL" thì không, nên nút Open không tự ghi được link đó. Trên mẫu Ubuntu 24 có Traefik thì vẫn phải đặt `DOMAIN_NAME` một lần: mở Naota bằng IP, vào **Cài đặt → Chung → Tên miền & SSL**, ở đó có sẵn dòng để sao chép.

**Chưa có `DOMAIN_NAME` vẫn Deploy được.** Naota chạy tạm ở `:7777`, chưa có HTTPS, và nút **Open** mở `http://<ip-vps>:7777` (bản cũ ghi `localhost` trong nhãn Traefik nên Open từng ra `localhost`). Không biết hostname của VPS? Mở Naota bằng IP, vào **Cài đặt → Chung → Tên miền & SSL**: Naota tự dò và hiện sẵn dòng `DOMAIN_NAME=naota.srvXXXX.hstgr.cloud` kèm nút sao chép. Panel không có ô Environment? Bấm **Manage**, sửa file .yaml, đổi hai dòng nhãn thành `- traefik.enable=true` và `- traefik.http.routers.naota.rule=Host(\`naota.srv1234567.hstgr.cloud\`)`.

Ba điều hay làm sai trên Hostinger:

- Nhãn Traefik gắn thẳng vào service. **Không khai `networks:` hay `external: traefik-proxy`**: chính chỗ đó từng làm Deploy báo "network not found".
- **Không ghép thêm `docker-compose.https.yml`**: file đó mở cổng 80 và 443, đụng Traefik của Hostinger. Compose Hostinger đã có gateway Caddy tự bật khi máy không có Traefik.
- **Cập nhật không phải việc của Traefik.** Traefik (hay Caddy) chỉ lo HTTPS. Container `naota-watchtower` đi kèm mới là thứ cập nhật, nên nút **Cập nhật luôn** chạy như nhau trên Ubuntu 24 và 26.

Thấy rối? Dùng **Cloudflare Tunnel** (mục dưới): có link HTTPS mà không đụng tới proxy của Hostinger.

### VPS có tên miền riêng: Caddy tự lấy chứng chỉ, tên miền khai trong app

Không phải truyền tên miền lúc chạy lệnh. Bật Caddy một lần, phần còn lại làm trong giao diện:

1. Bật Caddy (On-Demand TLS): `docker compose -f docker-compose.yml -f docker-compose.https.yml up -d`. Cần Docker Compose từ v2.23.1, xem bằng `docker compose version`.
2. Mở `http://<ip-vps>:7777`, vào **Cài đặt → Chung → Tên miền & SSL**, gõ `naota.tencuaban.com` rồi bấm **Lưu rồi kiểm**.
3. Trang hướng dẫn hiện đúng bản ghi DNS cần tạo (A: `naota.tencuaban.com → <ip-vps>`) kèm nút sao chép. Tạo xong thì chờ DNS lan.
4. Mở `https://naota.tencuaban.com`. Lần mở đầu, Caddy **tự xin rồi tự gia hạn** chứng chỉ, cookie Secure cũng tự bật.

> Vì sao an toàn: trước khi xin chứng chỉ, Caddy hỏi Naota qua `/tls-check`, nên nó **chỉ** xin cho tên miền bạn đã gõ trong app. Người lạ trỏ DNS bừa về IP của bạn cũng không bắt được máy xin chứng chỉ linh tinh, và hạn mức của Let's Encrypt không bị tiêu oan. Đổi hay xoá tên miền thì sửa trong ⚙ Cài đặt, không phải chạy lại compose.

File này chỉ dành cho máy chạy **một** bản Naota. Nhiều bản thì xem mục ngay dưới.

## 🏢 Chạy nhiều bản Naota trên một VPS

Một VPS chạy được bao nhiêu bản Naota cũng được, mỗi bản một tên miền phụ và một kho dữ liệu riêng. Bản này không thấy brain hay tài khoản của bản kia.

**Ba giá trị phải khác nhau giữa các bản**, trùng cái nào hỏng đúng chỗ đó:

- `NAOTA_NAME`: tên container tính cho cả máy chứ không theo thư mục. Trùng thì Docker báo `name is already in use` và bản sau không lên.
- `NAOTA_HOST_PORT`: mỗi cổng của máy chủ chỉ một container giữ. Trùng thì báo `port is already allocated`.
- `DOMAIN_NAME`: mỗi link dẫn về đúng một bản. Trùng thì hai bản giành nhau một link.

Để trống cả ba là ra `naota` với cổng `7777`, **y như cách cài cũ**. Đang chạy một bản thì không phải sửa gì.

### Trên Docker Manager của Hostinger

Deploy `docker-compose.hostinger.yml` **thêm một lần** để có stack mới, rồi điền Environment riêng cho từng stack:

- Stack 1: `DOMAIN_NAME=shop.srv1234567.hstgr.cloud` (để trống `NAOTA_NAME` và `NAOTA_HOST_PORT`).
- Stack 2: `DOMAIN_NAME=canhan.srv1234567.hstgr.cloud`, `NAOTA_NAME=naota-canhan`, `NAOTA_HOST_PORT=7778`.

Wildcard DNS `*.hstgr.cloud` có sẵn nên tên miền phụ nào cũng trỏ được ngay, Traefik tự cấp SSL.

### Trên VPS tự quản: một proxy chung cho cả máy

Mỗi máy chỉ có **một cổng 443**, nên Caddy phải đứng NGOÀI mọi bản. Dựng proxy `docker-compose.proxy.yml` **một lần cho cả máy**:

```bash
docker network create naota-web
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.proxy.yml
docker compose -f docker-compose.proxy.yml -p naota-proxy up -d
```

Rồi mỗi bản ở **một thư mục riêng**, chạy kèm `docker-compose.multi.yml`:

```bash
mkdir -p ~/naota-shop && cd ~/naota-shop
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.multi.yml
cat > .env <<'EOF'
NAOTA_NAME=naota-shop
NAOTA_HOST_PORT=7777
NAOTA_BIND=127.0.0.1
DOMAIN_NAME=shop.tencuaban.com
NAOTA_ADMIN_USER=admin
NAOTA_ADMIN_PASSWORD=matkhau-manh-cua-ban
EOF
chmod 600 .env

CF="-f docker-compose.yml -f docker-compose.multi.yml"
docker compose $CF run --rm naota claude auth login --claudeai   # mỗi bản đăng nhập Claude riêng
docker compose $CF up -d
```

Bản thứ hai làm y vậy trong `~/naota-canhan`, chỉ đổi `.env` thành `naota-canhan`, `7778` và `canhan.tencuaban.com`. Tạo bản ghi A cho từng tên miền phụ về IP của VPS là xong: proxy **tự thấy bản mới qua nhãn Docker**, không phải sửa hay khởi động lại proxy.

> Mỗi bản có tài khoản admin riêng, nên đặt `NAOTA_ADMIN_*` trong **từng** file `.env`, mỗi bản một mật khẩu. Để trống thì bản đó mở ra màn tạo tài khoản, ai vào link trước người đó tạo được admin, nên tạo ngay sau khi chạy.

> `NAOTA_BIND=127.0.0.1` cho cổng chỉ nghe trong máy, vì HTTPS đã có proxy lo. Lúc DNS chưa lan, bạn vẫn vào gỡ rối được bằng `ssh -L 7777:localhost:7777 user@<ip-vps>`.

**Cập nhật** vẫn là `./update.sh` trong từng thư mục; script đọc `.env` của thư mục đang đứng nên chỉ đụng đúng bản đó. Nếu bản đầu đang chạy với `docker-compose.https.yml` (Caddy nằm ngay trong project của nó), hãy chuyển nó sang `docker-compose.multi.yml` trước khi dựng bản thứ hai, kẻo hai Caddy tranh nhau cổng 443.

### Cài thẳng lên máy (không Docker)

Tải mã nguồn vào một thư mục khác, rồi đặt hai biến khi cài: `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`

Dịch vụ systemd sẽ tên `naota-shop.service` (log: `journalctl -u naota-shop -f`) và không đè lên `naota.service` của bản trước. HTTPS thì dùng nginx hay Caddy đang có trên máy.

### Riêng và chung

**Riêng từng bản:** brain, ghi chú, cài đặt, tài khoản admin, kết nối MCP, việc nền, và **token đăng nhập Claude, ChatGPT** (bản nào cũng phải chạy `claude auth login` một lần).

**Chung:** không có gì. Muốn hai bản dùng chung một lần đăng nhập Claude thì trỏ cả hai vào cùng volume `claude-auth`. Làm được nhưng tự chịu: hai bản sẽ tiêu chung một hạn mức.

## 🌐 Vào Naota từ xa bằng Cloudflare Tunnel

Dùng được trên Hostinger hay VPS nào cũng vậy. Bạn mở được giao diện Naota từ máy khác mà KHÔNG phải mở cổng, cũng không cần tên miền.

1. **Đặt mật khẩu TRƯỚC, bắt buộc.** Mở Naota (qua SSH tunnel), vào Dashboard, trang **Tài khoản**, đặt mật khẩu admin. Naota cho Claude toàn quyền trên máy, TUYỆT ĐỐI đừng đưa nó ra Internet khi chưa có mật khẩu. Server cũng in cảnh báo nếu đang chạy công khai mà chưa có mật khẩu.
2. Bật tunnel: `docker compose --profile tunnel up -d`
3. Lấy link: `docker compose logs tunnel | grep trycloudflare`. Mở `https://<ngẫu-nhiên>.trycloudflare.com` trên trình duyệt bất kỳ, đăng nhập bằng mật khẩu, thế là điều khiển Naota từ xa được.

**Link cố định** (tên miền riêng, kiểu `*.hstgr.cloud`): tạo một *named tunnel* trong Cloudflare Zero Trust (miễn phí) và lấy token. Ghi `TUNNEL_TOKEN=...` vào `.env`, rồi đổi dòng `command` của service `tunnel` sang bản `run --token` (có sẵn dưới dạng chú thích trong `docker-compose.yml`), trỏ tới `http://naota:7777`. Quick tunnel đổi link sau mỗi lần khởi động lại, named tunnel thì giữ nguyên.

## Biến môi trường (`.env`)

Bỏ trống biến nào là dùng giá trị mặc định, nên máy mới cài xong chạy được ngay. Bảng đầy đủ ở `docs/16-cau-hinh-env.md`; đây là mấy biến hay hỏi:

- `NAOTA_HOST`: địa chỉ Naota nghe. `127.0.0.1` thì chỉ máy này vào được, `0.0.0.0` thì mọi nơi vào được (Docker tự đặt giá trị này). Mặc định `127.0.0.1`.
- `NAOTA_PORT`: cổng, mặc định `7777`.
- `NAOTA_STATE_DIR`: chỗ ghi trạng thái (cài đặt, phiên, cấu hình loop). Mặc định `server/` (Docker: `/data/state`).
- `OBSIDIAN_VAULT_PATH`: vault Second Brain chính. Mặc định `vault/` trong repo (Docker: `/data/vault`).
- `BRAIN_PATH`: thư mục brain. Mặc định `brain/` trong repo (Docker: `/data/brain`).
- `CLAUDE_CWD`: thư mục dự phòng của Claude CLI (chat thì chạy trong thư mục brain). Mặc định là gốc repo.

## 🔄 Cập nhật khi có mã mới

**Cách nhanh nhất là bấm trong app.** Bấm nút **Cập nhật** ở đáy thanh bên trái để mở trang **Nhật ký cập nhật**. Khung **NAOTA** ghi bản đang chạy và tự dò bản mới trên GitHub. Có bản mới thì bấm **Cập nhật luôn**: app tự tải về và khởi động lại trong khoảng 20 đến 40 giây, không cần mở terminal.

Mấy trường hợp riêng:

- **Docker, VPS:** nút chạy được nhờ service **watchtower**, có **sẵn** trong cả `docker-compose.yml` và `docker-compose.hostinger.yml`, nên cài mới là có nút. Máy chưa thấy nút là đang dùng file compose cũ: hồi đó Watchtower nằm trong `profiles: ["update"]`, và `docker compose up -d` không bật nó. Lấy file mới rồi dựng lại:

  ```bash
  curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml
  docker compose up -d --pull always
  ```

  Chưa muốn đổi file thì bật riêng Watchtower: `docker compose --profile update up -d`. Chỉ Watchtower được cầm quyền Docker (socket), app Naota thì KHÔNG, nên vẫn an toàn. Không có Watchtower cũng không sao: khung chỉ *báo có bản mới* và chỉ cách cập nhật tay.
- **Có nút mà bấm không ăn, container `naota-watchtower` cứ Restarting:** stack dựng bằng compose cũ, dùng image `containrrr/watchtower` (đã ngừng phát triển), log báo `client version 1.25 is too old` vì Docker mới không nhận nó nữa. Dựng lại MỘT LẦN bằng compose mới (Hostinger: vào Docker Manager, dán lại URL compose rồi Deploy; VPS: chạy hai lệnh ở trên). Compose mới dùng bản fork `ghcr.io/nicholas-fedor/watchtower:1`, bản này tự thoả thuận phiên bản với Docker.
- **Bấm cập nhật mà vẫn ở bản cũ, và dòng `image:` trong file compose là một tên lạ** (ví dụ `naota-cwi:pc-1.0.0`, không bắt đầu bằng `ghcr.io/...`): đó là image tự đóng gói, hay gặp khi nhờ AI chuyển Naota từ máy tính lên VPS bằng `docker save` rồi `docker load`. Image đó không nằm trên kho nào, tải lại hay Redeploy cũng chỉ ra bản cũ (trang Nhật ký cập nhật có nói rõ). Đổi sang image chính thức MỘT LẦN; dữ liệu vẫn còn vì nằm trong các thư mục được gắn vào:

  ```bash
  cd /opt/naota                      # thư mục có file compose
  cp compose.yml compose.yml.bak     # file có thể tên docker-compose.yml
  docker compose config | grep -A1 "target:"   # đường dẫn trong container phải là /data, /brains,
                                                # /home/naota/.claude, /home/naota/.codex
  sed -i 's#^\(\s*image:\s*\).*#\1ghcr.io/vuongtex/naota:latest#' compose.yml
  docker compose up -d --pull always
  ```

  Lệnh `sed` đổi MỌI dòng `image:` trong file, chỉ dùng khi file có đúng một service; nhiều service thì mở file sửa tay đúng dòng của Naota. Muốn có nút cập nhật trong app thì thêm service `watchtower` như trong [`docker-compose.yml`](docker-compose.yml). Đổi xong mà báo lỗi quyền ghi: các thư mục gắn vào phải thuộc user 10001 của container, chạy `sudo chown -R 10001:10001 brains data claude-auth codex-auth`.
- **Muốn TỰ cập nhật, khỏi bấm:** đặt `NAOTA_AUTO_UPDATE=true` trong `.env` (Hostinger: ô Environment) rồi dựng lại. Mặc định tắt, vì tự cập nhật nghĩa là app tự khởi động lại bất kỳ lúc nào có bản mới, cắt ngang việc nền đang chạy. Đổi chu kỳ bằng `NAOTA_AUTO_UPDATE_INTERVAL` (đơn vị giây).
- **Cài thẳng lên máy hoặc Windows:** nút chạy `update.sh` (git pull rồi khởi động lại) thay bạn.

Repo và image GHCR đều **Public**, nên `git clone`, `pull` và `docker pull` không cần đăng nhập.

**Cập nhật bằng lệnh.** Trên VPS chạy `cd naota && ./update.sh`. Script tự `git pull` rồi:

- **Docker:** chạy `docker compose build && docker compose up -d`. Dữ liệu trong volume KHÔNG mất.
- **Cài thẳng (systemd):** chạy `pip install -r requirements.txt` rồi `systemctl restart naota`.

Ép một kiểu thì dùng `./update.sh docker` hoặc `./update.sh native`. Làm tay cũng ra như vậy:

- Docker: `git pull && docker compose build && docker compose up -d`
- Cài thẳng: `git pull && ./.venv/bin/pip install -r requirements.txt && sudo systemctl restart naota`

Đẩy mã từ máy Windows của bạn lên GitHub: `git add -A && git commit -m "..." && git push`.

## Bước bắt buộc duy nhất: đăng nhập Claude

Bộ não của Naota là Claude Code CLI. Bản Docker không chứa sẵn Claude Code (đây là phần mềm của Anthropic, không được phát tán lại): lần khởi động đầu, container tự cài nó từ gói npm chính thức của Anthropic vào volume `/data`, mất chừng một tới vài phút, thẻ Claude Code trên trang Chọn Models báo đang cài. Token đăng nhập nằm trong `~/.claude` (Docker: volume `claude-auth`). Đăng nhập một lần là dùng qua mọi lần khởi động lại và cập nhật. Đã đăng nhập ở máy khác thì có thể chép thư mục `~/.claude` sang.

## Tuỳ chọn: chat bằng ChatGPT (gói Plus)

Nhà cung cấp **OpenAI OAuth (ChatGPT)** chat qua **Codex CLI**, có sẵn trong image. Đăng nhập một lần: mở **App terminal**, chạy `codex login`, mở link và đăng nhập ChatGPT. Token giữ ở `~/.codex` (Docker: volume `codex-auth`) nên cập nhật không mất; kiểm bằng `codex --version`. Rồi vào **Chọn Models**, bấm dấu ba chấm ở thẻ ChatGPT, chọn **Cho làm MAIN** là chat được. Đường ChatGPT qua Codex còn đang thử nghiệm; muốn ổn định hơn hoặc nhiều model hơn thì dùng **OpenRouter** (một key cho mọi model) hoặc Claude.
