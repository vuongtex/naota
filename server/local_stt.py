"""Offline speech-to-text: Whisper on the machine itself, with no API key and no audio leaving it.

It hears voice messages and the speech in customers' videos without Groq, as a fallback when the
first route is unavailable. The keyed ears (Groq, OpenAI, Gemini) live in `stt.py`; this one needs
no key. It is an OPTIONAL tool (`optional_tools`, a card on the Tools page): the library is about
450MB and the model about 500MB more, which most installs never need, so nothing downloads until
the owner presses Install. Both go under STATE_DIR and survive updates and Docker rebuilds.

faster-whisper (CTranslate2, int8 on CPU) runs in a SEPARATE process (`offline_ear/worker.py`)
with the library on its own path and never imported by the server. Its numpy / onnxruntime /
huggingface versions cannot clash with the server's, its memory goes back when it exits, and a
stuck run can be killed. Only one run at a time (`_ONE`): two at once would starve the server on a
small VPS.

What the owner should know (also on the card): a 30 second clip takes about 5 to 30 seconds
depending on the CPU, and the "small" model hears Vietnamese less well than Groq's large Whisper.
`NAOTA_LOCAL_STT_MODEL` selects another size (base, small, medium, large-v3-turbo) for a stronger
or weaker machine.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
import uuid
from pathlib import Path
from typing import Optional

import localefmt
import winproc
from config import STATE_DIR

ROOT = STATE_DIR / 'local-ear'
LIB_DIR = ROOT / 'lib'
MODEL_DIR = ROOT / 'models'
TMP_DIR = ROOT / 'tmp'
WORKER = Path(__file__).resolve().parent / 'offline_ear' / 'worker.py'
MODEL = (os.getenv('NAOTA_LOCAL_STT_MODEL') or 'small').strip() or 'small'
TIMEOUT = 600.0  # one transcription: long clip, slow CPU, but never unbounded
INSTALL_TIMEOUT = 1800.0  # about 1GB over a slow VPS link
SIZE_HINT = '~1 GB'
_ONE = asyncio.Lock()

# Hugging Face settings shared by install and transcription. HF_HOME lives under STATE_DIR because
# the Docker user's home may be read-only.
_HF_ENV = {'HF_HUB_DISABLE_TELEMETRY': '1', 'PYTHONNOUSERSITE': '1', 'HF_HOME': str(ROOT / 'hf')}


def describe() -> dict:
    return {
        'id': 'local_ear',
        'ten': localefmt.chu('Bộ nghe offline (Whisper)', 'Offline ear (Whisper)'),
        'mo_ta': localefmt.chu(
            'Nghe tin thoại và lời nói trong video khách gửi ngay trên máy này, không cần API key nào. '
            'Naota chỉ dùng khi không có gói ChatGPT hay key Groq, OpenAI, Gemini, hoặc tất cả đang lỗi. '
            'Tải về khoảng 1 GB. Máy yếu nghe chậm hơn (một video 30 giây mất vài chục giây) và nghe '
            'tiếng Việt kém hơn Groq.',
            "Hears voice messages and the speech in customers' videos on this machine, with no API key. "
            'Naota uses it only when there is no ChatGPT plan and no Groq, OpenAI or Gemini key, or all '
            'of them fail. About 1 GB to download. A weak machine hears slowly (a 30 second video can '
            'take tens of seconds) and less accurately than Groq.',
        ),
        'dung_luong_uoc': SIZE_HINT,
    }


def _has_library() -> bool:
    return (LIB_DIR / 'faster_whisper').is_dir()


def _has_model() -> bool:
    try:
        return next(MODEL_DIR.rglob('model.bin'), None) is not None
    except OSError:
        return False


def installed() -> bool:
    """Both the library and the model are on disk, so `transcribe` can run."""
    return _has_library() and _has_model()


def _folder_bytes(folder: Path) -> int:
    total = 0
    try:
        for item in folder.rglob('*'):
            if item.is_file():
                total += item.stat().st_size
    except OSError:
        pass
    return total


def _megabytes(count: int) -> str:
    return f'{count / 1024 / 1024:.0f} MB' if count else ''


def _card_state(job: dict):
    if job.get('dang_chay'):
        return 'dang_cai', localefmt.chu(
            'Đang tải bộ nghe về, việc này mất vài phút.',
            'Downloading the offline ear, this takes a few minutes.',
        )
    if installed():
        return 'san_sang', localefmt.chu(f'Sẵn sàng, mô hình {MODEL}.', f'Ready, model {MODEL}.')
    if ROOT.exists():
        return 'chua_cai', localefmt.chu(
            'Bản tải về chưa đủ (thiếu thư viện hoặc mô hình). Bấm cài lại.',
            'The download is incomplete (library or model missing). Install again.',
        )
    return 'chua_cai', localefmt.chu(
        'Chưa cài. Không có key nào thì Naota chưa nghe được tin thoại.',
        'Not installed. Without a key Naota cannot hear voice messages yet.',
    )


def status(d: dict, job: dict) -> dict:
    """Fill this tool's card fields for `optional_tools.trang_thai`."""
    state, reason = _card_state(job)
    present = ROOT.exists()
    d.update(
        {
            'trang_thai': state,
            'ly_do': reason,
            'go_duoc': present and not job.get('dang_chay'),
            'duong_dan': str(ROOT) if present else '',
            'dung_luong': _megabytes(_folder_bytes(ROOT)) if present else '',
        }
    )
    return d


def install_command() -> tuple:
    """(argv, cwd, env, timeout, error if Python cannot start) for `optional_tools._chay_tai`."""
    ROOT.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, **_HF_ENV}
    argv = [sys.executable, '-s', str(WORKER), '--install', '--lib', str(LIB_DIR)]
    argv += ['--model', MODEL, '--model-dir', str(MODEL_DIR)]
    failure = localefmt.chu(
        'Không chạy được Python để cài bộ nghe.', 'Python could not be run to install the ear.'
    )
    return argv, str(ROOT), env, INSTALL_TIMEOUT, failure


def remove() -> dict:
    if ROOT.exists():
        shutil.rmtree(ROOT, ignore_errors=True)
        return {'ok': True}
    return {
        'ok': False,
        'error': localefmt.chu(
            'Bộ nghe offline chưa được cài.', 'The offline ear is not installed.'
        ),
    }


def _threads() -> int:
    """Keep one core for the server. Whisper grabs every core by default, and on a 1-2 vCPU VPS a
    voice message then starved uvicorn until /health failed. NAOTA_LOCAL_STT_THREADS overrides."""
    try:
        wanted = int(os.environ.get('NAOTA_LOCAL_STT_THREADS') or 0)
    except ValueError:
        wanted = 0
    if wanted > 0:
        return wanted
    return max(1, (os.cpu_count() or 2) - 1)


def _last_json(out: str) -> dict:
    """The last line of `out` that parses as a JSON object, or {}."""
    for line in reversed((out or '').splitlines()):
        candidate = line.strip()
        if not candidate.startswith('{'):
            continue
        try:
            return json.loads(candidate)
        except ValueError:
            pass
    return {}


def _failure(stt, reason: str, *detail) -> dict:
    return {'ok': False, 'ly_do': reason, 'noi_voi_naota': stt.loi_thanh_dong(*detail)}


async def transcribe(data: bytes, file_name: str = 'audio', lang: Optional[str] = None) -> dict:
    """Same contract as `stt.groq_nghe`: {"ok", "text", "model"} or {"ok": False, "ly_do", "noi_voi_naota"}."""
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
    argv = [sys.executable, '-s', str(WORKER), '--lib', str(LIB_DIR), '--model', MODEL]
    argv += ['--model-dir', str(MODEL_DIR), '--lang', str(lang or '')]
    argv += ['--threads', str(_threads()), str(clip)]
    try:
        async with _ONE:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(ROOT),
                env=env,
                **winproc.kwargs_no_window(),
            )
            try:
                out, err = await asyncio.wait_for(proc.communicate(), TIMEOUT)
            except asyncio.TimeoutError:
                proc.kill()
                await proc.wait()
                return _failure(stt, 'loi', 'loi', 'bộ nghe offline chạy quá lâu')
        reply = _last_json(out.decode('utf-8', 'replace'))
        if not reply.get('ok'):
            stderr_tail = err.decode('utf-8', 'replace')[-200:]
            why = str(reply.get('error') or stderr_tail or f'mã {proc.returncode}')
            print(f'[stt local] {why}', file=sys.stderr)
            return _failure(stt, 'loi', 'loi', why[:200])
        text = stt.loc_ao_giac(str(reply.get('text') or '').strip())
        if not text:
            return _failure(stt, 'khong_nghe_ro', 'khong_nghe_ro')
        return {'ok': True, 'text': text, 'model': f'whisper-{MODEL} (offline)'}
    except Exception as e:  # noqa: BLE001 - a broken ear must never lose the message
        print(f'[stt local] {type(e).__name__}: {e}', file=sys.stderr)
        return _failure(stt, 'loi', 'loi', f'{type(e).__name__}')
    finally:
        clip.unlink(missing_ok=True)
