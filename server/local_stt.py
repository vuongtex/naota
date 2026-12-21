"""Speech to text that never leaves the machine: Whisper running locally, no API key needed.

It is the last ear in the chain. When the keyed ears in `stt.py` (Groq, OpenAI, Gemini) are absent
or failing, this one still hears voice messages and the talking in customers' videos. It comes as
an OPTIONAL tool (a card on the Tools page, see `optional_tools`): the library weighs about 450MB
and the model roughly another 500MB, so nothing is downloaded until the owner clicks Install. Both
are kept under STATE_DIR, which survives updates and Docker rebuilds.

Transcription runs in a child process (`offline_ear/worker.py`) using faster-whisper (CTranslate2,
int8 on the CPU). The library has its own path and the server never imports it, so its numpy,
onnxruntime and huggingface pins cannot clash with the server's, its memory goes back when the
process exits, and a stuck run can be killed. `_ONE` lets only one run happen at a time; two side
by side would starve the server on a small VPS.

Worth telling the owner (the card says so too): a 30 second clip takes roughly 5 to 30 seconds
depending on the CPU, and the "small" model understands Vietnamese worse than Groq's large
Whisper. `NAOTA_LOCAL_STT_MODEL` (base, small, medium, large-v3-turbo) picks one to suit the box.
"""

import asyncio
import contextlib
import json
import os
import shutil
import sys
import uuid
from pathlib import Path

import localefmt
import winproc
from config import STATE_DIR

ROOT = STATE_DIR / 'local-ear'
LIB_DIR = ROOT / 'lib'
MODEL_DIR = ROOT / 'models'
TMP_DIR = ROOT / 'tmp'
WORKER = Path(__file__).resolve().parent / 'offline_ear' / 'worker.py'
MODEL = (os.getenv('NAOTA_LOCAL_STT_MODEL') or 'small').strip() or 'small'
# The longest one transcription may take: a long clip on a slow CPU must still finish somewhere.
TIMEOUT = 600.0
# The longest the install may take: about 1GB over a slow VPS link.
INSTALL_TIMEOUT = 1800.0
SIZE_HINT = '~1 GB'
_ONE = asyncio.Lock()

# Hugging Face settings shared by install and transcription. HF_HOME sits inside STATE_DIR because
# the Docker user's home folder may be read-only.
_HF_ENV = {'HF_HUB_DISABLE_TELEMETRY': '1', 'PYTHONNOUSERSITE': '1', 'HF_HOME': str(ROOT / 'hf')}
_MEGABYTE = 1024 * 1024
_ERROR_TAIL = 200


def describe():
    """Name, description and size hint for the Tools page card."""
    name = localefmt.chu('Bộ nghe offline (Whisper)', 'Offline ear (Whisper)')
    blurb = localefmt.chu(
        'Nghe tin thoại và lời nói trong video khách gửi ngay trên máy này, không cần API key nào. '
        'Naota chỉ dùng khi không có gói ChatGPT hay key Groq, OpenAI, Gemini, hoặc tất cả đang lỗi. '
        'Tải về khoảng 1 GB. Máy yếu nghe chậm hơn (một video 30 giây mất vài chục giây) và nghe '
        'tiếng Việt kém hơn Groq.',
        "Hears voice messages and the speech in customers' videos on this machine, with no API key. "
        'Naota uses it only when there is no ChatGPT plan and no Groq, OpenAI or Gemini key, or all '
        'of them fail. About 1 GB to download. A weak machine hears slowly (a 30 second video can '
        'take tens of seconds) and less accurately than Groq.',
    )
    return {'id': 'local_ear', 'ten': name, 'mo_ta': blurb, 'dung_luong_uoc': SIZE_HINT}


def _has_model_file():
    with contextlib.suppress(OSError):
        return next(MODEL_DIR.rglob('model.bin'), None) is not None
    return False


def installed():
    """True when library and model are both on disk, i.e. `transcribe` can work."""
    if not (LIB_DIR / 'faster_whisper').is_dir():
        return False
    return _has_model_file()


def _bytes_below(folder):
    """Total size of the files under `folder`; a read error ends the count where it stands."""
    total = 0
    with contextlib.suppress(OSError):
        for path in folder.rglob('*'):
            if path.is_file():
                total += path.stat().st_size
    return total


def _megabytes_label(size):
    return f'{size / _MEGABYTE:.0f} MB' if size else ''


def _card_state(job):
    """(state code, sentence) for the card, checked from the most specific situation down."""
    if job.get('dang_chay'):
        return 'dang_cai', localefmt.chu(
            'Đang tải bộ nghe về, việc này mất vài phút.',
            'Downloading the offline ear, this takes a few minutes.',
        )
    if installed():
        return 'san_sang', localefmt.chu(f'Sẵn sàng, mô hình {MODEL}.', f'Ready, model {MODEL}.')
    sentence = (
        localefmt.chu(
            'Bản tải về chưa đủ (thiếu thư viện hoặc mô hình). Bấm cài lại.',
            'The download is incomplete (library or model missing). Install again.',
        )
        if ROOT.exists()
        else localefmt.chu(
            'Chưa cài. Không có key nào thì Naota chưa nghe được tin thoại.',
            'Not installed. Without a key Naota cannot hear voice messages yet.',
        )
    )
    return 'chua_cai', sentence


def status(d, job):
    """Fill this tool's card fields into `d` for `optional_tools.trang_thai`, and return it."""
    code, sentence = _card_state(job)
    present = ROOT.exists()
    d.update(trang_thai=code, ly_do=sentence)
    d['go_duoc'] = present and not job.get('dang_chay')
    if present:
        d['duong_dan'] = str(ROOT)
        d['dung_luong'] = _megabytes_label(_bytes_below(ROOT))
    else:
        d['duong_dan'] = d['dung_luong'] = ''
    return d


def _worker_argv(*extra_front, tail=()):
    """Command line of the worker: shared model and library flags between the given pieces."""
    return [
        sys.executable, '-s', str(WORKER), *extra_front,
        '--lib', str(LIB_DIR),
        '--model', MODEL,
        '--model-dir', str(MODEL_DIR),
        *tail,
    ]  # fmt: skip


def install_command():
    """(argv, cwd, env, timeout, message when Python will not start) for `optional_tools._chay_tai`."""
    ROOT.mkdir(parents=True, exist_ok=True)
    no_python = localefmt.chu(
        'Không chạy được Python để cài bộ nghe.', 'Python could not be run to install the ear.'
    )
    install_env = {**os.environ, **_HF_ENV}
    return _worker_argv('--install'), str(ROOT), install_env, INSTALL_TIMEOUT, no_python


def remove():
    """Delete everything downloaded for the offline ear."""
    if ROOT.exists():
        shutil.rmtree(ROOT, ignore_errors=True)
        return {'ok': True}
    nothing = localefmt.chu('Bộ nghe offline chưa được cài.', 'The offline ear is not installed.')
    return {'ok': False, 'error': nothing}


def _threads():
    """CPU threads for Whisper, keeping one core free for the server.

    Unrestricted, Whisper grabs every core, and on a 1 or 2 vCPU VPS a single voice message once
    starved uvicorn until /health failed. NAOTA_LOCAL_STT_THREADS wins when it is a positive number.
    """
    setting = os.environ.get('NAOTA_LOCAL_STT_THREADS') or 0
    chosen = 0
    with contextlib.suppress(ValueError):
        chosen = int(setting)
    if chosen > 0:
        return chosen
    return max(1, (os.cpu_count() or 2) - 1)


def _last_json(out):
    """The JSON object on the last line of `out` that holds one, or {} when there is none."""
    lines = (out or '').splitlines()
    while lines:
        tail = lines.pop().strip()
        if tail.startswith('{'):
            with contextlib.suppress(ValueError):
                return json.loads(tail)
    return {}


def _failure(stt, reason, *detail):
    return {'ok': False, 'ly_do': reason, 'noi_voi_naota': stt.loi_thanh_dong(*detail)}


async def _run_worker(argv, env):
    """Run the worker while holding `_ONE`. Returns (stdout, stderr, exit code), None on timeout."""
    async with _ONE:
        worker = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(ROOT),
            env=env,
            **winproc.kwargs_no_window(),
        )
        try:
            streams = await asyncio.wait_for(worker.communicate(), TIMEOUT)
        except asyncio.TimeoutError:
            worker.kill()
            await worker.wait()
            return None
    return (*streams, worker.returncode)


def _heard_or_failure(stt, out, err, code):
    """Turn the worker's output into the reply of `transcribe`."""
    reply = _last_json(out.decode('utf-8', 'replace'))
    if reply.get('ok'):
        heard = stt.loc_ao_giac(str(reply.get('text') or '').strip())
        if heard:
            return {'ok': True, 'text': heard, 'model': f'whisper-{MODEL} (offline)'}
        return _failure(stt, 'khong_nghe_ro', 'khong_nghe_ro')
    why = str(reply.get('error') or err.decode('utf-8', 'replace')[-_ERROR_TAIL:] or f'mã {code}')
    print(f'[stt local] {why}', file=sys.stderr)
    return _failure(stt, 'loi', 'loi', why[:_ERROR_TAIL])


async def transcribe(data, file_name='audio', lang=None):
    """Contract of `stt.groq_nghe`: {"ok", "text", "model"} or {"ok": False, "ly_do", "noi_voi_naota"}."""
    import stt

    if not installed():
        return _failure(stt, 'thieu_key', 'thieu_key')
    if not data:
        return _failure(stt, 'rong', 'loi', 'file rỗng')
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    suffix = os.path.splitext(str(file_name or ''))[1][:8] or '.bin'
    clip = TMP_DIR / f'{uuid.uuid4().hex}{suffix}'
    clip.write_bytes(data)
    env = {**os.environ, **_HF_ENV, 'HF_HUB_OFFLINE': '1'}
    argv = _worker_argv(tail=('--lang', str(lang or ''), '--threads', str(_threads()), str(clip)))
    try:
        result = await _run_worker(argv, env)
        if result is None:
            return _failure(stt, 'loi', 'loi', 'bộ nghe offline chạy quá lâu')
        return _heard_or_failure(stt, *result)
    except Exception as exc:  # noqa: BLE001 - a failing ear must never cost the message
        print(f'[stt local] {type(exc).__name__}: {exc}', file=sys.stderr)
        return _failure(stt, 'loi', 'loi', type(exc).__name__)
    finally:
        clip.unlink(missing_ok=True)
