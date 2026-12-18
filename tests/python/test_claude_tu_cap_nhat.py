"""Claude Code phải tự lên bản mới, để model mới tự hiện trong Naota.

    python tests/run.py claude_tu_cap_nhat

Lỗi thật: Naota chưa cập nhật model mới (vd Sonnet 5.5) dù tưởng đã tự cập nhật.
Đường đọc danh mục model từ binary `claude` vẫn chạy đúng; cái kẹt là chính
binary. Claude Code chỉ tự cập nhật khi người ta mở nó gõ tay, còn Naota gọi nó
chạy ngầm, nên máy đứng ở 2.1.232 suốt sáu tuần. Bản Docker kẹt theo kiểu khác:
cache gha giữ nguyên lớp `npm install -g @anthropic-ai/claude-code@latest` vì
chuỗi lệnh không đổi."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import os
import subprocess
import sys
import tempfile
import time

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-claude-upd-')

import claude_cli  # noqa: E402
import claude_update as cu  # noqa: E402
import config as cfgmod  # noqa: E402
import deploy_info  # noqa: E402
import main  # noqa: E402

_breaks = []


def verify(label, predicate, add='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label
        + (('  [' + str(add) + ']') if add and not predicate else '')
    )
    if not predicate:
        _breaks.append(label)


class _R:
    def __init__(self, rc, out) -> None:
        self.returncode, self.stdout, self.stderr = rc, out, ''


def _gia_chay(ban_truoc_val, ban_sau_val, rc_refresh=0, ra_refresh='Successfully updated'):
    """Giả `claude --version` / `claude update`: sau lệnh update thì --version
    ra bản mới."""
    trang_val = {'da_update': False, 'lenh': []}

    def _chay_fn(cmd, timeout):
        trang_val['lenh'].append(cmd[1:])
        if cmd[1:] == ['update']:
            trang_val['da_update'] = rc_refresh == 0
            return _R(rc_refresh, ra_refresh)
        return _R(0, f"{ban_sau_val if trang_val['da_update'] else ban_truoc_val} (Claude Code)\n")

    return _chay_fn, trang_val


_goc_val = (cu._chay, claude_cli.find_claude_cli, deploy_info.deploy_mode)
try:
    claude_cli.find_claude_cli = lambda: 'C:/gia/claude.exe'
    deploy_info.deploy_mode = lambda: 'windows'

    cu._chay, _tmv = _gia_chay('2.1.232', '2.1.284')
    _kq_val = cu.cap_nhat('tu_dong')
    verify(
        'cập nhật thành công thì ok và báo phiên bản đổi',
        _kq_val.get('ok')
        and _kq_val.get('doi')
        and (_kq_val['truoc'], _kq_val['sau']) == ('2.1.232', '2.1.284'),
        _kq_val,
    )
    verify('gọi đúng lệnh `claude update`', ['update'] in _tmv['lenh'], _tmv['lenh'])
    verify('trạng thái được ghi để thẻ Models đọc', cu.doc_trang_thai().get('sau') == '2.1.284')
    verify('vừa thử xong thì chưa tới hạn chạy lại', not cu.den_han())
    verify('qua 24 giờ thì tới hạn', cu.den_han(time.time() + cu.CHU_KY + 1))

    cu._chay, _ = _gia_chay('2.1.284', '2.1.284')
    _kq_val = cu.cap_nhat()
    verify(
        'đã mới nhất thì ok nhưng không báo đổi',
        _kq_val.get('ok') and not _kq_val.get('doi'),
        _kq_val,
    )

    cu._chay, _ = _gia_chay(
        '2.1.284',
        '2.1.284',
        rc_refresh=1,
        ra_refresh='Checking...\nClaude is managed by Homebrew. Run brew upgrade.',
    )
    _kq_val = cu.cap_nhat()
    verify(
        'hỏng thì trả ok=False kèm dòng lỗi cuối của CLI',
        not _kq_val.get('ok') and 'Homebrew' in (_kq_val.get('error') or ''),
        _kq_val,
    )

    deploy_info.deploy_mode = lambda: 'docker'
    cu._chay, _tmv = _gia_chay('1', '2')
    _kq_val = cu.cap_nhat()
    verify(
        'Docker không chạy `claude update` (CLI của root, user naota không ghi được)',
        _kq_val.get('docker') and not _tmv['lenh'],
        _kq_val,
    )
    deploy_info.deploy_mode = lambda: 'windows'

    claude_cli.find_claude_cli = lambda: None
    verify('chưa cài Claude Code thì báo rõ', 'Chưa thấy' in (cu.cap_nhat().get('error') or ''))
finally:
    cu._chay, claude_cli.find_claude_cli, deploy_info.deploy_mode = _goc_val

os.environ['DISABLE_AUTOUPDATER'] = '1'
_ret = cu._chay(
    [sys.executable, '-c', "import os;print(os.environ.get('DISABLE_AUTOUPDATER'))"], 30
)
verify(
    'gỡ DISABLE_AUTOUPDATER khỏi môi trường của lệnh con',
    _ret.stdout.strip() == 'None',
    _ret.stdout,
)
os.environ.pop('DISABLE_AUTOUPDATER', None)

os.environ['NAOTA_CLAUDE_AUTO_UPDATE'] = '0'
verify('NAOTA_CLAUDE_AUTO_UPDATE=0 tắt vòng hằng ngày', not cu.bat())
os.environ.pop('NAOTA_CLAUDE_AUTO_UPDATE')
verify('mặc định bật', cu.bat())

# 7b. On/off switch on the Models page. The env var stays an override that can
# only force the updater OFF.
import json  # noqa: E402

verify('the switch defaults to on in config', cfgmod._DEFAULT['model'].get(cu.SETTING_KEY) is True)
cfgmod.update_settings({'model': {cu.SETTING_KEY: False}})
verify('the saved switch turns the daily update off', not cu.bat())
os.environ['NAOTA_CLAUDE_AUTO_UPDATE'] = '1'
verify('env set to 1 does not override a switch the user turned off', not cu.bat())
cfgmod.update_settings({'model': {cu.SETTING_KEY: True}})
verify('switch on and env 1 means on', cu.bat())
os.environ['NAOTA_CLAUDE_AUTO_UPDATE'] = 'off'
verify('env off still forces it off over a switch that is on', not cu.bat() and cu.env_off())
os.environ.pop('NAOTA_CLAUDE_AUTO_UPDATE')
verify('no env var: env_off is False', not cu.env_off())

_ret = asyncio.run(main.settings_set(section='model', data=json.dumps({cu.SETTING_KEY: False})))
verify(
    'POST /settings section=model saves claude_auto_update=false',
    cfgmod.read_settings()['model'].get(cu.SETTING_KEY) is False and not cu.bat(),
    _ret,
)
_ret = asyncio.run(main.settings_set(section='model', data=json.dumps({cu.SETTING_KEY: True})))
verify(
    'POST /settings section=model saves claude_auto_update=true',
    cfgmod.read_settings()['model'].get(cu.SETTING_KEY) is True and cu.bat(),
    _ret,
)

_goc_st_val = main.claude_auth_status
try:
    main.claude_auth_status = lambda bo_qua_cache=False: {'connected': True}
    cfgmod.update_settings({'model': {cu.SETTING_KEY: False}})
    _st_val = main.claude_status()
    verify(
        '/claude/status reports auto_update=false and no env lock',
        _st_val.get('auto_update') is False and _st_val.get('auto_update_env_off') is False,
        _st_val,
    )
    os.environ['NAOTA_CLAUDE_AUTO_UPDATE'] = '0'
    _st_val = main.claude_status()
    verify(
        '/claude/status reports the env lock', _st_val.get('auto_update_env_off') is True, _st_val
    )
    os.environ.pop('NAOTA_CLAUDE_AUTO_UPDATE')
finally:
    main.claude_auth_status = _goc_st_val


# The background loop must read the switch on EVERY pass: off at startup must
# not kill the loop for good, and turning it off later must stop the next run,
# all without a restart.
class _Stop(BaseException):
    pass


def _drive_cycle(passes_val, on_succeed):
    """Run the startup loop for `passes` hourly passes; on_pass(i) runs before
    pass i+1."""
    runs_val, job_items = [], []
    real_nap, real_job_item = asyncio.sleep, asyncio.create_task
    retain = (
        main._cap_nhat_claude,
        cu.den_han,
        claude_cli.find_claude_cli,
        deploy_info.deploy_mode,
    )
    condition = {'hour': 0}

    async def stub_nap(sec) -> None:
        if sec == 3600:
            condition['hour'] += 1
            if condition['hour'] >= passes_val:
                raise _Stop()
            on_succeed(condition['hour'])
        await real_nap(0)

    async def stub_refresh(reason):
        runs_val.append((condition['hour'], reason))
        return {'ok': True}

    async def go_fn() -> None:
        await main._tu_cap_nhat_claude()
        if job_items:
            try:
                await job_items[0]
            except _Stop:
                pass

    try:
        asyncio.sleep = stub_nap
        asyncio.create_task = lambda coro: job_items.append(real_job_item(coro)) or job_items[-1]
        main._cap_nhat_claude = stub_refresh
        cu.den_han = lambda now=None: True
        claude_cli.find_claude_cli = lambda: 'C:/fake/claude.exe'
        deploy_info.deploy_mode = lambda: 'windows'
        asyncio.run(go_fn())
    finally:
        asyncio.sleep, asyncio.create_task = real_nap, real_job_item
        main._cap_nhat_claude, cu.den_han, claude_cli.find_claude_cli, deploy_info.deploy_mode = (
            retain
        )
    return runs_val, job_items


cfgmod.update_settings({'model': {cu.SETTING_KEY: False}})
_runs, _job_items = _drive_cycle(
    3, lambda h: cfgmod.update_settings({'model': {cu.SETTING_KEY: h >= 1}})
)
verify('the loop still starts when the switch is off at startup', len(_job_items) == 1)
verify(
    'switch off: no update; switched on later: the next pass updates without a restart',
    [h for h, _ in _runs] == [1, 2],
    _runs,
)
cfgmod.update_settings({'model': {cu.SETTING_KEY: True}})
_runs, _ = _drive_cycle(3, lambda h: cfgmod.update_settings({'model': {cu.SETTING_KEY: False}}))
verify(
    'switch on: updates; switched off later: the next pass does not',
    [h for h, _ in _runs] == [0],
    _runs,
)
cfgmod.update_settings({'model': {cu.SETTING_KEY: True}})

_goc2_val = (cu.cap_nhat, claude_cli.list_models, main.provider_models_index)
try:
    _ds = {'v': ['sonnet', 'claude-sonnet-5']}
    claude_cli.list_models = lambda: list(_ds['v'])

    def _ceiling_cap_nhat_gia(ly_do, target=''):
        _ds['v'] = ['sonnet', 'claude-sonnet-5-5', 'claude-sonnet-5']
        return {'ok': True, 'doi': True, 'truoc': '2.1.232', 'sau': '2.1.284'}

    cu.cap_nhat = _ceiling_cap_nhat_gia

    async def _pmi_fn(provider, refresh=False):
        return {'models': claude_cli.list_models(), 'live': True}

    main.provider_models_index = _pmi_fn
    main._PROV_MODELS_CACHE['anthropic-cli'] = {'ids': ['cu'], 'ts': time.time()}
    _kq_val = asyncio.run(main._cap_nhat_claude('tay'))
    verify(
        'CANARY: báo Sonnet 5.5 là model mới',
        _kq_val.get('model_moi') == ['claude-sonnet-5-5'],
        _kq_val,
    )
    verify('xoá cache danh sách model cũ', 'anthropic-cli' not in main._PROV_MODELS_CACHE)
finally:
    cu.cap_nhat, claude_cli.list_models, main.provider_models_index = _goc2_val

verify(
    'có endpoint POST /claude/update',
    any(
        getattr(ret, 'path', '') == '/claude/update' and 'POST' in getattr(ret, 'methods', set())
        for ret in main.app.routes
    ),
)

_def = {entry['id']: entry for entry in main.PROVIDER_DEFS}
for _pth in ('anthropic-cli', 'anthropic-api'):
    verify(
        f'danh sách dự phòng {_pth} có Sonnet 5.5 và Opus 5.5',
        {'claude-sonnet-5-5', 'claude-opus-5-5'} <= set(_def[_pth]['default_models']),
    )
verify(
    'catalog mặc định trong config có Sonnet 5.5',
    'claude-sonnet-5-5' in cfgmod._DEFAULT['model']['catalog']['claude'],
)
_wf = open(
    os.path.join(ROOT, '.github', 'workflows', 'docker-publish.yml'), encoding='utf-8'
).read()
verify(
    'CI truyền số phiên bản Claude Code thật vào build (phá cache lớp npm)',
    'CLAUDE_CLI_VERSION=${{ env.CLAUDE_CLI_VERSION }}' in _wf
    and 'npm view @anthropic-ai/claude-code@latest version' in _wf,
)

print()
if _breaks:
    print(f'{len(_breaks)} FAIL')
    raise SystemExit(1)
print('ALL PASS')
