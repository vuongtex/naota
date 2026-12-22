# Thương hiệu & tên miền riêng

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/15-branding-and-domains.md)*

Trang này chỉ hai việc: thay logo, ảnh đại diện của Naota bằng ảnh của bạn, và trỏ một tên miền riêng (ví dụ `naota.tencuaban.com`) vào Naota để chạy qua HTTPS. Cả hai đều làm ở **Tuỳ chỉnh → Cơ bản**.

## Hai tính năng này là gì

- **Ảnh đại diện (logo, avatar):** thay ảnh NAOTA mặc định bằng ảnh của bạn. Ảnh mới hiện ngay ở góc trên bên trái, ở thanh bên, ở màn hình đăng nhập, ở cửa sổ chào mừng, và làm luôn biểu tượng tab trình duyệt (favicon).
- **Tên miền riêng (HTTPS):** thay vì mở Naota bằng địa chỉ IP kèm cổng (kiểu `http://12.34.56.78:7777`), bạn dùng một tên miền dễ nhớ, có khoá an toàn HTTPS. Naota tự xin chứng chỉ HTTPS (cơ chế On-Demand TLS qua Caddy), và có nút **Mở SSL** để xin chứng chỉ ngay thay vì ngồi đợi.

Điều cần biết ngay từ đầu: phần **Tên miền riêng** chỉ chạy khi bạn deploy Naota bằng Docker trên VPS và đã mở cổng 80/443. Chạy Naota trên máy cá nhân (Windows, macOS) thì dùng mục **VÀO TỪ NƠI KHÁC** ngay bên dưới: Naota tự dựng Cloudflare Tunnel, có HTTPS và cả tên miền riêng mà không cần VPS. Xem [Truy cập từ xa trên máy Windows hoặc macOS](#truy-cập-từ-xa-trên-máy-windows-hoặc-macos). Chi tiết deploy xem [Cấu hình .env](16-cau-hinh-env.md) và file `DEPLOY.md` trong thư mục dự án.

## Mở ở đâu

Cả hai tính năng nằm ở **Tuỳ chỉnh → Cơ bản**. Tab Cơ bản có hai ô:

- Ô **HÌNH ĐẠI DIỆN**: ảnh xem trước, nút **Chọn ảnh** và nút **Về ảnh mặc định**.
- Ô **ĐỊA CHỈ WEB & SSL**: ô nhập (chữ mờ ghi "Ví dụ: naota.tencuaban.com"), nút **Lưu rồi kiểm**, hai nhãn trạng thái DNS và SSL, hai nút **Mở SSL** và **Kiểm lại**, và một wizard ba bước tự đổi nội dung theo đúng môi trường VPS hay Hostinger.

Mỗi lần mở Tuỳ chỉnh, Naota tự nạp lại giá trị đang dùng, kiểm DNS và HTTPS, rồi chỉ ra đúng bước tiếp theo.

## Đổi logo, ảnh đại diện

1. Vào **Tuỳ chỉnh → Cơ bản**, kéo tới ô **HÌNH ĐẠI DIỆN**.
2. Bấm **Chọn ảnh**. Cửa sổ chọn file của máy hiện ra.
3. Chọn một file ảnh: PNG, JPG, WEBP hoặc GIF, tối đa 5MB.
4. Chọn xong, Naota hiện **Đang gửi ảnh lên…**, rồi **Ảnh mới đã được dùng** khi xong. Ảnh mới thay ngay ở mọi chỗ (góc trên, thanh bên, màn đăng nhập, ô xem trước), không phải tải lại trang.

Riêng biểu tượng tab trình duyệt (favicon) đổi chậm hơn một chút: Naota phục vụ nó với bộ nhớ đệm 5 phút, mà trình duyệt cũng giữ biểu tượng rất lâu. Muốn thấy ngay thì mở lại tab, hoặc tải lại trang bỏ qua cache.

### Quay về ảnh mặc định

1. Trong ô **HÌNH ĐẠI DIỆN**, bấm **Về ảnh mặc định**.
2. Naota hiện **Đang trả về như cũ…** rồi **Đã quay lại ảnh mặc định.** Logo trở lại ảnh gốc của hệ thống.

### Các dòng báo về ảnh

- **Đang dùng ảnh riêng của bạn.**: bạn đã tải ảnh riêng lên và Naota đang dùng nó.
- **Đang dùng ảnh có sẵn.**: chưa tải ảnh riêng, hoặc đã quay về mặc định.
- **Đang gửi ảnh lên…**: đang gửi ảnh lên máy chủ.
- **Ảnh mới đã được dùng**: ảnh mới đã được nhận và áp dụng.
- **Đang trả về như cũ…**: đang gỡ ảnh riêng.
- **Đã quay lại ảnh mặc định.**: đã gỡ xong, đang dùng lại ảnh gốc.
- **Chưa tải lên được**: máy chủ từ chối file (sai định dạng, quá lớn hoặc rỗng). Khi máy chủ có gửi kèm lý do thì lý do hiện thay cho dòng này.
- **Mạng lỗi lúc đang tải lên**: mất kết nối giữa chừng, hãy thử lại.
- **Chưa lấy lại được**: chưa gỡ được ảnh riêng, hãy thử lại.

## Trỏ tên miền riêng và bật HTTPS

Phần này coi như bạn đã deploy Naota bằng Docker trên VPS, đã bật Caddy (On-Demand TLS) và mở cổng 80/443. Chưa có thì làm phần deploy trước theo `DEPLOY.md`.

### Bước A: gõ tên miền và lưu

1. Vào **Tuỳ chỉnh → Cơ bản**, kéo tới ô **ĐỊA CHỈ WEB & SSL**.
2. Gõ tên miền (hay tên miền con) bạn muốn dùng vào ô, ví dụ `naota.tencuaban.com`. Không cần gõ `https://`; lỡ gõ thì Naota tự bỏ.
3. Bấm **Lưu rồi kiểm** (hoặc nhấn Enter trong ô). Naota hiện **Đang lưu rồi kiểm…**, lưu tên miền, rồi tự kiểm DNS, SSL và vẽ wizard ba bước ngay trên màn hình.
4. Tên miền sai định dạng thì Naota báo **Tên miền không hợp lệ (vd: naota.tencuaban.com)**. Sửa lại rồi lưu tiếp.

Muốn **bỏ** tên miền: xoá trống ô rồi bấm **Lưu rồi kiểm**. Naota báo **Đã bỏ tên miền.** và ẩn phần hướng dẫn.

### Bước B: tạo bản ghi DNS

Lưu xong (hoặc khi bấm **Kiểm lại**), wizard hiện bước **2. Trỏ DNS về máy chủ VPS**, kèm bản ghi cần tạo và nút **Chép bản ghi**. Bản ghi được viết gọn trên một dòng `A · <tên miền> · <IP máy chủ>`.

1. Vào trang quản lý tên miền ở nơi bạn mua domain và tạo một bản ghi:
   - **Loại (Type)**: A.
   - **Tên (Name/Host)**: tên miền bạn vừa nhập, ví dụ `naota.tencuaban.com`.
   - **Trỏ tới (Value/Points to)**: địa chỉ IP của VPS. Naota tự dò và điền sẵn IP này trong wizard.
2. Đợi DNS cập nhật (vài phút tới vài giờ), rồi bấm **Kiểm lại**. DNS đúng thì bước 2 có dấu ✓, và dòng mô tả đổi thành "Bản ghi A đã trỏ về đúng IP máy chủ."

### Bước C: xin chứng chỉ bằng nút Bật SSL

Bước 2 đã ✓ thì wizard hiện bước **3. Mở HTTPS** với dòng "Chờ DNS chạy đúng đã, rồi nhấn Mở SSL. Naota tự đi lấy chứng chỉ."

1. Bấm **Mở SSL**. Naota hiện **SSL đang được bật, Naota đang lấy chứng chỉ… (khoảng 10 giây)**.
2. Máy chủ ghi nhận việc bật SSL, rồi tự mở `https://<tên miền>/health` từ chính nó. Chính lần gọi này buộc Caddy đi xin chứng chỉ lần đầu, nên bạn không phải tự mở trình duyệt.
3. Xong, Naota kiểm lại và cập nhật các nhãn. Chứng chỉ đã chạy thì dòng trạng thái ghi **HTTPS đang chạy cho `<tên miền>`.**, nút đổi thành **Bật lại**, và wizard hiện thêm liên kết **Mở https://`<tên miền>` ↗**.
4. Chưa lên thì Naota nói rõ lý do. Nếu bạn chạy bản Docker mà chưa bật lớp HTTPS, Naota thêm câu **"Chạy trên VPS: docker compose -f docker-compose.yml -f docker-compose.https.yml up -d"**.

Nút **Kiểm lại** bấm lúc nào cũng được: nó chỉ đọc trạng thái (hiện **Đang kiểm…** rồi vẽ lại nhãn), không đụng tới chứng chỉ.

Trên Hostinger, nút **Mở SSL** bị ẩn, vì Traefik của hPanel mới là bên cấp chứng chỉ. Xem phần Hostinger bên dưới.

## Truy cập từ xa trên máy Windows hoặc macOS

Mục **VÀO TỪ NƠI KHÁC** (trong Tuỳ chỉnh, ngay dưới ĐỊA CHỈ WEB & SSL) mở Naota ra Internet qua **Cloudflare Tunnel** (hoặc riêng tư qua **Tailscale**, xem Cách 3), mà không cần VPS, không mở cổng modem, không gõ lệnh. Naota tự tải `cloudflared` (công cụ chính thức, miễn phí của Cloudflare) đúng bản cho máy (Windows x64/ARM, macOS Intel/Apple Silicon, Linux), chạy nó cùng Naota, và tự nối lại khi rớt mạng. Có HTTPS nên micro và giọng nói dùng được trên điện thoại.

**Phải đặt mật khẩu đăng nhập trước** (mục Thông tin đăng nhập). Khi tunnel đang bật, Naota luôn đòi đăng nhập và không cho tắt đăng nhập. Mật khẩu bị xoá (ví dụ do chạy `reset-auth`) thì tunnel tự dừng trong vài giây.

### Cách 1: Link nhanh, không cần tài khoản

1. Chọn **Link ngay** rồi bấm **Mở truy cập từ xa**.
2. Lần đầu, Naota tải `cloudflared` (khoảng 40 MB), rồi hiện link dạng `https://ba-tu-ngau-nhien.trycloudflare.com`.
3. Mở link này trên điện thoại và đăng nhập bằng mật khẩu.

Link này **đổi mỗi lần Naota khởi động lại**, nên hợp để thử hoặc dùng tạm.

### Cách 2: Tên miền riêng, link không đổi

Bạn cần một tài khoản Cloudflare (miễn phí) và một tên miền đang để DNS ở Cloudflare.

1. Mở [one.dash.cloudflare.com](https://one.dash.cloudflare.com), vào mục **Networks**, chọn **Tunnels**, bấm **Create a tunnel**, chọn **Cloudflared**, rồi đặt một cái tên.
2. Ở bước cài connector, bấm chép dòng lệnh (bản Windows hay Mac đều được). **Không phải chạy lệnh đó**, chỉ cần dán nguyên dòng vào ô **Mã tunnel Cloudflare** trong Naota. Naota tự tách token ra.
3. Sang bước **Public Hostname**: chọn tên miền con (ví dụ `naota.tencuaban.com`), mục Service chọn **HTTP**, ô URL điền địa chỉ dịch vụ mà Naota hiện (mặc định `127.0.0.1:7777`, có nút chép).
4. Quay lại Naota, chọn **Web riêng**, bấm **Mở truy cập từ xa**. Khi trạng thái là **Đang hoạt động**, Naota đọc tên miền bạn vừa đặt và hiện link `https://naota.tencuaban.com`.

Token được mã hoá khi lưu, không bao giờ gửi ngược ra trình duyệt, và được đưa cho `cloudflared` qua biến môi trường chứ không nằm trên dòng lệnh.

### Cách 3: Tailscale, riêng tư cho máy của bạn

Hợp khi chỉ mình bạn dùng: link không lộ ra Internet, chỉ máy đã cài Tailscale và đăng nhập cùng tài khoản mới mở được. Naota không tự cài Tailscale (vì cần quyền hệ thống và đăng nhập tài khoản), nhưng lo phần còn lại.

1. Cài [Tailscale](https://tailscale.com/download) trên máy chạy Naota và trên điện thoại, đăng nhập cùng một tài khoản.
2. Trong Naota chọn **Tailscale**, bấm **Mở truy cập từ xa**. Naota tự chạy `tailscale serve`, bạn không phải gõ lệnh.
3. Lần đầu, Tailscale có thể đòi bật HTTPS cho mạng của bạn. Naota hiện link **Mở trang để bật HTTPS**, bấm vào rồi bấm **Enable**. Naota tự thử lại.
4. Trên điện thoại đang bật Tailscale, mở link `https://ten-may.ten-mang.ts.net`.

Link Tailscale vẫn chạy khi Naota khởi động lại. Bấm **Ngừng** thì Naota gỡ đúng phần nó đã thêm, không đụng các cấu hình Tailscale khác của bạn. Người ngoài mạng Tailscale của bạn không mở được link này, nên nó không dùng được cho link chia sẻ hay webhook từ dịch vụ bên ngoài; những việc đó dùng Cách 1 hoặc Cách 2.

### Mấy điều nên biết

- Máy tắt hay ngủ thì link cũng tắt. Muốn mở cả ngày đêm, hãy tắt chế độ Sleep (Windows) hoặc bật "Prevent automatic sleeping" (macOS).
- Lần trước bạn để tunnel bật thì Naota bật lại nó sau khi khởi động lại hoặc cập nhật.
- Naota báo Cloudflare đang trỏ tới một địa chỉ khác thì sửa URL dịch vụ trong Public Hostname cho đúng địa chỉ Naota hiện.
- Bản Docker trên VPS vẫn dùng được cách cũ (`docker compose --profile tunnel`) trong `DEPLOY.md`.

## Tra nhanh nút và trạng thái

Ngay dưới ô nhập tên miền có hai nhãn.

Nhãn DNS:

- **DNS: đang xem xét**: chưa có kết quả (vừa mở trang).
- **DNS: trỏ đúng rồi**: bản ghi A khớp với IP máy chủ.
- **DNS: sai IP (`<ip>`)**: có bản ghi nhưng trỏ về IP khác, IP thật ghi trong ngoặc.
- **DNS: chưa trỏ về**: không tìm được bản ghi nào cho tên miền.

Nhãn SSL:

- **SSL: đang được kiểm tra**: chưa có kết quả.
- **SSL: đã bật**: HTTPS đã chạy thật cho tên miền.
- **SSL: do Hostinger lo**: đang deploy trên Hostinger, chứng chỉ do Traefik của hPanel lo.
- **SSL: chờ cấp**: bạn đã bật SSL nhưng chứng chỉ chưa chạy.
- **SSL: chưa bật**: chưa bật SSL cho tên miền này.

Các nút:

- **Lưu rồi kiểm**: lưu tên miền vào Naota rồi tự kiểm DNS và SSL.
- **Mở SSL**: ghi nhận việc bật SSL và buộc Caddy xin chứng chỉ ngay.
- **Bật lại**: vẫn là nút trên, đổi tên khi HTTPS đã chạy; bấm để xin lại chứng chỉ.
- **Kiểm lại**: chỉ đọc trạng thái DNS, SSL, không đụng tới chứng chỉ.
- **Chép bản ghi**: chép dòng `A · <tên miền> · <IP>` vào bộ nhớ tạm (nút đổi thành "Chép rồi ✓" khoảng 1 giây).
- **Chép biến**: chỉ có ở wizard Hostinger, chép dòng `DOMAIN_NAME=<tên miền>`.

Dòng trạng thái ở cuối ô có thể là:

- **Chưa có tên miền nào.**: chưa lưu tên miền nào. Gõ tên miền rồi bấm Lưu rồi kiểm.
- **Đang lưu rồi kiểm… / Đang kiểm…**: đang chạy, đợi chút. Không phải làm gì.
- **Lưu xong. Đang kiểm DNS/SSL…**: đã ghi tên miền, đang tra DNS. Đợi kết quả.
- **Đã bỏ tên miền.**: bạn vừa lưu ô trống. Không phải làm gì.
- **HTTPS đang chạy cho `<tên miền>`.**: đã xong, không phải làm gì thêm.
- **Bạn đang mở qua HTTPS**: bạn đang vào chính tên miền đó bằng HTTPS. Đã xong.
- **Chứng chỉ chưa hợp lệ - DNS chưa trỏ đúng hoặc chứng chỉ chưa cấp xong**: kết nối được nhưng chứng chỉ chưa dùng được. Xem nhãn DNS; DNS đúng rồi thì đợi thêm rồi bấm Mở SSL lần nữa.
- **Không kết nối được cổng 443 - Caddy/HTTPS chưa chạy, hoặc cổng 80/443 bị proxy khác chiếm**: không có gì trả lời ở cổng 443. Bật lớp HTTPS theo lệnh Naota gợi ý, và xem cổng 80/443 có bị dịch vụ khác chiếm không.
- **Đã lưu trong Naota; còn bước đặt DOMAIN_NAME và Redeploy trên Hostinger.**: trên Hostinger, route Traefik chưa khớp tên miền. Làm bước 3 của wizard Hostinger.
- **Nhập tên miền rồi lưu lại trước đã.**: bạn bấm Mở SSL khi ô tên miền còn trống. Gõ tên miền rồi lưu.
- **Tên miền không hợp lệ (vd: naota.tencuaban.com)**: chuỗi gõ vào không đúng dạng tên miền. Bỏ khoảng trắng, bỏ đường dẫn phía sau, gõ dạng `ten.tencuaban.com`.
- **Chưa bật được SSL**: máy chủ từ chối bật. Đọc dòng lý do đi kèm.
- **Chưa kiểm được (mạng bị lỗi).**: trình duyệt không gọi được máy chủ. Thử lại sau ít phút.
- **Mạng bị lỗi lúc lưu / Mạng bị lỗi lúc bật SSL**: mất kết nối giữa chừng. Thử lại.

## Về Caddy và On-Demand TLS

- Naota dùng Caddy để tự xin và tự gia hạn chứng chỉ HTTPS (Let's Encrypt) theo cơ chế On-Demand TLS. Bạn không phải tự cài chứng chỉ.
- Để chống lạm dụng, trước khi cấp chứng chỉ Caddy hỏi Naota (qua cổng gác nội bộ `/tls-check`), và chỉ cấp cho đúng tên miền bạn đã nhập trong app. Người lạ trỏ DNS bừa vào IP máy chủ cũng không ép được máy chủ xin chứng chỉ lung tung.
- Đổi hay bỏ tên miền trên VPS dùng Caddy thì chỉ cần sửa trong ô **ĐỊA CHỈ WEB & SSL**, bấm **Lưu rồi kiểm**, rồi **Mở SSL** cho tên miền mới. Hostinger thì phải Redeploy khi đổi route Traefik.
- Bật Caddy (chạy lệnh `docker compose ... up -d` với file cấu hình HTTPS) và mở cổng 80/443 là bước dựng hạ tầng, nằm ngoài giao diện này. Hướng dẫn deploy chi tiết có trong `DEPLOY.md` của dự án.
- Khi bạn vào Naota bằng đúng tên miền riêng qua HTTPS, máy chủ tự đánh dấu cookie đăng nhập là `secure`, khỏi phải tự đặt `NAOTA_SECURE_COOKIE`. Xem [Bảo mật & tài khoản](14-bao-mat-tai-khoan.md).

## Deploy trên Hostinger thì làm khác

> 🛒 Chưa có VPS Hostinger? [Đăng ký tại đây](https://www.hostinger.com?REFERRALCODE=VUONGTEX).

VPS Hostinger cài sẵn reverse proxy Traefik để lo SSL, và cổng 80/443 đã bị Traefik dùng. Naota vẫn cho nhập tên miền, kiểm DNS và tạo sẵn biến cần dùng ngay trên màn hình, nhưng container không có quyền sửa route Traefik của hPanel. Vì vậy nút **Mở SSL** bị ẩn, nhãn SSL ghi **SSL: do Hostinger lo**, và bước 3 của wizard đổi thành **3. Bật route HTTPS bên Hostinger**:

1. Trỏ DNS bằng bản ghi `A  <tên miền của bạn> → <IP VPS Hostinger>`.
2. Deploy bằng file compose có sẵn nhãn Traefik cho Hostinger, tức `docker-compose.hostinger.yml` (Docker Manager → Compose → URL).
3. Bấm **Chép biến** trong wizard, đặt `DOMAIN_NAME=<tên miền của bạn>` trong Docker Manager rồi bấm **Redeploy**. Wizard hiện luôn route Traefik đang có để bạn so.
4. Mở `https://<tên miền>`. Traefik tự xin chứng chỉ lần đầu. Không còn phải vào bằng `:7777`.

Nếu cố bấm Bật SSL trên Hostinger (ví dụ qua API), Naota từ chối và nói rõ: Hostinger quản lý HTTPS bằng Traefik, hãy đặt `DOMAIN_NAME` trong Docker Manager rồi Redeploy.

Redeploy xong, quay lại Tuỳ chỉnh và bấm **Kiểm lại**. Chi tiết và cách xử lý sự cố xem phần "Tên miền + HTTPS trên Hostinger" trong `DEPLOY.md`; hai link tài liệu cũng nằm ngay dưới ô tên miền.

### Nhãn SSL cho biết gì

Mỗi lần Kiểm tra lại, Naota tự mở `https://<tên miền>` từ chính máy chủ, xem ai trả lời, rồi ghi đúng bước đang hỏng lên nhãn:

- **SSL: đã bật**: đã xong, mở link là vào được.
- **SSL: Hostinger chưa nhận tên miền này**: DNS đã tới VPS nhưng Traefik chưa có đường cho tên miền này. Dòng `traefik...rule=Host(...)` của dự án vẫn là tên cũ. Đặt `DOMAIN_NAME` đúng tên miền (hoặc sửa thẳng dòng `Host` trong YAML) rồi **Redeploy**. Đây là ca hay gặp nhất: đã nhập tên miền trong Naota và trỏ DNS, nhưng chưa Redeploy với tên miền mới.
- **SSL: chứng chỉ chưa được cấp, đang chờ**: đường đã thông tới Naota, Let's Encrypt chưa cấp xong. Đợi vài phút rồi Kiểm lại.
- **SSL: proxy không gọi được Naota**: Traefik báo 502. Xem container Naota có đang chạy không.
- **SSL: tên miền đang mở ra trang khác**: tên miền đang trỏ vào một trang khác hay một bản Naota khác (ví dụ stack thứ hai trên cùng VPS).
- **SSL: cổng 443 không vào được**: cổng HTTPS của VPS không có gì trả lời.

Sửa thẳng dòng `Host(...)` trong YAML thay vì đặt `DOMAIN_NAME` cũng được; khi tên miền đã chạy HTTPS, Naota thôi báo "còn bước Redeploy".

## Giao diện riêng cho người vận hành (CSS)

Ai triển khai Naota cho khách dưới tên mình (white-label) có thể đặt file `theme.css` vào thư mục `branding/` trong thư mục dữ liệu của Naota (cạnh logo đã tải lên; trên Docker là `/data/state/branding/theme.css`). Có file này thì mọi trang dashboard tải nó SAU các file CSS gốc, nên nó đè được màu, font, bo góc. File nằm ngoài mã nguồn nên còn nguyên qua mọi lần cập nhật. Xoá file là về giao diện gốc. Tối đa 512 KB.

- **Màu ở chế độ sáng:** biến màu của chế độ sáng được khai trong `:root[data-theme="light"]`, mạnh hơn `:root`. Muốn đổi màu cho cả hai chế độ thì khai cả hai khối, ví dụ `:root{--accent:#e4572e}` và `:root[data-theme="light"]{--accent:#e4572e}`.
- **Chế độ mặc định:** thêm dòng `/* naota-default-mode: light */` (hoặc `dark`, `auto`) trong 4 KB đầu file để chọn sáng hay tối cho thiết bị chưa từng tự chọn. Người dùng đã tự chọn thì giữ lựa chọn của họ.

## Mấy mẹo nhỏ

- Logo nên là ảnh vuông (tỉ lệ 1:1) để không bị cắt méo, vì Naota hiện logo trong khung vuông bo góc.
- Tải ảnh mới mà có chỗ vẫn còn ảnh cũ thì đợi khoảng 1 phút hoặc tải lại trang. Ảnh logo có bộ nhớ đệm ngắn (favicon lâu hơn, khoảng 5 phút).
- Chưa có VPS hay tên miền riêng mà vẫn muốn vào từ xa có HTTPS thì dùng mục **VÀO TỪ NƠI KHÁC** (xem phần trên).
- Dùng đúng bản ghi loại **A** (trỏ theo IPv4). Đừng dùng CNAME cho tên miền này nếu không hiểu rõ hệ quả.
- Đừng bấm **Mở SSL** liên tục khi DNS chưa đúng. Mỗi lần bấm là một lần Naota buộc Caddy đi xin chứng chỉ; xin hỏng nhiều lần sẽ chạm giới hạn của Let's Encrypt.

## Khi gặp trục trặc

- **Bấm Lưu báo "Tên miền không hợp lệ":** xem lại chính tả, không có khoảng trắng, không kèm đường dẫn phía sau. Dạng đúng là `tên.tencuaban.com`.
- **Đã tạo bản ghi A mà nhãn vẫn ghi "DNS: chưa trỏ về":** DNS cần thời gian cập nhật. Đợi thêm vài phút tới vài giờ rồi bấm **Kiểm lại**.
- **Nhãn ghi "DNS: sai IP (...)":** IP trong bản ghi A khác IP máy chủ Naota. Chép đúng IP Naota hiện ở bước 2 của wizard và sửa lại bản ghi A.
- **DNS đã đúng mà bấm Bật SSL báo "Không kết nối được cổng 443":** lớp HTTPS chưa chạy. Trên VPS Docker, chạy đúng lệnh Naota gợi ý (`docker compose -f docker-compose.yml -f docker-compose.https.yml up -d`) rồi bấm lại, và xem cổng 80/443 đã mở, không bị proxy khác chiếm.
- **Bấm Bật SSL báo "Chứng chỉ chưa hợp lệ":** hay gặp khi DNS mới đúng, Caddy chưa cấp xong. Chờ một hai phút rồi bấm lại.
- **Không thấy nút Bật SSL:** bạn đang chạy trên Hostinger. Naota ẩn nút này vì chỉ Traefik của hPanel cấp được chứng chỉ; làm theo wizard Hostinger ở trên.
- **Tải ảnh báo lỗi định dạng hoặc quá lớn:** chỉ dùng PNG, JPG, WEBP hoặc GIF, dưới 5MB.
- **Ô Tên miền không chạy như mong đợi trên máy cá nhân:** đây là tính năng cho bản Docker trên VPS có cổng 80/443. Trên máy cá nhân, phần tên miền và HTTPS này không bật lên.

## Đọc thêm

- Thiết lập lần đầu: [Bắt đầu & thiết lập lần đầu](01-bat-dau-thiet-lap.md).
- Mật khẩu, 2FA: [Bảo mật & tài khoản](14-bao-mat-tai-khoan.md).
- Biến môi trường: [Cấu hình .env](16-cau-hinh-env.md).
- Lỗi hay gặp: [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md).
