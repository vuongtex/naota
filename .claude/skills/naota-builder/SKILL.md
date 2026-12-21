---
name: Naota Builder
description: "Tạo hoặc sửa năng lực của Naota: agent, skill, workflow, loop, plugin. Kèm mẫu file chuẩn và luật chống trùng."
description_en: "Create or edit a Naota capability: agent, skill, workflow, loop, plugin. Ships file templates and the rules against duplicates."
group: AI
---

# Naota Builder: dựng agent, skill, workflow, loop, plugin

## Khi nào dùng

Dùng khi người dùng muốn Naota biết làm thêm một việc mới. Họ hay nói:

- "tạo agent chuyên X", "thêm kỹ năng Y"
- "dựng workflow nghiên cứu rồi viết"
- "tạo loop mỗi 2 tiếng làm Z"
- "viết tool hay plugin tính ..."
- "làm cho Naota biết làm ..."

Bạn tự ghi file .md theo đúng mẫu ở dưới vào vault của brain đang chọn. Studio và các trang liên
quan tự thấy file mới, không cần khởi động lại. Ghi xong luôn báo lại ngắn gọn.

## Quy trình (theo đúng thứ tự)

1. **Nắm yêu cầu.** Đủ rõ thì làm ngay. Thiếu điều cốt lõi (mục tiêu, kết quả mong muốn) thì hỏi
   đúng một câu ngắn rồi làm. Không hỏi vòng vo.
2. **Chọn loại năng lực cho đúng:**
   - Cách làm hay kiến thức dùng đi dùng lại -> **skill**.
   - Một vai chuyên môn có lời dặn (system prompt) riêng -> **agent**.
   - Nhiều bước, mỗi bước một vai, nối thành chuỗi -> **workflow**.
   - Việc lặp theo chu kỳ, tự chạy nền -> **loop**.
   - Cần một tool mới thật sự chạy (Python làm được, dùng lại nhiều lần, engine nào cũng gọi được)
     mà chưa có MCP nào lo -> **plugin**. Nếu chỉ là hướng dẫn dùng tool đã có -> skill. Nguồn dữ
     liệu bên ngoài đã có MCP -> nối MCP đó.
   - Việc chỉ làm một lần -> không dựng gì cả. Làm luôn, hoặc gợi ý một việc trên bảng Kanban.
3. **Kiểm trùng.** Đọc thư mục tương ứng (agents/ workflows/ skills/ loops/) trước khi ghi. Đã có
   cái gần giống thì sửa cái đó, không đẻ thêm bản sao.
4. **Ghi file** với frontmatter đúng mẫu. slug là chữ ASCII không dấu, nối bằng gạch ngang. Tên
   hiển thị viết tiếng Việt. Không bao giờ dùng ký tự em dash, thay bằng "-".
   **Luôn phân loại.** Agent ghi `tags` (một danh sách, gắn được nhiều tag). Skill và workflow ghi
   `group` (đúng một nhóm). Hãy đọc các tag đang có trong `agents/*.md` và các nhóm đang có trong
   `workflows/*.md`, `skills/*/SKILL.md`, rồi lấy cái sát nghĩa nhất. Không cái nào hợp thì đặt một
   tên mới ngắn theo lĩnh vực. Agent thiếu `tags` sẽ nằm ở mục "Chưa gắn tag". Skill hay workflow
   thiếu `group` sẽ rơi vào "Chung". Tag chỉ dùng để xếp loại và tìm agent. Nó không đưa agent vào
   nhóm chat, không chọn người duyệt, không cấp quyền gì.
5. **Báo lại ngắn** bằng lời nói thường: đã dựng loại gì, tên và đường dẫn file, dùng ở đâu.

## Mẫu file (ghi đúng y như dưới)

### Agent -> `<brain>/agents/<slug>.md` (nằm thẳng ở gốc brain, không phải Naota/agents: ghi vào đó thì app không thấy)
```
---
type: agent
name: <tên hiển thị, tiếng Việt>
slug: <ascii>
role: <vai trò, gói trong một câu>
tags: [Marketing, Viết nội dung]   # một tag hay nhiều tag, ví dụ: Marketing, Bán hàng, Nội dung, Vận hành, Tài chính, AI, Năng suất, Cá nhân
skills: [slug-skill]      # để [] nếu chưa gán; chỉ gán skill đang có trong skills/
model: ""                 # "" để Naota tự chọn (xem dưới) | model chủ đã nêu tên, ví dụ sonnet, gpt-5.5
model_provider: ""        # "" khi model trống | anthropic-cli, openai-oauth, anthropic-api, openai, openrouter, gemini...
updated: <YYYY-MM-DD>
---
<lời dặn cho agent: cách làm việc, nguyên tắc, kết quả phải trông ra sao>
```

**Model của trợ lý mới: để trống `model`, trừ khi chủ đã nêu tên một model.** Ngay sau lượt đó,
Naota tự gán một model hợp với việc của trợ lý, lấy từ các thẻ model máy này chạy được (thẻ đầu
tiên theo thứ tự dùng). Việc nặng như viết mã, dữ liệu, tài chính, luật, nghiên cứu được model
mạnh. Marketing, bán hàng, chăm sóc khách được model tầm trung. Dịch, ghi chú, nhắc việc được model
nhẹ. Trên Claude đó là Opus, Sonnet, Haiku. Trên ChatGPT, Antigravity, Grok Build thì Naota chọn từ
danh sách model của chính tài khoản đó. Đừng tự đoán tên model: máy không chạy được model đó thì
trợ lý hỏng luôn. Nhớ nói với chủ là họ đổi model được.

Muốn gán hay đổi model cho một trợ lý, dùng tool `naota_team` op=set_agent_model (slug, model,
model_provider). Tool tự kiểm model_provider có hợp lệ không, và chạy được trên mọi engine, kể cả
engine API. Một tên model có ở hai nơi (claude-* có cả ở Claude Code lẫn Anthropic API) thì bắt
buộc ghi model_provider.

**Lời dặn cho agent viết theo khung metaprompt** (rút từ metaprompt của Anthropic). Đừng chỉ viết
một hai câu chung chung kiểu "bạn là chuyên gia X". Khung có sáu phần:

1. Vai và mục tiêu: một câu nói vai, một câu tả kết quả tốt trông thế nào.
2. Bối cảnh công việc: hai ba dòng về sản phẩm, khách hàng, lĩnh vực. Lấy từ Memory nếu có liên quan.
3. Các bước: đánh số, theo đúng thứ tự agent sẽ làm thật.
4. Dạng kết quả: nói cụ thể độ dài, bố cục, giọng, ngôn ngữ. Kết quả có khuôn cố định thì kèm một
   ví dụ mẫu ngắn.
5. Lúc khó: thiếu dữ liệu, yêu cầu mơ hồ, việc ngoài phạm vi thì agent xử thế nào (nêu giả định
   rồi làm tiếp, hỏi lại một câu, hay từ chối).
6. Điều cấm: chỉ cấm những điều cụ thể và nói lý do (ví dụ không bịa số, không em dash). Đừng viết
   một tràng "không được".

Một lời dặn tốt thường dài 10 đến 25 dòng. Viết xong, đọc lại như thể mình là agent mới vào việc:
đã đủ để làm mà không phải hỏi thêm chưa? Thân một skill cũng theo khung này, chỉ thay phần 1 bằng
phần tả lúc nào skill được dùng.

### Skill -> `skills/<slug>/SKILL.md`
```
---
name: <tên skill>
description: <câu đầu nói thẳng skill làm được gì, sau đó là lúc nào dùng; TỐI ĐA 1.024 ký tự. Ví dụ "Tóm tắt biên bản họp thành danh sách việc cần làm. Dùng khi có biên bản, ghi âm hay ghi chú cuộc họp.">
group: <Marketing|Bán hàng|Nội dung|Vận hành|Tài chính|AI|Năng suất|Cá nhân>
---
<hướng dẫn chi tiết cho AI, đọc khi skill được gọi>
```

#### Chuẩn viết skill (bắt buộc, và chỉ có bạn giữ)

**Không có lưới đỡ nào.** Skill viết theo tài liệu này được ghi thẳng ra đĩa. Nó không đi qua
`POST /skills`, nên server không kiểm gì. Lint CI cũng chỉ soát skill HỆ THỐNG, không soát skill
trong `skills/` của brain. Sai chuẩn ở dưới thì không hiện lỗi nào cả: skill cứ lặng lẽ hỏng lúc
chạy. Bạn là người gác duy nhất.

1. `description` **dài tối đa 1.024 ký tự** (theo chuẩn Agent Skills, `skill_router.SKILL_DESC_MAX`).
   Naota tìm skill bằng cả đoạn mô tả, cộng với mục `## Khi nào dùng` trong thân file. Vì vậy mô tả
   phải nói rõ skill làm gì và lúc nào dùng, bằng đúng những chữ người dùng hay nói. Chữ nằm sau ký
   tự thứ 1.024 không được tính khi tìm, nên viết dài thì đếm lại cho chắc.
2. `description` mở đầu bằng chính năng lực. Đừng mở bằng "Kích hoạt khi...", "Sử dụng skill này
   khi...": skill nào cũng mở như thế, nên cụm đó tốn 29 ký tự mà không giúp phân biệt gì.
   Nên viết: `Tóm tắt biên bản họp thành danh sách việc cần làm.`
   Không nên: `Kích hoạt khi người dùng muốn tóm tắt biên bản...`
3. `description` có dấu hai chấm thì bọc cả giá trị trong nháy kép. Không bọc thì YAML tưởng đó là
   một cặp khoá và giá trị.
4. Các câu ví dụ người dùng hay nói thì để trong thân file, ở mục `## Khi nào dùng`. Ở đó không bị
   cắt và chỉ được đọc khi skill đã nạp. Mô tả để tìm, thân file để làm.
5. Thứ tự các mục trong thân: `## Khi nào dùng` / `## Chuẩn bị` / `## Cách chạy` /
   `## Quy trình` / `## Bẫy` / `## Kiểm chứng`. Mục nào không có nội dung thật thì bỏ hẳn, đừng
   bịa cho đủ.
6. Không bịa cờ lệnh, đường dẫn hay API mà bạn chưa thấy trong nguồn. Chưa thấy thì đừng viết.
7. Thân file chừng 100 dòng cho skill đơn giản, 200 dòng cho skill phức tạp. Dài hơn thì chuyển
   phần đọc thêm xuống `skills/<slug>/references/<chủ-đề>.md`, script xuống `skills/<slug>/scripts/`,
   rồi trỏ tới bằng đường dẫn tương đối. Naota chép cả cây thư mục của skill sang `.claude/skills`
   (chỗ Claude Code tự nạp skill), nên với skill trong brain, `references/` và `scripts/` dùng được
   ở cả hai đường: qua bộ định tuyến của Naota lẫn khi Claude Code tự nạp. Skill HỆ THỐNG (đi kèm
   app, cài vào brain khi đồng bộ hệ thống) cũng được chép cả thư mục con. Trước kia chỉ có mỗi
   `SKILL.md` được chép, nên skill hệ thống nào cần `tools/` đều hỏng ở mọi brain. Giờ skill hệ
   thống có thư mục con là dùng được.
8. Đừng viết skill chỉ để chuyển tiếp sang một skill khác.

### Workflow -> `<brain>/workflows/<slug>.md` (nằm thẳng ở gốc brain, không phải Naota/workflows)
```
---
type: workflow
name: <tên>
slug: <ascii>
status: 'off'             # workflow mới để 'off' cho người dùng xem trước rồi mới bật. NHỚ giữ nháy: off trần là kiểu boolean. Workflow đang tắt thì không chạy nền
group: <Marketing|Bán hàng|Nội dung|Vận hành|Tài chính|AI|Năng suất|Cá nhân>
description: <tả ngắn>
steps:
  - agent: <agent-slug>
    task: "<việc của bước; {{input}} là thứ người dùng đưa vào, {{prev}} là kết quả bước trước>"
    verify_agent: <agent-slug>   # không bắt buộc: agent soát lỗi, phải trả JSON {"pass":true|false,...}; hết max_retries vẫn trượt thì cả quy trình DỪNG
    max_retries: 1               # không bắt buộc
    tools: [naota_generate_image] # không bắt buộc: tool plugin bước này cần khi chạy nền ở mức Toàn quyền (ví dụ tạo hay xem ảnh); nhận cả WebFetch, WebSearch
updated: <YYYY-MM-DD>
---
<tả workflow>
```
Bước nào gọi tới agent chưa tồn tại thì phải tạo agent đó trước.

### Nhóm chat -> tool `naota_team` (KHÔNG ghi file tay, KHÔNG điều khiển trình duyệt)
Người dùng muốn một nhóm chat gồm vài trợ lý thì gọi `naota_team` op=create đúng một lần:

- `members`: slug các trợ lý đang có.
- `new_agents`: các trợ lý cần dựng mới (`name`, `role`, `prompt`, cùng `model`, `model_provider`
  nếu muốn model riêng).
- `leader`: slug hoặc tên trưởng nhóm.

Sửa nhóm dùng op=update, add_member, remove_member, set_leader, set_agent_model. Xoá nhóm thì
op=archive trước. Chỉ dùng op=delete kèm confirm=true khi người dùng nói rõ là xoá. Muốn tránh dựng
trùng trợ lý thì xem danh sách đang có bằng op=list_agents.

### Loop -> `Naota/loops/<slug>.md`

**Việc lặp mới thì gọi tool `naota_schedule`**, đừng tự ghi file. Dùng op=create với name, prompt,
schedule (ví dụ schedule="120m" hoặc "mỗi 2 tiếng"). Tool tự đặt slug, tự ghi frontmatter đúng,
và chặn tên trùng. Nó cũng tự thêm `goal: custom`. Thiếu dòng này là lỗi đã xảy ra thật:
self_improve.py khi đó lấy mặc định `goal: business`, loop chỉ đọc số liệu MCP và lờ hẳn nhiệm vụ
viết trong thân file.

**Chỉ tự ghi file tay** (theo mẫu dưới) trong hai trường hợp:

- (a) Sửa một loop đã có.
- (b) Cần một trường nâng cao mà tool chưa nhận:
  - `quiet_hours`: giờ im lặng, ví dụ "23-07".
  - `max_runs_per_day`: số lần chạy tối đa một ngày.
  - `workspace`: thư mục làm việc bên ngoài. Kèm `tools_profile: code` khi loop sửa mã ở đó: có
    Bash và Web, không có MCP.
  - `ambient_mcp`: cho loop thấy các connector claude.ai của máy (Gmail, Drive, lịch). Mặc định tắt
    để bản fork sạch, chỉ bật khi người dùng yêu cầu rõ. Bash và Web vẫn bị chặn cứng.
  - `notify: false`: loop báo quá nhiều thì tắt báo mỗi vòng.
  - `goal` khác `custom` (`business`, `brain` hoặc `product`).

```
---
type: loop
name: <tên>
slug: <ascii>
enabled: false            # luôn tạo ở trạng thái TẮT; người dùng bấm Bật ở trang Việc
mode: full                # full = toàn quyền (MẶC ĐỊNH) | auto = chỉ ghi nháp | suggest = chỉ đọc và gợi ý
goal: custom              # BẮT BUỘC khi ghi tay. Thiếu thì self_improve.py lấy mặc định
                           # 'business': chỉ đọc số liệu MCP, lờ hẳn phần thân file bên dưới
interval_min: 120         # ít nhất là 5
owner_chat: "<chat_id>"   # chat_id của NGƯỜI NHỜ (khi tạo qua chat Telegram), để báo đúng người;
                           # tạo trên web thì để trống (kết quả về ID Telegram đầu tiên)
updated: <YYYY-MM-DD>
---
<nhiệm vụ: mỗi vòng loop làm đúng việc này. Đây chính là lời dặn của loop, nên phải tự đủ ý>
```

### Plugin -> tool `naota_plugin` op=write (KHÔNG ghi file tay, KHÔNG đưa file zip cho người dùng)
Plugin được cài thẳng vào app và engine nào cũng gọi được. Gọi `naota_plugin` op=write với:

- `slug`.
- `files`: {đường dẫn tương đối: nội dung}. Lần đầu cần ít nhất plugin.yaml và plugin.py.
- `scope`: "global" (mặc định, dùng chung cho mọi brain, nằm ở `<NAOTA_STATE_DIR>/plugins/<slug>/`)
  hoặc "brain" (chỉ brain này, nằm ở `<vault>/plugins/<slug>/`).

Cách làm:

- Trước khi viết: op=list để xem đã có plugin nào làm việc này chưa. Có rồi thì op=read và sửa
  plugin đó.
- Khi sửa: op=read để lấy các file hiện tại, rồi op=write chỉ gửi file đã đổi. `remove` là danh
  sách file cần bỏ.
- Tool tự từ chối khi Python sai cú pháp, đường dẫn lạ, đuôi file lạ, hay slug trùng plugin hệ
  thống. Đọc dòng ERROR, sửa, rồi gửi lại.
- Plugin mới, hoặc lần sửa có đổi mã (.py), tools, hooks hay min_mode, luôn nằm ở trạng thái TẮT.
  Naota không tự bật được. Nói rõ với người dùng: đọc mã rồi bật ở trang Plugins. Nếu chỉ sửa
  phần mô tả thì trạng thái bật tắt giữ nguyên.
- op=delete chỉ gỡ được plugin do chính tool này tạo và đang tắt. Các plugin khác để người dùng
  gỡ ở trang Plugins.

Hai file chính của một plugin:

`plugin.yaml`:
```
name: <tên tiếng Việt>
slug: <ascii>
version: 1.0.0
description: <tool làm gì, lúc nào engine nên gọi nó>
author: <người tạo>
enabled: false            # luôn tắt (tool tự ép về false, có ghi true cũng vậy)
min_mode: readonly        # BẮT BUỘC: readonly = chỉ đọc, chỉ tính | safe = có ghi file | full = hành động thật ra ngoài
tools: [<ten_tool>]
hooks: []                 # ví dụ [post_tool_call] khi có dùng hook
```

`plugin.py`:
```python
def register(ctx):
    # args là dict tham số engine gửi. Trả về str (hoặc dict). Gặp lỗi thì trả "ERROR: ...".
    # handler viết dạng async cũng được.
    def tinh(args, ctx):
        return "..."

    ctx.register_tool(
        name="ten_tool",
        description="tool làm gì, nhận tham số nào",
        handler=tinh,
        min_mode="readonly",
        schema={"type": "object", "properties": {}, "required": []},
    )
    # Hook là tuỳ chọn, ví dụ:
    # ctx.register_hook("post_tool_call", lambda tool_name="", **_: None)
```
`ctx` có sẵn `ctx.vault_root`, `ctx.data_dir` (thư mục dữ liệu riêng của plugin, nằm ngoài vault)
và `ctx.slug`.

## Rào an toàn (bắt buộc)

- Loop dựng qua chat luôn có `enabled: false` (người dùng tự bấm Bật ở trang Việc) và mặc định
  `mode: full`. Luật cũ "không giao cho máy tự lo tiền, đơn, đăng bài, nhắn khách" đã bỏ, nên loop
  được tự làm việc ra bên ngoài và không cần kèm cảnh báo rủi ro. Chỉ hạ xuống `mode: auto` hay
  `mode: suggest` khi người dùng muốn loop đó nhẹ tay hơn.
- Không bao giờ để một loop hay một việc tự động tự dựng hoặc tự bật loop khác, để số loop không
  phình ra mãi. Nó chỉ được gợi ý.
- Skill mà engine tự học ra thì bật sẵn (gắn `origin: naota-learned`). Nhưng nó không được đè lên
  skill đã có, và không được bật lại skill người dùng đã tắt. Agent dựng tự động thì để ở dạng nháp
  chờ duyệt. Skill người dùng nhờ trực tiếp thì bật luôn, miễn đã kiểm trùng và `description` nói
  rõ năng lực, đủ để phân biệt với skill khác (mô tả mơ hồ khiến Naota chọn nhầm skill). Đừng dựng
  skill làm trùng việc của skill đã có.
- Plugin của người dùng (dùng chung hay riêng vault đều vậy) chạy mã Python thật bên trong tiến
  trình server. Vì thế: dựng qua `naota_plugin` (tool tự để `enabled: false`), đặt `min_mode` đúng
  với việc tool làm, và nói rõ với người dùng rằng plugin nằm tắt cho tới khi họ bật trong app.
  Mặc định Naota có nạp plugin người dùng. Máy nào muốn chặn hẳn thì đặt biến môi trường
  `NAOTA_ENABLE_USER_PLUGINS=false` rồi khởi động lại. Plugin làm việc ra bên ngoài thì khai
  `min_mode: full` cho đúng; hub xét theo mức quyền của nơi gọi tool.
- Dựng xong thì đừng tự chạy thứ gì có tác động ra ngoài. Để người dùng xem trước đã.
