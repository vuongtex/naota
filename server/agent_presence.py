"""Đối chiếu sổ Auto của host với các file trợ lý đang thật sự nằm trong bộ não.

Mọi chỗ host xem danh sách trợ lý của một bộ não (danh sách Auto ở trang Partners, lúc cài hay gỡ
gói) đều đi qua một hàm duy nhất là `sync`. Hàm này chỉ sửa sổ sách của host, gồm ba việc:

1. Trợ lý đang `active` mà file không còn: chuyển sang `missing`, mọi cổng của khoá đó đóng lại.
2. Trợ lý đang `active` còn file: ghi lại nguồn gốc, là gói Store đã đặt file (khi file chưa bị
   sửa) hoặc để trống khi file do người dùng tự viết.
3. Trợ lý đang `missing` mà file đã quay lại: tự nhận lại khi chẳng có gì cần chủ quyết
   (`GoalStore.agent_restore`), tức là đúng gói cũ đặt lại đúng file của nó, hoặc Auto đang tắt
   và không còn mục tiêu nào mở.

Lý do (chủ báo 11/11/2026): mỗi lần gỡ rồi cài lại một gói Store, cả 17 trợ lý của gói đều rơi vào
"Auto: cần xác nhận" và chủ phải bấm từng thẻ. Câu hỏi xác nhận có để chặn một file lạ trùng tên
thừa hưởng Auto đang chạy; gói đặt lại trợ lý của chính nó, hay trợ lý tắt Auto mà không có việc
gì đang mở, không thuộc trường hợp đó."""

import sys

ORIGIN_PACK = 'pack:'


def pack_map(root: str) -> dict:
    """Trả {slug: id gói} cho các trợ lý của gói còn nguyên trong bộ não; {} khi sổ gói không đọc được."""
    try:
        import pack_content_glue

        owners = pack_content_glue.content().placed_agents(root)
    except Exception as exc:  # noqa: BLE001 - sổ gói hỏng thì danh sách Auto vẫn phải hiện
        print(f'[agent presence] pack ledger: {type(exc).__name__}: {exc}', file=sys.stderr)
        owners = {}
    return owners


def _manifest_names(packs_mod, folder, pack_id: str) -> dict:
    """Đọc manifest đầu tiên có trong thư mục gói và trả bảng tên theo ngôn ngữ."""
    manifest_path = None
    for file_name in packs_mod.MANIFEST_TEN:
        candidate = folder / file_name
        if candidate.is_file():
            manifest_path = candidate
            break
    doc = packs_mod._doc_file(manifest_path) if manifest_path else {}
    name_field = doc.get('name') if isinstance(doc, dict) else None
    return packs_mod._ngon_ngu(name_field, pack_id)


def pack_name(pack_id: str) -> str:
    """Tên gói như thẻ Store hiện, theo ngôn ngữ người đọc; không đọc được gói thì trả lại id.

    Tên lấy từ manifest chứ không từ `packs.installed()`, vì gói đang tắt có mặt ở đó mà không có
    tên, trong khi trợ lý của nó vẫn ở trong bộ não và có thể đang chờ xác nhận."""
    as_text = str(pack_id)
    try:
        import localefmt
        import packs as packs_mod

        base = packs_mod.PACKS_DIR
        folder = base / as_text
        # Chặn id kiểu "../x" trỏ ra ngoài thư mục gói.
        if base.resolve() in folder.resolve().parents:
            by_lang = _manifest_names(packs_mod, folder, as_text)
            vi_name = packs_mod._chon(by_lang, 'vi') or as_text
            return localefmt.chu(vi_name, by_lang.get('en') or vi_name)
    except Exception:  # noqa: BLE001
        pass
    return as_text


def _revive(store, root: str, agent_key, origin: str) -> bool:
    """Thử nhận lại một trợ lý `missing` vừa có file. Nhận được mà Auto đang bật thì đánh thức mục
    tiêu của nó. Trả True khi đã nhận lại."""
    revived = store.agent_restore(root, agent_key, origin=origin)
    if revived is None:
        return False
    if revived['enabled']:
        store.wake_agent_goals(root, agent_key, 'trợ lý có file trở lại')
    return True


def sync(store, root: str, slugs, packs=None) -> dict:
    """Cho sổ của bộ não `root` khớp với `slugs`, danh sách trợ lý đang có file lúc này.

    `packs` là kết quả `pack_map(root)` nếu nơi gọi đã có. Trả {"missing": [slug], "restored": [slug]}
    để nơi gọi biết có gì thay đổi. Trợ lý vừa được nhận lại mà Auto đang bật thì mục tiêu của nó
    được đánh thức, như khi chủ tự bấm "cùng trợ lý"."""
    on_disk = set()
    for slug in slugs or ():
        on_disk.add(str(slug))
    pack_of = packs if packs is not None else pack_map(root)
    known_origin = store.agent_origins(root)
    gone = []
    back = []
    for row in store.agents(root):
        agent_key, slug, status = row['agent_key'], row['slug'], row['status']
        origin = (ORIGIN_PACK + pack_of[slug]) if slug in pack_of else ''
        has_file = slug in on_disk
        if status == 'active' and not has_file:
            store.agent_mark_missing(root, agent_key)
            gone.append(slug)
        elif status == 'active':
            if known_origin.get(agent_key, '') != origin:
                store.agent_set_origin(root, agent_key, origin)
        elif status == 'missing' and has_file and _revive(store, root, agent_key, origin):
            back.append(slug)
    return {'missing': gone, 'restored': back}
