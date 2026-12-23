"""Brains with a work ledger for the Office page tests (test_office.py, test_office_ledger_cost.py).

`small_brain` holds every awkward shape at once: a clock set back, runs of the same second, loops
logged at the same minute as reminders, a page watch with no reminder, more than 400 runs in one day,
more than 30 days, days without a run, every status, damaged lines. The answers the page gave for it
before it stopped going through the whole ledger are kept in fixtures/office_ledger_answers.json.
The lines are written here by hand, never by work_log, so both sides are checked against the file.
"""

import json
import random
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

VN = ZoneInfo('Asia/Ho_Chi_Minh')
ANSWERS = Path(__file__).with_name('fixtures') / 'office_ledger_answers.json'
NOW = datetime(2026, 11, 7, 21, 0, tzinfo=VN).timestamp()
# name -> (day asked, time zone of the owner)
QUESTIONS = {
    'today': ('', 'Asia/Ho_Chi_Minh'),
    'busy day': ('2026-11-05', 'Asia/Ho_Chi_Minh'),
    'clock set back': ('2026-11-06', 'Asia/Ho_Chi_Minh'),
    'oldest day': ('2026-09-20', 'Asia/Ho_Chi_Minh'),
    'day without a run': ('2026-10-04', 'Asia/Ho_Chi_Minh'),
    'not on the calendar': ('2026-02-31', 'Asia/Ho_Chi_Minh'),
    'summer time ends': ('2026-11-01', 'America/New_York'),
}


def _put(target: Path, content):
    target.parent.mkdir(parents=True, exist_ok=True)
    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    target.write_text(text, encoding='utf-8')


def _at(text: str) -> float:
    return datetime.strptime(text, '%Y-%m-%d %H:%M').replace(tzinfo=VN).timestamp()


def _line(ts, kind, ref, title, status='ok', mode='task'):
    row = {'ts': ts, 'kind': kind, 'ref': ref, 'title': title, 'status': status, 'seconds': 3.5}
    if kind == 'reminder':
        row['mode'] = mode
    return json.dumps(row, ensure_ascii=False)


def small_brain(folder) -> Path:
    brain = Path(folder)
    data = brain / 'Naota'
    lines = []
    # 48 days, one of them empty, two or three runs a day
    for back in range(48, 1, -1):
        morning = datetime(2026, 11, 7, 8, 0, tzinfo=VN) - timedelta(days=back)
        if morning.strftime('%Y-%m-%d') == '2026-10-04':
            continue
        lines.append(_line(morning.timestamp(), 'reminder', 'r_open', 'Mở cửa', mode='notify'))
        status = ('ok', 'fail', 'retry', 'stopped')[back % 4]
        lines.append(_line(morning.timestamp() + 3600.25, 'reminder', 'r_stock', 'Kiểm hàng', status))
        if back % 3 == 0:
            lines.append(_line(morning.timestamp() + 57600, 'watch', 'w_price', 'Giá đối thủ'))
        if back % 10 == 0:
            lines.append('{"ts": 17, "kind": "remi')
    # hours around the end of summer time in New York (01/11/2026 06:00 UTC)
    for step in range(-4, 5):
        ts = datetime(2026, 11, 1, 6, 0, tzinfo=ZoneInfo('UTC')).timestamp() + step * 3600
        lines.append(_line(ts, 'reminder', 'r_stock', 'Kiểm hàng', 'fail' if step == 0 else 'ok'))
    # the busy day: 450 runs, three on the same second each time
    dawn = _at('2026-11-05 00:10')
    for i in range(450):
        ref, title = (('r_chat', 'Xem tin nhắn'), ('w_price', 'Giá đối thủ'), ('r_gone', 'Việc đã gỡ'))[i % 3]
        kind = 'watch' if ref == 'w_price' else 'reminder'
        status = 'fail' if i % 11 == 0 else 'retry' if i % 13 == 0 else 'ok'
        lines.append(_line(dawn + (i // 3) * 540, kind, ref, title, status))
    # the clock is set back in the middle of the day: the last line written is not the latest run
    lines.append(_line(_at('2026-11-06 18:00'), 'reminder', 'r_chat', 'Xem tin nhắn'))
    lines.append(_line(_at('2026-11-06 23:30'), 'reminder', 'r_close', 'Đóng cửa'))
    lines.append(_line(_at('2026-11-06 09:15'), 'reminder', 'r_close', 'Đóng cửa', 'fail'))
    lines.append(_line(_at('2026-11-06 09:15'), 'watch', 'w_price', 'Giá đối thủ', 'stopped'))
    lines.append('[1, 2]')
    # today: a watch filed under a reminder's id, titles that must be masked, one minute shared by all
    for minute in range(12):
        ts = _at('2026-11-07 10:%02d' % minute)
        lines.append(_line(ts, 'reminder', 'r_chat', 'Xem tin nhắn', 'ok' if minute % 4 else 'fail'))
        lines.append(_line(ts, 'watch', 'w_key', 'Trang token=sk-ABCDEFGHIJKLMNOPQRST ở /opt/naota/x'))
    lines.append(_line(_at('2026-11-07 10:05'), 'watch', 'r_open', 'Trang mở cửa', 'retry'))
    _put(data / 'work-log.jsonl', '\n'.join(lines) + '\n')

    for day, hours in (('2026-11-05', ('00:10', '03:19')), ('2026-11-06', ('09:15',)), ('2026-11-07', ('10:03', '10:11'))):
        blocks = [
            f'## [{day} {hour}] post-daily · loop 1\nĐã đăng bài\n**Kiểm chứng:** {mark} xong\n'
            for hour in hours
            for mark in '✓✗'
        ]
        _put(data / 'loop-log' / f'{day}.md', '\n'.join(blocks))
    _put(data / 'loops' / 'post-daily.md', '---\nname: Đăng bài mỗi ngày\ninterval_min: 60\n---\n')
    _put(data / 'loop-state.json', {'post-daily': {'last_run': _at('2026-11-07 10:11'), 'last_status': '✗'}})
    _put(data / 'office.json', {'targets': {'r_chat': 20, 'r_open': 1}})
    named = {
        'r_open': 'Mở cửa',
        'r_stock': 'Kiểm hàng',
        'r_chat': 'Xem tin nhắn khách',
        'r_close': 'Đóng cửa',
        'r_never': 'Chưa chạy lần nào',
    }
    reminders = [{'id': ref, 'label': name, 'cron': '0 8 * * *', 'status': 'pending'} for ref, name in named.items()]
    reminders.append({'id': 'r_before', 'label': 'Chạy trước khi có sổ', 'fired_at': _at('2026-08-01 07:00')})
    _put(data / 'reminders.json', {'reminders': reminders})
    return brain


def answer(office, brain, question: str) -> dict:
    """What the page says to one question, the replay packed one line per run so the file stays small."""
    day, zone = QUESTIONS[question]
    page = json.loads(json.dumps(office.build(brain, NOW, ZoneInfo(zone), day), ensure_ascii=False))
    page['day_feed'] = [
        ' | '.join(f'{key}={run[key]}' for key in sorted(run)) for run in page['day_feed']
    ]
    return page


def busy_brain(folder, size: int) -> Path:
    """A ledger of about `size` bytes over 850 days ending at NOW, the way a busy shop fills it."""
    rng = random.Random(6)
    brain = Path(folder)
    jobs = [(f'r{i:03d}', f'Nhắc việc trong ngày số {i}') for i in range(60)]
    count = size // 153
    step = 850 * 86400 / count
    _put(brain / 'Naota' / 'work-log.jsonl', '')
    with open(brain / 'Naota' / 'work-log.jsonl', 'w', encoding='utf-8', newline='\n') as ledger:
        for i in range(count):
            ref, title = jobs[int(rng.random() * 60)]
            status = 'ok' if rng.random() < 0.9 else 'fail'
            ts = round(NOW - 850 * 86400 + (i + rng.random()) * step, 6)
            ledger.write(_line(ts, 'reminder', ref, title, status) + '\n')
    listed = [{'id': ref, 'label': name, 'cron': '0 8 * * *'} for ref, name in jobs]
    _put(brain / 'Naota' / 'reminders.json', {'reminders': listed})
    return brain
