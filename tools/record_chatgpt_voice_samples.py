"""Record the ChatGPT Live voice previews in dashboard/voices/ again, one file per voice.

The Voice card plays `dashboard/voices/<voice>.mp3` when the owner presses "Nghe thử" with
ChatGPT Live selected. The nine voices (server/voice_live.py CHATGPT_VOICES) exist only on
Realtime v3 of the ChatGPT plan; the OpenAI API refuses these names, so an API key cannot make
them. This script records each one through the same path a real call uses:

    codex app-server  ->  thread/start  ->  thread/realtime/start (WebRTC, the chosen voice)

Codex keeps the ChatGPT login itself. This script never opens, reads or prints any token or key:
it only talks to the local `codex app-server` that NAOTA already starts for calls.

Run it on a machine where Codex is signed in to ChatGPT (`codex login`), from the repo root:

    pip install aiortc            # once, in any venv (WebRTC client), ffmpeg must be on PATH
    python tools/record_chatgpt_voice_samples.py            # all nine voices
    python tools/record_chatgpt_voice_samples.py maple sol  # only these

Each clip is cut to about 4 seconds (mono, 24 kHz, ~60 kbit/s), like the files it replaces.
After a run, update the voices row in dashboard/vendor/LICENSES.md (date, sentence used).
"""

from __future__ import annotations

import asyncio
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'server'))

import codex_realtime  # noqa: E402
from voice_live import CHATGPT_VOICES  # noqa: E402

OUT_DIR = ROOT / 'dashboard' / 'voices'
# Short, neutral, Vietnamese (the main language of the Voice card). About 4 seconds spoken.
SENTENCE = 'Xin chào, em là Naota. Anh chị cần em giúp việc gì hôm nay?'
SECONDS = 4.5
PROMPT = (
    'You are recording a voice preview. When asked, say exactly the given Vietnamese sentence, '
    'once, in a warm and natural tone. Say nothing else.'
)


async def _record_one(voice: str, target: pathlib.Path) -> None:
    from aiortc import RTCPeerConnection, RTCSessionDescription
    from aiortc.contrib.media import MediaRecorder

    srv = await codex_realtime.get_app_server()
    scratch = tempfile.mkdtemp(prefix='naota-voice-sample-')
    opened = await srv.request(
        'thread/start',
        {
            'ephemeral': True,
            'cwd': scratch,
            'sandbox': 'read-only',
            'approvalPolicy': 'never',
            'developerInstructions': 'Reply only: [FINAL]',
        },
        timeout=40,
    )
    thread_id = str(((opened or {}).get('thread') or {}).get('id') or '')
    if not thread_id:
        raise RuntimeError('codex app-server did not open a thread')
    queue = srv.subscribe(thread_id)

    raw = target.with_suffix('.raw.wav')
    pc = RTCPeerConnection()
    recorder = MediaRecorder(str(raw))
    pc.addTransceiver('audio', direction='sendrecv')
    pc.createDataChannel('oai-events')

    @pc.on('track')
    def _on_track(track):
        if track.kind == 'audio':
            recorder.addTrack(track)

    await pc.setLocalDescription(await pc.createOffer())
    try:
        await srv.request(
            'thread/realtime/start',
            {
                'threadId': thread_id,
                'version': 'v3',
                'outputModality': 'audio',
                'transport': {'type': 'webrtc', 'sdp': pc.localDescription.sdp},
                'prompt': PROMPT,
                'voice': voice,
                'includeStartupContext': False,
                'clientManagedHandoffs': True,
                'flushTranscriptTailOnSessionEnd': False,
                'realtimeStartInstructions': 'Do no work. Reply only: [FINAL]',
            },
            timeout=30,
        )
        answer = ''
        while not answer:
            msg = await asyncio.wait_for(queue.get(), 25)
            if msg.get('method') == 'thread/realtime/sdp':
                answer = str((msg.get('params') or {}).get('sdp') or '')
            elif msg.get('method') == 'thread/realtime/error':
                raise RuntimeError(str((msg.get('params') or {}).get('message') or 'error'))
        await pc.setRemoteDescription(RTCSessionDescription(sdp=answer, type='answer'))
        await recorder.start()
        await srv.request(
            'thread/realtime/appendText',
            {'threadId': thread_id, 'text': 'Say exactly: ' + SENTENCE},
            timeout=10,
        )
        # Wait until the assistant finishes speaking, then give the audio a moment to drain.
        while True:
            msg = await asyncio.wait_for(queue.get(), 30)
            params = msg.get('params') or {}
            if msg.get('method') == 'thread/realtime/transcript/done' and params.get('role') != 'user':
                break
        await asyncio.sleep(1.0)
    finally:
        await recorder.stop()
        await pc.close()
        try:
            await srv.request('thread/realtime/stop', {'threadId': thread_id}, timeout=5)
        except Exception:
            pass
        srv.unsubscribe(thread_id)
        shutil.rmtree(scratch, ignore_errors=True)

    # Drop leading silence, keep about SECONDS, encode like the original clips.
    subprocess.run(
        [
            'ffmpeg', '-y', '-loglevel', 'error', '-i', str(raw),
            '-af', 'silenceremove=start_periods=1:start_threshold=-45dB,afade=t=out:st=%.2f:d=0.3'
            % (SECONDS - 0.3),
            '-t', str(SECONDS), '-ac', '1', '-ar', '24000', '-b:a', '64k', str(target),
        ],
        check=True,
    )
    raw.unlink(missing_ok=True)


async def main(argv: list[str]) -> int:
    if not shutil.which('ffmpeg'):
        print('ffmpeg is not on PATH')
        return 2
    voices = argv or list(CHATGPT_VOICES)
    unknown = [v for v in voices if v not in CHATGPT_VOICES]
    if unknown:
        print('Not a ChatGPT Live voice:', ', '.join(unknown))
        return 2
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    failed = 0
    for voice in voices:
        target = OUT_DIR / f'{voice}.mp3'
        try:
            await _record_one(voice, target)
            print('ok', target.relative_to(ROOT))
        except Exception as exc:  # keep going with the other voices
            failed += 1
            print('failed', voice, type(exc).__name__, str(exc)[:200])
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(asyncio.run(main(sys.argv[1:])))
