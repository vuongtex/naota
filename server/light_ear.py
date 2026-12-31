"""The light offline ear: Vietnamese speech to text on this machine, no API key.

An OPTIONAL tool (a card on the Tools page, see `optional_tools`); nothing is downloaded until the
owner clicks Install, about 150 MB instead of the 1 GB of Whisper (`local_stt`), which stays available
for other languages. Once installed it hears first (`voice_ear.order`): a sentence takes one or two
seconds, most of it loading.

The model is VietASR (huggingface.co/zzasdf/viet_iter3_pseudo_label, Apache-2.0, int8, 77 MB) run by
sherpa-onnx (Apache-2.0). Measured on 31/12/2026 against Whisper small, words wrong: 7% on 58
recordings of real people (FLEURS, CC-BY-4.0), 2% against 14% on 24 shop sentences by a neural
voice, some 30 times faster. It knows Vietnamese only, writes no punctuation and spells numbers out.

Everything lives in STATE_DIR/viet-ear, apart from Whisper's folder, so an older Naota ignores it.
Work happens in a child process for the reasons given in `local_stt`."""

import asyncio
import contextlib
import os
import shutil
import sys
import uuid
from pathlib import Path

import local_stt
import localefmt
import winproc
from config import STATE_DIR

ROOT = STATE_DIR / 'viet-ear'
LIB_DIR = ROOT / 'lib'
MODEL_DIR = ROOT / 'model'
TMP_DIR = ROOT / 'tmp'
WORKER = Path(__file__).resolve().parent / 'light_ear_worker' / 'worker.py'
MODEL_FILES = ('encoder.onnx', 'decoder.onnx', 'joiner.onnx', 'tokens.txt')
TIMEOUT = 120.0  # a ten minute video needs well under a minute
INSTALL_TIMEOUT = 1800.0
SIZE_HINT = '~150 MB'
_ONE = asyncio.Lock()


def describe():
    """Name, description and size hint for the Tools page card."""
    return {
        'id': 'light_ear',
        'ten': localefmt.chu('Bộ nghe tiếng Việt (offline)', 'Vietnamese ear (offline)'),
        'mo_ta': localefmt.chu(
            'Nghe tin thoại, video khách gửi và lời bạn nói ngay trên máy này, không cần API key. '
            'Cài xong Naota dùng bộ này trước. Chỉ nghe tiếng Việt. Tải về khoảng 150 MB.',
            "Hears voice messages, customers' videos and your own dictation on this machine, with no "
            'API key. Once installed Naota uses it first. Vietnamese only. About 150 MB to download.',
        ),
        'dung_luong_uoc': SIZE_HINT,
    }


def installed():
    """True when the libraries and every model file are on disk."""
    try:
        libraries = all((LIB_DIR / name).is_dir() for name in ('sherpa_onnx', 'av', 'numpy'))
        return libraries and all((MODEL_DIR / name).is_file() for name in MODEL_FILES)
    except OSError:
        return False


def status(card, job):
    """Fill this tool's card fields into `card` for `optional_tools.trang_thai`."""
    present, running = ROOT.exists(), bool(job.get('dang_chay'))
    if running:
        card['trang_thai'] = 'dang_cai'
        card['ly_do'] = localefmt.chu(
            'Đang tải bộ nghe về, việc này mất vài phút.',
            'Downloading the offline ear, this takes a few minutes.',
        )
    elif installed():
        card['trang_thai'] = 'san_sang'
        card['ly_do'] = localefmt.chu('Sẵn sàng.', 'Ready.')
    else:
        card['trang_thai'] = 'chua_cai'
        card['ly_do'] = (
            localefmt.chu(
                'Bản tải về chưa đủ. Bấm Gỡ rồi cài lại.',
                'The download is incomplete. Press Remove, then install again.',
            )
            if present
            else localefmt.chu('Chưa cài.', 'Not installed.')
        )
    card['go_duoc'] = present and not running
    card['duong_dan'] = str(ROOT) if present else ''
    card['dung_luong'] = local_stt._megabytes_label(local_stt._bytes_below(ROOT)) if present else ''
    return card


def _argv(*extra):
    head = [sys.executable, '-s', str(WORKER), '--lib', str(LIB_DIR)]
    return [*head, '--model-dir', str(MODEL_DIR), *extra]


def _env():
    return {**os.environ, 'PYTHONNOUSERSITE': '1', 'PYTHONUTF8': '1'}


def install_command():
    """(argv, cwd, env, timeout, message when Python will not start) for `optional_tools._chay_tai`."""
    ROOT.mkdir(parents=True, exist_ok=True)
    no_python = localefmt.chu(
        'Không chạy được Python để cài bộ nghe.', 'Python could not be run to install the ear.'
    )
    return _argv('--install'), str(ROOT), _env(), INSTALL_TIMEOUT, no_python


def remove():
    """Delete everything downloaded for this ear."""
    if ROOT.exists():
        shutil.rmtree(ROOT, ignore_errors=True)
        return {'ok': True}
    nothing = localefmt.chu('Bộ nghe tiếng Việt chưa được cài.', 'This ear is not installed.')
    return {'ok': False, 'error': nothing}


def _tmp_clip(data, file_name):
    TMP_DIR.mkdir(parents=True, exist_ok=True)
    suffix = os.path.splitext(str(file_name or ''))[1][:8] or '.bin'
    clip = TMP_DIR / f'{uuid.uuid4().hex}{suffix}'
    clip.write_bytes(data)
    return clip


async def _run(argv):
    """(stdout, stderr, exit code) of the worker, or None when it took too long."""
    async with _ONE:
        worker = await asyncio.create_subprocess_exec(
            *argv,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(ROOT),
            env=_env(),
            **winproc.kwargs_no_window(),
        )
        try:
            out, err = await asyncio.wait_for(worker.communicate(), TIMEOUT)
        except BaseException as exc:
            # Also on a cancelled request: a worker left behind would hold the CPU.
            with contextlib.suppress(ProcessLookupError):
                worker.kill()
            await worker.wait()
            if isinstance(exc, asyncio.TimeoutError):
                return None
            raise
    return out, err, worker.returncode


async def transcribe(data, file_name='audio', lang=None):
    """Contract of `stt.groq_nghe`: {"ok", "text", "model"} or {"ok": False, "ly_do", "noi_voi_naota"}."""
    import stt

    if not installed():
        return local_stt._failure(stt, 'thieu_key', 'thieu_key')
    if not data:
        return local_stt._failure(stt, 'rong', 'loi', 'file rỗng')
    clip = None
    try:
        clip = await asyncio.to_thread(_tmp_clip, data, file_name)
        result = await _run(_argv('--threads', str(min(4, local_stt._threads())), str(clip)))
        if result is None:
            return local_stt._failure(stt, 'loi', 'loi', 'bộ nghe offline chạy quá lâu')
        out, err, code = result
        reply = local_stt._last_json(out.decode('utf-8', 'replace'))
        if not reply.get('ok'):
            why = str(reply.get('error') or err.decode('utf-8', 'replace')[-200:] or f'mã {code}')
            print(f'[stt viet] {why}', file=sys.stderr)
            return local_stt._failure(stt, 'loi', 'loi', why[:200])
        heard = stt.loc_ao_giac(str(reply.get('text') or '').strip())
        if not heard:
            return local_stt._failure(stt, 'khong_nghe_ro', 'khong_nghe_ro')
        return {'ok': True, 'text': heard, 'model': 'vietasr (offline)'}
    except Exception as exc:  # noqa: BLE001 - a failing ear must never cost the message
        print(f'[stt viet] {type(exc).__name__}: {exc}', file=sys.stderr)
        return local_stt._failure(stt, 'loi', 'loi', type(exc).__name__)
    finally:
        if clip is not None:
            with contextlib.suppress(OSError):
                clip.unlink(missing_ok=True)
