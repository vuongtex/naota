# 33 - Cookies (Kho đăng nhập)

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/33-login-vault.md)*

Trang **Cookies** (tên cũ là Kho đăng nhập) là nơi cất các phiên đăng nhập riêng của bạn (cookie) để Naota dùng lại. Bạn đăng nhập một lần trên trình duyệt của mình, đưa cookie cho Naota, thế là Naota đọc được những trang chỉ hiện khi đã đăng nhập: kênh người bán Shopee, trang affiliate, trang quản trị web. Naota còn **bấm nút và điền form** được bằng phiên đó.

Kho này không bắt buộc. Không thêm đăng nhập nào thì Naota vẫn chạy như trước.

## Thêm một đăng nhập

**Cách dễ nhất:** bấm **Thêm cookie**, rồi **Mở Trình duyệt**. Trang [Trình duyệt](38-trinh-duyet.md) mở một Chromium chạy ngay trên máy cài Naota. Bạn đăng nhập như trên Chrome, rồi bấm chip **Lưu đăng nhập** là phiên được đưa vào trang Cookies. Không phải cài tiện ích nào. Naota chạy trên VPS thì trang web thấy đúng IP mà Naota sẽ dùng về sau.

Vẫn có thể dán cookie lấy từ trình duyệt của bạn:

1. Cài tiện ích **Cookie-Editor** cho Chrome hoặc Edge.
2. Mở trang đã đăng nhập, bấm biểu tượng Cookie-Editor, chọn **Export** rồi **JSON**. Cookie được chép vào bộ nhớ tạm.
3. Trong Naota, ở thanh bên, mở nhóm **Kết nối**, chọn mục **Cookies** (biểu tượng bánh quy). Bấm **Thêm cookie**.
4. Đặt một cái tên dễ nhớ (ví dụ "Shopee bán hàng"), dán cookie vào ô, đọc dòng **cảnh báo rủi ro** ngay trên nút lưu, rồi bấm **Lưu và kiểm tra**.

Có sẵn file cookie (file JSON do Cookie-Editor xuất, hoặc `cookies.txt` từ tiện ích Get cookies.txt LOCALLY) thì bấm **Tải file lên** ở đầu trang, hoặc nút **Chọn file** trong form, hoặc kéo thả file vào ô. Naota đọc file ngay trên trình duyệt, và tự lấy tên file làm tên nếu ô Tên còn trống. File tối đa 1 MB.

Naota cũng nhận nội dung file `cookies.txt` và chuỗi dạng `tên=giá trị; ...`. Khi dùng chuỗi này thì điền thêm ô Trang web, ví dụ `shopee.vn`.

## Trên mỗi thẻ có gì

- **Còn đăng nhập**: lần kiểm gần nhất mở được trang mà không bị đẩy về màn hình đăng nhập.
- **Đã hết hạn**: trang chuyển về màn hình đăng nhập, hoặc trả lỗi 401/403.
- **Lỗi tải trang**: không tải được trang (mất mạng, trang sập). Chưa hẳn là đã hết hạn.
- **Hạn tới / Còn N ngày**: tính theo ngày hết hạn ghi trong cookie.
- **Cho Naota dùng**: tắt đi thì AI và các mục theo dõi thôi dùng đăng nhập này, cookie vẫn được giữ.
- **Cho bấm và điền form**: bật thì Naota được thao tác thật bằng đăng nhập này trong trình duyệt. Tắt thì Naota chỉ đọc.
- **Đang có trong trình duyệt của Naota**: phiên này đang nằm trong trình duyệt mà Naota điều khiển.

Nút **Kiểm tra** mở **trang kiểm tra** bằng đăng nhập đó. Mặc định là trang chủ của tên miền. Đổi nó (ở nút ba chấm) sang một trang chỉ xem được khi đã đăng nhập, như trang đơn hàng, thì kết quả đúng hơn. Nút **Cập nhật** để dán cookie mới khi phiên hết hạn. Nút **Đăng nhập lại trong Trình duyệt** mở trang kiểm tra ở trang Trình duyệt, cookie cũ đã được xoá. Bạn đăng nhập lại rồi bấm chip là đăng nhập này được cập nhật.

## Naota dùng đăng nhập vào việc gì

- **Trong chat:** engine nào cũng có tool `naota_login`. Nói "xem giúp anh trang đơn hàng Shopee" kèm link, Naota mở trang bằng đăng nhập đã cất rồi đọc nội dung. Đăng nhập hết hạn thì Naota nói thẳng và nhờ bạn cập nhật, không thử đi thử lại.
- **Theo dõi trang:** một mục theo dõi trang có thể gắn một đăng nhập (trường `login_id` của `POST /watch`), nhờ vậy Naota theo dõi được trang cần đăng nhập. Có hai cách gắn. Cách một: ở trang **Việc cần làm**, tab **Việc của Naota**, mục **Lặp lại**, bấm nút **Theo dõi trang web**, rồi chọn tài khoản ở ô **Đăng nhập (khi trang cần)**. Ô này chỉ hiện khi kho có ít nhất một đăng nhập đang bật **Cho Naota dùng**, và chỉ liệt kê những đăng nhập đó. Cách hai: nói trong chat, kèm tên đăng nhập (tool `naota_watch` nhận `login`, là tên hoặc mã của đăng nhập). Mục có đăng nhập hiện ở mục **Lặp lại** như mọi mục theo dõi khác. Phiên hết hạn thì mục theo dõi tự tạm dừng và báo bạn một lần.
- **Bấm nút và điền form:** nói "vào kênh người bán Shopee, điền form trả lời đánh giá này giúp anh". Naota nạp đăng nhập vào trình duyệt, mở trang rồi thao tác như một người dùng.

Đọc trang (hai việc đầu) chỉ tải trang về và lấy chữ, nên trang dựng hoàn toàn bằng JavaScript có thể ra ít chữ. Cần bấm, cần gõ, hoặc trang dùng nhiều JavaScript thì Naota dùng trình duyệt.

## Bấm nút và điền form bằng trình duyệt

Cần đủ ba điều:

1. Đã **nối Playwright** ở trang Kết nối (đây là trình duyệt Naota điều khiển). Chưa nối thì Naota nói thẳng là thiếu.
2. Công tắc **Cho bấm và điền form** trên thẻ đăng nhập đang bật. Đăng nhập mới thêm thì bật sẵn. Đăng nhập cất từ trước bản này thì **tắt sẵn**, vì lúc bạn cất, Naota mới chỉ đọc. Bật lên thì Naota hỏi lại bạn một lần.
3. Lượt chạy ở mức **Toàn quyền**. Việc nền đặt mức nhẹ hơn (chỉ đọc, chỉ viết nháp) không mở được trình duyệt đã đăng nhập.

Naota nạp cookie thẳng vào trình duyệt qua chính kết nối Playwright. Không có file cookie nào được ghi ra đĩa, và không phải khởi động lại kết nối.

Mấy việc Naota tự lo:

- **Không đè phiên đã tự gia hạn.** Nhiều trang đổi cookie trong lúc dùng. Lần mở sau, Naota chỉ bù những cookie còn thiếu, không lấy bản cũ trong kho đè lên bản mới của trình duyệt. Mỗi lần vào trang thành công, bản mới được lưu ngược về kho (vẫn mã hoá), nên đọc trang và theo dõi trang cũng dùng được phiên đã gia hạn.
- **Dán cookie mới** (nút Cập nhật) thì lần mở kế tiếp thay hẳn bản trong trình duyệt.
- **Hai tài khoản trên cùng một trang** (hai shop Shopee): trình duyệt mỗi lúc chỉ giữ được một. Gọi tài khoản nào thì Naota chuyển sang tài khoản đó.
- **Tắt công tắc hoặc Xoá** thì Naota gỡ luôn phiên đó khỏi trình duyệt. Gỡ không được thì Naota báo ngay để bạn tự đăng xuất trên trang web.

## An toàn

- Cookie được **mã hoá** trên máy chủ. Máy chưa mã hoá được (thiếu thư viện `cryptography`) thì Naota từ chối lưu, chứ không ghi nguyên văn ra đĩa.
- **Tool của Naota không bao giờ đưa giá trị cookie cho AI.** Tool chỉ trả nội dung trang và tên đăng nhập, kể cả khi trình duyệt báo lỗi.
- Cookie chỉ được gửi tới đúng tên miền của nó, và được kiểm lại ở **mọi bước chuyển hướng**. Trang chuyển sang site khác thì cookie không đi theo.
- Trang Cookies đòi **đăng nhập dashboard thật**. API token không đọc hay thêm được đăng nhập.
- **Chatbot trả lời khách không thấy tool này.** Hơn nữa, một khi trình duyệt đã từng giữ một đăng nhập của bạn, chatbot trả lời khách cũng **thôi dùng kết nối trình duyệt đó**, để người lạ không lướt web bằng tài khoản của bạn.

## Những điều nên biết thật

- Cookie là chìa khoá vào tài khoản. Đừng dán cookie của người khác, và đừng gửi cookie cho ai.
- **Rủi ro do bạn tự chịu.** Khi được bấm và điền form, Naota làm việc thật bằng tài khoản của bạn: gửi form, đăng bài, đặt hàng, đổi cài đặt. Việc đã làm thì không hoàn tác được. Nên dùng một tài khoản riêng cho Naota thay vì tài khoản chính.
- Trang web có thể chứa chữ cố tình xúi AI làm việc ngoài ý bạn. Naota coi nội dung trang là dữ liệu, không phải lệnh, nhưng không lớp chặn nào chắc chắn tuyệt đối.
- Khi Naota điều khiển trình duyệt đã đăng nhập, AI thấy mọi thứ trong phiên đó như một người đang ngồi trước máy.
- Dịch vụ có thể bắt xác minh hoặc khoá tài khoản khi thấy phiên bị điều khiển tự động, và nhiều dịch vụ cấm việc này trong điều khoản.
- Facebook và Google hay bắt xác minh khi phiên được dùng từ IP khác lúc đăng nhập (ví dụ Naota chạy trên VPS). Các trang nhỏ hơn thường dễ tính hơn.
- Phiên nào rồi cũng hết hạn. Khi đó bấm **Đăng nhập lại trong Trình duyệt** trên thẻ, hoặc đăng nhập lại trên trình duyệt của bạn, xuất cookie rồi bấm **Cập nhật**.
- Trang nào có API hay MCP chính thức (Facebook Ads, Gmail, Lịch) thì nên đi đường đó, bền và an toàn hơn cookie.

## Dành cho người phát triển

- Module `server/login_vault.py`. Kho là `login_vault.sqlite3` trong thư mục dữ liệu (quyền 600). Route `/logins` và `/logins/action`. Trang `dashboard/login-vault.js`.
- Tool `naota_login` thuộc plugin `naota-login`: `list` và `fetch` ở mức `readonly`, `browser` ở mức `full`. Tool này nằm trong `OWNER_ONLY_TOOLS`.
- Mục theo dõi trang có thêm cột `login_id`.
- Phần trình duyệt ở `server/browser_login.py`: nạp, đọc và xoá cookie qua tool chạy mã của kết nối Playwright (`browser_run_code_unsafe`). Kho có thêm hai cột `allow_act` và `browser_at`. `mcp_hub.discover_all` bỏ kết nối trình duyệt khỏi danh sách tool của chatbot khách.
