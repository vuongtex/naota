"""A channel turn on Antigravity CLI or Grok Build sends the files it made (a
voice note, an image).

    python tests/run.py channel_turn_files      (NO network, fake engines)

The Codex and Claude Code branches of `main._tg_answer_engine` gather the files
a turn wrote or embedded (`channel_context.collect_turn_files`) so Telegram and
the other channels send them after the reply. The Antigravity CLI and Grok Build
branches returned `"files": []`, so a voice note made with `naota_voice_note`
reached the brain's attachments/voice/ and the stored reply, but never the
owner's Telegram. Also guards that a voice note follows the `voice.rate` saved
in settings (voice_note._edge always spoke at "+0%")."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import os
import sys
import tempfile
import types
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-turnfiles-')
os.environ['BRAINS_DIR'] = tempfile.mkdtemp(prefix='naota-turnfiles-brains-')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import fast_path_runtime  # noqa: E402
import main  # noqa: E402
import voice_note  # noqa: E402

_breaks = []


def verify(name, predicate, specifics='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + name
        + ('' if predicate else f'  [{str(specifics)[:300]}]')
    )
    if not predicate:
        _breaks.append(name)


class _NoFastPath:
    def prepare(self, *a, **k):
        return fast_path_runtime.FastPathPlan('legacy', 'test', 'legacy')


main._FAST_PATH = _NoFastPath()
main._apply_antigravity_hub = lambda *a, **k: None
main._apply_grok_hub = lambda *a, **k: None
main._plan_account_apply = lambda *a, **k: 'main'
top_dir_B = Path(main._brain_root('brain'))
(top_dir_B / 'attachments').mkdir(parents=True, exist_ok=True)
(top_dir_B / 'attachments' / 'old.png').write_bytes(b'\x89PNG' + b'0' * 50)
os.utime(top_dir_B / 'attachments' / 'old.png', (1, 1))


class _FakeCli:
    """What the turn sees of AntigravityCLI / GrokCLI: the tool writes a voice
    note, the answer embeds it."""

    def __init__(self, name) -> None:
        self.name, self.session_id = name, 'thread-1'

    def is_available(self):
        return True

    async def query(self, prompt):
        relative = f'attachments/voice/voice-{self.name}.mp3'
        yield {
            'type': 'tool_call',
            'name': 'naota_voice_note',
            'id': '1',
            'input': {'text': 'xin chào'},
        }
        (top_dir_B / 'attachments' / 'voice').mkdir(parents=True, exist_ok=True)
        (top_dir_B / relative).write_bytes(b'ID3' + b'0' * 200)
        (top_dir_B / f'attachments/chart-{self.name}.png').write_bytes(b'\x89PNG' + b'0' * 50)
        yield {'type': 'tool_result', 'id': '1', 'content': f'saved at {relative}'}
        yield {
            'type': 'final',
            'content': (
                f'Dạ đây ạ.\n\n[🔊 Tin thoại]({relative})\n\nXin chào anh. '
                f'![biểu đồ](attachments/chart-{self.name}.png) Xem thêm ![cũ](attachments/old.png)'
            ),
        }


def round(prov, field, bot=None):
    sess = {'last': None, 'sent': set(), 'or': None, field: _FakeCli(prov)}
    return asyncio.run(
        main._tg_answer_engine(
            'đọc cho anh nghe',
            {'chat_id': '1', 'chat_type': 'private'},
            None,
            chat_id='1',
            sess=sess,
            brain='brain',
            mcfg={},
            prov=prov,
            kind='cli',
            api_key='',
            api_model='m',
            bot=bot,
        )
    )


for prov, field in (('antigravity-cli', 'antigravity'), ('grok-cli', 'grok')):
    output = round(prov, field)
    remark = str((top_dir_B / f'attachments/voice/voice-{prov}.mp3').resolve())
    graph = str((top_dir_B / f'attachments/chart-{prov}.png').resolve())
    documents = (
        [str(Path(handle).resolve()) for handle in (output.get('files') or [])]
        if isinstance(output, dict)
        else []
    )
    verify(
        f'{prov}: the voice note and the image made this turn go out with the reply',
        documents == [remark, graph],
        output,
    )
    verify(
        f'{prov}: an old file the answer only names is not sent again',
        not any(handle.endswith('old.png') for handle in documents),
        documents,
    )
    verify(
        f"{prov}: the sent image's syntax leaves the text, the caption stays",
        isinstance(output, dict)
        and 'chart-' not in output['text']
        and 'Xin chào anh' in output['text'],
        output,
    )
    robot_output = round(
        prov,
        field,
        bot={
            'id': 'b1',
            'name': 'Shop',
            'brain': 'brain',
            'muc_quyen': 'full',
            'agent': {'brain': 'brain', 'slug': 'lan'},
        },
    )
    verify(
        f'{prov}: a dedicated bot at full sends no turn files',
        not isinstance(robot_output, dict) or robot_output.get('files') == [],
        robot_output,
    )

# == voice.rate from settings ==
_read = voice_note.__dict__.get('chosen_rate')
verify('voice_note.chosen_rate exists', callable(_read))
import config as cfgmod  # noqa: E402

_initial_value = cfgmod.read_settings
said_val = []


class _Communicate:
    def __init__(self, text, voice, rate='+0%', **kw) -> None:
        said_val.append(rate)

    async def stream(self):
        yield {'type': 'audio', 'data': b'ID3x'}


sys.modules['edge_tts'] = types.SimpleNamespace(Communicate=_Communicate)
try:
    for stored2, desired in (
        ('+50%', '+50%'),
        ('-20%', '-20%'),
        (None, '+0%'),
        ('fast', '+0%'),
        ('50%', '+0%'),
        ('+50% ; x', '+0%'),
        (150, '+0%'),
    ):
        cfgmod.read_settings = lambda s=stored2: {'voice': {} if s is None else {'rate': s}}
        said_val.clear()
        asyncio.run(voice_note._edge('xin chào', voice_note.VI_VOICE))
        verify(f'voice.rate {stored2!r}: Edge speaks at {desired}', said_val == [desired], said_val)
    cfgmod.read_settings = lambda: (_ for _ in ()).throw(OSError('unreadable'))
    said_val.clear()
    asyncio.run(voice_note._edge('xin chào', voice_note.VI_VOICE))
    verify('unreadable settings: the note is still made at +0%', said_val == ['+0%'], said_val)
finally:
    cfgmod.read_settings = _initial_value

content2 = Path(__file__).read_text(encoding='utf-8')
verify('no em or en dash in this file', chr(0x2014) not in content2 and chr(0x2013) not in content2)

print()
if _breaks:
    print(f'FAIL - test_channel_turn_files_agy_grok: {len(_breaks)}: ' + ', '.join(_breaks))
    raise SystemExit(1)
print('OK - test_channel_turn_files_agy_grok: all pass')
