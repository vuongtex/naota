# Naota CLI - hỏi Naota từ terminal

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/24-cli.md)*

Cài một gói nhỏ lên máy tính, rồi gõ `naota "doanh thu tuần này thế nào"` ngay trong terminal, khỏi mở trình duyệt. Câu trả lời vẫn đến từ chính Naota của bạn: cùng brain, cùng bộ nhớ, cùng các MCP đã nối, cùng lịch sử hội thoại.

> **Đọc điều này trước:** Naota CLI **không có Naota bên trong**. Nó chỉ là cái ống nói, đầu bên kia phải có một máy chủ Naota đang chạy, trên chính máy này hoặc trên VPS. Không có máy chủ thì CLI không làm được gì, và nó sẽ nói thẳng như vậy chứ không báo một lỗi mạng mơ hồ.

## CLI làm được gì

- Là **kênh thứ ba**, bên cạnh dashboard web và Telegram. Vẫn một Naota, chỉ khác chỗ bạn đứng.
- Hỏi một câu rồi thoát (`naota "..."`), hoặc mở một phiên hỏi đáp liên tục (`naota chat`).
- Nối được nhiều Naota: một hồ sơ cho máy ở nhà, một cho VPS, chuyển qua lại bằng `--profile`.
- Giao việc Kanban, xem brain, xem loop, xem trạng thái máy chủ, tất cả từ terminal.
- **Dùng được trong script**: câu trả lời đi ra stdout, mọi thứ khác ra stderr. Vì thế `naota "tóm tắt tuần này" > bao-cao.md` cho ra đúng nội dung, không lẫn dòng trạng thái.
- Naota biết mình đang trả lời qua terminal nên viết khác đi: không bảng markdown, không nhúng ảnh, đường dẫn file in đầy đủ để bạn chép chạy được ngay.

## Cài đặt

Cần Python 3.9 trở lên. Gói chỉ kéo theo **một** thư viện (`httpx`), nên cài được cả trên máy chưa từng có Naota.

- Cài bản phát hành: `pip install naota-cli`
- Cài từ mã nguồn, khi đã clone repo Naota: `pip install ./cli`

Cài xong là có lệnh `naota`. Gõ `naota --help` để kiểm tra.

## Bước 1: tạo token trong dashboard

Máy chủ Naota không nhận lệnh từ bên ngoài khi chưa có token. **Không có sẵn token nào**: bạn chưa tự tạo thì cửa này vẫn đóng.

1. Mở dashboard Naota, vào **Tích hợp** (mục **Nâng cao** trong menu tài khoản ở chân thanh bên trái), chọn tab **Token API để dùng CLI**. Nó chung trang với webhook, vì cả hai đều là cửa để chương trình khác gọi vào Naota.
2. Đặt một cái tên dễ nhớ, ví dụ "laptop của anh", để sau này thu hồi thì biết mình đang thu hồi cái nào.
3. Chọn phạm vi:
   - **Chỉ để chat**: vào được `/chat`, `/version`, `/health`, `/sessions`. Đủ để hỏi đáp và xem lịch sử. Chọn cái này nếu bạn chỉ định hỏi.
   - **Được làm hết**: như đang đăng nhập bằng trình duyệt. Cần cho `naota task add`, `naota brain`, `naota loops`.
4. Bấm **Tạo token mới**. Chuỗi hiện ra **chỉ hiện một lần duy nhất**: máy chủ băm nó trước khi lưu, nên không có cách nào xem lại. Chép ngay.

Mất token thì không xem lại được, chỉ có thể tạo cái mới rồi thu hồi cái cũ. Làm vậy là có chủ ý.

## Bước 2: nối CLI với Naota của bạn

Gõ `naota login https://naota-cua-ban.com`. CLI sẽ hỏi token, bạn dán vào. Hoặc đưa token luôn trong lệnh: `naota login https://naota-cua-ban.com --token nts_xxxxx`.

CLI **thử kết nối thật** trước khi lưu. Địa chỉ sai hay token sai thì bạn biết ngay ở bước này, chứ không phải đợi tới câu hỏi đầu tiên.

Cấu hình được lưu ở `~/.naota/config.json`, quyền `600` (chỉ chủ máy đọc được). File này có chứa token, nên đừng đưa vào repo hay bản sao lưu công khai.

### Nối nhiều Naota cùng lúc

Mỗi lần `naota login` thêm `--name` để đặt tên hồ sơ, có thể kèm `--brain` để chọn brain mặc định:

```bash
naota login http://localhost:7777 --name nha
naota login https://naota.congty.com --name congty --brain brain-cty
```

Sau đó hỏi đúng hồ sơ bằng `naota --profile congty "tuần này bên công ty thế nào"`. Gõ `naota profiles` để xem các hồ sơ đã lưu, dấu * là hồ sơ mặc định.

### Đặt bằng biến môi trường (cho CI, Docker, máy chủ)

Các biến sau đè lên file cấu hình, tiện khi bạn không muốn ghi token xuống đĩa:

- `NAOTA_URL`: địa chỉ máy chủ Naota.
- `NAOTA_TOKEN`: token API.
- `NAOTA_BRAIN`: brain dùng mặc định.
- `NAOTA_PROFILE`: tên hồ sơ dùng mặc định.

## Dùng hằng ngày

### Hỏi một câu

Không cần lệnh con nào, cứ gõ thẳng câu hỏi, ví dụ `naota "doanh thu tuần này thế nào"` hay `naota "tóm tắt các ghi chú tuần rồi"`. Khi bạn đang ngồi trước terminal, một dòng tiến độ chạy bên cạnh (Naota đang gọi MCP nào, đọc file nào), rồi câu trả lời hiện ra.

### Phiên hỏi đáp liên tục

Gõ `naota chat`. Gõ câu hỏi, Enter, đọc câu trả lời, rồi hỏi tiếp. Cả phiên dùng chung một mã hội thoại nên Naota nhớ mạch chuyện: hỏi "còn tháng trước?" là nó hiểu bạn đang nói về điều vừa hỏi. Bấm `Ctrl+D` hoặc gõ `/thoat` để ra.

Muốn lần sau quay lại đúng mạch cũ thì tự đặt mã phiên: `naota chat --session ban-hang-thang-8`.

### Dùng trong script

Đây là lý do đáng giá nhất để dùng CLI. Câu trả lời ra stdout, tiến độ ra stderr, nên chuyển hướng là được file sạch:

```bash
naota "viết tóm tắt doanh số tuần này" > bao-cao-tuan.md
naota -q "tình hình hôm nay" | mail -s "Naota" sep@congty.com
```

Cờ `-q` tắt hẳn dòng tiến độ. Khi thất bại, CLI thoát với mã khác 0 và **không in gì ra stdout**, nên `&&` trong script chạy đúng.

### Xem trạng thái

`naota status` cho biết phiên bản Naota, có bản mới không, đang chạy bộ não nào, mức tiết kiệm token đang đặt ra sao, và 24 giờ qua tiết kiệm được bao nhiêu phần trăm.

### Giao việc, xem brain, xem loop

Các lệnh này cần token **được làm hết**:

- `naota task add "soạn bài đăng về sản phẩm mới"`: giao một việc Kanban. Thêm `--mode auto` để chọn mức quyền (suggest là mặc định, ngoài ra có auto và full), ví dụ `naota task add "chạy báo cáo tháng" --mode auto`.
- `naota tasks`: xem các việc và cột chúng đang đứng.
- `naota brain ls`: liệt kê thư mục gốc của brain. Thêm tên thư mục để xem sâu hơn, ví dụ `naota brain ls "05 - Data Cache"`.
- `naota brain cat "Memory/MEMORY.md"`: in nội dung một file.
- `naota loops`: xem loop nào đang bật và ở mức quyền nào.

Việc đã giao chạy nền trên máy chủ. Kết quả tự về đúng nơi bạn giao. Xem tiến độ ở trang **Việc cần làm** trên dashboard, hoặc gõ lại `naota tasks`.

### Bật Naota ngay trên máy này

Nếu máy bạn đã cài Naota (đã clone repo về) thì gõ `naota up`.

Lệnh này tìm bản cài (qua biến `NAOTA_HOME`, thư mục hiện tại, hoặc `~/naota`), bật nó lên, rồi lưu sẵn hồ sơ `local` để lần sau chỉ cần `naota "..."`. Naota đang chạy sẵn thì nó nhận ra và không bật thêm bản thứ hai.

Không tìm thấy bản cài thì nó nói thẳng: **`naota up` không có máy chủ bên trong**, và chỉ ra ba cách: đặt `NAOTA_HOME`, chạy từ trong thư mục Naota, hoặc `naota login` tới một Naota ở nơi khác.

## Quản lý token

Vào **Tích hợp > Token API để dùng CLI** trong dashboard (mục Nâng cao). Danh sách hiện tên, 12 ký tự đầu, phạm vi và **lần dùng cuối**. Thấy một token bạn không nhớ mà vẫn được dùng đều đặn thì đó là dấu hiệu nên thu hồi ngay.

Bấm **Huỷ token** là token mất hiệu lực tức thì, máy nào đang dùng nó mất kết nối ngay, và không hoàn tác được.

Vài điều nên biết về cách Naota giữ token:

- **Trên đĩa chỉ có bản băm** (SHA-256). Ai đọc được file cấu hình của máy chủ cũng không lấy ra được token.
- **Không dùng token để tạo token.** Muốn tạo token mới thì phải đang đăng nhập bằng trình duyệt. Một token lỡ bị lộ thì người cầm nó không tự cấp thêm được cái khác, thu hồi là xong.
- **Nhưng token tự thu hồi được chính nó.** Mất laptop mà không mở được trình duyệt thì vẫn vô hiệu hoá được quyền truy cập.
- **Sai token quá 10 lần trong 5 phút thì IP đó bị chặn 15 phút.** Mỗi lần sai đều được ghi vào `auth_audit.jsonl` (chỉ ghi 12 ký tự đầu, vì file log hay được gửi kèm khi báo lỗi). Nhờ vậy một cuộc dò token sẽ lộ ra, chứ không âm thầm chạy hàng tháng.

## Khi gặp trục trặc

**"Chưa nối tới Naota nào"**: chạy `naota login <địa-chỉ>` trước.

**Báo 401 hoặc "token không hợp lệ"**: token sai hoặc đã bị thu hồi. Tạo token mới ở Tích hợp > Token API để dùng CLI rồi chạy lại `naota login`.

**Báo 403 khi gõ `naota task add` hay `naota brain ls`**: token của bạn là loại **chỉ để chat**. Tạo một token **được làm hết** cho các lệnh này.

**Bị chặn tạm thời**: đã sai token quá nhiều lần liền. Đợi 15 phút, hoặc khởi động lại máy chủ Naota.

**Không kết nối được**: xem máy chủ Naota còn chạy không (`naota status`, hoặc mở dashboard trong trình duyệt). Naota nằm trên VPS thì kiểm cổng và tên miền.

**Chữ tiếng Việt hiện sai trên Windows**: chạy `chcp 65001` trong terminal trước, hoặc dùng Windows Terminal thay cho cmd.exe cũ.

Xem thêm [17 - Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md).

## Vì sao CLI không tự chạy một mình

Một câu hỏi hợp lý: sao không làm hẳn một agent chạy độc lập trong terminal, khỏi cần máy chủ?

Vì gần như mọi thứ làm nên Naota đều cần một tiến trình **chạy lâu dài**: loop chạy theo chu kỳ, nhắc hẹn chờ đến giờ, MCP Hub giữ kết nối tới POS và quảng cáo, kho năng lực giữ danh mục, phần tiết kiệm token học dần qua từng lượt. Một CLI gõ xong là thoát không phải chỗ cho những thứ đó.

Làm thêm một bản thứ hai nghĩa là chép lại toàn bộ, rồi để hai bản lệch dần nhau, và bản ít người dùng hơn thì lỗi cứ nằm im. Vì thế CLI đi qua **đúng phần lõi** mà dashboard và Telegram đang dùng. Đổi lại, tính năng mới nào vào Naota là CLI có ngay, không phải sửa hai nơi.

## Đọc thêm

- [02 - Trò chuyện & giọng nói](02-tro-chuyen-va-giong-noi.md): kênh web.
- [11 - Kênh Telegram](11-telegram.md): kênh trên điện thoại.
- [14 - Bảo mật & tài khoản](14-bao-mat-tai-khoan.md): mật khẩu, đăng nhập, mã hoá khoá bí mật.
- [21 - Việc (Kanban)](21-viec-kanban.md): việc giao bằng `naota task add` chạy ở đâu.
