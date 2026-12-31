"""Staff accounts, groups and tasks: who may see and change what (server/people_store.py), and the same rules
through the real routes for what only exists there (attachments).

    python tests/run.py people_store      (no network, no engine)"""

from _paths import ROOT  # noqa: E402,F401
import os
import tempfile
import time

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-people-store-')

import config as c  # noqa: E402
import people_store as s  # noqa: E402

failures = []


def check(label, passed, detail=''):
    print(f'{"ok  " if passed else "FAIL"} {label}{f"  [{detail}]" if detail and not passed else ""}')
    if not passed:
        failures.append(label)


def refused(status, call, *args, **kwargs):
    try:
        call(*args, **kwargs)
    except s.PeopleError as error:
        return error.status == status
    return False


settings = c.read_settings()
digest, salt = c.hash_password('matkhauchu1')
settings['auth'] = {'username': 'Sếp Vương', 'password_hash': digest, 'salt': salt}
c.write_settings(settings)
OWNER = s.owner_actor()

check('nothing on disk before the first invitation', not s.exists() and s.list_users(OWNER) == [] and s.rev() == 0
      and s.groups(OWNER) == [] and s.tick() == 0 and not s.exists())


# ---- Accounts ---------------------------------------------------------------------------------
def join(name):
    made = s.invite(OWNER, name)
    token = s.accept_link(made['link']['token'], 'matkhau-' + made['username'])
    return {**s.user_of_session(token), 'token': token, 'link': made['link']['token']}


first = s.invite(OWNER, '  Đỗ Thị  Lan ')
check('the sign-in name comes from the name', first['username'] == 'dothilan' and first['name'] == 'Đỗ Thị Lan', first)
link = first['link']['token']
check('opening and reloading the link does not use it up', s.link_state(link)['state'] == 'open' == s.link_state(link)['state'])
check('the page shows the sign-in name', s.link_state(link)['username'] == 'dothilan')
check('a short password is refused and the link still works', refused(400, s.accept_link, link, 'ngan') and s.link_state(link)['state'] == 'open')
lan = {**s.user_of_session(s.accept_link(link, 'matkhaulan')), 'token': ''}
check('a link works once', s.link_state(link) == {'state': 'used', 'username': 'dothilan'} and refused(410, s.accept_link, link, 'matkhaukhac'))
raw = s.db_path().read_bytes() + b''.join(p.read_bytes() for p in s.db_path().parent.glob('people.sqlite3-wal'))
check('neither link nor password is on disk', link.encode() not in raw and b'matkhaulan' not in raw)
check('a second Lan gets another name', s.invite(OWNER, 'Do Thi Lan')['username'] == 'dothilan2')
check('nobody takes a word that means the owner, and none hints at the sign-in name', [s.invite(OWNER, name)['username'] for name in
      ('Chủ', 'Owner', 'Admin', 'Sếp Vương')] == ['chu2', 'owner2', 'admin2', 'sepvuong'])
late = s.invite(OWNER, 'Trễ')['link']['token']
with s._writing() as conn:
    conn.execute('UPDATE invites SET expires = ? WHERE hash = ?', (time.time() - 1, s._digest(late)))
check('a link expires', s.link_state(late)['state'] == 'expired' and refused(410, s.accept_link, late, 'matkhaudai'))
check('staff cannot run accounts', all(refused(403, call, lan, *more) for call, more in (
    (s.invite, ('X',)), (s.reset_link, (lan['id'],)), (s.set_locked, (lan['id'], False)), (s.delete_user, (lan['id'],)),
    (s.list_users, ()), (s.overview, ()), (s.create_group, ('X', [])))))

minh = join('Minh')
check('sign in', bool(s.sign_in('minh', 'matkhau-minh')) and not s.sign_in('minh', 'sai') and not s.sign_in('khongco', 'x' * 9))
old = s.reset_link(OWNER, minh['id'])['link']['token']
check('a reset ends sessions and the old password', s.user_of_session(minh['token']) is None and not s.sign_in('minh', 'matkhau-minh'))
new = s.reset_link(OWNER, minh['id'])['link']['token']
check('only the newest link works', s.link_state(old)['state'] == 'gone' and s.link_state(new)['state'] == 'open')
minh['token'] = s.accept_link(new, 'matkhau-minh')
s.set_locked(OWNER, minh['id'], True)
check('a lock is immediate', s.user_of_session(minh['token']) is None and not s.sign_in('minh', 'matkhau-minh'))
check('a lock kills an open link too', refused(400, s.reset_link, OWNER, minh['id']))
s.set_locked(OWNER, minh['id'], False)
minh['token'] = s.sign_in('minh', 'matkhau-minh')
other = s.sign_in('minh', 'matkhau-minh')
check('own password change needs the old one', refused(403, s.change_password, minh, minh['token'], 'sai', 'matkhaumoi'))
s.change_password(minh, minh['token'], 'matkhau-minh', 'matkhaumoi')
bay = join('Bảy')
real_hash = c.hash_password


def owner_steps_in(*args):
    c.hash_password = real_hash
    s.reset_link(OWNER, bay['id'])
    return real_hash(*args)


# The verify step hashes too, so the owner's reset is placed at the second hash: after the check, before the write.
c.hash_password = lambda *args: (setattr(c, 'hash_password', owner_steps_in), real_hash(*args))[1]
check('a password changed while the owner takes it away does not come back',
      refused(401, s.change_password, bay, bay['token'], 'matkhau-bay', 'matkhaumoi') and not s.sign_in('bay', 'matkhaumoi'))
c.hash_password = real_hash
before = s.rev()
s.sign_out('khong co phien nay')
check('signing out without a session changes nothing', s.rev() == before)
check('and signs out the other devices', s.user_of_session(other) is None and s.user_of_session(minh['token']) is not None)

# ---- Groups -----------------------------------------------------------------------------------
hoa, ngoai = join('Hoa'), join('Ngoài')
g = s.create_group(OWNER, 'Kho', [lan['id'], minh['id']], lead=lan['id'])
rieng = s.create_group(OWNER, 'Kế toán', [ngoai['id']])
secret = s.send(OWNER, rieng, 'lương tháng này')
early = s.send(lan, g, 'Tin cũ mật khẩu wifi @minh @chu')
check('mentions reach the people named', any(n['kind'] == 'mention' and n['by'] == 'Đỗ Thị Lan' for n in s.notices(minh))
      and any(n['kind'] == 'mention' for n in s.notices(OWNER)))
for label, call, args in (
        ('read', s.messages, ()), ('open', s.group_view, ()), ('search', s.search, ('luong',)), ('write', s.send, ('hi',)),
        ('mute', s.set_muted, (True,)), ('mark', s.mark_read, (1,)), ('tasks', s.tasks, ()),
        ('add', s.add_member, (lan['id'],)), ('leave', s.remove_member, (lan['id'],)), ('erase', s.remove_message, (secret,)),
        ('rename', lambda a, gid: s.update_group(a, gid, name='x'), ())):
    check(f'an outsider cannot {label}', refused(404, call, lan, rieng, *args))
check('only own groups are listed', [x['name'] for x in s.groups(lan)] == ['Kho'] and len(s.groups(OWNER)) == 2)
check('a message of another group cannot be erased through one\'s own', refused(404, s.remove_message, lan, g, secret))
quote = s.send(lan, g, 'trích', reply_to=secret)
check('nor quoted', 'reply' not in s.messages(lan, g)['messages'][-1])

check('a plain member manages nothing', refused(403, s.add_member, minh, g, hoa['id']) and refused(403, s.remove_member, minh, g, lan['id'])
      and refused(403, lambda: s.update_group(minh, g, name='x')) and refused(403, s.set_lead, lan, g, minh['id'], True))
check('a leader cannot switch the assistant on', refused(403, lambda: s.update_group(lan, g, ai_on=True)) and refused(403, lambda: s.update_group(lan, g, ai_folder='x')))
check('members do not see who else works here', 'others' not in s.group_view(minh, g) and 'ai_folder' not in s.group_view(lan, g))
s.add_member(lan, g, hoa['id'])
check('a newcomer starts at their own arrival', [m['kind'] for m in s.messages(hoa, g)['messages']] == ['system'])
check('search too', s.search(hoa, g, 'wifi') == [] and len(s.search(lan, g, 'mat khau')) == 1)
s.send(minh, g, 'như tin trước', reply_to=early)
check('and quoted replies', 'reply' not in s.messages(hoa, g)['messages'][-1] and s.messages(lan, g)['messages'][-1]['reply']['text'].startswith('Tin cũ'))
check('erasing an old message is refused to a newcomer', refused(404, s.remove_message, hoa, g, early))
check('a wild-card search finds nothing', s.search(lan, g, '%%') == [] and s.search(lan, g, '__') == [])

mine = s.send(minh, g, 'nhầm rồi')
check('a member erases only their own', refused(403, s.remove_message, hoa, g, mine))
s.remove_message(minh, g, mine)
last = s.messages(lan, g)['messages'][-1]
check('an erased message is gone for good', last['removed'] and last['text'] == '' and s.search(lan, g, 'nham roi') == [])
s.mark_read(minh, g, 10 ** 9)
s.send(lan, g, 'mới')
check('unread counts others\' messages', next(x for x in s.groups(minh) if x['id'] == g)['unread'] == 1
      and next(x for x in s.groups(lan) if x['id'] == g)['unread'] == 0)

check('a guess at the sign-in name is not confirmed', s.messages(lan, g)['messages'][-1]['mentions'] == []
      if s.send(lan, g, 'gọi @sepvuong thử') else False)
check('both words call the owner', s.messages(lan, g)['messages'][-1]['mentions'] == ['owner'] if s.send(lan, g, '@owner ơi') else False)

# The owner's own messages, and lines from before the sign-in name was hidden.
own = s.send(OWNER, g, 'chỉ đạo của chủ')
seen = s.messages(lan, g)['messages'][-1]
check('the owner is called Chủ', seen['name'] == 'Chủ' and s.group_view(lan, g)['owner'] == {'id': 'owner', 'name': 'Chủ', 'username': 'chu'})
check('a leader cannot take back what the owner said', not seen['can_remove'] and refused(403, s.remove_message, lan, g, own))
theirs = s.send(minh, g, 'của Minh')
check('but a member\'s message, yes', s.messages(lan, g)['messages'][-1]['can_remove'] and s.remove_message(lan, g, theirs) is None)
check('and the owner everything', all(m['can_remove'] for m in s.messages(OWNER, g)['messages'] if m['kind'] == 'text' and not m['removed']))
s.remove_message(OWNER, g, own)
old_line = s.send(minh, g, 'nhờ @SepVuong xem')
with s._writing() as conn:
    ai_line = s._post(conn, g, 'ai', 'ai', 'Sếp Vương đã dặn vậy')
    conn.execute("DELETE FROM meta WHERE k = 'owner_hidden'")
s.close()
texts = {m['id']: m['text'] for m in s.messages(lan, g)['messages']}
check('old lines lose the name once', texts[old_line] == 'nhờ @chu xem' and texts[ai_line] == 'Chủ đã dặn vậy')

# ---- Space for files
box = s.files_dir()
box.mkdir(exist_ok=True)


def with_file(who, size, number):
    item = {'id': f'f{number:032x}', 'name': 'a.bin', 'size': size, 'image': ''}
    (box / item['id']).write_bytes(b'1')
    return s.send(who, g, '', files=[item]), box / item['id']


first_file, on_disk = with_file(minh, s.FILES_QUOTA - 10, 1)
check('files up to the limit', on_disk.exists())
check('and not a byte more', refused(413, with_file, minh, 11, 2) and bool(with_file(minh, 10, 3)))
check('each person has their own, the owner no limit', bool(with_file(lan, 11, 4)) and bool(with_file(OWNER, s.FILES_QUOTA + 1, 5)))
s.remove_message(OWNER, g, first_file)
check('the owner takes a message back: the file is gone and the space is free', not on_disk.exists() and bool(with_file(minh, 11, 6)))
stray = box / ('f' + 'a' * 32)
stray.write_bytes(b'1')
check('a file being written is left alone', s.sweep_files() == 0 and stray.exists())
for path in box.iterdir():
    os.utime(path, (1, 1))
kept = {row for row in os.listdir(box)} - {stray.name, f'f{2:032x}'}
check('an old one nobody owns goes, the others stay', s.sweep_files() == 2 and set(os.listdir(box)) == kept)

# ---- Tasks ------------------------------------------------------------------------------------
now = time.time()
t = s.create_task(lan, {'title': 'Đếm kho', 'group_id': g, 'assignee': minh['id'], 'due': now + 3600})
card = s.messages(minh, g)['messages'][-1]
check('a group task becomes a card', card['kind'] == 'task' and card['task']['assignee_name'] == 'Minh' and card['task']['can_status'] and not card['task']['can_edit'])
check('the person is told', any(n['kind'] == 'assigned' and n['title'] == 'Đếm kho' for n in s.notices(minh)))
check('only inside the group', refused(400, s.create_task, lan, {'title': 'x', 'group_id': g, 'assignee': ngoai['id']})
      and refused(400, s.create_task, lan, {'title': 'x', 'assignee': minh['id']}) and refused(404, s.create_task, ngoai, {'title': 'x', 'group_id': g}))
check('others cannot touch it', refused(403, s.update_task, hoa, t, {'status': 'done'}) and refused(404, s.update_task, ngoai, t, {'status': 'done'})
      and refused(403, s.update_task, minh, t, {'title': 'khác'}) and refused(403, s.update_task, minh, t, {'status': 'cancelled'}))
check('stuck needs a reason', refused(400, s.update_task, minh, t, {'status': 'blocked'}))
s.update_task(minh, t, {'status': 'blocked', 'reason': 'thiếu chìa khoá'})
check('the owner hears what is stuck', any(n['kind'] == 'blocked' for n in s.notices(OWNER)))
board = {p['name']: p for p in s.overview(OWNER)}
check('and sees it per person', board['Minh']['blocked'][0]['reason'] == 'thiếu chìa khoá' and not board['Hoa']['blocked'])
a = s.create_task(lan, {'title': 'Kệ A', 'parent_id': t, 'assignee': minh['id']})
b = s.create_task(minh, {'title': 'Kệ B', 'parent_id': t, 'assignee': hoa['id']})
s.update_task(minh, t, {'status': 'todo'})
s.update_task(minh, a, {'status': 'doing'})
state = lambda: s.messages(lan, g)['messages'][-1]['task']  # noqa: E731
check('the card starts with its first part', state()['status'] == 'doing' and len(state()['children']) == 2)
s.update_task(minh, a, {'status': 'done'})
s.update_task(hoa, b, {'status': 'done'})
check('and ends with the last', state()['status'] == 'done')
s.update_task(hoa, b, {'status': 'doing'})
check('and reopens with one', state()['status'] == 'doing')
check('no third level', refused(400, s.create_task, minh, {'title': 'x', 'parent_id': a}))
other_task = s.create_task(ngoai, {'title': 'sổ quỹ', 'group_id': rieng})
check('a part cannot hang under another group\'s task', refused(404, s.create_task, lan, {'title': 'x', 'parent_id': other_task}))

p = s.create_task(minh, {'title': 'đi khám', 'private': True, 'remind': now - 1, 'due': now - 1})
check('a private task shows to nobody else', refused(404, s.update_task, OWNER, p, {'status': 'done'}) and all('đi khám' not in str(s.tasks(who)) for who in (OWNER, lan))
      and 'đi khám' not in str(s.overview(OWNER)) and {x['name']: x['private'] for x in s.overview(OWNER)}['Minh'] == 1)
check('private is for oneself', refused(400, s.create_task, lan, {'title': 'x', 'private': True, 'group_id': g}))
made = s.tick()
check('reminder and overdue once each', made == 2 and s.tick() == 0 and {'reminder', 'overdue'} <= {n['kind'] for n in s.notices(minh)}
      and not any(n['kind'] == 'overdue' for n in s.notices(OWNER)), made)

r = s.create_task(minh, {'title': 'gọi khách', 'due': now - 86400 * 3, 'repeat': 'day', 'remind': now - 86400 * 3 - 600})
check('repeating needs a date', refused(400, s.create_task, minh, {'title': 'x', 'repeat': 'day'}) and refused(400, s.update_task, minh, r, {'due': None}))
s.update_task(minh, r, {'status': 'done'})
s.update_task(minh, r, {'status': 'todo'})
s.update_task(minh, r, {'status': 'done'})
again = [x for x in s.tasks(minh) if x['title'] == 'gọi khách' and x['status'] == 'todo']
check('done once, one next round in the future', len(again) == 1 and again[0]['due'] > now and round(again[0]['due'] - again[0]['remind']) == 600, again)
import localefmt  # noqa: E402
from datetime import datetime  # noqa: E402
jan31 = datetime(2027, 1, 31, 9, 0, tzinfo=localefmt.tz()).timestamp()
feb = datetime.fromtimestamp(s.next_due(jan31, 'month', jan31), localefmt.tz())
check('the 31st falls on the last day of February', (feb.month, feb.day, feb.hour) == (2, 28, 9), feb)
check('bad dates and states are refused', refused(400, s.create_task, minh, {'title': 'x', 'due': 'nan'}) and refused(400, s.create_task, minh, {'title': 'x', 'due': 'mai'})
      and refused(400, s.update_task, minh, r, {'status': 'xong'}))

# ---- Leaving ----------------------------------------------------------------------------------
s.set_lead(OWNER, g, minh['id'], True)
check('one leader cannot put another out', refused(403, s.remove_member, lan, g, minh['id']))
s.remove_member(OWNER, g, minh['id'])
check('out means out at once', refused(404, s.messages, minh, g) and refused(404, s.update_task, minh, t, {'status': 'done'})
      and s.groups(minh) == [] and 'Đếm kho' not in str(s.tasks(minh)) and 'Đếm kho' not in str(s.notices(minh)))
s.add_member(lan, g, minh['id'])
check('coming back starts fresh', len(s.messages(minh, g)['messages']) == 1)
s.remove_member(hoa, g, hoa['id'])
check('anybody may leave', s.groups(hoa) == [])
s.delete_user(OWNER, lan['id'])
check('a deleted person is gone, their words stay', refused(404, s.messages, lan, g) and 'Đỗ Thị Lan' in {m['name'] for m in s.messages(OWNER, g)['messages'] if m['kind'] == 'text'}
      and s.invite(OWNER, 'Đỗ Thị Lan')['username'] == 'dothilan')
s.close_group(OWNER, g)
check('a closed group is closed to all', refused(404, s.messages, minh, g) and refused(404, s.messages, OWNER, g) and 'Đếm kho' not in str(s.overview(OWNER)))

print('failed:', failures)
raise SystemExit(1 if failures else 0)
