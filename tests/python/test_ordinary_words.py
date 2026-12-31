"""Ordinary words never become product names in a dictation, and real mishearings are still fixed."""

from _paths import SERVER  # noqa: F401

import nghe_sua, transcript_fix  # noqa: E401

VOCABULARY = nghe_sua.fix_vocabulary({'voice': {'hotwords': 'Canva, Pancake, Shopee'}})
AS_SAID = """mở code này xong chưa|ok group này đủ người chưa|tạo giúp anh a group.|gửi codes cho khách nhé
sửa source code.|xem lại orders.|bấm connect.|cập nhật thông tin cá nhân.|mở cloud này|chép chat id.
đọc lại clause này|quét qr code này|copy it.|file mini này|nối hai object này lại""".replace('\n', '|')
MISHEARD = {
    'bật grox lên': 'bật Groq lên',
    'nauta ơi mở báo cáo': 'Naota ơi mở báo cáo',
    'mở code x đi': 'mở Codex đi',
    'dùng open router nhé': 'dùng OpenRouter nhé',
}
failed = 0
for said in AS_SAID.split('|'):
    MISHEARD[said] = said
for said, meant in MISHEARD.items():
    got = nghe_sua.sua(said, VOCABULARY)
    ok = got == meant and nghe_sua.sua(got, VOCABULARY) == got
    failed += not ok
    print(f'{"ok   " if ok else "FAIL "}{said} -> {got}')
told = 'đừng đổi thành tên sản phẩm' in transcript_fix.REWRITE_RULES
print(('ok   ' if told else 'FAIL ') + 'the rewriting model is told the same')
hint = nghe_sua.goi_y_whisper(['Naota'])
primed = all(word in hint for word in ('group', 'code', 'voucher', 'livestream'))
primed = primed and hint.endswith('Naota.') and len(hint) <= nghe_sua.MAX_GOI_Y
print(('ok   ' if primed else 'FAIL ') + 'the ear is shown everyday English words, the own words last')
raise SystemExit(1 if failed or not told or not primed else 0)
