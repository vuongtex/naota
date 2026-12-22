# Naota Nhẹ: vì sao tốn token và thiết kế cắt giảm trên gói thuê bao

Tài liệu này ra đời ngày 10/11/2026, ở bản 0.526.1. Lý do: nhiều người dùng phàn nàn Naota "ngày càng đốt token".
Có người mở hạn mức mới 40 phút, gần như chưa làm gì, đã mất 30%. Mục 1 tới mục 4 là phần điều tra. Từ mục 5 là
phần thiết kế.

Con số nào cũng được dán nhãn. **Đo** nghĩa là có nguồn. **Ước** nghĩa là suy ra từ số đo, chưa chạy thật.

**Trạng thái (10/11/2026):** đọc xong bản đầu, chủ repo đã chọn hướng. Mục 0 ghi lại các lựa chọn đó cùng phần việc
đã làm ngay trong PR này. Từ mục 5 trở đi vẫn là bản thiết kế ban đầu. Nếu hai bên vênh nhau thì theo mục 0.

## 0. Những gì đã quyết và đã xong

Chủ repo đặt hai nguyên tắc. Một: **giữ nguyên chữ trong prompt của lượt chat**, vì cắt đi có thể làm câu trả lời
kém hơn. Hai: **không bày thêm cài đặt nào cho người dùng**. Do đó "làn nhẹ L1" (mục 5.3) và "prompt ăn kiêng"
(mục 5.6) đã rời lộ trình chính. Tiền được tiết kiệm ở ba chỗ khác: bản thân việc nền, model chạy việc nền, và
những lượt chỉ cần trả chữ.

Phần đã làm trong PR này:

| Việc | Ở đâu | Thay cho mục |
|---|---|---|
| Việc nền có thêm chế độ model **Tự động** và lấy nó làm mặc định. Nhà cung cấp đi theo MAIN. Có hai model: `light` cho việc Naota tự khởi, `mid` cho việc chủ giao | `server/auto_background.py`, `server/model_routing.py` (`background_spec`), `server/aux_engine.py` (`tier_for_tag`) | 5.4.2 |
| Không dò bảng tên để chọn hai model ấy. Model chính đọc một lần danh sách model kèm mô tả mà chính nhà cung cấp trả về, và được quyền trả lời "không chắc". Id nào không có trong danh sách thì bị loại. Chọn không được thì lấy model của MAIN | `auto_background.choose`, `resonance_glue._auto_background_tick` (main nhập lại dưới cùng tên) | mới |
| Chỉ chọn lại khi danh sách model của nhà cung cấp thay đổi. Chữ ký danh sách được so mỗi ngày và mỗi lần khởi động. Model do chủ tự chọn thì không bao giờ bị thay | `auto_background.signature`, `model_routing.background_auto` | mới |
| Mặc định tự học chỉ học ký ức và wiki. Trên máy đã cài sẵn, học skill được tắt đúng một lần | `server/learn.py` (`DEFAULT`, `_MIGRATIONS`) | 5.4.3 (một phần) |
| Mẻ tự học chỉ khởi từ một lượt chat của chủ, không bao giờ từ đồng hồ. Lượt đó phải tới sau lượt trước của chủ ít nhất **15 phút**; chủ chat liền không nghỉ thì cứ 120 phút có một mẻ. Một mẻ gom cả cuộc trò chuyện. Luật cũ "sau mỗi 3 lượt" đã bỏ. Mẻ chỉ đọc các lượt mới từ mẻ trước; phần không đủ chỗ thì để dành cho mẻ sau. Chat của khách với chatbot không bao giờ vào hàng | `learn.LearnFeature._should_fire`, `_enqueue_turn`, `_build_digest`, `run_once` | 5.4.3 |
| **Không còn trần ngày** cho tự học (từng là 40 mẻ và 15 triệu token). Chủ repo chốt: người dùng nhiều, người dùng ít, không thể chung một con số | `learn.LearnFeature._rate_check` | thay P0.2 |
| Lượt chỉ cần chữ chạy trần: prompt riêng, `disallowed_tools` chứa `"*"` | `resonance_glue._reply_policy_sandbox_engine(bare=True)` (main giữ cùng tên; `bare` mặc định là True) | P0.1, 5.4.1 |
| Khi cửa sổ 5 giờ của gói đã dùng từ 80%, hoặc gói vừa từ chối một lượt, việc Naota tự khởi tạm nghỉ cho tới lúc cửa sổ reset | `plan_limits.side_pause`, `provider_cards._side_work_paused` | thay ngân sách nền 5.4.4 |

Vì sao không khớp theo tên dòng model nữa? Bản nháp đầu định tìm chữ `mini` hay `haiku` trong tên. Chủ repo chỉ ra
ngay: dòng model của gói ChatGPT đã mang tên khác rồi. Vậy luật theo tên sai ngay từ đầu, và hãng đổi tên lần nào
thì sai lần đó. Chỉ có một tín hiệu không cũ đi: danh sách và mô tả mà nhà cung cấp trả về cho chính tài khoản ấy.

Còn ba loại lượt chỉ cần chữ vẫn giữ preset (`bare=False`). Đó là lượt của thành viên nhóm, lượt Resonance, và vòng
cải tiến skill. Phiên và bằng chứng kiểm định của ba loại này dựa trên preset, nên đợt này chưa động tới.

**Bước kế, cũng đã làm trong PR này:** bậc "nhẹ" và bậc "giữa" ở bảng trên giờ chỉ là chỗ bắt đầu. Mỗi việc nền
tự lên hay xuống bậc, dựa vào kết quả của nó và vào ý chủ nói trong chat. Thiết kế nằm ở
`2026-11-so-diem-viec-nen-spec.md`.

**Làm thêm** (hai ý lấy từ một bộ "tiết kiệm token" bên ngoài):

| Việc | Ở đâu | Thay cho mục |
|---|---|---|
| **Luật cache nguội** cho Claude Code và Codex. Mở mạch mới khi đủ ba điều: đã nghỉ quá 1 giờ, mạch cũ đã có số đo, và mạch mới mồi từ bản ghi (cộng phần cố định 66.000 token) không lớn hơn nửa mạch cũ. Nếu Giữ ấm bộ nhớ đệm còn giữ chat ấm thì giữ mạch cũ. Muốn tắt thì đặt env `NAOTA_COLD_ROTATE=0` | `compaction.cold_cache_rotates`, `scheduler_glue.cold_cache_decision` (main gọi là `_cold_cache_decision`), `sessions.reply_activity`, `cache_keepwarm.last_warm` | 5.5 (luật cache nguội). Lệch khỏi spec: không dùng mốc 40.000 token hay "6 tin gần nhất". Lý do: mạch Naota vốn đã mang khoảng 60.000 token cố định, còn bản mồi giữ trọn bản ghi giống khi xoay theo kích thước |
| **Bảng "Vì sao tốn token (Claude)"** ở trang Mức dùng. Bảng đếm số lần và số token ghi lại do cache nguội, do đổi model giữa chat, và phần thuộc lượt có ngữ cảnh trên 200k. Cache nguội chiếm từ 5% thì hiện cảnh báo | `server/usage_waste.py`, `usage_index._waste_block`, `dashboard/usage.js` (`wasteTableHtml`) | một phần 5.7 |

Việc còn treo, xếp theo mức đáng làm:

1. **Cho việc nền ăn phần hạn mức dư:** đẩy việc Naota tự khởi về cuối cửa sổ 5 giờ, lúc còn thừa.
2. **Bớt số vòng thay cho bớt chữ:** ghim các tool hay dùng; khi bộ dò đoán chắc thì gọi sẵn tool chỉ-đọc.
3. **Dùng chung một tiền tố cache** cho mọi phiên của cùng brain (mục P0.3). Đưa dòng giờ ra khỏi đầu prompt biên
   dịch (P0.4).
4. **Tách riêng "chat, việc bạn giao, Naota tự làm"** trên vòng tròn hạn mức. Muốn vậy, usage event phải ghi tên
   việc trước (P0.5).
5. **Biến mẻ tự học thành một lượt chữ** thay vì phiên agentic đi đọc file (mục 5.4.3), cho mỗi mẻ rẻ thêm.

Hai thứ chưa đo trên engine thật, vì môi trường viết mã không có `claude` hay `codex` đã đăng nhập. Thứ nhất là
lượt chỉ cần chữ sau khi chạy trần. Thứ hai là câu trả lời của model chính khi đọc danh sách model thật. Cả hai đều
có đường lui: lỗi, hoặc trả lời không dùng được, thì việc nền chạy bằng model của MAIN như cũ.

## 1. Tóm lại

1. **Người dùng không sai.** Trên gói Claude Code, mỗi vòng gọi model của một lượt chat Naota mang theo khoảng
   57.000 đến 66.000 token ngữ cảnh cố định. Claude Code để trần chỉ mang khoảng 27.700. Một câu hỏi không tool
   chỉ cần 183.
2. **Chỗ hao nhiều nhất là việc Naota tự chạy, không phải lượt chat.** Tự học bật sẵn. Nó nổ sau mỗi 3 lượt chat
   và 10 phút sau lượt cuối, dùng model mặc định của gói, tức model đắt nhất. Số đo thật cho thấy 12,5 triệu token
   trong một ngày. Đây là cách giải thích sát nhất cho câu "không làm gì mà hết 30%".
3. **Gốc rễ là một giả định sai, lặp ở ba chỗ trong mã: "gói thuê bao không tính tiền theo token".** Giả định ấy
   khiến mọi cơ chế tiết kiệm có sẵn (Adaptive Context Runtime, model việc nền, xoay mạch) đều chừa engine thuê bao
   ra. Mà đó lại chính là nơi người dùng thấy hạn mức rõ nhất.
4. **Đề xuất thiết kế ("Naota Nhẹ")**: xem hạn mức gói như tiền. Gói thuê bao chạy làn nhẹ như engine API (nhân
   luật nhỏ cộng tool của hub). Chỉ khi lượt thật sự cần shell hay sửa code mới leo lên làn đầy đủ. Mọi việc nền
   chuyển sang model rẻ, chạy một lượt chữ, có ngân sách ngày. Kỳ vọng: ở lượt chat thường, phần cố định mỗi vòng
   nhỏ đi khoảng 10 đến 15 lần; việc nền mặc định nhỏ đi hơn 20 lần.

## 2. Các con số

### 2.1 Số đã đo, kèm nguồn

| # | Thứ được đo | Con số | Nguồn |
|---|---|---|---|
| D1 | Gửi "chào em" qua `claude` với prompt trần, không tool | 183 token đầu vào | `server/main.py:3756-3760` |
| D2 | Gửi "chào em" qua `claude` với preset `claude_code`, đủ schema tool và danh sách skill | 27.665 token đầu vào | cùng nguồn D1 |
| D3 | Lượt mở đầu một khung chat mới của Naota trên Claude Code | đọc cache 8.907, ghi cache 47.834 đến 57.320; gộp lại 57.000 đến 66.000 | issue #975, đo trong `~/.claude/projects` |
| D4 | Câu chào trên Claude Code, con số hiện ở khung chat | "60k token" | `server/main.py:22810` |
| D5 | Một người dùng mở phiên Claude Code bao nhiêu lần trong ngày | 74 lần; ghi lại cache chiếm cỡ 30% mức dùng | issue #975 |
| D6 | System prompt của Naota trên brain mới tinh | 41.666 ký tự (CLAUDE.md 29.013, khối kênh 8.195) | `tests/python/test_prompt_budget.py`, chạy lại ngày 10/11 |
| D7 | System prompt của Naota trên brain giả lập có 140 skill, 15 agent, 150 ghi nhớ | 61.455 ký tự (bộ nhớ 16.730, skill 4.502) | script đo viết trong lúc điều tra |
| D8 | Số ký tự cho mỗi token của CLAUDE.md theo tokenizer Claude | cỡ 2,7 (28.599 ký tự thành cỡ 10.500 token) | `tests/python/test_prompt_budget.py:80-81` |
| D9 | Các lượt Codex nối nhau trong một hội thoại | đầu vào 36k, 83k, 191k, 412k, 552k token; model chỉ viết ra 266 đến 1.496 token | `server/compaction.py:88-108` |
| D10 | Tự học trong một ngày thật | 12,5 triệu token (bản ước cũ chỉ ghi 395 nghìn) | `server/learn.py:439-442`, `docs/22-tu-hoc.md:176` |
| D11 | Mỗi vòng Curator (mặc định tắt) | từ 2,46 triệu lên 5,22 triệu sau ba tuần | `server/learn.py:886-888` |
| D12 | Một đợt auto-learning chạy hết bằng Opus | 176 lần gọi, quy ra 3,02 USD; dùng Haiku làm model nền thì còn 0,24 đến 1,10 USD | `docs/superpowers/evidence/2026-10-27-auto-learning-cost.json` |
| D13 | Gọi `naota_search_tools` một lần trên brain thật của chủ repo | trả về cỡ 9.000 đến 10.000 ký tự; mô tả `naota_use_skill` một mình đã nhúng 20 mô tả skill | gọi thử trong lúc điều tra |

Ghép D6, D7 với D8: mỗi vòng gọi, Naota nối thêm cỡ 15.000 token ở brain mới, và trên 22.000 token ở brain dùng
lâu. Cộng phần này với D2 thì rơi đúng vào khoảng của D3. Ba nguồn đo ăn khớp với nhau.

### 2.2 Mỗi lượt chat thật tốn chừng nào (ước từ số đo ở trên)

Mỗi lần gọi tool sinh ra một request mới, và request nào cũng đọc lại cả phần cố định. Con số `tokens_in` mà Naota
ghi là tổng của mọi vòng, tính luôn phần đọc cache (`server/claude_sdk_engine.py:412-413`).

| Loại lượt trên gói Claude Code | Số vòng | Token vào (ước) |
|---|---|---|
| Lời chào, đi đường tắt Siêu tiết kiệm | 1 | 500 đến 1.500 |
| Câu hỏi thường, không tool, qua đường đầy đủ | 1 | cỡ 60.000 |
| Hỏi số liệu qua hub (tìm tool, gọi tool, rồi trả lời) | 3 | cỡ 180.000 đến 200.000 |
| Việc nhiều bước, gọi tool 5 đến 10 lần | 6 đến 11 | 400.000 đến 800.000 |
| Gợi ý câu tiếp theo sau MỌI lượt, lúc không có key Groq | 1 phiên `claude` tách riêng | cỡ 20.000 đến 28.000 |
| Một mẻ tự học (cứ 3 lượt một mẻ) | vòng agentic đi đọc file | 150.000 đến 500.000 |

Đa số token ở đây là đọc cache. Anthropic chưa nói đọc cache bị trừ vào hạn mức gói bao nhiêu, và báo cáo từ người
dùng thì trái nhau. Có hai điều chắc: ghi cache và phiên mở lúc nguội bị tính đủ; và việc nền nào của Naota cũng
là phiên nguội.

## 3. Đặt cạnh app gốc

| | App Claude / ChatGPT | Claude Code trần | Naota hôm nay (gói Claude Code) |
|---|---|---|---|
| Ngữ cảnh cố định mỗi vòng | từ vài nghìn tới cỡ 20.000 token (ước; đứng ngoài không đo được) | 27.665 (đo, D2) | 57.000 đến 66.000 (đo, D3) |
| Số vòng gọi model cho một câu hỏi số liệu | 1 đến 2 | 2 | 3 (có thêm vòng tìm tool) |
| Lệnh gọi phụ sau mỗi lượt | không có | không có | 1 (gợi ý câu tiếp theo) |
| Việc tự chạy lúc người dùng không làm gì | không có | không có | tự học, chấm điểm skill, nhịp trợ lý, loop, nhắc hẹn |
| Model cho việc phụ | model nhỏ của hãng | không có việc phụ | model mặc định của gói, tức loại đắt nhất |

Lấy một ngày có 10 câu hỏi số liệu (ước). App gốc tốn cỡ 0,1 đến 0,3 triệu token. Naota tốn cỡ 1,2 đến 2 triệu cho
chat, thêm 0,2 đến 0,3 triệu cho gợi ý, thêm 0,5 đến 2 triệu cho ba bốn mẻ tự học. Cộng lại là gấp chừng 10 lần
hoặc hơn. Ngày đo thật D10 còn cho thấy một mình tự học đã có thể chạm 12,5 triệu.

Nói cho công bằng: Naota làm được những việc app gốc không làm, như nối POS, Zalo, lịch, và chạy nền. Cái sai không
nằm ở chỗ Naota tốn hơn. Cái sai là câu "doanh thu hôm nay bao nhiêu" và việc sửa nguyên một repo lại tốn ngang nhau.

## 4. Bảy gốc rễ của chuyện tốn token

**N1. Tự học bật sẵn, nổ dày, chạy đắt, và trần không chặn được tiền.**
- Giá trị mặc định là `enabled: True, mode: auto` (`server/learn.py:425-427`). Lượt chat nào không quá vụn vặt cũng
  được đưa vào hàng (`server/main.py:18646`).
- Mẻ nổ khi gom đủ 3 lượt, hoặc 10 phút sau lượt cuối, hoặc 3 phút nếu lượt đó "đậm" (`server/learn.py:633-647`).
  Chính mốc 10 phút đẻ ra cảnh người dùng ngồi yên mà hạn mức vẫn tụt.
- Mỗi mẻ mở một phiên `claude` agentic mới. Phiên này mang nguyên `build_system_prompt` bản không ổn định
  (`server/learn.py:1134-1142`), cộng digest tới 24.000 ký tự, chỉ mục nhớ tới 16.000, chỉ mục wiki tới 20.000. Nếu
  có skill được đề xuất thì mở thêm phiên thứ hai để phản biện (`server/learn.py:1858-1867`).
- Hai trần `fork_day 40` và `token_day 15M` chỉ được kiểm SAU khi phiên đã chạy xong. Chạm trần thì cũng chỉ hạ
  phần ghi file xuống chạy thử (`server/learn.py:506-518`, `1846` so với `1875`). `docs/22-tu-hoc.md:178-180` cũng
  xác nhận phần phân tích lúc nào cũng chạy.

**N2. Mỗi vòng gọi trên Claude Code gánh hai bộ luật chồng nhau.** Lớp thứ nhất là preset `claude_code` với tool
native (D2). Lớp thứ hai là prompt Naota nối vào (`server/claude_sdk_engine.py:797-804`). Chưa hết: còn
`setting_sources` user, project, local và các MCP có sẵn trên máy khi ở mức Toàn quyền
(`server/claude_sdk_engine.py:887`, `server/main.py:5245`). Máy của chủ repo từng đo ra 85 MCP
(`docs/dev/2026-10-toc-do-luot-chat-spec.md`). Skill cũng bị kê hai lần: một bản mirror `.claude/skills` để Claude
Code tự đọc, và một khối router trong prompt.

**N3. Giả định "gói thuê bao không tính tiền theo token" ở ba chỗ.**
- `server/main.py:19031-19035`: vì giả định này, engine thuê bao được giữ nguyên CLAUDE.md. Mức Tối ưu chỉ thay
  chỉ mục nhớ và danh sách skill.
- `server/aux_engine.py:188-190`: model việc nền để rỗng theo mặc định, tức rơi về model mặc định của `claude`.
  Phanh ngân sách cũng bỏ qua gói thuê bao.
- `server/compaction.py:84-105`: mạch Claude Code và Codex chỉ xoay khi lượt trước vượt 1.000.000 token.

**N4. Việc nền nào cũng là phiên nguội.** Cả nhắc hẹn, việc Kanban, loop lẫn bước workflow đều gọi
`build_system_prompt(brain)` ở bản kèm đồng hồ và mức dùng (`server/reminders.py:1144-1153`,
`server/tasks.py:759-768`, `server/self_improve.py:845-892`). Thế nên mỗi lần chạy phải ghi lại cache cho cả khoảng 60.000 token trước khi vòng
tool kịp bắt đầu. Bản vá lỗi #975 mới chỉ phủ làn chat.

**N5. Lệnh gọi chỉ-cần-chữ vẫn mang nguyên bộ đồ nghề.** Nhóm này gồm gợi ý câu tiếp theo (bật sẵn từ 07/11/2026,
`server/next_prompt.py:43`), người phán xử, phân loại sự cố, huấn luyện thói quen, nhịp trợ lý. Tất cả đi qua
`_reply_policy_sandbox_engine` (`server/main.py:2405-2418`). Ở đó vẫn có preset `claude_code`, kèm một danh sách cấm
chừng 19 tool theo tên. Nó không dùng `["*"]`, dù đường tắt đã cho thấy cách đó hạ được từ 27.665 xuống 183 token.

**N6. Mạch dài và mồi lại nặng.** Mốc xoay 1 triệu token đồng nghĩa với việc thực tế không bao giờ xoay. Sau một
lượt đường tắt, mạch native bị xoá, và lượt kế phải mồi lại transcript với trần 300.000 ký tự
(`server/main.py:19140`, `server/compaction.py:30`). Nghỉ lâu hơn thời gian sống của cache (1 giờ trên gói) thì lượt
kế phải ghi lại cache cho cả mạch.

**N7. Prompt trùng lặp và dễ vỡ cache.** Khối kênh dài 8.195 ký tự tiếng Việt, nhắc lại nhiều luật CLAUDE.md đã có
(không hứa suông, luật lịch, luật trình bày). Chỉ mục nhớ được nạp tới 20.000 ký tự ở mỗi lượt
(`server/main.py:816`). Ở mức mặc định Siêu tiết kiệm, prompt biên dịch cho engine thuê bao đặt dòng giờ tính theo
phút ngay sau Core Contract (`server/context_compiler.py:523-526`), tức nằm TRƯỚC CLAUDE.md. Nếu đa số lượt đi qua
nhánh này thì bản vá #975 mất tác dụng đúng ở mức mặc định. Điểm này còn cần một phép đo để xác nhận (mục 9).

## 5. Thiết kế "Naota Nhẹ"

### 5.1 Bốn điều phải giữ

1. **Hạn mức là tiền.** Quyết định tiết kiệm nào áp cho API key thì cũng áp y nguyên cho gói thuê bao.
2. **Trả theo những gì lượt cần, không trả theo những gì Naota đang có.** Có thêm skill, thêm MCP hay thêm ghi nhớ
   thì lượt "doanh thu hôm nay" cũng không được đắt lên.
3. **Việc nền không được tiêu hơn chủ.** Phải có ngân sách ngày, phải dùng model rẻ, và trần phải chặn TRƯỚC lúc gọi
   model.
4. **Leo thang chứ không đoán sai.** Làn nhẹ không kham nổi thì leo lên làn đầy đủ ngay trong lượt. Không bao giờ
   trả lời thiếu chỉ vì muốn tiết kiệm.

### 5.2 Điểm hạn mức: một đơn vị chi phí cho cả gói thuê bao

Đề xuất thêm hàm `usage_parsers.quota_points(event)`. Cách tính: token vào mới nhân 1, ghi cache nhân 1,25 (cache
1 giờ thì nhân 2), đọc cache nhân 0,1, token ra nhân 5. Rồi nhân tiếp hệ số model, lấy theo tỉ lệ giá trong
`usage_pricing.json` (hiện là Haiku 1, Sonnet 2 đến 3, Opus 5, Fable 10). Hãng không công bố công thức, nên đây là
mô hình dè dặt. Các hệ số nằm trong cấu hình, và được chỉnh lại theo `rate_limit_event` mà `plan_limits.py` vốn đã
thu.

Ba chỗ nêu ở N3 sẽ hỏi điểm hạn mức, thay cho câu hỏi "đây có phải API key không".

### 5.3 Ba làn thực thi cho engine thuê bao (phần đột phá)

Ý chính: bảy engine API của Naota vốn đã rất gọn, chỉ có nhân luật nhỏ cộng 5 tool lazy của hub, chạy 500 vòng.
Engine thuê bao tốn là vì lúc nào nó cũng khoác cả bộ Claude Code hay Codex. Vậy hãy cho gói thuê bao chạy giống
engine API, nhưng vẫn qua binary `claude` (vẫn là đường chính chủ, không chạm tới token đăng nhập). Chỉ khoác bộ
đầy đủ khi thật sự cần.

| Làn | Dùng khi | Gửi gì mỗi vòng | Cố định mỗi vòng (ước) |
|---|---|---|---|
| L0 Tức thì | lời chào, câu hỏi kiến thức, không cần dữ liệu | một capsule, không tool (có sẵn: `_claude_sub_stream(tiet_kiem=True)`) | 0,5 đến 1,5 nghìn |
| L1 Nhẹ | hỏi số liệu, lịch, Zalo, đọc ghi file trong brain, đặt nhắc hẹn, giao việc; tức phần lớn việc của một trợ lý kinh doanh | nhân luật (mục 5.6) và tool hub: `naota_search_tools`, `naota_run_tool`, ba tool file | 4 đến 6 nghìn |
| L2 Đầy đủ | chạy lệnh máy, sửa code, trang Coding, skill cần Bash, sub-agent | giống hôm nay, sau khi đã gọt theo mục 5.6 | 40 đến 45 nghìn |

**L1 trên gói Claude Code** ghép từ những thứ SDK đã có (`claude-agent-sdk` 0.2.116):
- `system_prompt` trần, truyền qua file (đã có `_raw_prompt_through_file`, nay ở `server/engine_streams.py`);
- `tools=[]`; SDK dịch thành `--tools ""`, tắt hẳn tool native nên không còn schema nào của chúng;
- `mcp_servers` chỉ chứa hub, kèm `X-Naota-Vault` để hub phát tool file. Đây đúng là cách
  `_claude_sub_stream_tools` đang làm cho bot (cũng ở `server/engine_streams.py`). Thêm `strict_mcp_config`, và
  không nạp `setting_sources`;
- bọc `_options` từ phía ngoài như `_raw_prompt_through_file`, không sửa `claude_sdk_engine.py` (file này bị ghim
  bởi bằng chứng kiểm định native).

**L1 trên gói ChatGPT** dùng đường `engine.responses_with_mcp` đang chạy cho bot chuyên trách (định nghĩa ở
`server/engine.py`, gọi từ `server/bot_tool_turns.py`), thay vì mở Codex CLI.

**Chọn làn và leo thang:**
- Trước lượt, chọn bằng mã, không gọi model. Bộ phân loại của đường tắt (`server/fast_path_runtime.py`) quyết L0.
  Phiên Coding, tệp đính kèm cần xử lý bằng lệnh, hay skill khai cần Bash thì vào thẳng L2. Mọi trường hợp còn lại
  vào L1.
- Trong lượt, L1 có thêm đúng một tool nhỏ là `naota_escalate(reason)`. Model gọi nó khi cần shell hay cần sửa code.
  Cổng sẽ dừng vòng L1 và chạy lại lượt ở L2. Lượt mới được mồi bằng transcript, kèm danh sách tool hub đã gọi trong
  lượt (lấy từ nhật ký hub), để hành động ra ngoài không bị làm hai lần.
- Làn bám theo hội thoại và chỉ đi lên. Hội thoại nào đã lên L2 thì ở lại L2 tới khi nghỉ quá thời gian sống của
  cache. Lúc ấy cache đằng nào cũng nguội, nên lượt kế được xét lại từ đầu.
- Mỗi làn có mạch native riêng, vì system prompt của mạch Claude Code đông cứng từ lượt đầu (xem
  `server/context_compiler.py:113-118`). Khi đổi làn, mạch mới được mồi từ SQLite bằng `compaction.bootstrap_prompt`
  với trần nhỏ (bản tóm tắt cộng 6 tin gần nhất), không dùng trần 300.000 ký tự.
- Người dùng lúc nào cũng có nút ghim "Đầy đủ" cho từng hội thoại. Dưới câu trả lời có một dòng nhỏ ghi làn vừa
  chạy.

Rủi ro lớn nhất: L1 mất 29.000 ký tự luật của CLAUDE.md, nên hành vi có thể lệch. Có ba cách đỡ: luật giao đúng lúc
ở mục 5.6, canary có sẵn (`allocation_basis_points`), và Quality Gate đang chạy ở chế độ quan sát.

### 5.4 Mỗi việc nền có một ngân sách

1. **Lệnh gọi chỉ-cần-chữ chạy trần.** `_reply_policy_sandbox_engine` chuyển sang prompt trần cộng `tools=[]`
   (hoặc `disallowed_tools=["*"]`). Áp cho gợi ý câu tiếp theo, người phán xử, phân loại sự cố, huấn luyện thói
   quen, nhịp trợ lý, và viết lại lời đọc. Mỗi lần giảm từ cỡ 20.000 đến 28.000 token xuống dưới 1.000.
2. **Model việc nền mặc định là model rẻ nhất của chính gói đó**, thay cho chuỗi rỗng: `haiku` với gói Claude, model
   mini với gói ChatGPT. Ai đã tự chọn thì giữ lựa chọn đó. Việc người dùng tự hẹn ở mức Toàn quyền (nhắc hẹn làm
   việc, loop) vẫn chọn model riêng cho từng việc được.
3. **Tự học đổi nhịp và đổi cách chạy:**
   - nhịp: gom theo phiên; nổ khi brain đã yên 30 phút và có ít nhất 4 lượt đáng học; mỗi ngày tối đa 4 mẻ. Câu
     "ghi nhớ giúp" vẫn được học ngay như trước;
   - cách chạy: chỉ một lượt chữ, bỏ vòng đi đọc file. Digest và hai chỉ mục vốn đã được nhét sẵn vào prompt
     (`server/learn.py:674-688`, `809`, `928`). Thiếu gì thì mã Python tra bằng `memory_index` trước khi gọi model;
   - trần ngày được kiểm TRƯỚC lúc gọi model. Chạm trần thì bỏ mẻ, không chạy thử;
   - kỳ vọng mỗi mẻ cỡ 25.000 đến 35.000 token trên model rẻ, cả ngày dưới 150.000. Đem so với 12,5 triệu ở D10.
4. **Ngân sách nền theo ngày, đếm bằng điểm hạn mức.** Mặc định, việc Naota tự khởi (tự học, chấm skill, nhịp trợ
   lý, gợi ý) không được quá 15% số điểm đã tiêu trong ngày, và không được quá một trần tuyệt đối. Chạm trần thì
   việc tự khởi nghỉ tới hôm sau. Việc người dùng tự hẹn vẫn chạy, nhưng có báo lên chuông. Trang Mức dùng thêm thẻ
   "Nền hôm nay: X điểm trên Y".
5. **Việc nền dựng prompt ổn định** (`stable=True`, đồng hồ chuyển vào tin nhắn) và mặc định chạy ở L1. Chỉ loop
   hay việc Kanban khai cần lệnh máy mới lên L2.
6. **Gợi ý câu tiếp theo:** vẫn bật nếu có key nhanh (Groq) hoặc đường trần ở trên đã được áp. Không bao giờ mở
   một phiên `claude` đầy đủ chỉ để gợi ý nữa.

### 5.5 Giữ cho mạch chat gọn

- Xoay mạch theo KÍCH THƯỚC NGỮ CẢNH của vòng đầu trong lượt, lấy từ usage của vòng đó chứ không lấy tổng mọi vòng.
  Mốc đề xuất là 120.000 token, thay cho tổng 1.000.000.
- **Luật cache nguội:** nếu lượt tới khi cache đã hết hạn (1 giờ trên gói, 5 phút với API key) và mạch dài quá
  40.000 token, thì mở mạch mới từ bản tóm tắt cộng 6 tin gần nhất. Hiện nay, ghi lại 200.000 token cache chỉ để
  nói tiếp một câu là khoản lãng phí nặng nhất.
- Lượt L0 thôi xoá mạch native. Câu hỏi và câu đáp của nó được gói thành một dòng ghi chú, đặt ở đầu tin nhắn kế.
- Kết quả tool qua hub bị giới hạn số ký tự theo làn, và trả kèm `result_view`. Phần dài được cất vào evidence store
  (có sẵn, `server/evidence_store.py`). Khi cần, model lấy thêm bằng một lần gọi.

### 5.6 Prompt ăn kiêng: dùng chung cho L1 và L2

- **Luật giao đúng lúc.** Luật nào chỉ dính tới một nhóm tool thì gửi kèm KẾT QUẢ của lần gọi tool đó đầu tiên trong
  mạch, không để trong system prompt. Chẳng hạn: luật "đủ điều kiện mới tạo lịch" đi cùng `naota_schedule`, luật
  Zalo đi cùng `zalo_*`, luật plugin đi cùng `naota_plugin`. Mọi lần gọi tool đều phải qua hub, nên chỉ cần một bảng
  `tool hoặc nhóm tool -> đoạn luật` và thêm một dòng mã ở `_handle_one`.
- **Nhân luật cho L1** dài cỡ 6.000 ký tự, gồm: danh tính, không bịa số liệu, hai lối đúng khi gặp việc dài, cách
  trình bày theo kênh, ngôn ngữ, xưng hô. Viết bằng tiếng Anh, vì D8 và chú thích trong `test_prompt_budget.py` cho
  thấy tiếng Anh tốn ít token hơn. Thêm trần cho phần này vào `tests/python/test_prompt_budget.py`.
- **Khối kênh** bỏ những luật đã có trong CLAUDE.md, chỉ giữ dữ kiện riêng của kênh. Mục tiêu là từ 8.195 xuống
  dưới 2.500 ký tự.
- **Bộ nhớ:** luôn nạp hồ sơ, cộng thêm tối đa 6 ghi nhớ tra theo câu hỏi (Phase 8 đã làm phần này). Đặt chúng ở
  cuối prompt hoặc trong tin nhắn cho khỏi vỡ cache. Bật sẵn cho engine thuê bao.
- **Skill:** chỉ một danh sách. Ở L2 trên Claude Code thì dùng danh sách native và bỏ khối router. Ở L1 thì dùng
  `naota_use_skill`, với mô tả không nhúng danh sách skill.
- **`naota_search_tools`:** kết quả chỉ gồm tên, một dòng mô tả và các tham số bắt buộc. Schema đầy đủ chỉ dành cho
  2 tool xếp đầu. Mô tả của chính tool này thôi kể từng plugin nội bộ, chỉ đếm theo nhóm (D13).
- **Dòng giờ theo phút** ra khỏi đầu prompt biên dịch (N7) và chuyển vào tin nhắn, giống bản vá #975.

### 5.7 Cho chủ thấy được

- Dưới mỗi câu trả lời có một dòng: làn đã chạy, số vòng, token mới và token đọc cache tách riêng (dùng khung
  `_ctx_frame` có sẵn).
- Trang Mức dùng chia hai phần: "phần của bạn" (câu hỏi, lịch sử, kết quả tool) và "phần của Naota" (luật, tool,
  việc nền). Phần nền vượt ngân sách thì cảnh báo.
- Việc nền nào cũng ghi `execution` vào `usage-events.jsonl` (trường này có sẵn). Nhờ vậy bảng "cái gì ăn hạn mức"
  gọi được tên từng thứ: tự học, gợi ý, loop nào, nhắc hẹn nào.

## 6. Kỳ vọng sau khi làm (ước, phải qua cổng đo ở mục 9)

| Thứ | Hôm nay | Sau | Giảm |
|---|---|---|---|
| Phần cố định mỗi vòng ở lượt hỏi số liệu (L1) | 57.000 đến 66.000 | 4.000 đến 6.000 | 10 đến 15 lần |
| Trọn một lượt hỏi số liệu 3 vòng | cỡ 180.000 đến 200.000 | cỡ 15.000 đến 25.000 | 8 đến 12 lần |
| Lệnh gọi chỉ-cần-chữ (gợi ý, phán xử) | 20.000 đến 28.000 | dưới 1.000 | trên 20 lần |
| Tự học trong một ngày | lên tới 12,5 triệu (đo) | dưới 150.000, chạy model rẻ | trên 50 lần |
| Việc nền mở phiên nguội | mỗi lần ghi cache cỡ 60.000 | 4.000 đến 6.000 (L1) | 10 lần |
| Lượt đầy đủ ở L2 | 57.000 đến 66.000 | 40.000 đến 45.000 | cỡ 30% |
| Nói tiếp sau hơn 1 giờ nghỉ, mạch 200.000 token | ghi lại 200.000 | cỡ 10.000 | 20 lần |

## 7. Các pha làm

Pha nào cũng chia thành các PR nhỏ. Mỗi PR có một mảnh `changelog.d/`, có test, và ghi số đo trước với sau vào mô tả
PR.

**Pha 0: cắt phần lãng phí thuần tuý, không đổi hành vi (làm ngay).**
- P0.1 Cho lệnh gọi chỉ-cần-chữ chạy trần (mục 5.4.1). File: `server/main.py`, chỗ `_reply_policy_sandbox_engine`.
- P0.2 Trần tự học chặn trước lúc gọi model; đếm mẻ khi mở phiên, không đếm khi commit (`server/learn.py`).
- P0.3 Việc nền dựng prompt ổn định (`server/reminders.py`, `server/tasks.py`, `server/self_improve.py`,
  `server/learn.py`, và bước workflow ở `server/main.py:12231`).
- P0.4 Đưa dòng giờ ra khỏi đầu prompt biên dịch của engine thuê bao, có test so prompt của hai phiên liền nhau.
- P0.5 Ghi tên việc nền vào usage event để các pha sau đo được.

**Pha 1: việc nền có ngân sách.** Gồm điểm hạn mức (5.2), model nền mặc định rẻ (5.4.2), tự học một lượt chữ với nhịp
mới (5.4.3), ngân sách nền theo ngày và thẻ trên trang Mức dùng (5.4.4). Chủ repo cần chốt ba mặc định ở mục 8.

**Pha 2: làn L1 cho gói Claude Code.** Chạy canary theo `allocation_basis_points`, mở đầu bằng hội thoại mới trên
dashboard. Chất lượng đo bằng Quality Gate và bằng tỉ lệ leo thang. Rồi mới tới Telegram, Zalo, sau cùng là việc nền.

**Pha 3: L1 cho gói ChatGPT, giữ mạch gọn (5.5).**

**Pha 4: prompt ăn kiêng (5.6).** Làm luật giao đúng lúc trước, kế đó gọt khối kênh, cuối cùng là CLAUDE.md.

Thứ tự này cho phần chắc ăn, ít rủi ro đi trước. Chỉ riêng Pha 0 và Pha 1 đã xử lý các nguyên nhân khớp nhất với lời
phàn nàn (N1, N4, N5), mà chưa chạm tới chất lượng câu trả lời.

## 8. Việc cần chủ repo quyết (đã trả lời 10/11/2026, xem mục 0)

1. Model việc nền mặc định: **đã chốt** chế độ Tự động, hai bậc, chọn theo danh sách của nhà cung cấp.
2. Nhịp tự học: **đã chốt** không có trần ngày. Mẻ chỉ khởi từ lượt chat của chủ tới sau ít nhất 15 phút yên lặng
   (hoặc sau 120 phút chat liền), không có đồng hồ tự nổ.
3. Gợi ý câu tiếp theo: **vẫn bật**, nay đã chạy trần và dùng model nhẹ.
4. Lấy làn L1 làm mặc định: **không làm**, vì bớt luật của lượt chat có thể làm câu trả lời kém đi.

## 9. Chỗ chưa chắc và cách đo lại

- **Đọc cache bị trừ vào hạn mức gói bao nhiêu:** chưa có nguồn chính thức. Cách đo: chạy một kịch bản cố định trước
  và sau mỗi pha, rồi so thanh hạn mức `rate_limit_event` (`server/plan_limits.py`).
- **`--tools ""` đi cùng MCP trên bản `claude` người dùng đang cài:** D1 đã cho thấy `disallowed_tools=["*"]` gỡ
  sạch schema. Vẫn cần đo lại một lượt L1 thật (kỳ vọng vòng đầu dưới 6.000 token vào) rồi mới mở canary.
- **Có thật là đa số lượt Claude Code dùng prompt biên dịch không (N7):** đếm sự kiện `context_sources.*` trong
  `runtime.db` trên một máy thật. Đồng thời so `cache_creation_input_tokens` của dòng assistant đầu tiên giữa hai
  phiên liền nhau, như issue #975 đã làm.
- **Chất lượng ở L1:** đã có bộ câu hỏi vàng tổng hợp cho Phase 5 tới 8. Thêm 30 câu việc kinh doanh thật (POS,
  lịch, Zalo, nhắc hẹn), rồi chấm tỉ lệ leo thang và tỉ lệ trả lời sai làn.
- **Codex CLI:** phần cố định của riêng nó chưa được đo; D9 chỉ cho con số tổng. Cần một phép đo kiểu D1 và D2 cho
  `codex`.

## 10. Việc chủ làm được ngay hôm nay, chưa cần bản mới

1. **Models, khối Model việc nền:** chọn một model rẻ, như Haiku trên gói Claude, hoặc một key Groq, DeepSeek,
   OpenRouter free. Đây là lời đáp cho câu hỏi "chạy việc nền bằng mô hình nào cho đỡ tốn".
2. **Tự học:** tắt đi, hoặc bỏ chế độ Tự ghi nếu không cần. Có bản Pha 1 rồi thì bật lại.
3. **Gợi ý câu tiếp theo** (menu "+" trong ô chat): không có key Groq thì tắt.
4. **Việc mới thì mở khung chat mới.** Trên gói thuê bao, mạch dài là thứ đắt nhất, mà hiện Naota chưa tự xoay.
5. **Loop và nhắc hẹn làm việc:** giãn nhịp ra. Việc chỉ cần canh một trang web thì dùng `naota_watch` (không gọi
   model).
6. Mở trang Cài đặt, Mức dùng, xem cột "Nền (loop/lịch)" để biết phần nền đang chiếm bao nhiêu.
