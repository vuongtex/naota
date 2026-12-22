# Kết nối & số liệu kinh doanh

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/09-connections-and-business-data.md)*

Trang **Kết nối dữ liệu** là nơi bạn nối Naota với các công cụ bạn đang dùng: Pancake POS, Zalo, Webcake Landing, Botcake, quảng cáo Meta/Google/TikTok, lịch, CRM... Nối xong, Naota đọc được số liệu THẬT, và nếu bạn cho quyền thì thao tác thật trên các công cụ đó. Trang này chỉ cách nối một dịch vụ từ Kho, nối nhiều tài khoản, phân quyền, xem nhật ký, và cách đọc số liệu.

> **Phần lớn dịch vụ giờ nằm trong Naota Store, không còn đi kèm app.**
>
> App chỉ cài sẵn **Composio**, **bộ Google** (Lịch, Gmail, Drive/Docs, Sheets, Tasks, Keep, Ads, Search Console, Maps, NotebookLM), **Zalo**, **Botcake**, **Substack**, và ô **Tự thêm kết nối (nâng cao)**.
>
> Các dịch vụ khác nhắc trong trang này (Pancake POS, Shopify, Meta Ads, Facebook Trang, TikTok Ads, Slack, Lark, n8n, Hostinger, Webcake...) vẫn dùng y như cũ, chỉ thêm MỘT bước đầu: mở tab **Chợ ứng dụng** trên trang Kết nối dữ liệu, tìm dịch vụ, bấm **Cài vào máy**. Sau đó dịch vụ hiện ở tab **Kết nối có sẵn**, và mọi hướng dẫn bên dưới vẫn đúng.
>
> Bù lại, bản cập nhật của từng dịch vụ đến thẳng qua kho, không phải đợi bản Naota mới. Nếu bạn đã nối tài khoản từ trước, trang Kết nối dữ liệu hiện sẵn nút cài lại đúng dịch vụ đó, cài xong là kết nối cũ chạy tiếp bằng đăng nhập cũ.

## Tính năng này là gì

Bên dưới, mỗi kết nối là một "đường ống" MCP (Model Context Protocol) nối Naota với dịch vụ bên ngoài, nhưng bạn không cần biết chi tiết đó. Những điểm mới từ bản 0.9:

- **Kho kết nối có sẵn**: chọn dịch vụ, dán API key (hoặc quét QR với Zalo) là xong. Naota tự kiểm key và tự đặt tên tài khoản (ví dụ lấy đúng tên cửa hàng từ Pancake POS). Không còn phải gõ URL hay header.
- **Một dịch vụ, nhiều tài khoản**: 3 cửa hàng Pancake là 3 tài khoản trong cùng một thẻ Pancake POS. 2 số Zalo là 2 tài khoản Zalo chạy song song. Mỗi tài khoản bật tắt, phân quyền, đặt mặc định riêng.
- **Mọi bộ não dùng chung**: Claude Code, ChatGPT (Codex), OpenRouter, OpenAI API, Anthropic API và Google Gemini (API) đều dùng chung kho Kết nối này qua "hub" của Naota. Nối một lần, đổi model thoải mái. Riêng Gemini có một chỗ lệch: phần chạy bên dưới đã gọi được công cụ qua hub, nhưng trang Kết nối dữ liệu vẫn hiện dòng cảnh báo vàng "⚠ Model chính hiện là Google Gemini (API) - model này không gọi tool được. Sửa ở trang Chọn Models." vì danh sách trên giao diện chưa được cập nhật. Cứ dùng bình thường.
- **Phân quyền thật**: mỗi tài khoản có một mức quyền. Naota CHẶN thật (không chỉ nhắc bằng lời) những thao tác vượt quyền, ví dụ tạo đơn khi đang ở mức Chỉ xem.

## Mở ở đâu trong Naota

1. Vào dashboard (cổng mặc định `7777`).
2. Ở thanh bên trái, ở nhóm **Các kết nối**, bấm mục **Kết nối dữ liệu** (biểu tượng phích cắm, dòng phụ "Nơi lấy dữ liệu và công cụ").
3. Trang chia làm 3 khu:
   - **◆ Đã nối**: các tài khoản bạn đang nối, kèm ô tick "Chỉ dùng kết nối lập trong Naota (bỏ qua kết nối có sẵn trên máy)".
   - **◆ Kết nối có sẵn**: những dịch vụ đã có trên máy, sẵn sàng để nối tài khoản. Có ô "Tìm nơi cần nối…" và dãy nút lọc: **Tất cả**, Kho ứng dụng, Bán hàng, Nhắn tin, Marketing, Văn phòng, Quảng cáo, Mạng xã hội, Sáng tạo. Sáu dịch vụ Google được gom vào MỘT thẻ **Google** ghi "6 nơi", bấm **Chọn nơi cần nối** trên thẻ đó mới ra danh sách con.
   - **◆ Nguồn Claude Code và Codex đã nối sẵn**: khối GẬP SẴN ở cuối trang, dòng phụ "chỉ để xem - bấm để mở ra". Đây là những nguồn đã đăng nhập sẵn trong tài khoản Claude (đồng bộ từ claude.ai) và trong Codex CLI. Danh sách chỉ tải khi bạn bấm mở, và hơi lâu vì Naota phải kiểm từng nguồn. Chỉ để xem, không sửa ở đây được.

## Cách dùng từng bước

### 1. Nối Pancake POS (dán API key)

1. Ở **Chợ kết nối**, tìm thẻ **Pancake POS**, bấm **Nối vào**.
2. Làm theo hướng dẫn trong cửa sổ: mở Pancake POS > Cấu hình cửa hàng > Ứng dụng & API > tạo API key, rồi dán vào ô.
3. Bấm **Nối vào**. Naota tự kiểm key. Đúng thì hiện "✓ Đã nối xong: <tên cửa hàng>" và tài khoản xuất hiện ở khu Đã nối. Sai thì báo lỗi ngay tại chỗ.
4. Có nhiều cửa hàng? Bấm **＋ Nối thêm tài khoản** trên thẻ Pancake POS và dán key của shop tiếp theo. Mỗi shop một chip riêng.

Pancake POS mặc định ở mức **Chỉ xem**: Naota xem được doanh thu, đơn, khách..., nhưng không tạo đơn hay đụng tới tiền được. Muốn Naota thao tác thật thì xem phần Phân quyền bên dưới.

### 1b. Nối TTS Dropship (token lấy từ trình duyệt)

Sàn dropship.thitruongsi.com **không cấp API key**, nên thẻ này đăng nhập bằng chính token phiên của bạn trên trình duyệt. Cài **TTS Dropship** từ tab Naota Store trước, rồi:

1. Mở [dropship.thitruongsi.com](https://dropship.thitruongsi.com) và đăng nhập như thường lệ.
2. Bấm **F12** (máy Mac: Cmd + Option + I) > tab **Application** (Chrome/Edge) hoặc **Storage** (Firefox) > **Local Storage** > dòng của trang TTS.
3. Chép toàn bộ giá trị của khoá **@publicToken** (chuỗi rất dài, bắt đầu bằng `eyJ`) và dán vào ô đầu tiên. Chép thêm **@refreshToken** và dán vào ô thứ hai.
4. Bấm **Nối vào**, rồi bảo Naota "kiểm tra kết nối TTS" để nó chạy `tts_health_check`.

Ba điều nên biết trước:

- **Token sống khoảng 3 ngày, và Naota tự gia hạn** nếu bạn đã dán ô thứ hai (refresh token), y như trang web của sàn vẫn làm. Không dán ô đó thì cứ 3 ngày phải chép lại một lần. Token hỏng hay bạn đã đăng xuất khỏi sàn thì Naota nói rõ phải dán lại, chứ không lặng lẽ trả số liệu sai. Ô thứ ba "Địa chỉ gia hạn token" cứ để trống: Naota đã biết sẵn địa chỉ đó.
- **Sàn không cho sửa đơn đã tạo.** Vì vậy các tool lên đơn, huỷ đơn và đánh giá đều bắt **xác nhận hai bước**: lần gọi đầu chỉ trả bản xem trước (khách, hàng, giá, phí ship, lãi ước tính), xác nhận xong Naota mới tạo thật. Đây là chốt nằm trong mã, không phải lời nhắc.
- **Không có đường rút tiền.** Gói chỉ đọc được biểu phí rút. Muốn rút thì vào ví trên web của sàn.

Mặc định ở mức **Chỉ xem**: tìm hàng, xem đơn, tra vận đơn, xem tiền về. Muốn Naota lên đơn thay bạn thì nâng lên **Được làm hết** trên chip tài khoản, và đọc kỹ ô cảnh báo rủi ro ở đó.

### 2. Nối Zalo (quét QR)

Máy chạy Naota cần có Node.js 20 trở lên (tải ở nodejs.org, cài một lần).

1. Ở Chợ kết nối, bấm **Nối vào** trên thẻ **Zalo Agent MCP**.
2. Đọc cảnh báo rủi ro: đây là công cụ KHÔNG chính thức, tài khoản Zalo có thể bị hạn chế hoặc khoá, nên dùng tài khoản phụ. Bấm "Tôi biết rủi ro, cho xem mã QR".
3. Mở Zalo trên điện thoại > biểu tượng QR ở góc trên > quét mã trên màn hình Naota.
4. Quét xong, tài khoản tự hiện ra. Nối thêm số Zalo khác bằng **＋ Nối thêm tài khoản**. Các tài khoản chạy tách riêng, không ảnh hưởng nhau.

Zalo mặc định ở mức Được làm hết để dùng được tool gửi tin. Bạn hạ xuống Viết nháp hoặc Chỉ xem được trên chip tài khoản. Bản tích hợp mới dùng thẳng mười một tool của `naota-zalo`, không còn listener hay webhook riêng, cũng không chuyển tiếp tin sang Telegram nữa. Xem [hướng dẫn Zalo Agent MCP](12-zalo.md).

### 3b. Nối Slack, Systeme.io, Lark

- **Slack** (MCP chính chủ, chỉ cần đăng nhập trong dashboard): Slack bắt MCP phải đi qua một app của chính bạn, nên lần đầu hơi nhiều bước. Vào api.slack.com/apps tạo app trong workspace. Ở "OAuth & Permissions", thêm Redirect URL `http://localhost:7777/connect/oauth/callback` (chạy VPS thì thêm địa chỉ tên miền) và thêm các "User Token Scopes" (search, channels, users, chat:write, canvases...). Rồi chép Client ID và Secret dán vào cửa sổ kết nối. Workspace bắt duyệt app thì cần admin chấp thuận. Mặc định Chỉ xem, muốn gửi tin phải nâng Được làm hết.
- **Systeme.io** (MCP chính chủ, dán key là xong): vào systeme.io > Cài đặt hồ sơ > "MCP & API keys" > tạo MCP key (hạn tối đa 90 ngày), rồi dán vào. Naota quản lý được liên hệ, tag, newsletter, phễu. Mặc định Chỉ xem.
- **Lark** (MCP chính chủ, chạy trên máy, cần Node.js 18 trở lên): nhắn tin, tài liệu, bảng dữ liệu Base, wiki, danh bạ trong Lark. Tạo một Lark app ở open.larksuite.com/app, cấp quyền (im, docx, bitable, contact...), lấy App ID và App Secret dán vào. Naota chỉ làm được trong đúng phạm vi quyền bạn cấp cho app. Mặc định Chỉ xem; gửi tin và cấp quyền file thì phải nâng Được làm hết.

### 3c. Nối Shopify (tra cứu cửa hàng)

Cửa hàng Shopify nào cũng có sẵn một MCP công khai theo chuẩn UCP, nên đây là kết nối dễ nhất trong kho: **không cần API key, không phải cài app, và không cần bạn là chủ shop**.

1. Ở **Chợ kết nối**, tìm thẻ **Shopify**, bấm **Nối vào**.
2. Dán địa chỉ cửa hàng (tên miền riêng hay dạng `...myshopify.com` đều được). Thiếu `https://`, thừa dấu gạch chéo, hay dán nguyên link trang sản phẩm cũng không sao, Naota tự cắt về đúng tên miền.
3. Ô **hồ sơ agent UCP** đã điền sẵn, cứ để nguyên rồi bấm Nối vào.

Naota tra được sản phẩm, giá, tồn kho, và dựng sẵn giỏ hàng để bạn bấm thanh toán. Mặc định **Chỉ xem** (chỉ tra cứu). Muốn Naota dựng giỏ hàng thật thì nâng lên **Viết nháp**.

Hai điều nên biết:

- Giỏ hàng **chưa phải là đơn hàng** và chưa trừ tiền. Shopify trả về một đường link để người thật bấm vào thanh toán. Naota không khai khả năng thanh toán nên không tự trả tiền được.
- Đây là kênh **công khai của cửa hàng**, không phải trang quản trị. Nó không cho xem doanh thu, đơn hàng hay khách hàng của shop.

Ô hồ sơ agent UCP dùng để làm gì: Shopify bắt mỗi lần gọi phải kèm đường dẫn tới một tờ khai "agent này làm được những gì", để cửa hàng tải về và thoả thuận. Naota tự đính kèm ở mọi lần gọi, bạn không phải làm gì. Chỉ sửa ô đó khi muốn dùng tờ khai riêng.

### 3. Nối Webcake Landing, Botcake

- **Webcake Landing**: lấy JWT ở webcake.io > Cài đặt > Mã truy cập > Tạo API keys, rồi dán vào. Naota sẽ thiết kế và sửa landing page theo lời bạn nói. Cần Node.js 18 trở lên.
- **Botcake**: mở Botcake > Cấu hình > Tích hợp > Public API > Tạo API Key, rồi dán Page ID và key. Naota đọc được khách hàng, tag, flow, và (nếu ở mức Được làm hết) gửi flow tới khách.

### 4. Nối bộ Google (Sheets, Search Console, Maps, Lịch, Gmail, Workspace, Tasks, Keep)

Trừ Search Console và Google Maps (mỗi cái một thẻ riêng), các dịch vụ Google nằm chung trong một thẻ **Google** ở Chợ kết nối (ghi "6 nơi"). Bấm **Chọn nơi cần nối** để mở danh sách rồi chọn cái cần nối. Đã tạo OAuth client cho một dịch vụ thì các dịch vụ sau chỉ cần bấm **Dùng tiếp key này**, không phải vào Google Cloud nữa.

- **Google Sheets**: đổ báo cáo doanh thu, tồn kho, công nợ ra bảng tính. Tạo một service account trong Google Cloud (cửa sổ kết nối có hướng dẫn), chia sẻ thư mục Drive cho email của service account đó, rồi dán nội dung file key JSON và ID thư mục. Không phải đăng nhập gì thêm.
- **Google Search Console**: số liệu SEO của website (khách tìm từ khoá gì, bấm bao nhiêu lần). Cũng dán service account JSON, và thêm email đó làm người dùng trong Search Console.
- **Google Maps** (thẻ riêng; MCP chính chủ của Google tên Maps Grounding Lite, chạy trên máy chủ Google nên dùng được cả trên VPS): tìm quán, cửa hàng, đối thủ quanh một khu vực kèm link Maps, tính đường đi và thời gian, xem thời tiết và chất lượng không khí.
  - Chỉ cần MỘT API key, không có màn hình đăng nhập. Trong Google Cloud, chọn một project **đã bật thanh toán (Billing)**, bật **Maps Grounding Lite API**, tạo API key ở Credentials (nên khoá key chỉ dùng cho API đó), dán vào rồi bấm Nối vào.
  - Lúc bấm Nối vào, **Thử kết nối**, hay **Lưu và thử ngay** sau khi đổi key, Naota tra thử một địa chỉ thật. Key sai hay chưa bật API là báo đỏ ngay, và đèn trạng thái giữ màu đỏ tới khi key được sửa.
  - Mọi công cụ đều chỉ đọc, nên mức mặc định **Chỉ xem** là đủ. Google tính hạn mức và phí theo project, và dịch vụ còn ở mức thử nghiệm (Experimental), nên tên công cụ có thể thay đổi.
- **Google Calendar** và **Gmail** (2 kết nối riêng; MCP chính chủ của Google, chạy trên máy chủ Google nên dùng được cả trên VPS):
  - Calendar xem lịch, tìm giờ trống, tạo, sửa, xoá sự kiện, nhắc hẹn. Gmail đọc và tìm thư, soạn NHÁP, gắn nhãn. Điểm an toàn: ở mức Chỉ xem và Viết nháp, Naota không gửi được thư nào, thư dừng ở bản nháp để bạn tự bấm gửi. Muốn Naota gửi thật thì nâng lên Được làm hết.
  - Cần tạo OAuth client một lần: console.cloud.google.com > Thông tin xác thực > OAuth client ID loại "Ứng dụng web", thêm URI chuyển hướng đúng như cửa sổ kết nối ghi, và thêm email của bạn vào Test users. Dán Client ID và Secret, bấm Nối vào là trình duyệt mở ra cho bạn đăng nhập Google. Calendar và Gmail dùng CHUNG một OAuth client, chỉ cần bật thêm API tương ứng.
  - Cả hai mặc định Chỉ xem. Nâng lên Viết nháp để tạo sự kiện và soạn nháp; Được làm hết mới xoá được sự kiện.
  - **Phải khai đủ phạm vi quyền** ở trang Quyền dữ liệu (Data Access) của Google Auth Platform. Server MCP của Google không chấp nhận mỗi phạm vi gộp `calendar`; riêng việc tìm giờ trống đòi đúng `calendar.events.freebusy`. Thiếu nó thì đăng nhập vẫn xanh, nhưng hễ kiểm tra rảnh bận là báo thiếu quyền, và xoá đi cài lại cũng không chữa được. Cửa sổ kết nối có sẵn đủ danh sách để dán.
- **Google Workspace** (Gmail, Lịch, Drive, Docs, Sheets trong 1 kết nối, chạy trên máy):
  - Cần tạo OAuth client trong Google Cloud một lần (khoảng 10 phút, cửa sổ kết nối hướng dẫn từng bước), loại "Ứng dụng dành cho máy tính", nên KHÔNG phải khai URI chuyển hướng như hai thẻ trên.
  - **Chỉ dùng được trên máy có màn hình**: lần đầu Naota gọi tool, trình duyệt của chính máy chạy Naota mở ra để bấm đồng ý. Cài trên VPS thì dùng hai kết nối Calendar và Gmail ở trên.
  - Bật API cho từng dịch vụ định dùng (Gmail, Calendar, Drive, Docs là bốn cái cơ bản; thêm Sheets, Slides, Forms, People, Tasks nếu cần). Quên cái nào thì đúng nhóm công cụ đó báo lỗi, phần còn lại vẫn chạy. Nên điền luôn ô email Google; để trống thì mỗi lần gọi tool, server lại hỏi dùng tài khoản nào.
  - Mặc định ở mức Viết nháp: Naota soạn nháp thư, tạo lịch, tạo tài liệu được, nhưng KHÔNG tự gửi thư hay xoá gì. Chọn **Cho làm hết** phải xác nhận rủi ro.
  - Chọn cái này nếu muốn có CẢ Drive, Docs, Sheets trong một chỗ. Chỉ cần Lịch và Gmail thì 2 kết nối riêng ở trên gọn hơn (ít công cụ, chạy trên máy chủ Google, dùng được trên VPS).
- **Google Tasks** (việc cần làm, chạy trên máy qua `uvx`): xem danh sách, thêm việc, đặt hạn, đánh dấu xong. Chỉ xin quyền Tasks, không đọc được Gmail hay Drive. Dùng chung OAuth client với Google Workspace, chỉ cần bật thêm Google Tasks API cho project và tạo client loại "Ứng dụng dành cho máy tính". Mặc định **Viết nháp**: ở mức này Naota đã tạo, sửa, đánh dấu xong và xoá được từng việc lẻ. Được làm hết mới có thêm quyền tạo, đổi tên, XOÁ cả danh sách (xoá danh sách là mất hết việc bên trong, không hoàn tác). Chạy chung server với Google Workspace nên cũng **chỉ dùng được trên máy có màn hình**: lần đầu Naota gọi tool, trình duyệt trên máy chạy Naota mở ra để bạn bấm đồng ý.
- **Google Workspace và Google Tasks khi chạy Naota bằng Docker trên máy tính** (Docker Desktop Windows/macOS): sau khi bạn bấm đồng ý, Google chuyển trình duyệt về `localhost:8000` trên máy bạn, nên container phải mở cổng 8000. Làm một lần trong thư mục Naota: tải `docker-compose.google.yml` rồi chạy `docker compose -f docker-compose.yml -f docker-compose.google.yml up -d`. Cổng này chỉ mở cho chính máy đó, không ra mạng. Phần bên trong container Naota tự lo. Bấm Nối vào lần đầu sẽ thấy lời nhắc này; làm xong thì bấm Nối vào lần nữa.
- **Google Keep** (ghi chú, chạy trên máy qua `uvx`): tìm ghi chú, tạo ghi chú và danh sách việc, gắn nhãn, ghim, lưu trữ.
  - **Đọc kỹ trước khi nối**: Keep không có API chính chủ, nên kết nối này phải dùng **master token có TOÀN QUYỀN tài khoản Google** (Gmail, Drive, Photos), không phải OAuth giới hạn phạm vi như Gmail hay Lịch. Naota chỉ thao tác ghi chú, nhưng token đó mà lộ là mở cả tài khoản.
  - Cách nối: bật xác minh 2 bước, tạo App Password 16 ký tự, rồi dán email và chuỗi đó vào. Naota đổi lấy token và KHÔNG lưu lại App Password.
  - Ô `unsafe_mode` để trống thì Naota chỉ sửa được ghi chú do chính nó tạo. Gõ `true` thì sửa được mọi ghi chú, kể cả ghi chú bạn tự viết. Mặc định **Chỉ xem**.
- **Google NotebookLM** (chạy trên máy qua `uvx`): liệt kê notebook, đọc nguồn bên trong, hỏi đáp ngay trong notebook, thêm nguồn, lưu ghi chú, tạo tóm tắt hoặc audio ở Studio.
  - **Đọc kỹ trước khi nối**: NotebookLM chưa có API chính chủ, nên kết nối này mượn **cookie phiên trình duyệt** của bạn. Nó tương đương một lần đăng nhập tài khoản Google, không phải OAuth giới hạn phạm vi như Gmail hay Lịch.
  - Cách nối: trên **máy cá nhân có trình duyệt** (không làm được trên VPS), chạy `uvx --from "notebooklm-py[browser]" notebooklm login`, đăng nhập Google rồi mở NotebookLM một lần. Sau đó mở file `~/.notebooklm/profiles/default/storage_state.json` vừa được tạo, chép toàn bộ nội dung và dán vào ô trong cửa sổ kết nối. Phiên hết hạn thì chạy lại lệnh đó và dán chuỗi mới.
  - Mặc định **Chỉ xem**. Mức Viết nháp mới cho hỏi đáp và tạo tóm tắt (tốn hạn mức NotebookLM). Mức Được làm hết mới cho xoá notebook và chia sẻ ra ngoài. Thư viện bên dưới (`notebooklm-py`) là bản không chính thức, nên Google đổi giao thức lúc nào cũng có thể làm kết nối này hỏng.

Mẹo: nếu chỉ cần Gmail, Lịch, Drive và bạn dùng engine Claude Code, cách nhanh hơn là bấm Connect ngay trong app Claude (claude.ai > Settings > Connectors). Naota tự thấy chúng trong khối gập **◆ Nguồn Claude Code và Codex đã nối sẵn** ở cuối trang.

Engine ChatGPT (Codex) cũng vậy. MCP bạn đăng ký thẳng trong Codex CLI (`codex mcp add <tên> --url https://...` cho server HTTP, hoặc `codex mcp add <tên> -- <lệnh>` cho server stdio) được engine ChatGPT tự nạp khi chạy, và cũng hiện trong khối gập đó (danh sách Codex nằm ngay dưới danh sách Claude Code). Server đăng nhập kiểu OAuth thì chạy `codex mcp login <tên>` một lần trong terminal. Server OAuth thêm ở form "Tự thêm kết nối (nâng cao)" của Naota được đăng ký vào cả hai CLI (Claude Code lẫn Codex), nên đổi engine không mất công cụ.

### 5. Nối quảng cáo (Meta Ads, Google Ads, TikTok Ads)

Cả 3 mặc định ở mức **Chỉ xem**: Naota xem báo cáo, phân tích chi phí và hiệu quả, nhưng không đụng được vào chiến dịch.

- **Meta Ads (Facebook & Instagram)**: Naota gọi thẳng Marketing API của Meta bằng một app Meta do CHÍNH BẠN tạo. CHỈ ĐỌC số liệu, không tiêu tiền. Cách tạo app ở phần bên dưới. Kho đã bỏ thẻ MCP chính chủ của Meta, vì bản đó đang beta giới hạn và Meta không cho tự kết nối. Máy đã cài thẻ đó thì vẫn dùng như cũ.
- **Google Ads**: MCP chính chủ của Google, chỉ đọc hoàn toàn (truy vấn số liệu GAQL: chiến dịch, chi phí, chuyển đổi, từ khoá). Đây là kết nối kỹ thuật nhất trong kho, cần bốn thứ:
  - developer token (lấy trong Google Ads API Center của tài khoản quản lý MCC, mức Explorer là đủ để đọc);
  - một project Google Cloud đã bật Google Ads API;
  - một OAuth client ID loại **"Ứng dụng web"**;
  - trong client đó phải thêm URI chuyển hướng `http://localhost:7777/connect/oauth/callback` (chạy VPS thì thêm cả `https://<tên-miền>/connect/oauth/callback`).

  Điền xong, bấm nút đăng nhập trên giao diện là trình duyệt mở ra cho bạn cấp quyền. **Naota tự dựng file đăng nhập, KHÔNG cần cài Google Cloud CLI và không phải chạy lệnh nào.** Ai đã tự chạy `gcloud` từ trước thì dán thẳng nội dung file `application_default_credentials.json` vào ô cuối cho nhanh. Chạy quảng cáo qua agency hay MCC thì điền thêm ID tài khoản quản lý. Gặp cảnh báo "ứng dụng chưa được xác minh" thì bấm Nâng cao > Tiếp tục, vì đây là app của chính bạn.
- **TikTok Ads**: TikTok chưa mở MCP chính chủ (mới công bố ở TikTok World tháng 5/2026), nên Naota dùng server cộng đồng chạy trên Marketing API chính thức, chỉ đọc hoàn toàn (tài khoản, chiến dịch, báo cáo). Tạo app Marketing API ở business-api.tiktok.com, lấy App ID, Secret và Access Token dán vào. Khi TikTok mở bản chính chủ thì kho sẽ thay.

Google Ads và TikTok Ads chạy trên máy qua công cụ `uv`, nên máy chạy Naota cần cài một lần: `winget install astral-sh.uv` (Windows), hoặc xem docs.astral.sh/uv. Riêng **Google Ads cần thêm Git** trên máy chạy Naota, vì `uvx` tải server thẳng từ GitHub. Thiếu Git là kết nối hỏng ngay, dù đã có `uv`.

#### Nối Meta Ads qua Graph API (tự tạo Facebook App), làm 1 lần, khoảng 10 phút

Đây là cách tự làm được ngay, không phụ thuộc bản beta MCP của Meta. Bạn tạo một Facebook App của riêng mình, Naota dùng nó để đọc số liệu tài khoản quảng cáo của bạn. Vì app do chính bạn tạo và để ở chế độ thử nghiệm, bạn tự cấp được quyền đọc mà KHÔNG cần Meta duyệt.

**Trước tiên: xem bạn đang ở giao diện nào.** Meta đang chuyển dần trang quản lý ứng dụng sang bản mới, nên hai người mở cùng lúc có thể thấy hai kiểu menu khác nhau. Nhìn **cột trái** trong trang app:

- Có mục **"Sản phẩm"** (Products): đó là **giao diện CŨ**.
- Có mục **"Trường hợp sử dụng"** (Use cases) và KHÔNG có mục "Sản phẩm": đó là **giao diện MỚI**.

Hai bản làm giống nhau ở mọi bước, chỉ khác đúng chỗ mở phần Đăng nhập bằng Facebook (bước 2). Tìm mãi không thấy "Sản phẩm" hay "Đăng nhập bằng Facebook cho doanh nghiệp" thì gần như chắc chắn bạn đang ở bản mới, không phải do thiếu quyền hay do Business Manager chưa xác minh.

1. Vào [developers.facebook.com/apps](https://developers.facebook.com/apps) > **Create App**. Chọn loại **Business** (hoặc "Other"), đặt tên tuỳ ý (ví dụ "Naota đọc ads").
2. Mở phần **Đăng nhập bằng Facebook**, tuỳ giao diện:
   - **Bản CŨ**: **Sản phẩm > Thêm sản phẩm** > thêm **Đăng nhập bằng Facebook** (bản THƯỜNG, KHÔNG phải bản "cho doanh nghiệp"), rồi bấm **Cài đặt**.
   - **Bản MỚI**: ở cột trái chọn **Trường hợp sử dụng** > mở **"Xác thực và yêu cầu dữ liệu từ người dùng qua phương thức Đăng nhập bằng Facebook"** > **Tùy chỉnh** > **Cài đặt**. Mục này thường có sẵn khi tạo app, bạn không phải thêm gì.
3. Ô **URI chuyển hướng OAuth hợp lệ** (Valid OAuth Redirect URIs) **làm khác nhau tuỳ nơi bạn cài Naota**:
   - **Cài trên máy cá nhân** (địa chỉ `localhost`): **bỏ qua ô này.** Khi app ở Chế độ phát triển, Meta **tự cho phép** chuyển hướng về localhost, nên ô này cố ý không nhận localhost. Meta ghi chú ngay tại đó: "Khi ở chế độ phát triển, hệ thống sẽ tự động cho phép http://localhost chuyển hướng và bạn không cần phải thêm vào đây." Không điền được là **đúng**, không phải lỗi, cứ đi tiếp. Chỉ cần nhớ mở Naota bằng địa chỉ **localhost**, không phải 127.0.0.1.
   - **Cài trên VPS hoặc tên miền riêng**: **bắt buộc phải điền**. Dán đúng địa chỉ https của bạn rồi Lưu, ví dụ `https://naota.tenmiencuaban.com/connect/oauth/callback`. Ngoài localhost, Meta không tự cho phép và còn bắt buộc **https**. Thiếu bước này thì đăng nhập bị từ chối.
   - **Đừng tự gõ tay**: hộp thoại Kết nối của Naota có ô địa chỉ kèm nút **Chép lại**, tạo sẵn ĐÚNG địa chỉ theo tên miền của máy bạn. Bấm Chép lại rồi dán nguyên văn. Facebook bắt khớp **từng ký tự** (kể cả dấu `/` cuối), lệch một chữ là báo **"URL bị chặn"**.
   - **Thêm một việc cho VPS hoặc tên miền riêng**: vào **Cài đặt ứng dụng > Thông tin cơ bản**, ô **Miền ứng dụng** (App Domains), điền tên miền trần, ví dụ `naota.tenmiencuaban.com` (KHÔNG có `https://`, KHÔNG có dấu `/`), rồi kéo xuống cuối trang bấm **Lưu thay đổi**. Hộp thoại Kết nối của Naota cũng có nút Chép lại sẵn tên miền này. Thiếu bước này thì Facebook báo **"Không thể tải URL - Miền của URL này không được đưa vào miền của ứng dụng"**.
   - Đừng vào "Cài đặt ứng dụng > Nâng cao", đó là chỗ khác, không liên quan.
4. Giữ app ở chế độ **Development** (công tắc trên cùng để ở "In development"). Bạn phải là **Admin** của app và của tài khoản quảng cáo muốn đọc. Khi đó quyền `ads_read` tự cấp được, không cần App Review.
5. **Bỏ qua "Xác minh doanh nghiệp" và "Xét duyệt ứng dụng"**, dù bảng "Việc cần làm" của app có gợi ý. Hai bước đó chỉ cần khi app của bạn phục vụ doanh nghiệp KHÁC truy cập dữ liệu của họ. Bạn tự dùng cho tài khoản của mình thì không cần, làm chỉ mất thêm nhiều ngày chờ duyệt.
6. Vào **App settings > Basic**, chép **App ID** và **App Secret**.
7. Về Naota, trang **Kết nối dữ liệu** > thẻ **Meta Ads (Facebook & Instagram)** > dán App ID và App Secret > **Nối vào**. Trình duyệt mở trang Facebook để bạn đồng ý. Xong thì quay lại Naota bấm làm mới.

Nối xong, hỏi Naota bằng lời: "tài khoản quảng cáo Facebook của tôi tuần này tiêu bao nhiêu, hiệu quả thế nào?". Naota có sẵn các công cụ đọc: danh sách tài khoản quảng cáo, hiệu suất theo kỳ (chi tiêu, hiển thị, click, CTR, CPC, reach, chuyển đổi), và danh sách chiến dịch. Tất cả CHỈ ĐỌC: Naota không tạo hay sửa chiến dịch, không tiêu tiền của bạn.

Về thời hạn: token Facebook sống khoảng 60 ngày, và Naota tự gia hạn khi bạn còn dùng. Lâu quá không dùng mà token hết hạn thì chỉ cần bấm Nối lại để đăng nhập Facebook một lần nữa.

### 5b. Nối Facebook Trang và Theo dõi Facebook

Hai kết nối này nằm ở nhóm **Mạng xã hội** trong Kho, và dùng cho hai việc khác hẳn nhau:

- **Facebook Trang (đăng bài, bình luận)**: quản lý Trang hay Fanpage của CHÍNH bạn khi bạn nhờ. **Kho đã gỡ thẻ này**: nối Fanpage ở thẻ Facebook Messenger trên trang Kết nối dữ liệu là dùng được cả tin nhắn, bình luận lẫn đăng bài ([31 - Messenger](31-messenger.md)). Máy đã cài thẻ này thì vẫn dùng như cũ, phần sau chỉ dành cho trường hợp đó.
  - Ở mức Chỉ xem: xem danh sách Trang, bài và bình luận. Nâng lên Được làm hết: đăng bài chữ, ảnh, album nhiều ảnh, video, sửa bài đã đăng, trả lời và xoá bình luận.
  - Cách nối giống hệt Meta Ads (Graph API) ở trên, và **dùng lại được đúng Facebook App đó**, chỉ phải bật thêm quyền Trang. Khi Facebook hỏi quyền, nhớ TICK chọn các Trang.
  - Mặc định **Chỉ xem**. Xoá bài là không hoàn tác được (Trang không có thùng rác), nên chỉ nâng lên Được làm hết khi thật sự cần Naota đăng bài.
- **Theo dõi Facebook (Apify)**: theo dõi Trang và Nhóm **công khai** của người khác để tìm bài viral, trả về số share, react, bình luận để lọc bài nổi. Điểm quan trọng: nó quét qua dịch vụ Apify chứ KHÔNG dùng tài khoản Facebook cá nhân của bạn, nên không lo bị khoá, và chạy tốt trên VPS cả ngày đêm. Cách nối: đăng ký apify.com, vào Console > Settings > API & Integrations, chép "Personal API token" rồi dán vào. Phí tính theo lượt quét, khoảng 2.6 USD cho 1000 bài. Kết nối này **chỉ đọc**, không có đường ghi. Nhóm KÍN chưa hỗ trợ (sẽ cần thêm cookie).

### 5c. Các kết nối khác trong kho

- **Composio** (nhóm Kho ứng dụng): một kết nối mở ra nhiều app (Gmail, Notion, Sheets, GitHub, Linear, Slack...).
  - Trong Composio vào **For You → Connect my agent**, lấy consumer key `ck_*` dành cho MCP client rồi dán vào Naota. Naota dùng `https://connect.composio.dev/mcp` với header `x-consumer-api-key`. Project API key `ak_*` và MCP server tạo trong Platform thuộc một luồng khác.
  - Nối app ở **For You → Connect Apps**. Đã đổi key thì bấm **Nối lại** trên thẻ Composio trong Naota để cập nhật key, rồi **Kiểm tra**. Kết nối lại riêng Calendar không đổi key Naota đã lưu.
  - **Về quyền**: mọi hành động của mọi app đều đi qua MỘT tool chung của Composio, nên Naota soi từng lệnh bên trong theo tên lệnh (LIST, GET, FETCH, SEARCH... là đọc). Mức Chỉ xem (mặc định) đọc được dữ liệu các app đã nối và xem các tài khoản đã nối; lệnh nào không chắc là đọc thì bị chặn. Muốn Naota sửa, gửi hay xoá thì nâng **Được làm hết**, và khi đó Naota làm được MỌI hành động trên các app bạn đã nối.
- **Higgsfield** (nhóm Sáng tạo): tạo và chỉnh ảnh, video bằng AI: sinh ảnh, sinh video, làm nét, mở rộng khung hình, xoá nền, cắt nhân vật. Đăng nhập một chạm, không phải tạo app hay dán key: bấm **Nối vào**, đăng nhập tài khoản Higgsfield và cấp quyền. Mỗi lần tạo hay chỉnh đều **tiêu credit trả trước** trong tài khoản Higgsfield của bạn. Mặc định Viết nháp (tạo được ngay, chặn xoá và thanh toán). Muốn Naota chỉ xem lịch sử cho đỡ tốn credit thì hạ xuống Chỉ xem.
- **X (Twitter)** (nhóm Mạng xã hội): tìm và đọc bài đăng, xem hồ sơ và số liệu công khai qua MCP chính chủ của X. Vào developer.x.com > Developer Portal > Projects & Apps > tab "Keys and tokens" > Generate **Bearer Token**, rồi dán vào. Đây là token chỉ dành cho app nên **chỉ đọc**, chưa đăng bài được.
- **Substack** (nhóm Marketing): soạn và đăng bài viết, newsletter bằng lời. Naota gọi thẳng API Substack bằng Python có sẵn, nên KHÔNG phải cài Node.
  - Cần ba thứ: địa chỉ trang Substack của bạn, session token (cookie `substack.sid` lấy trong DevTools) và User ID. Nút **Hướng dẫn** trong cửa sổ kết nối mở một trang có trợ lý lấy nhanh User ID và địa chỉ trang.
  - Mặc định **Viết nháp**: chỉ tạo nháp, chưa đăng, chưa gửi ai. Muốn Naota đăng bài THẬT thì phải nâng lên Được làm hết. Kể cả khi đó, bài mặc định chỉ đăng lên web; chỉ khi bạn nói rõ "gửi email cho người đăng ký" Naota mới bật cờ gửi thư, và thư đã gửi thì không thu lại được.
  - Session token có toàn quyền tài khoản Substack, hãy giữ kín như mật khẩu.

### 6. Quản lý một tài khoản (chip)

Bấm vào chip tài khoản ở khu Đã nối để mở menu:

- **Thử kết nối**: gọi thử, báo có bao nhiêu công cụ dùng được.
- **Dùng làm mặc định**: khi một dịch vụ có nhiều tài khoản, Naota ưu tiên tài khoản mặc định nếu bạn không nói rõ shop nào.
- **Đặt lại tên**, **Cho nghỉ tạm**, **Gỡ kết nối**.
- **Sửa quyền**: xem phần Phân quyền.
- **Chặn một số tool**: cho người rành, gõ tên tool muốn cấm hẳn.
- **Xem nhật ký gọi tool**: xem Naota đã gọi gì, lúc nào, bị chặn gì.

### 7. Phân quyền 3 mức (quan trọng)

Mỗi tài khoản có một mức quyền, và Naota chặn THẬT ngay tại chỗ:

- **Chỉ xem**: chỉ xem số liệu. Tạo đơn, sửa dữ liệu, gửi tin... đều bị chặn. An toàn nhất, là mặc định cho POS.
- **Viết nháp**: được ghi và sửa dữ liệu thường (ghi chú, sản phẩm...), nhưng vẫn CHẶN các việc liên quan tiền, đơn, gửi tin.
- **Được làm hết**: thao tác THẬT: tạo đơn, gửi tin, đăng trang. Bật mức này phải tick "Tôi biết là có rủi ro, và tôi tự chịu mọi hậu quả"; Zalo có cảnh báo riêng.

Naota còn hiểu cả công cụ "2 trong 1" của Pancake: cùng một tool đơn hàng, hỏi `danh sách đơn` thì cho qua, còn `tạo đơn` thì chặn nếu chưa đủ quyền.

Loop chạy nền còn bị siết thêm theo mode của loop: loop `suggest` chỉ đọc, loop `auto` không bao giờ đụng tới tiền, đơn hay gửi tin, dù tài khoản đặt quyền gì.

### 8. Tự thêm dịch vụ ngoài kho (nâng cao)

Dịch vụ chưa có trong Kho? Bấm thẻ **Tự thêm kết nối (nâng cao)** để mở form kỹ thuật như bản cũ (URL hoặc lệnh, kèm header hoặc env; hỗ trợ HTTP, SSE, stdio). Dịch vụ đăng nhập kiểu OAuth theo chuẩn MCP thì Naota tự mở trang đăng nhập và tự giữ token, chạy được cả trên VPS.

### 9. Gỡ bớt dịch vụ khỏi Kho cho gọn

Kho có 29 dịch vụ, mà thường bạn chỉ dùng vài cái. Rê chuột vào một thẻ trong Kho, góc trên bên phải hiện dấu **×**. Bấm vào là dịch vụ đó rời khỏi Kho, khỏi danh sách công cụ của mọi bộ não, và khỏi ngữ cảnh của mỗi lượt chat.

Ba điều nên biết trước khi bấm:

- **Gỡ không phải là xoá.** File của dịch vụ vẫn nằm trong bản cài, Naota chỉ ghi nhớ là bạn đã gỡ. Nhờ vậy cập nhật Naota lên bản mới **không** làm nó hiện lại, còn cài lại thì chỉ mất một cú bấm.
- **Cài lại ở khu "Gỡ xong"**, nằm dưới Kho, mặc định gập. Mỗi dịch vụ đã gỡ là một hàng có nút **Cài lại**.
- **Kết nối của bạn KHÔNG bị xoá.** Nếu đang có tài khoản nối qua dịch vụ đó, Naota hỏi lại trước khi gỡ. Gỡ rồi thì các kết nối ấy **ngừng chạy** (Naota thôi gọi chúng), nhưng vẫn nằm nguyên ở khu Đã nối, và đầu trang hiện một dải nhắc. Cài lại dịch vụ là chúng chạy tiếp, không phải nối lại từ đầu.

### 10. Chế độ "Chỉ dùng kết nối lập trong Naota" (strict)

Tick ô này ở khu Đã nối nếu muốn Naota CHỈ dùng các kết nối khai ở đây, bỏ qua MCP cài sẵn trong Claude Code trên máy. Như vậy kiểm soát chặt hơn, tránh gọi nhầm công cụ của tài khoản Claude. Lưu ý: ô này chỉ áp cho engine Claude Code (cờ strict của Claude CLI). Kho MCP gốc của Codex do lệnh codex tự quản; muốn engine ChatGPT bỏ một server gốc thì gỡ bằng `codex mcp remove <tên>`.

## Đọc số liệu

Vẫn như trước: hỏi thẳng trong chat ("hôm nay bán được bao nhiêu, so với hôm qua thế nào?"). Naota gọi đúng nguồn, trả lời theo công thức số liệu + so kỳ trước + nguyên nhân + đề xuất, và tự đưa 3 đến 6 chỉ số lên bảng số liệu ở cột trái trang Naota. Số của kỳ đã đóng được lưu cache trong `05 - Data Cache/` của brain. Có nhiều shop thì nói rõ tên shop, không nói thì Naota dùng tài khoản mặc định.

## Mẹo

- Đặt tên tài khoản theo cửa hàng để dễ gọi trong chat ("shop Hoa" thay vì "shop 2").
- POS cứ để Chỉ xem nếu bạn chỉ cần xem báo cáo, khỏi lo Naota lỡ tạo đơn.
- Tin nhắn đầu tiên sau khi bật máy có thể hơi chậm với các kết nối chạy trên máy (Zalo, Webcake) vì phải khởi động công cụ. Các lượt sau nhanh hơn vì Naota giữ kết nối sống.
- Khi nghi Naota "làm gì đó lạ", chỗ đầu tiên nên xem là mục Xem nhật ký gọi tool.

## Khi gặp trục trặc

- **Facebook báo "URL bị chặn" lúc đăng nhập**: redirect URI trong app Facebook chưa khớp. Mở hộp thoại Kết nối của Naota, bấm **Chép lại** ở ô địa chỉ chuyển hướng, dán NGUYÊN VĂN vào ô "URI chuyển hướng OAuth hợp lệ" (Đăng nhập bằng Facebook > Cài đặt) rồi Lưu. Đừng gõ tay, Facebook bắt khớp từng ký tự.
- **Facebook báo "Không thể tải URL - Miền của URL này không được đưa vào miền của ứng dụng"**: thiếu Miền ứng dụng. Vào Cài đặt ứng dụng > Thông tin cơ bản > ô "Miền ứng dụng", dán tên miền trần (không https, không dấu /; hộp thoại Kết nối có nút Chép lại sẵn), rồi bấm "Lưu thay đổi" ở cuối trang.
- **Dán key báo "Key chưa đúng hoặc chưa đủ quyền"**: tạo lại API key trong dịch vụ rồi dán lại. Với Pancake, xem key có thuộc đúng cửa hàng không.
- **Zalo báo "Cần cài Node.js 20+"**: cài Node.js từ nodejs.org rồi thử lại.
- **Google Ads hay TikTok Ads báo không kết nối được**: xem máy đã cài `uv` chưa (`winget install astral-sh.uv`). Riêng **Google Ads phải có cả Git**, vì `uvx` kéo server từ GitHub: thiếu Git thì có `uv` cũng hỏng. Lần nối đầu phải tải gói nên có thể chậm, bấm Thử kết nối lại sau 1 đến 2 phút.
- **Thẻ Meta Ads cũ (MCP chính chủ, đã cài từ trước) báo "chưa cho kết nối tự phục vụ / DCR"**: đúng với thực tế, không phải lỗi máy bạn. MCP do Meta chạy đang beta và chỉ nhận vài ứng dụng được Meta cấp phép sẵn. Gỡ thẻ đó và dùng thẻ **Meta Ads (Facebook & Instagram)** ở trên.
- **Meta Ads (Graph API) báo "Facebook từ chối / redirect_uri"**: kiểm tra theo nơi cài.
  - Chạy trên **máy cá nhân**: (1) app phải đang ở chế độ Development, chính điều này khiến localhost được chấp nhận, rời khỏi Development là hỏng ngay; (2) mở Naota bằng địa chỉ `localhost`, không phải 127.0.0.1; (3) App ID và App Secret dán đúng.
  - Chạy trên **VPS hoặc tên miền**: ô Valid OAuth Redirect URIs phải điền đúng địa chỉ **https** của bạn, khớp từng ký tự, kể cả đường dẫn `/connect/oauth/callback`.
- **Không điền được localhost vào ô "URI chuyển hướng OAuth hợp lệ"**: đúng là vậy, không phải lỗi. App ở Chế độ phát triển thì Meta tự cho phép localhost và không cho thêm tay, có ghi chú ngay cạnh ô. Bỏ qua ô đó và đi tiếp; chỉ bản chạy trên VPS hoặc tên miền mới phải điền.
- **Hiện bảng "Invalid Scopes: pages_show_list, pages_read_engagement, ..." (hoặc ads_read, business_management)**: **cứ bấm OK và đi tiếp.** Đây là cảnh báo Meta chỉ hiện cho người tạo app và **không chặn đăng nhập**; chính thông báo đó ghi "This message is only shown to developers". App còn ở Chế độ phát triển và bạn là Quản trị viên của app thì Facebook vẫn cấp đủ quyền, nên phần lớn trường hợp nối xong là dùng được ngay. Kiểm nhanh: nối xong hỏi Naota "liệt kê các Trang của tôi". Thấy đủ Trang là ổn, không phải làm gì thêm.

  **Chỉ khi** nối xong mà Naota không thấy Trang nào (hoặc không thấy tài khoản quảng cáo nào) thì mới cần thêm quyền cho app. Ở **giao diện mới**, quyền bị khoá theo trường hợp sử dụng: app tạo bằng trường hợp "Xác thực và yêu cầu dữ liệu từ người dùng" chỉ có `email` và `public_profile`. Cách thêm:
  - **Quyền Trang**: **Thêm trường hợp sử dụng** > chọn **"Quản lý mọi thứ trên Trang của bạn"** > **Tùy chỉnh** > tab **Quyền** > bấm Thêm cho `pages_read_engagement`, `pages_manage_posts`, `pages_manage_engagement`. Hai quyền `pages_show_list` và `business_management` thường đã có sẵn trong trường hợp sử dụng này.
  - **Quyền quảng cáo**: **Thêm trường hợp sử dụng** > chọn trường hợp liên quan tới quảng cáo (Marketing API) > **Tùy chỉnh** > tab **Quyền** > Thêm `ads_read` và `business_management`.
  - **Giao diện cũ**: vào **Sản phẩm > Thêm sản phẩm**, thêm **Marketing API** (cho quảng cáo) hoặc **Đăng nhập bằng Facebook** bản thường (cho Trang). Ở Chế độ phát triển bạn tự cấp được các quyền này mà không cần App Review.

  Thêm xong thì quay lại Naota bấm Nối lại là chạy.
- **Muốn cho Naota quản lý THÊM một Trang (fanpage)**: bấm **Nối lại** trên thẻ Facebook Trang. Facebook hiện lại màn **"Chọn nội dung bạn cho phép"**: tick thêm Trang mới và **giữ nguyên các Trang cũ** (bỏ tick Trang nào là Naota mất quyền Trang đó), rồi bấm Tiếp tục. Không phải xoá tài khoản đi nối lại từ đầu. Nếu Facebook vẫn nhảy thẳng qua kiểu "Tiếp tục với tên bạn" mà không cho chọn, hãy xem Naota đã lên bản mới nhất chưa: bản cũ thiếu tham số buộc Facebook hỏi lại, nên màn chọn Trang bị bỏ qua.
- **Meta Ads (Graph API) báo "không thấy tài khoản quảng cáo"**: token thiếu quyền `ads_read`, hoặc tài khoản Facebook đăng nhập không phải admin của tài khoản quảng cáo nào. Xem lại vai trò trong Business hoặc Ads Manager.
- **Trong app không thấy mục "Sản phẩm", hay không thấy "Đăng nhập bằng Facebook cho doanh nghiệp"**: bạn đang ở **giao diện MỚI** của Meta, nơi menu Sản phẩm đã được thay bằng **Trường hợp sử dụng**. Vào cột trái **Trường hợp sử dụng > Tùy chỉnh > Cài đặt** là thấy ô URI chuyển hướng. Đây KHÔNG phải do Business Manager chưa xác minh, cũng không phải do thiếu quyền; xem lại bước 2 ở phần hướng dẫn phía trên.
- **Không thấy "Đăng nhập bằng Facebook cho doanh nghiệp" dù đã tìm đúng chỗ**: bản "cho doanh nghiệp" chỉ hiện với app tạo đúng **loại Doanh nghiệp (Business)**, và loại app đã tạo thì không đổi được. Nhưng Naota dùng **Đăng nhập bằng Facebook bản THƯỜNG**, nên bạn không cần bản cho doanh nghiệp.
- **Mã QR hết hạn**: bấm thử lại để lấy QR mới (QR Zalo sống khoảng 3 phút).
- **Tool bị chặn kèm dòng "đang ở mức quyền hạn chế"**: đúng như thiết kế. Nâng quyền tài khoản trong menu chip nếu bạn thật sự muốn Naota làm việc đó.
- **Nguồn chập chờn kiểu "lên được 1 đơn, đơn thứ 2 là rớt kết nối"** (hay gặp với Pancake POS): đã sửa. Mỗi nguồn chỉ có một phiên, và mỗi lượt chat Naota lại hỏi lại danh sách tool trên chính phiên đó. Lần hỏi lại phải xếp hàng sau đơn đang chạy; chờ quá 20 giây thì bản cũ **giết cả phiên**, tức giết luôn đơn đang lên dở, rồi lượt sau nguồn biến mất khỏi hộp công cụ nên Naota báo "chưa đấu POS". Giờ nguồn đang chạy tool được để yên, và vẫn giữ danh sách tool của lần hỏi trước. Trang Kết nối dữ liệu cũng thôi báo đỏ oan lúc nguồn đang bận.
- **Sau khi cập nhật từ bản cũ**: các server MCP cũ tự chuyển thành tài khoản trên trang Kết nối dữ liệu (bản gốc được sao lưu ở `mcp_servers.v1.bak.json`), không phải khai lại.
- **Muốn quay về cách cũ** (mỗi server một mục, không qua hub): đặt `"mcp": {"hub": false}` trong `server/settings.json` rồi khởi động lại.

## Đọc thêm

- [Models & engine](10-models-va-engine.md): bộ não nào dùng được gì, đổi model ở đâu.
- [Zalo Agent MCP](12-zalo.md): đăng nhập QR, mười một tool và cách phân quyền.
- [Trò chuyện & giọng nói](02-tro-chuyen-va-giong-noi.md): hỏi số liệu bằng lời.
- [Mức dùng: token & chi phí](23-muc-dung-token.md): xem việc gọi công cụ đang tốn bao nhiêu.
