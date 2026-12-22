# Agents và Workflows

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/07-agents-and-workflows.md)*

Đây là chỗ bạn tạo trợ lý AI chuyên một việc (Agent) và nối chúng thành dây chuyền tự chạy (Workflow). Ví dụ: một agent chuyên tìm hiểu, một agent chuyên viết bài, một agent chuyên soát lại, nối thành chuỗi "tìm hiểu > viết > soát" chạy một lần là ra kết quả.

## Agent và Workflow là gì

- **Agent** giống một "nhân viên AI" có vai trò cố định. Mỗi agent có: tên, mô tả vai trò, bản hướng dẫn làm việc chi tiết (system prompt), danh sách kỹ năng (skill) được dùng, một **model chạy**, và một **bộ nhớ riêng** dày dần theo thời gian.
  - Model chọn được từ **mọi nhà cung cấp bạn đã nối** ở trang Models: Claude (Claude Code), ChatGPT (Codex), Grok Build CLI, Antigravity CLI, OpenRouter, Anthropic API, OpenAI, Google Gemini, Groq. Ô chọn lấy thẳng danh sách nhà đã nối, nên nối thêm là có thêm lựa chọn. Nhà nào cũng đọc, ghi được file trong vault và dùng được MCP. Riêng Claude Code và Codex có thêm lệnh máy và tự mở web được. Nhà đã chọn trục trặc lúc chạy thì Naota tự chuyển sang bộ não khác, không để agent chết lặng. (Ollama chưa chạy được agent nên không có ở đây.) Model của agent được dùng THẬT khi workflow chạy.
  - Lưu ý an toàn: khi workflow chạy **nền tự động** (bộ chia việc Kanban, chế độ giới hạn công cụ file), agent dùng Claude Code để giữ giới hạn công cụ, kể cả khi bạn chọn nhà khác. Model bạn chọn được dùng khi bạn nhắn ở trang **Trợ lý**.
  - Riêng agent chọn **ChatGPT** thì bước nền giới hạn đó chạy đúng bằng ChatGPT (Codex). Nó chỉ gọi được đúng danh sách công cụ của bước qua Naota Hub, giữ mức quyền của việc. Lệnh máy, web, tác tử con và ứng dụng ngoài Hub đều tắt, ghi file đi qua Hub. Máy chưa có Codex, hay không dựng được môi trường giới hạn, thì bước đó chạy bằng Claude Code như trước.
  - Agent chọn **Ollama** (trên máy hoặc Ollama Cloud) cũng thế: bước nền giới hạn chạy đúng bằng Ollama, chỉ thấy các công cụ bước đó được cấp, không có lệnh máy. Ollama chưa cài hay không nối được thì bước đó báo lỗi rõ ràng, không lặng lẽ chuyển sang Claude Code.
- **Workflow** là một chuỗi nhiều bước, mỗi bước giao một agent làm một việc. Kết quả bước trước có thể đưa sang bước sau. Bạn có thể thêm một **bước kiểm chứng**: một agent khác đóng vai người soi lỗi, mặc định coi kết quả là sai và đòi chứng minh. Chưa đạt thì workflow tự sửa lại vài lần.
- Mọi agent và workflow được lưu thành **file .md trong vault** (bộ não đang chọn). Bạn xem được, tự sửa được, và Naota cũng tạo được bằng lời qua chat.

Xem thêm: chọn model cho agent ở [Models & engine](10-models-va-engine.md); tạo, bật tắt skill để gán cho agent ở [Skills](06-skills.md).

## Mở ở đâu

Trên thanh bên của dashboard (mặc định ở cổng 7777), mở **Đội ngũ > Trợ lý**. Trang có hai tab **Các cộng sự | Các quy trình**. Kỹ năng nằm cùng nhóm Đội ngũ, còn Plugin nằm trong mục Nâng cao.

- Cột trái: chọn tab, tìm theo tên hoặc lọc theo tag (với quy trình là lọc theo nhóm), rồi chọn cộng sự. Trợ lý vừa nói chuyện và quy trình vừa chạy được đưa lên đầu.
- Cột giữa: khung chat với cộng sự đang chọn.
- Cột phải: cài đặt và các hội thoại của trợ lý, hoặc tiến độ và lịch sử chạy của quy trình.

Trên màn hình hẹp, bấm nút mở danh sách hay mở cột chi tiết để kéo ngăn ra. Đổi brain thì danh sách và hội thoại đổi theo.

## Nói chuyện với một trợ lý

1. Chọn tab **Các cộng sự**, chọn một trợ lý ở cột trái.
2. Nhắn ở giữa trang. Trợ lý trả lời theo vai trò, hướng dẫn và bộ nhớ riêng đã cài.
3. Muốn đổi tên, vai trò, hướng dẫn, skills hay model thì sửa ở cột phải rồi bấm **Lưu chỗ đã sửa** (hoặc Ctrl+S). Thanh lưu luôn ở cuối form. Còn thay đổi chưa lưu thì ghi "Còn thay đổi chưa lưu" kèm chấm vàng, lưu xong ghi "Lưu rồi".
4. Bấm nút tạo hội thoại mới để mở một cuộc trò chuyện riêng với cùng trợ lý. Mỗi trợ lý có nhiều hội thoại. Muốn nói tiếp thì mở lại hội thoại gần đây ở cột phải.

Hội thoại với cộng sự tách riêng khỏi lịch sử chat chính của Naota. Quay lại một cộng sự là mở tiếp phiên gần nhất với cộng sự đó.

**Model của Naota Core**: mặc định Naota Core chạy theo model chính, đổi model chính là Core đổi theo. Chọn một model khác trên thanh model của bất kỳ chat Naota Core nào là ghim model đó cho **cả Naota Core**: mọi chat Core, cả các báo cáo mới về, dùng model đó tới khi bạn đổi. Muốn gỡ ghim thì chọn **Dùng model giống khung chat chính** trong danh sách.

### Naota Core quyết thông báo nào được báo

Naota Core quyết thông báo nào được báo ra (chấm đỏ trên chuông, đẩy lên điện thoại, gửi Telegram cho bạn).

- Mỗi thông báo thuộc một **nhóm** (Lời nhắc, Trợ lý gợi ý, Câu hỏi đang chờ bạn, Chatbot với khách, Nối dịch vụ và đăng nhập, Có trục trặc, Việc đã xong, Trợ lý tự báo, Nhóm cùng làm, Khoản chi, Bản mới, Trả lời trong chat, Loại khác) và có một **mức**: bình thường, đáng chú ý, hoặc khẩn.
- **Mặc định chỉ báo tin khẩn**: nhắc lịch, câu hỏi đang chờ bạn, khách cần người thật, bot chatbot đang lỗi, Naota không dùng được, trang bạn theo dõi có thay đổi. Riêng nhóm **Trợ lý gợi ý** mặc định báo từ mức đáng chú ý (xem mục Auto bên dưới). Tin khác vẫn nằm trong chuông, ở ngăn **Tin đã lọc (N)** cuối danh sách. Việc giao từ khung chat nào thì kết quả vẫn về đúng khung chat đó.
- Tab **Lọc tin** của chuông: mỗi nhóm chọn **Báo hết**, **Từ mức đáng chú ý**, **Chỉ việc gấp** hoặc **Không báo**. Ở đó cũng xem được loại tin nào có luật riêng, xem và **Lấy lại** các thay đổi gần đây.
- Thông báo nào cũng có hai nút **Cần báo** và **Không cần**. Muốn chấm bằng emoji thì bấm **Mở trong Naota Core**: thông báo thành một tin trong chat Naota Core, bạn thả emoji Cộng hưởng (👍 ❤️ 😂 😮 😢 😡) lên như mọi câu trả lời, có thể kèm "Lẽ ra phải lên tiếng" hay "Lẽ ra nên im (nói chen)". Naota Core tự chỉnh theo phản hồi: bấm Không cần thì loại tin đó bị lọc; bấm Cần báo lên một tin đã lọc thì loại đó luôn được báo; một nhóm bị chê nhiều thì hạ một nấc. Mỗi lần chỉnh, Naota Core nói một câu trong chat của nó.
- Cùng một loại tin báo tới lần thứ 3 trong 6 tiếng thì các lần sau trong 6 tiếng đó bị lọc với lý do "Đã lọc vì lặp đi lặp lại".
- Naota Core **không bao giờ tự giấu tin khẩn**. Chỉ bạn làm được, bằng chế độ Không báo hoặc nút Không cần.
- Nói trong chat Naota Core cũng được, ví dụ "tắt thông báo đăng nhập Zalo" hay "báo hết cho tôi". Naota Core dùng công cụ `naota_notify` và trả kèm một mã để hoàn tác.

### Auto: trợ lý tự gợi ý và nhắc việc

Bật **Chế độ Auto** trên thẻ trợ lý là giao **toàn quyền** cho trợ lý đó. Lúc bật, Naota hỏi lại một lần.

- **Tự nhìn quanh.** Trong chat riêng với bạn, mỗi lần tự thức dậy, trợ lý dùng mọi công cụ đã nối (email, lịch, bán hàng, quảng cáo, tra web...) đúng với vai của nó.
- **Tự làm việc thật** khi việc đó nằm trong vai và chắc chắn bạn muốn. Việc nào đã làm cũng được báo lại.
- **Tự hẹn giờ kiểm lại.** Thấy việc có ngày giờ (giải chạy, cuộc hẹn, hạn nộp) thì trợ lý tự đặt mốc, ví dụ sáng hôm trước hay tối hôm trước. Tới giờ nó kiểm lại nguồn rồi mới quyết có nhắn không. Mốc đang chờ hiện ở mục **Lát nữa tự xem lại**, trong phần Nhịp tự ghé xem của trợ lý. Mốc nào hết ý nghĩa thì trợ lý tự huỷ.
- **Có gì đáng mới nhắn.** Tin phải mới, đúng lúc, và làm theo được ngay. Dài nhất hai đoạn ngắn, một lời khuyên cụ thể, có link nguồn thật.
- **Tin chia hai loại.** Lời nhắc có giờ giấc thuộc nhóm **Lời nhắc** (luôn được báo). Gợi ý thuộc nhóm **Trợ lý gợi ý** (mặc định có báo, muốn hạ hay tắt thì vào tab Lọc tin của chuông).
- **Học từ phản hồi.** Thả ❤️ hay 👍 lên tin có ích thì trợ lý nhìn quanh dày hơn (tới mỗi giờ một lần). Bỏ qua hay chê thì thưa dần. Mỗi lần nhìn quanh tính vào số lượt tự phát trong ngày của trợ lý.

Auto chỉ chạy kiểu này trong **chat riêng**. Trong Team, quyền vẫn do **Toàn quyền** của Team quyết. Quản trị máy chủ đặt `NAOTA_PULSE_TOOLS=0` thì mọi trợ lý quay về kiểu tự thức chỉ có chữ như trước.

### Bảo trợ lý tự cải tiến

Bảo Naota hay một trợ lý "cải tiến chính em", "sửa lại skill viết email", "cải tiến cả hệ thống"... là nó làm luôn bằng công cụ `naota_improve`:

- **Sửa trong brain, có sao lưu.** Sửa được vai trò, hướng dẫn, skill, model của chính trợ lý (`agents/<slug>.md`), các trợ lý khác, skill, workflow, vòng lặp, bộ nhớ và `CLAUDE.md` của brain. Mỗi lần sửa có một mã, kèm vài dòng cho thấy đã đổi gì.
- **Hoàn tác bằng lời.** Nói "hoàn tác #12" là file về đúng bản trước. File vừa tạo thì bị xoá. Lần hoàn tác cũng có mã, nên hoàn tác ngược lại được.
- **Sửa cả mã nguồn Naota.** Cần thẻ GitHub đã nối, với token có quyền vào repo `vuongtex/naota`. Trợ lý tự gắn repo vào khung chat và sửa trên một nhánh riêng. Hết lượt, Naota tự kiểm trên máy, mở PR, theo dõi CI và merge khi xanh (xem [GitHub ngay trong khung chat](34-github-trong-chat.md)). Workflow Release đặt số phiên bản mới.
- **Tự cập nhật.** Khi đã có bản mới, bảo "cập nhật đi": Naota chờ lượt chat xong rồi chạy đúng các bước của nút Cập nhật, và tự quay về bản cũ nếu bản mới không lên.

Chỉ khi **bạn ra lệnh** mới sửa được: chat của bạn, hoặc việc Kanban và nhắc hẹn bạn đã giao. Lượt tự thức của Auto và bot nói với khách không tự sửa, chỉ đề xuất. Plugin vẫn đi đường riêng (`naota_plugin`, luôn tắt tới khi bạn bật).

### Số tin chưa đọc và tắt tiếng

Danh sách cộng sự chạy giống danh sách tin nhắn:

- Cộng sự vừa có tin mới (bạn nhắn, cộng sự trả lời, hay một việc nền báo kết quả vào hội thoại của cộng sự) **tự lên đầu** danh sách. Naota Core và các mục **Được ghim** vẫn đứng trước.
- Thẻ cộng sự hiện **số tin chưa đọc** ở góc dưới, cạnh giờ nhắn. Mở hội thoại của cộng sự đó là số này tự mất, ở mọi tab đang mở.
- Nút **⋮** trên mỗi thẻ có **Không báo nữa**, chọn **1 giờ tới**, **4 giờ tới**, **Tới 8:00 sáng** hoặc **Tới khi bạn bật lại**. Thẻ đang tắt có chuông gạch chéo và số chưa đọc màu xám. Tin vẫn vào hội thoại và chuông, chỉ không kêu và không đẩy thông báo. Bấm **Bật lại thông báo** để mở lại.

## Tạo mới, tìm kiếm và Naota Store

Chọn tab cần dùng rồi bấm nút tạo trợ lý hay quy trình ở cuối cột trái. **Naota Store** mở kho gói tương ứng để thêm cộng sự làm sẵn. Trợ lý được phân loại bằng **tag**, quy trình bằng **nhóm** (xem bên dưới).

Ô tìm lọc theo tên, slug, vai trò, mô tả và tên tag, gõ không dấu cũng được. Bộ lọc tag (ở tab Quy trình là bộ lọc nhóm) dùng chung với ô tìm. Mục chưa dùng nằm sau mục đã dùng và xếp theo tên.

## Tạo một Agent bằng form

1. Vào **Trợ lý > Các cộng sự**.
2. Bấm nút tạo trợ lý ở cuối cột trái. Khung soạn mở ra bên phải.
3. Điền các ô:
   - **Tên gọi** (bắt buộc): tên agent, hiện trên thẻ. Ví dụ "Chuyên viên email".
   - **Vai trò (nói ngắn gọn)**: một câu nói agent làm gì. Ví dụ "Viết email bán hàng, giọng thân mật".
   - **Tài liệu riêng của trợ lý**: nút mở khung gắn file trong brain và đường link cho riêng trợ lý này (xem mục bên dưới). Ví dụ bảng giá, brief thương hiệu, link tài liệu sản phẩm.
   - **System prompt (cách làm việc, nói kỹ)**: hướng dẫn dài về cách agent làm, nguyên tắc, đầu ra mong muốn. Ví dụ luật viết, từ nào cấm dùng, khuôn đầu ra.
   - **Skills**: các skill có trong vault, tick để cho agent dùng. Chọn skill hợp vai.
   - **Model**: ô chọn có 8 lựa chọn (xem ngay dưới). Sonnet khi cần cân bằng, Opus khi cần suy luận sâu, Haiku khi cần nhanh và rẻ.
4. Bấm **Tạo trợ lý** (agent đã có thì nút ghi **Lưu chỗ đã sửa**). Quên nhập Tên gọi thì Naota nhắc "Cần có tên".
5. Thẻ agent mới hiện trong danh sách với biểu tượng 🤖, tên model và các nhãn skill đã gán. Chưa gán skill nào thì thẻ ghi "chưa có skill nào".

Về ô Skills: danh sách lấy từ thư mục skill của vault. Vault chưa có skill nào thì khung báo "Thư mục skills/ của bộ não còn trống. Không sao, cứ tạo agent trước, có skill rồi gán thêm." Bạn cứ tạo agent rồi quay lại gán sau. Cách tạo skill xem ở [Skills](06-skills.md).

### Ảnh đại diện

Đầu khung soạn là ảnh đại diện. Mặc định là một hình Naota. Đổi hình dáng, màu và mắt ở **Thay ảnh đại diện**. Muốn dùng ảnh riêng:

1. Bấm **Đưa ảnh lên**, chọn một ảnh PNG, JPG, WEBP hoặc GIF.
2. Hiện ra khung **Căn ảnh đại diện cho vừa khung**. Kéo ảnh để dời chỗ. Muốn to nhỏ thì dùng thanh trượt, nút **-** và **+**, con lăn chuột, hay chụm hai ngón trên điện thoại. Phần trong vòng tròn sẽ là ảnh đại diện.
3. Bấm **Lấy ảnh này** (hoặc **Thôi** để giữ ảnh cũ), sau đó bấm **Lưu chỗ đã sửa**.

**Xem ảnh gốc:** bấm vào ảnh đại diện để mở cả tấm, không bị cắt, phóng to và tải về được như ảnh trong khung chat. Naota giữ bản lớn tối đa 2048px ở cạnh dài và bỏ thông tin vị trí chụp.

Ảnh tải lên từ trước khi có tính năng này chỉ còn bản nhỏ 256px, nên mở ra sẽ nhỏ, kèm một dòng nhắc. Tải lại ảnh đó một lần là xem được ảnh gốc.

Ảnh của Team (trong phần cài đặt nhóm) cũng làm y vậy: chọn khung lúc tải lên, bấm vào ảnh để xem ảnh gốc. Ảnh riêng của linh vật cũng qua khung chọn khi tải lên.

### Các lựa chọn trong ô Model

- **Mặc định (theo CLI)**: không thuộc nhóm nào. Xem giải thích ngay dưới.
- **Sonnet**, **Opus**, **Haiku**, **Fable**: nhóm Claude (Claude Code), chạy bằng Claude Code.
- **GPT-5.5**, **GPT-5.4**, **GPT-5.3 Codex**: nhóm ChatGPT (Codex - cần đăng nhập ChatGPT), chạy bằng Codex CLI.

Dưới ô Model có ghi chú: "Agent chạy qua CLI của nhà cung cấp: chọn Claude → Claude Code; chọn ChatGPT → Codex (cần đã đăng nhập ChatGPT ở máy/VPS). Cả hai đều đọc/ghi file vault + dùng MCP."

**"Mặc định (theo CLI)" thật ra làm gì:** để trống thì Naota lấy **model phụ** bạn đặt ở trang **Models** trước (chỉ khi model phụ là model Claude). Không có model phụ Claude thì mới dùng model mặc định của CLI. Muốn agent luôn chạy đúng một model bất kể cài đặt chung, hãy chọn thẳng model cho nó, đừng để trống.

### Tủ tài liệu và link của trợ lý

Mỗi trợ lý có một tủ tài liệu riêng: mở tab **Thiết lập** ở cột phải, bấm **Xem tài liệu**. Khung này chính là khung bạn đã dùng cho project và cho một cuộc trò chuyện, chỉ khác phạm vi.

- **Tab File**: tìm một file có trong brain để gắn vào, hoặc tải file từ máy lên (file tải lên nằm ở thư mục `sources` của brain). Kéo thả file vào khung cũng được.
- **Tab Link**: dán một địa chỉ `http://` hay `https://` kèm tên dễ nhớ.
- **Nút ghim** trên mỗi file: ghim là Naota **nạp sẵn nội dung file** vào đầu mỗi lượt trợ lý làm việc (tối đa 2000 ký tự mỗi file, 6000 ký tự tổng), thay vì chỉ cho biết tên file rồi để nó tự mở khi cần. Ghim bảng giá vào là trợ lý trả lời được ngay, không phải đi đọc.
- **Nút X** gỡ file khỏi trợ lý nhưng **không** xoá file trong brain. Muốn xoá hẳn thì dùng nút thùng rác bên cạnh.

Danh sách này là của **trợ lý**, nên mọi cuộc trò chuyện với nó và mọi bước quy trình gọi tới nó đều thấy. Muốn gắn tài liệu cho riêng một cuộc trò chuyện thì dùng nút **File & link** ở thanh trên khung chat. Danh sách được lưu ngay trong file `.md` của trợ lý (khoá `assets` trong frontmatter), nên xuất trợ lý hay chép brain sang máy khác thì danh sách đi theo.

Trợ lý mới chưa Lưu lần nào thì nút này còn mờ: phải có trợ lý trước mới gắn tài liệu được.

### Gắn tag cho trợ lý

Mỗi trợ lý gắn được **nhiều tag** (ví dụ Marketing, Viết nội dung, Kỹ thuật). Nhóm cũ của trợ lý tự thành một tag. Tag chỉ để phân loại và tìm trợ lý:

- **Gắn, bỏ tag:** nút **...** trên từng trợ lý, mục **Tag**. Bấm một tag để gắn hay bỏ đúng tag đó. Ô **Thêm tag…** tạo và gắn tag mới. Các tag khác giữ nguyên.
- **Lọc:** thanh trên danh sách chọn **Mọi cộng sự**, **Không có tag** hay một tag. Trợ lý có nhiều tag hiện ở mọi tag của nó, nhưng chỉ một lần trong danh sách.
- **Đổi tên, xoá tag:** nút **...** cạnh tên tag trên thanh lọc. Đổi tên áp cho mọi trợ lý mang tag đó. Đổi sang tên đã có thì hai tag gộp làm một. Xoá tag chỉ gỡ nhãn, không xoá trợ lý, cuộc trò chuyện hay mục tiêu.
- Tag không nằm trong form cài đặt: bấm Lưu ở form không đổi tag.

Tag **khác** nhóm chat. Gắn tag không đưa trợ lý vào cuộc trò chuyện nhóm nào, không chọn người review, không cấp quyền, không bật Cộng hưởng. Quy trình vẫn xếp theo **nhóm** như trước.

### Bộ nhớ riêng và nhật ký chạy

Ngoài file `.md`, mỗi agent còn hai thứ nằm trong thư mục `memory/agents/<slug>/` của brain:

- **`MEMORY.md`: bộ nhớ riêng.** Lần chạy nào Naota cũng đọc file này và chèn thẳng vào system prompt của agent, dưới tiêu đề `# Bộ nhớ của bạn:`. Đây là chỗ giữ những gì agent cần nhớ lâu: quy ước riêng, danh sách khách, những lỗi đã bị nhắc.
  - File có **hai người ghi**: bạn viết tay, và chính agent **tự bồi đắp lúc chạy**. Cuối một việc, nếu rút ra được bài học dùng lại được, agent đề xuất và Naota ghi giùm vào mục `## Bài học (tự học)` của file.
  - Naota cầm bút chứ không phải model, nên có rào cứng: tự loại bài học trùng, chỉ giữ 15 dòng mới nhất để bộ nhớ đặc dần chứ không dài dần, và phần bạn viết tay ngoài mục đó không bao giờ bị đụng. Tức là agent khôn dần qua mỗi lần dùng, không có việc nền nào quét hàng loạt.
  - Luật bạn **dặn thẳng** agent trong chat (ví dụ "nhắn Zalo thì không dùng markdown") vào một mục riêng `## Luật chủ dặn`. Mục này không giới hạn số dòng và không bao giờ bị đẩy ra như bài học.
  - Tự học không còn viết lại cả thân agent. Nó chỉ được thêm luật vào mục `## Bổ sung (tự học)` ở cuối thân, và lần ghi nào cũng phải giữ nguyên từng dòng bạn đã viết. Thiếu một dòng là Naota không ghi.
- **`runs/`: nhật ký chạy.** Mỗi bước workflow chạy xong (kể cả bước kiểm chứng), Naota thêm một mục vào `runs/<YYYY-MM-DD>.md`, gồm giờ chạy, việc đã giao và kết quả (cắt gọn). Đây là chỗ xem lại "hôm qua agent này làm gì" mà không cần mở bảng theo dõi. Nhật ký thô này không vào git của brain.

Cả hai đều là file chữ thường: mở, đọc, sửa tay được qua [Quản lý tệp tin](05-quan-ly-tep-tin.md). Muốn dạy agent nhớ điều gì thì viết thẳng vào `memory/agents/<slug>/MEMORY.md`, lần chạy sau nó đã biết.

Phân biệt: bộ nhớ này là của **riêng một agent**. Bộ nhớ chung của Naota về bạn và doanh nghiệp nằm ở `memory/MEMORY.md` và `memory/facts/`, xem [Second Brain: bộ nhớ, Wiki, INGEST](13-second-brain-bo-nho-wiki.md).

### Sửa, xuất, xoá agent

- **Chỉnh**: chọn trợ lý, đổi ở cột phải, bấm **Lưu chỗ đã sửa**.
- **⤓ Tải về**: đóng gói agent (kèm skill của nó) thành file `.zip` để chia sẻ. Xem mục "Chia sẻ" ở cuối bài.
- **Bỏ đi**: bấm **Bỏ đi**, đồng ý ở hộp "Xoá trợ lý ...?". Lưu ý: workflow nào đang dùng agent này thì bước đó sẽ trỏ tới một agent không còn nữa, nên xoá xong hãy xem lại các workflow liên quan. Xoá agent **không** xoá thư mục `memory/agents/<slug>/`, nên bộ nhớ và nhật ký cũ vẫn còn trên đĩa.

## Tạo một Workflow bằng form

Phải có ít nhất một trợ lý ở tab **Các cộng sự** trước khi tạo quy trình.

1. Vào **Trợ lý > Các quy trình**.
2. Ở cuối cột trái, bấm **Thêm quy trình**.
3. Điền các ô:
   - **Tên gọi** (bắt buộc): tên workflow.
   - **Giới thiệu**: một dòng nói workflow làm gì. Không bắt buộc nhưng nên có, vì dòng này hiện trên thẻ workflow.
   - **Theo nhóm**: tên nhóm để xếp workflow vào cột nhóm bên trái. Gõ tên mới hoặc chọn nhóm đang có. Để trống thì vào nhóm "Chung".
4. Tới phần **Chuỗi bước (giao từng bước cho 1 agent · chèn {{input}} hay {{prev}} vào câu)**. Mỗi bước là một khối có:
   - Ô **Nhiệm vụ** (task): bước này phải làm gì. Trong ô này dùng được hai biến:
     - `{{input}}` là nội dung tin nhắn bạn gửi để chạy quy trình;
     - `{{prev}}` là kết quả của bước ngay trước.
   - Phần **Soát lại** (không bắt buộc): chọn một agent làm người soi lỗi cho bước này, và số lần cho sửa lại. Không cần thì để mặc định "- bỏ qua kiểm chứng -". Số lần sửa mặc định là 1, đặt được từ 0 tới 5.
5. Bấm **+ Thêm bước** để thêm bước.
6. Bấm **Lưu lại**. Quên nhập Tên gọi thì Naota nhắc "Cần có tên". Workflow mới được lưu ở trạng thái sẵn sàng (active).

### Hàng đầu của mỗi bước

Mỗi bước có một hàng tiêu đề, đọc từ trái qua phải:

- **Số thứ tự**: 1, 2, 3... đúng thứ tự chạy.
- **Dòng tóm tắt**: "tên agent · nhiệm vụ", rút gọn trên một dòng.
- **Ô chọn agent**: đổi agent lo bước này.
- **↑**: đưa bước lên một nấc (mờ ở bước đầu).
- **↓**: đưa bước xuống một nấc (mờ ở bước cuối).
- **✕**: xoá bước, nằm ở CUỐI hàng tiêu đề.

**Gập và mở bước:** bấm vào hàng tiêu đề (chỗ trống, không phải nút hay ô chọn) để gập hay mở thân bước. Khi mở một workflow có sẵn để **sửa**, mọi bước gập hết để bạn thấy toàn bộ dây chuyền trước. Bấm bước nào thì bước đó mở ra để sửa. Workflow **mới tạo** chỉ có một bước nên mở sẵn.

Chữ đang gõ dở không mất khi bạn gập, mở, đổi thứ tự hay xoá bước khác. Naota lưu tạm nội dung mọi bước trước mỗi lần vẽ lại.

### Ví dụ: workflow hai bước

- Bước 1: agent **Researcher**, nhiệm vụ: `Nghiên cứu kỹ chủ đề: {{input}}. Tìm nguồn, tổng hợp insight chính.`
- Bước 2: agent **Writer**, nhiệm vụ: `Viết một bài hoàn chỉnh về '{{input}}' dựa trên nghiên cứu sau:` rồi xuống dòng và thêm `{{prev}}`. Ở phần Soát lại chọn agent **Kiểm chứng viên**, số lần sửa 2.

### Sửa, xuất, xoá quy trình

Chọn quy trình ở cột trái. Cột phải có nút **Chỉnh các bước**, **⤓ Tải về** và **Bỏ đi**, cùng danh sách các bước. Nút Chỉnh các bước mở trình sửa quy trình. Lưu xong thì danh sách và phần chi tiết được cập nhật.

## Cho quy trình chạy

1. Vào **Trợ lý > Các quy trình**, chọn quy trình cần chạy ở cột trái.
2. Gửi yêu cầu vào khung chat. Mỗi tin nhắn là một lần chạy, nội dung tin là đầu vào `{{input}}`.
3. Xem tiến độ từng bước ở cột phải. Quy trình có kiểm chứng thì bước đó có thể chạy lại theo phản hồi của người kiểm và số lần thử đã đặt.
4. Cần duyệt thì đọc yêu cầu và bấm nút duyệt ở cột phải để chạy tiếp. Lỗi và trạng thái chờ cũng được báo trong chat.
5. Xong thì kết quả về khung chat. Tin sau trong cùng hội thoại nhớ kết quả lần trước, nên bạn góp ý rồi chạy lại được, ví dụ "Giữ ý chính, viết ngắn hơn".

**Lịch sử chạy** ở cột phải liệt kê các lần chạy gần nhất. Bấm một lần chạy để xem chi tiết và mở lại hội thoại nếu lần đó có phiên chat. Quy trình vừa chạy tự lên đầu danh sách. Bạn cũng hỏi được Naota ở khung chat chính: "Quy trình chạy gần nhất ra sao?" để tra lịch sử đã lưu, gồm cả lần chạy từ trang Trợ lý lẫn từ Kanban.

Mỗi bước vẫn ghi nhật ký của trợ lý ở `memory/agents/<slug>/runs/`. Lỡ mất kết nối thì xem lịch sử chạy trước khi gửi lại, để khỏi chạy trùng.

## Tạo agent và workflow bằng lời qua chat

Không bắt buộc dùng form. Trong khung trò chuyện với Naota (xem [Trò chuyện & giọng nói](02-tro-chuyen-va-giong-noi.md)), bạn ra lệnh bằng lời, ví dụ:

- "Tạo agent chuyên viết email bán hàng." · "Tạo workflow nghiên cứu rồi viết bài." · "Thêm bước biên tập vào workflow X."

Naota tự ghi file .md vào vault, tự đặt slug không dấu, tự gắn tag cho agent hay xếp nhóm cho workflow (đọc tag và nhóm đang có trong brain rồi chọn cái sát nhất), tự gán skill hợp lý từ skill có sẵn. Workflow nhắc tới một agent chưa có thì Naota tạo agent đó trước. Xong thì Naota báo ngắn đã tạo hay sửa file nào. Quay lại trang Trợ lý là thấy, không phải làm gì thêm.

Cách này tiện khi bạn nói được ý mình bằng lời mà ngại điền form, hoặc muốn sửa nhiều bước một lúc.

## File của agent và workflow nằm đâu

Với brain theo cấu trúc mới, mỗi agent là một file `agents/<slug>.md`, mỗi workflow là một file `workflows/<slug>.md`. `slug` là tên viết thường, nối bằng gạch ngang, không dấu (ví dụ "viết email" thành `viet-email`).

**Brain cũ chưa chuyển cấu trúc** thì hai thư mục đó nằm ở `Naota/agents/` và `Naota/workflows/`. Naota tự dò: có thư mục mới thì dùng thư mục mới, không thì dùng đường cũ. Nên nếu mở trang Tệp tin mà không thấy `agents/` ở gốc brain, hãy tìm trong `Naota/`.

Vì là file chữ, bạn mở được qua [Quản lý tệp tin](05-quan-ly-tep-tin.md) để xem hay tự sửa. Cấu trúc file:

- **Agent**: phần đầu (frontmatter) có tên, vai trò, tag (`tags`, một danh sách), danh sách skill, model, và tài liệu đã gắn (`assets` gồm `files` và `links`). Phần thân là system prompt chi tiết. Bộ nhớ riêng và nhật ký chạy nằm ngoài file này, ở `memory/agents/<slug>/`.
- **Workflow**: phần đầu có tên, trạng thái (active hoặc off), nhóm (`group`), mô tả và danh sách bước (mỗi bước có agent, task, và tuỳ chọn agent kiểm chứng cùng số lần sửa).
  - Viết tay thì để `status: 'off'` CÓ dấu nháy, vì `off` không nháy bị YAML đọc thành giá trị đúng/sai. Naota hiểu cả hai cách, nhưng cứ giữ nháy cho chắc. Quy trình tắt không chạy nền từ Kanban hay nhắc hẹn. Bấm Chạy ở trang Trợ lý thì vẫn chạy, để bạn thử trước khi bật.
  - Một bước có thể khai `tools: [naota_generate_image, naota_describe_image]` để được dùng đúng các tool đó khi quy trình chạy nền ở mức Toàn quyền (bình thường lúc đó agent chỉ có công cụ file). Nhận tên tool plugin và `WebFetch`, `WebSearch`. Bash không bao giờ được cấp kiểu này. Mức quyền riêng của mỗi tool vẫn được kiểm khi gọi, nên một bước không tự nâng mức được.

Tự sửa trong file cũng được. Với agent, ghi `tags: [Marketing, Viết nội dung]`. Có trường `tags` (kể cả `tags: []`) thì Naota chỉ đọc nó. File agent cũ chỉ có `group: Marketing` vẫn được đọc thành một tag Marketing. Lần lưu đầu, Naota ghi thêm `tags` và giữ `group` bằng tag đầu tiên, để bản Naota cũ hơn vẫn đọc được. Workflow và skill dùng `group`. Thiếu trường này thì vào nhóm "Chung".

Sửa file rồi lưu thì trang Trợ lý nhận nội dung mới ở lần tải lại.

## Mẹo dùng

- **Khâu quan trọng thì luôn tách một bước kiểm chứng.** Agent kiểm chứng nên khác agent làm, vì nó bị buộc phải coi kết quả là sai. Cách này giảm chuyện AI viết ẩu hay bịa.
- **Agent kiểm chứng phải trả JSON** `{"pass": true|false, "reason": "...", "fixes": "..."}`. Kiểm chứng theo kiểu lỗi là dừng: agent kiểm chứng lỗi, trả lời không đọc được, hay hết số lần sửa mà vẫn trượt đều tính là CHƯA ĐẠT, và quy trình dừng ở bước đó chứ không chạy tiếp như trước.
- **Mỗi bước làm đúng một việc.** Đừng nhồi "nghiên cứu và viết và đăng" vào một bước. Chia nhỏ thì dễ kiểm soát và dễ sửa từng khâu.
- **Dùng `{{prev}}` để nối mạch.** Bước sau muốn dùng kết quả bước trước thì phải có `{{prev}}` trong nhiệm vụ. Không có thì agent không thấy đầu ra bước trước.
- **Đổi thứ tự bằng ↑/↓, đừng xoá rồi làm lại.** Xếp nhầm thì chỉ cần đẩy bước lên xuống, nội dung đi theo nguyên vẹn.
- **Số lần sửa vừa phải.** 1 tới 2 lần thường đủ. Đặt cao quá thì workflow chạy lâu và tốn khi kết quả khó đạt.
- **Chọn model theo việc.** Bước nặng suy luận (phân tích, kiểm chứng) dùng Opus. Bước đơn giản, số lượng nhiều dùng Haiku cho nhanh và rẻ. Xem thêm ở [Models & engine](10-models-va-engine.md).
- **Gán skill đúng chỗ.** Agent chỉ mạnh khi có skill hợp. Ví dụ agent viết sales page nên gán skill viết sales page. Quản lý skill ở [Skills](06-skills.md).
- **Thứ lặp đi lặp lại thì để vào bộ nhớ riêng.** Lời dặn nào phải nhắc mỗi lần chạy thì viết thẳng vào `memory/agents/<slug>/MEMORY.md`, khỏi nhồi hết vào system prompt.

## Chia sẻ: Xuất và Nhập (agent, skill, workflow)

Bạn đóng gói được một agent, skill hay workflow thành **một file `.zip`** để gửi cho người khác, và nhận file của người khác vào brain mình.

- **Xuất:** mỗi thẻ agent, skill, workflow có nút **⤓ Tải về**. Bấm là tải về một gói `.zip`. Gói **tự kèm những thứ nó cần** để bên nhận chạy được ngay: xuất workflow thì kèm các agent workflow dùng và skill của các agent đó; xuất agent thì kèm skill của agent. Skill hệ thống (nhãn **Có sẵn**) không được đóng gói, vì brain nào cũng đã có.
- **An toàn:** lúc nhập, Naota chặn đường dẫn lạ trong gói (không cho ghi ra ngoài các thư mục agent, skill, workflow) và giới hạn dung lượng để tránh file độc. Dù vậy chỉ nên nhập gói từ nguồn bạn tin, vì nội dung skill là hướng dẫn cho AI làm theo.

Lưu ý: gói xuất chỉ có file định nghĩa. **Bộ nhớ riêng và nhật ký chạy của agent không đi theo gói**: bên nhận có vai trò và kỹ năng, không có ký ức.

## Chia sẻ nguyên một Team

Ở trang Nhóm, menu **⋯** của một team có **Chia sẻ team (tải file về)**. Nút này tải về một file `.team.naota.zip`, gồm các cộng sự của team, kỹ năng của họ, trưởng nhóm, và các tin đã ghim (thành hướng dẫn chung). File **không** có lịch sử chat, khoá, mật khẩu, model hay công tắc Auto. Chữ trông giống khoá API, mã bot hay dòng `password: ...` được thay bằng `[REDACTED]` trước khi ghi.

Người nhận bấm **Đưa team vào** ở đầu danh sách team, chọn file, xem trước có những cộng sự nào và bao nhiêu kỹ năng, rồi đồng ý. Cộng sự trùng tên với cái đã có trong brain thì giữ bản của người nhận. Model và Auto người nhận tự chọn sau. File này vẫn mở được bằng nút Nhập ở trang Cộng sự của bản Naota cũ (khi đó chỉ nhập cộng sự, không dựng team).

Mỗi lượt chat tạo, sửa hay gỡ lịch, việc lặp, cộng sự, quy trình hay kỹ năng còn để lại một dòng nhỏ dưới câu trả lời ("Vừa tạo lịch nhắc ..."). Thứ vừa tạo có nút **Trả lại như cũ**: huỷ lịch, xoá việc lặp, cộng sự, quy trình hay kỹ năng vừa tạo.

## Team chờ bạn duyệt

Trong việc giao cho Team, khi một cộng sự cần bạn quyết (chọn phương án, chi tiền, gửi tin hay đăng bài ra ngoài) thì bước đó **dừng thật**. Việc chuyển sang **Chờ bạn duyệt**, nhường chỗ cho việc khác của nhóm, và khung chat hiện một thẻ **Cần bạn duyệt**. Thẻ ghi rõ sẽ làm gì, phạm vi, ảnh hưởng, bằng chứng, và đúng những lời gọi sẽ chạy. Trước đây câu "@Chủ nhóm anh duyệt nhé?" vẫn bị coi là kết quả, và việc tự chốt xong.

- **Đồng ý**: cộng sự làm tiếp ở một bước mới, và chỉ đúng các lời gọi đã duyệt được chạy, mỗi lời gọi một lần. Máy khởi động lại hay chạy lại bước cũ cũng không làm lại hành động đã chạy.
- **Chỉnh**: viết điều muốn đổi, cộng sự đưa ra phương án khác, thành một thẻ mới.
- **Không đồng ý**: ghi lý do, việc dừng ở đó. Bạn sửa yêu cầu để giao hướng khác, hoặc huỷ việc.
- **Thu hồi duyệt**: rút lại một lần duyệt chưa được dùng.

Sửa yêu cầu của việc hay huỷ việc làm thẻ cũ hết hiệu lực. Chữ trong chat (của bạn hay của cộng sự) không bao giờ thay được nút Đồng ý. Mỗi lần bấm có mã riêng, nên mạng chập chờn mà bấm lại cũng không làm hai lần, còn mở hai tab thì tab sau được báo là đã quyết.

**Nhóm được làm gì** (ở tab Nhóm, mục **Việc nhóm làm ra bên ngoài**):

- **Cần bạn duyệt (nên dùng)** (mặc định, kể cả nhóm cũ): cộng sự tự đọc, tìm, ghi file trong bộ não và thư mục của nhóm, chạy lệnh chỉ đọc. Gửi, đăng, thanh toán, đặt hàng, xoá dữ liệu hay lệnh máy khác bị chặn TRƯỚC khi chạy và thành thẻ xin duyệt.
- **Nhóm cứ làm, không cần hỏi**: quyền như khi bạn chat riêng với từng cộng sự (cách Team chạy trước đây).

Ở chế độ Cần bạn duyệt, Claude Code, Codex (có sandbox riêng) và các bộ não dùng API key chặn được hành động trước khi chạy. Ảnh Docker tắt sandbox của Codex (`NAOTA_CODEX_SANDBOX=off`), nên ở đó thành viên chạy bằng ChatGPT bị từ chối. Cách bật lại có ở [Cấu hình env](16-cau-hinh-env.md). Grok Build chỉ làm phần trong phạm vi (hành động đã duyệt không chạy được trên Grok). Antigravity không chặn được công cụ của chính nó, nên bước đó bị từ chối kèm lời giải thích: đổi trợ lý sang bộ não khác, hoặc bật "Nhóm cứ làm, không cần hỏi".

## Mục tiêu phòng ban của Team

Tab Nhóm có mục **Phòng ban cần đạt gì**. Nhóm cũ không có mục tiêu, nên không có gì tự chạy cho tới khi bạn đặt và bấm **Cho chạy**.

- **Mục tiêu**: nhóm tồn tại để làm gì. **Đo bằng gì**: mỗi dòng ghi một tiêu chí.
- **Nguồn được xem**, mỗi dòng một nguồn:
  - `folder:bao-cao`: một thư mục trong bộ não;
  - `kanban`: các việc Kanban lỗi của bộ não;
  - `mcp:<mã kết nối>`: kết nối đó có đang lỗi không;
  - `test:<lệnh kiểm tra>`: lệnh chạy ở mức Ghi nháp của trang Coding, nên chạy được mã như `pytest` hay `npm test`. Chỉ bạn đặt được. Mã thoát khác 0, hay chạy quá 2 phút, là lỗi.
- Các ô khác: **Phạm vi được phép làm**, **Xem lại sau mỗi (phút)**, **Mỗi ngày xem xét mấy lần**, **Mỗi ngày tự mở tối đa mấy việc**, **Thôi mở việc mới khi đang có (việc)**.
- Với mỗi loại cơ hội (tài liệu thay đổi, việc Kanban lỗi, lệnh kiểm tra báo lỗi, kết nối lỗi), chọn: **Chỉ ghi lại**, **Gợi ý cho tôi**, **Tạo việc, đợi tôi duyệt** hoặc **Tự tạo việc luôn**.

Naota đọc các nguồn bằng mã, không gọi model. Nguồn nào đọc không được thì hiện **không có nguồn** kèm lý do, không bịa ra vấn đề. Một thay đổi thành **cơ hội** khi có nguồn, phiên bản dữ liệu, lý do gắn với mục tiêu và lợi ích. Cùng một dữ liệu không mở lại lần hai. Cơ hội bạn **Bỏ qua lần này** chỉ quay lại khi dữ liệu đổi. Mỗi nguồn có thời gian nghỉ, đề xuất để quá 48 giờ thì hết hạn. Hết số việc trong ngày, hay chạm giới hạn việc đang mở, thì chỉ đề xuất.

Việc do mục tiêu mở có ghi dấu mục tiêu, bản, lần quan sát và cơ hội ngay trong yêu cầu, và mọi hành động ra ngoài của nó vẫn qua cổng duyệt. **Tạm nghỉ** thì ngừng quan sát. **Rút lại** thì huỷ các việc mục tiêu đã mở mà chưa chạy, và đóng các đề xuất đang mở. Mỗi lần sửa là một bản mới, có lịch sử.

## Nghiệm thu sản phẩm của Team

Ở tab Công việc, mỗi việc đang chờ hoặc đang làm có nút **Kiểm kết quả**. Bấm vào để đặt tiêu chí, một dòng là một tiêu chí:

- `file: bao-cao/tuan.md`: file này phải tồn tại.
- `contains: bai-viet/a.md | 300 | giá, liên hệ`: file dài từ 300 ký tự và chứa đủ các cụm chữ đã kê.
- `json: data.json | doanh_thu, don`: JSON hợp lệ và có đủ các khoá.
- `cmd: pytest -q`: lệnh kiểm tra trả về mã 0 mới đạt (chạy ở mức Ghi nháp của trang Coding).
- `confirm: bao-cao/tuan.md`: chờ bạn tự xác nhận.

Khi cộng sự nộp kết quả, Naota kiểm chính sản phẩm (file) theo từng tiêu chí và cho ra **đạt**, **chưa đạt** hoặc **chưa rõ**, kèm bằng chứng (đường dẫn, mã băm sha256, dung lượng, giờ sửa). Ý kiến của model không bao giờ là kết luận.

- Đạt hết: việc mới được chốt **xong**.
- Có tiêu chí chưa đạt: cộng sự đó nhận một bước sửa, ghi rõ chỗ chưa đạt. Quá số vòng sửa (mặc định 2) thì việc dừng ở **Chưa đạt tiêu chí**. Bạn sửa yêu cầu để thử lại.
- Có tiêu chí chưa rõ, hay cần bạn xác nhận: chat hiện thẻ **Nghiệm thu kết quả** với hai nút **Đã đạt, đóng việc** hoặc **Chưa đạt, trả về sửa** (kèm ghi chú). File đã đổi sau lần kiểm thì không chốt được, phải kiểm lại.

Sửa yêu cầu của việc làm bằng chứng cũ hết hiệu lực. Đã nghiệm thu mà sửa file sản phẩm thì thẻ ghi "Sau lần kiểm, sản phẩm đã thay đổi.". Điểm học của cộng sự chỉ được cộng khi nghiệm thu đạt hay bạn xác nhận, mỗi việc một lần.

## Giao việc cho Team ngay từ chat

Không cần mở trang Nhóm để giao việc. Cứ nói với Naota ở khung chat web, Telegram hay Zalo, ví dụ "giao cho Phòng nội dung viết 3 bài về nước mắm". Naota chọn đúng Team của brain đang mở và giao **một việc** vào Team đó. Việc chạy y như bạn tự giao ở trang Nhóm: trưởng nhóm điều phối, có hàng đợi, nghiệm thu và lịch sử của Team.

- **Kết quả tự về đúng khung chat đã giao việc**, lúc việc xong, bị huỷ, bị chặn hay đang chờ bạn quyết. Trạng thái nào cũng chỉ báo một lần, và hòm thư luôn có một bản.
- **XONG khác ĐẠT**: tin báo nói rõ việc đã qua nghiệm thu chưa. Team không bật nghiệm thu thì Naota nói thẳng là chưa ai xác nhận đạt.
- **Cổng duyệt vẫn là của bạn**: việc cần bạn duyệt hay xác nhận nghiệm thu vẫn dừng ở thẻ việc trên trang Nhóm. Naota chỉ báo, không bấm duyệt thay.
- **Không giao trùng**: Naota lỡ gọi lại cùng yêu cầu thì vẫn chỉ có một việc. Trong khung chat nhóm, tin giao việc có nhãn "qua Naota Core".
- Hỏi "việc đó tới đâu rồi" thì Naota đọc lại trạng thái, kết quả và nghiệm thu của việc.

Chỉ chủ (hoặc việc nền chủ đã lên lịch) mới giao được. Bot chăm khách, Team của brain khác, hay một bước việc của chính Team đều bị từ chối trước khi có việc nào được tạo.

## Tra nhanh và gặp trục trặc

- **Tạo mới:** chọn tab rồi bấm nút tạo ở cuối cột trái, hoặc mở **Naota Store**.
- **＋ Mở hội thoại mới:** mở phiên riêng với cộng sự đang chọn.
- **Chỉnh, Tải về, Bỏ đi:** ở cột phải của cộng sự.
- **Danh sách trống:** xem brain đang chọn, ô tìm và bộ lọc tag (hay nhóm), rồi tạo cộng sự nếu chưa có.
- **Không thấy cài đặt hay lịch sử:** bấm nút ở đầu khung chat để mở cột chi tiết, nhất là khi màn hình hẹp.
- **Quy trình thiếu trợ lý:** tạo trợ lý đó trước, rồi sửa bước để chọn đúng trợ lý.
- **Mất kết nối hay chạy lỗi:** đọc thông báo trong chat và lịch sử chạy trước khi gửi lại.
- **Trang tải mãi:** xem server có chạy ở cổng 7777 không, rồi xem [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md).

## Đọc thêm

- [Skills](06-skills.md): tạo, bật tắt và gán kỹ năng cho agent.
- [Plugins](20-plugins.md): mục trong phần Nâng cao, dành cho tool chạy code thật.
- [Models & engine](10-models-va-engine.md): chọn model chính, model phụ và nhà cung cấp.
- [Việc / Kanban](21-viec-kanban.md): nơi workflow chạy nền tự động theo việc.
- [Second Brain: bộ nhớ, Wiki, INGEST](13-second-brain-bo-nho-wiki.md): phân biệt bộ nhớ riêng của agent với bộ nhớ chung của Naota.
- [Quản lý tệp tin](05-quan-ly-tep-tin.md): mở và tự sửa file agent, workflow, bộ nhớ.
