"""Tiến trình chép lời bằng Whisper, không cần mạng. `server/local_stt.py` gọi file này như một
tiến trình con; server không bao giờ import nó.

Đặt trong thư mục riêng có chủ đích: Python đưa thư mục chứa script lên đầu `sys.path`, mà trong
`server/` có module trùng tên với thư viện faster-whisper dùng. Ở đây chỉ có mỗi file này.

Có hai cách chạy, và dòng stdout CUỐI là kết quả JSON (khi cài thì in thêm vài dòng tiến độ):
  --install   pip cài faster-whisper vào --lib rồi tải --model về --model-dir
  <audio>     chép lời một file âm thanh bằng model đã có sẵn"""

import argparse
import contextlib
import json
import os
import subprocess
import sys

PACKAGE = 'faster-whisper>=1.1,<2'
_PIP_FLAGS = ('--no-cache-dir', '--disable-pip-version-check', '--upgrade')


def _emit(**fields) -> None:
    """Viết một dòng JSON; nơi gọi lấy dòng cuối cùng làm kết quả."""
    line = json.dumps(fields)  # ASCII: ống ra trên Windows không phải lúc nào cũng là UTF-8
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


def _run_install(lib, model, model_dir) -> bool:
    """Cài thư viện rồi tải model; True khi xong cả hai."""
    for folder in (lib, model_dir):
        os.makedirs(folder, exist_ok=True)
    _note(f'Installing {PACKAGE} ...')
    pip = [sys.executable, '-m', 'pip', 'install', *_PIP_FLAGS, '--target', lib, PACKAGE]
    status = subprocess.call(pip)
    if status:
        _emit(ok=False, error=f'pip exited with code {status}')
        return False
    _note(f'Downloading the Whisper model {model} ...')
    _open_model(lib, model, model_dir)
    _emit(ok=True)
    return True


def _yield_cpu() -> None:
    """Hạ độ ưu tiên để bản ghi dài không làm dashboard hay /health của server phải chờ."""
    # Windows không có os.nice; máy không cho hạ ưu tiên thì cứ chạy bình thường.
    if getattr(os, 'nice', None) is not None:
        with contextlib.suppress(OSError):
            os.nice(10)


def _samples(path):
    """Tiếng trong file `path` thành mảng số một kênh 16 kHz, cỡ mà Whisper nhận thẳng."""
    import av
    import numpy

    shaper = av.AudioResampler(format='s16', layout='mono', rate=16000)
    parts = [numpy.zeros((1, 0), numpy.int16)]
    with av.open(path) as box:
        for frame in box.decode(audio=0):
            parts += [piece.to_ndarray() for piece in shaper.resample(frame)]
        parts += [piece.to_ndarray() for piece in shaper.resample(None)]
    return numpy.concatenate(parts, axis=1).reshape(-1).astype(numpy.float32) / 32768


def _run_transcribe(lib, model, model_dir, path, lang, threads) -> bool:
    """Chép lời `path` và in kết quả gồm chữ và ngôn ngữ nhận ra."""
    _yield_cpu()
    engine = _open_model(lib, model, model_dir, threads)
    options = {'language': lang or None, 'vad_filter': True, 'beam_size': 5}
    try:
        segments, info = engine.transcribe(path, **options)
    except TypeError as exc:
        # PyAV 19 bỏ tham số `metadata_errors` mà faster-whisper 1.2 còn dùng để mở file.
        if 'metadata_errors' not in str(exc):
            raise
        segments, info = engine.transcribe(_samples(path), **options)
    words = []
    for segment in segments:
        cleaned = segment.text.strip() if segment.text else ''
        if cleaned:
            words.append(cleaned)
    _emit(ok=True, text=' '.join(words), language=getattr(info, 'language', '') or '')
    return True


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
    """Chạy một việc theo dòng lệnh; mã thoát 0 là thành công, 1 là có lỗi (đã in dòng JSON)."""
    args = _arguments(argv)
    try:
        if args.install:
            done = _run_install(args.lib, args.model, args.model_dir)
        else:
            done = _run_transcribe(
                args.lib, args.model, args.model_dir, args.audio, args.lang, args.threads
            )
    except Exception as exc:  # noqa: BLE001 - nơi gọi chỉ đọc dòng JSON, không đọc traceback
        message = f'{type(exc).__name__}: {exc}'
        _emit(ok=False, error=message[:300])
        done = False
    return 0 if done else 1


if __name__ == '__main__':
    sys.exit(main())
