"""The starter kit every brain gets once: vault rules plus four wiki navigation pages.

What gets planted, and only where the file is not there yet:

- the vault rules, saved at the brain root as both CLAUDE.md (read by Claude Code) and AGENTS.md
  (read by Codex), so either engine picks them up without being told;
- the wiki's navigation pages: index, log, _open-questions and _session-handoff.

From then on these files are the owner's and the AI's to grow. An app update therefore never
writes over them, which is why every write below checks first.

Not here: the built-in skills (naota-builder, ingest-source, query-wiki, lint-wiki) and the
self-improvement loop. They travel with the app in <project>/.claude/skills and
<project>/system/loops, and server/system_sync.py copies them into each brain under a manifest
that tracks versions and preserves the owner's edits.

The "clarify an unclear request first" rule sits in CLAUDE.md, the system prompt, where it is
cheap and read on every turn.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Vault rules, identical whatever the owner's trade. There are no ready-made sales or marketing
# folders and no Bullet Journal: just the compounding-wiki method, three rules that keep facts
# honest, three core operations and the hand-off note. Topic folders grow later from real sources.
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


# Where each starter file goes. The vault rules are planted twice at the brain root because Claude
# Code looks for CLAUDE.md and Codex for AGENTS.md. The wiki pages are stored here in Vietnamese
# and switched to the brain's language as they are written (brain_seed_i18n.chon).
_ROOT_RULE_FILES = ('CLAUDE.md', 'AGENTS.md')
_WIKI_PAGES = {
    'index.md': _WIKI_INDEX,
    'log.md': _WIKI_LOG,
    '_open-questions.md': _OPEN_QUESTIONS,
    '_session-handoff.md': _SESSION_HANDOFF,
}


def _localised(content: str) -> str:
    # Imported at call time: importing brain_seed_i18n at module level closes an import cycle.
    import brain_seed_i18n

    return brain_seed_i18n.chon(content)


def _write_if_missing(path: Path, body, *, make_folder: bool = False) -> bool:
    """Create ``path`` with ``body()`` when it does not exist yet. True when a file was written.

    An existing file is never touched. A failure is reported on stderr and swallowed, so one
    stubborn file does not stop the rest of the starter set. Only the wiki folder is created on
    demand; the brain root is expected to exist already."""
    try:
        if path.exists():
            return False
        if make_folder:
            path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body(), encoding='utf-8')
        return True
    except Exception as exc:
        print(f'[brain pattern {path.name}] {exc}', file=sys.stderr)
        return False


def ensure_brain_pattern(root: str, wiki_dir: str = '') -> dict:
    """Give a brain whichever starter files it is still missing.

    The rules files land in the brain root; the navigation pages land in ``wiki_dir``, the wiki
    folder the caller already worked out (for example 'wiki' or '07 - Wiki'), or <root>/wiki when
    none is given. Returns {"created": [...]} naming only what was actually written, as
    "schema:<file>" or "wiki:<file>".
    """
    brain = Path(root)
    wiki = Path(wiki_dir) if wiki_dir else brain / 'wiki'
    created: list = []
    for name in _ROOT_RULE_FILES:
        if _write_if_missing(brain / name, lambda: _VAULT_SCHEMA):
            created.append(f'schema:{name}')
    for name, text in _WIKI_PAGES.items():
        if _write_if_missing(wiki / name, lambda text=text: _localised(text), make_folder=True):
            created.append(f'wiki:{name}')
    return {'created': created}
