# Skills

*Bạn đang đọc bản tiếng Việt. Bản tiếng Anh: [English](en/06-skills.md)*

Skill là một "kỹ năng đóng gói" cho Naota: bản hướng dẫn viết sẵn để AI làm đúng một loại việc theo chuẩn của bạn, ví dụ viết email bán hàng, dựng trang bán hàng, nghiên cứu sâu một chủ đề. Câu bạn nói khớp với mô tả của skill nào thì Naota tự lấy hướng dẫn đó ra dùng. Bạn không phải dán lại quy trình mỗi lần.

Trang này chỉ cách quản lý skill trên dashboard: xem theo nhóm, tìm, bật tắt, thêm, sửa, xoá, xuất nhập, gọi tay bằng menu lệnh, và nhờ Naota tự tạo skill bằng lời.

## Skill gồm những gì

Mỗi skill là một thư mục có file `SKILL.md`, nằm ở `skills/<slug>/SKILL.md` trong brain đang chọn. Naota tự chép một bản sang `.claude/skills` để Claude Code nạp trực tiếp. Brain cũ đang để skill ở `.claude/skills` sẽ được tự chuyển sang `skills/`.

Phần đầu file (frontmatter) có ba trường quan trọng:

- `name`: tên hiện trên dashboard.
- `description`: mô tả ngắn, và cũng là **trigger**, tức thứ quyết định KHI NÀO skill được dùng. Trường này có luật viết riêng, đọc mục ngay dưới trước khi điền.
- `group`: tên nhóm để dashboard xếp skill cho gọn (ví dụ Marketing, Bán hàng, Nội dung). Bắt buộc có. Để trống thì skill rơi vào nhóm "Chung".

Phần còn lại của file là hướng dẫn chi tiết cho AI khi skill chạy.

Bản gốc của skill là `skills/<slug>/SKILL.md`. Dashboard hiện bản này, và Naota nạp bản này qua router. Bản chép ở `.claude/skills/<slug>` dành cho Claude Code, giống hệt bản gốc trừ một điểm: `description` dài hơn 150 ký tự thì bản chép bị rút còn 150 ký tự kèm dấu "…" (bản trong `skills/` giữ nguyên chữ bạn viết). Lý do là Claude Code tự liệt kê mọi skill kèm mô tả ở đầu mỗi phiên, nên bản đó phải gọn. Naota thì đọc trọn mô tả ở `skills/`.

## Luật viết `description` (đọc trước khi tạo skill)

Đây là chỗ người dùng hay bị kẹt mà không hiểu vì sao. Khi bạn bấm **Lưu lại**, máy chủ kiểm `description` và **không cho lưu** nếu phạm một trong hai luật:

**1. Dài tối đa 1.024 ký tự** (theo chuẩn Agent Skills; trước đây là 150). Naota đọc hết mô tả khi tìm skill, chỉ phần vượt quá mới bị bỏ. Skill lấy từ Anthropic hay kho khác viết theo chuẩn này dùng được nguyên văn.

**2. Không mở đầu bằng câu sáo.** Các cụm bị chặn: "Kích hoạt khi...", "Sử dụng skill này khi...", "Dùng skill này khi...", "Skill này dùng / Skill này được dùng...", "Use this skill when...", "Activate when...". Skill nào cũng mở đầu y như nhau thì cụm đó chỉ tốn chữ mà không giúp phân biệt skill nào với skill nào. Lời báo từ chối có gợi ý luôn cách viết đúng: nói thẳng năng lực, ví dụ "Tóm tắt biên bản họp thành danh sách việc cần làm."

Cách viết đúng: câu đầu nói skill **làm được gì**, các câu sau nói **khi nào dùng**, bằng chính những chữ bạn hay dùng khi nhờ việc đó. Ví dụ dài và danh sách tình huống thì đưa xuống mục `## Khi nào dùng` trong **phần thân** của `SKILL.md`. Naota cũng đọc mục đó khi tìm skill.

Luật này áp cho cả biểu mẫu trên dashboard lẫn skill do trang **Tự học** đề xuất. Skill phạm luật bị chặn và ghi vào danh sách bỏ qua.

## Naota chọn skill ra sao

Naota tìm skill qua bốn lớp:

1. **Danh sách tên.** System prompt liệt kê tên (slug) mọi skill đang bật, chia theo nhóm. Danh sách này cố định nên không làm mất cache của prompt.
2. **Gợi ý theo từng lượt.** Mỗi lượt Naota chấm điểm mọi skill theo câu bạn vừa gõ (thêm vài câu trước nếu câu này ngắn kiểu "ok làm tiếp"), dựa trên toàn bộ mô tả, mục `## Khi nào dùng`, tiêu đề và nhóm. Vài skill khớp nhất được gắn vào đầu tin gửi model, kèm mô tả đầy đủ. Không skill nào khớp thì không gắn gì.
3. **Tìm khi cần.** Model gọi `naota_use_skill(find=...)` để tìm skill theo việc phải làm. `naota_search_tools` và `find_skills()` trong `naota_code` cũng trả về skill.
4. **Tự học.** Skill nào được nạp sau một câu mà lớp gợi ý bỏ sót thì câu đó được ghi cho skill ấy (`Naota/skill-routing.json`). Lần sau bạn nói tương tự là tìm ra.

Ở mức tiết kiệm token, Naota nạp sẵn phần thân của skill khi đã chắc đó là skill cần dùng. Trên Claude Code, skill vẫn nạp trực tiếp như cũ.

Vì thế một skill tốt hay dở phụ thuộc nhiều vào `description`. Mô tả nói đúng năng lực và đúng từ khoá thì skill được gọi đúng lúc. Mô tả chung chung thì skill hoặc không bao giờ chạy, hoặc chạy nhầm chỗ.

Skill chạy trên **mọi engine**. Claude Code nạp trực tiếp. ChatGPT/Codex, OpenRouter và OpenAI/Anthropic/Google Gemini API dùng skill qua router (Naota đưa danh sách skill vào system prompt) và tool `naota_use_skill`. Chi tiết từng engine ở [Models & engine](10-models-va-engine.md).

## Gọi skill bằng tay với menu "/"

Không nhất thiết phải chờ Naota tự chọn. Gõ **`/`** trong ô chat là một menu hiện ngay phía trên:

- Đứng đầu là ba lệnh phiên: **`/new` Hội thoại mới**, **`/reset` Reset phiên**, **`/stop` Dừng**.
- Bên dưới là các skill của brain đang chọn, mỗi dòng có `/slug`, tên skill và mô tả.

Gõ thêm vài chữ để lọc (khớp slug trước, rồi tới tên). Dùng **mũi tên lên, xuống** để chọn, **Enter** hoặc **Tab** để chốt, **Esc** để đóng. Bấm chuột vào dòng cũng được.

Chọn một skill thì ô chat điền sẵn `/slug ` và con trỏ đứng đợi. Bạn gõ tiếp yêu cầu rồi Enter. Naota đổi câu đó thành lời nhắc: "Hãy dùng skill `<slug>` với yêu cầu: ... Nếu không có skill tên này thì cứ xử lý yêu cầu của tôi bình thường." Chọn một lệnh phiên thì nó chạy luôn, không cần Enter.

Trên Telegram, nhắn `/<slug>` (thêm nội dung phía sau nếu cần) cũng ra đúng lời nhắc như vậy. Riêng khi engine là OpenRouter thì Naota đáp "⚠ Skill cần engine Claude CLI. Gửi /cli để đổi, rồi /<slug> lại."

## Router chỉ liệt kê 20 skill

Danh sách skill Naota đưa vào system prompt và vào mô tả tool `naota_use_skill` bị **cắt ở 20 skill**. Phần còn lại gói thành một dòng "…(+N skill nữa - xem `Naota/index.md`)".

Điều đó có nghĩa: brain bật hơn 20 skill thì từ skill thứ 21 trở đi **không có trong router**. Trên các engine dùng router (ChatGPT/Codex, OpenRouter, OpenAI/Anthropic/Google Gemini API), các skill đó sẽ không tự được chọn. Chúng vẫn còn nguyên và vẫn nạp được: gọi tay bằng `/slug` là chạy bình thường, vì `naota_use_skill` nhận mọi slug đang bật chứ không riêng 20 cái được liệt kê.

Cách xử lý: tắt bớt skill không dùng, để 20 chỗ trong router dành cho những skill bạn thật sự muốn Naota tự chọn.

## Skill hệ thống và skill của bạn

Skill chia làm hai loại.

**Skill hệ thống** (thẻ có nhãn "Có sẵn") là chức năng có sẵn của NAOTA. Hiện có 7 skill:

- `naota-builder`: tạo hoặc sửa năng lực của Naota (agent, skill, workflow, loop, plugin).
- `ingest-source`: tiêu hoá một source thô vào Second Brain, chắt lọc thành tri thức wiki.
- `query-wiki`: khai thác tri thức trong Second Brain, trả lời có trích dẫn.
- `lint-wiki`: rà soát sức khoẻ wiki, trả về danh sách vấn đề.
- `notes`: lưu nguyên văn tin nhắn hiện tại vào `sources/` (kèm ảnh), tự chắt lên wiki nếu note đáng giữ.
- `html-to-webcake`: chuyển một trang HTML thành file `.pke` mở được trong trình dựng trang Webcake.
- `security-audit`: kiểm bảo mật mã nguồn: tìm lỗ hổng có bằng chứng, một tác tử khác kiểm lại từng lỗi, báo cáo kèm cách sửa.

Bản gốc của các skill này nằm trong thư mục cài đặt của app, không nằm trong brain. Vì vậy chúng **có ở mọi brain** và **tự cập nhật khi bạn cập nhật NAOTA**. Dashboard không cho xoá loại này (lỡ xoá file bằng tay thì lần khởi động sau tự cài lại). Muốn ngừng dùng thì **tắt** như skill thường. Trạng thái tắt được giữ qua mọi lần cập nhật.

**Skill của bạn** là skill tạo bằng nút + Skill, qua chat, nhập từ gói `.zip`, hoặc do trang Tự học đề xuất. Đây là dữ liệu của brain: đổi brain thì bộ skill đổi theo, cập nhật app không đụng tới.

Bạn vẫn **Chỉnh** được skill hệ thống. Lúc đó bản trong brain thành bản riêng của bạn: Naota giữ đúng phần bạn sửa và thôi tự cập nhật đè lên. Muốn quay về bản chuẩn (có tự cập nhật), dùng trang Tài liệu xoá thư mục skill đó trong `skills/` của brain rồi khởi động lại. Bản hệ thống mới nhất sẽ được cài lại sạch.

## Skill khác Plugin ở đâu

Hai thứ này dễ nhầm vì cùng là thứ thêm năng lực cho Naota (trên thanh điều hướng, **Kỹ năng** nằm ở nhóm **Đội ngũ**, còn **Plugin** nằm trong mục **Nâng cao**).

- **Skill** là tri thức **CÁCH LÀM**: một file hướng dẫn để AI đọc rồi làm theo. Nó cho ra một quy trình, khung mẫu hay bộ quy tắc. Nằm ở `skills/<slug>/SKILL.md` trong brain. Bật bằng cách tick ô trên thẻ.
- **Plugin** là **CODE Python thật** chạy trong tiến trình máy chủ. Nó cho ra một **tool** mới mà mọi engine gọi được, và/hoặc một **hook** chạy quanh mỗi lần gọi tool. Nằm ở thư mục `plugins/<slug>/` (gồm `plugin.yaml` và `plugin.py`). Cũng bật bằng ô trên thẻ, nhưng máy nào đặt `NAOTA_ENABLE_USER_PLUGINS=false` thì plugin bạn cài không chạy.

Chọn thế nào: cần **hướng dẫn** làm việc bằng công cụ có sẵn thì viết Skill. Cần một **hành động Python cụ thể** chưa nguồn nào làm được (tính toán, đổi dạng dữ liệu, gọi một API đơn giản) thì viết Plugin. Còn nguồn dữ liệu bên ngoài đã có máy chủ sẵn thì nối MCP ở trang Kết nối, đừng viết plugin. Chi tiết ở [Plugins](20-plugins.md) và [Kết nối & số liệu kinh doanh](09-mcp-va-so-lieu.md).

## Tìm trang Skills

Mở dashboard (mặc định ở cổng 7777). Ở thanh điều hướng bên trái, ở nhóm **Đội ngũ** bấm **Kỹ năng**. Nhóm này có 5 mục: Trợ lý, Nhóm, Chatbot, Kỹ năng, Lướt web.

Đầu trang là tiêu đề **Kỹ năng** kèm dòng trạng thái, ví dụ "5 kỹ năng · 3 cái đang bật". Con số cho biết tổng số skill và bao nhiêu skill đang bật, và nhắc nguồn skill là thư mục `skills/` của brain hiện tại.

Bên phải tiêu đề có hai nút: **Đưa gói vào** (đưa gói skill từ ngoài vào) và **Tạo kỹ năng** (tạo skill mới).

Brain chưa có skill nào thì trang hiện dòng "Bộ não này chưa có kỹ năng nào. Bấm + Skill để làm một cái, nó tự vào skills/ và tự được xếp nhóm.".

## Màn hình Skills trông ra sao

Khi đã có skill, màn hình chia hai phần:

- **Cột nhóm bên trái**: đứng đầu là **Xem hết**, sau đó là từng nhóm theo thứ tự chữ cái, mỗi dòng có số skill của nhóm. Bấm một nhóm để chỉ xem skill của nhóm đó.
- **Danh sách skill bên phải**: phía trên có tên nhóm đang xem, số skill đang hiện, và ô **Tìm theo tên, mô tả hay nhóm…**. Bên dưới là các thẻ skill.

Mỗi thẻ có:

1. Ô đánh dấu bật tắt ở đầu thẻ.
2. Tên skill (kèm biểu tượng 🧩). Skill hệ thống có thêm huy hiệu **Có sẵn**.
3. Dòng mô tả (`description`).
4. Dòng cuối: 📂 tên nhóm · slug. Skill lấy từ thư mục `.agents` có thêm ghi chú ".agents". Cuối dòng này còn có thông tin mức dùng (xem ngay dưới).

Skill đang tắt thì hiện mờ. Rê chuột vào thẻ thì các nút hiện ở góc phải: **Chỉnh**, **Tải về .zip**, **Bỏ đi**. Skill **hệ thống** chỉ có nút **Chỉnh**, không xuất, không xoá. Trên màn hình hẹp hơn 860px, các nút luôn hiện sẵn ở đáy thẻ, vì điện thoại không rê chuột được.

### Nhãn "đã chạy N lần" và "chưa thấy dùng"

Cuối dòng nhóm · slug, Naota hiện một trong hai nhãn:

- **"đã chạy N lần, lần cuối <ngày>"**: skill đã được nạp ít nhất một lần.
- **"chưa thấy dùng"** (chữ mờ, nghiêng): đã hơn 30 ngày mà skill không có dấu hiệu được dùng.

Đây là **tín hiệu chỉ tính một chiều**, cần hiểu cho đúng kẻo trách oan skill. Naota chỉ đếm được lần nạp đi qua tool `naota_use_skill`. Claude Code nạp skill trực tiếp qua `.claude/skills` thì **không** đi qua bộ đếm. Vậy "đã chạy N lần" chắc chắn đúng, còn "chưa thấy dùng" chỉ là chưa có bằng chứng, **không** có nghĩa skill vô dụng. Rê chuột lên nhãn sẽ thấy đúng lời giải thích này. Không có gì tự tắt hay tự xoá dựa trên nhãn, bạn tự quyết.

Số liệu này lưu ở `Naota/skill-usage.json` trong brain, tách khỏi `SKILL.md`, để mỗi lần dùng skill không sinh ra một thay đổi vô ích trong git của brain.

## Tìm skill

Gõ vào ô **Tìm theo tên, mô tả hay nhóm…** ở đầu danh sách. Naota lọc ngay khi bạn gõ, so từ khoá với tên, mô tả và slug. Ô tìm chồng lên bộ lọc nhóm: đang ở một nhóm thì chỉ tìm trong nhóm đó. Muốn tìm hết thì bấm **Xem hết** trước.

## Bật và tắt từng skill

1. Vào trang **Kỹ năng**.
2. Tìm skill cần đổi.
3. Bấm ô đánh dấu ở đầu thẻ. Có tick là bật, bỏ tick là tắt.

Tắt một skill thì Naota chuyển thư mục của nó vào chỗ riêng tên `.disabled` (đường dẫn thành `skills/.disabled/<slug>`) và gỡ bản chép trong `.claude/skills`. Đây là **tắt thật**: skill trong `.disabled` không được engine nạp nữa, nên Naota không dùng nó. Bật lại thì thư mục quay ra `skills/<slug>` và được chép lại cho Claude Code.

Bật tắt không xoá nội dung. Bạn tắt tạm rồi bật lại lúc nào cũng được, không mất hướng dẫn đã viết.

Đổi trạng thái bị lỗi thì Naota báo "Chưa bật tắt được:" kèm lý do.

## Thêm skill mới

1. Ở trang **Kỹ năng**, bấm **Tạo kỹ năng**.
2. Điền biểu mẫu:
   - **Tên của skill**: tên dễ nhớ, ví dụ "Viết email bán hàng".
   - **Theo nhóm**: gõ tên nhóm, ví dụ "Marketing". Ô này gợi ý sẵn các nhóm bạn đã dùng để chọn cho thống nhất. Đừng để trống (sẽ vào "Chung").
   - **Giới thiệu**: một câu nói thẳng skill làm được gì, **tối đa 1.024 ký tự**, không mở đầu bằng "Kích hoạt khi..." (xem mục luật viết `description` ở trên). Viết sai luật thì máy chủ từ chối và skill không được lưu.
   - **Phần hướng dẫn**: hướng dẫn chi tiết cho AI khi skill chạy: các bước, khung mẫu, quy tắc. Đây là chỗ đặt mục `## Khi nào dùng` với đủ ví dụ trigger. Để trống thì Naota tự tạo nội dung tối thiểu từ tên và mô tả.
3. Bấm **Lưu lại**. Muốn bỏ thì bấm **Thôi**.

Lúc lưu, Naota tự tạo **slug** từ tên: chuyển về chữ thường, bỏ dấu tiếng Việt, đổi khoảng trắng thành gạch nối (ví dụ "Viết email" thành `viet-email`). Slug ASCII không dấu giúp mọi engine nạp skill ổn định hơn. Thư mục `skills/<slug>/SKILL.md` được tạo tự động, bạn không cần tự tạo file.

## Sửa skill

1. Rê chuột vào thẻ, bấm **Chỉnh**.
2. Biểu mẫu mở ra với nội dung hiện tại (tên, nhóm, mô tả, nội dung SKILL.md).
3. Đổi phần cần đổi.
4. Bấm **Lưu lại**.

Sửa thì slug và thư mục giữ nguyên, chỉ nội dung `SKILL.md` được ghi đè. Đây là chỗ chỉnh `description` để skill được chọn đúng hơn, hoặc thêm bước vào hướng dẫn.

Sửa một skill đang **tắt** thì lưu xong nó vẫn tắt, Naota không tự bật lại.

## Đổi nhóm của skill

Cách đơn giản nhất: bấm **Chỉnh**, đổi ô **Theo nhóm**, rồi **Lưu lại**. Nhóm chỉ là nhãn phân loại trong frontmatter. Đổi nhóm không ảnh hưởng chuyện skill có được nạp hay không, chỉ đổi chỗ skill hiện trong cột nhóm.

## Xoá skill

1. Rê chuột vào thẻ, bấm **Bỏ đi**.
2. Naota hỏi lại: `Xoá kỹ năng "<tên>"? Thư mục skills/<slug> cũng sẽ bị xoá cùng.`
3. Đồng ý để xoá.

Xoá là xoá hẳn: cả thư mục skill bị xoá khỏi ổ đĩa, không vào thùng rác. Chỉ muốn ngừng dùng một thời gian thì hãy **tắt**. Skill hệ thống không có nút Bỏ đi.

## Xuất và nhập skill

- **Tải về .zip** (trên từng thẻ): tải về một gói `.zip` chứa skill đó để gửi người khác. Skill **Có sẵn** không có nút này vì brain nào cũng có sẵn.
- **Đưa gói vào** (đầu trang, cạnh nút Tạo kỹ năng): chọn file để đưa vào brain đang chọn. Nhận gói `.zip` của Naota, file `.md` lẻ, hoặc gói `.skill` của Claude (Naota tự tìm `SKILL.md` trong gói và đặt đúng thư mục). Trước khi nhập Naota hỏi: "Nếu agent, skill hay workflow sắp nhập có TÊN GIỐNG cái bạn đang có, bạn có muốn dùng bản mới THAY cho bản cũ không?". Bấm OK để dùng bản mới, bấm Huỷ để giữ bản cũ và chỉ nhập cái chưa có. Xong thì Naota liệt kê đã nhập gì, bỏ qua gì.

Lưu ý: nội dung skill là hướng dẫn để AI làm theo, nên chỉ nhập gói từ nguồn bạn tin. Cách đóng gói kèm phụ thuộc xem ở [Agents & Workflows](07-agents-va-workflows.md).

## Mục Khuyên dùng trong Naota Store

Tab đầu tiên của **Naota Store** là **Nên dùng**. Skill ở đây được chép **nguyên văn** từ repo GitHub của chính tác giả, ví dụ bộ skill chính chủ của Remotion, hay Lemo-Opuscar để dựng phim ngắn bằng code. Không dịch, không sửa, đọc đúng như tác giả viết.

- Mỗi thẻ có dòng **Theo bản mới của tác giả**, dẫn tới repo GitHub kèm ngày lấy bản mới nhất.
- Mỗi ngày kho so lại với repo gốc. Tác giả sửa skill thì gói lên bản mới, Naota báo trong chuông, bạn bấm **Cập nhật** (vẫn qua màn hình xác nhận như mọi lần).
- Skill bạn đã tự sửa thì được giữ nguyên khi cập nhật, không bị ghi đè.
- Skill có kèm tệp riêng (`scripts/`, `references/`...) thì khi nạp, Naota cho model biết thư mục của skill để nó tìm đúng các tệp đó.

## Nhờ Naota tạo skill bằng lời

Không bắt buộc điền biểu mẫu. Bạn có thể mở khung chat và nhờ Naota, ví dụ: "Tạo cho tôi một skill viết caption Facebook cho shop mỹ phẩm, kích hoạt khi tôi nhờ viết caption bán hàng." Naota sẽ viết `SKILL.md` và lưu vào `skills/`. Cách trò chuyện xem ở [Trò chuyện & giọng nói](02-tro-chuyen-va-giong-noi.md).

Khi tạo skill mới, Naota được dặn tự xếp vào đúng nhóm. Nó đọc các skill hiện có để biết bạn đang dùng nhóm nào, rồi chọn nhóm gần nhất. Chỉ khi không nhóm nào hợp mới đặt nhóm mới, với tên ngắn theo lĩnh vực (Marketing, Bán hàng, Nội dung, Vận hành, Tài chính, AI, Năng suất, Cá nhân). Nhờ vậy skill mới không bị rơi bừa vào "Chung".

## Skill và Agent

Ở trang **Trợ lý**, khi tạo hay sửa một agent, phần **Skills** liệt kê các skill có sẵn để tick gán cho agent. Brain phải có skill trong `skills/` thì phần này mới có gì để chọn. Chưa có thì hiện ghi chú "Thư mục skills/ của bộ não còn trống. Không sao, cứ tạo agent trước, có skill rồi gán thêm.". Chi tiết ở [Agents & Workflows](07-agents-va-workflows.md).

## Tra nhanh nút và trạng thái

- **Đưa gói vào**: đưa gói `.zip`, `.md` hay `.skill` vào brain đang chọn.
- **Tạo kỹ năng**: mở biểu mẫu tạo skill mới.
- **Ô đánh dấu đầu thẻ**: có tick là bật, bỏ tick là tắt (chuyển vào hoặc ra `.disabled`).
- **Chỉnh**: mở biểu mẫu sửa skill.
- **Tải về .zip**: tải skill về thành gói `.zip` để chia sẻ (skill hệ thống không có).
- **Bỏ đi**: xoá hẳn thư mục skill, có hỏi lại (skill hệ thống không có).
- **Lưu lại**: lưu skill, tạo mới hoặc ghi đè.
- **Thôi**: đóng biểu mẫu, không lưu.
- **Ô Tìm theo tên, mô tả hay nhóm…**: lọc theo tên, mô tả, slug.
- **Cột Theo nhóm / Xem hết**: lọc danh sách theo nhóm.
- **Huy hiệu Có sẵn**: skill đi theo app, có ở mọi brain, chỉ tắt được, không xoá được.
- **Thẻ hiện mờ**: skill đang tắt.
- **Dòng "y kỹ năng · x cái đang bật"**: x skill đang bật trên tổng y.
- **"đã chạy N lần, lần cuối …"**: skill đã được nạp qua tool `naota_use_skill` N lần.
- **"chưa thấy dùng"**: hơn 30 ngày không có dấu hiệu dùng. Chỉ để tham khảo, không phải kết luận.

## Mẹo

- Viết `description` với câu đầu nói thẳng năng lực, các câu sau nói khi nào dùng, bằng chữ bạn hay nói. Tối đa 1.024 ký tự.
- Ví dụ dài và danh sách tình huống để ở mục `## Khi nào dùng` trong phần thân: Naota đọc cả mục đó khi tìm skill.
- Mỗi skill nên làm một việc rõ ràng. Việc rộng quá thì dễ bị chọn nhầm. Hãy chia thành nhiều skill và để chung một nhóm cho dễ quản lý.
- Bật bao nhiêu skill cũng được: router nêu tên mọi skill, và mỗi lượt chỉ vài skill khớp nhất được gắn kèm mô tả đầy đủ.
- Dùng tên nhóm thống nhất. Khi gõ ô **Theo nhóm**, ưu tiên chọn từ gợi ý thay vì tự đặt tên mới, để cột nhóm không bị vụn.
- Muốn thử một skill mà chưa chắc, cứ tạo rồi **tắt** khi không dùng, đừng xoá rồi tạo lại.
- Muốn chắc một skill được dùng cho đúng việc thì gọi tay bằng `/slug`, đừng chờ Naota tự chọn.

## Khi gặp trục trặc

- **Bấm Lưu lại mà skill không hiện trong danh sách**: gần như chắc chắn `description` phạm luật (dài quá 1.024 ký tự, hoặc mở đầu bằng "Kích hoạt khi..."). Máy chủ không cho lưu, và trang chỉ quay về danh sách chứ không báo lỗi. Bấm **Tạo kỹ năng** lại, rút mô tả xuống dưới 1.024 ký tự, bỏ câu mở đầu sáo, rồi lưu.
- **Tạo skill rồi mà Naota không tự dùng**: kiểm ba điều theo thứ tự. Một, skill có đang **bật** không (thẻ không mờ, ô đánh dấu có tick). Hai, `description` có nói đúng năng lực không. Ba, brain có bật hơn 20 skill không. Nếu có, skill của bạn có thể đã nằm ngoài router: tắt bớt skill khác, hoặc gọi tay bằng `/slug`.
- **Danh sách trống dù đã tạo skill**: xem có đang ở đúng brain không. Nguồn skill là `skills/` của brain đang chọn, đổi brain thì danh sách đổi theo.
- **Bật tắt báo lỗi "Chưa bật tắt được"**: thường do không có quyền ghi thư mục, hoặc thư mục đang bị khoá. Xem thêm [Khắc phục sự cố & FAQ](17-khac-phuc-su-co.md).
- **Skill ghi "chưa thấy dùng" dù bạn biết nó có chạy**: bình thường thôi. Naota chỉ đếm lần nạp qua tool `naota_use_skill`, còn Claude Code nạp trực tiếp thì không qua bộ đếm. Đừng xoá skill chỉ vì nhãn này.
- **Thẻ skill không có nút Bỏ đi**: đó là skill hệ thống. Muốn ngừng dùng thì tắt.
- **Lỡ tay Xoá**: xoá là mất hẳn, dashboard không khôi phục được. Lần sau chỉ muốn ngừng dùng tạm thì hãy tắt.
- **Skill rơi vào nhóm "Chung"**: do để trống ô Theo nhóm khi lưu. Bấm **Chỉnh** và điền tên nhóm.

## Đọc thêm

- [Agents & Workflows](07-agents-va-workflows.md): gán skill cho agent, dựng chuỗi việc, xuất nhập gói kèm phụ thuộc.
- [Plugins](20-plugins.md): khi cần một tool chạy code thật chứ không chỉ là bản hướng dẫn.
- [Models & engine](10-models-va-engine.md): skill chạy trên mọi engine; khác nhau giữa nạp trực tiếp (Claude Code) và qua router (`naota_use_skill`).
- [Trò chuyện & giọng nói](02-tro-chuyen-va-giong-noi.md): nhờ Naota tạo skill bằng lời, và menu lệnh "/" trong khung chat.
- [Tự học](22-tu-hoc.md): nơi Naota đề xuất skill mới từ các cuộc trò chuyện đã qua.
- [Second Brain: bộ nhớ, Wiki, INGEST](13-second-brain-bo-nho-wiki.md): hiểu brain, nơi skill được lưu.
