"""Undo in a Coding session never loses a file.

    python tests/run.py coding_undo_keeps_files

Each case takes a restore point, changes the folder the way a model or a person would, undoes, and
then looks at the disk. Two rules are checked everywhere:
  - no bytes that were on disk before the Undo are gone from both the disk and the safety point;
  - a file that could not go back is still as it was, and the answer names it.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json, os, shutil, subprocess, sys, tempfile, threading  # noqa: E401
from pathlib import Path

STATE_DIR = tempfile.mkdtemp(prefix='naota-undo-')
os.environ['NAOTA_STATE_DIR'] = STATE_DIR

import coding_checkpoint as cc  # noqa: E402

failures = []


def check(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


if not shutil.which('git'):
    print('OK - test_coding_undo_keeps_files: bỏ qua trên máy không có git')
    sys.exit(0)

LIMIT = 200_000
cc.FILE_TOI_DA_MB = LIMIT / (1 << 20)
SMALL, BIG = b's' * 1000, b'B' * (LIMIT + 1000)


class Folder:
    """One working folder with its own session."""

    def __init__(self, name):
        self.sid = name
        self.path = Path(STATE_DIR) / 'ws' / name
        self.path.mkdir(parents=True)

    def put(self, rel, content):
        target = self.path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return target

    def mark(self):
        cc.luot_moi(self.sid)
        warning = cc.tao_neu_can(self.sid, str(self.path), 'test')
        if warning:
            print('     ' + warning)
        return cc.danh_sach(self.sid)[0]['id']

    def undo(self, mark, **options):
        cc.ghi_nhan_hoat_dong(self.sid)
        try:
            return cc.khoi_phuc(self.sid, mark, **options)
        except cc.LoiMoc as refusal:
            return {'da_tra': [], 'giu_nguyen': [], 'loi': str(refusal)}

    def files(self):
        found = {}
        for path in self.path.rglob('*'):
            if path.is_file() and '.git' not in path.relative_to(self.path).parts:
                found[path.relative_to(self.path).as_posix()] = path.read_bytes()
        return found

    def git(self, *args, where=''):
        identity = ['-c', 'user.name=a', '-c', 'user.email=a@a']
        subprocess.run(['git', '-C', str(self.path / where), *identity, *args], capture_output=True)


def named(outcome, rel):
    return any(entry.startswith(rel) for entry in outcome['giu_nguyen'])


# ---- size limit, both directions
ws = Folder('shrink')
ws.put('gia.csv', BIG)
point = ws.mark()
ws.put('gia.csv', SMALL)
seen = cc.thay_doi(ws.sid, point)['file']
check('a big file cut down is listed with a reason', [bool(row.get('vi_sao')) for row in seen] == [True])
out = ws.undo(point)
check('a file that was too big for the point is not deleted', ws.files() == {'gia.csv': SMALL})
check('and it is named', named(out, 'gia.csv') and out['da_tra'] == [])
check('its diff says why there is none', 'không so được' in cc.diff_file(ws.sid, point, 'gia.csv'))

ws = Folder('grow')
ws.put('gia.csv', SMALL)
point = ws.mark()
ws.put('gia.csv', BIG)
out = ws.undo(point)
check('a file grown past the limit is not overwritten', ws.files() == {'gia.csv': BIG})
check('and it is named', named(out, 'gia.csv'))
out = ws.undo(point, chi_file='gia.csv')
check('not even when that one file is chosen', ws.files() == {'gia.csv': BIG} and named(out, 'gia'))

ws = Folder('newbig')
ws.put('a.txt', SMALL)
point = ws.mark()
ws.put('phim.mp4', BIG)
out = ws.undo(point)
check('a new file too big to save stays and is named', 'phim.mp4' in ws.files() and named(out, 'phim'))

ws = Folder('biggone')
ws.put('a.txt', SMALL)
ws.put('kho.zip', BIG)
point = ws.mark()
(ws.path / 'kho.zip').unlink()
check('a big file that vanished is named', named(ws.undo(point), 'kho.zip'))

ws = Folder('bigcase')
ws.put('Kho.zip', BIG)
point = ws.mark()
os.rename(ws.path / 'Kho.zip', ws.path / 'x')
os.rename(ws.path / 'x', ws.path / 'KHO.zip')
ws.put('KHO.zip', SMALL)
out = ws.undo(point)
if (ws.path / 'kho.zip').exists():  # a disk that ignores letter case
    check('nor when its name changed case as well', ws.files() == {'KHO.zip': SMALL})
check('the big file is named either way', named(out, 'KHO.zip') or named(out, 'Kho.zip'))

# ---- .gitignore changes
ws = Folder('unignore')
ws.put('.gitignore', b'.env\ndata/\n')
ws.put('.env', b'KHOA')
ws.put('data/kh.db', b'KHACH')
point = ws.mark()
ws.put('.gitignore', b'node_modules\n')
out = ws.undo(point)
left = ws.files()
check('files no longer ignored survive', left.get('.env') == b'KHOA' and left.get('data/kh.db') == b'KHACH')
check('.gitignore itself went back', left['.gitignore'] == b'.env\ndata/\n')
check('the unsaved ones are named', named(out, '.env') and named(out, 'data/kh.db'))

ws = Folder('nowignored')
ws.put('config.json', b'{"a": 1}')
point = ws.mark()
ws.put('config.json', b'{"a": 2}')
ws.put('.gitignore', b'config.json\n')
out = ws.undo(point)
check('a file changed and then ignored still goes back', ws.files() == {'config.json': b'{"a": 1}'})
ws.undo(out['moc_truoc_khi_hoan_tac'])
check('and that Undo can be undone', ws.files().get('config.json') == b'{"a": 2}')

ws = Folder('manyignored')
saved_cap, cc.LEFT_OUT_CAP = cc.LEFT_OUT_CAP, 3
ws.put('.gitignore', b'data/\n*.log\n')
for number in range(8):
    ws.put(f'data/sau/{number}.db', b'KHACH')
ws.put('src/a.py', b'1')
ws.put('src/x.log', b'log')
point = ws.mark()
ws.put('.gitignore', b'')
ws.put('src/new.py', b'model')
ws.undo(point)
left = ws.files()
check('ignored files recorded by folder survive too', sum(name.startswith('data/') for name in left) == 8)
check('a new file beside an ignored one is removed', 'src/new.py' not in left and 'src/x.log' in left)
cc.LEFT_OUT_CAP = saved_cap

# ---- names
ws = Folder('case')
ws.put('README.md', b'doc')
ws.put('Anh/logo.txt', b'logo')
point = ws.mark()
os.rename(ws.path / 'README.md', ws.path / 'x')
os.rename(ws.path / 'x', ws.path / 'Readme.md')
ws.put('Readme.md', b'doc 2')
os.rename(ws.path / 'Anh', ws.path / 'y')
os.rename(ws.path / 'y', ws.path / 'ANH')
out = ws.undo(point)
check(
    'renames that only change letter case go back, nothing lost',
    ws.files() == {'README.md': b'doc', 'Anh/logo.txt': b'logo'},
)

ws = Folder('names')
odd = ['tiếng việt.txt', 'a [1].bin', "nháy ' đơn.txt", ':(glob)x' if os.name != 'nt' else 'x;y']
for name in odd:
    ws.put(name, b'1')
ws.put('a 1.bin', b'nho')
ws.put('big[1].bin', BIG)
ws.put('big1.bin', b'nho')
point = ws.mark()
for name in [*odd, 'big1.bin']:
    ws.put(name, b'2')
ws.undo(point)
left = ws.files()
check('odd file names go back', all(left.get(name) == b'1' for name in odd))
check('brackets in a big file name do not leave out its neighbour', left['big1.bin'] == b'nho')

# ---- links
ws = Folder('links')
outside = Path(STATE_DIR) / 'ngoai'
outside.mkdir()
(outside / 'a.txt').write_bytes(b'NGOAI')
ws.put('data.txt', b'KHACH HANG')
ws.put('d/a.txt', b'trong')
ws.put('was.txt', b'that')
point = ws.mark()
try:
    os.symlink('data.txt', ws.path / 'link.txt')
    (ws.path / 'was.txt').unlink()
    os.symlink('data.txt', ws.path / 'was.txt')
    shutil.rmtree(ws.path / 'd')
    os.symlink(outside, ws.path / 'd', target_is_directory=True)
    linked = True
except OSError:
    linked = False
    print('bỏ qua: máy này không cho tạo liên kết')
if linked:
    out = ws.undo(point, an_toan=False)
    check('the target of a new link survives', (ws.path / 'data.txt').read_bytes() == b'KHACH HANG')
    check('nothing is written through a link', (outside / 'a.txt').read_bytes() == b'NGOAI')
    check('links stay links', all((ws.path / name).is_symlink() for name in ('link.txt', 'was.txt', 'd')))
    check('links are named', all(named(out, name) for name in ('link.txt', 'was.txt', 'd')))
    out = ws.undo(point, chi_file='d/a.txt')
    check('nor when that one file is chosen', (outside / 'a.txt').read_bytes() == b'NGOAI')
if os.name == 'nt':
    ws = Folder('junction')
    ws.put('d/a.txt', b'trong')
    point = ws.mark()
    shutil.rmtree(ws.path / 'd')
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(ws.path / 'd'), str(outside)], capture_output=True)
    ws.undo(point, an_toan=False)
    check('nothing is written through a junction', (outside / 'a.txt').read_bytes() == b'NGOAI')
    os.rmdir(ws.path / 'd')

# ---- a full store
ws = Folder('full')
ws.put('a.txt', b'goc')
ws.put('giu.txt', b'giu')
first = ws.mark()
for number in range(7):
    ws.put('a.txt', b'v%d' % number)
    ws.mark()
ws.put('moi.txt', b'moi')
(ws.path / 'giu.txt').unlink()
saved_limit, cc.KHO_TOI_DA_MB = cc.KHO_TOI_DA_MB, 0.0001
out = ws.undo(first)
check('a full store keeps the point being restored', ws.files() == {'a.txt': b'goc', 'giu.txt': b'giu'})
check('and still makes the safety point', bool(out.get('moc_truoc_khi_hoan_tac')))
cc.KHO_TOI_DA_MB = saved_limit
if out.get('moc_truoc_khi_hoan_tac'):
    ws.undo(out['moc_truoc_khi_hoan_tac'])
check('from which everything comes back', ws.files() == {'a.txt': b'v6', 'moi.txt': b'moi'})
ws.put('a.txt', b'sau khi don kho')
ws.mark()
check('points can still be made after the clean-up', len(cc.danh_sach(ws.sid)) > 1)

ws = Folder('oldest')
saved_keep, cc.GIU_MOC = cc.GIU_MOC, 2
ws.put('a.txt', b'1')
first = ws.mark()
ws.put('a.txt', b'2')
ws.mark()
out = ws.undo(first)
check('the oldest allowed point can be restored', ws.files() == {'a.txt': b'1'} and out['da_tra'] == ['a.txt'])
cc.GIU_MOC = saved_keep

# ---- the safety point fails
ws = Folder('nosafety')
ws.put('a.txt', b'1')
point = ws.mark()
ws.put('a.txt', b'2')
ws.put('moi.txt', b'moi')
real_git = cc._git


def broken_git(args, *rest, **options):
    if 'commit-tree' in args:
        raise cc.LoiMoc('đĩa đầy')
    return real_git(args, *rest, **options)


cc._git = broken_git
out = ws.undo(point)
cc._git = real_git
check('without a safety point nothing changes', ws.files() == {'a.txt': b'2', 'moi.txt': b'moi'})
check('and the user is told', 'Chưa hoàn tác gì' in out.get('loi', '') and 'đĩa đầy' in out['loi'])

# ---- exact bytes
ws = Folder('bytes')
ws.git('init', '-q')
ws.put('.gitattributes', b'* text=auto\n*.psd filter=lfs -text\n')
ws.put('a.txt', b'1\r\n2\r\n')
ws.put('a.psd', b'ANH THAT')
ws.git('config', 'filter.lfs.clean', 'echo POINTER')
home = Path(STATE_DIR) / 'home'
home.mkdir()
(home / '.gitconfig').write_text('[filter "lfs"]\n\tclean = echo POINTER\n\trequired = true\n')
old_home, os.environ['HOME'] = os.environ.get('HOME'), str(home)
point = ws.mark()
ws.put('a.txt', b'x')
ws.put('a.psd', b'x')
ws.undo(point)
if old_home is None:
    del os.environ['HOME']
else:
    os.environ['HOME'] = old_home
left = ws.files()
check('line endings come back as they were', left['a.txt'] == b'1\r\n2\r\n')
check('a Git LFS file comes back whole, not as a pointer', left['a.psd'] == b'ANH THAT')

# ---- shapes
ws = Folder('shapes')
ws.put('a', b'file')
ws.put('b/c', b'trong')
point = ws.mark()
(ws.path / 'a').unlink()
ws.put('a/moi', b'moi')
shutil.rmtree(ws.path / 'b')
ws.put('b', b'file moi')
ws.undo(point)
check('a file and a folder that swapped places go back', ws.files() == {'a': b'file', 'b/c': b'trong'})

ws = Folder('nested')
ws.put('sub/f', b'1')
ws.git('init', '-q', where='sub')
ws.git('add', '-A', where='sub')
ws.git('commit', '-qm', 'x', where='sub')
point = ws.mark()
ws.put('sub/f', b'2')
ws.undo(point)
check('files of a nested repository go back', ws.files() == {'sub/f': b'1'})

ws = Folder('build')
ws.put('build/nguon.py', b'1')
ws.put('node_modules/x.js', b'1')
ws.put('a.txt', b'1')
point = ws.mark()
shutil.rmtree(ws.path / 'build')
shutil.rmtree(ws.path / 'node_modules')
out = ws.undo(point)
check('a build folder that vanished is named, node_modules is not', len(out['giu_nguyen']) == 1)

if os.name != 'nt':
    ws = Folder('mode')
    ws.put('chay.sh', b'echo 1').chmod(0o755)
    point = ws.mark()
    (ws.path / 'chay.sh').unlink()
    ws.undo(point)
    check('a script is executable again', os.access(ws.path / 'chay.sh', os.X_OK))
else:
    import ctypes

    ws = Folder('locked')
    ws.put('a.txt', b'1')
    held = ws.put('b.txt', b'1')
    opened = ctypes.windll.kernel32.CreateFileW(str(held), 0x80000000, 0, None, 3, 0, None)
    point = ws.mark()
    ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(opened))
    ws.put('a.txt', b'2')
    ws.put('b.txt', b'2')
    out = ws.undo(point)
    check('a locked file does not cost the whole point', ws.files() == {'a.txt': b'1', 'b.txt': b'2'})
    check('and is named', named(out, 'b.txt'))

# ---- one odd path must not cost the folder its point
ws = Folder('longpath')
deep = '/'.join(['thu-muc-ten-rat-dai-de-vuot-gioi-han'] * 9) + '/f.txt'
try:
    ws.put(deep, b'1')
    ws.put('a.txt', b'1')
    point = ws.mark()
    ws.put('a.txt', b'2')
    ws.put(deep, b'2')
    ws.undo(point)
    check('a path longer than 260 characters goes back', set(ws.files().values()) == {b'1'})
except FileNotFoundError:
    print('bỏ qua: máy này không cho đường dẫn dài')

ws = Folder('device')
ws.put('a.txt', b'1')
odd_file = '\\\\?\\' + str(ws.path / 'nul') if os.name == 'nt' else str(ws.path / 'ong')
if os.name == 'nt':
    Path(odd_file).write_bytes(b'hi')
else:
    os.mkfifo(odd_file)
point = ws.mark()
ws.put('a.txt', b'2')
(ws.path / 'b.txt').write_bytes(b'moi')
ws.undo(point)
check('a device name or a pipe does not stop Undo', (ws.path / 'a.txt').read_bytes() == b'1')
os.unlink(odd_file)

# ---- damage in the store
for damage in (b'', b'\0' * 64, b'rac'):
    ws = Folder(f'index{len(damage)}')
    ws.put('a.txt', b'1')
    point = ws.mark()
    ws.put('a.txt', b'2')
    cc._index(str(ws.path)).write_bytes(damage)
    ws.undo(point)
    check(f'a damaged index ({len(damage)} bytes) is rebuilt', ws.files() == {'a.txt': b'1'})

ws = Folder('badblob')
ws.put('a.txt', b'ban goc')
point = ws.mark()
ws.put('a.txt', b'ban nay, chua co o dau khac')
cc.thay_doi(ws.sid, point)  # brings the present bytes into the store
blob = cc._blob_id(ws.path / 'a.txt')
stored = cc.KHO / 'objects' / blob[:2] / blob[2:]
os.chmod(stored, 0o644)
stored.write_bytes(b'')
out = ws.undo(point)
check('a damaged saved copy is stored anew before the Undo', ws.files() == {'a.txt': b'ban goc'})
ws.undo(out['moc_truoc_khi_hoan_tac'])
check('so nothing is lost', ws.files() == {'a.txt': b'ban nay, chua co o dau khac'})
real_blob, cc._blob = cc._blob, lambda blob: b''
out = ws.undo(point)
cc._blob = real_blob
check('no readable saved copy, no change', ws.files() == {'a.txt': b'ban nay, chua co o dau khac'})
check('and the store keeps its good copy', real_blob(blob) == b'ban nay, chua co o dau khac')

ws = Folder('deepswap')
ws.put('a', b'file')
point = ws.mark()
(ws.path / 'a').unlink()
ws.put('a/b/c.txt', b'moi')
ws.undo(point)
check('a file replaced by a tree of folders goes back', ws.files() == {'a': b'file'})

ws = Folder('newignored')
ws.put('a.txt', b'1')
point = ws.mark()
ws.put('.gitignore', b'rac.txt\n')
ws.put('rac.txt', b'moi')
check('a new ignored file is named', named(ws.undo(point), 'rac.txt'))

if linked:
    ws = Folder('linkedto')
    ws.put('m.py', b'ma')
    point = ws.mark()
    os.rename(ws.path / 'm.py', ws.path / 'o.py')
    os.symlink('o.py', ws.path / 'm.py')
    out = ws.undo(point)
    check('a file some link leads to is not deleted', (ws.path / 'm.py').read_bytes() == b'ma')
    check('both are named', named(out, 'o.py') and named(out, 'm.py'))

# ---- state folder inside the working folder
ws = Folder('selfstore')
places = cc.GOC, cc.KHO, cc.SO
cc.GOC = ws.path / 'server' / 'checkpoints'
cc.KHO, cc.SO = cc.GOC / 'store', cc.GOC / 'so.json'
ws.put('a.txt', b'1')
point = ws.mark()
ws.put('a.txt', b'2')
ws.mark()
out = ws.undo(point)
check('the store does not snapshot or undo itself', out['da_tra'] == ['a.txt'] and not out['giu_nguyen'])
check('and its points survive', len(cc.danh_sach(ws.sid)) == 3)
cc.GOC, cc.KHO, cc.SO = places

# ---- a point made by an earlier version has no left-out list
ws = Folder('legacy')
ws.put('a.txt', b'1')
point = ws.mark()
ledger = cc._load_ledger()
entry = ledger[ws.sid][0]
tree = cc._git(['rev-parse', entry['commit'] + '^{tree}'], str(ws.path)).decode().strip()
entry['commit'] = cc._git(['commit-tree', tree, '-m', 'naota cu'], str(ws.path)).decode().strip()
cc._git(['update-ref', entry['ref'], entry['commit']], str(ws.path))
cc._save_ledger(ledger)
ws.put('a.txt', b'2')
ws.put('co-the-co-san.csv', b'?')
out = ws.undo(point)
check('an old point still restores content', ws.files()['a.txt'] == b'1')
check('but never deletes on a guess', named(out, 'co-the-co-san.csv') and len(ws.files()) == 2)

# ---- Undo of an Undo through the safe path, as the button does it
ws = Folder('redo')
ws.put('a.txt', b'1')
point = ws.mark()
ws.put('a.txt', b'2')
ws.put('moi.txt', b'moi')
out = ws.undo(point)
cc._LAST_ACTIVE[ws.sid] = 0.0  # long ago: only the record of what Undo wrote speaks for the file
cc.khoi_phuc(ws.sid, out['moc_truoc_khi_hoan_tac'])
check('the button can undo its own Undo', ws.files() == {'a.txt': b'2', 'moi.txt': b'moi'})

# ---- a restart or an update of the server between the work and the Undo


def later_process(code):
    """Run `code` in a fresh Python on the same state folder, the way a restarted server would."""
    start = 'import sys, json, coding_checkpoint as cc; '
    done = subprocess.run(
        [sys.executable, '-c', start + code],
        capture_output=True,
        env={**os.environ, 'PYTHONPATH': str(SERVER), 'PYTHONIOENCODING': 'utf-8'},
        text=True,
        encoding='utf-8',
    )
    if done.returncode:
        print(done.stderr[-600:])
    return json.loads(done.stdout or '{}')


def undo_after_restart(folder, mark):
    call = f'cc.khoi_phuc({folder.sid!r}, {mark!r})'
    return later_process(f'sys.stdout.write(json.dumps({call}))')


for record in ('kept', 'missing', 'broken'):
    ws = Folder('restart-' + record)
    ws.put('a.txt', b'1')
    ws.put('b.txt', b'1')
    ws.put('nguoi.txt', b'1')
    ws.put('mat.txt', b'1')
    point = ws.mark()
    cc.ghi_nhan_hoat_dong(ws.sid, ws.put('a.txt', b'2'))
    ws.put('b.txt', b'2')  # by a command, so only the time speaks for it
    (ws.path / 'mat.txt').unlink()
    cc.ghi_nhan_hoat_dong(ws.sid)
    later = cc._LAST_ACTIVE[ws.sid] + 60
    os.utime(ws.put('nguoi.txt', b'nguoi sua'), (later, later))
    if record == 'missing':  # what a server of version 1.174.0 leaves behind
        cc._activity_file(ws.sid).unlink()
    if record == 'broken':
        cc._activity_file(ws.sid).write_bytes(b'{"active"')
    out = undo_after_restart(ws, point)
    left = ws.files()
    check(f'{record} record: the user edit stays', left['nguoi.txt'] == b'nguoi sua')
    check(f'{record} record: a deleted file comes back', left.get('mat.txt') == b'1')
    if record == 'kept':
        check('Undo works after a restart', left['a.txt'] == b'1' and left['b.txt'] == b'1')
        redo = undo_after_restart(ws, out['moc_truoc_khi_hoan_tac'])
        check('and so does undoing it after another one', ws.files()['a.txt'] == b'2')
    else:
        check(f'{record} record: changed files stay', left['a.txt'] == b'2')
        reasons = [entry for entry in out['giu_nguyen'] if 'không còn ghi chép' in entry]
        check(f'{record} record: the answer says it does not know', len(reasons) == 3)
ws_file = cc._activity_file('restart-kept')
cc.don_phien('restart-kept')
check('the record goes with the session', not ws_file.exists())

# ---- the same answers for an owner who reads English
import re  # noqa: E402

import localefmt  # noqa: E402

VIETNAMESE = re.compile('[À-ỹ]')
ws = Folder('english')
ws.put('a.txt', b'1')
ws.put('big.csv', BIG)
ws.put('grow.csv', SMALL)
ws.put('.gitignore', b'.env\n')
ws.put('.env', b'k')
ws.put('late.txt', b'1')
point = ws.mark()
ws.put('big.csv', SMALL)
ws.put('grow.csv', BIG)
ws.put('.gitignore', b'x\n')
ws.put('new.bin', BIG)
cc.ghi_nhan_hoat_dong(ws.sid, ws.put('a.txt', b'2'))
later = cc._LAST_ACTIVE[ws.sid] + 60
os.utime(ws.put('late.txt', b'2'), (later, later))
real_language, localefmt.ngon_ngu_giao_dien = localefmt.ngon_ngu_giao_dien, lambda *args: 'en'
answers = [str(cc.thay_doi(ws.sid, point)['file']), cc.diff_file(ws.sid, point, 'big.csv')]
answers.append(cc.diff_file(ws.sid, point, 'a.txt'))
cc._git = broken_git
answers.append(ws.undo(point)['loi'])
cc._git = real_git
out = cc.khoi_phuc(ws.sid, point)
answers += out['giu_nguyen']
answers += [cc.danh_sach(ws.sid)[0]['ly_do'], cc._quet(str(Path.home()))[2]]
localefmt.ngon_ngu_giao_dien = real_language
said = [text.replace('đĩa đầy', '') for text in answers]
check('nothing Vietnamese is left in English answers', not any(map(VIETNAMESE.search, said)))
check('every untouched file has its reason', len(out['giu_nguyen']) == 5)
check('Vietnamese stays Vietnamese', 'quá lớn' in cc.thay_doi(ws.sid, point)['file'][-1]['vi_sao'])
pairs = [*cc._NOT_HELD.values(), *cc._CANNOT_SAVE.values(), cc._CHANGED_LATER, cc._NO_RECORD]
check(
    'every reason exists in both languages',
    all(VIETNAMESE.search(vi) and not VIETNAMESE.search(en) for vi, en in [*pairs, cc._OLD_POINT]),
)

# ---- the second tool call of a turn waits for the point
ws = Folder('waits')
ws.put('a.txt', b'1')
cc.luot_moi(ws.sid)
real_capture, started, go_on, order = cc._capture, threading.Event(), threading.Event(), []


def slow_capture(*args, **options):
    started.set()
    go_on.wait(10)
    state = real_capture(*args, **options)
    order.append('point')
    return state


def second_call():
    cc.tao_neu_can(ws.sid, str(ws.path))
    order.append('second')


cc._capture = slow_capture
first_call = threading.Thread(target=cc.tao_neu_can, args=(ws.sid, str(ws.path)))
first_call.start()
started.wait(10)
other = threading.Thread(target=second_call)
other.start()
other.join(0.3)
go_on.set()
first_call.join(30)
other.join(30)
cc._capture = real_capture
check('a second change of the same turn waits for the point', order == ['point', 'second'])

# ---- a file that goes back stays the same file: owner, permissions, and whoever holds it open
ws = Folder('same-file')
log, settings = ws.put('app.log', b'one\n'), ws.put('settings.cfg', b'old\n')
if os.name == 'nt':
    subprocess.run(['icacls', str(settings), '/grant', '*S-1-1-0:(R)'], capture_output=True)
else:
    settings.chmod(0o640)
    if os.geteuid() == 0:
        os.chown(settings, 12345, 12345)


def identity(path):
    info = os.stat(path)
    rights = b''
    if os.name == 'nt':
        rights = subprocess.run(['icacls', str(path)], capture_output=True).stdout
    return info.st_ino, info.st_uid, info.st_gid, info.st_mode, rights


was = identity(settings)
point = ws.mark()
ws.put('app.log', b'one\ntwo\n')
ws.put('settings.cfg', b'new\n')
still_open = open(log, 'ab')  # a program that keeps its log open
out = ws.undo(point)
still_open.write(b'later\n')
still_open.close()
check('both files went back', sorted(out['da_tra']) == ['app.log', 'settings.cfg'])
check('a line written later through an open handle is in the file', log.read_bytes() == b'one\nlater\n')
check('owner, mode and permissions are as before', identity(settings) == was)

if os.name != 'nt':
    script = ws.put('run.sh', b'#!/bin/sh\n')
    script.chmod(0o750)
    point = ws.mark()
    script.unlink()
    ws.undo(point)
    check('a file that comes back is runnable again', os.stat(script).st_mode & 0o100 != 0)

# ---- a SQLite database: one left open keeps working, one in use is not touched
import sqlite3  # noqa: E402

ws = Folder('sqlite')
quiet = sqlite3.connect(ws.path / 'quiet.db')
quiet.execute('create table t(x)')
quiet.execute('insert into t values (1)')
quiet.commit()
busy = sqlite3.connect(ws.path / 'busy.db')
busy.execute('pragma journal_mode=wal')
busy.execute('create table t(x)')
busy.execute('insert into t values (1)')
busy.commit()
point = ws.mark()
quiet.execute('insert into t values (2)')
quiet.commit()
busy.execute('insert into t values (2)')
busy.commit()
busy.execute('pragma wal_checkpoint(FULL)').fetchall()
out = ws.undo(point, an_toan=False)
try:
    quiet.execute('insert into t values (3)')
    quiet.commit()
    writable = True
except sqlite3.Error as problem:
    print('     ' + str(problem))
    writable = False
quiet.close()
reader = sqlite3.connect(ws.path / 'quiet.db')
rows = sorted(row[0] for row in reader.execute('select x from t'))
reader.close()
check('a database left open went back and still takes writes', writable and rows == [1, 3])
reasons = [entry for entry in out['giu_nguyen'] if entry.startswith('busy.db ')]
check('a database in use is left alone, with the reason', bool(reasons) and 'SQLite' in reasons[0])
rows = sorted(row[0] for row in busy.execute('select x from t'))
sound = busy.execute('pragma integrity_check').fetchone()[0]
busy.close()
check('and its data is whole', rows == [1, 2] and sound == 'ok')

# ---- a file saved while the Undo was reading the store is seen at the last moment
ws = Folder('last-moment')
ws.put('a.txt', b'1')
point = ws.mark()
ws.put('a.txt', b'2')
ws.put('new.txt', b'n')
real_blob = cc._blob


def editor_saves_meanwhile(blob):
    copy = real_blob(blob)
    if copy == b'2':
        ws.put('a.txt', b'saved a moment ago')
    if copy == b'n':
        ws.put('new.txt', b'typed a moment ago')
    return copy


cc._blob = editor_saves_meanwhile
out = ws.undo(point, an_toan=False)
cc._blob = real_blob
left = ws.files()
check('an edit that lands right before the write is kept', left['a.txt'] == b'saved a moment ago')
check('an edit that lands right before the removal is kept', left.get('new.txt') == b'typed a moment ago')
check('and both files are named', named(out, 'a.txt') and named(out, 'new.txt'))

# ---- a write that fails halfway
ws = Folder('halfway')
ws.put('a.txt', b'at the point\n')
point = ws.mark()
ws.put('a.txt', b'PRESENT, and longer than before\n')
real_pour, calls = cc._pour, []


def disk_fills_up(handle, content):
    calls.append(len(content))
    if len(calls) in failing:
        handle.seek(0)
        handle.write(content[:4])
        handle.flush()
        raise OSError(28, 'No space left on device')
    real_pour(handle, content)


cc._pour, failing = disk_fills_up, {1}
out = ws.undo(point, an_toan=False)
check('a failed write leaves the file as it was', ws.files()['a.txt'] == b'PRESENT, and longer than before\n')
check('and names it', named(out, 'a.txt') and not out['da_tra'])
calls.clear()
failing = {1, 2}
out = ws.undo(point, an_toan=False)
cc._pour = real_pour
told = [entry for entry in out['giu_nguyen'] if entry.startswith('a.txt ')]
check('a file left half written is named, with where its copy is', bool(told) and 'mốc an toàn' in told[0])
ws.undo(out['moc_truoc_khi_hoan_tac'], chi_file='a.txt')
check('the safety point brings it back whole', ws.files()['a.txt'] == b'PRESENT, and longer than before\n')

# ---- the server dies in the middle of an Undo
ws = Folder('crash')
ws.put('a.txt', b'at the point\n')
point = ws.mark()
ws.put('a.txt', b'PRESENT, and longer than before\n')
dying = (
    'import os, sys\n'
    'from _paths import SERVER\n'
    'import coding_checkpoint as cc\n'
    'def power_cut(handle, content):\n'
    '    handle.seek(0); handle.write(content[:4]); handle.flush(); os._exit(7)\n'
    'cc._pour = power_cut\n'
    'cc.khoi_phuc(sys.argv[1], sys.argv[2], False)\n'
)
died = subprocess.run(
    [sys.executable, '-c', dying, ws.sid, point], cwd=str(Path(__file__).parent), capture_output=True
)
check('the Undo was cut in the middle of a file', died.returncode == 7 and ws.files()['a.txt'].startswith(b'at tENT'))
newest = cc.danh_sach(ws.sid)[0]
check('the list of points says which file may be half written', '"a.txt"' in newest['ly_do'])
ws.undo(newest['id'])
check('and that point brings it back whole', ws.files()['a.txt'] == b'PRESENT, and longer than before\n')
check('the note is cleared once told', not list((cc.GOC / 'undoing').glob('*.json')))

# ---- a long Undo of one folder holds up nobody else
slow, quick = Folder('slow-folder'), Folder('quick-folder')
slow.put('a.txt', b'1')
quick.put('q.txt', b'1')
point = slow.mark()
slow.put('a.txt', b'2')
real_walk, inside, let_go, finished = cc._quet, threading.Event(), threading.Event(), []


def long_walk(folder):
    if Path(folder).name == 'slow-folder':
        inside.set()
        let_go.wait(60)
    return real_walk(folder)


def other_session():
    cc.luot_moi(quick.sid)
    cc.ghi_nhan_hoat_dong(quick.sid, quick.path / 'q.txt')
    finished.append(cc.tao_neu_can(quick.sid, str(quick.path), 'test'))
    finished.append(len(cc.danh_sach(quick.sid)))


cc._quet = long_walk
undoing = threading.Thread(target=slow.undo, args=(point,))
undoing.start()
inside.wait(20)
elsewhere = threading.Thread(target=other_session)
elsewhere.start()
elsewhere.join(30)
check('another folder gets its point while an Undo is busy', finished == ['', 1] and undoing.is_alive())
let_go.set()
undoing.join(60)
elsewhere.join(60)
cc._quet = real_walk
check('and the Undo ends well', slow.files()['a.txt'] == b'1')

order = []


def cleanup_job():
    with cc._STORE.alone():
        order.append('cleanup')


with cc._STORE.shared():
    cleanup = threading.Thread(target=cleanup_job)
    cleanup.start()
    cleanup.join(0.3)
    order.append('snapshot done')
cleanup.join(30)
check('the cleanup waits for a snapshot under way', order == ['snapshot done', 'cleanup'])

hub_lines = (Path(SERVER) / 'mcp_hub.py').read_text(encoding='utf-8').splitlines()
on_the_loop = [
    line for line in hub_lines if line.strip().startswith(('self.touched(', 'notice = self.checkpoint('))
]
check('the chat tools reach restore points from a thread only', not on_the_loop)

# ---- folders a tool rebuilds stay named in the store's exclude file, for NAOTA up to 1.174.0
ws = Folder('rebuilt')
ws.put('a.txt', b'1')
ws.mark()
rebuilt = ['build/x.js', 'dist/x.js', 'node_modules/a/b.js', 'venv/x.py']
check('build, dist, node_modules and venv are excluded', cc._ignored_among(str(ws.path), rebuilt) == set(rebuilt))

# ---- a point from an older NAOTA under "* text=auto" holds CRLF files with LF ends
ws = Folder('old-point')
ws.put('untouched.txt', b'1\n2\n')
ws.put('changed.txt', b'old\n')
point = ws.mark()
ledger = cc._load_ledger()
entry = ledger[ws.sid][-1]
tree = cc._git(['rev-parse', entry['commit'] + '^{tree}'], str(ws.path)).decode().strip()
entry['commit'] = cc._git(['commit-tree', tree, '-m', 'older'], str(ws.path)).decode().strip()
cc._git(['update-ref', entry['ref'], entry['commit']], str(ws.path))
cc._save_ledger(ledger)
ws.put('untouched.txt', b'1\r\n2\r\n')  # what the disk held all along
ws.put('changed.txt', b'new\n')
listed = [row['file'] for row in cc.thay_doi(ws.sid, point)['file']]
out = ws.undo(point, an_toan=False)
check('a file nobody changed is not listed', listed == ['changed.txt'])
check('and keeps its line ends', ws.files()['untouched.txt'] == b'1\r\n2\r\n')
check('while a real change goes back', ws.files()['changed.txt'] == b'old\n' and out['da_tra'] == ['changed.txt'])

# ---- NAOTA 1.174 keeps its list in so.json: it is read once, and new points stay out of it
listed_before = cc.SO.read_bytes()
cc.SO_CU.write_bytes(listed_before)
cc.SO.unlink()
known = [row['id'] for row in cc.danh_sach('old-point')]
ws.put('changed.txt', b'after the upgrade\n')
fresh = ws.mark()
check('points made by 1.174 are still listed', known and set(known) <= {r['id'] for r in cc.danh_sach('old-point')})
check('a new point is not written where 1.174 looks', cc.SO_CU.read_bytes() == listed_before and fresh not in known)

# ---- an unreadable ledger is set aside, not silently replaced
cc.SO.write_text('{hỏng', encoding='utf-8')
cc.danh_sach('redo')
check('a broken ledger is kept aside', cc.SO.with_suffix('.hong').is_file())

print()
if failures:
    print(f'THẤT BẠI {len(failures)}: {failures}')
    sys.exit(1)
print('OK - test_coding_undo_keeps_files: tất cả pass')
