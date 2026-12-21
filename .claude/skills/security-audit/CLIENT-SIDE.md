# Chuyên đề: Mã chạy trong trình duyệt

## Đọc khi

Repo có giao diện web (JavaScript, TypeScript, framework giao diện), tiện ích trình duyệt, service
worker, trang nhúng iframe, hoặc dùng `postMessage`, `localStorage`, IndexedDB.

## Luật riêng

- Kẻ tấn công ở đây thường là **một trang khác** hoặc **một người dùng khác** đưa dữ liệu vào trang
  của nạn nhân. Người tự chèn script vào trình duyệt của chính mình không phải lỗi.
- Chính sách bảo mật nội dung (CSP) và header do máy chủ hay CDN đặt. Không thấy trong repo thì không
  dựa vào nó để kết luận "an toàn" hay "không an toàn".
- Thử bằng trình duyệt không giao diện chạy trong hộp cát, trang cục bộ, không mạng ra ngoài.

## Chỗ hay hỏng

### DOM và dữ liệu đưa vào trang
- Ghi dữ liệu bằng `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`,
  `dangerouslySetInnerHTML`, `v-html`, `[innerHTML]`, hay tự thoát ký tự sai ngữ cảnh (thoát HTML
  nhưng đặt vào thuộc tính, URL hay script).
- Nguồn nguy hiểm: `location.hash`, `location.search`, `document.referrer`, `window.name`, dữ liệu
  từ API do người khác viết, tin `postMessage`.
- `href`, `src`, `action` nhận `javascript:` (hay `data:` trong `iframe`, `object`; trình duyệt mới
  đã chặn mở `data:` ở cửa sổ chính); template phía máy khách biên dịch chuỗi của
  người dùng; thư viện làm sạch HTML cấu hình cho phép thẻ nguy hiểm.
- DOM clobbering: HTML do người dùng đưa (đã qua làm sạch) có `id` hay `name` trùng biến toàn cục,
  làm mã sau đó đọc nhầm phần tử thay cho cấu hình.
- Ô nhiễm prototype: gộp object sâu từ JSON hay query (`__proto__`, `constructor.prototype`) làm đổi
  cờ cấu hình hay đường đi của mã sau đó.

### Tin nhắn giữa cửa sổ và yêu cầu mạng
- Nghe `message` mà không kiểm `event.origin` hoặc kiểm bằng `includes`, `startsWith`, regex lỏng.
- Gửi `postMessage(dữ liệu, '*')` kèm token hay dữ liệu riêng.
- Gọi API bằng URL ghép từ tham số trang, gửi kèm cookie hay token tới đích do kẻ tấn công chọn.
- JSONP; `window.open()` tới trang ngoài mà không có `noopener`, hay link ghi `rel="opener"`, để trang
  ngoài đổi được địa chỉ của trang gốc (link `target=_blank` thường đã mặc định `noopener`).

### Service worker và bộ nhớ trình duyệt
- Service worker đăng ký từ đường dẫn mà người dùng tải file lên được; phạm vi quá rộng.
- Bộ đệm của service worker trả lại trang riêng tư cho người dùng sau khi đổi tài khoản, hoặc lưu
  phản hồi lỗi chứa dữ liệu người khác.
- Token, dữ liệu nhạy cảm trong `localStorage` (script chèn được là lấy được); không xoá khi đăng xuất.

### Rò rỉ giữa các trang
- Trạng thái đăng nhập hay dữ liệu đoán được từ trang khác qua thời gian tải, số khung, kích thước
  phản hồi, lỗi tải tài nguyên (XS-Leak), khi thiếu cách ly (`Cross-Origin-Opener-Policy`, cookie
  `SameSite`).

### Lừa nhấn và điều hướng
- Trang làm hành động quan trọng bằng một cú nhấn mà nhúng được trong iframe của trang lạ (thiếu
  `frame-ancestors` hay `X-Frame-Options`, nếu header nằm trong repo).
- Chuyển hướng phía máy khách theo tham số không giới hạn đích, dùng để đánh cắp token hay lừa đảo.

## Trước khi báo lỗi

- Chỉ ra **ai** đưa dữ liệu vào và **trang của ai** chạy nó. Có dữ liệu chạy được trong DOM là bằng
  chứng; một chuỗi lạ hiện lên dạng chữ thì không.
- Dùng dấu hiệu vô hại để chứng minh (một phần tử có id riêng), không dùng mã lấy cookie.
- Framework có tự thoát ký tự không? Kiểm đúng phiên bản và cách dùng trước khi kết luận.
