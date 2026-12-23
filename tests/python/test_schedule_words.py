"""Vietnamese schedules: one of the fixed forms, or refused with the form to send instead.

    python tests/run.py schedule_words

The sentences come from the author and three reviews of 1.177.0; each result was read by a person.
After the bar: a number is minutes between two runs (a loop, created switched off), five fields are a
cron line, "+30" is minutes from now, "at" goes to the reminder store as typed, "ask" is a question
for the owner, "rewrite" tells the model which form to send.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, importlib.util, os, sys, tempfile, types  # noqa: E401
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-words-')
spec = importlib.util.spec_from_file_location('sched_plugin', Path(ROOT) / 'system/plugins/naota-schedule/plugin.py')
sched = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sched)

SAID = """
mỗi ngày lúc 7 giờ sáng | 0 7 * * *
7h sáng nào cũng | 0 7 * * *
sáng nào cũng 7 giờ | 0 7 * * *
mỗi ngày lúc 7 giờ rưỡi sáng | 30 7 * * *
mỗi ngày 7 giờ rưỡi sáng | 30 7 * * *
mỗi ngày lúc 7 giờ 30 phút sáng | 30 7 * * *
mỗi ngày 7 giờ 30 phút sáng | 30 7 * * *
mỗi ngày lúc 7 giờ kém 15 | ask
mỗi ngày 7h rưỡi | 30 7 * * *
mỗi ngày lúc 12 giờ đêm | 0 0 * * *
mỗi ngày 11 giờ đêm | 0 23 * * *
mỗi ngày lúc 11 giờ đêm | 0 23 * * *
mỗi ngày lúc 12 giờ tối | 0 0 * * *
mỗi ngày lúc 1 giờ trưa | 0 13 * * *
mỗi thứ hai lúc 7 giờ sáng | 0 7 * * 1
mỗi thứ 2 lúc 7 giờ sáng | 0 7 * * 1
mỗi thứ hai 7h sáng | 0 7 * * 1
mỗi chủ nhật lúc 8 giờ tối | 0 20 * * 0
mỗi tuần lúc 9 giờ sáng thứ hai | rewrite
mỗi tháng ngày 1 lúc 8 giờ sáng | 0 8 1 * *
mỗi tháng lúc 8 giờ sáng ngày 1 | rewrite
mỗi tháng 8h sáng ngày 1 | rewrite
mỗi 2 giờ | 120
mỗi 2 giờ buổi sáng | rewrite
mỗi 2 giờ từ sáng đến tối | rewrite
mỗi 2 giờ sáng chiều tối | rewrite
mỗi 3 giờ một lần, bắt đầu lúc 7 giờ sáng | 180
mỗi 3 tiếng bắt đầu lúc 7 giờ sáng | 180
mỗi 30 phút từ 8 giờ sáng đến 5 giờ chiều | rewrite
mỗi 2 giờ trong ngày | rewrite
mỗi 2 ngày lúc 7 giờ sáng | rewrite
cứ 2 ngày một lần lúc 7 giờ sáng | rewrite
mỗi 3 ngày lúc 8h | rewrite
mỗi giờ | 60
mỗi sáng | ask
mỗi tối 9 giờ | 0 21 * * *
mỗi tối lúc 9 giờ | 0 21 * * *
hằng ngày 9 giờ tối | 0 21 * * *
hàng ngày lúc 8 giờ sáng | 0 8 * * *
hàng ngày 8 giờ sáng | 0 8 * * *
7 giờ sáng hàng ngày | 0 7 * * *
7 giờ sáng mai | at
ngày mai lúc 7 giờ sáng | at
lúc 7 giờ sáng | at
2 giờ nữa | +120
mỗi ngày sau 2 giờ | rewrite
mỗi ngày 2 lần lúc 7 giờ sáng và 7 giờ tối | rewrite
mỗi sáng 7h và tối 8h | rewrite
ngày nào cũng 7 giờ | ask
ngày nào cũng lúc 7 giờ | ask
ngày nào cũng 19 giờ | 0 19 * * *
trưa nào cũng 12 giờ trưa | 0 12 * * *
chiều nào cũng lúc 5 giờ | 0 17 * * *
thứ hai nào cũng 7 giờ sáng | rewrite
sáng thứ hai nào cũng 7 giờ sáng | rewrite
7h sáng thứ hai hàng tuần | 0 7 * * 1
mỗi ngày vào 6 giờ | ask
mỗi buổi sáng 6 giờ 15 | 15 6 * * *
từ thứ hai đến thứ sáu mỗi ngày lúc 7 giờ sáng | rewrite
mỗi ngày trong tuần lúc 7 giờ sáng | rewrite
120m | 120
mỗi 90 phút | 90
mỗi đêm 12 giờ | 0 0 * * *
hằng đêm lúc 1 giờ sáng | rewrite
mỗi đêm lúc 2h | 0 2 * * *
mỗi ngày lúc 0h | 0 0 * * *
mỗi ngày 24h | rewrite
nửa đêm mỗi ngày | 0 0 * * *
mỗi trưa 12h | 0 12 * * *
mỗi ngày 1 giờ trưa | 0 13 * * *
11 giờ trưa hàng ngày | 0 11 * * *
mỗi ngày 12 giờ rưỡi trưa | 30 12 * * *
mỗi sáng 6 rưỡi | rewrite
mỗi tối 8 rưỡi | rewrite
hàng ngày 8 giờ kém 15 tối | 45 19 * * *
mỗi ngày 7 giờ kém 5 phút sáng | 55 6 * * *
mỗi ngày 5 giờ chiều | 0 17 * * *
mỗi ngày 17h30 | 30 17 * * *
mỗi ngày 7g sáng | 0 7 * * *
mỗi ngày 7g30 | 30 7 * * *
tối nào cũng nhắc lúc 9 giờ | rewrite
ngày nào cũng vậy, 21 giờ | rewrite
thứ 2 hàng tuần 8h | 0 8 * * 1
thứ hai hằng tuần lúc 8 giờ sáng | 0 8 * * 1
mỗi thứ 7 lúc 9h | 0 9 * * 6
mỗi t2 t4 t6 lúc 19h | rewrite
thứ 2, 4, 6 hàng tuần 19h | 0 19 * * 1,3,5
từ thứ hai đến thứ sáu lúc 8h sáng | 0 8 * * 1,2,3,4,5
mỗi ngày trong tuần lúc 8h, trừ thứ bảy chủ nhật | rewrite
mỗi chủ nhật 20h | 0 20 * * 0
mỗi CN lúc 8h tối | 0 20 * * 0
cuối tuần nào cũng 9h sáng | rewrite
ngày làm việc 8h30 sáng hằng ngày | rewrite
ngày 1 hàng tháng 8h | 0 8 1 * *
mùng 1 hằng tháng lúc 7 giờ sáng | rewrite
ngày 15 mỗi tháng lúc 9 giờ tối | 0 21 15 * *
ngày 1 và 15 hàng tháng lúc 8h | rewrite
ngày cuối tháng lúc 17h | at
3 ngày một lần | 4320
cứ 2 ngày một lần | 2880
cách ngày lúc 7h | rewrite
mỗi 45 phút | 45
cứ 15p | 15
mỗi tiếng | 60
mỗi giờ một lần | 60
mỗi nửa tiếng | 30
mỗi 2 tiếng rưỡi | 150
1 tiếng rưỡi một lần | 90
mỗi 30 giây | rewrite
mỗi 30 phút từ 8h đến 17h | rewrite
mỗi tiếng từ 8 giờ sáng đến 10 giờ tối | rewrite
hai tiếng một lần | 120
mỗi ngày 2 lần lúc 8h và 20h | rewrite
mỗi ngày lúc 8h, 12h và 18h | rewrite
mỗi ngày 8h15 và 20h45 | rewrite
mỗi tuần | 10080
hàng tuần | 10080
mỗi tháng một lần | 43200
mỗi ngày | 1440
hằng ngày | 1440
every day at 7am | rewrite
every day at 7:30 pm | rewrite
daily at 12am | rewrite
every monday at 9am | rewrite
every weekday at 8:00 | rewrite
every 30m | rewrite
every 2h | rewrite
every 2 hours | rewrite
every hour | rewrite
every day | rewrite
weekly on friday 5pm | rewrite
07:00 | at
30m | 30
2h | 120
1d | at
60 | at
every 1 hour | rewrite
daily | rewrite
hourly | rewrite
*/15 * * * * | */15 * * * *
0 7 * * 1-5 | 0 7 * * 1-5
@daily | @daily
0 0 7 * * * | at
2027-01-05 09:00 | at
2027-01-05T09:00:00+07:00 | at
8h sáng mai | at
ngày mai 8h | at
30 phút nữa | +30
sau 2 tiếng | at
tối nay 8h | at
thứ hai tuần sau 9h | rewrite
ngày 25/12 lúc 8h | at
mỗi năm ngày 25/12 lúc 8h | rewrite
14h30 | at
mỗi ngày 7:00 sáng giờ Việt Nam | rewrite
hàng ngày lúc 07:00 (Asia/Ho_Chi_Minh) | rewrite
mỗi ngày vào khoảng 7h sáng | rewrite
moi ngay luc 7h sang | moi ngay luc 7h sang
mỗi buổi chiều lúc 3h | 0 15 * * *
mỗi ngày lúc 3 giờ | ask
mỗi 7h | 420
mỗi 7h sáng | 0 7 * * *
mỗi 8 giờ tối | 0 20 * * *
mỗi 8 giờ | 480
hằng quý | rewrite
thứ 6 tuần cuối tháng 17h | rewrite
2 tuần một lần vào thứ hai 8h | rewrite
mỗi sáng thứ hai 8h | 0 8 * * 1
mỗi tối thứ bảy lúc 9 giờ | 0 21 * * 6
mỗi ngày 7h sáng, chủ nhật 8h sáng | rewrite
mỗi ngày 8h sáng, riêng chủ nhật 9h sáng | rewrite
mỗi ngày 8h, bỏ chủ nhật | rewrite
mỗi ngày 8h sáng không chạy thứ bảy chủ nhật | rewrite
mỗi ngày 8h, trừ chủ nhật | rewrite
mỗi ngày 8h ngoại trừ cn | rewrite
mỗi ngày 7:00 PM | rewrite
mỗi ngày 7 pm | rewrite
7pm mỗi ngày | rewrite
mỗi ngày lúc 7h pm | rewrite
mỗi ngày lúc 07:00 AM | rewrite
mỗi ngày 07:00:00 | rewrite
mỗi ngày 7.30 sáng | rewrite
mỗi ngày 7 giờ 30 tối | 30 19 * * *
mỗi ngày 7 giờ 30 | ask
mỗi ngày bảy giờ tối | 0 19 * * *
mỗi ngày tám giờ rưỡi sáng | 30 8 * * *
mỗi ngày mười giờ đêm | 0 22 * * *
mỗi ngày mười hai giờ trưa | 0 12 * * *
mỗi ngày hai mươi giờ | 0 20 * * *
mỗi ngày 8h tối và 9h | rewrite
mỗi tối 8h và 10h | rewrite
8 giờ sáng và 3 giờ chiều mỗi ngày | rewrite
mỗi sáng 8h và chiều 3h | rewrite
mỗi sáng 7h và mỗi tối 9h | rewrite
sáng 7h tối 9h hàng ngày | rewrite
mỗi ngày 12h30 đêm | 30 0 * * *
mỗi ngày 0h30 | 30 0 * * *
mỗi ngày 12h kém 15 đêm | 45 23 * * *
mỗi ngày 1 giờ kém 10 chiều | 50 12 * * *
mỗi ngày trước 8h tối | rewrite
mỗi ngày sau 8h tối | rewrite
mỗi ngày từ 8h sáng | rewrite
8h sáng thứ hai hàng tuần | 0 8 * * 1
sáng thứ 2 hàng tuần 8h | rewrite
chiều thứ sáu hàng tuần 4h | rewrite
thứ sáu hàng tuần 4 giờ chiều | 0 16 * * 5
thứ 2-6 8h hàng tuần | rewrite
T2-T6 8h | 0 8 * * 1,2,3,4,5
T2-T6 lúc 8h sáng mỗi tuần | rewrite
thứ 2 đến thứ 7 lúc 8h | 0 8 * * 1,2,3,4,5,6
thứ 7 và chủ nhật hàng tuần lúc 9h | 0 9 * * 6,0
thứ bảy đến thứ hai hàng tuần 9h | rewrite
mỗi thứ tư 8h | 0 8 * * 3
mỗi thứ năm 8h | 0 8 * * 4
mỗi thứ ba, thứ năm 20h | 0 20 * * 2,4
mỗi thứ 2 8h và thứ 5 9h | rewrite
mỗi thứ hai 8h, thứ năm 14h | rewrite
thứ hai đầu tháng 8h hàng tháng | rewrite
ngày 5 hàng tháng | ask
ngày 31 hàng tháng 8h | ask
ngày 10 và 20 mỗi tháng 9 giờ sáng | rewrite
hàng tháng ngày 5 lúc 9 giờ sáng | 0 9 5 * *
mỗi tháng vào ngày 5, 9h sáng | rewrite
từ ngày 1 đến ngày 5 hàng tháng 8h | rewrite
mỗi tháng 2 lần | rewrite
mỗi tuần 3 lần | rewrite
mỗi ngày 3 lần | rewrite
mỗi ngày một lần | 1440
mỗi ngày 1 lần lúc 8h tối | 0 20 * * *
ngày 1 lần | rewrite
1 ngày 1 lần | 1440
1 lần/ngày | rewrite
30p/lần | rewrite
2h/lần | rewrite
30 phút 1 lần | 30
30 phút/lần | rewrite
cứ mỗi 30 phút | rewrite
cứ 30 phút lại kiểm tra | rewrite
cứ sau 30 phút | rewrite
cứ 8h tối | rewrite
cứ 8h là nhắc | rewrite
cứ đến 8h tối hàng ngày | rewrite
mỗi 10 phút | 10
mỗi 5p | 5
mỗi 1 phút | 5
mỗi phút | 5
mỗi 1.5 tiếng | 90
mỗi 1,5 giờ | 90
mỗi 1 giờ 30 phút | 90
mỗi 1h30 | 90
mỗi 2h30p | 150
mỗi 90 phút bắt đầu từ 8h sáng | 90
mỗi 2 tiếng trong giờ hành chính | rewrite
mỗi 2 tiếng từ 8h đến 18h | rewrite
2 tiếng một lần từ 8h đến 20h | rewrite
mỗi 2 tiếng từ 8h sáng tới 8h tối | rewrite
mỗi 2 tiếng từ 9h tối đến 5h sáng | rewrite
8h-17h mỗi 30 phút | rewrite
mỗi 30 phút trong ngày | rewrite
mỗi 2 tiếng vào thứ hai | rewrite
mỗi tuần lúc 8h | rewrite
mỗi tuần vào thứ hai lúc 8h | 0 8 * * 1
hàng tuần thứ 6 17h | rewrite
mỗi tháng lúc 8h | rewrite
mỗi 7 ngày | 10080
mỗi 2 tuần | 20160
mỗi 3 tháng | 129600
mỗi quý | rewrite
hàng năm | rewrite
mỗi năm một lần | rewrite
mỗi ngày trong tháng 1 lúc 8h | rewrite
mỗi ngày 8h trong 7 ngày | rewrite
mỗi ngày 8h sáng đến hết tháng | rewrite
mỗi 24h | 1440
mỗi 24 giờ | 1440
mỗi 48 tiếng | 2880
mỗi 12 tiếng | 720
mỗi 1 ngày | 1440
1 ngày | 1440
7 ngày | 10080
1 tuần | 10080
1 giờ | 60
45 phút | 45
2 tiếng | 120
1h30 | at
1h30p | at
8h | 480
8 giờ tối | rewrite
21h | 1260
hàng giờ | 60
hằng giờ | 60
mỗi giờ 1 lần | 60
mỗi tiếng một lần | 60
mỗi phút một lần | 5
mỗi tuần 1 lần | 10080
mỗi tháng 1 lần | 43200
mỗi giờ đồng hồ | rewrite
mỗi một tiếng | 60
mỗi 1 tiếng đồng hồ | rewrite
mỗi 2 tiếng đồng hồ | rewrite
mỗi 2 tiếng, kể cả ban đêm | rewrite
mỗi 2 tiếng cả ngày | rewrite
mỗi 30 phút một lần, cả ngày lẫn đêm | rewrite
mỗi 2 tiếng bắt đầu từ bây giờ | 120
mỗi ngày 7h sáng giờ VN | rewrite
mỗi ngày 7h sáng (giờ Việt Nam, GMT+7) | rewrite
mỗi sáng 7h (0 7 * * *) | rewrite
Hàng ngày, 07h00 | rewrite
hàng ngày lúc 7h00 sáng | 0 7 * * *
mỗi ngày làm việc 8h | rewrite
các ngày trong tuần 8h | rewrite
mỗi ngày lúc 7h sáng bắt đầu từ ngày mai | rewrite
từ mai mỗi sáng 7h | rewrite
mỗi ngày 7h sáng, bắt đầu 25/12 | rewrite
mỗi sáng sớm 5h | rewrite
mỗi ngày 5 giờ sáng sớm | rewrite
mỗi khuya 1h | 0 1 * * *
mỗi khuya 11h | 0 23 * * *
mỗi ngày 6 giờ tối | 0 18 * * *
mỗi ngày 11h30 trưa | 30 11 * * *
mỗi ngày 2 giờ trưa | 0 14 * * *
mỗi chiều tối 6h | rewrite
mỗi ngày giữa trưa | 0 12 * * *
Mỗi ngày lúc 7h sáng và nhắc lại lúc 7h tối | rewrite
nhắc uống thuốc mỗi 4 tiếng | rewrite
mỗi ngày lúc 9h gửi báo cáo tuần | rewrite
báo cáo doanh thu hôm qua mỗi sáng 7h | rewrite
mỗi tối 9h gửi 5 bài | rewrite
mỗi ngày 10h đêm hôm trước | rewrite
tối thứ bảy hàng tuần lúc 12 giờ | rewrite
mỗi mồng 1 âm lịch 7h sáng | rewrite
ngày rằm hàng tháng 7h sáng | rewrite
mỗi ngày 7h sáng, thứ bảy 9h sáng | rewrite
hàng ngày lúc 8h, chủ nhật thì 10h | rewrite
mỗi ngày 8h và chủ nhật 8h tối | rewrite
mỗi ngày 8h, chủ nhật nghỉ | rewrite
mỗi ngày 8h, chủ nhật thì thôi | rewrite
mỗi ngày 8h, chủ nhật không cần | rewrite
mỗi ngày 8h, chủ nhật không gửi | rewrite
mỗi sáng 8h, không gửi vào chủ nhật | rewrite
mỗi ngày 8h ngoài chủ nhật | rewrite
mỗi ngày 8h loại trừ thứ 7, chủ nhật | rewrite
mỗi ngày 8h, kể cả chủ nhật | rewrite
mỗi ngày 8h sáng kể cả thứ bảy chủ nhật | rewrite
mỗi ngày 8h (cả chủ nhật) | rewrite
mỗi ngày 8h sáng, báo cáo chủ nhật dài hơn | rewrite
mỗi ngày 8h trừ hôm chủ nhật | rewrite
mỗi ngày 8h, ngoại trừ các ngày thứ bảy và chủ nhật | rewrite
mỗi 2 tiếng, trừ chủ nhật | rewrite
mỗi 2 tiếng, bỏ chủ nhật | rewrite
mỗi 30 phút, không chạy chủ nhật | rewrite
mỗi 2 tiếng, ban đêm nghỉ | rewrite
mỗi 2 tiếng, không chạy từ 10h tối đến 6h sáng | rewrite
mỗi 2 tiếng, nghỉ từ 22h đến 6h | rewrite
mỗi 2 tiếng, không gửi lúc 12h | rewrite
mỗi 30 phút, không chạy sau 10h tối | rewrite
mỗi 3 tiếng trước 10h tối | rewrite
sáng 8h chiều 2h mỗi ngày | rewrite
mỗi ngày sáng 7h chiều 5h | rewrite
mỗi ngày sáng 7h, tối 9h | rewrite
hàng ngày: sáng 7h, trưa 11h, tối 8h | rewrite
mỗi ngày 7h sáng 9h tối | rewrite
mỗi ngày 7h và 21h tối | rewrite
mỗi ngày 7h/19h | rewrite
mỗi ngày 7:30 pm | rewrite
mỗi thứ hai 9:00 AM | rewrite
mỗi ngày 12:00 PM | rewrite
mỗi ngày 12:00 AM | rewrite
mỗi ngày 7h đến 8h tối | rewrite
mỗi ngày trong khoảng 7h đến 9h sáng | rewrite
mỗi ngày không quá 9h tối | rewrite
mỗi ngày 8h không phải 9h | rewrite
mỗi ngày 7h chứ không phải 8h | rewrite
đổi từ 7h sang 8h mỗi ngày | rewrite
mỗi ngày đổi sang 8h | rewrite
mỗi ngày chuyển sang 8 giờ | rewrite
mỗi ngày 7h sang 8h | rewrite
nhắc họp thứ hai lúc 8h mỗi ngày | rewrite
mỗi thứ hai lúc 8h nhắc họp thứ ba | rewrite
mỗi tuần thứ hai lúc 8h | 0 8 * * 1
lần thứ hai mỗi ngày lúc 8h | rewrite
mỗi ngày lúc 8h kiểm tra tin thứ 3 | rewrite
mỗi ngày 8h gửi khách hàng năm sao | rewrite
mỗi ngày 8h, ca sáng và ca tối | rewrite
mỗi sáng 7h báo cáo doanh thu tối qua | rewrite
mỗi sáng 7h nhắc lịch họp chiều | rewrite
mỗi ngày 7h sáng nhắc việc trong ngày | rewrite
mỗi tối 9h nhắc việc sáng mai | rewrite
mỗi tối 10h chuẩn bị cho ngày mai | rewrite
mỗi 2 tiếng quét đơn mới | rewrite
mỗi 2 tiếng kiểm tra đơn hôm nay | rewrite
mỗi ngày 7h sáng gửi báo cáo ngày hôm qua | rewrite
mỗi thứ hai 8h báo cáo tuần trước | rewrite
mỗi thứ sáu 17h tổng kết tuần | rewrite
ngày 1 hàng tháng 8h báo cáo tháng trước | rewrite
mỗi ngày lúc 6h chiều và 6h sáng | rewrite
mỗi ngày 11 giờ tối | 0 23 * * *
mỗi ngày 5 giờ tối | rewrite
mỗi ngày 4 giờ sáng | 0 4 * * *
mỗi ngày 12 giờ | ask
mỗi ngày 13 giờ | 0 13 * * *
mỗi ngày 8h30 tối | 30 20 * * *
mỗi ngày 20h tối | 0 20 * * *
thứ 3 5 7 hàng tuần 19h30 | rewrite
thứ hai tư sáu hàng tuần 8h | rewrite
thứ hai, tư, sáu 8h sáng hàng tuần | rewrite
thứ 7, cn hàng tuần 9h | 0 9 * * 6,0
chủ nhật cách tuần 8h | rewrite
mỗi 6 tiếng: 0h, 6h, 12h, 18h | rewrite
mỗi 8 tiếng lúc 6h | rewrite
mỗi 5 tiếng từ 7h sáng | rewrite
mỗi 15 phút từ 8h sáng | rewrite
mỗi 2 phút bắt đầu lúc 8h sáng | 5
mỗi 1 phút từ 8h sáng | rewrite
mỗi phút từ 8h sáng | rewrite
mỗi 15 phút bắt đầu lúc 8h sáng | 15
mỗi 6 tiếng, bắt đầu 6h sáng | 360
mỗi 2 tiếng | 120
90 phút | 90
mỗi 30 phút | 30
mỗi 15 phút một lần | 15
cứ 2 tiếng một lần | 120
cứ 45 phút thì quét đơn | rewrite
2 tiếng một lần | 120
mỗi 1,5 tiếng | 90
mỗi 1 tiếng 30 phút | 90
mỗi tháng | 43200
hàng ngày | 1440
mỗi 3 ngày | 4320
mỗi ngày 2 giờ một lần | rewrite
mỗi ngày 2 tiếng một lần | 120
mỗi ngày 30 phút một lần | 30
mỗi ngày 8h một lần | rewrite
mỗi ngày 20h một lần | rewrite
mỗi ngày 7h30 phút một lần | rewrite
mỗi ngày 7h30 một lần | rewrite
mỗi ngày 1.5 tiếng một lần | 90
cứ 20h30 | rewrite
cứ 1h30 một lần | 90
hàng ngày 8 giờ 1 lần | rewrite
cứ 20h | rewrite
cứ 8h | rewrite
cứ 2h một lần | 120
mỗi 20h | 1200
mỗi 24h | 1440
mỗi 1 ngày bắt đầu lúc 7h sáng | rewrite
mỗi 7 ngày bắt đầu lúc 7h sáng | rewrite
mỗi 1 ngày bắt đầu từ bây giờ | 1440
mỗi thứ hai 0h kém 5 | ask
ngày 1 hàng tháng 0h kém 5 | ask
mỗi hai tiếng | 120
mỗi mười lăm phút | 15
mỗi 2 tiếng báo doanh thu tháng này | rewrite
mỗi 2 tiếng từ 8 giờ sáng tới 6 giờ chiều | rewrite
mỗi 5 tiếng bắt đầu lúc 7 giờ sáng | 300
mỗi 2 tiếng từ thứ 2 đến thứ 6 | rewrite
mỗi 2 tiếng vào buổi sáng | rewrite
mỗi sáng 7h | 0 7 * * *
mỗi ngày lúc 8h | 0 8 * * *
7h sáng hằng ngày | 0 7 * * *
mỗi ngày 14:30 | 30 14 * * *
7h sáng nào cũng nhắc | rewrite
sáng nào cũng 7h | 0 7 * * *
ngày nào cũng 8 giờ 30 tối | 30 20 * * *
mỗi tối lúc 9 giờ rưỡi | 30 21 * * *
mỗi buổi chiều 5 giờ | 0 17 * * *
mỗi ngày lúc 9 giờ tối | 0 21 * * *
mỗi ngày lúc nửa đêm | 0 0 * * *
mỗi ngày lúc 12 giờ trưa | 0 12 * * *
mỗi ngày lúc 11 giờ trưa | 0 11 * * *
mỗi ngày lúc 2 giờ sáng | 0 2 * * *
mỗi ngày lúc 5 giờ chiều | 0 17 * * *
mỗi ngày lúc 7h rưỡi sáng | 30 7 * * *
mỗi ngày lúc 8 giờ kém 15 sáng | 45 7 * * *
mỗi ngày lúc bảy giờ sáng | 0 7 * * *
mỗi ngày lúc mười một giờ rưỡi trưa | 30 11 * * *
mỗi ngày lúc 21 giờ | 0 21 * * *
mỗi ngày 8h và 17h | rewrite
mỗi ngày lúc 8 giờ sáng và 5 giờ chiều | rewrite
mỗi ngày lúc 8 giờ sáng và 5 giờ 30 chiều | rewrite
mỗi ngày 2 lần | rewrite
mỗi ngày 1 lần | 1440
mỗi ngày một lần lúc 7h sáng | 0 7 * * *
mỗi thứ 2 lúc 7h | 0 7 * * 1
thứ hai hàng tuần lúc 8h sáng | 0 8 * * 1
mỗi tuần vào thứ sáu lúc 5 giờ chiều | 0 17 * * 5
9h sáng thứ tư hàng tuần | 0 9 * * 3
mỗi sáng thứ hai lúc 8 giờ | 0 8 * * 1
8 giờ sáng từ thứ hai đến thứ sáu hàng tuần | 0 8 * * 1,2,3,4,5
8h sáng thứ 2 đến thứ 6 | 0 8 * * 1,2,3,4,5
mỗi thứ 2, 4, 6 lúc 7h sáng | 0 7 * * 1,3,5
thứ ba, thứ năm hàng tuần lúc 19h | 0 19 * * 2,4
7h sáng thứ 7 và chủ nhật hàng tuần | 0 7 * * 6,0
mỗi thứ hai | ask
mỗi thứ hai lúc 12 giờ đêm | ask
mỗi tuần lúc 7h | rewrite
mỗi thứ hai đầu tiên của tháng lúc 8h | rewrite
mỗi ngày trừ chủ nhật lúc 7h sáng | rewrite
các ngày trong tuần lúc 8h sáng | rewrite
ngày 15 hàng tháng lúc 9h | 0 9 15 * *
mỗi tháng vào ngày 1 và 15 lúc 8h | rewrite
ngày 31 hàng tháng lúc 8h | ask
cuối tháng nào cũng báo lúc 17h | rewrite
mùng 1 hàng tháng lúc 7h sáng | rewrite
mỗi khi rảnh | rewrite
mỗi ngày từ 8h đến 17h | rewrite
moi ngay luc 7 gio sang | 0 7 * * *
moi 2 tieng | 120
2 tiếng nữa | +120
8h30 | at
0 7 * * * | 0 7 * * *
2026-12-30 09:00 | at
mỗi năm | rewrite
mỗi 7 giờ sáng | 0 7 * * *
mỗi 9h tối | 0 21 * * *
mỗi ngày làm việc lúc 8h sáng | rewrite
mỗi 30 phút trong giờ hành chính | rewrite
mỗi ngày thường lúc 8h | rewrite
mỗi tuần 2 lần | rewrite
1 tuần 1 lần | 10080
mỗi tuần 1 lần vào thứ hai lúc 8h sáng | 0 8 * * 1
mỗi sáng 7h gửi báo cáo tuần trước | rewrite
mỗi sáng 7h gửi báo cáo tháng | rewrite
mỗi 6 tiếng từ 0h | rewrite
mỗi 24 tiếng | 1440
mỗi 24 tiếng lúc 7h sáng | rewrite
mỗi ngày lúc 7h sáng từ mai | rewrite
mỗi ngày lúc 7h sáng trong 5 ngày | rewrite
mỗi 20 phút từ thứ 2 đến thứ 7 | rewrite
T2-T6 8h sáng | 0 8 * * 1,2,3,4,5
8h30 sáng mỗi ngày | 30 8 * * *
mỗi ngày 0h | 0 0 * * *
mỗi ngày lúc 12h | 0 12 * * *
mỗi ngày lúc 3 giờ đêm | 0 3 * * *
mỗi ngày lúc 6 giờ đêm | rewrite
mỗi ngày 25 giờ | rewrite
mỗi tối | ask
hằng tuần | 10080
mỗi hôm lúc 7h sáng | rewrite
mỗi ngày 7:00 | 0 7 * * *
hàng đêm lúc 11h | 0 23 * * *
7h30 | at
7h thứ hai | rewrite
"""
failed = []


def check(name, passed, seen=''):
    if not passed:
        print('FAIL ' + name, seen)
        failed.append(name)


def outcome(said):
    """What the tool does with it, in the words of the table."""
    problem = getattr(sched, '_schedule_problem', lambda _text: '')(said)
    if problem:
        return 'ask' if 'HỎI user:' in problem else 'rewrite'
    if sched._route_kind(said) == 'loop':
        return str(sched._interval_min(said))
    timing = sched._reminder_time_payload(said)
    return timing.get('cron') or (f'+{timing["delay_min"]:g}' if 'delay_min' in timing else 'at')


rows = [line.rsplit(' | ', 1) for line in SAID.strip().splitlines()]
for said, wanted in rows:
    seen = outcome(said)
    check(f'{said}: {wanted}', seen == wanted, seen)
print(f'{len(rows)} sentences read')
check('hundreds of sentences', len(rows) > 400)

# Any word added to a form that is read must refuse it: nothing in a sentence is skipped in silence.
# ("at" is refused by the reminder store, which takes only an exact time.)
for said, wanted in rows:
    if wanted not in ('ask', 'rewrite', 'at') and not wanted.startswith('+') and any(ch in said for ch in 'ỗằàứ'):
        for more in (' bỏ chủ nhật', ' PM', ', chủ nhật 9h', ' trừ thứ bảy', ' và 9h tối', ' gửi 5 bài'):
            check(f'{said}{more} is not read', outcome(said + more) in ('ask', 'rewrite', 'at'), outcome(said + more))

# The tool: nothing is made while a schedule is refused; a loop is made switched off.
sent = []


async def store(*args, **named):
    sent.append((args, named))
    return {'ok': True, 'reminder': {}}, None


sched._store_call = store
vault = tempfile.mkdtemp(prefix='naota-words-brain-')
ctx = types.SimpleNamespace(vault_root=vault)


def tool(**args):
    return asyncio.run(sched.naota_schedule(args, ctx))


def loop_text(name):
    return (Path(vault) / 'Naota/loops' / name).read_text(encoding='utf-8')


made = tool(op='create', name='Quét', prompt='quét đơn', schedule='mỗi 3 tiếng bắt đầu lúc 7 giờ sáng')
check('every 3 hours from 7 is a loop, switched off', 'enabled: false' in loop_text('quet.md') and 'interval_min: 180' in loop_text('quet.md'), made)
check('and the answer says the starting hour is not kept', 'giờ bắt đầu không giữ được' in made, made)
for args, words in (
    (dict(op='create', name='A', prompt='x', schedule='mỗi ngày 8h, bỏ chủ nhật'), "0 8 * * 1-6"),
    (dict(op='create', name='B', script='b.py', schedule='mỗi ngày lúc 7 giờ'), 'sáng hay 7 giờ tối'),
    (dict(op='update', id='abc', schedule='mỗi thứ hai'), 'lúc mấy giờ'),
    (dict(op='update', id='quet', schedule='mỗi ngày 2 lần'), 'cron 5 trường'),
):
    answer = tool(**args)
    check(f"{args['op']} with {args['schedule']!r} is refused with what to do", answer.startswith('ERROR') and words in answer, answer)
check('nothing reached the store', sent == [], sent)
answer = tool(op='update', id='quet', schedule='0 8 * * 1-6')
check('a cron line for a loop: told to make a new job and drop this one', answer.startswith('ERROR') and 'op=create' in answer and 'op=cancel' in answer, answer)
files = [path.name for path in (Path(vault) / 'Naota' / 'loops').glob('*.md')]
check('and no loop file was made or changed', files == ['quet.md'] and 'interval_min: 180' in loop_text('quet.md'), files)

answer = tool(op='update', id='quet', schedule='mỗi 5 tiếng bắt đầu từ bây giờ')
check('from now on drops nothing, so nothing is said', 'interval_min: 300' in loop_text('quet.md') and 'giờ bắt đầu' not in answer, answer)
answer = tool(op='update', id='quet', schedule='mỗi 4 tiếng bắt đầu lúc 7 giờ sáng')
check('changing a loop says the starting hour is not kept', 'interval_min: 240' in loop_text('quet.md') and 'giờ bắt đầu không giữ được' in answer, answer)
(Path(vault) / 'Naota' / 'scripts').mkdir(parents=True, exist_ok=True)
answer = tool(op='create', name='C', script='c.py', schedule='mỗi 3 tiếng bắt đầu lúc 7 giờ sáng')
check('a script job says it too', 'giờ bắt đầu không giữ được' in answer, answer)

print('\n' + (f'FAILED {len(failed)}: ' + ', '.join(failed[:20]) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
