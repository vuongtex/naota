"""Starter files of the brain's own wiki, written once into each brain and never again.

Two kinds of file are planted, and only where they do not exist yet:

- the vault rules, saved twice at the brain root as CLAUDE.md and AGENTS.md, because Claude Code
  reads the first and Codex reads the second without being told;
- four wiki navigation pages (index, log, _open-questions, _session-handoff).

After that first write the files belong to the owner and the AI, who keep extending them, so an
app update must leave them alone. That is the whole reason every write here checks for the file
first.

What this module does NOT carry: the built-in skills (naota-builder, ingest-source, query-wiki,
lint-wiki) and the self-improvement loop. Those ship with the app from <project>/.claude/skills
and <project>/system/loops, and server/system_sync.py copies them into each brain with a manifest
that tracks versions and keeps the owner's edits.

The rule "clarify an unclear request before acting" lives in CLAUDE.md, the system prompt, where
it costs little and is read on every turn.
"""

from __future__ import annotations

import sys
from pathlib import Path

# The vault rules, the same text for every trade: no sales or marketing folders and no Bullet
# Journal, only the growing-wiki method, three rules against made-up facts, three operations and
# the hand-off note. Topic folders appear later, out of the owner's own sources.
_VAULT_SCHEMA = """# Vault Schema - bộ não thứ hai của Naota

> AI làm việc trong vault này đọc file này TRƯỚC. Vault là một **wiki tích luỹ (compounding)**:
> tri thức chưng cất MỘT LẦN từ nguồn rồi được giữ sống, không RAG lại mỗi câu hỏi. Vault lớn
> dần theo người dùng; nhóm chủ đề tự hình thành từ nội dung thật.

## 1. Năm lớp và quyền sửa

| Lớp | Thư mục | Ai được sửa | Ghi chú |
|---|---|---|---|
| Nguồn thô | `sources/` | Người dùng | AI chỉ đọc, KHÔNG sửa nội dung (được đổi tên, thêm frontmatter). Source of truth. |
| Wiki | `wiki/` | AI | AI tự tạo, cập nhật, gộp, lưu trữ. Người dùng đọc và định hướng. |
| Quy ước | `CLAUDE.md` / `AGENTS.md` | Người dùng và AI | Luật của vault; sửa khi cách làm đổi. |
| Bộ nhớ | `memory/` | AI | Trí nhớ lâu dài về người dùng: facts, chỉ mục MEMORY.md, conversations. |
| Vận hành | `agents/`, `workflows/`, `skills/` (bản sao của `.claude/skills`) | AI và người dùng | Agent, workflow và kỹ năng. |

Dòng chảy: Sources -> (INGEST) -> Wiki. Tri thức CỘNG DỒN, không khám phá lại.

## 2. Tên trang và wikilink
- Trang wiki mang tên khái niệm (vd `Nguyên Lý Pareto.md`). Nối trang bằng `[[Tên Wiki]]`.
- Hai thư mục có trang trùng tên thì ghi đường dẫn `[[nhóm/Tên]]`. Hai thực thể trùng tên thì hỏi người dùng trước khi tạo trang mới.
- Trong chat, dùng `[[wikilink]]` để người dùng bấm mở.

## 3. Ba luật giữ wiki đúng và có thật (BẮT BUỘC)
1. **Nguồn ghi ngay trong bài.** Khẳng định cụ thể (con số, quy trình, framework, câu trích) phải có `[[Nguồn]]` cuối câu hoặc đoạn. Không nguồn là đáng ngờ, dễ thành bịa.
2. **Tách điều muốn với điều đang có.** Câu về tương lai hay mong muốn ghi rõ "mục tiêu/kế hoạch". Câu về hiện trạng đo được ghi "thực tế tính đến [thời điểm]". Chưa chắc thì chép nguyên văn kèm "(cần xác minh)", không viết thành khẳng định.
3. **Mâu thuẫn thì ghi lại, không chép đè.** Nguồn mới nói ngược wiki cũ thì KHÔNG xoá phần cũ. Thêm mục `## Mâu thuẫn` (cả hai ý, mỗi ý kèm nguồn) và thêm một dòng vào `wiki/_open-questions.md`. Người dùng chốt.

## 4. Ba việc chính
### INGEST - tiêu hoá một nguồn
Xem frontmatter nguồn: `status: processed` thì DỪNG, hỏi có làm lại không; `unprocessed` hoặc chưa có thì làm.
- Nguồn dài (khoảng 10.000 dòng trở lên, sách, transcript) đọc 3 lượt: (1) lướt, lập mục lục theo dòng, (2) đọc kỹ từng đoạn khoảng 1.000-1.500 dòng, viết wiki ngay sau mỗi đoạn (không nén cả file một lần), (3) tự hỏi 5 câu kiểm độ phủ, thiếu thì đọc bổ sung.
- Trình tự: đọc (cả ảnh nếu có) -> tóm 3-5 ý -> rút insight, framework -> chọn trang wiki tạo mới, cập nhật hay gộp -> viết wiki (mỗi trang một ý, có `[[...]]` trỏ ngược) -> cập nhật `wiki/index.md` -> đặt nguồn `status: processed` và `wiki_links` -> thêm mục vào `wiki/log.md` -> có việc cần làm thì đề xuất task (không tự thêm). Báo lại ngắn.

### QUERY - trả lời câu hỏi
Tìm bằng tool `naota_wiki` (op=search, rồi op=read đúng đoạn hay mục; op=map để xem toàn cảnh), không đọc cả file. Không có tool này thì đi `wiki/index.md` -> trang liên quan -> `sources/`. Vẫn thiếu thì ghi vào `wiki/_open-questions.md`. Trả lời có `[[citation]]`. Câu trả lời đáng dùng lại thì đề xuất lưu thành trang wiki mới (tích luỹ).

### LINT - khám định kỳ (chỉ đưa ra CHECKLIST, KHÔNG tự sửa hàng loạt)
Rà `wiki/`: mâu thuẫn, thông tin cũ, trang mồ côi (không trang nào trỏ tới), khái niệm chưa có trang riêng, `[[link]]` gãy, trang trùng nên gộp, mảng mỏng cần thêm nguồn, câu hỏi mở để lâu. Báo cáo -> người dùng chọn từng mục để sửa.

## 5. Các trang điều hướng
- `wiki/index.md` - danh mục nội dung (link và một dòng mô tả), cập nhật mỗi lần INGEST. QUERY dùng `naota_wiki` trước; chỉ đọc file này khi không có tool đó.
- `wiki/log.md` - nhật ký theo thời gian, chỉ ghi thêm, mỗi mục mở đầu bằng `## [YYYY-MM-DD] loại | tiêu đề`.
- `wiki/_open-questions.md` - câu hỏi wiki chưa trả lời đủ.
- `wiki/_session-handoff.md` - trạng thái phiên đang làm, để ĐỔI MODEL HAY AI (Claude <-> Codex...) không đứt mạch. Ghi: mục tiêu, đã xong, đang làm, quyết định, chưa xác minh, bước tiếp, file liên quan. Xong thì đặt `status: clear`. AI nhận bàn giao đọc: file quy ước này -> handoff -> file được nhắc tới.

## 6. Frontmatter
Wiki: `type: wiki`, `status: active|draft|archived`, `tags: [wiki, <nhóm>]`, `created`, `updated`, `source: [[...]]`.
Nguồn: `type: source`, `source_kind: article|book|podcast|video|own-note|screenshot|chat`, `status: unprocessed|processed`, `created`, `processed_at`, `wiki_links: [...]`, `url`.

## 7. Danh mục năng lực
- `Naota/index.md` - danh mục MỌI năng lực (agents, skills, workflows, loops, lịch), tự sinh từ file (không sửa tay). Đọc để biết Naota đang có gì, và đọc TRƯỚC khi tạo năng lực mới để khỏi trùng. Đi song song với `wiki/index.md` (tri thức).

## 8. Lớn lên theo người dùng
- Nhóm chủ đề trong `wiki/` mọc DẦN theo nguồn thật (chủ đề đủ dày mới tách thư mục con), không chia sẵn theo ngành.
- Cần khung dựng sẵn (vd Bullet Journal, nghiên cứu, đọc sách) thì người dùng tự áp "gói mẫu"; vault mới không cài sẵn.
- Viết bằng ngôn ngữ ghi trong khối `# === NGÔN NGỮ ===` của prompt (mặc định tiếng Việt); code, tag và tên khoá frontmatter luôn bằng tiếng Anh. Giọng thực tế, ngắn gọn. KHÔNG dùng ký tự em dash.
"""

_WIKI_INDEX = """# Wiki Index

Catalog nội dung wiki (cập nhật mỗi lần INGEST). Đọc file này trước khi trả lời câu hỏi.

_(Chưa có trang wiki nào. Thả source vào `sources/` rồi bảo Naota "tiêu hoá giúp tôi" để bắt đầu tích luỹ tri thức.)_
"""

_WIKI_LOG = """# Wiki Log

Nhật ký thời gian (append-only). Mỗi entry: `## [YYYY-MM-DD] loại | tiêu đề` (loại: init/ingest/update/query/lint/migrate).
"""

_OPEN_QUESTIONS = """# Open Questions

Câu hỏi wiki chưa trả lời đủ. Format mỗi dòng:
- [ ] (YYYY-MM-DD) [[Chủ đề]]: câu hỏi/khoảng trống - status: open
"""

_SESSION_HANDOFF = """---
type: session-handoff
status: clear
updated:
---

# Session Handoff

Trạng thái phiên hiện hành để chuyển giữa các AI/model mà không mất mạch. Cập nhật khi chuẩn bị đổi model hoặc dừng giữa việc dài.

- **Mục tiêu:**
- **Đã hoàn thành:**
- **Đang làm:**
- **Quyết định đã chốt:**
- **Chưa xác minh:**
- **Bước tiếp theo:**
- **File liên quan:**
"""


# Root files that both receive the vault rules: Claude Code reads one, Codex the other.
_SCHEMA_FILES = ('CLAUDE.md', 'AGENTS.md')

# Wiki navigation pages with their Vietnamese starter text; brain_seed_i18n.chon swaps in the
# brain's language at write time.
_NAVIGATION = (
    ('index.md', _WIKI_INDEX),
    ('log.md', _WIKI_LOG),
    ('_open-questions.md', _OPEN_QUESTIONS),
    ('_session-handoff.md', _SESSION_HANDOFF),
)


def _in_brain_language(content: str) -> str:
    # Imported on use: a top-level import here would close an import cycle at load time.
    import brain_seed_i18n

    return brain_seed_i18n.chon(content)


def _plant(target: Path, text: str, tag: str, created: list, *, translate=None, mkdir=False):
    """Write ``text`` to ``target`` unless the file is already there, then record ``tag``.

    Nothing is ever overwritten. An error is printed and swallowed, so one stubborn file does not
    stop the remaining ones from being planted.
    """
    try:
        if target.exists():
            return
        if mkdir:
            target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(translate(text) if translate else text, encoding='utf-8')
        created.append(tag)
    except Exception as exc:
        print(f'[brain pattern {target.name}] {exc}', file=sys.stderr)


def ensure_brain_pattern(root: str, wiki_dir: str = '') -> dict:
    """Plant whatever part of the wiki starter set a brain is still missing.

    The vault rules go to the brain root and the navigation pages to ``wiki_dir``, the wiki folder
    the caller already resolved (say 'wiki' or '07 - Wiki'); with no ``wiki_dir`` it is
    <root>/wiki. Returns {"created": [...]} listing what was actually written.
    """
    brain = Path(root)
    wiki = Path(wiki_dir) if wiki_dir else brain / 'wiki'
    created: list = []
    for name in _SCHEMA_FILES:
        _plant(brain / name, _VAULT_SCHEMA, f'schema:{name}', created)
    for name, text in _NAVIGATION:
        _plant(wiki / name, text, f'wiki:{name}', created, translate=_in_brain_language, mkdir=True)
    return {'created': created}
