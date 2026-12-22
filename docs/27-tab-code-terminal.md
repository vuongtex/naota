# Terminal ngay trong dashboard

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/27-code-terminal.md)*

**Dòng lệnh** (Terminal) là một mục trong nhóm **Nâng cao** trên thanh điều hướng. Đó là dòng lệnh thật của chính máy đang chạy Naota, mở ngay trong trình duyệt, nên bạn không phải mở SSH ở cửa sổ khác. Nhóm Code riêng đã bỏ, vì khung chat nào cũng gắn được thư mục và viết code được.

## Terminal này là gì

Đây là **pseudo-terminal thật của hệ điều hành**, không phải một ô chữ làm giả. Cụ thể:

- Gõ được mọi lệnh bạn vẫn dùng qua SSH: `git pull`, `ls`, `tail -f`, `pip install`, `agy`, `claude auth login`...
- Chạy được cả chương trình chiếm toàn màn hình như `htop`, `vim`, `nano`, `less`.
- Có màu, có gợi ý bằng phím Tab, có lịch sử lệnh (mũi tên lên, xuống). `Ctrl+C` chỉ dừng lệnh đang chạy chứ không tắt cả phiên.
- Đổi cỡ cửa sổ là shell biết ngay, nên chữ không bị xuống dòng lộn xộn.

Muốn viết code thì không cần trang riêng: gắn một thư mục vào khung chat nào cũng được, Naota sẽ đọc, sửa và chạy trong thư mục đó.

## Mở ở đâu

1. Mở dashboard Naota (mặc định cổng 7777).
2. Ở thanh điều hướng bên trái, mở nhóm **Nâng cao**, bấm **Dòng lệnh**.
3. Terminal tự mở và tự kết nối. Bấm vào khung đen rồi gõ như terminal bình thường.

Shell mở sẵn ở **thư mục HOME của user đang chạy Naota**, giống một terminal thường của máy. Như vậy hợp nhất với việc chính của trang này là cài và đăng nhập các CLI (`agy`, `codex login`...). Cần vào brain thì gõ `cd "$NAOTA_BRAIN"`. Biến này luôn trỏ tới gốc của brain đang chọn.

## Mỗi tab là một shell riêng

Ngay trên khung terminal có một dãy tab, giống tab trình duyệt:

- Bấm **+** để mở thêm tab. Mỗi tab là một shell riêng hẳn, làm gì ở tab này cũng không ảnh hưởng tab kia. Tiện khi một tab đang `tail -f` log, tab khác dùng để gõ lệnh.
- Bấm vào tên tab để chuyển qua lại. Tab đang bị che vẫn chạy như thường: lệnh không dừng, kết quả không mất.
- Bấm dấu **x** trên tab là đóng hẳn phiên đó (tắt shell). Đóng tab cuối cùng thì Naota tự mở một tab mới sạch.
- Tối đa **4 tab**, bằng đúng số phiên máy chủ cho phép, tính chung mọi cửa sổ trình duyệt. Đủ 4 thì nút **+** tự khoá.
- Bấm F5 hay sang trang khác rồi quay lại: cả dãy tab được mở lại, tab đang xem vẫn là tab đang xem.

## Thanh trên cùng

- **Chấm tròn và chữ trạng thái**: của tab đang xem. Xanh là đang chạy. Đỏ là mất kết nối (Naota tự nối lại). Xám là shell đã thoát.
- **Đường dẫn**: thư mục shell đứng lúc mở. Màn hình hẹp thì ẩn đi để chừa chỗ cho nút.
- **Xoá sạch**: xoá màn hình của tab đang xem, như lệnh `clear`.
- **Chạy lại**: đóng hẳn phiên của tab đang xem (tắt shell) rồi mở phiên mới sạch trong cùng tab. Dùng khi shell bị treo hoặc muốn làm lại từ đầu.

## Rời trang thì phiên vẫn chạy

Đây là điều quan trọng nhất khi dùng hằng ngày: **sang trang khác hay tải lại trang KHÔNG tắt shell.**

- Đang `npm install` mà bấm sang trang Nói chuyện: lệnh vẫn chạy, ở MỌI tab chứ không riêng tab đang xem. Quay lại trang Dòng lệnh là thấy nguyên dãy tab cũ, chạy tới đâu hiện tới đó.
- Mất mạng, gập máy, bấm F5: Naota tự nối lại đúng các phiên đó.
- Phải **30 phút** không ai quay lại thì Naota mới đóng phiên, để không có tiến trình bị bỏ quên chạy mãi.
- Muốn đóng ngay thì bấm dấu **x** trên tab, bấm **Chạy lại**, hoặc gõ `exit`.

Cùng lúc mở tối đa **4 phiên**, tính chung mọi cửa sổ trình duyệt. Chạm mức đó thì Naota báo rõ, không lặng lẽ mở thêm.

## Chế độ đơn giản trên Windows

Python trên Windows không có pseudo-terminal, nên ở đó Terminal chạy **chế độ đơn giản**, và tự hiện một dòng cảnh báo ngay trên khung:

- Gõ cả dòng rồi Enter, lệnh chạy và kết quả hiện ra dần. Backspace sửa được, `Ctrl+C` dừng được lệnh đang chạy.
- **Không** có gợi ý bằng phím Tab, **không** có lịch sử lệnh bằng mũi tên, **không** chạy được chương trình toàn màn hình (`vim`, `htop`).

Linux, macOS và mọi bản Docker đều chạy chế độ đầy đủ.

## Ai được vào

Terminal cho chạy lệnh bất kỳ trên máy chủ, tức là quyền cao nhất mà dashboard có thể trao. Vì vậy:

- Chỉ **trình duyệt đã đăng nhập** mới vào được. Token API (loại `nts_...` dùng cho script và CLI) **không** mở được terminal, kể cả token quyền `full`.
- Khi Naota chạy công khai (VPS, Docker) thì bắt buộc đăng nhập, nên terminal cũng nằm sau đúng lớp rào đó. Xem [Bảo mật & tài khoản](14-bao-mat-tai-khoan.md).
- Shell nhận các biến môi trường của máy chủ, trong đó có các khoá trong `.env`. Giống terminal của chủ máy, nhưng nên nhớ điều này khi cho người khác dùng nhờ màn hình.
- Muốn tắt hẳn tính năng: đặt `NAOTA_TERMINAL=0` rồi khởi động lại Naota. Mở trang Dòng lệnh sẽ thấy thông báo đã tắt thay vì khung trống.

## Biến môi trường

- `NAOTA_TERMINAL`: đặt `0`, `off`, `false` hoặc `no` để tắt hẳn terminal. Mặc định là bật.
- `NAOTA_TERMINAL_SHELL`: đường dẫn tới shell muốn chạy. Mặc định lấy `$SHELL`, không có thì `bash` hoặc `sh`. Trên Windows là `powershell.exe`, không có thì `cmd.exe`.
- `NAOTA_TERMINAL_CWD`: thư mục shell mở ra. Mặc định là HOME của user chạy Naota.
- `NAOTA_TERMINAL_REMOTE`: báo cho các CLI biết người dùng đang ngồi ở máy khác (`SSH_CONNECTION`), để khi đăng nhập Google hay Anthropic chúng hỏi chỗ dán mã thay vì chờ trình duyệt trên cùng máy. Mặc định tự đoán: bật trên máy chủ không có màn hình (VPS, Docker), tắt trên Windows, macOS chạy trực tiếp và Linux có màn hình.

Cách đặt biến xem ở [Cấu hình .env](16-cau-hinh-env.md).

## Khi gặp trục trặc

**Mở trang Dòng lệnh thì thấy "Trên máy này, Terminal đang bị tắt."** Máy chủ đang đặt `NAOTA_TERMINAL=0`. Bỏ biến đó trong `.env` rồi khởi động lại Naota.

**Báo "Đang mở 4 phiên terminal rồi".** Giới hạn 4 phiên tính chung mọi cửa sổ trình duyệt. Đóng bớt một tab (dấu **x**) ở cửa sổ đang mở nó, hoặc đợi 30 phút để Naota tự dọn phiên không ai xem.

**Chữ xuống dòng sai, khung bảng bị lệch.** Bấm vào khung terminal rồi kéo đổi cỡ cửa sổ trình duyệt một chút để nó đo lại. Vẫn lệch thì gõ `clear`.

**Bấm Tab mà không có gợi ý.** Bạn đang ở chế độ đơn giản trên Windows. Đây là giới hạn của hệ điều hành, không phải lỗi cài đặt.

**Shell vừa mở đã thoát.** Xem `NAOTA_TERMINAL_SHELL` có trỏ đúng file chạy được không, và thư mục ở `NAOTA_TERMINAL_CWD` có thật không.

**Gõ `agy` (Antigravity) thì ra link rồi đứng yên, không có chỗ dán mã.** `agy` nhận mã qua một cổng loopback trên chính máy chạy nó, mà trình duyệt của bạn ở máy khác nên không tới được. Terminal tự báo đây là phiên từ xa, nên `agy` sẽ hỏi chỗ dán. Đăng nhập Google xong, chép nguyên địa chỉ `http://localhost:...` mà trình duyệt báo không mở được, rồi dán vào terminal. Bản `agy` cũ không hỏi thì mở thêm một phiên terminal và chạy `curl "<địa chỉ vừa chép>"`.

## Đọc thêm

- [05 - Quản lý tệp tin](05-quan-ly-tep-tin.md): xem và sửa cùng thư mục đó bằng giao diện.
- [24 - Naota CLI (terminal)](24-cli-terminal.md): chiều ngược lại, gõ `naota "..."` từ terminal trên máy bạn.
- [14 - Bảo mật & tài khoản](14-bao-mat-tai-khoan.md): lớp rào đăng nhập bảo vệ Terminal.
- [16 - Cấu hình .env](16-cau-hinh-env.md): mọi biến môi trường.
