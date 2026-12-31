"""Talking to Naota: spoken replies, the dashboard mic, composer suggestions and Live calls.

Routes, in the order main.py mounts them:

- GET /tts and GET /tts/voices: speech for a reply. Edge streams, OpenAI and ElevenLabs send
  one clip.
- POST /stt and POST /stt/fix: a finished recording turned into text, then tidied in context.
- /chat/suggest and /chat/plan: the composer's "+" switches and the ghost-text suggestion.
- GET /voice/call, /voice/ear, /voice/options: which call path, which ear, and the Voice card.
- WS /ws/voice-live: one Live call (ChatGPT Live, Gemini Live, OpenAI Realtime).
- WS /ws/voice-sample: one sentence in a ChatGPT Live voice, for the Voice card.

The router is named `app` on purpose: tests read decorators such as `@app.post("/stt")` in the
main family source. Several tests also lift single functions out of that source and run them
with their own doubles for the module-level names they use (`get_store`, `_brain_root`,
`_tg_answer`, `VOICE_BG_TIMEOUT`...). So those bodies keep plain module-level names, and each
name that belongs to main.py is a small stand-in below that looks the helper up in VoiceDeps when
called. A test that swaps `main.<name>` therefore reaches the code here as well.
"""

import asyncio
import contextlib
import json
import os
import sys
import time
import uuid
from collections.abc import Callable
from typing import NamedTuple

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile, WebSocket
from fastapi.responses import Response, StreamingResponse

import channel_context
import claude_cli
import codex_realtime
import config as cfgmod
import edge_speech
import grok_cli
import lang as lang_mod
import lang_registry
import localefmt
import nghe_sua
import next_prompt
import openai_audio
import openai_oauth
import phien_am
import plan_accounts
import stt
import transcript_fix
import voice_brain
import voice_call
import voice_ear
import voice_live
import voice_persona
import voice_sample
import workflow_chat
from routes.provider_models import antigravity_models as _agy_models


class VoiceDeps(NamedTuple):
    """main.py helpers this module calls. Every one is a lambda over the main.py name."""

    get_store: Callable
    brain_root: Callable
    brain_key: Callable
    brain_memory_dir: Callable
    fit_memory_index: Callable
    agents_dir: Callable
    agent_md_path: Callable
    agent_memory: Callable
    read_md: Callable
    effective_main: Callable
    ear_brain_provider: Callable
    own_chat_model: Callable
    note_pin_limit: Callable
    tg_answer: Callable
    tg_session: Callable
    tg_sessions: Callable
    agent_session_key: Callable
    notify_owner: Callable
    keep_voice_job: Callable
    edge_retry_delays: Callable
    edge_retry_fast_s: Callable
    voice_bg_timeout: float
    web_chat_prefix: str


class _Wiring:
    deps: VoiceDeps = None


_wiring = _Wiring()
app = APIRouter()


def _main_helper(field: str):
    """Stand-in for one main.py helper, resolved through the deps at every call."""

    def forward(*args, **kwargs):
        return getattr(_wiring.deps, field)(*args, **kwargs)

    forward.__name__ = forward.__qualname__ = field
    return forward


get_store = _main_helper('get_store')
_brain_root = _main_helper('brain_root')
_brain_key = _main_helper('brain_key')
_brain_memory_dir = _main_helper('brain_memory_dir')
_fit_memory_index = _main_helper('fit_memory_index')
_agents_dir = _main_helper('agents_dir')
_agent_md_path = _main_helper('agent_md_path')
_agent_memory = _main_helper('agent_memory')
_read_md = _main_helper('read_md')
_effective_main = _main_helper('effective_main')
_ear_brain_provider = _main_helper('ear_brain_provider')
_own_chat_model = _main_helper('own_chat_model')
_note_pin_limit = _main_helper('note_pin_limit')
_tg_answer = _main_helper('tg_answer')
_tg_session = _main_helper('tg_session')
_agent_sess_key = _main_helper('agent_session_key')
_notify_owner = _main_helper('notify_owner')
_keep_voice_job = _main_helper('keep_voice_job')


class _TelegramSessions:
    """The engine sessions table of main.py. It is created after register() runs, so each use
    fetches it again; only `pop` is needed here (dropping a one-shot voice circuit)."""

    def pop(self, key, default=None):
        return _wiring.deps.tg_sessions().pop(key, default)


_TG_SESS = _TelegramSessions()

# ---- Text to speech ---------------------------------------------------------------------------

_SPEED_MIN, _SPEED_MAX = 0.25, 4.0


def _rate_to_speed(edge_rate) -> float:
    """An Edge rate such as '+10%' or '-20%' as the OpenAI speed factor (1.1, 0.8)."""
    percent = (edge_rate or '').strip().replace('%', '')
    try:
        factor = 1.0 + float(percent) / 100.0
    except ValueError:  # an unreadable rate means normal speed
        return 1.0
    return min(_SPEED_MAX, max(_SPEED_MIN, factor))


def _edge_audio(piece) -> bytes:
    """Sound carried by one item of an Edge stream; word boundaries and the like carry none."""
    if piece['type'] != 'audio':
        return b''
    return piece['data']


async def _tts_edge(text, voice, rate) -> bytes:
    import edge_tts  # loaded on first use so the server starts light

    clip = bytearray()
    async for piece in edge_tts.Communicate(text, voice, rate=rate).stream():
        clip.extend(_edge_audio(piece))
    return bytes(clip)


async def _first_edge_chunk(source) -> bytes:
    """Read an Edge stream up to its first audio bytes; a stream with no audio is an error."""
    async for piece in source:
        chunk = _edge_audio(piece)
        if chunk:
            return chunk
    raise RuntimeError('Edge TTS returned no audio.')


async def _edge_attempts(text, voice, rate, pauses, slow_after):
    """(first chunk, stream) from one voice, asked again after each pause until audio arrives or
    `slow_after` seconds have gone."""
    started = time.monotonic()
    total = len(pauses) + 1
    for number in range(1, total + 1):
        source = edge_speech.request(text, voice, rate).stream()
        try:
            return await _first_edge_chunk(source), source
        except Exception as exc:  # noqa: BLE001 - retried below, or raised as it is
            with contextlib.suppress(Exception):
                await source.aclose()  # do not leave the half-open socket behind
            print(f'[TTS edge] {voice}: attempt {number}/{total} failed ({type(exc).__name__})',
                  file=sys.stderr)
            if number == total or time.monotonic() - started >= slow_after:
                raise
            await asyncio.sleep(pauses[number - 1])


async def _tts_edge_stream(text, voice, rate, plain=''):
    """Edge speech as (first chunk, async iterator over every chunk starting with that one).

    Waiting for the first chunk lets /tts still answer 502 when Edge fails outright. The voice is
    asked again after each pause in the main.py retry list; one that stays silent hands over to
    edge_speech's next voice, which reads `plain` (the text without Vietnamese respelling)."""
    pauses = tuple(_wiring.deps.edge_retry_delays())
    slow_after = _wiring.deps.edge_retry_fast_s()
    first, second = edge_speech.order(voice)
    words = {voice: text}
    try:
        head, source = await _edge_attempts(words.get(first, plain or text), first, rate, pauses,
                                            slow_after)
    except Exception:  # noqa: BLE001 - the next voice speaks instead of silence
        head, source = await _edge_attempts(words.get(second, plain or text), second, rate, (),
                                            slow_after)
        if first == voice:
            edge_speech.mark_silent(voice)

    async def chunks():
        yield head
        async for piece in source:
            data = _edge_audio(piece)
            if data:
                yield data

    return head, chunks()


async def _tts_openai(text, rate, settings) -> bytes:
    import httpx

    key = (settings.get('model') or {}).get('openai_api_key', '')
    if not key:
        raise RuntimeError('Chưa có OpenAI API key (đặt ở Models / Cài đặt).')
    voice_settings = settings.get('voice') or {}
    voice = voice_settings.get('openai_tts_voice') or 'alloy'
    speed = _rate_to_speed(rate)

    async def speak(model) -> bytes:
        if model.startswith('gpt-realtime'):  # not served by /audio/speech
            return await openai_audio.read_aloud(key, model, text, voice, speed)
        payload = {
            'model': model,
            'voice': voice,
            'input': text,
            'response_format': 'mp3',
            'speed': speed,
        }
        endpoint = 'https://api.openai.com/v1/audio/speech'
        async with httpx.AsyncClient(timeout=60) as openai_http:
            answer = await openai_http.post(endpoint, json=payload,
                                            headers={'Authorization': f'Bearer {key}'})
        if answer.status_code != 200:
            detail = {}
            with contextlib.suppress(Exception):
                detail = answer.json().get('error')
            if openai_audio.is_refusal(answer.status_code, detail):
                raise openai_audio.ModelRefused(f'{model}: HTTP {answer.status_code}')
        answer.raise_for_status()
        return answer.content

    chosen = voice_settings.get('openai_tts_model') or openai_audio.SPEECH
    refused = None
    for model in openai_audio.candidates(key, chosen):
        try:
            return await speak(model)
        except openai_audio.ModelRefused as exc:
            refused = exc
            openai_audio.note_refused(key, model)
            print(f'[TTS openai] {model} refused, trying the next model', file=sys.stderr)
    raise refused


async def _tts_elevenlabs(text, settings) -> bytes:
    import tts_eleven  # the model that speaks Vietnamese, the same one voice notes use

    clip = await tts_eleven.synth(text, settings)
    return clip


_EDGE_STREAM_HEADERS = {'Cache-Control': 'no-cache', 'Accept-Ranges': 'none'}
_VOICE_UNAVAILABLE = (
    'Giọng đã chọn hiện không phát được. Vui lòng thử lại hoặc chọn giọng khác.',
    'The selected voice cannot play right now. Please try again or choose another voice.',
)
_NO_AUDIO = ('TTS không trả audio.', 'TTS returned no audio.')
_ENGLISH_FLAG = {'1': True, '0': False}


@app.get("/tts")
async def tts(
    text: str = Query(...),
    voice: str = Query("en-US-EmmaMultilingualNeural"),
    rate: str = Query("+5%"),
    en: str = Query(""),
):
    """Speak `text` with the chosen provider. An Edge voice that stays silent hands over to the next
    one; a paid provider that fails is reported.

    `en` is the browser's verdict on whether the whole message is English ("1"/"0"): English is read
    in English, Vietnamese keeps the Vietnamese pronunciation of English words."""
    # Older cached pages may still send "auto" (it is resolved per chunk in voice-lang.js now),
    # which Edge would refuse.
    picked = "en-US-EmmaMultilingualNeural" if voice == "auto" else voice
    prefs = cfgmod.read_settings()
    provider = str((prefs.get('voice') or {}).get('tts_provider') or 'edge').lower()
    try:
        if provider == 'elevenlabs':
            clip = await _tts_elevenlabs(text, prefs)
        elif provider == 'openai':
            clip = await _tts_openai(text, rate, prefs)
        else:
            # phien_am rewrites only what is SPOKEN (English words the Vietnamese way, or an
            # English reply for an English voice); the chat bubble keeps the original text.
            said, said_voice = phien_am.speech_plan(text, picked, _ENGLISH_FLAG.get(en))
            _first, chunks = await _tts_edge_stream(said, said_voice, rate, text)
            # A stream has no Content-Length, so the browser is told not to ask for ranges.
            return StreamingResponse(chunks, media_type='audio/mpeg', headers=_EDGE_STREAM_HEADERS)
    except Exception as exc:  # noqa: BLE001 - every provider failure is the same 502
        print(f'[TTS {provider}] {type(exc).__name__}', file=sys.stderr)
        raise HTTPException(502, localefmt.chu(*_VOICE_UNAVAILABLE))
    if not clip:
        raise HTTPException(502, localefmt.chu(*_NO_AUDIO))
    media_type = 'audio/wav' if clip[:4] == b'RIFF' else 'audio/mpeg'
    return Response(content=clip, media_type=media_type, headers={'Cache-Control': 'no-cache'})


# ---- The dashboard mic and the composer -------------------------------------------------------


async def _dictated_chat(session: str):
    """The chat row the user is dictating into, or None (then the main model's ear is used).
    "agent:<slug>@<brain>" stands for a discussion with that agent that has no message yet."""
    wanted = session.strip()[:200]
    if wanted.startswith('agent:'):
        channel, _at, brain = wanted.partition('@')
        return {'channel': channel, 'brain': brain or 'brain'}
    if not wanted:
        return None
    try:
        return await asyncio.to_thread(lambda: get_store().get_session(wanted))
    except Exception:  # noqa: BLE001 - an unknown chat simply hears with the main ear
        return None


@app.post("/stt")
async def stt_route(
    file: UploadFile = File(...),
    lang: str = Form(""),
    draft: str = Form(""),
    session: str = Form(""),
):
    """A finished dashboard recording (webm/opus) turned into text by the selected ear.

    Answers {"ok": true, "text": ...} or {"ok": false, "ly_do": ...}; on failure the browser keeps the
    Web Speech text, so the turn is not lost."""
    prefs = cfgmod.read_settings()
    audio = await file.read()
    # In a partner's chat, or a chat pinned to a model, that model's vendor hears the words.
    vendor = _ear_brain_provider(prefs, row=await _dictated_chat(session))
    ear = voice_ear.select_ear(prefs, vendor, lang)
    if ear['kind'] == 'upload':
        # voice_ear.transcribe_upload adds the vocabulary hints, name fixes and the draft check.
        return await voice_ear.transcribe_upload(
            prefs, audio, file.filename or 'voice.webm', lang, draft,
            provider=ear['provider'], fallbacks=ear.get('fallbacks') or ())
    # Only reached from a stale page: a current one uploads only when /voice/ear says so.
    why = 'tai_tat' if ear['reason'] == voice_ear.REASON_OFF else 'thieu_key'
    return {'ok': False, 'text': '', 'model': '', 'ly_do': why}


_UNREADABLE = object()


async def _json_body(request: Request):
    """The request body as JSON, or _UNREADABLE when it does not parse (JSON null stays None)."""
    try:
        return await request.json()
    except Exception:  # noqa: BLE001 - a bad body is answered, not raised
        return _UNREADABLE


@app.post("/stt/fix")
async def stt_fix_route(req: Request):
    """Correct what the mic heard (transcript_fix.py).

    Body {"text", "final", "context": [recent messages], "quick", "session"}. `session` is the chat the
    words go to: one with its own model has them tidied by that model's vendor. With `final` the main brain rewrites
    the whole sentence in context (`quick`: the text came from a speech model, so only a model that
    answers within a second may polish it, never a subscription CLI). Without `final` (an older page)
    the word-level fix runs. Never an error: trouble falls back to the word rules.

    The text is never truncated here: a cut once lost everything past ~2.5 minutes of dictation."""
    payload = await _json_body(req)
    if payload is _UNREADABLE:
        return {'ok': False, 'text': '', 'ly_do': 'json_hong'}
    payload = payload or {}
    heard = str(payload.get('text') or '')
    prefs = cfgmod.read_settings()
    if not payload.get('final'):
        return {'ok': True, **await transcript_fix.fix_transcript(prefs, heard)}
    context = payload.get('context') or []
    history = [str(line)[:300] for line in context[-6:]] if isinstance(context, list) else []
    quick = bool(payload.get('quick'))
    row = await _dictated_chat(str(payload.get('session') or ''))
    try:
        chat = _own_chat_model(prefs.get('model') or {}, row)
    except Exception as exc:  # noqa: BLE001 - tidying never loses the sentence
        print(f'[stt/fix] chat model: {type(exc).__name__}', file=sys.stderr)
        chat = None
    tidy = await transcript_fix.rewrite_transcript(prefs, heard, history, quick=quick, chat=chat)
    return {'ok': True, **tidy}


@app.get("/chat/suggest")
def chat_suggest_state():
    """Whether next-message suggestions are on (switch in the composer's "+" menu), and `live`: how
    eagerly the box may complete a draft while the owner types (None: it does not)."""
    prefs = cfgmod.read_settings()
    return {'enabled': next_prompt.enabled(prefs), 'live': next_prompt.live_policy(prefs)}


@app.get("/chat/plan")
def chat_plan_state():
    """Whether API brains get the naota_plan tool (plan_tool.py); switch in the composer's "+" menu."""
    from plan_tool import enabled as plan_tool_enabled

    return {'enabled': plan_tool_enabled(cfgmod.read_settings())}


@app.post("/chat/suggest")
async def chat_suggest(req: Request):
    """The owner's likely next message after Naota answered (next_prompt.py).

    Body {"context": [{"role", "text"}, ...]} oldest first. With a non-empty "draft" only the rest of
    that sentence comes back, and "hint" is the suggestion that was showing. Never an error: trouble
    yields an empty suggestion and the box keeps its placeholder."""
    payload = await _json_body(req)
    if payload is _UNREADABLE:
        return {'ok': False, 'text': ''}
    payload = payload if isinstance(payload, dict) else {}
    prefs = cfgmod.read_settings()
    history, draft = payload.get('context'), payload.get('draft')
    if isinstance(draft, str) and draft:
        rest = await next_prompt.complete(prefs, history, draft, payload.get('hint') or '')
        return {'ok': True, **rest}
    guess = await next_prompt.suggest(prefs, history)
    return {'ok': True, **guess, 'live': next_prompt.live_policy(prefs)}


@app.get("/voice/call")
def voice_call_route():
    """Which engine the mic button opens (ChatGPT Live, a Live API, or Basic). Cheap, no network:
    the dashboard asks each time it loads the voice settings."""
    return {'ok': True, **voice_call.select_call_engine(cfgmod.read_settings())}


@app.get("/voice/ear")
def voice_ear_route():
    """The ear used for spoken turns (voice_ear.select_ear). Cheap, unlike /voice/options, which may
    wait up to 30 seconds on `agy models`."""
    prefs = cfgmod.read_settings()
    main_vendor = _effective_main(prefs).get('provider', '')
    return {'ok': True, **voice_ear.select_ear(prefs, main_vendor)}


def _listening_language(prefs: dict) -> str:
    """The language hint for a channel voice note: the pinned reply language, else the interface
    language, else "" so Whisper detects it.

    A reply_lang of "auto" must not force Vietnamese, or an English speaker gets a wrong
    Vietnamese sentence. ui_lang still counts in between, because reply_lang is "auto" by default
    and short Vietnamese clips heard without a hint come back as some other language."""
    for field in ('reply_lang', 'ui_lang'):
        code = lang_registry.chuan_hoa(prefs.get(field) or '')
        if code:
            return code
    return ''


async def listen_voice_note(data, ten='', agent=None):
    """A voice message from a channel, as text.

    Keys are read when the message arrives rather than when the bot starts, so a key pasted on the
    Models page serves the very next voice note instead of waiting, unnoticed, for a restart.
    Every ear the owner has gets a turn in the mic's order (voice_ear.order): Groq, OpenAI,
    Gemini, the ChatGPT plan, then offline Whisper from the Tools page (the light Vietnamese ear
    before them all when installed), the vendor of the main
    brain first, or of `agent`'s own model when the voice is meant for that agent (a dedicated
    bot). A missing or failing ear hands over to the next (`stt.listen_any`). The dashboard mic's
    vocabulary and mishearing fixes (nghe_sua) apply too, so "Nauta" arrives as "Naota"."""
    import local_stt, light_ear  # noqa: E401
    settings = cfgmod.read_settings()
    model_cfg = settings.get('model') or {}
    hint = _listening_language(settings.get('locale') or {})
    vocabulary = nghe_sua.fix_vocabulary(settings)
    chosen = voice_ear.setting(settings)
    order = voice_ear.order(settings, _ear_brain_provider(settings, agent=agent),
                            chosen if chosen != 'off' else 'auto', lang=hint)
    keys = {"groq": model_cfg.get("groq_api_key") or ""}
    keys["openai"] = model_cfg.get("openai_api_key") or ""
    keys["gemini"] = model_cfg.get("gemini_api_key") or ""
    keys["chatgpt"] = await voice_ear.chatgpt_creds() if "chatgpt" in order else {}
    whisper = local_stt.transcribe if local_stt.installed() else None
    light = light_ear.transcribe if 'viet' in order else None
    heard = await stt.listen_any(data, ten, keys, ngon_ngu=lang_registry.get(hint).stt if hint else '',
                                 hotwords=nghe_sua.goi_y_whisper(vocabulary), local=whisper,
                                 order=order, light=light)
    if heard.get('ok') and heard.get('text'):
        heard['text'] = nghe_sua.sua(heard['text'], vocabulary)
    return heard


# ---- The Voice card of Settings ---------------------------------------------------------------


def _model_item(model) -> dict:
    if not isinstance(model, dict):
        return {'id': str(model), 'label': str(model)}
    name = model.get('name')
    return {'id': model.get('id') or name or model, 'label': model.get('label') or name or model}


def _voice_models_items(models):
    """A model list from a CLI or the catalog (plain ids or dicts) as [{"id", "label"}]."""
    return [_model_item(model) for model in models or []]


def _voice_brain_models(pid, settings) -> list:
    """Models offered for one voice brain under Advanced > Model ([] for API brains, which show
    only "Default"). Call it in a worker thread: `agy models` alone can take 30 seconds."""
    model_settings = (settings or {}).get('model', {}) or {}

    def codex_list():
        return (model_settings.get('catalog', {}) or {}).get('openai-oauth') or []

    def grok_list():
        return (grok_cli.list_models() or []) if grok_cli.find_grok_cli() else []

    sources = {
        'antigravity': lambda: _agy_models(model_settings) or [],
        'codex': codex_list,
        'claude': lambda: claude_cli.list_models() or [],
        'grok': grok_list,
    }
    listed = []
    if pid in sources:
        with contextlib.suppress(Exception):  # a broken CLI simply offers no model
            listed = _voice_models_items(sources[pid]())
    return listed


def _voice_cli_models():
    """(Claude Code models, Grok models), [] for whichever fails. Both are slow (a scan of a big
    binary, a subprocess), so this runs in a worker thread."""
    found = []
    for lister in (claude_cli.list_models,
                   lambda: grok_cli.list_models() if grok_cli.find_grok_cli() else None):
        try:
            found.append(lister() or [])
        except Exception:  # noqa: BLE001 - a missing CLI lists no model
            found.append([])
    return found[0], found[1]


def _voice_hint(available, ready, missing) -> str:
    vi, en = ready if available else missing
    return localefmt.chu(vi, en)


_CODEX_READY = ('Đi HTTP stream trên gói ChatGPT, không dựng tiến trình: đường gói nhanh nhất.',
                'HTTP streaming on the ChatGPT plan, no process to start: the fastest plan route.')
_CODEX_MISSING = ('Chưa kết nối ChatGPT. Vào trang Models bấm Kết nối.',
                  'ChatGPT is not connected. Go to the Models page and click Connect.')
_CLAUDE_READY = ('Giữ một phiên Claude Code sống suốt lúc nói, không tool, không MCP. '
                 'Chọn haiku cho nhanh nhất.',
                 'Keeps one Claude Code session alive while you talk, no tools, no MCP. '
                 'Pick haiku for the fastest replies.')
_CLAUDE_MISSING = ('Chưa cài hoặc chưa đăng nhập Claude Code. Xem trang Models.',
                   'Claude Code is not installed or not signed in. See the Models page.')
_GROK_READY = ('Mỗi câu một lượt grok headless, nối lại mạch cũ nên có ký ức. '
               'Chữ về từng mẩu nên đọc được ngay khi Grok đang viết.',
               'One headless grok turn per sentence, resuming the thread so it remembers. '
               'Text arrives piece by piece, so speech starts while Grok writes.')
_GROK_MISSING = ('Chưa cài Grok Build (grok). Xem trang Models.',
                 'Grok Build (grok) is not installed. See the Models page.')


def _claude_voice_ready() -> bool:
    try:
        import claude_sdk_engine

        return bool(claude_sdk_engine.sdk_available() and claude_cli.find_claude_cli())
    except Exception:  # noqa: BLE001 - no SDK or no binary: not available
        return False


def _grok_voice_ready() -> bool:
    found = None
    with contextlib.suppress(Exception):
        found = grok_cli.find_grok_cli()
    return bool(found)


def _voice_brain_entry(pid, spec, model_cfg, agy_models, claude_models, grok_models) -> dict:
    """One brain of the detailed Voice card: is it usable, its models, a hint line.

    Plan brains go by the sign-in state of the Models page; no network call happens here."""
    key_field = spec['key_field']
    entry = {'id': pid, 'label': spec['label'],
             'available': not key_field or bool(model_cfg.get(key_field))}
    if spec['default_model']:
        entry['default_model'] = spec['default_model']
    if pid == "antigravity":
        entry['available'] = agy_models is not None
        entry['models'] = _voice_models_items(agy_models)
        entry['hint'] = '' if entry['available'] else localefmt.chu(
            'Chưa cài agy. Cài rồi Re-check ở trang Models.',
            'agy is not installed. Install it, then Re-check on the Models page.',
        )
    elif pid == "codex":
        tokens = model_cfg.get('openai_oauth') or {}
        entry['available'] = bool(tokens.get('access_token') or tokens.get('refresh_token'))
        catalog = model_cfg.get('catalog', {}) or {}
        entry['models'] = _voice_models_items(catalog.get('openai-oauth') or [])
        entry['hint'] = _voice_hint(entry['available'], _CODEX_READY, _CODEX_MISSING)
    elif pid == "claude":
        entry['available'] = _claude_voice_ready()
        entry['models'] = _voice_models_items(claude_models)
        entry['hint'] = _voice_hint(entry['available'], _CLAUDE_READY, _CLAUDE_MISSING)
    elif pid == "grok":
        entry['available'] = _grok_voice_ready()
        entry['models'] = _voice_models_items(grok_models) if entry['available'] else []
        entry['hint'] = _voice_hint(entry['available'], _GROK_READY, _GROK_MISSING)
    return entry


_KEY_FIELDS = ('groq_api_key', 'gemini_api_key', 'openai_api_key', 'openrouter_key')
_SAVED_VOICE_FIELDS = ('mode', 'brain_provider', 'brain_model', 'stt_provider', 'stt_model',
                       'live_provider', 'live_model', 'live_voice', 'hotwords')


def _saved_voice_settings(cfg: dict, voice_cfg: dict) -> dict:
    saved = {field: voice_cfg.get(field, '') for field in _SAVED_VOICE_FIELDS}
    per_brain = voice_cfg.get('brain_models')
    saved['brain_models'] = per_brain if isinstance(per_brain, dict) else {}
    # The switches below default to on, so a missing key reads as true.
    saved.update(
        loc_tap_am=False,
        focus_mode=voice_cfg.get("focus_mode") is not False,
        ear=voice_ear.setting(cfg),
        live_proactive=voice_cfg.get('live_proactive') is not False,
        live_turn=voice_live.turn_preset(voice_cfg.get('live_turn')),
    )
    return saved


def _live_entries(cfg: dict, model_cfg: dict) -> list:
    """The Live providers with their state. ChatGPT Live needs no key: Codex CLI plus a connected
    ChatGPT account."""
    chatgpt_ok, chatgpt_reason = codex_realtime.realtime_available(cfg)
    chatgpt_hint = voice_live.CHATGPT_UNAVAILABLE.get(chatgpt_reason, '')

    def entry(pid, spec):
        chatgpt = pid == 'chatgpt'
        return dict(
            id=pid, label=spec['label'],
            available=chatgpt_ok if chatgpt else bool(model_cfg.get(spec['key_field'])),
            hint=chatgpt_hint if chatgpt else '',
            default_model=spec['default_model'], voices=spec['voices'],
            default_voice=spec['default_voice'], transport=spec['transport'],
        )

    return [entry(pid, spec) for pid, spec in voice_live.catalog().items()]


def _tts_card(voice_cfg: dict, model_cfg: dict) -> dict:
    return {
        'provider': voice_cfg.get('tts_provider') or 'edge',
        'edge_voice': voice_cfg.get('edge_voice') or '',
        'openai_voice': voice_cfg.get('openai_tts_voice') or 'alloy',
        'openai_key_set': bool(model_cfg.get('openai_api_key')),
        'elevenlabs_voice': voice_cfg.get('elevenlabs_voice') or '',
        "elevenlabs_model": voice_cfg.get("elevenlabs_model") or "",
        "elevenlabs_models": _eleven_models(),
        'elevenlabs_key_set': bool(str(voice_cfg.get('elevenlabs_key') or '').strip()),
    }


@app.get("/voice/options")
async def voice_options(brains: int = 1):
    """Everything the Voice card of Settings needs: what is available, which keys exist, the call path.

    `brains=0` (compact card) skips the voice brain list and so never runs `agy models` (up to 30 s);
    that card picks a brain from `brain_choices`, defaulting to voice_brain.auto_brain."""
    cfg = cfgmod.read_settings()
    model_cfg, voice_cfg = cfg.get('model', {}) or {}, cfg.get('voice', {}) or {}
    brain_list = []
    if brains:
        # Two slow lookups, run side by side in worker threads and never on the event loop.
        agy, cli = await asyncio.gather(
            asyncio.to_thread(_agy_models, model_cfg), asyncio.to_thread(_voice_cli_models),
            return_exceptions=True,
        )
        lists = (None if isinstance(agy, BaseException) else agy,
                 *(([], []) if isinstance(cli, BaseException) else cli))
        brain_list = [_voice_brain_entry(pid, spec, model_cfg, *lists)
                      for pid, spec in voice_brain.BRAIN_PROVIDERS.items()]
    ears = []
    for choice in voice_ear.CHOICES:
        on_hand = choice in ('auto', 'off') or voice_ear.availability(cfg).get(choice, False)
        label = (voice_ear.EARS.get(choice) or {}).get('label', '')
        ears.append({'id': choice, 'label': label, 'available': on_hand})
    basic = voice_brain.config_from_settings(cfg).get('provider') or ''
    basic_label = (voice_brain.BRAIN_PROVIDERS.get(basic) or {}).get('label', '')
    # voice_brain, voice_ear and voice_live supply every list, so this page and the save path
    # agree on which providers exist.
    return {
        'ok': True,
        'voice': _saved_voice_settings(cfg, voice_cfg),
        # The ear in use with its reason ("In use: ..."), and the ears to pick from.
        'ear': voice_ear.select_ear(cfg, _effective_main(cfg).get('provider', '')),
        'ear_choices': ears,
        # Words that are always in the hearing vocabulary, listed on the page.
        'hotwords_goc': list(nghe_sua.BASE_VOCABULARY),
        'brain_providers': brain_list,
        # Why the fast lane last fell back to the main brain ('' when it did not, or recovered).
        'last_error': voice_brain.loi_lan_nhanh_gan_nhat(),
        'stt_providers': [
            {'id': pid, 'label': spec['label'],
             'available': not spec['key_field'] or bool(model_cfg.get(spec['key_field']))}
            for pid, spec in voice_brain.STT_PROVIDERS.items()
        ],
        'live_providers': _live_entries(cfg, {k: model_cfg.get(k) for k in _KEY_FIELDS}),
        'chatgpt_voice': (voice_cfg.get('chatgpt_voice')
                          or voice_live.PROVIDERS['chatgpt']['default_voice']),
        'voice_brains_active': voice_brain.active_count(),
        'call': voice_call.select_call_engine(cfg),
        # The voice brain of the Basic path ('' means the main brain).
        'voice_brain': {'id': basic, 'label': basic_label},
        # "Fast reply brain" under Advanced: only installed tools and saved keys are checked.
        'brain_auto': voice_brain.auto_brain(cfg),
        'brain_choices': [
            {'id': pid, 'label': spec['label'], 'available': voice_brain.brain_available(pid, cfg),
             'default_model': spec['default_model']}
            for pid, spec in voice_brain.BRAIN_PROVIDERS.items() if pid
        ],
        'tts': _tts_card(voice_cfg, model_cfg),
    }


def _eleven_models():
    from tts_eleven import MODELS as eleven_models

    return [{'id': name, 'vi': vietnamese} for name, vietnamese in eleven_models.items()]


# ---- Calls: who is speaking, and the main brain behind the call -------------------------------


def call_reply_language(meta=None) -> str:
    """Language the person really speaks in a call (`call_lang`, set by `_voice_ask_naota`), or ''.

    The handoff text is ChatGPT Live's rephrasing, sometimes English, so going by it would make the
    main brain answer in English mid-call. A call turn therefore pins its language at the channel
    default level; what the message itself asks for, and the Settings pin, still come first."""
    spoken = str((meta or {}).get('call_lang') or '')
    return lang_registry.chuan_hoa(spoken)


def _voice_agent(conv_sid, brain):
    """The partner on the line as {"brain", "slug"} (the `agent` argument of `_tg_answer`) when the
    call runs in a partner's chat (channel `agent:<slug>`); None otherwise.

    Without this, a call from the Partners page spoke and handed work off as plain Naota. Errors
    give None too, so the call still starts."""
    if not conv_sid:
        return None
    try:
        row = get_store().get_session(conv_sid) or {}
        persona = workflow_chat.persona_cua_phien(row)
        if persona and persona[0] == 'agent':
            root = _brain_root(brain)
            found = _agent_md_path(root, persona[1])
            if found is not None:
                return {'brain': root, 'slug': found.stem}
    except Exception as exc:  # noqa: BLE001 - never block the call
        print(f'[voice agent] {type(exc).__name__}: {exc}', file=sys.stderr)
    return None


def _agent_file_meta(agent: dict):
    """(frontmatter, body) of the partner's agent file."""
    return _read_md(_agents_dir(agent['brain']) / f"{agent['slug']}.md")


def _voice_persona(conv_sid, brain):
    """(name, identity block) of the partner on the call, for the call model's prompt; else None."""
    partner = _voice_agent(conv_sid, brain)
    if partner:
        try:
            meta, body = _agent_file_meta(partner)
            name = str(meta.get('name') or partner['slug']).strip()
            remembered = _agent_memory(partner['brain'], partner['slug'])
            role = str(meta.get('role') or '')
            return name, voice_persona.identity_block(name, role, body, remembered)
        except Exception as exc:  # noqa: BLE001 - the call goes on as plain Naota
            print(f'[voice persona] {type(exc).__name__}: {exc}', file=sys.stderr)
    return None


def _voice_partner_settings(cfg, conv_sid, brain) -> dict:
    """Settings for this one call, with the partner's own ChatGPT Live voice; globals untouched.

    The voice is read from the agent file only, never from chat text or the user's client. No
    agent, or a voice ChatGPT does not have, keeps the system voice."""
    voice_cfg = cfg.get('voice') or {}
    on_chatgpt = str(voice_cfg.get('live_provider') or '') == 'chatgpt'
    partner = _voice_agent(conv_sid, brain) if on_chatgpt else None
    own_voice = None
    if partner:
        try:
            meta, _body = _agent_file_meta(partner)
            own_voice = str(meta.get('chatgpt_voice') or '').strip()
        except (OSError, ValueError, TypeError):
            own_voice = None
    if own_voice is None or own_voice not in voice_live.CHATGPT_VOICES:
        return cfg
    return dict(cfg, voice=dict(voice_cfg, chatgpt_voice=own_voice))


def _voice_brain_conf(conf, conv_sid, brain) -> dict:
    """The fast voice lane's settings for this chat, with the partner prompt in a partner's chat."""
    speaker = _voice_persona(conv_sid, brain)
    if speaker:
        prompt = voice_persona.apply(voice_brain.SYSTEM_PROMPT, *speaker)
        return dict(conf, system=prompt)
    return conf


# Runs currently on each chat's shared voice circuit (`voice:<sid>`), by chat id.
_VOICE_SHARED_RUNS: dict[str, int] = {}


async def _voice_ask_naota(
    request: str, conv_sid: str, brain: str, key: str = "", progress=None, call_lang: str = ""
) -> str:
    """One main-brain turn for a call: the Live `ask_naota` tool, or a fast-lane background job.

    Returns the text to say. Errors come back as a sentence for the model to read, since raising
    would end the Live session. The turn runs through `_tg_answer` on engine circuit `key`; with no
    `key` it uses the chat's shared `voice:<sid>` circuit, or, when that one is busy (a handoff
    outliving its call, say), a throwaway `voice:<sid>:<id>` circuit so this run is not queued
    behind it. Throwaway circuits are dropped afterwards. `phien_kho` ties the turn to the chat
    being spoken in (the brain sees that conversation, no stray Telegram chat appears) and
    `ghi_kho=False` leaves storing the result to the caller.

    `progress` is an async callback for the brain's step lines, so Live can tell how far it got."""
    chat_id = str(conv_sid or '')
    one_shot = bool(key)
    if not key and _VOICE_SHARED_RUNS.get(chat_id):
        key, one_shot = f"voice:{conv_sid}:{uuid.uuid4().hex[:8]}", True
    circuit = key or f'voice:{conv_sid}'
    if not one_shot:
        # Count the runs on the shared circuit: a request that arrives while one is running there
        # takes a throwaway circuit (above) instead of queueing; the count is a transient guard.
        _VOICE_SHARED_RUNS[chat_id] = _VOICE_SHARED_RUNS.get(chat_id, 0) + 1
    try:
        # In a partner's chat the work goes to that partner (its prompt, model and memory).
        agent = _voice_agent(conv_sid, brain)
        state = _tg_session(_agent_sess_key(circuit, agent))
        try:
            root = _brain_root(brain)
            if os.path.isdir(root):
                state['brain'] = root
        except Exception:  # noqa: BLE001 - keep the session's own brain
            pass
        try:
            answer = await _tg_answer(
                request,
                meta={"chat_id": circuit, "call_lang": call_lang},
                progress=progress,
                channel='cli',
                phien_kho=str(conv_sid or ''),
                ghi_kho=False,
                agent=agent,
            )
        except Exception as exc:
            return f'Bộ não chính lỗi: {type(exc).__name__}: {exc}'
        finally:
            if one_shot:
                _TG_SESS.pop(_agent_sess_key(circuit, agent), None)
    finally:
        if not one_shot:
            left = _VOICE_SHARED_RUNS.get(chat_id, 0) - 1
            if left > 0:
                _VOICE_SHARED_RUNS[chat_id] = left
            else:
                _VOICE_SHARED_RUNS.pop(chat_id, None)
    if isinstance(answer, dict):
        spoken = channel_context.strip_control_blocks(str(answer.get('text') or ''))[:6000]
        return spoken or '(không có nội dung)'
    return str(answer or '')[:6000]


async def _voice_after_call(
    conv_sid: str, brain: str, request: str, result: str, status: str = "done"
) -> bool:
    """Hand the answer of a Live handoff that outlived its call to the call's chat.

    Hanging up no longer cancels the work: like any background result the answer goes through
    `_notify_owner` to `web:<sid>` (chat, bell, push) as a job card titled with the request.
    `status` is done, failed, timeout or cancelled; the last two carry no answer, so a short line
    says the work stopped. Returns True once the owner was reached."""
    chat_id = str(conv_sid or '').strip()
    if status == 'timeout':
        minutes = int(VOICE_BG_TIMEOUT // 60)
        text = localefmt.chu(
            f'Việc giao trong cuộc gọi vẫn chưa xong sau {minutes} phút kể từ lúc cúp máy nên đã '
            'dừng, chưa có kết quả. Giao lại, hoặc hỏi thẳng ở khung chat để chạy trực tiếp.',
            f'The job handed over during the call was still not done {minutes} minutes after the '
            'call ended, so it was stopped without a result. Hand it over again, or ask in the '
            'chat to run it directly.',
        )
    elif status == 'cancelled':
        text = localefmt.chu('Việc giao trong cuộc gọi đã dừng giữa chừng, chưa có kết quả.',
                             'The job handed over during the call was stopped before it finished, '
                             'there is no result.')
    else:
        text = str(result or '').strip()
    if not chat_id or not text:
        return False
    card = {'kind': 'job', 'status': status, 'title': str(request or '')[:160]}
    label = localefmt.chu('Cuộc gọi', 'Call')
    try:
        reached, _why = await _notify_owner(
            WEB_CHAT_PREFIX + chat_id, text, kind='answer', label=label, source='voice',
            brain=brain, viec=card,
        )
    except Exception as exc:  # noqa: BLE001 - the call is over, nobody else would see this
        failure = f'{type(exc).__name__}: {exc}'
        print(f'[voice live] after-call delivery failed: {failure}', file=sys.stderr)
        reached = False
    return bool(reached)


def _live_call_lang(said, recognition_lang='') -> str:
    """The language pinned on a brain turn started from a Live call.

    For an empty or unreadable line with the mic on auto, `call_language` gives ''; then the
    configured reply language is used, not the language of the (often English) handoff text."""
    detected = lang_mod.call_language(said, recognition_lang)
    return detected or localefmt.ngon_ngu_tra_loi()


def _voice_quota_frame(prov) -> dict:
    """ChatGPT Live said the plan is out of quota. The account rests until its reset time, as a chat
    turn would (`_note_pin_limit`), so the next call or reconnect takes the next ChatGPT account,
    or the next path (Live with an API key, then Basic) once all are out. Returns the page frame."""
    reset_at = float(getattr(getattr(prov, 'quota', None), 'reset_epoch', 0) or 0)
    try:
        account = getattr(prov, 'account', None) or plan_accounts.MAIN
        _note_pin_limit("codex", reset_at, account=account)
    except Exception as exc:  # noqa: BLE001 - resting the account must not break the call
        print(f'[chatgpt live] rest: {type(exc).__name__}: {exc}', file=sys.stderr)
    back = localefmt.format_ts(reset_at, '%H:%M') if reset_at > time.time() else ''
    vi_back = f' (mở lại lúc {back})' if back else ''
    en_back = f' (back at {back})' if back else ''
    vi = (f'ChatGPT Live đã hết lượt của gói ChatGPT{vi_back}. '
          'Naota chuyển sang tài khoản hoặc đường gọi kế tiếp.')
    en = (f'ChatGPT Live is out of quota on the ChatGPT plan{en_back}. '
          'Naota moves to the next account or call path.')
    return {'type': 'error', 'code': 'quota', 'message': localefmt.chu(vi, en)}


# ---- Hear a ChatGPT Live voice ------------------------------------------------------------------


@app.websocket("/ws/voice-sample")
async def voice_sample_ws(ws: WebSocket):
    """The Voice card's "hear this voice" for ChatGPT Live; frames are described in voice_sample."""
    if cfgmod.gate_active() and not cfgmod.valid_session(ws.cookies.get('naota_session', '')):
        return await ws.close(code=1008)
    await ws.accept()

    async def receive():
        while True:
            packet = await ws.receive()
            if packet.get('type') == 'websocket.disconnect':
                return None
            with contextlib.suppress(ValueError, TypeError):
                frame = json.loads(packet.get('text') or '')
                if isinstance(frame, dict):
                    return frame

    async def send(frame):
        with contextlib.suppress(Exception):  # the page may be gone already
            await ws.send_text(json.dumps(frame, ensure_ascii=False))

    # Codex reads the login from its own file: put the Models page sign-in there, as a call does.
    with contextlib.suppress(Exception):
        await asyncio.to_thread(openai_oauth.write_codex_auth)
    await voice_sample.run(cfgmod.read_settings(), receive, send, on_quota=_voice_quota_frame)
    with contextlib.suppress(Exception):
        await ws.close()


# ---- The Live call -----------------------------------------------------------------------------


@app.websocket("/ws/voice-live")
async def voice_live_ws(
    ws: WebSocket,
    session_id: str = Query(""),
    brain: str = Query("brain"),
    lang: str = Query("vi-VN"),
):
    """Live voice call (Voice V2 Live tier): the browser sends PCM16 16 kHz and receives PCM16 24
    kHz.

    Frames to the browser: ready | interrupted | transcript | tool | turn_done | error (plus
    webrtc_answer, tool_result, reconnected). Frames from it: {"type":"text"},
    {"type":"ask","text","display","files"}, {"type":"context"}, {"type":"played"},
    {"type":"webrtc_offer"}, {"type":"stop"}; bytes are audio. "ask" is a message with attachments
    typed during the call: one main-brain turn runs here and the model only reads the answer, no
    parallel chat turn. "stop" ends the call (sent on every hang-up, silence and path switch, so it
    is not a cancel): a handoff still running finishes and posts its answer to the chat."""
    login_needed = cfgmod.gate_active()
    if login_needed and not cfgmod.valid_session(ws.cookies.get('naota_session', '')):
        return await ws.close(code=1008)
    await ws.accept()

    class _LiveCall:
        """What one call shares between its socket reader, provider reader and tool tasks."""

        def __init__(self):
            self.open = True  # turned off at hang-up; the socket gets nothing after that
            self.reply_text = ''  # the model's spoken answer so far, not stored yet
            self.page_context = ''  # the last [NGỮ CẢNH GIAO DIỆN: ...] block of the page
            self.last_said = ''  # the person's own last words, not the model's paraphrase
            self.tasks = set()  # every task the call started
            # Handoffs from the moment they are accepted until the brain answers. Hanging up does
            # not cancel these.
            self.brain_work = set()
            self.expired = set()  # handoffs cut by VOICE_BG_TIMEOUT once the call was over
            # Brain jobs in flight, number -> {"request", "started", "step"}. Another handoff
            # meanwhile is a filler ("ok, tell me when done": dropped), a progress question
            # (answered here at once) or new work (run alongside); nothing waits on a lock.
            self.jobs = {}
            self.job_count = 0
            self.last_status_at = 0.0  # last time Naota said something about background work
            self.heartbeat = None
            # When the model reads out a result that is already on screen (or a progress line),
            # that reading must not become another bubble or enter the history. `readbacks_due`
            # counts the readings to expect, `reading_back` is set during one.
            self.readbacks_due = 0
            self.reading_back = False
            # A file pasted mid-call: while its turn runs, and for ATTACHMENT_GUARD_S after the
            # answer was read, an ask_naota about "the image" or "the file" means that one file.
            self.attachments_busy = 0
            self.attachments_until = 0.0
            self.attachment_names = []

        def track(self, coro):
            task = asyncio.create_task(coro)
            self.tasks.add(task)
            task.add_done_callback(self.tasks.discard)
            return task

        def new_job(self, request, clock):
            self.job_count += 1
            return self.job_count, {'request': request, 'started': clock, 'step': ''}

        def running_requests(self):
            return [entry['request'] for entry in self.jobs.values()]

        def take_reply(self):
            spoken, self.reply_text = self.reply_text.strip(), ''
            return spoken

    def _live_error_text(exc) -> str:
        import secret_redact  # here, because a test runs this body with few globals

        said = str(exc) if isinstance(exc, RuntimeError) else f'{type(exc).__name__}: {exc}'
        # The Gemini Live address carries its key, and an address error quotes the address.
        return secret_redact.without_settings_keys(said, chosen.get('model'))

    def attempt(make, fallback=None):
        """make(), or `fallback` if it raises: for side steps that must not end the call."""
        try:
            return make()
        except Exception:  # noqa: BLE001 - deliberately broad, see above
            return fallback

    async def quiet(make, fallback=None):
        """`attempt` for a coroutine factory."""
        try:
            return await make()
        except Exception:  # noqa: BLE001 - deliberately broad, see above
            return fallback

    def logged(tag, exc, detail=True):
        text = f'{type(exc).__name__}: {exc}' if detail else str(exc)
        print(f'[{tag}] {text}', file=sys.stderr)

    call = _LiveCall()

    async def send(frame):
        if not call.open:
            return
        await quiet(lambda: ws.send_text(json.dumps(frame, ensure_ascii=False)))

    async def close_socket():
        await quiet(ws.close)

    async def refuse(frame):
        """Say why the call cannot continue, then hang up."""
        await send(frame)
        await close_socket()

    # The selected call path (voice_call) decides the provider, not the old live_provider key.
    chosen = cfgmod.read_settings()
    if voice_call.select_call_engine(chosen).get('engine') == 'basic':
        # An older page opened Live although no Live path works now (every ChatGPT account out
        # of quota and no Live key, say): point it to the Basic path.
        to_basic = localefmt.chu(
            'Đường gọi Live chưa dùng được lúc này, cuộc gọi chuyển sang đường Cơ bản.',
            'No Live path is available right now, the call switches to the Basic path.')
        return await refuse({'type': 'error', "code": "use_basic", 'message': to_basic})
    cfg = voice_call.live_settings(chosen)
    # A partner's own ChatGPT Live voice for this call; if that fails the shared voice stays.
    try:
        cfg = _voice_partner_settings(cfg, session_id, brain)
    except Exception as exc:  # noqa: BLE001
        # sys is looked up on demand: a test runs this route body with a minimal set of globals.
        print(f'[voice partner] {type(exc).__name__}: {exc}', file=__import__('sys').stderr)

    memory_index = ''
    if str((cfg.get('voice') or {}).get('live_provider') or '') == 'chatgpt':
        # ChatGPT Live goes through the Codex app-server, which reads ~/.codex/auth.json: copy the
        # Models page token there. The memory index lets the model know the person from the start.
        try:
            await asyncio.to_thread(openai_oauth.write_codex_auth)
        except Exception as exc:  # noqa: BLE001 - the call may still work with an older token
            logged('chatgpt live', f'token bridge: {exc}', detail=False)

        def read_memory_index():
            index_file = _brain_memory_dir(_brain_root(brain)) / 'MEMORY.md'
            if not index_file.exists():
                return ''
            text = index_file.read_text(encoding='utf-8')
            return _fit_memory_index(text, cap=voice_live.MEMORY_CHARS)

        memory_index = attempt(read_memory_index, '')
    # In a partner's chat the call speaks as that partner; on any failure it starts as Naota.
    partner = attempt(lambda: _voice_persona(session_id, brain))
    extra = {'persona': partner} if partner else {}
    try:
        prov = voice_live.make_provider(cfg, recognition_lang=lang, memory_index=memory_index,
                                        **extra)
        await prov.connect()
    except Exception as exc:  # noqa: BLE001 - reported to the page, which falls back
        return await refuse({'type': 'error', 'message': _live_error_text(exc)})
    chat_store = get_store()
    conv_sid = attempt(
        lambda: chat_store.get_or_create(session_id or None, brain=_brain_key(brain),
                                    engine=f'voice-live:{prov.name}', model=prov.model),
        session_id or '')

    async def restore_context():
        page = chat_store.get_messages_page(conv_sid, limit=12)
        await prov.restore_history(page.get('messages', []))
        return True

    if not await quiet(restore_context, False):
        await send({'type': 'error', 'message': localefmt.chu(
            'Không khôi phục được ngữ cảnh Live. Hãy mở mic lại.',
            'Could not restore the Live context. Please turn the mic on again.')})
        await prov.close()
        return await ws.close()
    # On transport "webrtc" (ChatGPT Live) the browser reaches the provider itself; this socket
    # then carries only SDP and text.
    await send({
        'type': 'ready', 'provider': prov.name, 'model': prov.model, 'session_id': conv_sid,
        'async_tools': prov.supports_async_tools(), 'transport': getattr(prov, 'transport', 'pcm'),
    })

    def now():
        return asyncio.get_running_loop().time()

    def store_quietly(role, text):
        attempt(lambda: chat_store.append_message(conv_sid, role, text))

    async def store_in_thread(role, text):
        await quiet(lambda: asyncio.to_thread(chat_store.append_message, conv_sid, role, text))

    async def ack_quietly(call_id, name, text):
        await quiet(lambda: prov.send_tool_ack(call_id, name, text))

    async def hand_back(make):
        """Hand the model a result; if that fails, the page is told why."""
        try:
            await make()
        except Exception as exc:  # noqa: BLE001 - shown to the person instead
            await send({'type': 'error', 'message': localefmt.chu(
                f'Không trả được kết quả cho model: {exc}',
                f'Could not return the result to the model: {exc}')})

    async def after_pause():
        """Hold a late result until nobody is talking, so it does not cut anyone off."""
        await prov.wait_quiet(voice_live.LATE_RESULT_WAIT_S)

    async def show_result(name, result):
        """The WHOLE answer (tables, links, files) becomes a bubble and goes into the history."""
        store_quietly('assistant', str(result))
        await send({'type': 'tool_result', 'name': name, 'text': str(result)})

    async def browser_frame(frame: dict) -> bool:
        """Act on one JSON frame from the page. Returns False for "stop"."""
        kind = frame.get('type')
        if kind == 'text' and frame.get('text'):
            typed = str(frame['text'])
            call.readbacks_due = 0  # typing carries the talk on, so the next answer is shown
            attempt(lambda: chat_store.append_message(conv_sid, "user", typed))
            await prov.send_text(typed)
        elif kind == "ask" and frame.get("text"):
            call.readbacks_due = 0
            message = str(frame['text'])[:20000]
            said = str(frame.get('display') or '')[:2000]
            names = [str(n)[:200] for n in frame.get('files') or [] if str(n or '').strip()]
            # Stored whole, file block and all: the page rebuilds the image bubble from it.
            attempt(lambda: chat_store.append_message(conv_sid, "user", message))
            call.last_said = said or call.last_said
            call.attachments_busy += 1
            call.attachment_names = names[:20]
            call.track(client_ask(message, said))
        elif kind == "context":
            # The open page or a selection. It is put in front of requests to the main brain, and
            # into the provider's silent channel where there is one (GPT-Live thinking.append).
            call.page_context = str(frame.get('text') or '')[:2000]
            await quiet(lambda: prov.send_context(call.page_context))
        elif kind == "played":
            # Cut off after N ms of playback: OpenAI Realtime trims its context to what was heard.
            await quiet(lambda: prov.truncate_played(int(frame.get('ms') or 0)))
        elif kind == 'webrtc_offer' and hasattr(prov, 'start_webrtc'):
            # The answer takes one to three seconds; the reader does not wait for it.
            call.track(answer_webrtc(str(frame.get('sdp') or '')))
        elif kind == 'stop':
            return False
        return True

    garbled = object()

    async def relay_browser():
        """Read the page until it hangs up or sends "stop". Bytes are audio for the provider."""
        going = True
        while going:
            incoming = await ws.receive()
            if incoming.get('type') == 'websocket.disconnect':
                break
            if incoming.get('bytes'):
                await prov.send_audio(incoming['bytes'])
                continue
            if incoming.get('text'):
                frame = attempt(lambda: json.loads(incoming['text']), garbled)
                going = frame is garbled or await browser_frame(frame)

    async def answer_webrtc(sdp: str):
        try:
            frame = {'type': 'webrtc_answer', 'sdp': await prov.start_webrtc(sdp)}
        except Exception as exc:  # noqa: BLE001 - becomes an error frame
            if getattr(prov, 'quota', None) is not None:
                frame = _voice_quota_frame(prov)
            else:
                frame = {'type': 'error', 'message': _live_error_text(exc)}
                if type(exc).__name__ == 'LiveClosed':
                    frame['code'] = 'use_basic'  # the page asks for the next path and goes on
        await send(frame)

    def defers(name: str) -> bool:
        """Gemini 3.1 Live cannot talk while a tool runs: ask_naota gets an answer at once and
        the real result later."""
        return name == 'ask_naota' and bool(attempt(lambda: prov.defers_tool_results(), False))

    async def answer_progress(call_id: str, name: str, status: str):
        # A deferring provider waits for an answer to THIS tool call, so it must get one.
        if defers(name) or not await prov.say_status(status):
            # Nowhere else to say it: the progress line is the tool result.
            return await prov.send_tool_ack(call_id, name, status)
        # Spoken on the side channel. Not counted as a readback (the heartbeat line is): the
        # model's own "one moment" comes first and would be swallowed instead.
        call.last_status_at = now()

    def note(text: str, request: str):
        print(f'[voice live] {text}: {request[:80]!r}', file=sys.stderr)

    async def on_tool_call(event: dict):
        """Run in the background, so the model keeps listening and talking for the 5 to 30
        seconds the brain needs; awaiting it in the event reader would freeze the call."""
        name = str(event.get('name') or '')
        call_id = str(event.get('id') or '')
        request = str((event.get('args') or {}).get('request') or '')
        if name != 'ask_naota':
            return await run_job(name, call_id, request, [])
        recent_file = call.attachments_busy or now() < call.attachments_until
        if recent_file and voice_live.is_about_attachment(request, call.attachment_names):
            dropped = '[voice live] dropped ask_naota about the file just sent in chat'
            print(f'{dropped}: {request[:80]!r}', file=sys.stderr)
            return await ack_quietly(call_id, name, voice_live.ATTACHMENT_ACK)
        running = call.running_requests()
        if running and voice_live.is_progress_question(request):
            # "Done yet?" is answered now from the job list; the brain could only answer it
            # after the long job, minutes later.
            line = voice_live.status_line(list(call.jobs.values()), now())
            note('progress question, answered from state', request)
            return await quiet(lambda: answer_progress(call_id, name, line))
        again = any(voice_live.is_same_request(before, request) for before in running)
        if running and (again or voice_live.is_followup_ack(request)):
            # Small talk while waiting, or the running request sent once more: its answer is on
            # its way.
            note('dropped a filler (ack or repeat)', request)
            return await ack_quietly(call_id, name, voice_live.FOLLOWUP_ACK)
        await run_job(name, call_id, request, running)

    def status_due(clock) -> bool:
        first = min(job['started'] for job in call.jobs.values())
        if clock - first < voice_live.STATUS_FIRST_S:
            return False
        if call.last_status_at and clock - call.last_status_at < voice_live.STATUS_EVERY_S:
            return False
        return prov.is_quiet()

    async def heartbeat():
        """Speak up during long jobs: someone not looking at the screen cannot tell silence from
        a crash. Only when nobody talks and the last status line is old enough; never a bubble,
        never stored. Stops when no job is left (`ensure_heartbeat` starts it again)."""
        while call.jobs:
            await asyncio.sleep(voice_live.STATUS_TICK_S)
            if not call.jobs:
                break
            clock = now()
            if not status_due(clock):
                continue
            spoke = await quiet(
                lambda: prov.say_status(voice_live.status_line(list(call.jobs.values()), clock)))
            if not spoke:
                break  # this provider cannot speak outside a turn
            call.readbacks_due += 1
            call.last_status_at = clock

    def ensure_heartbeat():
        # After the call a kept handoff has no listener for progress lines.
        if call.open and (call.heartbeat is None or call.heartbeat.done()):
            call.heartbeat = call.track(heartbeat())

    def expire(task):
        """VOICE_BG_TIMEOUT after the call: stop a handoff the brain is still working on."""
        if task not in call.brain_work or task.done():
            return
        call.expired.add(task)
        task.cancel()

    async def ask_brain(request: str, sent: str, key: str, progress, said: str):
        """One brain run for a handoff, as (answer, failed). When it is stopped after the call
        (time limit, or the owner stopping background work) the chat still hears about it."""
        try:
            reply = await _voice_ask_naota(sent, conv_sid, brain, key=key, progress=progress,
                                           call_lang=_live_call_lang(said, lang))
        except asyncio.CancelledError:
            if not call.open:
                ended = 'timeout' if asyncio.current_task() in call.expired else 'cancelled'
                await _voice_after_call(conv_sid, brain, request, '', status=ended)
            raise
        except Exception as exc:  # noqa: BLE001 - spoken back as the answer
            return f'Bộ não chính lỗi: {type(exc).__name__}: {exc}', True
        return reply, False

    async def brain_job(request: str, sent: str, said: str, number: int, job: dict, running: list):
        """Run job `number` on the brain, and take it off the job lists whatever happens.

        Next to another running job it gets an engine circuit of its own; on the shared one it
        would queue behind the other inside the engine."""

        async def note_step(step):
            job['step'] = str(step or '')

        circuit = f'voice:{conv_sid}:p{number}' if running else ''
        try:
            return await ask_brain(request, sent, circuit, note_step, said)
        except Exception as exc:  # noqa: BLE001
            return f'Bộ não chính lỗi: {type(exc).__name__}: {exc}', True
        finally:
            call.jobs.pop(number, None)
            call.brain_work.discard(asyncio.current_task())

    def start_job(request: str):
        """Put a brain job on the list that progress questions and the heartbeat read."""
        number, job = call.new_job(request, now())
        call.jobs[number] = job
        ensure_heartbeat()
        return number, job

    async def to_chat_later(request: str, result: str, failed: bool):
        """The call is over by now: the answer goes to the chat like any background result."""
        await _voice_after_call(conv_sid, brain, request, result,
                                status='failed' if failed else 'done')

    async def run_job(name: str, call_id: str, request: str, running: list):
        handoff = name == 'ask_naota'
        if handoff:
            call.brain_work.add(asyncio.current_task())  # accepted: a hang-up no longer drops it
        await send({'type': 'tool', 'name': name, 'status': 'running'})
        deferred = defers(name)
        # If the call closed while that frame went out, the provider is gone: leave it alone.
        if call.open:
            if deferred:
                # Answer the tool call right away so the model keeps talking; the result follows.
                await quiet(lambda: prov.send_tool_result(call_id, name, voice_live.DEFERRED_ACK))
            else:
                await quiet(lambda: prov.send_tool_running(call_id, name))
        number, job = start_job(request) if handoff else call.new_job(request, now())
        prompt = voice_live.parallel_request(running, request) if running else request
        if call.page_context:
            prompt = call.page_context + '\n\n' + prompt
        if handoff:
            result, failed = await brain_job(request, prompt, call.last_said, number, job, running)
        else:
            result, failed = f'Tool {name} không có.', False
        nothing_new = bool(running) and voice_live.is_noop_result(result)
        if not call.open:
            if handoff and not nothing_new:
                await to_chat_later(request, result, failed)
            return
        if nothing_new:
            # Nothing new turned up in the filler: no bubble and nothing read out.
            note('filler with no new work', str(running[0])[:60])
            if not deferred:  # a deferred call has had its one answer already
                await ack_quietly(call_id, name, voice_live.FOLLOWUP_ACK)
            return await send({'type': 'tool', 'name': name, 'status': 'done'})
        has_text = bool(str(result or '').strip())
        # Only a summary of the bubble is read out by the model.
        if handoff and has_text:
            await show_result(name, result)
            if not deferred:
                call.readbacks_due += 1  # set first: the model may start reading at once

        async def deliver():
            if not deferred:
                return await prov.send_tool_result(call_id, name, result)
            await after_pause()
            if has_text:
                call.readbacks_due += 1
            await prov.send_late_result(result)

        await hand_back(deliver)
        call.last_status_at = now()  # a result was just read, no progress line right after it
        await send({'type': 'tool', 'name': name, 'status': 'done'})

    async def client_ask(full: str, said: str):
        """One brain turn for a file pasted in the chat mid-call; the model reads the answer out.

        Tracked like an ask_naota job (status frames, progress, the result bubble), but no tool
        call asked for it, so the answer goes to the model through `read_result`. The page opens
        no chat turn of its own for it."""
        call.brain_work.add(asyncio.current_task())  # like a handoff, it outlives a hang-up
        await send({'type': 'tool', 'name': 'ask_naota', 'status': 'running'})
        running = call.running_requests()
        number, job = start_job(said or 'file đính kèm')
        title = said or localefmt.chu('File đính kèm', 'Attached file')
        result, failed = await brain_job(title, full, said or call.last_said, number, job, running)
        try:
            if not call.open:
                return await to_chat_later(title, result, failed)
            if str(result or '').strip():
                await show_result('ask_naota', result)
                await after_pause()
                call.readbacks_due += 1  # the model's reading is not another bubble
                await hand_back(lambda: prov.read_result(str(result)))
            call.last_status_at = now()
        finally:
            call.attachments_busy = max(0, call.attachments_busy - 1)
            call.attachments_until = now() + voice_live.ATTACHMENT_GUARD_S
            await send({'type': 'tool', 'name': 'ask_naota', 'status': 'done'})

    async def flush_reply():
        spoken = call.take_reply()
        if spoken:
            await store_in_thread('assistant', spoken)

    async def on_transcript(event: dict) -> None:
        if event.get('role') == 'assistant':
            if not (call.reading_back or call.readbacks_due):
                call.reply_text += str(event.get('text') or '')
                return await send(event)
            # The first utterance after a result is the reading of what is already on screen.
            if not call.reading_back:
                call.reading_back = True
                call.readbacks_due -= 1
            return
        if event.get('final') and event.get('text'):
            words = str(event['text'])
            call.readbacks_due = 0  # the person spoke again, so what follows is a new answer
            call.last_said = words
            await quiet(
                lambda: asyncio.to_thread(chat_store.append_message, conv_sid, "user", words))
        await send(event)

    async def provider_event(event: dict) -> bool:
        """Act on one provider event. False when the page is gone and the call has to end."""
        kind = event.get('type')
        if kind == 'audio':
            sent = await quiet(lambda: ws.send_bytes(event['data']), False)
            return sent is not False
        if kind == 'tool_call':
            if event.get('said'):
                call.last_said = str(event['said'])
            call.track(on_tool_call(event))
        elif kind == 'transcript':
            await on_transcript(event)
        elif kind in ("turn_done", "interrupted"):
            call.reading_back = False
            if kind == 'interrupted':
                call.readbacks_due = 0
            # Half an answer cut off was still spoken: store it, or it leaks into the next turn.
            await flush_reply()
            await send(event)
        elif kind == 'error' and event.get('code') == 'quota':
            await send(_voice_quota_frame(prov))
        elif kind in ('error', 'ready'):
            await send(event)
        return True

    async def reconnect_provider() -> bool:
        try:
            await prov.reconnect()
        except Exception as exc:  # noqa: BLE001 - told to the page, then the call ends
            await send({'type': 'error', 'message': localefmt.chu(
                f'Nối lại nhà cung cấp thất bại: {type(exc).__name__}: {exc}',
                f'Reconnecting to the provider failed: {type(exc).__name__}: {exc}')})
            return False
        await send({'type': 'reconnected'})
        return True

    async def relay_provider():
        """Forward provider events, and reconnect whenever the provider asks for it."""
        while True:
            async for event in prov.events():
                if event.get("type") == "goaway":
                    break  # the provider is closing soon: reconnect now rather than after
                if not await provider_event(event):
                    return
            if not (prov.wants_reconnect and await reconnect_provider()):
                return

    async def hang_up(reader, listener):
        call.open = False
        for side in (reader, listener):
            side.cancel()
        await asyncio.gather(reader, listener, return_exceptions=True)
        # GPT-Live can hold turn_done until the next utterance while focus sleep closes first, so
        # its last answer is stored once the provider reader has stopped.
        last_words = call.take_reply()
        if last_words:
            store_quietly('assistant', last_words)
        for task in list(call.tasks):
            if task in call.brain_work and not task.done():
                # A hang-up (or silence, or a dropped line) keeps work the owner asked for: the
                # handoff joins the chat's voice background work (a strong reference, cancelled
                # by "stop background work"), keeps running under its time limit, and posts its
                # answer here.
                _keep_voice_job(conv_sid, task)
                timer = asyncio.get_running_loop().call_later(VOICE_BG_TIMEOUT, expire, task)
                task.add_done_callback(lambda _done, handle=timer: handle.cancel())
            else:
                task.cancel()
        await prov.close()
        await close_socket()

    reader = asyncio.create_task(relay_browser())
    listener = asyncio.create_task(relay_provider())
    try:
        done, pending = await asyncio.wait({reader, listener}, return_when=asyncio.FIRST_COMPLETED)
        if listener in done and not listener.cancelled() and listener.exception():
            failure = listener.exception()
            await send({'type': 'error', 'message': f'{type(failure).__name__}: {failure}'})
        for task in done:
            if task is not listener and not task.cancelled():
                task.exception()  # fetched so asyncio does not report it as never retrieved
        for task in pending:
            task.cancel()
    finally:
        await hang_up(reader, listener)


@app.get("/tts/voices")
async def tts_voices(lang: str = Query("")):
    """Edge voices for one language; without `lang`, the configured reply language.

    Any nameable language works (`lang=ja` lists Japanese voices). The locale prefix comes from the
    language registry ("ja-JP"), or for a fully supported language from its default voice."""
    import edge_tts  # loaded on first use so the server starts light

    code = lang_registry.reply_code(lang) or localefmt.ngon_ngu_tra_loi()
    locale = lang_registry.reply_info(code).edge or code
    voices = [
        {'name': item['ShortName'], 'gender': item['Gender'], 'display': item['FriendlyName']}
        for item in await edge_tts.list_voices() if item['Locale'].startswith(locale)
    ]
    return {'lang': code, 'voices': voices}


def register(server, deps: VoiceDeps) -> None:
    """Mount the voice routes at the spot of the old block in main.py, which keeps their order."""
    global VOICE_BG_TIMEOUT, WEB_CHAT_PREFIX
    _wiring.deps = deps
    VOICE_BG_TIMEOUT, WEB_CHAT_PREFIX = deps.voice_bg_timeout, deps.web_chat_prefix
    server.include_router(app)


# Copied from main.py by register(); the call code reads them as plain names.
VOICE_BG_TIMEOUT = 0.0
WEB_CHAT_PREFIX = ''
