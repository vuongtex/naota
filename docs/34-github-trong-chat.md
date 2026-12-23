# GitHub ngay trong khung chat

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/34-github-in-chat.md)*

Bạn gắn một repo GitHub vào cuộc trò chuyện, giao việc bằng lời, rồi để Naota lo phần còn lại: sửa code trên một nhánh riêng, tự kiểm tra, đẩy lên, mở PR, theo dõi CI, CI đỏ thì tự sửa, xanh thì merge. Tiến độ hiện bằng một biểu tượng nhỏ cạnh cuộc trò chuyện.

## Bước 1: Nối GitHub (làm một lần)

Mở trang **Kết nối dữ liệu**. Thẻ **GitHub** luôn đứng đầu danh sách. Nó có sẵn trong Naota, không phải cài gói nào.

**Phải có git trước.** Naota tải repo về bằng git, nên khi bấm **Nối**, Naota xem máy đã có git chưa. Chưa có thì Naota tự cài rồi mới mở bước đăng nhập, thường mất 1 đến 3 phút:

- **Windows:** dùng winget. Không có winget thì dùng bộ cài chính thức của Git for Windows. Cả hai đều cài cho riêng người dùng đang đăng nhập, không cần quyền quản trị.
- **Mac:** dùng Homebrew nếu máy có. Không có thì Apple mở hộp thoại cài công cụ cho lập trình viên: bấm **Cài đặt**, xong là Naota tự đi tiếp.
- **Linux/VPS:** dùng trình quản lý gói (apt, dnf, yum, apk, pacman, zypper), khi Naota chạy bằng root hoặc có sudo không cần mật khẩu. Docker image chính thức đã có sẵn git.

Không cài được thì hộp thoại hiện đúng lệnh để cài tay, kèm nút **Làm lại** và nút **Bỏ qua, cứ kết nối**. Bạn cài git bằng tay trong lúc Naota đang chạy thì Naota nhận ra ngay, không phải khởi động lại. Thẻ đã nối mà máy thiếu git thì có riêng nút **Cài git**.

Sau đó tạo token:

1. Trên github.com, vào **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
2. Chọn các repo cho Naota làm. Bật quyền **Contents**, **Pull requests**, **Workflows**, **Actions** ở mức Read and write; **Checks**, **Commit statuses**, **Metadata** ở mức Read. Actions cần Read and write để Naota đọc log khi CI đỏ và chạy lại job khi bạn bảo. Chỉ có Read thì Naota vẫn đọc được log nhưng không chạy lại được.
3. Dán token vào thẻ GitHub, bấm **Nối**.

Bạn đã bật [sao lưu brain lên GitHub](18-sao-luu-github.md)? Bấm **Dùng token sao lưu bộ não** để dùng chung token đó, Naota kiểm quyền trước. Token kiểu cũ dạng `ghp_...` thì cần quyền `repo` và `workflow`.

Token được mã hoá khi lưu và không bao giờ gửi về trình duyệt. Naota đưa token cho git qua biến môi trường của riêng lệnh đó, nên model chạy lệnh trong thư mục repo không tự đẩy code được.

## Bước 2: Gắn repo vào cuộc trò chuyện

Trong khung chat, bấm **dấu cộng → Repo GitHub**, tick một hay nhiều repo, bấm **Gắn**. Tên repo hiện thành một chip cạnh ô nhập.

- Naota tải repo về máy, **bên ngoài** thư mục brain (`<thư mục trạng thái>/repos/<brain>/<owner>/<repo>`), nên code không lẫn vào bản sao lưu brain hay kết quả tìm kiếm.
- Mỗi cuộc trò chuyện làm trên **một nhánh và một thư mục riêng** (`naota/...`). Hai cuộc cùng sửa một repo không bao giờ ghi đè việc của nhau.
- Gắn repo không chạy script nào, không cài gì, cho tới khi bước kiểm tra cần đến.

## Bước 3: Sau mỗi lượt có sửa code

Naota tự làm các việc sau, không cần bạn nhắc:

1. **Kiểm tra trên máy.** Chạy đúng các lệnh CI của repo (đọc từ `.github/workflows`, bỏ những bước cài vào máy, cần secret hay deploy). Quét thông tin bí mật trong phần thay đổi. Dò các kiểu "ăn gian cho CI xanh" (bỏ qua test, xoá test, sửa workflow, nới coverage). Lệnh nào đỏ thì **không đẩy**, Naota mở một lượt sửa kèm lỗi.
2. **Commit, đẩy lên, mở PR** dạng nháp, dưới tên tài khoản GitHub của bạn.
3. **Theo dõi CI** theo đúng commit vừa đẩy. Commit mới không bao giờ được hưởng kết quả xanh của commit cũ.
4. **CI đỏ thì sửa.** Naota mở lượt sửa ngay trong cuộc trò chuyện đó, kèm log. Tối đa **3 vòng**, quá thì báo bị kẹt kèm lý do. Nếu nhánh chính cũng đỏ thì Naota báo đó không phải lỗi của việc này, và không sửa lan sang.
   - **Job không chạy, hoặc máy chạy CI bị lỗi:** Naota tự chạy lại một lần. Job đỏ mà GitHub không có log (repo private hết phút Actions, chạm hạn mức chi tiêu) cũng tính vào trường hợp này. Lượt sửa ghi rõ vì sao không có log, để model không đoán bừa lỗi trong code.
   - **Muốn chạy lại thêm:** nhắn "chạy lại CI". Naota chạy lại các job đỏ của PR rồi theo dõi tiếp. Token cần quyền Actions ở mức Read and write.
5. **Duyệt chéo** (bạn quyết, mặc định tắt). Một model đọc phần thay đổi và chỉ nêu lỗi có đường gây hỏng cụ thể. Naota không tự review nữa, trừ khi bạn bảo.
   - **Bật cho một repo:** ở thẻ GitHub, bấm dấu ba chấm của repo, chọn **Duyệt chéo**, bật **Review rồi mới merge**. Từ đó mỗi commit có CI xanh đều được review trước khi merge.
   - **Review một PR bất cứ lúc nào:** bấm biểu tượng GitHub cạnh cuộc trò chuyện, chọn model rồi bấm **Duyệt luôn**. Hoặc nhắn "review PR này", "review bằng DeepSeek". PR chưa merge cho tới khi review xong.
   - **Model duyệt:** mặc định là **chính model đang chat**, không cần khác hãng. Muốn model khác thì chọn ở ô **Model duyệt** (theo từng repo, hoặc mỗi lần bấm Duyệt luôn). Model đó chạy đúng model và mức suy nghĩ bạn đã chọn trên thẻ của nó ở trang Models.
   - **Có phát hiện:** Naota dừng, không merge, hiện danh sách lỗi kèm hai nút **Sửa giúp các lỗi này** (giao cho model đã viết code kiểm lại và sửa) và **Bỏ duyệt, gộp luôn**. Nhắn trong chat cũng được; riêng khi công tắc tự merge đang tắt, repo không có CI hoặc có thay đổi cần người xem, nhắn "bỏ qua" chỉ gỡ các phát hiện, còn gộp thì bạn bấm nút. Đẩy commit mới thì các phát hiện cũ không còn giữ PR lại.
   - **Không review được:** gói ChatGPT, Grok Build và Antigravity chạy qua CLI vẫn còn công cụ đọc ghi file, nên không được dùng để đọc phần thay đổi. Đang chat bằng một trong ba gói đó thì Naota dùng thẻ kế tiếp trên trang Models (Claude, hoặc một nhà dùng API key). Model review bị lỗi thì khung chat báo rõ model và lý do, rồi bỏ qua lần đó.
6. **Merge.** CI xanh thì Naota **tự merge** theo kiểu merge mà repo cho phép. Không tự merge khi: công tắc của repo đang tắt, có thay đổi "ăn gian" cần người xem, repo không có CI, hoặc repo còn đòi người duyệt.

Lệnh kiểm tra của từng repo sửa được ở thẻ GitHub trên trang Kết nối dữ liệu, nút **Lệnh kiểm**. Công tắc **Tự merge ngay khi CI xanh** cũng ở đó, mặc định bật. **Duyệt chéo** nằm trong dấu ba chấm của repo, mặc định tắt.

## Bốn biểu tượng cạnh cuộc trò chuyện

- **Nhánh nhấp nháy (kèm số):** đang làm hoặc đang chờ CI. Con số là số việc chạy song song.
- **Nhánh có dấu tick, màu xanh:** sẵn sàng merge.
- **Biểu tượng hợp nhất, màu tím:** đã merge. Có thêm dấu cảnh báo nếu kiểm tra sau merge bị đỏ.
- **Tam giác cảnh báo:** cần xử lý lại, do xung đột, merge hỏng hoặc bị kẹt.

Bấm vào biểu tượng để mở bảng chi tiết: nhánh, link PR, từng kiểm tra CI, lý do kẹt, thay đổi cần người xem, việc kế tiếp đang chờ, và nút **Gộp** khi PR đã sẵn sàng.

## Việc kế tiếp

Giao nhiều việc một lúc ("xong cái này thì làm cái kia")? Naota xếp việc sau vào hàng và **chỉ bắt đầu khi PR hiện tại đã merge, và kiểm tra trên nhánh chính sau merge đã qua**. CI xanh không bao giờ tự đẻ ra việc mới ngoài những gì bạn đã giao.

## Bài học và số đo

- Mỗi lần CI hay kiểm tra trên máy đỏ rồi được sửa, Naota ghi một dòng bài học cho repo đó vào `Naota/learned/repos/` trong brain, và nạp lại ở lượt sau.
- Nút **Con số** trên thẻ GitHub cho biết theo từng engine và model: tỉ lệ xanh ngay lần đẩy đầu, số vòng sửa trung bình, số lỗi review chéo bắt được. Bạn chọn model dựa trên số thật.

## Gỡ repo

- **Bỏ khỏi cuộc trò chuyện** (bỏ tick ở dấu cộng → Repo GitHub): bản đã tải về vẫn được giữ.
- **Gỡ khỏi bộ não** (ở thẻ GitHub trên trang Kết nối dữ liệu): xoá bản trên máy, repo trên GitHub vẫn nguyên. Naota từ chối gỡ khi còn thay đổi chưa lưu, commit chưa đẩy, hoặc việc đang chạy.
- Xoá một cuộc trò chuyện thì thư mục làm việc sạch của nó được dọn. Thư mục còn việc dở thì được giữ lại.
