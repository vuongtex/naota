# 36 - WeChat (Official Account)

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/36-wechat.md)*

Bot chuyên trách có thể trả lời khách nhắn vào **WeChat Official Account** của bạn, tức tài khoản doanh nghiệp mà khách bấm Theo dõi. Nó chạy như bot trên Zalo OA, Messenger hay Telegram: cùng Agent, cùng brain, cùng giờ trực, mọi cuộc chat vào Hộp thư, và bạn tiếp quản được khi cần người thật.

## WeChat có mấy cách, vì sao Naota chọn Official Account

- **Official Account** (trang này): ai dùng WeChat đã theo dõi tài khoản đều nhắn được cho bot. Cần tài khoản đã xác minh và tên miền công khai. Naota có hỗ trợ, đó là kênh **WeChat**.
- **WeChat ClawBot** (iLink Bot API của Tencent, 2026): chỉ đúng người quét mã QR nhắn được. Cần một nick WeChat cá nhân. Naota chưa hỗ trợ, vì đây là trợ lý riêng chứ không phải kênh tiếp khách.
- **WeCom, Chăm sóc khách hàng**: người dùng WeChat bấm vào link của doanh nghiệp. Cần doanh nghiệp WeCom đã xác minh. Naota chưa hỗ trợ.
- **Nick cá nhân qua công cụ không chính thức**: ai cũng nhắn được, nhưng phải dùng phần mềm lách giao thức. Naota không làm, vì trái điều khoản của WeChat và nick dễ bị khoá.

Chatbot là để KHÁCH nhắn vào, nên chỉ Official Account hợp với việc này. Naota đi qua API chính thức của WeChat (`api.weixin.qq.com`).

Những điều cần biết về Official Account:

- **Cách nối**: webhook, tức WeChat gọi vào Naota. Vì vậy **cần địa chỉ công khai** ở cổng 443 (https) hoặc 80.
- **Nhóm**: không có, chỉ chat riêng với tài khoản.
- **File**: nhận được chữ, ảnh, tin thoại, vị trí, link. Gửi được chữ và ảnh JPG/PNG/GIF (tối đa 10MB). Không gửi được tài liệu.
- **Tin thoại**: chép thành chữ. Dùng bản nhận dạng của WeChat nếu có, không thì cần key Groq ở trang Models.
- **Trả lời**: bằng "tin chăm sóc khách hàng", và chỉ trong 48 giờ sau tin cuối của khách.
- **Định dạng**: chữ thường, mỗi tin tối đa 2048 byte. Naota tự bỏ ký hiệu Markdown và tự chia tin dài.
- **Tên khách**: WeChat không còn cho đọc tên, nên khách hiện bằng mã OpenID.

## Bước 1: Chuẩn bị

- **Một Official Account đã xác minh.** WeChat chỉ cho tài khoản đã xác minh gửi tin chăm sóc khách hàng qua API. Doanh nghiệp ngoài Trung Quốc đăng ký được loại Service Account, có phí xác minh mỗi năm. Tài khoản cá nhân chưa xác minh thì bot nhận được tin nhưng không trả lời được (lỗi 48001).
- **Muốn thử trước:** dùng **tài khoản thử nghiệm** miễn phí ở [mp.weixin.qq.com/debug/cgi-bin/sandbox?t=sandbox/login](https://mp.weixin.qq.com/debug/cgi-bin/sandbox?t=sandbox/login). Quét bằng WeChat là có ngay AppID, AppSecret và đủ quyền API, tối đa 100 người theo dõi.
- **Naota phải mở ra Internet** bằng tên miền (xem [tài liệu 15](15-thuong-hieu-ten-mien.md)), và máy chạy Naota phải có **IP ra ngoài cố định**, vì WeChat chỉ cấp access token cho IP có trong danh sách cho phép.

## Bước 2: Lấy địa chỉ và Token từ Naota

1. Mở Naota **bằng tên miền**, vào **Chatbot**, tab **Các bot**, bấm **Nối thêm kênh**, chọn **WeChat**.
2. Form hiện hai dòng: **Địa chỉ nhận webhook** (dạng `https://<tên miền>/wechat/webhook`) và **Mã để xác minh**. Mã này chính là ô **Token** bên WeChat. Naota tạo nó một lần cho cả máy, và dùng nó để kiểm chữ ký của từng tin.

## Bước 3: Cài đặt bên WeChat

Vào [mp.weixin.qq.com](https://mp.weixin.qq.com), mục **Cài đặt và Phát triển**, chọn **Cấu hình cơ bản** (设置与开发, 基本配置). Không thấy mục này thì có thể WeChat đã dời nó sang trang dành cho nhà phát triển, tên các ô vẫn như bên dưới.

1. Chép **AppID**. Tạo rồi chép **AppSecret** (WeChat chỉ hiện AppSecret đúng một lần).
2. Ở **IP whitelist** (IP白名单), thêm IP ra ngoài của máy chạy Naota. Chưa biết IP nào thì cứ làm tiếp, lúc bấm Thử xem Naota sẽ báo đúng IP cần thêm.
3. Ở **Cấu hình máy chủ** (服务器配置), bấm sửa rồi điền:
   - **URL**: dán Địa chỉ nhận webhook của Naota.
   - **Token**: dán Mã để xác minh của Naota.
   - **EncodingAESKey**: bấm tạo ngẫu nhiên, rồi chép lại.
   - **Cách mã hoá tin**: chọn **Chế độ an toàn** (安全模式, Safe mode).
4. Bấm **Gửi**. WeChat gọi thử vào Naota ngay lúc đó, Token đúng thì báo thành công. Sau đó bấm **Bật** (启用).

Tài khoản thử nghiệm không có ô EncodingAESKey. Chỉ điền URL và Token, nó chạy ở Chế độ văn bản thường.

## Bước 4: Thêm tài khoản WeChat trong Naota

1. Ở ô Token của form **Nối thêm kênh**, **WeChat**, dán `<AppID> <AppSecret> <EncodingAESKey>`, ngăn nhau bằng dấu cách. Thứ tự nào cũng được, Naota nhận ra từng cái theo hình dạng. Chạy Chế độ văn bản thường thì bỏ EncodingAESKey.
2. Bấm **Thử xem**. Naota xin thử một access token. Qua được là AppID, AppSecret đúng và IP đã có trong whitelist.
3. Bấm **Lưu lại**, rồi vào **Chatbot**, **Các bot** để tạo bot mới hoặc gắn bot có sẵn vào kênh này. Bật bot là bắt đầu trả lời.

## Vì sao nên dùng Chế độ an toàn

Ở Chế độ văn bản thường, chữ ký của WeChat chỉ tính trên Token, thời điểm và một số ngẫu nhiên, **không tính trên nội dung tin**. Ai bắt được một lần gọi hợp lệ là gắn được nội dung giả vào đó. Chế độ an toàn mã hoá nội dung bằng AES và ký lên bản đã mã hoá, nên không giả được.

Naota còn siết thêm hai điều: yêu cầu có thời điểm cũ hơn 15 phút đều bị từ chối, và tài khoản đã khai EncodingAESKey thì **chỉ nhận tin đã mã hoá**.

**Nhiều tài khoản cùng chạy Chế độ văn bản thường:** tin chưa mã hoá chỉ ghi ID gốc (`gh_...`) của tài khoản, nên Naota không tự biết tin thuộc tài khoản nào. Hãy thêm ID gốc vào cuối thông tin đăng nhập của từng tài khoản (`<AppID> <AppSecret> gh_...`), hoặc dùng Chế độ an toàn. Chỉ có một tài khoản thì không cần.

## Giới hạn của WeChat nên biết

- **5 giây:** WeChat đòi máy chủ trả lời trong 5 giây, mà một lượt của Agent thường lâu hơn. Vì thế Naota báo "đã nhận" ngay, rồi gửi câu trả lời sau qua API tin chăm sóc khách hàng. Khách vẫn thấy câu trả lời như thường.
- **48 giờ:** quá 48 giờ kể từ tin cuối của khách thì không gửi được nữa. Khách nhắn lại là mở lại.
- **Số tin sau mỗi tin của khách có giới hạn.** Naota gộp câu trả lời vào ít tin nhất có thể. Câu trả lời rất dài, phải chia nhiều tin, thì có thể chạm giới hạn.
- **Nút menu:** khách bấm nút menu loại "click" thì bot nhận như một tin nhắn, kèm mã của nút (ví dụ `[The user tapped the WeChat menu button: NY_PRICE]`). Nên đặt mã dễ hiểu, hoặc ghi trong hướng dẫn của bot mỗi mã nghĩa là gì. Các sự kiện khác (theo dõi, nút menu mở link, quét mã) không mở lượt trả lời. Tin chăm sóc khách hàng không gửi được ghim vị trí, nên nút "địa chỉ" chỉ trả lời được bằng chữ kèm link bản đồ.

## Khi bot không trả lời

- **Lỗi 40164, IP chưa có trong whitelist:** câu báo lỗi ghi rõ IP. Thêm IP đó vào IP whitelist ở Bước 3. Máy đổi IP thì phải thêm lại, nên dùng VPS có IP cố định.
- **Lỗi 48001, chưa được cấp quyền API:** tài khoản chưa xác minh. Xác minh tài khoản, hoặc thử bằng tài khoản thử nghiệm.
- **Lỗi 40125 hoặc 40001:** AppSecret sai hoặc đã bị đặt lại. Sửa kênh, dán AppSecret mới.
- **Lỗi 45015:** khách đã hơn 48 giờ không nhắn.
- **Lỗi 45047:** đã gửi hết số tin WeChat cho phép sau tin của khách. Đợi khách nhắn tiếp.
- **WeChat báo "Token xác minh thất bại" khi bấm Gửi:** URL phải đúng y địa chỉ Naota hiện, Token đúng y Mã để xác minh, và Naota phải mở được từ Internet.
- **Thẻ bot báo "WeChat đang gửi tin chưa mã hoá":** bạn đã khai EncodingAESKey trong Naota nhưng bên WeChat vẫn ở Chế độ văn bản thường. Chuyển WeChat sang Chế độ an toàn, hoặc bỏ EncodingAESKey trong Naota.
- **Khách thấy "tài khoản đang gặp sự cố":** Naota không trả lời WeChat kịp. Kiểm tra máy chủ Naota còn chạy không và tên miền còn trỏ đúng không.
