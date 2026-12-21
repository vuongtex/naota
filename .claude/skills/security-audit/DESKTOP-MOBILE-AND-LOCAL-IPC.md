# Chuyên đề: Ứng dụng máy tính, điện thoại và giao tiếp cục bộ

## Đọc khi

Repo là ứng dụng Electron, Tauri, ứng dụng gốc trên Windows, macOS, Linux, Android, iOS; có webview,
link sâu (deep link), máy chủ cục bộ nghe trên 127.0.0.1, ống có tên (named pipe), socket Unix,
dịch vụ chạy quyền cao.

## Luật riêng

- Kẻ tấn công thường là: một trang web nạn nhân mở, một ứng dụng khác trên cùng máy với quyền thấp
  hơn, hoặc một file nạn nhân mở. Ghi rõ là ai.
- Chạy ứng dụng trong máy ảo hay trình giả lập không có mạng, không dữ liệu thật.

## Chỗ hay hỏng

### Link sâu và điều hướng
- Link sâu (`myapp://...`) mở hành động nhạy cảm mà không hỏi lại người dùng.
- Tham số của link sâu đi thẳng vào đường dẫn file, lệnh, URL tải trong webview.
- Luồng OAuth trên ứng dụng dùng link sâu mà ứng dụng khác đăng ký trùng được, cướp mã uỷ quyền.

### Webview và cầu nối gốc
- Electron: `nodeIntegration` bật, `contextIsolation` tắt, `sandbox` tắt, preload phơi hàm mạnh ra
  trang; trang ngoài tải vào cửa sổ có cầu nối.
- Hàm cầu nối (IPC) không kiểm ai gọi, nhận đường dẫn hay lệnh tuỳ ý.
- Android `addJavascriptInterface`, iOS `WKScriptMessageHandler` mở cho mọi trang trong webview.
- Webview cho trang đọc file máy: Android `setAllowFileAccess`, `setAllowFileAccessFromFileURLs`,
  `setAllowUniversalAccessFromFileURLs` bật; Electron `webSecurity: false`; trang mở từ `file://`
  đọc được file khác trên máy hay gọi được mọi tên miền.
- Điều hướng webview không giới hạn tên miền; mở link ngoài bằng `shell.openExternal` với URL lạ.

### Giao tiếp giữa tiến trình
- Máy chủ cục bộ trên 127.0.0.1 không xác thực, nên mọi trang web (qua trình duyệt) hay mọi ứng
  dụng trên máy gọi được; kiểm `Origin` thiếu hay sai; DNS rebinding.
- Ống có tên, socket Unix tạo với quyền cho mọi người dùng.
- Android: activity, service, receiver, provider xuất ra (`exported`) mà không yêu cầu quyền; intent
  ngầm mang dữ liệu nhạy cảm.

### Trình giúp quyền cao và file cục bộ
- Dịch vụ chạy quyền root hay SYSTEM nhận lệnh từ tiến trình thường mà không kiểm người gọi.
- Ghi file ở thư mục ai cũng ghi được (`/tmp`, `C:\ProgramData`) theo tên đoán trước, rồi tiến trình
  quyền cao đọc lại (đua liên kết tượng trưng).
- Tìm DLL hay thư viện theo đường dẫn mà người dùng thường ghi được (chiếm DLL).
- Trình cập nhật tải và chạy file mà không kiểm chữ ký.

### Trạng thái ứng dụng và thiết bị
- Token lưu dạng thô thay vì kho khoá của hệ điều hành; sao lưu tự động mang theo token.
- Ảnh chụp màn hình khi chuyển ứng dụng lộ dữ liệu nhạy cảm; bộ nhớ tạm (clipboard) giữ mật khẩu.

## Trước khi báo lỗi

- Nói rõ kẻ tấn công đang ở đâu (trang web, ứng dụng khác, người dùng thường trên cùng máy) và họ
  được gì mà trước đó không có.
- Kẻ tấn công đã có quyền quản trị trên máy thì không còn rào nào để vượt; không báo lỗi đó.
