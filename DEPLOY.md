# Đưa NAOTA lên server hoặc VPS

***Tiếng Việt** · [English](DEPLOY.en.md)*

NAOTA là trợ lý AI cá nhân kèm một Second Brain. Phần "bộ não" là **Claude Code CLI**: chỉ cần đăng nhập một lần, không phải mua API key. Bạn chọn một trong ba cách chạy dưới đây.

> ⚠️ **Về an toàn:** Naota cho Claude toàn quyền trên máy. Vì thế khi chạy công khai (Docker, VPS, Hostinger), Naota **tự bắt buộc đăng nhập**. Mở app ra là thấy ngay màn **tạo tài khoản admin hoặc đăng nhập**, nên chưa đặt mật khẩu thì không ai điều khiển được. Chạy trong mạng nội bộ mà muốn bỏ bước này thì đặt `NAOTA_REQUIRE_LOGIN=0`.

---

## Cách 1: Docker Manager của Hostinger (một cú bấm, nhanh nhất) ⚡

> 🛒 **Chưa có VPS?** [Thuê VPS Hostinger ở đây](https://www.hostinger.com?REFERRALCODE=VUONGTEX). VPS này có sẵn Docker Manager nên cài Naota chỉ cần một cú bấm. Thuê xong thì quay lại làm theo các bước bên dưới.

Trên VPS Hostinger, mở **Docker Manager**, chọn **Compose**, chọn **URL**, dán link sau rồi bấm **Deploy**: `https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml`

Hostinger tự kéo image về và chạy. Mở app ở `http://<ip-vps>:7777` (IP xem trong hPanel, mục VPS), bạn sẽ thấy màn **tạo tài khoản admin**.

> 🌐 **Muốn có link riêng chạy HTTPS (không còn `:7777`, mic và giọng nói dùng được) mà không phải mua tên miền?** Dùng `docker-compose.hostinger.yml` và đặt `DOMAIN_NAME=naota.<hostname-vps>.hstgr.cloud`. Cách làm nằm ở mục **"Tên miền + HTTPS trên Hostinger"** trong phần HTTPS bên dưới. File compose gốc ở trên chỉ vào được bằng IP:7777.

**Ba việc chỉ làm một lần:**
1. **Để image GHCR ở chế độ Public:** trên GitHub, vào repo `naota`, mở **Packages**, chọn `naota`, vào *Package settings*, đặt Visibility là **Public**. Nhờ vậy Hostinger kéo image mà không phải đăng nhập registry. Mỗi lần có code mới đẩy lên `main`, CI tự dựng lại image (xem mục Cập nhật).
2. **Tạo tài khoản admin cho an toàn** (Claude chạy toàn quyền, nên đừng để ai cũng tạo được):
   - **Cách A (nên dùng):** trong compose Hostinger có sẵn hai ô `NAOTA_ADMIN_USER` và `NAOTA_ADMIN_PASSWORD`. Điền vào thì admin được tạo ngay lúc khởi động, mở app là **đăng nhập được luôn**.
   - **Cách B:** để trống hai ô đó, rồi mở app **ngay khi deploy xong** để tự đặt tên đăng nhập và mật khẩu (ít nhất 8 ký tự). Cần biết: lúc chưa có admin, **người nào mở link trước thì người đó tạo được admin**, nên đừng để server công khai mà chưa có admin lâu.
   - Vào được rồi thì **bật 2FA** ở trang **Tài khoản** để giữ tài khoản chắc hơn.
3. **Đăng nhập Claude (bộ não) một lần:** mở **App terminal**, chạy `claude auth login --claudeai`, mở link rồi dán mã. Token được giữ trong volume nên cập nhật cũng không mất.

---

## Cách 2: Docker trên VPS nào cũng được (kéo image về, không cần tải mã nguồn)

> 🛒 **Cần thuê VPS?** [VPS Hostinger](https://www.hostinger.com?REFERRALCODE=VUONGTEX) cũng chạy được cách này.

Máy cần có Docker. Chưa có thì cài bằng `curl -fsSL https://get.docker.com | sh`. Sau đó:

```bash
mkdir naota && cd naota
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml
docker compose run --rm naota claude auth login --claudeai   # đăng nhập Claude một lần (mở link, dán mã)
docker compose up -d                                          # kéo image GHCR về và chạy
```

Mở `http://<ip-vps>:7777` (hoặc đi qua tunnel ở dưới), bạn sẽ thấy màn tạo tài khoản admin. Muốn tự dựng từ mã nguồn thay vì kéo image: tải `docker-compose.build.yml` bằng `curl -O .../docker-compose.build.yml`, rồi chạy `docker compose -f docker-compose.build.yml up -d --build`.

Các lệnh dùng hằng ngày:
- Xem Naota đang làm gì: `docker compose logs -f`
- Khởi động lại: `docker compose restart`
- Tắt: `docker compose down`
- Cập nhật: `docker compose build --pull && docker compose up -d`

Ghi chú, vault và cài đặt đều nằm trong Docker volume (`naota-data`, `claude-auth`), nên khởi động lại hay cập nhật cũng **không mất gì**.

### 🔒 HTTPS tự động

> ⚠️ **Mic và giọng nói BẮT BUỘC chạy trên HTTPS.** Trình duyệt chỉ cho dùng micro, camera ở trang `https://` (hoặc localhost). Mở bằng `http://<ip>:7777` thì mic luôn bị chặn, có bật tay cũng không được. **Không ai cấp chứng chỉ HTTPS cho một địa chỉ IP trần**, nên muốn mic chạy thì phải dùng một trong các cách dưới (tên miền hoặc tunnel).
>
> **Nhanh nhất, không cần tên miền: Cloudflare Tunnel.** Chạy `docker compose --profile tunnel up -d`, rồi lấy link bằng `docker compose logs tunnel | grep trycloudflare`. Mở link `https://...trycloudflare.com` là mic và giọng nói chạy. Link này đổi sau mỗi lần khởi động lại; muốn link cố định thì dùng *named tunnel* với `TUNNEL_TOKEN` (xem mục Cloudflare Tunnel bên dưới).

#### 🌐 Tên miền + HTTPS trên Hostinger (không phải mua tên miền)

Hostinger có sẵn **wildcard DNS** `*.<hostname-vps>.hstgr.cloud` và **Traefik** tự cấp SSL. Vì vậy bạn có được link riêng chạy HTTPS mà không cần mua tên miền. **Điều đã kiểm thật:** với compose dán tay, Hostinger **KHÔNG** tự đưa biến `TRAEFIK_HOST` (biến đó chỉ có cho app cài từ Catalog), nên **bạn phải tự đặt biến `DOMAIN_NAME`**:

1. Xem **hostname của VPS** trong hPanel, mục VPS (ví dụ `srv1234567.hstgr.cloud`).
2. Vào Docker Manager, chọn Compose, chọn URL, dán: `https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.hostinger.yml`
3. Ô **Environment** của mẫu mới chỉ còn 3 trường có ý nghĩa:
   - `DOMAIN_NAME`: ghi `naota.<hostname-vps>.hstgr.cloud` (ví dụ `naota.srv1234567.hstgr.cloud`), hoặc một tên miền riêng đã trỏ bản ghi A về IP của VPS.
   - `NAOTA_ADMIN_USER`: tên đăng nhập, để trống thì là `admin`.
   - `NAOTA_ADMIN_PASSWORD`: mật khẩu mạnh do bạn tự đặt. Để trống thì phải tự tạo tài khoản ở màn chạy lần đầu, ngay sau khi deploy (người mở link trước sẽ tạo được admin).
   - Thêm một trường không bắt buộc, `NAOTA_AUTO_UPDATE`: đặt `true` thì Naota TỰ cập nhật mỗi ngày. Để trống thì bạn vẫn cập nhật bằng nút **⬆ Cập nhật ngay** trong app. Stack Hostinger đã có sẵn Watchtower nên nút này có ngay từ lần cài đầu.

   Những trường kỹ thuật cũ như `NAOTA_HOST`, `NAOTA_PORT`, đường dẫn state và brain, `CLAUDE_CWD` đã được bỏ khỏi form. Docker image vẫn tự dùng đúng giá trị mặc định cho chúng.
4. Bấm **Deploy**, chờ 1 tới 3 phút cho Traefik cấp SSL, rồi mở `https://<DOMAIN_NAME>`.

> **Bấm Open là có link của VPS:** VPS không có Traefik (Ubuntu 26 cài trắng) thì để trống `DOMAIN_NAME` cũng được. Gateway đọc tên VPS (`srvXXXX.hstgr.cloud`) rồi tự cấp HTTPS cho cả `naota.srvXXXX.hstgr.cloud` và chính `srvXXXX.hstgr.cloud`; tên nào đang trỏ về máy thì tên đó có chứng chỉ. Vào **Cài đặt → Tên miền** để xem link đã chạy chưa hay còn chờ chứng chỉ. Bấm **Open** sẽ ra `http://<ip>:7777`, và trang tự chuyển sang link HTTPS đó ngay khi link chạy và đúng là Naota này. Muốn ở lại link IP thì thêm `?stay=1`. App cài từ Catalog của Hostinger (ví dụ `omniroute-xxxx.srv....hstgr.cloud`) được Hostinger báo tên VPS ngay lúc cài; cài bằng "Compose from URL" thì không được báo, nên nút Open không tự ghi được link đó. Trên mẫu Ubuntu 24 có Traefik thì vẫn phải đặt `DOMAIN_NAME` một lần: mở Naota bằng IP, vào **Cài đặt → Tên miền**, ở đó có sẵn dòng để sao chép.
>
> **VPS Hostinger chạy Ubuntu 26 (hoặc hệ điều hành trắng, không có Traefik):** cứ dán ĐÚNG link ở trên, không phải đổi gì. Compose có thêm container `naota-gateway` (Caddy). Khi thấy cổng 80 và 443 còn trống, nó tự xin và tự gia hạn chứng chỉ SSL Let's Encrypt cho `DOMAIN_NAME`; máy có Traefik của Hostinger thì nó đứng yên, để Traefik làm. Cần đủ hai điều: máy đã có Docker (Docker Manager cài sẵn, hoặc chạy `curl -fsSL https://get.docker.com | sh`), và tường lửa đã mở cổng 80 và 443. Trước khi Deploy, kiểm tên miền đã trỏ về VPS chưa: `ping naota.<hostname-vps>.hstgr.cloud` phải ra đúng IP của VPS (tên miền riêng thì tạo bản ghi A về IP VPS). Muốn biết gateway đang làm gì thì xem log của `naota-gateway`.
>
> **Cập nhật không phải việc của Traefik.** Traefik (hay Caddy) chỉ lo HTTPS cho tên miền. Việc cập nhật do container `naota-watchtower` đi kèm đảm nhận, nên nút **⬆ Cập nhật ngay** trong app chạy giống nhau trên cả Ubuntu 24 và 26.

> Không có `DOMAIN_NAME` thì vẫn deploy được: Naota chạy tạm ở `:7777`, chưa có HTTPS. Khi đó nút **Open** mở `http://<ip-vps>:7777`, không còn ra `localhost` nữa (nút Open lấy tên miền trong nhãn Traefik, bản cũ ghi `localhost` ở chỗ đó). Không biết hostname của VPS? Mở Naota bằng IP, vào **Cài đặt → Tên miền**: Naota tự dò và hiện sẵn dòng `DOMAIN_NAME=naota.srvXXXX.hstgr.cloud` cùng nút sao chép. Không thấy ô Environment? Bấm **Manage**, sửa file .yaml, đổi hai dòng nhãn thành `- traefik.enable=true` và `- traefik.http.routers.naota.rule=Host(\`naota.srv1234567.hstgr.cloud\`)`.
> **Chỗ quan trọng nhất:** gắn nhãn Traefik thẳng vào service, **ĐỪNG khai `networks:` hay `external: traefik-proxy`** (trước đây chính chỗ này làm deploy báo "network not found").
> **Trên Hostinger, đừng ghép thêm `docker-compose.https.yml`**: file đó mở cổng 80 và 443, đụng vào Traefik của Hostinger. Compose Hostinger đã có gateway Caddy tự bật khi máy không có Traefik.
> Không rành mấy chuyện này? Dùng **Cloudflare Tunnel** (mục dưới): có link HTTPS mà không phải đụng tới proxy của Hostinger.

**VPS có tên miền riêng: tự lấy chứng chỉ Let's Encrypt, khai tên miền NGAY TRONG APP (nên dùng):**

Không còn phải đặt `DOMAIN` lúc chạy lệnh. Bạn bật Caddy một lần, rồi khai tên miền trong giao diện.
1. Bật Caddy (On-Demand TLS): `docker compose -f docker-compose.yml -f docker-compose.https.yml up -d`. Cần Docker Compose v2.23.1 trở lên, xem bằng `docker compose version`.
2. Mở `http://<ip-vps>:7777`, vào **Cài đặt → Giọng nói, thương hiệu & truy cập → Tên miền & SSL**, gõ `naota.tencuaban.com` rồi bấm **Lưu & kiểm tra**.
3. Trang hướng dẫn hiện đúng bản ghi DNS cần tạo (A: `naota.tencuaban.com → <ip-vps>`) kèm nút sao chép. Trỏ DNS xong thì chờ cho nó lan.
4. Mở `https://naota.tencuaban.com`. Ở lần mở đầu, Caddy **tự xin và tự gia hạn** chứng chỉ, cookie Secure cũng tự bật. Vậy là xong.

> Về an toàn: trước khi xin chứng chỉ, Caddy hỏi lại máy chủ Naota (`/tls-check`), nên nó **chỉ** xin cho đúng tên miền bạn đã gõ trong app. Ai đó trỏ bừa DNS vào IP của bạn cũng không ép được máy xin chứng chỉ lung tung (nhờ vậy không cạn hạn mức của Let's Encrypt). Muốn đổi hay xoá tên miền thì sửa trong ⚙ Cài đặt, **không** phải chạy lại lệnh compose.

**Không có tên miền:** dùng Cloudflare Tunnel ở ngay bên dưới (cách này cũng cho link HTTPS).

---

## 🏢 Chạy NHIỀU bản Naota trên một VPS (mỗi bản một link)

Một VPS chạy bao nhiêu bản Naota cũng được. Mỗi bản có tên miền phụ riêng và kho dữ liệu riêng, không bản nào thấy brain hay tài khoản của bản khác.

**Ba thứ phải KHÁC NHAU giữa các bản.** Trùng thứ nào thì hỏng đúng chỗ đó:
- `NAOTA_NAME`: Docker đặt tên container cho cả máy, không riêng từng thư mục. Trùng thì báo `name is already in use` và bản sau không lên.
- `NAOTA_HOST_PORT`: mỗi cổng trên máy chủ chỉ một container giữ được. Trùng thì báo `port is already allocated`.
- `DOMAIN_NAME`: mỗi link phải dẫn về đúng một bản. Trùng thì hai bản giành nhau một link.

Để trống cả ba thì là `naota` với cổng `7777`, tức **giống hệt cách cài cũ**. Đang chạy một bản thì không phải sửa gì.

### Với Docker Manager của Hostinger

Deploy `docker-compose.hostinger.yml` **thêm một lần nữa** để có stack mới, rồi điền Environment cho từng stack:
- Stack 1: `DOMAIN_NAME=shop.srv1234567.hstgr.cloud` (để trống `NAOTA_NAME` và `NAOTA_HOST_PORT`).
- Stack 2: `DOMAIN_NAME=canhan.srv1234567.hstgr.cloud`, `NAOTA_NAME=naota-canhan`, `NAOTA_HOST_PORT=7778`.

Có sẵn wildcard DNS `*.hstgr.cloud` nên tên miền phụ nào cũng trỏ được liền, Traefik tự cấp SSL.

### Với VPS bạn tự quản (Docker và một proxy chung)

Mỗi máy chỉ có **một cổng 443**, nên Caddy phải đứng BÊN NGOÀI mọi bản. Chạy proxy **một lần cho cả máy**:

```bash
docker network create naota-web
curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.proxy.yml
docker compose -f docker-compose.proxy.yml -p naota-proxy up -d
```

Sau đó, mỗi bản nằm trong **một thư mục riêng**:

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
docker compose $CF run --rm naota claude auth login --claudeai   # đăng nhập Claude riêng cho bản này
docker compose $CF up -d
```

Bản thứ hai làm giống vậy trong `~/naota-canhan`, chỉ đổi `.env` thành `naota-canhan`, `7778` và `canhan.tencuaban.com`. Tạo bản ghi A cho từng tên miền phụ trỏ về IP của VPS là xong: proxy **tự nhận ra bản mới qua nhãn Docker**, không phải sửa hay khởi động lại proxy.

> Mỗi bản có tài khoản admin riêng, nên hãy đặt `NAOTA_ADMIN_*` trong **từng** file `.env` (mỗi bản một mật khẩu). Để trống thì bản đó mở ra màn tạo tài khoản, người vào link trước sẽ tạo được admin, nên phải tạo ngay sau khi chạy.

> `NAOTA_BIND=127.0.0.1` khoá cổng lại chỉ cho máy này, vì HTTPS đã có proxy lo. Lúc DNS chưa lan tới, bạn vẫn vào gỡ rối được bằng `ssh -L 7777:localhost:7777 user@<ip-vps>`.

**Cập nhật** thì vẫn chạy `./update.sh` trong từng thư mục. Script đọc `.env` của thư mục đang đứng, nên chỉ đụng đúng bản đó. Nếu bản đầu tiên đang chạy với `docker-compose.https.yml` (Caddy nằm trong chính project đó), hãy chuyển nó sang `docker-compose.multi.yml` trước khi dựng bản thứ hai, nếu không hai Caddy sẽ tranh nhau cổng 443.

### Cài thẳng lên máy (không Docker)

Tải mã nguồn vào một thư mục khác, rồi đặt hai biến khi chạy cài đặt: `NAOTA_NAME=naota-shop NAOTA_PORT=7778 ./install.sh`

Dịch vụ systemd khi đó tên là `naota-shop.service` (xem log bằng `journalctl -u naota-shop -f`), không đè lên `naota.service` của bản trước. Phần HTTPS thì dùng nginx hay Caddy sẵn có trên máy.

### Cái gì của riêng từng bản, cái gì dùng chung

**Của riêng từng bản:** brain, ghi chú, cài đặt, tài khoản admin, kết nối MCP, việc nền, và **token đăng nhập Claude, ChatGPT** (mỗi bản phải chạy `claude auth login` một lần).

**Dùng chung:** không có gì cả. Muốn hai bản dùng chung một lần đăng nhập Claude thì cho chúng trỏ vào cùng volume `claude-auth`. Làm được, nhưng bạn tự chịu, vì hai bản sẽ cùng tiêu một hạn mức.

---

### 🌐 Vào Naota từ xa (Hostinger hay VPS nào cũng được): Cloudflare Tunnel

Cách này cho bạn mở giao diện Naota từ máy khác mà KHÔNG phải mở cổng, cũng không cần tên miền:

1. **Đặt mật khẩu TRƯỚC (bắt buộc):** mở Naota (qua SSH tunnel), vào Dashboard, trang **Tài khoản**, đặt mật khẩu admin. Naota cho Claude toàn quyền trên máy, nên TUYỆT ĐỐI đừng đưa nó ra Internet khi chưa có mật khẩu. Server cũng in cảnh báo nếu đang chạy công khai mà chưa đặt mật khẩu.
2. Bật tunnel: `docker compose --profile tunnel up -d`
3. Lấy link bằng `docker compose logs tunnel | grep trycloudflare`, mở `https://<ngẫu-nhiên>.trycloudflare.com` trên trình duyệt nào cũng được, rồi đăng nhập bằng mật khẩu. Từ giờ bạn xem và điều khiển Naota từ xa được.

**Link cố định (tên miền riêng, kiểu `*.hstgr.cloud`):** tạo một *named tunnel* trong Cloudflare Zero Trust (miễn phí) và lấy token. Ghi `TUNNEL_TOKEN=...` vào `.env`, rồi đổi dòng `command` của service `tunnel` sang bản `run --token` (đã có sẵn dưới dạng chú thích trong `docker-compose.yml`), trỏ tới `http://naota:7777`. Quick tunnel đổi link sau mỗi lần khởi động lại; named tunnel thì giữ link cố định.

---

## Cách 2: Cài thẳng lên Linux hoặc macOS (không Docker)

```bash
git clone https://github.com/vuongtex/naota.git naota && cd naota
chmod +x install.sh && ./install.sh
```

Script tự cài Python, Node và Claude CLI, tạo venv, cài các gói cần thiết, đăng ký một dịch vụ tự chạy khi máy bật (systemd), rồi in ra địa chỉ để mở. Nếu nó báo Claude chưa đăng nhập thì chạy một lần `claude auth login --claudeai`.

Quản lý dịch vụ: xem log bằng `journalctl -u naota -f`, khởi động lại bằng `sudo systemctl restart naota`.

---

## Cách 3: Windows (máy cá nhân)

Bấm đúp `setup.bat` (chạy có cửa sổ) hoặc `start-naota.vbs` (chạy ngầm). Muốn dừng thì chạy `stop-naota.bat`. Mở http://localhost:7777 để dùng.

---

## Biến môi trường (`.env`)

- `NAOTA_HOST`: địa chỉ Naota nghe. `127.0.0.1` là chỉ máy này vào được, `0.0.0.0` là mọi nơi đều vào được (Docker tự đặt giá trị này). Mặc định `127.0.0.1`.
- `NAOTA_PORT`: cổng, mặc định `7777`.
- `NAOTA_STATE_DIR`: nơi Naota ghi trạng thái (cài đặt, phiên, cấu hình loop). Mặc định `server/` (Docker: `/data/state`).
- `OBSIDIAN_VAULT_PATH`: vault Second Brain chính. Mặc định `vault/` trong repo (Docker: `/data/vault`).
- `BRAIN_PATH`: thư mục brain. Mặc định `brain/` trong repo (Docker: `/data/brain`).
- `CLAUDE_CWD`: thư mục dự phòng của Claude CLI (còn chat thì chạy trong thư mục brain). Mặc định là thư mục gốc của repo.

---

## 🔄 Cập nhật khi có mã mới

> **Nhanh nhất là bấm ngay trong app:** mở trang **Cập nhật** (thanh bên trái). Khung **NAOTA** cho biết bản đang chạy và tự dò bản mới trên GitHub. Có bản mới thì bấm **⬆ Cập nhật ngay**: app tự kéo bản mới về và khởi động lại (chừng 20 tới 40 giây), không phải vào terminal.
> - **Docker, VPS:** nút này chạy được là nhờ service **watchtower**, và service đó **có sẵn** trong cả `docker-compose.yml` lẫn `docker-compose.hostinger.yml`, nên cài mới là có nút ngay. Máy nào chưa có nút là đang dùng file compose cũ (hồi đó Watchtower nằm trong `profiles: ["update"]`, nên `docker compose up -d` không bật nó lên). Lấy file mới rồi dựng lại:
>   ```bash
>   curl -fsSLO https://raw.githubusercontent.com/vuongtex/naota/main/docker-compose.yml
>   docker compose up -d --pull always
>   ```
>   Chưa muốn đổi file compose thì bật riêng Watchtower cũng được: `docker compose --profile update up -d`. Chỉ Watchtower được cấp quyền Docker (socket), app Naota thì KHÔNG, nên vẫn an toàn. Thiếu Watchtower cũng không sao: khung chỉ *báo có bản mới* và chỉ cách cập nhật tay.
> - **Có nút mà bấm không ăn, container `naota-watchtower` cứ Restarting:** stack này dựng bằng compose bản cũ, dùng image `containrrr/watchtower` (đã ngừng phát triển), log báo `client version 1.25 is too old`. Docker mới không nhận bản đó nữa. Dựng lại MỘT LẦN bằng compose mới (Hostinger: vào Docker Manager, dán lại URL compose rồi Deploy; VPS: chạy hai lệnh ở trên). Compose mới dùng bản fork `ghcr.io/nicholas-fedor/watchtower:1`, bản này tự thoả thuận phiên bản với Docker.
> - **Bấm cập nhật mà vẫn ở bản cũ, và dòng `image:` trong file compose là một cái tên lạ** (ví dụ `naota-cwi:pc-1.0.0`, không bắt đầu bằng `ghcr.io/...`): đó là image tự đóng gói, hay gặp khi nhờ AI chuyển Naota từ máy tính lên VPS bằng `docker save` rồi `docker load`. Image đó không nằm trên kho nào, nên kéo lại hay Redeploy cũng chỉ ra đúng bản cũ (trang Cập nhật nói rõ điều này). Đổi sang image chính thức MỘT LẦN; dữ liệu vẫn giữ vì nó nằm trong các thư mục được gắn vào:
>   ```bash
>   cd /opt/naota                      # thư mục chứa file compose
>   cp compose.yml compose.yml.bak     # tên file cũng có thể là docker-compose.yml
>   docker compose config | grep -A1 "target:"   # đường dẫn bên trong phải là /data, /brains,
>                                                 # /home/naota/.claude, /home/naota/.codex
>   sed -i 's#^\(\s*image:\s*\).*#\1ghcr.io/vuongtex/naota:latest#' compose.yml
>   docker compose up -d --pull always
>   ```
>   Lệnh `sed` đổi TẤT CẢ dòng `image:` trong file, nên chỉ dùng khi file có đúng một service. Nhiều service thì mở file ra sửa tay đúng dòng của Naota. Muốn có nút cập nhật trong app thì thêm service `watchtower` giống trong [`docker-compose.yml`](docker-compose.yml). Đổi xong mà báo lỗi quyền ghi: các thư mục gắn vào phải thuộc user 10001 của container, chạy `sudo chown -R 10001:10001 brains data claude-auth codex-auth`.
> - **Muốn TỰ cập nhật, không phải bấm nút:** đặt `NAOTA_AUTO_UPDATE=true` trong `.env` (Hostinger: ô Environment) rồi dựng lại. Mặc định là tắt, vì tự cập nhật nghĩa là app tự khởi động lại bất kỳ lúc nào có bản mới, cắt ngang việc nền đang chạy. Đổi chu kỳ bằng `NAOTA_AUTO_UPDATE_INTERVAL` (tính bằng giây).
> - **Cài thẳng lên máy hoặc Windows:** nút này chạy `update.sh` (git pull rồi khởi động lại) giúp bạn.

Cả repo lẫn image GHCR đều **Public**, nên `git clone`, `pull` và `docker pull` không cần đăng nhập.

Mỗi lần bạn đẩy mã mới, trên VPS chỉ cần chạy `cd naota && ./update.sh`. Script tự `git pull`, sau đó:
- **Docker**: chạy `docker compose build && docker compose up -d`. Dữ liệu trong volume KHÔNG mất.
- **Cài thẳng (systemd)**: chạy `pip install -r requirements.txt` rồi `systemctl restart naota`.

Muốn ép một kiểu thì chạy `./update.sh docker` hoặc `./update.sh native`. Làm tay cũng ra kết quả như vậy:
- Docker: `git pull && docker compose build && docker compose up -d`
- Cài thẳng: `git pull && ./.venv/bin/pip install -r requirements.txt && sudo systemctl restart naota`

Trên máy Windows của bạn, đẩy mã lên GitHub bằng `git add -A && git commit -m "..." && git push`.

Để trống các biến là dùng giá trị mặc định trong repo, nên cài trên máy mới là chạy được ngay, không phải sửa gì.

---

## Bước duy nhất bắt buộc: đăng nhập Claude

"Bộ não" của Naota là Claude Code CLI. Token đăng nhập nằm trong `~/.claude` (Docker: volume `claude-auth`). Đăng nhập một lần là dùng được qua mọi lần khởi động lại hay cập nhật. Đã đăng nhập ở máy khác rồi thì có thể chép thư mục `~/.claude` sang.

## (Không bắt buộc) Chat bằng ChatGPT (gói Plus)

Nhà cung cấp **OpenAI OAuth (ChatGPT)** chat qua **Codex CLI** (có sẵn trong image). Đăng nhập một lần: mở **App terminal**, chạy `codex login`, mở link và đăng nhập ChatGPT. Token được giữ ở `~/.codex` (Docker: volume `codex-auth`), nên cập nhật không mất. Kiểm bằng `codex --version`. Sau đó vào **Models → Đổi model → ChatGPT** là chat được. Đường ChatGPT qua Codex vẫn đang thử nghiệm; muốn ổn định hơn hoặc nhiều model hơn thì dùng **OpenRouter** (một key cho mọi model) hoặc Claude.
