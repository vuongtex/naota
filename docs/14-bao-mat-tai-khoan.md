# Bảo mật & tài khoản

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/14-security-and-accounts.md)*

Trang này kể NAOTA tự bảo vệ ra sao khi bạn đưa nó lên mạng, và cách dùng trang **Tài khoản của bạn** trong dashboard để đặt mật khẩu, đăng xuất, tắt đăng nhập và đổi tên workspace.

## Vì sao cần bảo mật

Bộ não AI của Naota có **toàn quyền trên máy hay VPS** của bạn: nó đọc file, chạy lệnh, gọi công cụ. Để dashboard hở ra Internet mà không có mật khẩu thì ai biết địa chỉ cũng điều khiển được máy của bạn.

Naota chặn chuyện đó bằng 7 lớp:

1. **Chạy công khai là tự bắt đăng nhập.** Khi máy chủ nghe ra ngoài (không chỉ riêng máy này), Naota khoá mọi chức năng cho tới khi bạn đăng nhập. Chạy trên máy cá nhân (localhost) thì không bắt, dùng thẳng như cũ.
2. **Có admin sớm, rồi bật xác thực 2 lớp.** Màn chạy lần đầu chỉ hỏi tên đăng nhập và mật khẩu, nên trên máy chủ công khai **ai mở link trước khi có admin thì tạo được admin**. Hãy đặt sẵn admin bằng biến môi trường (hoặc tạo tài khoản ngay khi deploy xong), rồi bật 2FA (TOTP) ở trang **Tài khoản của bạn**.
3. **Chống dò mật khẩu.** Sai nhiều lần thì địa chỉ IP bị khoá tạm; mỗi lần sai còn bị làm chậm.
4. **Không cho trang web lạ sai khiến Naota (CSRF), không cho tên miền lạ trỏ về máy bạn (DNS-rebinding).** Xem phần riêng bên dưới.
5. **Mã hoá khoá bí mật trong `settings.json`.** API key, token Telegram, token GitHub... không nằm dạng chữ trần trên ổ đĩa.
6. **Token API cho CLI và script, mặc định KHÔNG có cái nào.** Cookie đăng nhập chỉ hợp với trình duyệt; muốn gọi Naota từ terminal thì bạn phải tự tạo token, chọn phạm vi, và thu hồi được bất cứ lúc nào. Xem phần riêng bên dưới.
7. **Chặn công cụ tìm kiếm và bot AI.** Lỡ lộ link quản trị thì Google không đưa lên kết quả tìm kiếm, còn bot AI không đọc được gì, kể cả màn đăng nhập. Xem phần riêng bên dưới.

## Mở ở đâu

Mọi việc về tài khoản nằm ở mục **Tài khoản của bạn**, nhóm **Cấu hình** trên thanh bên trái. Trang **Tuỳ chỉnh** có một khối rút gọn làm được ba việc hay dùng nhất (đổi mật khẩu, đăng xuất, tắt đăng nhập) và một dòng trạng thái xác thực 2 lớp; bật 2 lớp và xem lịch sử đăng nhập thì vào tab **An toàn** của trang **Tài khoản của bạn**. Token API cho CLI và script nằm ở trang **Tích hợp** (mục **Nâng cao** trong menu tài khoản ở chân thanh bên trái), tab **Token API để dùng CLI**.

Trang **Tài khoản của bạn** có 2 tab.

Tab **Tài khoản** gồm:

- **Tên NAOTA**: đổi tên workspace hiển thị.
- **Thông tin đăng nhập**: đặt mật khẩu, đăng xuất, tắt đăng nhập.

Tab **An toàn** gồm:

- **Tổng quan**: 2FA đã bật chưa, mấy thiết bị đang đăng nhập, lần đăng nhập gần nhất (giờ, IP, thiết bị), số lần đăng nhập sai trong 7 ngày, số token API. Có dòng đỏ khi file cài đặt từng bị sửa từ ngoài Naota, dòng vàng khi `NAOTA_ADMIN_PASSWORD` hay `NAOTA_RESET_2FA` còn nằm trong biến môi trường.
- **Xác minh 2 bước**: bật, tắt, tạo lại mã khôi phục.
- **Những thiết bị đang đăng nhập**: mỗi trình duyệt một dòng (thiết bị, IP, lần hoạt động cuối). Đăng xuất từng cái, hoặc bấm **Thoát tài khoản trên mọi máy khác** mà không phải đổi mật khẩu.
- **Nhật ký đăng nhập và bảo mật**: mọi lần đăng nhập đúng và sai, đăng xuất, đổi tên hay mật khẩu, bật tắt 2FA, tạo token, đặt lại bằng biến môi trường, file cài đặt bị sửa từ ngoài, những lần trợ lý AI bị chặn khi định đụng vào file bí mật. Lọc được theo Lần đăng nhập, Chỉnh sửa, Cần để ý.

## Khi nào Naota bắt đăng nhập

Naota chọn có bắt đăng nhập hay không theo cách máy chủ đang chạy:

- **Chạy trên máy cá nhân**, nghe `127.0.0.1` / `localhost` (hoặc `::1`): không bắt, trừ khi bạn đã tự đặt mật khẩu.
- **Chạy công khai** (Docker, VPS, Hostinger), nghe `0.0.0.0`, `::` hoặc IP mạng LAN: có, tự bật.
- **Đã đặt mật khẩu** ở trang Tài khoản của bạn: có, ở mọi chế độ.

Muốn ép hẳn thì dùng biến môi trường `NAOTA_REQUIRE_LOGIN`:

- `NAOTA_REQUIRE_LOGIN=1`: luôn bắt đăng nhập, kể cả localhost. Nên đặt khi bạn mở Naota trên máy cá nhân qua tunnel (Cloudflare Tunnel, ngrok...).
- `NAOTA_REQUIRE_LOGIN=0`: thôi bắt đăng nhập.

Nguyên tắc an toàn (lỗi thì đóng): máy chủ nghe địa chỉ nào **không phải** thuần localhost thì Naota mặc định coi là công khai và bật đăng nhập. Chi tiết biến môi trường xem [Cấu hình .env](16-cau-hinh-env.md).

## Làm từng bước

### A. Tạo admin lần đầu trên VPS hay máy công khai

Mở dashboard lần đầu trên máy chủ công khai mà chưa có admin thì Naota hiện màn **tạo tài khoản**, chỉ hỏi tên đăng nhập và mật khẩu. Ai mở link trước là tạo được admin, nên đừng để khoảng hở này kéo dài. Có 2 cách:

**Cách 1, đặt sẵn admin bằng biến môi trường (nên dùng):**

1. Trong cấu hình deploy (ví dụ compose của Hostinger), thêm 2 biến:
   - `NAOTA_ADMIN_PASSWORD`: mật khẩu admin bạn chọn.
   - `NAOTA_ADMIN_USER`: tên đăng nhập (không bắt buộc, mặc định là `admin`).
2. Khởi động Naota. Lúc khởi động, Naota tự tạo admin từ 2 biến này và **đóng luôn** màn tạo tài khoản. Mở app ra là màn đăng nhập.
3. Đăng nhập bằng đúng tên và mật khẩu vừa đặt.

**Cách 2, tạo tài khoản ngay khi deploy xong:**

1. Deploy xong thì mở dashboard liền.
2. Ở màn tạo tài khoản, gõ tên tài khoản và mật khẩu (**ít nhất 8 ký tự**).
3. Bấm nút tạo tài khoản. Naota tạo admin và đăng nhập cho bạn luôn.

Cách nào cũng vậy, đăng nhập lần đầu xong thì **bật xác thực 2 lớp (2FA)** ở trang **Tài khoản của bạn**.

### B. Đặt mật khẩu (đang chạy máy cá nhân, chưa có mật khẩu)

Bạn chạy Naota ở nhà và muốn khoá lại trước khi đưa lên VPS:

1. Vào **Tài khoản của bạn** trên thanh bên trái.
2. Ở khối **Thông tin đăng nhập**, gõ **Tên đăng nhập** (để trống thì dùng `admin`).
3. Gõ **Mật khẩu đăng nhập**.
4. Bấm **Tạo mật khẩu**.
5. Naota lưu tài khoản và cấp phiên đăng nhập cho bạn ngay (không tự khoá bạn ra ngoài).

Mật khẩu phải có ít nhất **8 ký tự**, và giao diện chặn đúng ở con số đó trước khi gửi đi, nên bạn không phải bấm Lưu rồi mới biết mình gõ ngắn.

### C. Đổi mật khẩu hay tên đăng nhập

Đã có mật khẩu thì khối **Thông tin đăng nhập** hiện dòng "🔒 Đã có mật khẩu · tài khoản: <tên của bạn>", có thêm ô **Mật khẩu đang dùng**, và nút đổi tên thành **Thay mật khẩu**.

1. Vào **Tài khoản của bạn** trên thanh bên trái (hoặc khối **Thông tin đăng nhập** trong trang **Tuỳ chỉnh**, hai chỗ làm được như nhau).
2. Gõ **Mật khẩu đang dùng**. Bắt buộc, kể cả khi đang đăng nhập sẵn: một máy mở dashboard bỏ đó không được đổi mật khẩu rồi khoá chính chủ ra ngoài.
3. Gõ **Mật khẩu mới của bạn** (từ 8 ký tự). Chỉ muốn đổi tên đăng nhập thì để trống ô này và chỉ sửa ô **Tên đăng nhập**.
4. Bấm **Thay mật khẩu**.

Đổi xong thì **mọi phiên đăng nhập khác bị huỷ** (máy khác, trình duyệt khác, điện thoại), còn máy bạn vừa thao tác được cấp phiên mới ngay nên không bị văng ra. Xác thực 2 lớp và bộ mã khôi phục giữ nguyên, không phải quét QR lại.

Chỉ đổi tên đăng nhập thì các phiên khác vẫn còn, vì mật khẩu chưa đổi.

**Quên mật khẩu hiện tại** thì trong dashboard không có lối tắt nào, phải làm trên máy chạy Naota. Ngay dưới nút **Thay mật khẩu** có dòng **Không nhớ mật khẩu đang dùng?** chỉ đúng cách cho máy của bạn:

- **Windows và Mac, đang dùng Naota trên chính máy đó:** bấm dòng này thì Naota mở thư mục cài đặt và chọn sẵn file **`reset-auth.bat`** (Mac: **`reset-auth.command`**). Bấm đúp file đó. Mật khẩu cũ bị xoá hẳn, cùng xác thực 2 lớp, và mọi thiết bị bị đăng xuất. Mở lại Naota, vào **Tài khoản của bạn** rồi đặt mật khẩu mới như lần đầu. Naota chỉ mở thư mục chứ không tự chạy file, để một máy đang đăng nhập bỏ đó không xoá được mật khẩu khi không có ai ngồi trước máy.
- **Mở Naota từ máy khác (điện thoại, qua tunnel):** dòng này hiện cách làm trong nút (i): ra máy tính đang chạy Naota rồi bấm đúp file như trên.
- **Docker, Hostinger, VPS:** dòng này hiện các bước đặt lại bằng biến môi trường bên dưới.

Script không mở lại bộ cài đặt lần đầu (model, kênh, khoá API giữ nguyên). Nó cũng xoá `NAOTA_ADMIN_PASSWORD` và `NAOTA_ADMIN_USER` khỏi file `.env` của bản cài (bản Mac cài bằng `install.sh` có hai dòng này), vì để lại thì lần khởi động sau Naota sẽ đặt lại đúng mật khẩu cũ.

Chạy bằng Docker hay Hostinger: đổi `NAOTA_ADMIN_PASSWORD` (và `NAOTA_ADMIN_USER` nếu muốn) trong ô Environment rồi Redeploy. Lúc khởi động, Naota thấy giá trị trong env khác lần trước nên đặt lại tài khoản admin theo nó: 2FA giữ nguyên, mọi phiên cũ bị huỷ. Env để nguyên thì không có gì đổi, nên mật khẩu bạn đổi trong dashboard không bị env ghi đè mỗi lần khởi động lại.

VPS cài thẳng bằng `install.sh` (systemd): SSH vào máy chủ, sửa dòng `NAOTA_ADMIN_PASSWORD` trong file `.env` ở thư mục cài Naota thành mật khẩu mới (chưa có thì thêm), rồi chạy `sudo systemctl restart naota`. Naota đặt lại tài khoản theo giá trị mới, giống trên Hostinger.

Làm tay (máy không dùng env):

1. Dừng container (hoặc dừng Naota).
2. Xoá (hoặc làm rỗng) khối `"auth"` trong `settings.json` ở thư mục state (Docker: `/data/state/settings.json`).
3. Đặt `NAOTA_ADMIN_PASSWORD` (và `NAOTA_ADMIN_USER` nếu muốn) rồi khởi động lại. Naota tạo lại admin từ biến môi trường lúc khởi động.

Bỏ bước 3 thì trang tạo tài khoản **không mở cho thiết bị khác**: máy đã có chủ mà mất mật khẩu thì chỉ trình duyệt trên chính máy chạy Naota tạo được tài khoản mới, hoặc mọi thiết bị trong 24 giờ sau khi chạy `python tools/reset_auth.py` trên máy chủ. Chặn như vậy để khi mật khẩu lỡ mất, người lạ cũng không vào tạo tài khoản được (vụ 22/11/2026). Mỗi lần chặn có cảnh báo trong nhật ký bảo mật, kèm IP thật của người thử.

### D. Đăng xuất

1. Vào **Tài khoản của bạn**.
2. Bấm **Thoát ra**.
3. Naota xoá phiên hiện tại và tải lại trang. Lần sau vào phải đăng nhập lại.

Đăng xuất chỉ kết thúc phiên trên trình duyệt này, không xoá mật khẩu.

### E. Tắt đăng nhập (xoá mật khẩu)

Chỉ làm khi chạy máy cá nhân, tuyệt đối không làm trên VPS.

1. Vào **Tài khoản của bạn**.
2. Bấm **Bỏ đăng nhập**.
3. Đồng ý ở hộp thoại "Bỏ bước đăng nhập thật nhé? Khi đó trên máy này hễ ai mở trang là vào. 2FA không mất đâu, có mật khẩu lại thì nó tự chạy tiếp."
4. Naota xoá mật khẩu và **đăng xuất mọi phiên** đang mở.

Nếu máy chủ vẫn chạy công khai (hoặc bạn đặt `NAOTA_REQUIRE_LOGIN=1`), xoá mật khẩu **không** làm dashboard mở toang, mà quay về màn bắt tạo tài khoản mới. Đăng nhập chỉ tắt thật khi máy chủ nghe localhost và không bị ép đăng nhập.

### F. Đổi tên workspace

1. Vào **Tài khoản của bạn**.
2. Ở khối **Tên NAOTA**, sửa **Tên NAOTA của bạn**.
3. Bấm **Lưu lại**. Tên mới hiện ngay trên đầu dashboard.

## Nhật ký bảo mật và báo động

Mỗi sự kiện bảo mật được ghi thành một dòng trong `security_log.jsonl` ở thư mục state (Docker: `/data/state`), nên nhật ký **còn nguyên sau khi cập nhật hay Redeploy**, khác với log của container. Mỗi dòng có giờ, IP, trình duyệt, tên đăng nhập đã gõ và chi tiết. Mật khẩu, mã 2FA hay token thì không bao giờ được ghi. Khi đứng sau Caddy hay Traefik, IP ghi lại là địa chỉ thật của người vào chứ không phải của proxy.

Các sự kiện sau được **báo chủ ngay** (chuông, thông báo đẩy, Telegram của chủ):

- Đăng nhập từ một mạng chưa từng thấy (cùng dải /24 thì không tính là mới, để điện thoại đổi trạm không bị báo liên tục).
- Đăng nhập bằng mã khôi phục 2FA.
- Đổi tên đăng nhập, đổi mật khẩu, bật hay tắt 2FA, tạo lại mã khôi phục, tạo token API, tắt đăng nhập.
- Tài khoản được tạo hay đặt lại từ biến môi trường, 2FA bị gỡ bằng `NAOTA_RESET_2FA`.
- **File cài đặt bị sửa từ bên ngoài Naota** (xem dưới).

### Biết khi file cài đặt bị sửa từ ngoài

Mỗi lần Naota tự ghi tài khoản (đổi mật khẩu, bật 2FA...), nó lưu một dấu vân tay của khối tài khoản vào `.auth_stamp.json`. Nếu tên đăng nhập, mật khẩu hay 2FA trong `settings.json` thay đổi mà KHÔNG qua Naota (có người vào terminal máy chủ sửa file), Naota thấy dấu vân tay lệch trong vài giây, **đăng xuất mọi thiết bị**, ghi sự kiện và báo chủ. Trước đây sửa file kiểu này không đăng xuất ai, nên chủ máy có thể không hề hay biết.

Đây là lớp phát hiện, không phải lớp chặn: người đã có quyền ghi file trên máy chủ vẫn sửa được. Nó giúp bạn biết NGAY để làm theo phần "Khi nghi bị chiếm quyền" bên dưới. Chính bạn sửa file qua SSH (ví dụ tự gỡ 2FA) thì cũng bị đăng xuất một lần, đăng nhập lại là xong.

### Trợ lý AI không được chạm vào file bí mật

Trợ lý chạy được lệnh trong máy chủ và đọc tin nhắn từ bên ngoài (Zalo, Telegram, webhook). Một tin nhắn cài bẫy có thể xúi nó sửa file cài đặt. Vì vậy ở **mọi mức quyền**, Naota từ chối lệnh shell hay lời gọi công cụ chạm vào: `settings.json` trong thư mục state, `.secret_key`, các file phiên đăng nhập và token, nhật ký bảo mật, `~/.claude/.credentials.json`, `~/.codex/auth.json`, `authorized_keys`. Luật này áp cho Claude Code (chặn trước khi công cụ chạy) và terminal của các engine API. Lần chặn nào cũng được ghi nhật ký. Codex, Grok Build và Antigravity chạy trong hộp cát riêng của chúng nên chưa có lớp này.

Lớp này chặn yêu cầu thẳng, không phải bức tường: mã chạy cùng quyền hệ điều hành vẫn có thể ghép đường dẫn từng mảnh. Cần đọc hay sửa những file đó thì dùng trang Tài khoản, hoặc terminal thật của máy chủ (SSH, hPanel).

## Khi nghi bị chiếm quyền

Dấu hiệu: tên đăng nhập lạ, gõ đúng mật khẩu mà báo sai, mã 2FA của bạn không còn đúng, có báo động "file cài đặt bị sửa từ ngoài", hoặc thiết bị lạ trong tab An toàn. Làm lần lượt:

1. **Lấy lại tài khoản.** Trên Hostinger: thêm `NAOTA_ADMIN_USER` và `NAOTA_ADMIN_PASSWORD` (mật khẩu MỚI) vào ô Environment rồi Redeploy. Naota đặt lại tài khoản, giữ 2FA và đăng xuất mọi phiên cũ.
2. **2FA không phải của bạn?** Thêm luôn `NAOTA_RESET_2FA=1` ở bước 1. Naota gỡ 2FA đúng một lần khi khởi động. Biến này chỉ có tác dụng một lần cho mỗi giá trị; lần sau cần nữa thì đặt giá trị khác, ví dụ ngày hôm đó (`NAOTA_RESET_2FA=2026-11-09`).
3. **Đăng nhập, mở Tài khoản của bạn > An toàn.** Xem lịch sử đăng nhập (IP, thiết bị, giờ) và bấm **Thoát tài khoản trên mọi máy khác**.
4. **Bật lại 2FA** bằng điện thoại của bạn, cất 8 mã khôi phục vào chỗ an toàn.
5. **Xoá `NAOTA_ADMIN_PASSWORD` và `NAOTA_RESET_2FA` khỏi ô Environment** rồi Redeploy. Tài khoản không bị ảnh hưởng. Mật khẩu nằm ở ô đó dạng chữ thường nên đừng để lâu.
6. **Tìm đường kẻ lạ đã vào.** Ai sửa được file cài đặt là đã vào được máy chủ: xem có SSH key lạ không (`cat /root/.ssh/authorized_keys`), đổi mật khẩu root (`passwd`), đổi mật khẩu và bật 2FA cho tài khoản Hostinger, chặn cổng 7777 ở tường lửa nếu đã có tên miền HTTPS.
7. **Đổi các khoá kết nối** lưu trong Naota (POS, Cloudflare, Gmail, Zalo, API key), ưu tiên cái đụng tới tiền và dữ liệu khách: người vào được máy chủ có thể đã đọc chúng.
8. **Xem kẻ lạ có để lại gì không**: việc định kỳ, nhắc hẹn, agent, plugin, MCP lạ; trên máy chủ chạy `crontab -l`.

Từ bản này, compose Hostinger tự đóng cổng 7777 ra Internet khi đã đặt `DOMAIN_NAME` (chỉ còn HTTPS qua tên miền). Chưa đặt tên miền thì cổng vẫn mở như cũ, vì đó là đường vào duy nhất.

## Chặn CSRF và DNS-rebinding

Lớp này chạy ngầm, bạn không phải bật gì. Nhưng nên biết nó có mặt, vì đôi khi nó là thủ phạm của một lỗi 403 khó hiểu.

Chuyện nó giải quyết: dashboard nghe ở `localhost:7777`. Khi bạn **chưa** đặt mật khẩu, bất kỳ trang web nào đang mở trong trình duyệt của bạn vẫn gửi được request POST tới `http://localhost:7777/...`. Trình duyệt cấm trang đó ĐỌC kết quả, nhưng không cấm request chạy, nên việc vẫn xảy ra. Kẻ xấu còn có thể trỏ một tên miền của chúng về `127.0.0.1` để lách bước kiểm nguồn gốc.

Naota chặn cả hai đường bằng một cổng gác đứng trước cả cổng đăng nhập:

- Request GHI (POST/PUT/DELETE/PATCH) có `Origin` khác Host và không nằm trong danh sách cho phép: **chặn**, trả 403 kèm `"cross-origin request bị chặn"`.
- Request tới bằng một tên miền (Host) lạ trong lúc **chưa** bật cổng đăng nhập: **chặn**, trả 403 kèm `"host không được phép"`.
- Cùng nguồn gốc (Origin trùng Host): cho qua.
- Chương trình không phải trình duyệt (không gửi `Origin`, ví dụ CLI, curl, MCP): cho qua.
- Host là một địa chỉ IP: bỏ qua bước kiểm Host.

Danh sách cho phép gồm `localhost`, `127.0.0.1`, `::1`, `0.0.0.0`, tên miền riêng bạn đã đặt ở **Tuỳ chỉnh → ĐỊA CHỈ WEB & SSL**, và mọi tên trong biến môi trường `NAOTA_ALLOWED_HOSTS` (nhiều tên thì cách nhau bằng dấu phẩy).

Khi nào phải đụng tới: bạn chạy Naota sau một reverse proxy với tên miền chưa khai trong app, mà lại **chưa** đặt mật khẩu. Lúc đó Naota coi tên miền ấy là lạ và trả 403. Cách sửa: đặt mật khẩu (bật cổng đăng nhập là bước kiểm Host tự bỏ qua), hoặc thêm tên miền vào `NAOTA_ALLOWED_HOSTS`.

## Chặn công cụ tìm kiếm và bot AI

Lớp này cũng chạy ngầm, không phải bật. Nó lo cho lúc link quản trị lọt ra ngoài: dán nhầm vào nhóm chat, nằm trong nhật ký chứng chỉ SSL công khai, hay bị máy quét Internet tìm ra. Khi đó Google không đưa trang lên kết quả tìm kiếm, và bot AI không đọc được gì, kể cả màn đăng nhập.

Có ba lớp:

- **Header `X-Robots-Tag: noindex`**: gắn vào MỌI câu trả lời của Naota (trang đăng nhập, link chia sẻ, trang lỗi), nên trang nào lỡ bị công cụ tìm kiếm ghé cũng bị loại khỏi kết quả.
- **`/robots.txt`**: cấm bot AI (GPTBot, ClaudeBot, PerplexityBot, CCBot...), công cụ SEO và mọi bot lạ đọc bất cứ thứ gì.
- **Trả 403**: request tự xưng là bot AI, máy tìm kiếm, công cụ SEO, máy quét (Shodan, Censys) hoặc có ký tên bot (`Signature-Agent`) đều nhận 403, không thấy chữ nào của trang.

Những thứ không bị chặn: trình duyệt của người thật (cả trình duyệt trong Zalo, Facebook, Cốc Cốc), khung xem trước khi dán link vào Zalo, Telegram, Facebook, Slack, Discord, webhook và cửa OAuth của dịch vụ bên ngoài, link chia sẻ `/s/...` (vẫn gắn `noindex` nên không lên Google), Naota Gate (ChatGPT và Claude gọi vào Naota), CLI, `curl` và các công cụ chạy ngay trên máy này.

Vì sao `robots.txt` không cấm Google: Google chỉ gỡ được trang nó đọc được. Bị cấm trong `robots.txt` thì Google không đọc, không thấy `noindex`, và vẫn có thể hiện link trần trong kết quả nếu chỗ khác trỏ tới. Cho Google ghé rồi trả 403 kèm `noindex` mới gỡ hẳn link khỏi kết quả.

Thử nhanh trên máy chủ của bạn (thay tên miền): chạy `curl -s -o /dev/null -w "%{http_code}\n" -A GPTBot https://ten-mien-cua-ban/`. Kết quả phải là `403`. Mở bằng trình duyệt thì vẫn vào bình thường.

Lớp này chỉ bắt bot TỰ KHAI tên. Bot giả làm Chrome thì vẫn chỉ thấy màn đăng nhập, nên mật khẩu và 2FA vẫn là lớp bảo vệ chính. Một dịch vụ bạn dùng bị chặn nhầm vì tên trùng danh sách thì đặt `NAOTA_BLOCK_BOTS=0` rồi khởi động lại: chỉ lớp 403 tắt, header `noindex` và `robots.txt` vẫn còn.

## Token API: cửa cho CLI và script

Cookie đăng nhập chỉ hợp với trình duyệt. Muốn [Naota CLI](24-cli-terminal.md) hay một script gọi được Naota thì cần một loại chìa khác: **token API**, tạo ở **Tích hợp > Token API để dùng CLI** (mục Nâng cao trong menu tài khoản ở chân thanh bên trái, chung trang với webhook, vì cả hai đều là cửa để chương trình khác gọi vào Naota).

Điều quan trọng nhất: **không có token nào sẵn**. Chưa tự bấm tạo thì không có token nào, và ngoài trình duyệt không còn cửa nào vào. Mở thêm một cửa ra Internet phải là việc bạn làm có chủ ý.

Naota giữ token theo các luật sau:

- **Hai mức phạm vi: chỉ chat và toàn quyền.** Mức chỉ chat đi theo danh sách cho phép (`/chat`, `/version`, `/health`, `/sessions`). Chọn danh sách cho phép chứ không dùng danh sách cấm, vì danh sách cấm nghĩa là mỗi endpoint mới thêm vào Naota tự phơi ra cho token hẹp.
- **Trên ổ đĩa chỉ có bản băm SHA-256.** Ai đọc được file cấu hình của máy chủ cũng không lấy được token. Chuỗi gốc chỉ hiện đúng một lần lúc tạo.
- **So bằng `compare_digest`.** So chuỗi kiểu thường dừng sớm ở ký tự khác đầu tiên, và chênh lệch thời gian đó đủ để dò token từng ký tự.
- **Token đi trong header `Authorization`, không bao giờ nằm trong query string**, vì query string bị ghi vào log của mọi proxy trên đường đi.
- **Không dùng token để tạo token.** Tạo token đòi phiên trình duyệt. Thiếu rào này thì một token bị lộ cho phép kẻ cầm nó tự cấp thêm token mãi mãi, và thu hồi cái bị lộ cũng vô ích.
- **Nhưng token tự thu hồi được chính nó.** Mất laptop mà không mở nổi trình duyệt thì vẫn phải huỷ được chìa ngay.
- **Sai quá 10 lần trong 5 phút thì IP bị chặn 15 phút.** Ghi vào `auth_audit.jsonl`, chỉ 12 ký tự đầu (file log hay bị gửi kèm khi báo lỗi). Nhờ vậy một lần dò token hiện ra trước mắt, thay vì chạy im lặng hàng tháng.

Danh sách token hiện **lần dùng cuối** của từng cái. Thấy một token bạn không nhớ mà đang được dùng đều đặn thì thu hồi ngay. Thu hồi có hiệu lực tức thì và không hoàn tác được.

## Khoá bí mật trong settings.json được mã hoá

Các trường nhạy cảm trong `settings.json` không lưu dạng chữ trần. Naota mã hoá chúng bằng Fernet (AES-128-CBC + HMAC) trước khi ghi ra ổ đĩa, và tự giải mã khi đọc. Giá trị đã mã hoá bắt đầu bằng `enc:`.

Các trường được mã hoá:

- `model.openrouter_key`: API key OpenRouter.
- `model.anthropic_api_key`: API key Anthropic.
- `model.openai_api_key`: API key OpenAI.
- `model.gemini_api_key`: API key Google Gemini.
- `model.openai_oauth.access_token` / `refresh_token` / `id_token`: token đăng nhập ChatGPT.
- `telegram.token`: bot token Telegram.
- `backup.token`: GitHub PAT dùng để sao lưu brain.
- `voice.elevenlabs_key`: API key ElevenLabs.

Khoá dùng để mã hoá nằm ở file **`.secret_key`** trong thư mục state (`NAOTA_STATE_DIR`, Docker: `/data/state/.secret_key`). File này được tạo một lần, không đưa lên git.

Hệ quả khi vận hành, phải nhớ:

- **Chép `settings.json` sang máy khác mà quên `.secret_key` là mất hết mọi khoá.** Naota thấy `enc:` nhưng không giải mã được nên trả chuỗi rỗng, bạn phải nhập lại từng key. Đây là đánh đổi có chủ ý: thà bắt nhập lại còn hơn để key nằm phơi.
- **Sao lưu thì sao lưu cả cặp** `settings.json` + `.secret_key`, và cất chúng ở chỗ kín như nhau.
- Máy thiếu thư viện `cryptography` thì Naota không mã hoá được: giá trị bí mật lùi về tiền tố `plain:` và máy chủ in cảnh báo ra log. Cài bằng `pip install cryptography` rồi khởi động lại là mã hoá bật lại.
- Giá trị cũ chưa có tiền tố (lưu từ trước khi có mã hoá) vẫn đọc được bình thường, và tự được bọc `enc:` ở lần ghi kế tiếp.

## Bên trong hoạt động thế nào (cho ai muốn hiểu sâu)

- **Lưu mật khẩu:** không lưu mật khẩu gốc. Naota băm bằng PBKDF2-HMAC-SHA256 (120.000 vòng) kèm salt ngẫu nhiên.
- **Phiên đăng nhập:** cấp qua cookie `naota_session`, loại `httponly` (JavaScript không đọc được), `samesite=lax`.
- **Hết hạn phiên:** mỗi phiên sống tối đa **30 ngày** rồi tự hết, phải đăng nhập lại.
- **Phiên qua khởi động lại:** phiên được lưu ra file, nên **khởi động lại máy chủ không làm bạn bị đăng xuất**.
- **Chống dò mật khẩu:** đếm số lần sai theo IP. Sai liên tiếp đủ 8 lần thì bị khoá tạm chừng 5 phút; mỗi lần sai còn bị làm chậm nửa giây. Khi bị khoá, Naota báo "Bạn nhập sai nhiều lần quá - đợi vài phút rồi thử lại."
- **Cookie an toàn khi có HTTPS:** vào qua **tên miền riêng** đã bật HTTPS (Caddy On-Demand TLS) thì cookie được gắn `secure` (chỉ gửi qua HTTPS).
- **CORS:** chỉ mở cho `localhost` / `127.0.0.1` / `::1` (tiện khi phát triển). Trang web khác không đọc được API qua trình duyệt.
- **Cổng gác CSRF:** chặn request ghi từ nguồn gốc khác, và chặn Host lạ khi chưa bật đăng nhập (xem phần riêng ở trên).
- **Chặn bot:** `noindex` trên mọi câu trả lời, `/robots.txt`, và 403 cho bot AI, máy tìm kiếm, công cụ SEO, máy quét tự khai tên (xem phần riêng ở trên).
- **Bí mật trên ổ đĩa:** API key và token trong `settings.json` được mã hoá Fernet bằng `.secret_key` trong thư mục state.

Về cookie `secure`: mặc định Naota **không** ép cookie `secure`, để chạy được cả HTTP lẫn HTTPS (tránh kẹt vòng đăng nhập sau proxy HTTP có đường dẫn dạng `http://host/PORT/`). Chắc chắn chạy HTTPS từ đầu tới cuối thì bật `NAOTA_SECURE_COOKIE=1` trong biến môi trường (xem [Cấu hình .env](16-cau-hinh-env.md)). Vào bằng đúng tên miền riêng thì Naota tự bật `secure`, không cần biến này (dựa vào Host khớp tên miền, không đoán từ `X-Forwarded-Proto`).

## Tra nhanh nút và dòng chữ

- **Tạo mật khẩu** (Tài khoản của bạn → Thông tin đăng nhập, khi chưa có mật khẩu): tạo tài khoản admin và cấp phiên cho bạn ngay.
- **Thay mật khẩu** (cùng chỗ, khi đã có mật khẩu): đổi mật khẩu, tên đăng nhập, hoặc cả hai. Phải gõ mật khẩu hiện tại; đổi xong mọi phiên khác bị đăng xuất.
- **Thoát ra** (Tài khoản của bạn → Thông tin đăng nhập): xoá phiên của trình duyệt này, tải lại trang.
- **Bỏ đăng nhập** (Tài khoản của bạn → Thông tin đăng nhập): xoá mật khẩu và đăng xuất mọi phiên (có hỏi lại trước).
- **Lưu lại** (Tài khoản của bạn → Tên NAOTA): đổi tên workspace hiển thị.
- "🔒 Đã có mật khẩu · tài khoản: ..." (Thông tin đăng nhập): đã có admin, tên đăng nhập hiện ngay sau dấu hai chấm.
- "Chưa có mật khẩu nên Dashboard đang mở cho mọi người. Định chạy trên VPS thì đặt mật khẩu trước." (Thông tin đăng nhập): chưa có admin.
- "✅ Tài khoản đã được lưu." (Thông tin đăng nhập): đặt mật khẩu thành công.
- "⚠ Mật khẩu cần dài từ 8 ký tự trở lên." (Thông tin đăng nhập): giao diện chặn trước khi gửi lên máy chủ, cùng ngưỡng với máy chủ.
- "⚠ Sai mật khẩu hiện tại." (Thông tin đăng nhập): ô **Mật khẩu đang dùng** gõ sai, chưa có gì bị đổi.
- **Không nhớ mật khẩu?** (màn đăng nhập): bấm vào để xem cách chạy `reset-auth.bat` (Mac: `reset-auth.command`), hoặc đổi `NAOTA_ADMIN_PASSWORD` trên máy chủ.
- **Không nhớ mật khẩu đang dùng?** (Tài khoản của bạn, dưới nút Thay mật khẩu): Windows và Mac thì mở thư mục và chọn sẵn file reset; máy chủ thì hiện các bước trong nút (i).

## Mẹo

- **Luôn có admin trước khi công khai.** Chắc nhất là đặt `NAOTA_ADMIN_USER` + `NAOTA_ADMIN_PASSWORD` khi deploy, để máy chủ không lúc nào thiếu admin.
- **Mật khẩu phải đủ dài.** Ít nhất 8 ký tự; nên dùng một cụm dài, khó đoán.
- **Vào từ xa thì đi qua HTTPS.** Dùng tên miền riêng (ví dụ Hostinger `*.hstgr.cloud`) hoặc Cloudflare Tunnel, đừng phơi thẳng cổng 7777 ra Internet. Cách trỏ tên miền và bật HTTPS xem [Thương hiệu & tên miền riêng](15-thuong-hieu-ten-mien.md).
- **Localhost mà tự chạy tunnel thì bật `NAOTA_REQUIRE_LOGIN=1`.** Máy chỉ nghe localhost nhưng bạn tự chạy tunnel (cloudflared, ngrok...) bên ngoài Naota thì Naota không biết mình đang công khai, nên hãy ép đăng nhập bằng tay. Dùng mục **VÀO TỪ NƠI KHÁC** trong Tuỳ chỉnh thì khỏi: Naota biết tunnel đang bật, tự bắt đăng nhập và chỉ chạy khi đã có mật khẩu.
- **Bật xác thực 2 lớp (2FA) ngay sau lần đăng nhập đầu.** Lộ mật khẩu thì kẻ lạ vẫn thiếu mã TOTP trên điện thoại của bạn.
- **Sao lưu `.secret_key` cùng `settings.json`.** Thiếu một trong hai là phải nhập lại hết API key.

## Khi gặp trục trặc

- **Bấm Thay mật khẩu mà báo "Tài khoản đã có sẵn - bạn đăng nhập nhé."** Đây là lỗi của các bản trước, đã sửa. Trang đang mở còn giữ bản cũ trong bộ nhớ đệm của trình duyệt thì tải lại bằng Ctrl+F5 (máy Mac là Cmd+Shift+R) rồi làm lại theo mục C.
- **Đổi mật khẩu xong thì điện thoại (hay máy khác) đòi đăng nhập lại.** Đúng như thiết kế. Đổi mật khẩu huỷ mọi phiên cũ để người đang mượn máy bạn không dùng tiếp được; đăng nhập lại bằng mật khẩu mới là xong.
- **Gõ đúng tên và mật khẩu mà vẫn quay về màn đăng nhập (kẹt vòng đăng nhập).** Thường do cookie `secure` đang bật trong khi bạn vào qua HTTP (nhiều proxy phục vụ HTTP dạng `http://host/PORT/`). Đừng bật `NAOTA_SECURE_COOKIE` nếu không chắc HTTPS từ đầu tới cuối. Lỡ bật rồi thì gỡ biến này và khởi động lại máy chủ.
- **Bị báo "Bạn nhập sai nhiều lần quá - đợi vài phút rồi thử lại."** Bạn (hay ai đó cùng IP) đã gõ sai mật khẩu quá số lần cho phép. Chờ chừng 5 phút rồi thử lại. Khởi động lại máy chủ cũng xoá bộ đếm này.
- **Thao tác nào cũng trả 403 "host không được phép".** Bạn đang vào Naota bằng một tên miền Naota chưa biết, lúc chưa đặt mật khẩu. Thêm tên miền đó vào `NAOTA_ALLOWED_HOSTS`, hoặc nhập nó ở **Tuỳ chỉnh → ĐỊA CHỈ WEB & SSL**, hoặc đơn giản là đặt mật khẩu.
- **Thao tác nào cũng báo 403 "cross-origin request bị chặn".** Bạn đang gọi API Naota từ một trang khác (script, tiện ích, iframe của bên thứ ba). Lớp chống CSRF đang làm đúng việc của nó. Nếu đó là công cụ của chính bạn thì thêm hostname của nó vào `NAOTA_ALLOWED_HOSTS`.
- **Quên mật khẩu.** Trên Windows và Mac, thư mục cài Naota có sẵn **`reset-auth.bat`** (Windows) và **`reset-auth.command`** (Mac). Bấm đúp là mật khẩu cũ bị xoá; mở lại Naota rồi vào Tài khoản của bạn đặt mật khẩu mới. Đang đăng nhập sẵn thì vào **Tài khoản của bạn**, bấm **Không nhớ mật khẩu đang dùng?** để Naota mở đúng thư mục. Không dùng được script thì sửa hoặc xoá phần `auth` trong `settings.json` ở thư mục state (Docker: `/data/state`) rồi khởi động lại; hoặc đặt lại admin bằng `NAOTA_ADMIN_PASSWORD` sau khi đã xoá phần `auth` cũ. Xoá tay mà không đặt `NAOTA_ADMIN_PASSWORD` thì chỉ trình duyệt trên chính máy chạy Naota tạo được tài khoản mới (xem mục C).
- **Đổi máy hay khôi phục bản sao lưu xong thì mọi API key trống trơn.** Bạn chép `settings.json` mà không chép `.secret_key` đi cùng. Không có cách lấy lại: nhập lại key ở trang Chọn Models, Kênh của tôi và Tuỳ chỉnh. Lần sau nhớ mang cả hai file.
- **Đã tắt đăng nhập mà vẫn bị hỏi tài khoản.** Vì máy chủ vẫn đang công khai (hoặc `NAOTA_REQUIRE_LOGIN=1`). Ở chế độ này Naota không cho tắt hẳn đăng nhập, mà bắt tạo lại tài khoản. Muốn dùng không mật khẩu thì máy chủ phải nghe thuần localhost.

## Đọc thêm

- [Bắt đầu & thiết lập lần đầu](01-bat-dau-thiet-lap.md): dựng Naota và tạo admin lần đầu.
- [Thương hiệu & tên miền riêng](15-thuong-hieu-ten-mien.md): trỏ tên miền và bật HTTPS tự động.
- [Cấu hình .env](16-cau-hinh-env.md): các biến môi trường về bảo mật (`NAOTA_HOST`, `NAOTA_REQUIRE_LOGIN`, `NAOTA_ADMIN_USER/PASSWORD`, `NAOTA_SECURE_COOKIE`, `NAOTA_ALLOWED_HOSTS`, `NAOTA_STATE_DIR`).
- [Plugins](20-plugins.md): vì sao plugin bạn tự cài phải bật riêng bằng biến môi trường.
- [Naota CLI (terminal)](24-cli-terminal.md): dùng token API để gọi Naota từ máy khác.
- [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md): các lỗi hay gặp khác.
