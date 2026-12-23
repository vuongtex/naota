# Second Brain: bộ nhớ, Wiki, INGEST

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/13-second-brain.md)*

Second Brain là "bộ não bên ngoài" của Naota: một thư mục ghi chú Markdown mà Naota đọc, gom dần và nhớ lâu. Có nó, Naota không chỉ trả lời trong lúc chat mà còn nhớ về bạn, về việc kinh doanh của bạn, và càng dùng càng hiểu bạn hơn.

Trang này giải thích: Second Brain gồm những gì, cách tạo và chuyển qua lại giữa nhiều "não", cách để Naota nhớ lâu, và cách "tiêu hoá" tài liệu (INGEST) để file thô thành tri thức dùng lại được.

## Second Brain gồm những gì

Một Second Brain (gọi ngắn là "brain" hay "vault") là một thư mục trên máy hoặc VPS, chia thành các phần:

- **Sources** (`sources/`): ghi chú thô như bài viết, ảnh chụp, file bạn thả vào. Đây là "bản gốc".
- **Wiki** (`wiki/`): tri thức đã chắt lọc, gồm khái niệm, framework, quy trình, nối chéo nhau bằng `[[...]]`.
- **Memory** (`memory/`): bộ nhớ sống, những gì Naota nhớ về bạn và doanh nghiệp.
- **Agents / Workflows** (`agents/`, `workflows/`): lớp vận hành, xem [Agents & Workflows](07-agents-va-workflows.md).
- **Skills** (`skills/`): bản chuẩn của các kỹ năng, mỗi skill một thư mục `skills/<slug>/SKILL.md`. Naota tự chép sang `.claude/skills` để Claude Code nạp trực tiếp (xem [Skills](06-skills.md)).
- **Tầng vận hành** (`Naota/`): những thứ chat tạo ra, gồm việc lặp `Naota/loops/<slug>.md`, luật cho từng cuộc chat Zalo `Naota/zalo/<slug>.md`, nhắc hẹn `Naota/reminders.json`, và chỉ mục năng lực `Naota/index.md` (tự sinh từ file, đừng sửa tay).
- **Sổ bullet journal** (`00 - Dashboard/`, `01 - Daily Log/`, `02 - Weekly Log/`...): nơi ghi chép và task hằng ngày; khối Dataview lấy dữ liệu từ đây (xem [Task & Dataview trong note](19-task-va-dataview.md)).
- **Vùng cache** (`attachments/`, `inbox/`): ảnh và file đính kèm; `inbox/telegram/` là chỗ file gửi qua Telegram rơi vào. **Hai thư mục này là cache, tự hết hạn**. Đọc phần riêng bên dưới trước khi để tài liệu quý ở đây.

Ba phần làm nên "second brain" đúng nghĩa là **Sources + Wiki + Memory**:

- **Sources** chứa nguyên liệu thô, chưa xử lý.
- **Wiki** là tri thức đã lọc, nối với nhau thành mạng; đây chính là thứ Naota vẽ ra trong [Đồ thị tri thức](03-do-thi-tri-thuc.md).
- **Memory** là bộ nhớ dài hạn để Naota "nhớ bạn".

Cách chạy: **Sources -> (INGEST) -> Wiki**. Tri thức được gom dần, bộ não dày lên, mỗi lần hỏi không phải đi tìm lại từ đầu.

## Brain nằm ở đâu trên ổ đĩa

Mọi brain nằm chung trong một thư mục cha tên `brains/`, mỗi thư mục con là một brain. Chạy trên máy thì đó là `brains/` ngay trong thư mục Naota; bản Docker hay VPS mặc định là `/brains` (gắn riêng để sao lưu được). Muốn đổi chỗ thì dùng biến môi trường `BRAINS_DIR`, xem [Cấu hình .env](16-cau-hinh-env.md).

Brain đầu tiên tên là **Brain Default**, nằm ở `brains/Brain Default`.

`BRAIN_PATH` chỉ là biến cũ từ hồi Naota có đúng một brain, còn giữ để chuyển dữ liệu sang cách sắp xếp mới. Đừng dùng nó để trỏ brain đang làm việc.

## Mở ở đâu

Second Brain không nằm gọn trong một trang mà rải ở vài chỗ trên dashboard (cổng mặc định `7777`). Thanh điều hướng bên trái xếp trang thành từng nhóm:

1. **Góc trái thanh trên cùng**: ô chọn brain. Bấm vào là hiện bảng **Chọn bộ não**, để tạo, chọn, xoá brain.
2. **Khung chat** (màn **Bản đồ bộ não** hoặc trang **Trò chuyện** (đầu thanh bên)): chỗ thả file để INGEST và bảo "nhớ điều này".
3. **Trang Ghi nhớ** (mục **Kiến thức**): số ký ức đã học, nút học ngay, Curator dọn dẹp, và khối đồng bộ brain lên GitHub. Xem [Tự học](22-tu-hoc.md).
4. **Trang Tài liệu** (mục **Kiến thức**): duyệt, sửa, tải lên, tải về mọi file trong brain. Xem [Quản lý tệp tin](05-quan-ly-tep-tin.md).
5. **Mục Lặp lại** (trang **Việc cần làm**, tab **Việc của Naota**, mục **Lặp lại**): nơi xem các việc lặp, ví dụ việc để Naota tự tiêu hoá nguồn theo lịch. Xem [Việc định kỳ và nhắc hẹn](08-viec-dinh-ky.md).
6. **Trang Cài đặt** (nhóm **Hệ thống**): nhóm **Giao diện và bộ não**, mục **Chuẩn hóa bộ não**, để sắp lại thư mục cho chuẩn.

## Nhiều bộ não trong một Naota

Bạn có thể nuôi nhiều brain tách riêng, ví dụ một brain cho kinh doanh, một brain cho việc học của bản thân. Mỗi brain là một second brain độc lập: sources, wiki, bộ nhớ, skills, agents đều riêng.

Ô chọn brain nằm ở góc trái thanh trên cùng. Bấm vào thì hiện bảng **Chọn bộ não**, trong đó có:

- **Tạo bộ não** (cuối bảng): tạo một second brain mới.
- Nút thùng rác (nhãn "Xoá", ở cuối dòng của từng brain): đưa brain đó vào thùng rác, giữ 30 ngày.
- **Mở thư mục ngoài** (cuối bảng): trỏ tới một thư mục ghi chú `.md` có sẵn trên máy.

**Brain Default** là não gốc, không xoá được.

### Chọn brain để làm việc

1. Bấm ô chọn brain ở góc trái thanh trên.
2. Chọn tên brain muốn dùng. Mỗi dòng có tên brain và bên dưới là số ghi chú (số file `.md` Naota đếm được). Số đó chạm trần đếm (5000) thì có thêm dấu `+`, nghĩa là "ít nhất chừng này" chứ không phải tổng thật. Trên máy tính danh sách thả xuống ngay dưới nút, trên điện thoại nó trượt lên từ đáy màn hình; có nhiều brain thì có thêm ô tìm.
3. Cả Naota (chat, đồ thị, bộ nhớ, agents) chuyển ngay sang brain đó, không phải tải lại trang.

### Xếp thứ tự brain

1. Mở ô chọn brain, bấm **Sắp xếp**.
2. Kéo tay nắm (biểu tượng mũi tên hai chiều) ở đầu dòng, hoặc bấm mũi tên lên, xuống ở cuối dòng.
3. Bấm **Xong**. Thứ tự được lưu trên máy chủ Naota, nên điện thoại và máy tính thấy như nhau.

Chưa xếp lần nào thì brain theo thứ tự tên hiển thị, phần số so theo giá trị: "2-..." đứng trước "10-...". Brain tạo sau lần xếp sẽ đứng cuối.

### Tạo brain mới

1. Mở ô chọn brain, bấm **Tạo bộ não**.
2. Gõ tên vào ô hiện ra (chữ mờ ghi "Tên bộ não mới"), rồi bấm **Tạo**.
3. Naota tạo một thư mục con mới trong `brains/`, dựng sẵn khung chuẩn (sources, agents, workflows, memory, skills, wiki, attachments và bộ sổ bullet journal), rồi chọn luôn brain vừa tạo.

Để an toàn, tên brain bị bỏ các ký tự đặc biệt (`: * ? " < > |`), bỏ dấu chấm ở hai đầu, và cắt còn tối đa 60 ký tự.

### Dùng một thư mục ghi chú có sẵn (folder ngoài)

Bạn đã có một kho ghi chú `.md` ở đâu đó trên máy (ví dụ vault Obsidian) thì:

1. Mở ô chọn brain, bấm **Mở thư mục ngoài**.
2. Chọn đúng thư mục chứa các file `.md`.
3. Naota dùng thư mục đó làm brain. Folder ngoài chỉ được "trỏ tới", nên không bị xoá khỏi ổ đĩa, bạn chỉ gỡ được nó khỏi danh sách.

Naota tự dọn danh sách folder ngoài: mục nào trùng đường dẫn với một brain thật, hoặc trỏ tới thư mục đã bị xoá khỏi ổ đĩa, sẽ tự biến khỏi menu. Lúc không kiểm được (máy chủ lỗi chập chờn) thì mục đó được giữ nguyên, không xoá nhầm.

### Xoá một brain (vào thùng rác, giữ 30 ngày)

Xoá brain **không mất luôn**. Naota chuyển cả thư mục vào thùng rác trên máy, 30 ngày sau mới dọn hẳn. Naota cũng ghi một "giấy báo tử" để việc xoá lan sang mọi máy đang đồng bộ chung; đã bật sao lưu GitHub thì lệnh xoá được đẩy lên ngay, không chờ tới lượt.

1. Mở ô chọn brain, tìm dòng của brain muốn xoá.
2. Bấm nút thùng rác (nhãn "Xoá") ở cuối dòng đó.
3. Phần hiện ra ghi rõ: "Hãy giữ một bản bằng nút Xuất ra file .zip. Sau 30 ngày trong thùng rác, (tên brain) mất hẳn ở mọi máy đồng bộ." Nó bắt bạn **gõ ĐÚNG tên thư mục** của brain để xác nhận.
4. Gõ đúng thì nút **Xoá bộ não** mới bấm được. Bấm xong, brain vào thùng rác, kèm thông báo "(tên brain) đã vào thùng rác, được giữ ở đó 30 ngày." Đang mở đúng brain đó thì Naota quay về Brain Default.

Thùng rác là thư mục `brain-trash` trong thư mục state của Naota (`NAOTA_STATE_DIR`; chạy trên máy là thư mục `server/`, bản Docker là volume state). Mỗi lần xoá tạo một thư mục con dạng `Tên brain__20260729-153012`. Việc dọn thùng rác quá 30 ngày chạy kèm mỗi lượt đồng bộ brain lên GitHub.

Brain đang là **mặc định** (lúc mới cài là Brain Default) thì không xoá được. Muốn xoá nó, đặt một brain khác làm mặc định trước, rồi xoá như các brain khác.

Với folder ngoài, cuối dòng chỉ có nút **Gỡ khỏi danh sách**: nó hỏi "Danh sách sẽ bớt (tên). File trên máy giữ nguyên. Gỡ nhé?" rồi chỉ gỡ mục đó khỏi menu. Dữ liệu trên ổ đĩa còn nguyên.

### Sắp lại cấu trúc một brain

Brain có kiểu sắp xếp cũ (ví dụ ghi chú nằm trong `Naota/agents`, thư mục `Memory` viết hoa, skill nằm trong `.claude/skills`) thì gom được về một kiểu phẳng thống nhất:

1. Vào **Cài đặt** (nhóm **Hệ thống** trên thanh bên).
2. Mở nhóm **Giao diện và bộ não**, kéo tới mục **Chuẩn hóa bộ não**.
3. Bấm **Chuẩn hóa bộ não đang chọn**, rồi đồng ý ở hộp thoại: "Xếp thư mục bộ não này theo chuẩn? (Naota lưu bản git trước, không đụng thư mục đã đúng chỗ.)"

Việc này an toàn: chỉ chuyển khi thư mục đích chưa có, không ghi đè. Nó gom `Naota/agents` về `agents/`, `Naota/workflows` về `workflows/`, `Memory` về `memory/`, và dời skill cũ ở `.claude/skills` sang `skills/` (cả phần skill đang tắt, để skill bạn đã tắt không tự bật lại).

## `attachments/` và `inbox/` là vùng cache, không phải kho lưu trữ

Không biết trước luật này thì rất dễ mất dữ liệu. Naota coi hai thư mục này là **vùng cache**: chỗ nguyên liệu đi qua, không phải chỗ cất tri thức.

- File trong đó quá **30 ngày** thì tự bị dọn. Tổng dung lượng vượt **300MB** thì Naota dọn từ file cũ nhất cho tới khi xuống dưới mức đó.
- Riêng ghi chú `.md` lỡ nằm trong hai thư mục này thì được giữ lại, không bị dọn.
- Naota dọn mỗi 6 tiếng một lần. Thư mục tạm (nơi file bạn vừa dán vào khung chat rơi vào) có hạn riêng, ngắn hơn: **3 ngày**.
- Hai thư mục này **nằm ngoài git của brain**, nên không đi theo bản sao lưu GitHub và không làm phình lịch sử repo.
- Ảnh cũ đã hết hạn mà hiện lại trong hội thoại thì thành một ô xám viền đứt ghi **"không còn mở xem được nữa"**, thay cho biểu tượng ảnh vỡ.
- Muốn tắt hẳn việc tự dọn thì đặt `enabled: false` ở khoá `media` trong `settings.json`. Số ngày và dung lượng cũng chỉnh ở đó.

Nói gọn: tài liệu muốn giữ lâu thì chuyển sang `sources/` hoặc `wiki/`, đừng để trong `attachments/` hay `inbox/`. Chi tiết ở [Quản lý tệp tin](05-quan-ly-tep-tin.md).

## Bộ nhớ dài hạn: để Naota "nhớ bạn"

Bộ nhớ sống nằm ở `memory/` trong brain đang chọn, gồm:

- `memory/MEMORY.md`: chỉ mục, mỗi ký ức một dòng. File này được nạp sẵn ở đầu mỗi câu hỏi, nên Naota luôn có sẵn phần "nhớ nền" về bạn.
- `memory/facts/*.md`: chi tiết từng ký ức, mỗi file một sự thật.
- `memory/conversations/YYYY-MM-DD.md`: nhật ký hội thoại thô, làm nguyên liệu để học.

Naota chia ký ức làm 4 loại: thông tin về bạn (`user`), cách bạn thích làm việc (`preference`), sự thật về kinh doanh (`business`), và quyết định đã chốt (`decision`).

### MEMORY.md có giới hạn khi nạp vào ngữ cảnh

`MEMORY.md` được nạp vào **mọi** lượt chat, nên có trần chừng **20.000 ký tự** (đổi bằng biến môi trường `NAOTA_MEMORY_INDEX_MAX`). Brain dày tới mức vượt trần thì Naota rút gọn từng bậc, ưu tiên giữ đủ số ký ức:

1. Cắt phần mô tả mỗi dòng còn 100 ký tự, rồi còn 60 ký tự.
2. Chỉ giữ tiêu đề và đường dẫn file, bỏ mô tả.
3. Bất đắc dĩ mới bỏ bớt dòng; khi đó Naota ghi rõ còn bao nhiêu ký ức chưa liệt kê và chỉ chỗ đọc tiếp trong `memory/facts/`.

Tức là ký ức không mất, chỉ phần chỉ mục gọn lại; chi tiết đầy đủ vẫn ở `memory/facts/` và Naota đọc được lúc nào cũng được.

### Nhật ký hội thoại được che bí mật trước khi ghi

Trước khi ghi vào `memory/conversations/`, Naota tự che những thứ trông như bí mật mà bạn lỡ dán vào chat: khoá API (`sk-`, `xai-`, `gsk_`, `hf_`, `tvly-`), token GitHub (`ghp_`, `gho_`, `github_pat_`), khoá Google (`AIza`), JWT, token bot Telegram, header `Authorization`, và mật khẩu trong chuỗi kết nối cơ sở dữ liệu. Chúng được thay bằng dạng rút gọn như `sk-abc...wxyz` hoặc `***`.

Thêm nữa, tin nhắn nào dài quá 4.000 ký tự thì bị cắt bớt khúc giữa (giữ 2.800 ký tự đầu và 1.000 ký tự cuối), kèm một dòng ghi rõ đã cắt bao nhiêu, để nhật ký không phình.

Hai điều nữa nên biết:

- Hội thoại qua **Telegram** cũng được ghi vào `memory/conversations/` như chat web, và cũng vào vòng tự học. Xem [Kênh Telegram](11-telegram.md).
- Thư mục `memory/conversations/` nằm trong `.gitignore` của brain, nên nhật ký thô **không** lên bản sao lưu GitHub. Git chỉ giữ phiên bản của tri thức đã chắt lọc: `facts/`, `wiki/`, `skills/`, `MEMORY.md`.

### Xem đã học được bao nhiêu ký ức

Số ký ức nằm ở dòng **Con số** trên trang **Ghi nhớ** (mục **Kiến thức**), dạng `Con số · Ký ức: 87 · Wiki: 42 · MEMORY.md: 18363B ...`. Con số "Ký ức" là số file trong `memory/facts/` của brain đang chọn; đổi brain thì số này đổi theo.

Ô "BỘ NHỚ DÀI HẠN" ở cột chat ngày trước đã bị gỡ; mọi thứ về học và bộ nhớ nay gom về trang Ghi nhớ.

### Bảo Naota nhớ một điều

Trong lúc chat, chỉ cần nói rõ:

- "nhớ điều này"
- "ghi nhớ ..."

Gặp các cụm đó, Naota phải tạo ngay một ký ức mới: viết một file trong `memory/facts/` và thêm một dòng vào `MEMORY.md`. Ví dụ "Nhớ điều này: shop tôi nghỉ bán Chủ Nhật" sẽ thành một sự thật loại `business`.

Naota chỉ ghi điều lâu dài, đáng nhớ. Chuyện nhất thời thì bỏ qua, và ký ức đã có thì không tạo bản sao (trùng thì sửa file cũ).

### Học từ hội thoại (vòng gộp ký ức)

Vòng này làm Naota khôn dần: đọc lại hội thoại gần đây, rút ra sự thật mới, gộp chỗ trùng, bỏ ký ức đã sai, và **đúc khái niệm dùng lại được thành trang Wiki**.

Vòng này nay tự chạy ở phía máy chủ sau mỗi lượt chat (có độ trễ để khỏi dồn dập), bằng một tiến trình học chỉ đọc và chạy riêng; người ghi file là mã đáng tin chứ không phải AI. Mặc định đã bật.

Điểm quan trọng: Naota tách rõ hai thứ. Sự thật về bạn và doanh nghiệp thì vào `memory/facts/`. Khái niệm, framework, quy trình dùng lại được thì được chắt thành trang Wiki (có `[[wikilink]]`). Mỗi thứ một chỗ, nên đồ thị tri thức dày lên mà không lẫn với ghi chú cá nhân.

Bật, tắt, chọn chế độ ghi, chọn học gì, bấm học ngay, xem "NAOTA đã tự học gì" và hoàn tác một lần học: tất cả ở trang **Ghi nhớ**. Xem [Tự học](22-tu-hoc.md).

## INGEST: tiêu hoá tài liệu thành tri thức

INGEST biến một file thô (bài viết, ảnh chụp, ghi chú) thành một nguồn trong `sources/`, rồi từ đó chắt lên Wiki. Kết quả là Naota tóm tắt, rút ý chính, viết Wiki và có thể gợi ý task.

### Làm từng bước

1. Mở khung chat (màn **Bản đồ bộ não** hoặc trang **Trò chuyện**).
2. Thả file vào ô nhập chat (kéo thả, vùng thả ghi "📎 Thả file vào đây"), hoặc bấm nút **+** cạnh ô nhập (chữ gợi ý "Thêm file, lệnh, kết nối") rồi chọn **Gắn file hoặc ảnh**. Ảnh hay file chữ đều được. File được tải lên và chờ ở khu tạm.
3. Mặc định Naota **chỉ đọc file rồi trả lời**, chưa lưu vào đâu. Cần tóm tắt nhanh thì cứ gõ câu hỏi như thường.
4. Muốn Naota lưu và tiêu hoá thì nói rõ một trong các cụm: **"lưu vào source"**, **"ingest"**, hoặc **"ghi vào second brain"**.
5. Khi đó Naota sẽ:
   - Với file chữ: đọc hết, tạo một file `.md` sạch trong `sources/` có frontmatter ghi nguồn.
   - Với ảnh: đọc hiểu và tả nội dung ảnh bằng tiếng Việt, tạo `.md` trong `sources/`, chuyển ảnh gốc vào `attachments/` rồi nhúng lại.
6. Từ nguồn đó, Naota rút ý chính và cập nhật Wiki, đồng thời có thể đề xuất task nếu tài liệu mở ra việc cần làm.

Nhớ luật vùng cache ở trên: ảnh gốc trong `attachments/` hết hạn sau 30 ngày, còn file `.md` trong `sources/` thì ở lại mãi. Vì thế phải ingest, chứ không chỉ thả file vào rồi để đó.

### Để Naota xử lý nguồn theo lịch

Dồn nhiều nguồn chưa xử lý thì giao cho Naota một **việc lặp** chạy nền. Việc lặp được tạo bằng lời trong chat:

1. Nói với Naota việc gì và bao lâu một lần, ví dụ: "Cứ 60 phút đọc 1 source chưa xử lý trong sources rồi đề xuất Wiki page nên tạo". Chu kỳ ngắn nhất là 5 phút.
2. Naota tự viết file việc lặp. Việc mới để ở trạng thái tắt, mức quyền mặc định là **Toàn quyền**. Muốn nhẹ hơn thì nói thêm "chỉ ghi nháp" (**Ghi nháp**) hoặc "chỉ đề xuất" (**Đề xuất**).
3. Mở trang **Việc cần làm**, tab **Việc của Naota**, mục **Lặp lại**. Bấm vào tên việc, đọc lại nội dung rồi gạt công tắc **Cho chạy**.

Chi tiết từng mức quyền, cách bật tắt, xem nhật ký và mẹo an toàn: [Việc định kỳ và nhắc hẹn](08-viec-dinh-ky.md).

## Hỏi Wiki: tìm trước, đọc sau

Khi bạn hỏi điều brain đã có ("wiki có gì về giá bán", "so sánh hai framework"), Naota không còn đọc cả `wiki/index.md` rồi mở nguyên từng trang. Nó dùng công cụ `naota_wiki` để lấy đúng đoạn cần, nên mỗi câu hỏi tốn ít token hơn nhiều khi Wiki đã dày.

Bạn không phải bật gì. Lần hỏi đầu, Naota tự lập chỉ mục cho mọi ghi chú trong `wiki/` và `sources/`; các lần sau chỉ đọc lại file vừa đổi.

Công cụ này làm ba việc:

- **Tìm** (`op=search`): trả các đoạn khớp nhất, trang Wiki xếp trước trang nguồn, kèm các trang có `[[link]]` nối với chúng. Gõ không dấu vẫn ra chữ có dấu.
- **Đọc** (`op=read`): một đoạn kèm phần chữ xung quanh, hoặc chỉ một mục của một trang (dạng `[[Trang#Mục]]`). Trang dài mà không nêu mục thì Naota nhận mục lục để chọn, khỏi đọc cả trang.
- **Bản đồ** (`op=map`): bản tổng quan chừng 1.500 ký tự, gồm số trang, các trang được nối nhiều nhất, các thư mục, trang mồ côi và link gãy.

Mỗi câu trả lời của công cụ có trần ký tự (mặc định 6.000 khi tìm, 8.000 khi đọc). Vượt trần thì đoạn khớp nhất luôn được giữ, còn phần bị cắt được ghi tên kèm số ký tự cần để lấy đủ, nên Naota biết mình đang thiếu gì.

Chỉ mục nằm trong thư mục state của Naota (file `wiki_recall.db`), không nằm trong brain. Xoá file đó thì lần hỏi sau Naota tự lập lại. Muốn tắt hẳn: đặt `NAOTA_WIKI_RECALL=0` trong `.env` rồi khởi động lại, Naota quay về cách đọc `wiki/index.md` như trước. Bot chăm khách không thấy công cụ này.

## Soát lỗi Wiki (LINT)

Wiki dày rồi thì nên soát định kỳ. LINT chỉ **đọc và kể ra vấn đề**, không tự sửa, nên rất an toàn.

Nút "LINT Wiki" riêng ngày trước không còn. LINT nay chạy bên trong **Dọn dẹp định kỳ** (Curator) ở trang **Ghi nhớ** (mục **Kiến thức**), với dòng mô tả đúng như trên màn hình: "Xếp index, góp ý lỗi Wiki, rút gọn MEMORY.md. Không xoá gì."

1. Vào **Ghi nhớ** trong mục **Kiến thức** trên thanh bên.
2. Bấm **🧹 Dọn ngay** để chạy một lượt luôn. Nút đổi thành "Đang dọn...".
3. Hoặc bấm nút trạng thái ở mục **Dọn dẹp định kỳ** (Curator) để chuyển từ "○ Tắt" sang "● Bật", rồi bấm **💾 Lưu cấu hình** để Naota tự chạy theo chu kỳ (mặc định Curator đang tắt; bật lên thì chu kỳ là 24 giờ).

Kết quả không sửa gì, chỉ ghi xuống khối **Nhật ký học** dưới dạng "Wiki LINT (đề xuất, chưa sửa)". Nó tìm: trang trùng nhau, trang không ai trỏ tới (mồ côi), liên kết `[[...]]` gãy, chỗ mâu thuẫn chưa giải, và mảng kiến thức còn mỏng. Đọc danh sách rồi tự chọn sửa chỗ nào, đừng để Naota sửa hàng loạt một lúc. Muốn xem nhanh trang mồ côi và link gãy mà không chạy cả lượt thì hỏi Naota "bản đồ wiki" (công cụ `naota_wiki` op=map).

## Tra nhanh: muốn gì, vào đâu, bấm gì

- **Đổi brain đang làm việc**: góc trái thanh trên cùng, bấm ô chọn brain (`🧠 Tên brain · số note`).
- **Tạo brain mới**: góc trái thanh trên cùng, bấm ô chọn brain rồi **Tạo bộ não**.
- **Xoá brain (vào thùng rác 30 ngày)**: góc trái thanh trên cùng, bấm ô chọn brain, bấm nút thùng rác ở dòng của brain rồi gõ đúng tên thư mục.
- **Trỏ tới vault Obsidian có sẵn**: góc trái thanh trên cùng, bấm ô chọn brain rồi **Mở thư mục ngoài**.
- **Gỡ folder ngoài khỏi menu**: trong ô chọn brain, bấm **Gỡ khỏi danh sách** ở dòng của folder đó (không đụng ổ đĩa).
- **Xem số ký ức, số trang Wiki**: mục Kiến thức → Ghi nhớ, đọc dòng **Con số**.
- **Bắt học một lượt ngay**: mục Kiến thức → Ghi nhớ, bấm **▶ Học luôn**.
- **Soát lỗi Wiki**: mục Kiến thức → Ghi nhớ, bấm **🧹 Dọn ngay**.
- **Lùi lại lần học mới nhất**: mục Kiến thức → Ghi nhớ, bấm **↶ Lùi lại lần học mới nhất**.
- **Sao lưu brain lên GitHub**: mục Kiến thức → Ghi nhớ, khối **⇅ Đồng bộ NAOTA với GitHub (2 chiều)**.
- **Duyệt, sửa file trong brain**: mục Kiến thức → Tài liệu, cây thư mục bên trái.
- **Giao việc lặp tiêu hoá nguồn**: nói với Naota trong chat, rồi bật việc ở trang Việc cần làm, mục **Lặp lại**.
- **Sắp lại thư mục brain**: nhóm Hệ thống → Cài đặt, bấm **Chuẩn hóa bộ não đang chọn**.

## Mẹo

- **Tách brain theo mục đích.** Một brain cho kinh doanh, một brain cho việc riêng thì đồ thị tri thức và bộ nhớ gọn, ít nhiễu.
- **Nói "nhớ điều này" cho những gì lâu dài.** Ví dụ ngách sản phẩm, kênh bán chính, quyết định về giá. Đừng bảo nhớ chuyện nhất thời (hôm nay bận, tin vừa gửi); loại này Naota vốn đã bỏ qua.
- **Muốn tiêu hoá tài liệu thì phải nói rõ.** Chỉ thả file thì chưa lưu, phải kèm cụm "lưu vào source" hoặc "ingest". Hỏi như thường thì Naota đọc xong là thôi.
- **Bộ nhớ đi theo thư mục.** Đổi máy hay chuyển VPS, chỉ cần trỏ Naota về đúng thư mục brain là mọi ký ức và Wiki còn nguyên.
- **Đừng tự dựng git để đồng bộ.** Trang Ghi nhớ đã có sẵn khối **⇅ Đồng bộ NAOTA với GitHub (2 chiều)**: đẩy cả thư mục brains lên một repo riêng tư và kéo thay đổi từ máy khác về. Hướng dẫn từng bước ở [Sao lưu brain lên GitHub](18-sao-luu-github.md).
- **Xem tri thức bằng hình** ở [Đồ thị tri thức](03-do-thi-tri-thuc.md): mỗi nguồn và trang Wiki là một điểm, liên kết `[[...]]` là đường nối.

## Khi gặp trục trặc

- **Không thấy mục "BỘ NHỚ DÀI HẠN" hay nút "Học ngay từ hội thoại" ở cột chat.** Ô đó đã bị gỡ. Mọi thứ về học và bộ nhớ nay ở trang **Ghi nhớ** (mục **Kiến thức**): số ký ức ở dòng **Con số**, học tay bằng nút **▶ Học luôn**.
- **Chat nhiều mà số ký ức vẫn là 0.** Ký ức chỉ được ghi khi có thông tin lâu dài đáng nhớ, khi bạn nói "nhớ điều này", hoặc sau một lượt học. Chat phiếm không sinh ký ức. Vào trang Ghi nhớ xem tự học có đang bật và cách ghi có phải **Tự ghi** không.
- **Thả file mà không thấy vào Sources.** Đúng như thiết kế: mặc định chỉ đọc. Phải gõ kèm "lưu vào source" hay "ingest" thì Naota mới tạo file `.md` trong `sources/`.
- **Ảnh cũ trong hội thoại thành ô xám "không còn mở xem được nữa".** Đúng như thiết kế: `attachments/` là vùng cache, ảnh quá 30 ngày bị dọn. Nội dung ảnh đã được rút thành `.md` trong `sources/` lúc ingest thì vẫn còn.
- **Lỡ xoá nhầm brain.** Chưa mất ngay: thư mục nằm trong `brain-trash` ở thư mục state của Naota, tên dạng `Tên brain__20260729-153012`, giữ 30 ngày. Cách lấy lại an toàn: mở ô chọn brain, bấm **Tạo bộ não** để tạo lại brain **đúng tên cũ** (việc này gỡ giấy báo tử để brain không bị xoá lại khi đồng bộ), rồi chép nội dung từ thùng rác vào thư mục đó.
- **Brain báo cấu trúc chưa chuẩn.** Vào Cài đặt, nhóm Giao diện và bộ não, mục Chuẩn hóa bộ não, bấm **Chuẩn hóa bộ não đang chọn** để Naota gom lại thư mục.
- **Ký ức không theo sang máy mới.** Xem bạn đã trỏ đúng thư mục brain có `memory/` chưa. Bộ nhớ nằm trong thư mục, không nằm trong tài khoản. Muốn hai máy tự khớp nhau thì bật đồng bộ GitHub, xem [Sao lưu brain lên GitHub](18-sao-luu-github.md).
- **Sao lưu GitHub xong mà không thấy nhật ký hội thoại và ảnh.** Đúng như thiết kế: `memory/conversations/`, `attachments/` và `inbox/` đều nằm ngoài git của brain. Bản sao lưu chỉ giữ tri thức đã chắt lọc.

## Đọc thêm

- [Tự học](22-tu-hoc.md): bật tắt tự học, chế độ ghi, Curator, hoàn tác một lần học.
- [Quản lý tệp tin](05-quan-ly-tep-tin.md): duyệt và sửa thẳng file trong brain, chi tiết vùng cache.
- [Sao lưu brain lên GitHub](18-sao-luu-github.md): đồng bộ hai chiều mọi brain giữa các máy.
- [Đồ thị tri thức](03-do-thi-tri-thuc.md): nhìn Sources và Wiki dưới dạng mạng lưới.
- [Skills](06-skills.md): kỹ năng nằm trong `skills/` của brain.
- [Agents & Workflows](07-agents-va-workflows.md): lớp vận hành trong `agents/` và `workflows/`.
- [Việc định kỳ & Nhắc hẹn](08-viec-dinh-ky.md): giao việc lặp để Naota tiêu hoá nguồn theo lịch.
- [Task & Dataview trong note](19-task-va-dataview.md): bộ sổ bullet journal trong brain.
- [Cấu hình .env](16-cau-hinh-env.md): các biến `BRAINS_DIR`, `NAOTA_STATE_DIR`, `NAOTA_MEMORY_INDEX_MAX`.
