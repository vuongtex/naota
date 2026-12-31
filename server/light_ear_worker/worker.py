"""Child process of the light Vietnamese ear. `server/light_ear.py` runs it; the server never imports it.

It sits alone in its folder on purpose: Python puts a script's folder first on `sys.path`, and
`server/` holds modules named like libraries. The LAST stdout line is the JSON result.
  --install   pip installs the libraries into --lib, then fetches the model files into --model-dir
  <audio>     writes down one recording with what is already on disk, no network"""

import argparse
import contextlib
import hashlib
import json
import os
import subprocess
import sys
import urllib.request

PACKAGES = ('sherpa-onnx>=2.0,<3', 'numpy', 'av')
# VietASR by its author, licence Apache-2.0, pinned to one revision and checked by hash.
SOURCE = (
    'https://huggingface.co/zzasdf/viet_iter3_pseudo_label/resolve/'
    'e827965a37aab92a4455566fac49c0e80a23afef/'
)
FILES = {
    'encoder.onnx': (
        'exp/encoder-epoch-12-avg-8.int8.onnx',
        'b3abdef7a660fea7faf5e076b3c7613b0fc98406707103784d018189bb522124',
    ),
    'decoder.onnx': (
        'exp/decoder-epoch-12-avg-8.onnx',
        'd1d27cca84c824a8acf5ce6edf0f2c0880cfe295d2e69b95134de1707e1d9998',
    ),
    'joiner.onnx': (
        'exp/joiner-epoch-12-avg-8.int8.onnx',
        '38ec49e1c18e4feb0cad4de13e25c83a866cf56f4a66f22e8ff579d591a69a46',
    ),
    'tokens.txt': (
        'data/Vietnam_bpe_2000_new/tokens.txt',
        'f536d03c2e95ebd2930cf0abec88e823bd17d3c1933da7ae6a82db3b80605e15',
    ),
}
RATE = 16000
# A long clip is cut at its quietest moment inside this window (seconds), so memory stays flat and
# no word is cut in two.
CUT_FROM, CUT_TO = 12, 20
# On plain noise the model answers one of these. Real people say them too, but not in FILLER_LONG seconds.
FILLERS = ('ừ', 'à', 'ờ', 'ơ', 'ồ')
FILLER_LONG = 3
SILENT = 1e-4  # RMS below this is digital silence: nothing to hear


def _emit(**fields):
    print(json.dumps(fields), flush=True)


def _digest(path):
    total = hashlib.sha256()
    with open(path, 'rb') as stream:
        while block := stream.read(1 << 20):
            total.update(block)
    return total.hexdigest()


def _tls():
    """The system's certificates plus certifi's when present (a Mac's Python may have none)."""
    import ssl

    context = ssl.create_default_context()
    with contextlib.suppress(Exception):
        import certifi

        context.load_verify_locations(certifi.where())
    return context


def _fetch(folder, name, source=SOURCE):
    """Download one model file unless the right one is there; a wrong one never gets its name."""
    path, wanted = FILES[name]
    target = os.path.join(folder, name)
    if os.path.isfile(target) and _digest(target) == wanted:
        return
    print(f'Downloading {name} ...', flush=True)
    partial = target + '.part'
    request = urllib.request.Request(source + path, headers={'User-Agent': 'naota-ear'})
    with urllib.request.urlopen(request, timeout=60, context=_tls()) as reply:
        with open(partial, 'wb') as out:
            while block := reply.read(1 << 20):
                out.write(block)
    if _digest(partial) != wanted:
        os.remove(partial)
        raise RuntimeError(f'{name} arrived damaged, install again')
    os.replace(partial, target)


def install(lib, model_dir):
    for folder in (lib, model_dir):
        os.makedirs(folder, exist_ok=True)
    print('Installing the libraries ...', flush=True)
    code = subprocess.call(
        [sys.executable, '-m', 'pip', 'install', '--no-cache-dir', '--disable-pip-version-check']
        + ['--only-binary', ':all:', '--upgrade', '--target', lib, *PACKAGES]
    )
    if code:
        raise RuntimeError(f'pip exited with code {code}')
    for name in FILES:
        _fetch(model_dir, name)
    _recognizer(lib, model_dir, 1)  # it must really load before the card says ready
    _emit(ok=True)


def _recognizer(lib, model_dir, threads):
    if lib not in sys.path:
        sys.path.insert(0, lib)
    import sherpa_onnx

    paths = {name.split('.')[0]: os.path.join(model_dir, name) for name in FILES}
    return sherpa_onnx.OfflineRecognizer.from_transducer(
        **paths, num_threads=threads, decoding_method='modified_beam_search'
    )


def _samples(path):
    """The recording (any format, or a video's sound) as mono 16 kHz floats."""
    import av
    import numpy

    parts = []
    with av.open(path) as box:
        if not box.streams.audio:
            return numpy.zeros(0, numpy.float32)
        shaper = av.AudioResampler(format='s16', layout='mono', rate=RATE)
        with contextlib.suppress(av.error.EOFError):
            for frame in box.decode(audio=0):
                parts += [piece.to_ndarray().reshape(-1) for piece in shaper.resample(frame)]
        parts += [piece.to_ndarray().reshape(-1) for piece in shaper.resample(None)]
    if not parts:
        return numpy.zeros(0, numpy.float32)
    return numpy.concatenate(parts).astype(numpy.float32) / 32768


def pieces(sound):
    """`sound` in stretches of at most CUT_TO seconds, cut where it is quietest."""
    import numpy

    step = RATE // 5
    start = 0
    while len(sound) - start > CUT_TO * RATE:
        window = sound[start + CUT_FROM * RATE : start + CUT_TO * RATE]
        loudness = numpy.square(window[: len(window) // step * step].reshape(-1, step)).mean(axis=1)
        cut = start + CUT_FROM * RATE + int(loudness.argmin()) * step + step // 2
        yield sound[start:cut]
        start = cut
    yield sound[start:]


def readable(text):
    """The model writes capitals and no punctuation: ordinary letters, a capital to start."""
    words = ' '.join(str(text or '').replace('<unk>', ' ').split()).lower()
    return words[:1].upper() + words[1:]


def transcribe(lib, model_dir, path, threads):
    if hasattr(os, 'nice'):
        with contextlib.suppress(OSError):
            os.nice(10)
    engine = _recognizer(lib, model_dir, threads)
    heard = []
    sound = _samples(path)
    for piece in pieces(sound):
        if len(piece) < RATE // 10 or float((piece * piece).mean()) ** 0.5 < SILENT:
            continue
        stream = engine.create_stream()
        stream.accept_waveform(RATE, piece)
        engine.decode_stream(stream)
        heard.append(stream.result.text)
    text = readable(' '.join(heard))
    if text.lower() in FILLERS and len(sound) >= FILLER_LONG * RATE:
        text = ''
    _emit(ok=True, text=text)


def main(argv=None):
    reader = argparse.ArgumentParser()
    reader.add_argument('--lib', required=True)
    reader.add_argument('--model-dir', required=True)
    reader.add_argument('--install', action='store_true')
    reader.add_argument('--threads', type=int, default=1)
    reader.add_argument('audio', nargs='?')
    args = reader.parse_args(argv)
    try:
        if args.install:
            install(args.lib, args.model_dir)
        else:
            transcribe(args.lib, args.model_dir, args.audio, max(1, args.threads))
    except Exception as exc:  # noqa: BLE001 - the caller reads the JSON line, not a traceback
        _emit(ok=False, error=f'{type(exc).__name__}: {exc}'[:300])
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
