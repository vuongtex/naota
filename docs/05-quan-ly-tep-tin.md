# Quản lý tệp tin

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/05-file-manager.md)*

Trang "Tài liệu" là trình quản lý file nằm ngay trong dashboard Naota. Ở đây bạn tìm file, đi qua các thư mục, mở và sửa file chữ (.md, .txt...) ngay trên trình duyệt rồi lưu. Bạn cũng tải file lên, tải file về (mọi loại), tải cả thư mục về dạng .zip, tạo thư mục, đổi tên và xoá. Trang luôn bắt đầu từ "brain" (bộ não) đang chọn, không cần mở File Explorer hay gõ lệnh.

## Trang này làm được gì

Mỗi brain thật ra là một thư mục trên máy hoặc VPS, chứa toàn bộ tri thức: ghi chú nguồn, Wiki, bộ nhớ, agents, workflows... Trang "Tài liệu" cho bạn xem và sửa các file đó bằng mắt:

- tìm file trong cả brain theo **tên** hoặc theo **nội dung**;
- đi qua cây thư mục (bấm vào thư mục để vào sâu, có thanh đường dẫn để quay ra);
- mở file để đọc: trình sửa mở **ngay trong trang**, thế chỗ danh sách file, không phải cửa sổ bật lên. Đây chính là trình sửa ở khung chat, nên file .md có soạn trực quan, thanh định dạng, nút Lùi/Tiến giữa các note; ảnh và PDF xem tại chỗ;
- sửa file chữ (.md, .txt, .json...) rồi lưu;
- tải file từ máy lên brain, hoặc tải file trong brain về máy (mọi loại, không riêng .md);
- tải cả một thư mục về: Naota nén thành .zip rồi mới gửi;
- tạo thư mục, tạo file, đổi tên, xoá.

## Đi được tới đâu

Trang luôn mở ra ở thư mục gốc của brain đang chọn. Còn **mức cao nhất đi lên được** (chỗ nút "↑ Lên một cấp" hết đi lên) thì tuỳ cách bạn chạy Naota:

- **Chạy trên máy mình, không bắt đăng nhập (localhost):** lên tới **ổ đĩa chứa brain**. Bạn xem và sửa được cả file ngoài brain, vì máy là của bạn.
- **Mở ra mạng hoặc bắt đăng nhập (Docker, VPS):** chỉ trong thư mục brain. Khoá cứng trong brain, không để lộ ổ đĩa ra web.
- **Đặt `NAOTA_FILES_ROOT=brain` (hoặc `vault`):** chỉ trong thư mục brain, kể cả khi chạy trên máy mình.
- **Đặt `NAOTA_FILES_ROOT=drive` (hoặc `root`):** ép cho lên tới ổ đĩa chứa brain.
- **Đặt `NAOTA_FILES_ROOT=<đường dẫn>`:** đúng thư mục đó. Thư mục này phải chứa brain.

Vì vậy trên máy cá nhân, bấm **↑ Lên một cấp** nhiều lần có thể đưa bạn ra ngoài brain, tới tận gốc ổ đĩa. Nút **⌂ Bộ não** đưa bạn về brain ngay. Khi đã ở mức cao nhất, nút **↑ Lên một cấp** tự ẩn. Naota luôn chặn đường dẫn cố vượt mức đó (kiểu `../../`), và brain luôn nằm bên trong mức đó.

Cách chỉnh biến môi trường xem ở [Cấu hình .env](16-cau-hinh-env.md).

## Mở trang ở đâu

1. Mở dashboard Naota (mặc định ở cổng 7777).
2. Ở thanh điều hướng bên trái, ở phần **Kiến thức**, bấm **Tài liệu**.
3. Trên cùng là ô tìm, dưới là thanh công cụ, dưới nữa là danh sách file và thư mục. Lần đầu vào, Naota hiện thư mục gốc của brain đang chọn.

Nếu danh sách báo kiểu "Server Naota hiện thiếu trang Tài liệu", hãy khởi động lại server (chạy `stop-naota.bat` rồi `start-naota.vbs`) rồi tải lại trang. Xem thêm [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md).

## Chọn brain đang làm việc

Trang Tài liệu luôn làm việc trên brain đang chọn. Đổi brain ở ô chọn góc trái thanh trên cùng:

1. Tìm ô danh sách brain trên thanh trên cùng (mặc định là "Brain Default").
2. Bấm vào, chọn brain cần dùng. Mỗi brain hiện dạng "🧠 tên brain" (có số note nếu có).
3. Đổi xong là trang Tài liệu **tự nạp lại** theo brain mới, không cần bấm ↻ hay F5. Cây vault ở cột trái cũng làm mới theo.

Cạnh ô chọn brain có ba nút nhỏ:

- ➕: tạo brain mới trong thư mục brains.
- 🗑: xoá brain đang chọn (phải gõ đúng tên để xác nhận).
- 📁: chọn brain từ một thư mục bất kỳ bên ngoài.

Ba điều cần nhớ về nút 🗑:

- Với brain thật (🧠), nút này xoá **cả brain**, không phải một file. Hộp xác nhận ghi rõ não sẽ được chuyển vào **THÙNG RÁC (giữ 30 ngày rồi tự xoá hẳn)**, và việc xoá sẽ **ĐỒNG BỘ sang mọi máy khác**. Phải gõ đúng tên brain mới xoá được.
- Với mục thư mục ngoài (📁), nút này chỉ **gỡ khỏi danh sách chọn**, không đụng dữ liệu trên ổ đĩa. Hộp xác nhận ghi rõ "Chỉ gỡ khỏi menu chọn não, KHÔNG xoá dữ liệu trên ổ đĩa."
- Brain đang là mặc định thì không xoá được. Muốn xoá nó, đặt một brain khác làm mặc định trước.

Đừng lẫn nút này với nút "Bỏ đi" ở từng dòng file trong trang Tài liệu. Về brain và bộ nhớ, xem [Second Brain: bộ nhớ, Wiki, INGEST](13-second-brain-bo-nho-wiki.md).

## Các phần trên trang

**Hàng trên cùng: tìm kiếm.**

- Ô tìm có biểu tượng 🔍, chữ mờ **Tìm file trong cả bộ não...**. Có chữ rồi thì hiện nút **✕** (rê chuột thấy "Xoá chữ tìm").
- Hai chip chọn cách tìm: **Theo tên** ("Tìm bằng tên file") và **Theo chữ bên trong** ("Tìm chữ bên trong file text"). Mặc định là **Theo tên**.
- Dòng chữ nhỏ bên phải cho biết trạng thái. Lúc rảnh ghi "Tìm trong cả bộ não" (hoặc "Dò chữ bên trong các file text" khi đang ở chip Theo chữ bên trong). Có kết quả thì ghi kiểu "Có 12 kết quả · ở tên file".

**Hàng thứ hai: thanh công cụ.**

- **Thanh đường dẫn** bên trái: bắt đầu bằng "🏠 tên thư mục gốc", rồi tới từng thư mục con bạn đang đứng. Bấm vào chỗ nào là nhảy thẳng về cấp đó.
- **↑ Lên một cấp**: lên thư mục cha một cấp. Tự ẩn khi đã ở mức cao nhất.
- **⌂ Bộ não** ("Về thư mục bộ não"): về thẳng gốc brain, dù bạn đang lạc ở đâu.
- **+ Thư mục mới**: tạo thư mục mới.
- **+ File**: tạo file mới (rỗng).
- **⤒ Đưa file lên**: chọn file từ máy để tải lên, chọn được nhiều file một lúc.
- **⤓ Tải cả thư mục**: nén cả thư mục đang mở thành .zip rồi tải về.
- **↻**: tải lại danh sách.

Dưới cùng là danh sách. Mỗi dòng có biểu tượng loại file, tên, dung lượng (nếu là file), và một nhóm nút. Nhóm nút luôn hiện mờ, rê chuột vào dòng thì rõ hẳn. Trên điện thoại và máy tính bảng thì hiện rõ sẵn, vì màn hình cảm ứng không rê chuột được.

## Dùng từng bước

### Tìm file trong cả brain

1. Bấm vào ô **Tìm file trong cả bộ não...** trên cùng.
2. Chọn cách tìm: chip **Theo tên** để khớp tên file, chip **Theo chữ bên trong** để tìm chữ bên trong file.
3. Gõ từ cần tìm. Ngừng gõ một chút là Naota tự tìm. Muốn tìm ngay thì bấm **Enter**.
4. Danh sách đổi thành kết quả. Mỗi dòng có: tên file, đường dẫn, đoạn trích (khi tìm theo nội dung), và nhãn cho biết khớp ở đâu: **Khớp tên file** hoặc **Có trong nội dung · ở dòng 42**.
5. Bấm **Mở ra** (hoặc bấm thẳng vào tên file) để mở file.
6. Bấm **⤓ Tải xuống** để tải file đó về luôn, khỏi vào thư mục chứa nó.
7. Bấm **Nằm ở** để về thư mục chứa file. Naota cuộn tới đúng dòng và tô sáng nó.
8. Xoá chữ trong ô tìm (hoặc bấm **✕**, hoặc bấm **Esc**) để quay lại danh sách thư mục.

Vài điều cần biết khi tìm:

- Naota luôn tìm từ **gốc brain**, kể cả khi bạn đang mở được tới cả ổ đĩa. Cố ý không quét cả ổ đĩa vì sẽ rất chậm.
- Tìm theo **tên** không phân biệt dấu tiếng Việt: gõ `bao cao` vẫn ra `báo-cáo.md`. Áp cho mọi loại file.
- Tìm theo **nội dung** chỉ đọc file chữ (.md, .txt, .json, .yaml, .csv, .py, .js...), bỏ qua file nặng hơn 1MB, bỏ qua các thư mục kỹ thuật `.git`, `node_modules`, `__pycache__`, `.obsidian`, `.trash`, `.venv` và mọi thư mục ẩn.
- Chế độ **Theo chữ bên trong** cần ít nhất 2 ký tự. Gõ 1 ký tự thì Naota nhắc "Muốn tìm trong nội dung thì gõ từ 2 ký tự trở lên."
- Không có kết quả thì hiện `Không có file nào hợp với "<từ khoá>".`
- Ô **Tìm ghi chú...** ở cột BỘ NÃO bên trái dùng chung cách tìm này. Trước đây ô đó tự dò cả vault từ trình duyệt, mỗi thư mục hỏi máy chủ một lần, nên khi qua mạng tới VPS thì chậm hơn hẳn ô tìm ở trang này. Nay hai ô nhanh như nhau.

### Đi qua các thư mục

1. Bấm vào **tên thư mục** (dòng có 📁) để vào trong.
2. Dùng thanh đường dẫn, nút **↑ Lên một cấp** hoặc **⌂ Bộ não** để quay ra.
3. Bấm vào **tên file** (hoặc biểu tượng của nó) cũng mở file luôn. File chữ, ảnh và PDF mở trong trình sửa ngay tại trang. Các loại khác mở ở tab mới.
4. Thư mục trống thì danh sách hiện "Thư mục này chưa có gì."

### Mở và sửa file chữ

1. Rê chuột vào dòng file, bấm **Chỉnh**. Hoặc bấm thẳng vào tên file.
2. Trình sửa mở **ngay trong trang**, thế chỗ danh sách file, không phải cửa sổ bật lên đè lên màn hình. Đây đúng là trình sửa bạn dùng khi mở file từ khung chat, nên mọi thứ y hệt.
   - File chữ (.md, .txt, .json, .yaml, .yml, .csv, .js, .ts, .py, .html, .css, .toml, .ini, .log, .sh, .bat, .xml, .svg, .env) có ô soạn thảo.
   - File .md có thêm hai chế độ **Chỉnh** (soạn trực quan như Word) và **Mã gốc** (markdown thô), kèm thanh định dạng.
   - File `.html` mở ở chế độ **Xem thử**: trang chạy thật như mở bằng trình duyệt. Ảnh, CSS, JS đặt cạnh file theo đường dẫn tương đối vẫn hiện đủ. Bấm **Mã gốc** để xem và sửa code. Sửa xong bấm lại Xem thử là thấy ngay, chưa cần lưu. Trang chạy trong một khung cách ly nên không đọc được dữ liệu của Naota. Trang nào lúc chạy tự tải file dữ liệu (kiểu `fetch("./data.json")`) thì dùng nút **↗** mở tab mới, hoặc dùng link Chia sẻ.
3. Sửa xong bấm **💾 Lưu** (hoặc `Ctrl` + `S`). Lưu được thì nút đổi thành **✓ Đã lưu** rồi trở lại như cũ.
4. Bấm **✕** (hoặc `Esc`) để đóng và về danh sách file. Danh sách tự nạp lại, nên file vừa đổi tên hay xoá ngay trong trình sửa hiện đúng trạng thái mới.
5. Thanh trên trình sửa còn có: đổi tên, xoá, **↗** mở tab mới, **⤓ Tải** về máy, và nút phóng to toàn màn hình.
6. **Số từ và số ký tự** hiện ở cuối thanh công cụ, tự cập nhật khi gõ. Với ghi chú `.md`, chỉ đếm chữ hiện ra, không tính ký hiệu định dạng (`#`, `**`, đường link). Rê chuột vào con số để xem số ký tự không tính khoảng trắng.

**Khối "Thông tin file" ở đầu note .md.** File mở đầu bằng khối `---` (frontmatter: `type`, `status`, `created`...) thì Naota hiện khối đó riêng và **khoá lại, không cho sửa** ở chế độ Chỉnh. Đó là thông tin mô tả, không phải văn bản. Khoá lại là để nó còn nguyên từng ký tự sau mỗi lần lưu. Muốn sửa thì chuyển sang chế độ **Mã gốc**.

### Lùi về và tiến lên giữa các note

Đọc note wiki là đi theo chuỗi liên kết: bấm một `[[wikilink]]` là sang note khác. Hai nút mũi tên **‹ ›** ở **góc trên bên trái**, ngay trước tên file, cho bạn đi lại trên đường đó, giống nút Lùi/Tiến của trình duyệt.

- **Mũi tên trái** về note vừa đọc, **mũi tên phải** tiến lên lại.
- **Rê chuột vào nút là biết sẽ tới đâu.** Chú thích ghi tên file, ví dụ "Lùi về: Ý Tưởng Sản Phẩm.md". Đi sâu bốn năm tầng liên kết thì khó nhớ mình từ đâu tới, nên nút nói giùm.
- **Hết đường thì nút mờ đi, không biến mất.** Nút lúc có lúc không sẽ làm thanh tiêu đề nhảy, và bạn sẽ không bao giờ biết có nút đó.
- **Phím tắt: `Alt` + `←` và `Alt` + `→`.** Chuột có nút lùi/tiến bên hông cũng dùng được.
- Đường đi **còn nguyên khi bạn đóng trình sửa** rồi mở lại (đóng ra để chat về chính note đó là chuyện thường), và **tự xoá khi bạn đổi sang brain khác**, vì mọi bước trên đường đều thuộc brain cũ.
- Đang ở giữa đường mà mở một note mới thì phần phía trước bị cắt, như trình duyệt.

**Rời một file đang sửa dở thì Naota tự lưu trước.** Bấm mũi tên, bấm một wikilink, hay bấm file khác trong cây: nếu bạn có sửa mà chưa Lưu, Naota lưu rồi mới đi. Lưu hỏng (mất mạng, file bị khoá) thì **Naota đứng yên** và nút Lưu báo lỗi, để bài vừa viết không bị mất âm thầm. File chỉ mở ra đọc rồi rời đi thì không bị ghi gì.

**Mở file nào thì Naota làm việc trên file đó.** Vừa mở một file chữ để sửa, Naota tự **ghim** file đó vào khung chat: một thẻ màu cam hiện phía trên ô nhập, ghi tên file kèm dòng "đang mở, bấm vào để sửa tiếp". Từ lúc đó hỏi gì Naota cũng đã có file đó làm đầu vào, không phải dán đường dẫn hay tả lại. Bảo "dọn lại phần quá hạn giúp anh" hay "viết thêm mục kết luận" mà không nói file nào thì Naota ghi thẳng vào file đang mở.

Thẻ ghim khác thẻ file đính kèm ở ba điểm:

- **Chỉ có một thẻ.** Mở file khác thì thẻ đổi sang file mới, không cộng dồn.
- **Không mất sau khi gửi.** File đính kèm gửi xong là biến mất. Thẻ ghim ở lại suốt cuộc trò chuyện, vì đó là file bạn đang làm. Đóng trình sửa cũng không bỏ ghim, vì đóng ra để chat về chính file đó là chuyện thường.
- **Bấm vào thẻ là quay lại sửa file đó.** Đóng trình sửa, chat vài lượt, muốn sửa tiếp thì bấm thẳng vào thẻ (hoặc dùng phím Tab chọn thẻ rồi Enter). File mở lại trong trình sửa, cây vault bên trái tự mở tới đúng nhánh chứa nó, không phải tìm lại. File đang mở sẵn thì Naota chỉ đưa bạn về đó, không nạp lại, nên chữ đang gõ dở không mất. Trên điện thoại, thẻ mở file trong khung sửa bung giữa màn hình. Bấm dấu **✕** trên thẻ vẫn là bỏ ghim, không mở file.

Muốn bỏ ghim thì bấm **✕** trên thẻ. Ghim cũng tự bỏ khi bạn đổi sang brain khác hoặc xoá chính file đang ghim. Ghim còn nguyên sau F5, nên tải lại trang không mất mạch làm việc.

Lưu ý:

- Nút **Chỉnh** chỉ có ở các loại file chữ kể trên.
- File lớn hơn 2MB không mở xem trong trình duyệt. Naota bảo bạn tải về.
- File không phải dạng chữ thì trình sửa mời bạn **⤓ Tải** về, không hiện ô soạn thảo.

### Chữa file .md bị hỏng bởi bản cũ

Bản Naota **trước đây** có một lỗi âm thầm. Mở note `.md` bằng trình sửa trực quan rồi bấm Lưu thì khối `---` ở đầu note (frontmatter: `type`, `status`, `created`...) bị đổi thành `* * *`. Mỗi lần mở ra sửa lại còn thêm một lớp dấu gạch chéo vào chữ (`1.` thành `1\.` rồi `1\\.`). File vẫn mở được, nhưng thông tin mô tả coi như mất: Naota, dataview và Obsidian đều đọc sai từ đó.

Bản này đã chặn lỗi đó. Với file lỡ hỏng rồi thì:

1. Vào trang **Tài liệu**. Naota tự soi cả brain một lượt ngay khi bạn vào. **Không có file hỏng thì không hiện gì**, im lặng là tin tốt.
2. Có thì đầu trang hiện một khung vàng, kèm danh sách file và chỗ hỏng.
3. Bấm **Sửa cả N file**. Naota dựng lại khối thuộc tính, gỡ dấu gạch chéo thừa, rồi báo số file đã chữa.

Brain nào soi ra **sạch** thì Naota nhớ và **không soi lại** ở các lần mở trang sau. Vòng soi đọc mọi file `.md` của brain, nên với brain vài nghìn note nó làm trang Tài liệu mở chậm hẳn, ô tìm cũng ì theo. Còn lỗi thì do một bản đã không còn gây ra, nên sạch một lần là sạch luôn. Brain còn file hỏng thì vẫn soi lại mỗi lần vào, tới khi bạn bấm chữa. Chép một vault cũ từ máy khác vào mà muốn soi lại thì mở `/files/md-hong?force=1`.

Naota chỉ sửa đúng những thứ **chỉ lỗi đó mới tạo ra**: khối `* * *` ngay đầu file, kẹp giữa toàn những dòng trông như thông tin mô tả, và chuỗi từ hai dấu gạch chéo trở lên. Đường kẻ ngang giữa bài, file có frontmatter còn lành, hay một dấu gạch chéo lẻ bạn cố ý gõ, đều không bị đụng tới.

### Khi đường dẫn trỏ sai: Naota tìm giùm

Có lúc đường dẫn trong chat lệch với tên file trên đĩa. Hay gặp nhất là chat ghi có dấu ("Kế hoạch...") mà file lưu không dấu ("Ke Hoach..."). Trước đây bấm vào là ra một trang trống ghi "Không phải thư mục". Nay thì:

- Đường dẫn trỏ vào **một file** (dù trông như tên thư mục) thì Naota mở thẳng file đó để sửa.
- Đường dẫn **không có gì ở đó** thì Naota mở thư mục gần nhất còn có, nói rõ đã tìm gì, rồi **tự dò cả brain theo tên** (không phân biệt dấu tiếng Việt) và đưa ra danh sách file tên gần giống. Bấm một cái là mở.
- Mở file thẳng trong trình sửa mà không thấy file cũng vậy: trình sửa gợi ý luôn các file tên gần giống, không chỉ báo lỗi rồi thôi.

### Xem ảnh và PDF ngay trong dashboard

1. Rê chuột vào dòng file ảnh (.png, .jpg, .jpeg, .gif, .webp, .bmp, .ico) hoặc .pdf, bấm **Mở xem** ("Xem thử"). Bấm thẳng vào tên file cũng vậy.
2. Ảnh hiện ngay trong trình sửa. PDF nhúng vào khung đọc tại chỗ.
3. Trên thanh có **↗** để mở file ở tab riêng và **⤓ Tải** để tải về. Bấm **✕** (hoặc `Esc`) để về danh sách.

Các loại file khác (video, file nén, file dữ liệu...) không có nút Chỉnh hay Mở xem, mà có nút **Mở ra** ("Mở ra ở tab mới"). Tức là dòng file nào cũng có đúng một nút để xem hay mở, chỉ khác tên theo loại file.

### Tạo file mới

1. Bấm **+ File** trên thanh công cụ.
2. Nhập tên file, nhớ có đuôi. Ví dụ: `ghi-chu.md`.
3. Naota tạo file rỗng ngay trong thư mục đang mở. Bấm **Chỉnh** để viết nội dung.

### Tạo thư mục mới

1. Bấm **+ Thư mục mới**.
2. Nhập tên thư mục.
3. Thư mục mới hiện trong thư mục đang mở.

### Tải file lên

1. Bấm **⤒ Đưa file lên**.
2. Chọn một hay nhiều file từ máy.
3. Naota tải lần lượt vào thư mục đang mở rồi làm mới danh sách.

Thư mục đã có file trùng tên thì Naota tự thêm số vào cuối tên file mới (ví dụ `bao-cao_1.pdf`), không ghi đè file cũ.

### Tải file về máy

1. Bấm **⤓ Tải xuống** ở dòng file.
2. File về máy theo cách tải xuống thường của trình duyệt, giữ nguyên tên gốc, kể cả tên tiếng Việt có dấu.

Nút này có ở **mọi loại file**, không riêng .md: ảnh, PDF, video, file nén, bảng tính, file dữ liệu đều tải được. Kết quả tìm kiếm cũng có nút **⤓ Tải xuống** cạnh nút Mở ra, nên tìm thấy là tải được ngay.

Khung xem và sửa file luôn có nút **⤓ Tải** ở trên, kể cả khi đang ở chế độ sửa (trước đây file sửa được chỉ có nút Lưu).

### Tải cả thư mục về máy (nén .zip)

Có hai cách, kết quả như nhau:

- bấm **⤓ Zip** ở dòng thư mục trong danh sách;
- hoặc vào thư mục đó rồi bấm **⤓ Tải cả thư mục** trên thanh công cụ.

Naota đo thư mục trước, rồi nén mọi thứ bên trong (giữ nguyên cây thư mục con) thành một file .zip mang tên thư mục, ví dụ `attachments.zip`. Cần biết:

- Lúc nén, cuối màn hình hiện dòng "Đang nén lại..." kèm số file và dung lượng, bên dưới là thanh tiến độ có phần trăm đã nén. Đây là số thật Naota đếm khi nén, không phải ước lượng. Thư mục lớn có thể mất vài chục giây tới vài phút, và trình duyệt chưa hiện thanh tải cho tới khi nén xong. Dòng báo tự tắt khi file bắt đầu về. Chạm vào nó để tắt sớm.
- Thư mục nặng hơn 200MB thì Naota hỏi lại trước khi nén, kèm số file và dung lượng ước tính, để bạn không phải ngồi chờ oan.
- Mức tối đa là 20.000 file hoặc 2GB. Vượt mức thì Naota báo thẳng và bảo bạn tải từng thư mục con. Mức này để một cú bấm nhầm ở gốc ổ đĩa không kéo cả ổ đĩa vào file nén.
- Thư mục rỗng thì Naota báo không có gì để tải, không đưa bạn một file .zip trống.
- Thư mục con rỗng vẫn được giữ trong file .zip.

Cây file ở trang ghi chú cũng có nút **⤓** y như vậy: đứng ở file thì tải file, đứng ở thư mục thì tải cả thư mục dạng .zip.

### Đổi tên

1. Rê chuột vào dòng file hay thư mục, bấm **Đặt lại tên**.
2. Nhập tên mới rồi xác nhận. Để trống hoặc giữ tên cũ thì không có gì thay đổi.

Ký tự lạ trong tên được Naota thay bằng dấu gạch dưới cho an toàn, nên tên thật có thể hơi khác tên bạn gõ. Chữ tiếng Việt có dấu, dấu chấm, gạch ngang, gạch dưới, khoảng trắng và ngoặc đơn thì giữ nguyên.

### Xoá

1. Rê chuột vào dòng cần xoá, bấm **Bỏ đi** (nút màu cảnh báo).
2. Naota hỏi lại: `Xoá "<tên>"? Xoá rồi không lấy lại được.` Đồng ý thì mới xoá.
3. Xoá thư mục là xoá luôn mọi file bên trong.

Cảnh báo: xoá ở đây không có thùng rác, không lấy lại được. Hãy chắc chắn trước khi đồng ý. Naota không cho xoá thư mục gốc của brain hay thư mục ở mức cao nhất, và báo "Không thể xoá thư mục gốc / brain".

### Chia sẻ một file ra ngoài (link `/s/`)

Khung mở file có nút **Chia sẻ**. Nút này tạo một đường link: gửi cho ai thì người đó xem được, không cần đăng nhập Naota. File `.md` hiện thành trang đã dựng sẵn (đậm, nghiêng, ảnh). File `.html` thì **chạy thật** như một app nhỏ.

Trang chia sẻ chạy trong một hộp cách ly: code trong đó không đọc được cookie đăng nhập của bạn, không gọi được API của Naota. Có vậy mới dám mở một file `.html` do AI viết cho người lạ xem. Đổi lại, khi làm app để chia sẻ cần biết ba điều:

- **Đọc dữ liệu bằng đường dẫn tương đối** (`./data.json`), đừng trỏ vào `/files/raw`. Link chia sẻ phục vụ được các file nằm **cạnh** trang. Còn `/files/raw` cần cookie đăng nhập, nên người xem gặp lỗi 401 và app trống trơn.
- **Để app trong một thư mục riêng** (`apps/bang-gia/index.html` cùng dữ liệu của nó), đừng để ngay gốc brain. Chỉ trang nằm trong thư mục riêng mới được đọc file dữ liệu bên cạnh, vì "thư mục" của một trang ở gốc brain chính là cả kho ghi chú của bạn.
- **Lưu tạm (localStorage) vẫn dùng được**, nhưng chỉ còn tới khi đóng tab. Naota tự vá chỗ này khi phục vụ trang, nên app không còn chết giữa chừng như trước. Đừng để trong đó thứ người xem không được phép mất.

Thu hồi link: bấm lại nút Chia sẻ, chọn thu hồi. Link chết ngay, mọi file đi kèm cũng thôi phục vụ.

Mọi link đang dùng được nằm ở trang **Link gửi người khác**. Mỗi link có một **tên**, tự lấy theo tiêu đề file: thẻ `<title>` của trang `.html`, hoặc `title:` hay dòng `#` đầu tiên của ghi chú `.md`. File không có tiêu đề thì lấy tên file. Riêng `index.html` lấy tên thư mục chứa nó, nên năm app nhỏ không còn cùng hiện là "index.html". Bấm **Đổi tên** để đặt tên khác, để trống là quay về tên theo tiêu đề. Đổi tên không đổi đường link đã gửi. Ô tìm kiếm tìm theo tên link, tên file và thư mục.

## Hai thư mục chỉ để chứa tạm, đừng để dữ liệu quý ở đó

Naota coi `attachments/` và `inbox/` của mỗi brain là **chỗ chứa tạm**, không phải kho lưu lâu dài:

- File trong hai thư mục này quá **30 ngày** thì tự bị dọn. Tổng dung lượng vượt **300MB** thì Naota dọn từ file cũ nhất cho tới khi xuống dưới mức đó.
- Riêng ghi chú `.md` lỡ nằm trong đó thì được giữ lại, không bị dọn.
- Muốn tắt hẳn việc tự dọn, đặt `enabled: false` ở khoá `media` trong `settings.json`. Số ngày và dung lượng cũng chỉnh ở đó.
- Ảnh cũ đã hết hạn mà hiện lại trong hội thoại sẽ thành một ô xám viền đứt ghi **"Ảnh đã hết hạn"**, không phải biểu tượng ảnh vỡ.

Tóm lại: tài liệu muốn giữ lâu thì chuyển sang thư mục nguồn hoặc Wiki của brain, đừng để trong `attachments/` hay `inbox/`.

## Muốn làm gì thì bấm gì

- **Tìm file theo tên**: ô tìm với chip `Theo tên`. Không phân biệt dấu tiếng Việt.
- **Tìm chữ trong file**: ô tìm với chip `Theo chữ bên trong`. Chỉ file chữ, bỏ file trên 1MB, cần từ 2 ký tự.
- **Mở kết quả tìm**: `Mở ra`, hoặc bấm thẳng vào tên.
- **Về thư mục chứa file**: `Nằm ở`. Naota cuộn tới và tô sáng dòng đó.
- **Thoát tìm kiếm**: `✕` hoặc phím `Esc`.
- **Vào thư mục**: bấm tên thư mục (📁). Có thanh đường dẫn để quay ra.
- **Lên một cấp**: ↑ Lên một cấp. Tự ẩn khi đã ở mức cao nhất.
- **Về gốc brain**: ⌂ Bộ não. Cần khi bạn đi lạc ra ngoài brain.
- **Làm mới danh sách**: ↻. Đổi brain thì tự làm mới.
- **Đọc hay sửa file chữ**: Chỉnh rồi 💾 Lưu. Chỉ file chữ dưới 2MB.
- **Xem ảnh hay PDF**: Mở xem. Có nút ↗ mở tab mới và ⤓ Tải.
- **Mở file loại khác**: Mở ra, ở tab mới.
- **Tạo file rỗng**: + File. Nhớ gõ đuôi, ví dụ `.md`.
- **Tạo thư mục**: + Thư mục mới.
- **Đưa file từ máy vào**: ⤒ Đưa file lên. Chọn được nhiều file.
- **Lấy file về máy**: ⤓ Tải xuống. Có ở MỌI loại file, cả trong kết quả tìm.
- **Lấy cả thư mục về máy**: ⤓ Zip (ở dòng thư mục) hoặc ⤓ Tải cả thư mục (thanh công cụ). Nén .zip, tối đa 20.000 file hoặc 2GB.
- **Đổi tên**: Đặt lại tên. Ký tự lạ bị thay bằng `_`.
- **Xoá**: Bỏ đi. Có hỏi lại, không lấy lại được.

## Mẹo dùng

- Không nhớ file nằm đâu thì đừng tự lần: gõ vào ô tìm là nhanh nhất. Chỉ nhớ mang máng nội dung thì chuyển sang chip **Theo chữ bên trong**, nó tìm cả trong thân file.
- File Wiki và ghi chú trong vault đều là .md, nên sửa nhanh ngay ở đây được, không cần mở app khác. Nhưng nếu chỉ chỉnh nội dung tri thức, thường để Naota làm qua trò chuyện sẽ tiện hơn. Xem [Trò chuyện & giọng nói](02-tro-chuyen-va-giong-noi.md) và [Second Brain: bộ nhớ, Wiki, INGEST](13-second-brain-bo-nho-wiki.md).
- Đặt tên file nói rõ ý chính, tránh tên chung chung. Bạn và Naota đều dễ tìm lại hơn.
- Muốn đưa một bài viết, ảnh chụp kiến thức hay tài liệu cho Naota tiêu hoá, hãy tải lên thư mục nguồn của brain rồi nhờ Naota xử lý trong khung trò chuyện.
- Trên máy cá nhân, bạn đi được ra tới cả ổ đĩa, nên nhìn thanh đường dẫn trước khi xoá. Thấy "🏠" không phải tên brain của mình là đang đứng ngoài brain.
- Trước khi làm hàng loạt, xem lại ô chọn brain trên thanh trên cùng để chắc đang ở đúng brain. Sửa nhầm brain là lỗi hay gặp nhất.

## Gặp trục trặc

**Danh sách báo "Server Naota hiện thiếu trang Tài liệu".** Server đang chạy bản cũ chưa có tính năng này. Khởi động lại server (`stop-naota.bat` rồi `start-naota.vbs`) rồi tải lại trang.

**Báo "Bạn đã bị đăng xuất vì phiên đăng nhập quá hạn" hoặc lỗi 401.** Tải lại trang và đăng nhập lại. Xem [Bảo mật & tài khoản](14-bao-mat-tai-khoan.md).

**Không thấy nút ↑ Lên một cấp đâu.** Bạn đã ở mức cao nhất, nút tự ẩn. Bấm **⌂ Bộ não** để về gốc brain.

**Đi lạc ra ngoài brain, không biết đường về.** Bấm **⌂ Bộ não**. Khi chạy trên máy mình, Naota cố ý cho đi lên tới ổ đĩa chứ không chỉ trong brain. Muốn khoá cứng trong brain thì đặt `NAOTA_FILES_ROOT=brain` rồi khởi động lại server.

**Tìm không ra file mà bạn biết chắc là có.** Ba lý do hay gặp: file nằm ngoài gốc brain (ô tìm chỉ tìm trong brain); file nằm trong thư mục bị bỏ qua như `.git`, `node_modules`, `.trash`; hoặc bạn đang ở chip **Theo chữ bên trong** mà file đó không phải file chữ hay nặng hơn 1MB. Thử đổi sang chip **Theo tên**.

**Ô tìm báo "Gõ từ 2 ký tự trở lên".** Chế độ **Theo chữ bên trong** cần từ dài ít nhất 2 ký tự. Gõ thêm một ký tự, hoặc chuyển sang chip **Theo tên**.

**Mở file báo "File quá lớn để xem (>2MB) - hãy tải về".** File vượt giới hạn xem trực tiếp. Bấm **Tải** về máy rồi mở bằng phần mềm hợp với nó.

**Mở file báo "File nhị phân - không xem được dạng văn bản".** File không phải dạng chữ (ví dụ file nén, file dữ liệu). Không sửa được trên trình duyệt, chỉ tải về.

**Tải thư mục báo "Thư mục quá lớn để nén".** Thư mục vượt mức 20.000 file hoặc 2GB. Vào trong rồi tải từng thư mục con. Hay gặp nhất khi bạn đang đứng ở gốc ổ đĩa chứ không phải trong brain, nhìn thanh đường dẫn để kiểm.

**Tải thư mục báo "không có file nào để tải".** Thư mục rỗng. Naota không tạo file .zip trống.

**Bấm Tải mà không thấy file về đâu.** Xem thư mục Downloads của trình duyệt, và xem trình duyệt có chặn tự tải xuống không. Thư mục lớn cần vài giây để nén trước khi trình duyệt bắt đầu nhận file.

**Bấm Lưu mà nút hiện "⚠ Lỗi".** Lưu không được. Thử lại. Vẫn lỗi thì kiểm quyền ghi của thư mục brain và tình trạng ổ đĩa, hoặc xem [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md).

**Không thấy file vừa tải lên hay vừa tạo.** Bấm **↻** để làm mới. Vẫn không thấy thì xem bạn có đang đứng đúng thư mục và đúng brain không.

**Ảnh trong attachments biến mất.** Rất có thể ảnh đã quá 30 ngày, hoặc thư mục vượt 300MB nên bị tự dọn. Xem mục "Hai thư mục chỉ để chứa tạm" ở trên.

**Lỡ xoá nhầm file.** Trình quản lý này không có thùng rác, xoá rồi không lấy lại được. Nếu brain của bạn nằm trong thư mục có sao lưu git thì có thể lấy lại từ đó. Không thì file đã mất. Xem [Sao lưu brain lên GitHub](18-sao-luu-github.md).

**Lỡ xoá nhầm cả một brain.** Trường hợp này cứu được: brain bị xoá nằm trong thùng rác 30 ngày rồi mới mất hẳn.

## Đọc thêm

- [Second Brain: bộ nhớ, Wiki, INGEST](13-second-brain-bo-nho-wiki.md): bên trong một brain có gì.
- [Sao lưu brain lên GitHub](18-sao-luu-github.md): giữ lịch sử thay đổi, cứu file lỡ xoá.
- [Task & Dataview trong note](19-task-va-dataview.md): viết task và bảng truy vấn trong file .md.
- [Cấu hình .env](16-cau-hinh-env.md): biến `NAOTA_FILES_ROOT` và các biến khác.
- [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md)
