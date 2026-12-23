"""Vietnamese schedules: read right, or asked about. Never guessed.

    python tests/run.py schedule_words

Every line was checked by hand. A number is minutes between two runs, a text is a cron line, ASK is
"Naota asks the owner", None is a one-off time that this reader leaves to the reminder store.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, importlib.util, os, sys, tempfile, types  # noqa: E401
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-words-')
spec = importlib.util.spec_from_file_location('sched_plugin', Path(ROOT) / 'system/plugins/naota-schedule/plugin.py')
sched = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sched)

ASK = 'ask'
SAID = (
    ('mỗi 2 tiếng', 120),
    ('mỗi 2 giờ', 120),
    ('mỗi 7h', 420),
    ('120m', 120),
    ('2h', 120),
    ('90 phút', 90),
    ('2 tiếng', 120),
    ('mỗi 30 phút', 30),
    ('mỗi 15 phút một lần', 15),
    ('cứ 2 tiếng một lần', 120),
    ('cứ 45 phút thì quét đơn', 45),
    ('2 tiếng một lần', 120),
    ('mỗi 1,5 tiếng', 90),
    ('mỗi 2 tiếng rưỡi', 150),
    ('mỗi nửa tiếng', 30),
    ('mỗi 1 tiếng 30 phút', 90),
    ('mỗi giờ', 60),
    ('mỗi tiếng', 60),
    ('mỗi ngày', 1440),
    ('mỗi tuần', 10080),
    ('mỗi tháng', 43200),
    ('hàng ngày', 1440),
    ('mỗi 3 ngày', 4320),
    ('mỗi ngày 2 giờ một lần', 120),
    ('mỗi hai tiếng', 120),
    ('mỗi mười lăm phút', 15),
    ('mỗi 2 tiếng báo doanh thu tháng này', 120),
    ('mỗi 3 tiếng bắt đầu lúc 7 giờ sáng', '0 1,4,7,10,13,16,19,22 * * *'),
    ('mỗi 3 giờ một lần, bắt đầu lúc 7 giờ sáng', '0 1,4,7,10,13,16,19,22 * * *'),
    ('mỗi 30 phút từ 8 giờ sáng đến 5 giờ chiều', ASK),
    ('mỗi 2 tiếng từ 8h đến 18h', '0 8,10,12,14,16,18 * * *'),
    ('mỗi 2 tiếng từ 8 giờ sáng tới 6 giờ chiều', '0 8,10,12,14,16,18 * * *'),
    ('mỗi 5 tiếng bắt đầu lúc 7 giờ sáng', ASK),
    ('mỗi 2 ngày lúc 7 giờ sáng', ASK),
    ('mỗi 2 tiếng từ thứ 2 đến thứ 6', '0 0,2,4,6,8,10,12,14,16,18,20,22 * * 1,2,3,4,5'),
    ('mỗi 2 tiếng vào buổi sáng', ASK),
    ('mỗi sáng 7h', '0 7 * * *'),
    ('mỗi ngày lúc 8h', '0 8 * * *'),
    ('7h sáng hằng ngày', '0 7 * * *'),
    ('mỗi ngày 14:30', '30 14 * * *'),
    ('mỗi ngày lúc 7 giờ sáng', '0 7 * * *'),
    ('7h sáng nào cũng nhắc', '0 7 * * *'),
    ('sáng nào cũng 7h', '0 7 * * *'),
    ('ngày nào cũng 8 giờ 30 tối', '30 20 * * *'),
    ('ngày nào cũng 7 giờ', ASK),
    ('mỗi ngày 7 giờ 30 phút sáng', '30 7 * * *'),
    ('mỗi tối 9 giờ', '0 21 * * *'),
    ('mỗi tối lúc 9 giờ rưỡi', '30 21 * * *'),
    ('mỗi buổi chiều 5 giờ', '0 17 * * *'),
    ('mỗi ngày lúc 9 giờ tối', '0 21 * * *'),
    ('mỗi ngày lúc 11 giờ đêm', '0 23 * * *'),
    ('mỗi ngày lúc 12 giờ đêm', '0 0 * * *'),
    ('mỗi ngày lúc 12 giờ tối', '0 0 * * *'),
    ('mỗi ngày lúc nửa đêm', '0 0 * * *'),
    ('mỗi ngày lúc 1 giờ trưa', '0 13 * * *'),
    ('mỗi ngày lúc 12 giờ trưa', '0 12 * * *'),
    ('mỗi ngày lúc 11 giờ trưa', '0 11 * * *'),
    ('mỗi ngày lúc 2 giờ sáng', '0 2 * * *'),
    ('mỗi ngày lúc 5 giờ chiều', '0 17 * * *'),
    ('mỗi ngày lúc 7 giờ rưỡi sáng', '30 7 * * *'),
    ('mỗi ngày lúc 7h rưỡi sáng', '30 7 * * *'),
    ('mỗi ngày lúc 8 giờ kém 15 sáng', '45 7 * * *'),
    ('mỗi ngày lúc bảy giờ sáng', '0 7 * * *'),
    ('mỗi ngày lúc mười một giờ rưỡi trưa', '30 11 * * *'),
    ('mỗi ngày lúc 21 giờ', '0 21 * * *'),
    ('mỗi ngày 8h và 17h', '0 8,17 * * *'),
    ('mỗi ngày lúc 8 giờ sáng và 5 giờ chiều', '0 8,17 * * *'),
    ('mỗi ngày lúc 8 giờ sáng và 5 giờ 30 chiều', ASK),
    ('mỗi ngày 2 lần', ASK),
    ('mỗi ngày 1 lần', 1440),
    ('mỗi ngày một lần lúc 7h sáng', '0 7 * * *'),
    ('mỗi thứ hai lúc 7 giờ sáng', '0 7 * * 1'),
    ('mỗi thứ 2 lúc 7h', '0 7 * * 1'),
    ('thứ hai hàng tuần lúc 8h sáng', '0 8 * * 1'),
    ('mỗi tuần vào thứ sáu lúc 5 giờ chiều', '0 17 * * 5'),
    ('mỗi chủ nhật lúc 8 giờ tối', '0 20 * * 0'),
    ('9h sáng thứ tư hàng tuần', '0 9 * * 3'),
    ('mỗi sáng thứ hai lúc 8 giờ', '0 8 * * 1'),
    ('8 giờ sáng từ thứ hai đến thứ sáu hàng tuần', '0 8 * * 1,2,3,4,5'),
    ('8h sáng thứ 2 đến thứ 6', '0 8 * * 1,2,3,4,5'),
    ('mỗi thứ 2, 4, 6 lúc 7h sáng', '0 7 * * 1,3,5'),
    ('thứ ba, thứ năm hàng tuần lúc 19h', '0 19 * * 2,4'),
    ('7h sáng thứ 7 và chủ nhật hàng tuần', '0 7 * * 6,0'),
    ('mỗi thứ hai', ASK),
    ('mỗi thứ hai lúc 12 giờ đêm', ASK),
    ('mỗi tuần lúc 7h', ASK),
    ('mỗi thứ hai đầu tiên của tháng lúc 8h', ASK),
    ('mỗi ngày trừ chủ nhật lúc 7h sáng', ASK),
    ('các ngày trong tuần lúc 8h sáng', ASK),
    ('cuối tuần nào cũng 9h sáng', ASK),
    ('mỗi tháng ngày 1 lúc 8 giờ sáng', '0 8 1 * *'),
    ('ngày 15 hàng tháng lúc 9h', '0 9 15 * *'),
    ('mỗi tháng vào ngày 1 và 15 lúc 8h', '0 8 1,15 * *'),
    ('ngày 31 hàng tháng lúc 8h', ASK),
    ('cuối tháng nào cũng báo lúc 17h', ASK),
    ('mùng 1 hàng tháng lúc 7h sáng', ASK),
    ('mỗi sáng', ASK),
    ('mỗi khi rảnh', ASK),
    ('mỗi ngày từ 8h đến 17h', ASK),
    ('moi ngay luc 7 gio sang', '0 7 * * *'),
    ('moi 2 tieng', 120),
    ('30 phút nữa', None),
    ('2 tiếng nữa', None),
    ('8h30', None),
    ('0 7 * * *', None),
    ('2026-12-30 09:00', None),
    ('mỗi quý', ASK),
    ('mỗi năm', ASK),
    ('hàng giờ', 60),
    ('1 ngày 1 lần', 1440),
    ('mỗi 7 giờ sáng', '0 7 * * *'),
    ('mỗi 9h tối', '0 21 * * *'),
    ('mỗi ngày làm việc lúc 8h sáng', ASK),
    ('mỗi 30 phút trong giờ hành chính', ASK),
    ('mỗi ngày thường lúc 8h', ASK),
    ('mỗi tuần 1 lần', 10080),
    ('mỗi tuần 2 lần', ASK),
    ('1 tuần 1 lần', 10080),
    ('mỗi tuần 1 lần vào thứ hai lúc 8h sáng', '0 8 * * 1'),
    ('mỗi sáng 7h gửi báo cáo tuần trước', '0 7 * * *'),
    ('mỗi sáng 7h gửi báo cáo tháng', '0 7 * * *'),
    ('mỗi 2 tiếng quét đơn mới', 120),
    ('mỗi 6 tiếng từ 0h', '0 0,6,12,18 * * *'),
    ('mỗi 1h30', 90),
    ('mỗi 24 tiếng', 1440),
    ('mỗi 24 tiếng lúc 7h sáng', '0 7 * * *'),
    ('mỗi ngày lúc 7h sáng từ mai', '0 7 * * *'),
    ('mỗi ngày lúc 7h sáng trong 5 ngày', ASK),
    ('mỗi 20 phút từ thứ 2 đến thứ 7', '0,20,40 * * * 1,2,3,4,5,6'),
    ('T2-T6 8h sáng', '0 8 * * 1,2,3,4,5'),
    ('8h30 sáng mỗi ngày', '30 8 * * *'),
    ('mỗi ngày 0h', '0 0 * * *'),
    ('mỗi ngày lúc 12h', '0 12 * * *'),
    ('mỗi ngày lúc 3 giờ đêm', '0 3 * * *'),
    ('mỗi ngày lúc 6 giờ đêm', ASK),
    ('mỗi ngày 25 giờ', ASK),
    ('mỗi tối', ASK),
    ('hằng tuần', 10080),
    ('mỗi hôm lúc 7h sáng', ASK),
    ('mỗi ngày 7:00', '0 7 * * *'),
    ('hàng đêm lúc 11h', '0 23 * * *'),
    ('8h30 nhắc nhập hàng mới', None),
    ('7h30', None),
    ('7h thứ hai', None),
    ('mỗi ngày lúc 7h sáng bắt đầu từ ngày mai', '0 7 * * *'),
)
failed = []


def check(name, passed, seen=''):
    print(('ok   ' if passed else 'FAIL ') + name, '' if passed else seen)
    if not passed:
        failed.append(name)


def outcome(said):
    """What the tool would do with it."""
    problem = getattr(sched, '_schedule_problem', lambda _text: '')(said)
    if problem:
        return ASK
    if sched._route_kind(said) == 'loop':
        return sched._interval_min(said) or ASK
    timing = sched._reminder_time_payload(said)
    return timing.get('cron')


for said, wanted in SAID:
    wanted = max(5, wanted) if isinstance(wanted, int) else wanted
    if said == '0 7 * * *':
        wanted = said
    seen = outcome(said)
    check(f'{said}: {wanted}', seen == wanted, seen)
check('at least 60 sentences', len(SAID) >= 60)

# Nothing is made or changed while the schedule is unclear, and the answer says what to ask.
sent = []


async def store(*args, **named):
    sent.append((args, named))
    return {'ok': True, 'reminder': {}}, None


sched._store_call = store
vault = tempfile.mkdtemp(prefix='naota-words-brain-')
ctx = types.SimpleNamespace(vault_root=vault)


def tool(**args):
    return asyncio.run(sched.naota_schedule(args, ctx))


loop = tool(op='create', name='Quét', prompt='quét đơn', schedule='120m')
for args in (
    dict(op='create', name='A', prompt='x', schedule='mỗi 2 ngày lúc 7 giờ sáng'),
    dict(op='create', name='B', script='b.py', schedule='mỗi ngày lúc 7 giờ'),
    dict(op='update', id='abc', schedule='mỗi thứ hai'),
    dict(op='update', id='quet', schedule='mỗi ngày 2 lần'),
):
    answer = tool(**args)
    check(f"{args['op']} with {args['schedule']!r} is refused and says to ask", answer.startswith('ERROR') and 'HỎI LẠI' in answer, answer)
check('and nothing reached the store', sent == [], sent)
files = [path.name for path in (Path(vault) / 'Naota' / 'loops').glob('*.md')]
check('and no loop file was made or changed', files == ['quet.md'] and 'interval_min: 120' in (Path(vault) / 'Naota/loops/quet.md').read_text(encoding='utf-8'), files)

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
