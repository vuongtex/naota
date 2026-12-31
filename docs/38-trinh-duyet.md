# 38 - Trình duyệt

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/38-browser.md)*

Trang **Trình duyệt** (nhóm Đội ngũ trên thanh bên) mở một Chromium thật chạy trên máy cài Naota, và hiện hình của nó ngay trong dashboard. Bạn gõ địa chỉ, bấm, gõ chữ, mở nhiều tab như một trình duyệt thường, trên máy tính hay điện thoại đều được.

Việc chính của trang này là **đăng nhập tài khoản rồi lưu phiên lại cho Naota dùng**. Naota chạy trên VPS thì bạn đăng nhập ngay từ máy đó, nên trang web thấy đúng IP mà Naota sẽ dùng về sau, và ít bắt xác minh lại hơn. Không phải cài tiện ích Cookie-Editor, cũng không phải tự xuất cookie.

## Thứ bạn thấy là ảnh chụp, không phải tab Chrome trên máy bạn

Trình duyệt chạy trên máy cài Naota. Dashboard chỉ nhận ảnh chụp màn hình liên tục (trang đứng yên thì gần như không có khung hình nào), rồi gửi ngược lại thao tác của bạn: bấm, cuộn, gõ phím. Vì thế:

- Hình hơi mờ hơn trang thật, chữ nhỏ có thể nhoè. Trang này dùng để đăng nhập và thao tác cơ bản, không phải để xem video hay đọc lâu.
- Trang mở ra đi từ IP của máy chạy Naota, không phải IP của bạn.
- Mật khẩu bạn gõ đi qua kết nối dashboard tới máy đó. Naota nằm trên VPS thì hãy mở dashboard qua HTTPS.

## Thanh công cụ

- **Quay lại, Đi tới, Tải lại trang**: như trên Chrome.
- **Ô địa chỉ**: gõ tên trang (`shopee.vn`) là mở trang đó, gõ chữ khác là tìm trên Google. Chỉ mở được địa chỉ `http` và `https`. Các địa chỉ `file://`, `javascript:` và `chrome://` bị từ chối.
- **Chip Giữ đăng nhập**: cất phiên của trang đang xem vào trang Phiên đăng nhập. Trang đã có đăng nhập trong kho thì chip hiện tên đăng nhập đó.
- **Nút tải xuống**: mở bảng File đã tải.
- **Nút ba chấm**: đổi giao diện trang giữa Bản máy tính và Bản điện thoại, chép chữ đang chọn, mở trang Phiên đăng nhập, xem RAM đang dùng, và Tắt trình duyệt đi.
- **Dải tab** nằm dưới thanh công cụ, tối đa 6 tab. Trang mở cửa sổ mới (liên kết `target=_blank`, nút đăng nhập bằng Google) thì cửa sổ đó thành một tab mới.

Trang này không có tiêu đề như các trang khác. Thanh bên đã ghi Trình duyệt rồi, nên phần chiều cao đó để dành cho trang web.

**Trang mở đầu.** Tab trống (lúc mới bật, hoặc khi bấm Thêm tab) hiện một ô gõ địa chỉ lớn ở giữa. Gõ xong thì bấm mũi tên, hoặc phím Đi trên bàn phím điện thoại. Trên máy tính, ô này nhận bàn phím ngay. Trên điện thoại phải chạm vào ô mới bật bàn phím, trừ khi bạn vừa bấm Tab mới. Địa chỉ bị từ chối thì trang mở đầu hiện lại, giữ nguyên chữ đã gõ. Mỗi tab giữ chữ riêng của nó, nên tab mới luôn bắt đầu bằng ô trống. Cửa sổ trống do chính trang web mở ra (hoá đơn, bản xem trước khi in) thì không có trang mở đầu che lên, vì trang có thể đã viết nội dung vào đó.

Hộp thoại của trang (thông báo, xác nhận, hỏi nhập chữ, hỏi "rời trang?") hiện thành popup của Naota với đúng nội dung và nút bấm.

## Đăng nhập rồi lưu vào Phiên đăng nhập

1. Mở trang Trình duyệt, gõ địa chỉ trang cần đăng nhập, rồi đăng nhập như trên Chrome, kể cả mã OTP và captcha.
2. Bấm chip **Lưu đăng nhập**. Popup ghi tên miền của trang. Trang đã có đăng nhập trong kho thì bạn chọn **Cập nhật cho** đăng nhập cũ hoặc **Lưu thành đăng nhập mới**. Cập nhật chỉ thay cookie của những trang bạn chọn, cookie các trang khác của đăng nhập đó giữ nguyên.
3. Đăng nhập đi qua nhiều tên miền (ví dụ đăng nhập ở `accounts.abc.com` rồi quay về `abc.vn`) thì mở **Các trang khác cũng lưu** và thêm tên miền kia vào.
4. Bấm **Lưu lại**. Đăng nhập được đưa vào trang Phiên đăng nhập, mã hoá như mọi đăng nhập khác. Từ đó Naota đọc được trang bằng phiên này (tool `naota_login`) và theo dõi được trang cần đăng nhập.

Phiên mới được bật sẵn **Cho Naota dùng** và **Cho bấm và điền form**, giống form Thêm cookie mới. Câu báo rủi ro hiện ngay trên nút Lưu lại, phần giải thích kỹ nằm trong nút (i).

## Đăng nhập lại khi phiên hết hạn

Ở trang Phiên đăng nhập, thẻ nào cũng có nút **Mở trang Trình duyệt để đăng nhập lại**. Bấm vào, Naota chuyển sang trang Trình duyệt, xoá cookie cũ của trang đó trong trình duyệt, rồi mở trang kiểm tra của đăng nhập (chưa đặt trang kiểm tra thì mở tên miền đầu tiên). Đăng nhập xong thì bấm chip, popup đã chọn sẵn **Cập nhật** đúng đăng nhập đó.

Form **Thêm cookie** cũng có lựa chọn **Vào tài khoản qua trang Trình duyệt** nằm đầu tiên. Cách dán cookie từ Cookie-Editor vẫn dùng được như cũ.

## Phiên đăng nhập được giữ ở đâu

- Mỗi lần bật, trình duyệt chạy trong một hồ sơ riêng, giống cửa sổ ẩn danh: **cookie chỉ nằm trong RAM**, không ghi ra đĩa. Có trang giữ phiên trong bộ nhớ riêng của trang (localStorage), phần này cũng vậy, và được lưu cùng cookie khi bạn bấm **Lưu đăng nhập**.
- Lúc bật, Naota nạp sẵn mọi đăng nhập trong trang Phiên đăng nhập (mỗi tên miền một đăng nhập), kể cả đăng nhập đang tắt công tắc Cho Naota dùng, vì công tắc đó chỉ dành cho AI. Nhờ vậy gõ địa chỉ là vào thẳng trang đã đăng nhập.
- Tắt trình duyệt thì phiên **chưa lưu** sẽ mất. Phiên đã gắn với một đăng nhập trong kho thì Naota lưu ngược bản mới nhất vào kho trước khi tắt, nhưng chỉ khi lần tải trang gần nhất vẫn còn đăng nhập.

## Tự tắt khi không ai dùng

Không ai xem trang Trình duyệt, hoặc tab dashboard bị ẩn, quá **10 phút** thì Naota tự tắt trình duyệt để trả lại RAM. Mở lại trang là trình duyệt bật lại trong khoảng một giây. Các tab cũ hiện lại ở dạng "ngủ", bấm vào mới tải. Mỗi lúc chỉ một thiết bị xem được: mở trang ở thiết bị khác thì thiết bị trước hiện nút **Dùng ở đây** để lấy lại.

Lúc không làm gì, trình duyệt dùng khoảng 150 MB RAM. Trang thật như Shopee hay Facebook nặng hơn nhiều, ước chừng 100 đến 250 MB mỗi tab, nên mặc định tối đa 6 tab. Số RAM đang dùng xem ở nút ba chấm. Máy còn dưới 300 MB RAM trống thì Naota không bật trình duyệt và nói rõ lý do.

## Dùng trên điện thoại

- Trang mở ở giao diện **Điện thoại**: trang web tưởng đang chạy trên điện thoại nên bố cục gọn theo màn hình. Bản di động thiếu chức năng thì đổi sang **Máy tính** ở nút ba chấm, khi đó cả trang máy tính được thu nhỏ cho vừa màn hình.
- Chạm để bấm, vuốt để cuộn, chụm hai ngón để phóng to hình (bấm nhãn % để về 100%).
- Bàn phím không tự bật như trên app thật. Chạm vào ô nhập trên trang thì nút **Bàn phím** trên thanh công cụ sáng lên, bấm nó để gõ. Gõ tiếng Việt (Telex, VNI, bàn phím điện thoại) ra đúng chữ.
- Danh sách tab và menu mở ra thành tấm trượt từ dưới lên.

## File đã tải

File tải về từ trang được lưu vào brain, thư mục `attachments/browser/<ngày>/`, nên mở được ngay trong trình xem tệp của Naota và gắn được vào ghi chú. Mỗi file tối đa 200 MB.

Bảng **Tệp đã tải** (nút tải xuống trên thanh công cụ) liệt kê file theo ngày. File nào còn được một ghi chú, dự án hay cuộc chat trỏ tới thì có nhãn **đang dùng**. Ở bảng này bạn có thể:

- **Mở ra** file hoặc **Xoá** từng file. File đang dùng thì Naota hỏi lại trước khi xoá.
- Bấm **Dọn dẹp** để xoá file cũ hơn 7, 30, 90 ngày, hoặc tất cả. Naota đếm trước số file và dung lượng sẽ được giải phóng, rồi mới hỏi bạn xác nhận. File đang dùng luôn được giữ, kể cả khi chọn Mọi file; muốn xoá thì xoá riêng từng file. Bấm xoá thì Naota chỉ xoá đúng những file đã hiện trong bản xem trước, file tải về sau đó vẫn còn.
- Bật **Tự dọn file quá 30 ngày** nếu muốn Naota tự dọn mỗi ngày (mặc định tắt).

Bộ dọn ảnh tự động của Naota không đụng tới thư mục này. File tải về chỉ mất khi bạn xoá hoặc bật tự dọn.

## An toàn

- Trang Trình duyệt đòi **đăng nhập dashboard thật**, như trang Phiên đăng nhập và Dòng lệnh. Token API, kể cả token toàn quyền, không mở được trang, không xem được hình, không lưu được đăng nhập.
- **AI không điều khiển trình duyệt này.** Đây là trình duyệt của riêng bạn. AI vẫn dùng trình duyệt Playwright riêng của nó (ở trang Kết nối dữ liệu), và chỉ lấy phiên đăng nhập qua trang Phiên đăng nhập.
- Trang web mở trong đó không gọi được vào chính Naota (cổng của Naota trên máy), cũng không gọi được dịch vụ thông tin của máy chủ đám mây (`169.254.169.254` và các địa chỉ tương tự). Các cổng khác trong mạng nội bộ vẫn mở bình thường.
- Không lưu mật khẩu, không đồng bộ tài khoản Google.

## Tiện ích Chrome

1. Bấm nút ba chấm, chọn **Tiện ích Chrome**. Lần đầu bấm **Tải Chromium** và chờ vài phút.
2. Dán đường dẫn của tiện ích trên Chrome Web Store, hoặc chọn file `.crx`, `.zip`. Bấm **Xem quyền**.
3. Đọc xem tiện ích được làm gì rồi mới bấm **Cài tiện ích**, sau đó bấm **Mở lại trình duyệt**.

**Chỉ cài tiện ích bạn tin.** Tiện ích đọc được trang bạn đang mở, kể cả trang đã đăng nhập, và có thể bấm thay bạn.

Khi có tiện ích đang bật:

- Trình duyệt này chỉ mở được trang trên Internet, không mở được trang trong máy hay trong mạng nội bộ (`localhost`, `192.168.x.x`).
- Đăng nhập đã lưu chỉ được nạp khi bạn tự gõ địa chỉ trang đó hoặc bấm tải lại trang. Bấm liên kết từ trang khác sang mà thấy chưa đăng nhập thì tải lại trang.
- Cookie nằm tạm trên ổ đĩa của máy chạy Naota, và bị xoá khi trình duyệt tắt.

Tắt hết tiện ích rồi mở lại trình duyệt thì mọi thứ như cũ. Trình duyệt mà AI dùng không có tiện ích nào.

## Cài trình duyệt

Naota tìm trình duyệt theo thứ tự: đường dẫn trong biến `NAOTA_BROWSER_PATH`, rồi bản Chromium đã tải ở trang Công cụ (ưu tiên bản headless shell vì nhẹ hơn), rồi Chrome hoặc Edge có sẵn trên máy. Chưa có cái nào thì trang hiện nút dẫn sang trang Công cụ để tải Chromium.

## Biến cấu hình

- `NAOTA_BROWSER`: đặt `0` để tắt hẳn trang Trình duyệt trên máy này. Mặc định bật.
- `NAOTA_BROWSER_PATH`: đường dẫn tới Chromium, Chrome hoặc Edge muốn dùng. Mặc định tự tìm.
- `NAOTA_BROWSER_IDLE_MIN`: số phút không ai xem thì tự tắt. Mặc định `10`.
- `NAOTA_BROWSER_MAX_TABS`: số tab tối đa. Mặc định `6`.
- `NAOTA_BROWSER_MAX_DOWNLOAD_MB`: cỡ tối đa của một file tải về. Mặc định `200`.
- `NAOTA_BROWSER_SEARCH`: địa chỉ tìm kiếm, `%s` là chỗ điền chữ. Mặc định là Google.

## Dành cho người phát triển

Naota chạy Chromium không có cửa sổ và điều khiển nó qua Chrome DevTools Protocol bằng đường ống (`--remote-debugging-pipe`), nên trên Linux và macOS không mở cổng mạng nào. Trên Windows thì dùng một cổng ở `127.0.0.1`. Trang mở trong trình duyệt không gọi được vào cổng đó, và trình duyệt được đặt trong một Job object của Windows: Naota tắt kiểu gì, kể cả bị treo hay bị tắt từ Task Manager, trình duyệt cũng tắt theo.

Hình lấy bằng `Page.startScreencast` (JPEG, chất lượng tự hạ khi mạng chậm). Mỗi lúc chỉ một khung hình đi tới dashboard, khung mới nhất đứng chờ. Chữ gõ đi qua một ô nhập ẩn: mỗi lần ô đó đổi, dashboard tính số ký tự cần xoá và phần chữ cần chèn, nên bộ gõ tiếng Việt và bàn phím điện thoại có sửa chữ giữa chừng vẫn ra đúng.

Mã nguồn:

- `server/browser_panel.py`: vòng đời trình duyệt, tab, hình, thao tác, nạp và lưu đăng nhập.
- `server/cdp_client.py`: kết nối DevTools.
- `server/browser_downloads.py`: tệp đã tải, dọn dẹp.
- `server/routes/browser.py`: WebSocket `/ws/browser` và các route `/browser/...`.
- Trang `dashboard/browser-panel.js` và `dashboard/browser-panel.css`.
- Đặc tả: `docs/dev/2026-12-trinh-duyet-tren-naota-spec.txt`.
