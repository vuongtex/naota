# Chuyên đề: HTTP, phiên đăng nhập và xác thực

## Đọc khi

Repo có máy chủ HTTP, cookie phiên, đăng nhập bằng mật khẩu, OAuth, OpenID Connect, SAML, mã một
lần (OTP), passkey, khoá API, hoặc chứng chỉ máy khách (mTLS).

## Luật riêng

- Nhiều lỗi ở đây phụ thuộc vào proxy, CDN, bộ cân bằng tải đứng trước ứng dụng. Cấu hình của chúng
  không có trong repo thì kết luận là `unproven`, ghi đúng hành vi proxy cần biết.
- Chỉ thử với máy khách và máy chủ cục bộ trong hộp cát, tài khoản giả, nhà cấp danh tính giả.
  Không gửi yêu cầu lạ tới nhà cấp danh tính hay CDN thật.

## Chỗ hay hỏng

### Khung HTTP và bộ đệm
- Hai tầng đọc cùng một yêu cầu khác nhau: `Content-Length` và `Transfer-Encoding` cùng có, header
  trùng tên, đường dẫn có `%2f`, `;`, `//`, chữ hoa. Tầng trước cho qua, tầng sau hiểu thành route khác.
- Bộ đệm lưu trang riêng tư: phản hồi có dữ liệu người dùng mà thiếu `Cache-Control: private` hay
  `no-store`; khoá bộ đệm bỏ qua header hay cookie quyết định nội dung; đuôi `.css` giả để lừa bộ đệm.
- Dữ liệu người dùng lọt vào header phản hồi mà không lọc xuống dòng (`\r\n`), thêm được header
  hay tách phản hồi. Đầu vào không nằm trong khoá bộ đệm (header lạ, tham số bị bỏ qua) mà vẫn đổi
  nội dung trả về: một người làm bẩn được bản lưu mà mọi người khác nhận (cache poisoning).
- Tin header do máy khách đặt: `X-Forwarded-For`, `X-Forwarded-Host`, `Host` dùng để dựng link đặt
  lại mật khẩu, quyết định IP tin cậy, hay chọn tenant.

### Phiên trên trình duyệt
- Cookie phiên thiếu `HttpOnly`, `Secure`, `SameSite` phù hợp; phạm vi `Domain` quá rộng cho phép
  tên miền con đặt hay đọc cookie.
- Không đổi mã phiên sau khi đăng nhập (cố định phiên); đăng xuất không huỷ phiên ở máy chủ; đổi mật
  khẩu không huỷ các phiên khác.
- Hành động đổi dữ liệu mà không có token chống CSRF hay kiểm `Origin`; CORS phản chiếu origin kèm
  `Allow-Credentials`.

### Danh tính liên kết (OAuth, OIDC, SAML)
- Không kiểm `state` (CSRF đăng nhập) hay `nonce`; `redirect_uri` so khớp lỏng (tiền tố, tên miền
  con, ký tự đặc biệt); luồng ngầm (implicit) để lộ token trong URL.
- Token ID không kiểm chữ ký, `iss`, `aud`, `exp`; tin `email` mà không xem `email_verified`; nối tài
  khoản theo email giữa các nhà cấp khác nhau khiến chiếm được tài khoản.
- SAML: kiểm chữ ký một phần tài liệu nhưng đọc dữ liệu từ phần khác (bọc chữ ký); chấp nhận phản hồi
  không ký; XML cho phép thực thể ngoài.
- Thiếu PKCE (bắt buộc ở ứng dụng công khai, nên có cả ở ứng dụng có bí mật); mã uỷ quyền dùng
  lại được.
- JWT nói chung (không riêng token ID): xem `authn-bypass` trong
  [ATTACK-CLASSES.md](ATTACK-CLASSES.md), nhất là `kid`/`jku`/`x5u` và `aud`.

### Xác thực nhiều bước và đổi trạng thái tài khoản
- Bước hai (OTP, passkey) kiểm ở giao diện nhưng API sau bước một đã cấp phiên đầy đủ.
- OTP đoán được: không giới hạn số lần thử, không hết hạn, so sánh không đều thời gian, dùng lại được.
- Luồng quên mật khẩu: token đoán được, không hết hạn, không gắn với tài khoản, link dựng từ `Host`.
- Đổi email, đổi số điện thoại, thêm passkey mà không đòi xác minh lại; khôi phục tài khoản bỏ qua
  bước hai.

### Passkey, WebAuthn
- Không kiểm `challenge` dùng một lần, `rpId`, `origin`, cờ xác minh người dùng (UV) khi luật đòi;
  không gắn khoá với đúng tài khoản (`userHandle`, id khoá) nên khoá của người này đăng nhập được
  vào người kia.

### Khoá API và mTLS
- Khoá lưu dạng thô, so sánh bằng `==`, không giới hạn phạm vi, không thu hồi được, lộ trong log.
- Khoá của tenant A dùng được cho tài nguyên tenant B vì chỉ kiểm "khoá hợp lệ".
- mTLS: proxy chấm dứt TLS rồi chuyển danh tính qua header mà ứng dụng nhận từ cả nguồn khác; chỉ
  kiểm chứng chỉ do CA tin cậy cấp mà không kiểm chủ thể.

## Trước khi báo lỗi

- Chỉ ra **tài khoản hay phiên nào** bị chiếm hoặc vượt, không chỉ "cấu hình chưa chuẩn".
- Lỗi khung HTTP cần hai tầng đọc khác nhau **cùng có trong repo** (hoặc phiên bản phần mềm proxy ghi
  rõ trong repo). Thiếu một tầng thì `unproven`.
- Thiếu cờ cookie hay header bảo mật chỉ là lỗi khi chỉ ra được đường tấn công cụ thể nhờ nó.
- Với OAuth, OIDC, SAML: ghi rõ bên nào kiểm gì; thư viện có thể đã kiểm thay, đọc cấu hình thư viện
  trước khi kết luận.
