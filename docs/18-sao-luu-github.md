# Đồng bộ hai chiều giữa brain và GitHub

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/18-github-backup.md)*

Tính năng này giữ **MỌI brain trong thư mục brains** khớp với một repo GitHub **riêng tư** của bạn. Mọi thứ trong brain đều đi theo: ghi chú, Wiki, ký ức, agent và workflow. Việc đồng bộ chạy theo CẢ HAI CHIỀU. Máy này đẩy thay đổi của nó lên, đồng thời kéo về những gì máy khác đã sửa.

Bạn được hai điều:

- Hỏng máy hay mất VPS cũng không mất dữ liệu.
- **Dùng được nhiều máy cùng lúc**, ví dụ máy ở nhà và một VPS. Các máy tự khớp dữ liệu với nhau qua repo.

> Hãy để **mọi brain nằm trong thư mục brains**. Brain tạo bằng nút ➕ tự vào đó. Đồng bộ coi cả thư mục brains là một khối. Brain nào ở ngoài (chọn thư mục ngoài bằng nút 📁) sẽ KHÔNG được đồng bộ. Muốn đồng bộ thì chuyển nó vào brains.

Chỗ bật: trang **Ghi nhớ** (mục **Kiến thức** ở thanh bên trái), kéo xuống mục **⇅ Đồng bộ NAOTA với GitHub (2 chiều)**.

## Vì sao nên bật

Brain là tất cả những gì Naota đã học được về bạn và công việc của bạn. Nó nằm trên ổ đĩa của máy hoặc VPS. Chỉ có một bản thì một sự cố là mất hết. Khi đồng bộ với GitHub:

- Bạn có một bản sao nằm ở nơi khác, máy hỏng vẫn còn.
- Mỗi lần thay đổi đều được ghi lại. Bạn xem lại được, và quay về bản cũ được.
- Bạn làm xen kẽ trên nhiều máy. Sửa ở máy nhà thì lần đồng bộ sau VPS có ngay, và ngược lại.
- Máy mới chỉ cần dán repo và token rồi bấm đồng bộ là có lại đủ brain.

## Cần có gì

- Máy hoặc VPS phải có **git**. Thiếu git thì mục Đồng bộ báo "máy chưa cài git". Docker image chính thức đã có sẵn git.
- Một tài khoản GitHub.

## Cài đặt: 3 bước

### Bước 1. Tạo một repo GitHub riêng tư

1. Mở https://github.com/new
2. Đặt tên, ví dụ `naota-brain-backup`.
3. Chọn **Private**. BẮT BUỘC: brain có dữ liệu cá nhân và kinh doanh, không bao giờ để Public.
4. **ĐỪNG** tick "Add a README file". Repo phải trống để lần đẩy đầu không bị xung đột.
5. Bấm **Create repository**, rồi chép địa chỉ repo, có dạng `https://github.com/<tên-bạn>/naota-brain-backup`.

### Bước 2. Tạo token loại fine-grained

1. Mở https://github.com/settings/tokens?type=beta (Settings → Developer settings → **Fine-grained tokens** → Generate new token).
2. Đặt tên cho token và chọn thời hạn.
3. Ở **Repository access**, chọn Only select repositories, rồi chọn đúng repo `naota-brain-backup`.
4. Ở **Permissions** → Repository permissions → **Contents**, chọn **Read and write**.
5. Bấm Generate rồi **chép token ngay** (có dạng `github_pat_...`). Token chỉ hiện một lần.

### Bước 3. Dán vào Naota

1. Mở trang **Ghi nhớ**, tới mục **⇅ Đồng bộ NAOTA với GitHub (2 chiều)**.
2. Dán địa chỉ repo vào ô **Địa chỉ repo (https)**, dán token vào ô **Token GitHub (loại fine-grained, có quyền Contents)**.
3. Xem ô **Nhánh git**. Mặc định là `main`. Nếu repo của bạn dùng nhánh mặc định khác (ví dụ `master`) thì sửa ở đây, không thì sẽ đẩy nhầm nhánh.
4. Bấm **🔌 Thử kết nối**. Phải thấy chữ "Nối được rồi".
5. Bấm **⇅ Đồng bộ luôn** để chạy lần đầu.
6. Muốn chạy tự động: bật công tắc **Tự đồng bộ**, đặt **Bao lâu tự đồng bộ một lần (giờ)** (mặc định là 6), rồi bấm **💾 Lưu thiết lập**.

Có nhiều máy thì làm đủ 3 bước trên ở TỪNG máy: cùng repo, cùng nhánh. Token dùng chung hay mỗi máy một token đều được. Bật Tự đồng bộ ở mọi máy, các máy sẽ tự khớp nhau theo chu kỳ.

## Các ô và nút

- **Địa chỉ repo (https)**: repo GitHub riêng tư nhận bản sao, dạng `https://github.com/<bạn>/<repo>`.
- **Token GitHub (loại fine-grained, có quyền Contents)**: token để đẩy lên và kéo về. Naota cất nó trong `settings.json` ở dạng mã hoá, không bao giờ đưa lên repo.
- **Nhánh git**: nhánh để đẩy lên, mặc định `main`. Đây là khoá `backup.branch` trong `settings.json`.
- **Bao lâu tự đồng bộ một lần (giờ)**: bao lâu tự chạy một lần, mặc định 6 giờ.
- **Tự đồng bộ**: công tắc bật tắt chạy định kỳ. Khi tắt, nó hiện **○ Không**.
- **🔌 Thử kết nối**: thử repo và token, không đẩy gì lên.
- **⇅ Đồng bộ luôn**: chạy ngay một lượt đồng bộ đầy đủ.
- **💾 Lưu thiết lập**: lưu mọi ô ở trên, gồm cả công tắc Tự đồng bộ và số giờ.

## Một lượt đồng bộ chạy thế nào

Mỗi lượt làm 4 việc, lần lượt:

1. **Chụp lại** thư mục brains vào một bản sao sạch. Bản sao bỏ các file nhạy cảm và thư mục git riêng của từng brain. Rồi ghi lại những gì máy này đã đổi.
2. **Kéo về** bản mới nhất trên GitHub và **gộp lại**:
   - hai máy sửa hai file khác nhau thì tự ghép;
   - hai máy cùng sửa MỘT file thì **bản sửa sau thắng**. Bản thua được giữ nguyên thành file `.conflict-<local|remote>-<thời điểm>` nằm ngay cạnh, để bạn tự quyết;
   - một máy sửa, một máy xoá thì bản sửa thắng. Dữ liệu không mất một cách lặng lẽ.
3. **Áp kết quả** vào thư mục brains của máy. File bạn sửa tay đúng lúc đang đồng bộ thì không bị ghi đè: máy giữ bản của bạn, lượt sau gộp tiếp.
4. **Đẩy lên** GitHub bằng lệnh đẩy thường, KHÔNG dùng force. Nếu máy khác vừa đẩy chen vào, Naota tự kéo về, gộp tiếp, rồi đẩy lại.

Những điều giữ an toàn:

- Token **không** nằm trong brain và không lên repo. Nó ở trong `settings.json` nội bộ, file mà git đã bỏ qua. Thông báo lỗi cũng tự che token đi.
- **Chỉ file CHỮ được đồng bộ.** Ảnh, video, âm thanh, PDF và mọi file nhị phân khác không lên repo. Xem mục [Chỉ đồng bộ THÔNG TIN, không đồng bộ media](#chỉ-đồng-bộ-thông-tin-không-đồng-bộ-media) ngay bên dưới.
- Một số file chữ nhạy cảm cũng bị loại ra:
  - hội thoại gốc (`memory/conversations`);
  - log của loop và tự học (`Naota/loop-log`, `Naota/learn-log`, `Naota/learn-staging`);
  - số lần dùng skill (`Naota/skill-usage.json`);
  - file khoá, file `.tmp`, và `.git` riêng của từng brain.

  Các file này chỉ nằm trên máy đã tạo ra chúng.
- Thùng rác của brain (`brain-trash` trong thư mục state) nằm NGOÀI vùng đồng bộ, nên không lên repo.
- Máy có thư mục brains **trống** (máy mới, volume mới) được coi là đang KHÔI PHỤC. Nó chỉ nhận dữ liệu về, không bao giờ đẩy "trạng thái trống" lên đè mất bản sao.
- Xoá file hay xoá brain ở một máy thì lần đồng bộ sau các máy khác cũng xoá theo. Đồng bộ nghĩa là vậy. Nhưng repo là git, nên mọi thứ vẫn còn trong lịch sử commit, cần thì lấy lại được.

## Chỉ đồng bộ THÔNG TIN, không đồng bộ media

Đây là chỗ hay làm người dùng bất ngờ nhất. Đọc kỹ một lần là đủ.

**Chỉ file chữ lên GitHub.** Đó là ghi chú, Wiki, ký ức, skill, cấu hình việc định kỳ, script: các đuôi `.md`, `.txt`, `.html`, `.csv`, `.json`, `.yaml`, `.canvas`, `.py`, `.svg` và vài đuôi chữ khác. Danh sách đủ nằm ở `TEXT_EXTS` trong `server/git_brain.py`.

**Ảnh, video, âm thanh, PDF và mọi file nhị phân khác KHÔNG lên.** Chúng vẫn ở nguyên trên máy, dùng bình thường. Chỉ là chúng không vào lịch sử git và không sang máy khác theo đường này.

### Sao không đẩy hết lên cho chắc

Git được làm ra để **nhớ mãi mãi**. Đó là điểm khác hẳn một ổ đĩa hay Google Drive.

Mỗi lần commit, git lấy nội dung file, tính ra một mã băm, rồi cất nội dung đó thành một khối nén trong `.git/objects` (gọi là *blob*). Lần commit sau bạn xoá file, git chỉ ghi thêm một dòng "từ đây không còn file này". Còn blob thì vẫn phải giữ, vì bỏ đi thì không quay về commit cũ được. `git gc` cũng không dọn nó, vì nó vẫn đang được commit cũ dùng. Tóm lại: **xoá file khỏi git thì không đòi lại được dung lượng.**

Với chữ, đây là điểm mạnh. Git nén chữ rất tốt và chỉ lưu phần khác nhau giữa các bản. Một file `.md` sửa cả trăm lần cộng lại vẫn nhẹ hơn bạn nghĩ.

Với media thì ngược lại. File `.mp4` hay `.jpg` đã được nén sẵn, git không nén thêm được. Hai lần xuất một clip, với git là hai file khác hẳn nhau, chứ không phải một file sửa chút ít. Mỗi lần xuất lại là thêm nguyên một khối vào kho, mãi mãi. Một brain có vài trăm MB media, mỗi clip chỉnh vài lần, thì chỉ vài tháng repo đã lên nhiều GB. Máy mới tải repo về phải tải cả những bản đã bỏ từ năm ngoái.

Tới lúc đó muốn dọn thì phải **viết lại cả lịch sử** bằng `git filter-repo` hoặc BFG. Việc này đổi mã băm của mọi commit, khiến bản sao ở các máy khác không còn khớp và phải tải lại từ đầu. Naota đồng bộ hai chiều trên nhiều máy, nên với Naota đó là tai hoạ chứ không phải việc bảo trì. Cách đúng là đừng cho media vào ngay từ đầu.

### Thế media sao lưu ở đâu

Hãy dùng nơi lưu **bản mới nhất**: Google Drive, OneDrive, ổ cứng ngoài, NAS. Ở những nơi đó, xoá là mất thật và dung lượng được trả lại thật. Ảnh và video cần đúng như vậy. Hai thứ chia việc cho nhau chứ không thay nhau: git giữ tri thức cùng toàn bộ lịch sử của nó, Drive giữ file nặng ở bản mới nhất.

Mỗi lần bạn bấm **⇅ Đồng bộ luôn**, nếu có media bị bỏ qua thì Naota ghi rõ ngay dưới dòng trạng thái: bao nhiêu file, tổng bao nhiêu MB. Nếu bỏ qua mà không nói gì, có ngày bạn sẽ tưởng ảnh cũng đã được sao lưu, tới lúc mất máy mới biết là chưa.

### Muốn ảnh đi theo: công tắc "Gửi kèm cả ảnh"

Có người thật sự cần ảnh trong brain (ảnh chụp màn hình, ảnh sản phẩm cỡ vài trăm KB) đi cùng tri thức sang máy khác. Vì vậy khối đồng bộ có thêm công tắc **Gửi kèm cả ảnh**, mặc định tắt. Khi bật:

- Ảnh **jpg / png / gif / webp** cũng lên repo và đồng bộ hai chiều như file chữ, mỗi ảnh tối đa **10 MB**. Đổi mức này bằng biến môi trường `NAOTA_SYNC_ANH_MAX_MB`. Video, âm thanh, PDF và ảnh vượt mức thì vẫn không bao giờ lên. Thư mục `inbox/` cũng không lên, vì đó chỉ là chỗ chứa tạm cho một lượt chat.
- Máy đó **thôi tự dọn `attachments/`** (vẫn dọn `inbox/`). Lý do: nếu ảnh đã sao lưu mà máy dọn xoá vì hết hạn, lệnh xoá sẽ lan sang mọi máy và ảnh trong bản sao cũng biến mất. Hai việc này phải đi cùng nhau.

Ba điều nên nghĩ kỹ TRƯỚC khi bật:

1. **Git nhớ mãi mãi.** Ảnh đã đẩy lên thì ở luôn trong lịch sử repo. Sau này tắt công tắc cũng không lấy lại được dung lượng. Repo Private trên GitHub chứa vài trăm MB thoải mái: đủ cho ảnh công việc, không đủ cho kho ảnh gia đình.
2. **Nhiều máy chung một repo thì bật trên MỌI máy.** Máy chưa bật coi ảnh là "ngoài phạm vi": không đẩy lên, không nhận về, và cũng không xoá ảnh do máy khác đưa lên. Vì thế cài đặt lệch nhau không làm mất ảnh, chỉ làm máy đó không thấy ảnh.
3. **Video và file nặng vẫn nên để ở chỗ khác**: Drive, ổ ngoài, NAS.

### Media trong brain vẫn tự hết hạn

Khi KHÔNG bật "Gửi kèm cả ảnh", Naota coi `attachments/` và `inbox/` là chỗ chứa tạm. Cứ 6 tiếng, file cũ hơn **30 ngày** bị xoá. Nếu tổng dung lượng vượt **300 MB** thì xoá từ file cũ nhất cho tới khi xuống dưới mức đó. Luật này không thuộc phần đồng bộ, nhưng bạn nên biết vì đây là lý do ảnh cũ tự biến mất khỏi máy.

Muốn giữ lâu dài thì: chép nội dung ra một note `.md`, chuyển file sang thư mục khác trong brain, hoặc nới hay tắt luật dọn (khoá `media` trong `settings.json`). Cách tắt có ở [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md).

## Lấy lại brain trên máy mới

Không cần gõ lệnh git. Cài Naota, mở **Ghi nhớ → ⇅ Đồng bộ NAOTA với GitHub (2 chiều)**, dán repo, token và đúng tên nhánh, rồi bấm **⇅ Đồng bộ luôn**. Toàn bộ brain về lại đủ. Cách cũ là `git clone` thẳng vào thư mục brains, vẫn dùng được.

## Xử lý file .conflict-*

Nếu hai máy cùng sửa một file giữa hai lần đồng bộ, cạnh file gốc sẽ có thêm một file kiểu `ten-file.conflict-local-20260702-101530.md`:

- File gốc là bản THẮNG, tức bản được sửa sau cùng.
- File `.conflict-*` là bản THUA, giữ nguyên nội dung để bạn so và tự gộp nếu cần.
- Xem xong thì xoá file `.conflict-*`. File này cũng được đồng bộ giữa các máy như mọi file khác.

## Giữ an toàn

- **Luôn dùng repo Private.** Brain có thể có số liệu kinh doanh, tên khách hàng, có khi cả khoá bạn lỡ dán vào hội thoại.
- Đặt thời hạn cho token, và chỉ cho quyền **Contents** trên đúng repo đó. Đừng cấp rộng hơn.
- Mỗi repo chỉ dùng cho MỘT bộ brains. Đừng trỏ hai hệ thống Naota dùng cho hai việc khác nhau (dữ liệu khác hẳn nhau) vào cùng một repo. Đồng bộ sẽ trộn dữ liệu của chúng vào nhau, đúng như nó được thiết kế.

## Lỗi hay gặp

- **"máy chưa cài git".** Vào trang **Kết nối dữ liệu**, bấm **Nối** (hoặc **Cài đặt git**) ở thẻ GitHub, Naota tự cài git. Hoặc tự cài trên máy hay VPS. Docker image chính thức đã có sẵn.
- **Thử kết nối báo lỗi 403.** Token chưa có quyền Contents: Read and write, hoặc chọn sai repo.
- **Đẩy được mà trên GitHub không thấy file ở nhánh quen.** Ô **Nhánh git** đang khác nhánh mặc định của repo (Naota mặc định dùng `main`). Sửa ô Nhánh git cho đúng, bấm Lưu thiết lập, rồi đồng bộ lại.
- **"push liên tục bị vượt".** Nhiều máy đang đồng bộ dồn dập cùng lúc. Vài phút sau bấm lại, cơ chế tự gộp sẽ khớp.
- **"Áp bản đồng bộ về máy lỗi N file".** Có file trên máy đang bị khoá hoặc không ghi được, ví dụ đang mở trong một app khác. Lượt này KHÔNG đẩy gì lên, nên vẫn an toàn. Đóng app đang giữ file rồi đồng bộ lại.
- **Thấy nhiều file `.conflict-*`.** Hai máy hay sửa cùng một file giữa hai lần đồng bộ. Rút ngắn chu kỳ Tự đồng bộ, hoặc chia mỗi máy làm một mảng riêng. Xử lý các file đó theo mục ở trên.
- **Repo sao lưu nặng lên rất nhanh.** Thường là do bật "Gửi kèm cả ảnh" với brain có nhiều ảnh. Dung lượng đã vào lịch sử thì không rút ra được. Từ giờ bớt thêm ảnh mới, hoặc tắt công tắc (ảnh cũ vẫn còn trong lịch sử).
- **Đã bật "Gửi kèm cả ảnh" mà máy khác không thấy ảnh.** Máy đó chưa bật công tắc nên không nhận ảnh về. Bật trên mọi máy dùng chung repo.
- **Muốn thôi chạy tự động.** Tắt công tắc Tự đồng bộ rồi bấm Lưu thiết lập. Bạn vẫn bấm "Đồng bộ luôn" bằng tay được.

---

Đọc thêm: [08 - Việc định kỳ & Nhắc hẹn](08-viec-dinh-ky.md) · [13 - Second Brain: bộ nhớ, Wiki](13-second-brain-bo-nho-wiki.md) · [22 - Tự học](22-tu-hoc.md) · [17 - Khắc phục sự cố](17-khac-phuc-su-co.md)
