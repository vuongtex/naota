"""Tiến trình chép lời bằng Whisper, không cần mạng. `server/local_stt.py` gọi file này như một
tiến trình con; server không bao giờ import nó.

Đặt trong thư mục riêng có chủ đích: Python đưa thư mục chứa script lên đầu `sys.path`, mà trong
`server/` có module trùng tên với thư viện faster-whisper dùng. Ở đây chỉ có mỗi file này.

Có hai cách chạy, và dòng stdout CUỐI là kết quả JSON (khi cài thì in thêm vài dòng tiến độ):
  --install   pip cài faster-whisper vào --lib rồi tải --model về --model-dir
  <audio>     chép lời một file âm thanh bằng model đã có sẵn"""

import argparse
import json
import os
import subprocess
import sys

PACKAGE = 'faster-whisper>=1.1,<2'
_PIP_FLAGS = ('--no-cache-dir', '--disable-pip-version-check', '--upgrade')


def _emit(**fields) -> None:
    """Viết một dòng JSON; nơi gọi lấy dòng cuối cùng làm kết quả."""
    line = json.dumps(fields, ensure_ascii=False)
    print(line, flush=True)


def _note(text: str) -> None:
    """Một dòng tiến độ bằng chữ thường."""
    print(text, flush=True)


def _open_model(lib, model, model_dir, threads=0):
    """Nạp WhisperModel chạy CPU, int8, từ thư viện cài trong `lib`."""
    sys.path.insert(0, lib)
    from faster_whisper import WhisperModel

    options = {
        'device': 'cpu',
        'compute_type': 'int8',
        'download_root': model_dir,
        'cpu_threads': threads or 0,
    }
    return WhisperModel(model, **options)


def _run_install(lib, model, model_dir) -> int:
    """Cài thư viện rồi tải model; mã thoát 0 khi xong cả hai."""
    os.makedirs(lib, exist_ok=True)
    os.makedirs(model_dir, exist_ok=True)
    _note(f'Installing {PACKAGE} ...')
    pip = [sys.executable, '-m', 'pip', 'install', *_PIP_FLAGS, '--target', lib, PACKAGE]
    status = subprocess.call(pip)
    if status:
        _emit(ok=False, error=f'pip exited with code {status}')
        return 1
    _note(f'Downloading the Whisper model {model} ...')
    _open_model(lib, model, model_dir)
    _emit(ok=True)
    return 0


def _yield_cpu() -> None:
    """Hạ độ ưu tiên để bản ghi dài không làm dashboard hay /health của server phải chờ."""
    nice = getattr(os, 'nice', None)
    if nice is None:
        return
    try:
        os.nice(10)
    except OSError:
        return


def _run_transcribe(lib, model, model_dir, path, lang, threads) -> int:
    """Chép lời `path` và in kết quả gồm chữ và ngôn ngữ nhận ra."""
    _yield_cpu()
    engine = _open_model(lib, model, model_dir, threads)
    segments, info = engine.transcribe(path, language=lang or None, vad_filter=True, beam_size=5)
    words = []
    for segment in segments:
        cleaned = segment.text.strip() if segment.text else ''
        if cleaned:
            words.append(cleaned)
    _emit(ok=True, text=' '.join(words), language=getattr(info, 'language', '') or '')
    return 0


def _arguments(argv):
    """Đọc dòng lệnh."""
    reader = argparse.ArgumentParser()
    reader.add_argument('--lib', required=True)
    reader.add_argument('--model', required=True)
    reader.add_argument('--model-dir', required=True)
    reader.add_argument('--install', action='store_true')
    reader.add_argument('--lang', default='')
    reader.add_argument('--threads', type=int, default=0)
    reader.add_argument('audio', nargs='?')
    return reader.parse_args(argv)


def main(argv=None):
    args = _arguments(argv)
    try:
        if not args.install:
            return _run_transcribe(
                args.lib, args.model, args.model_dir, args.audio, args.lang, args.threads
            )
        return _run_install(args.lib, args.model, args.model_dir)
    except Exception as exc:  # noqa: BLE001 - nơi gọi chỉ đọc dòng JSON, không đọc traceback
        message = f'{type(exc).__name__}: {exc}'
        _emit(ok=False, error=message[:300])
        return 1


if __name__ == '__main__':
    sys.exit(main())
