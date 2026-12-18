"""Claude Code installed but not signed in never stands in front of a card that
can run.

    python tests/run.py claude_not_signed_in_route     (no network, no real CLI)

The case found that day: only OpenRouter was connected, on a machine where
`claude` came installed but was never signed in. The status bar said "No AI
model connected", the composer said "Using OpenRouter because Claude Code lost
its sign-in", and a channel reply could be Claude Code's own "Not logged in ·
Please run /login". The server counted Claude Code as connected (it has no key
to look at) and kept it MAIN, the app's default, while the Models page asked the
CLI and drew OpenRouter as MAIN.

Covered here:
  1. the CLI's own word (`claude_cli.last_signed_in`): none, fresh, stale, unknown;
  2. routing skips Claude Code when the CLI says it is not signed in; an API key or a long-lived token saved in
     Naota keeps it in;
  3. the status bar's light follows the card a turn runs on (`connect_health.chat_route`);
  4. the saved MAIN stands aside to the first card that can run, keeps that memory over MAIN's model saves, gives
     the top back once Claude Code signs in, and forgets it when the owner puts another card on top;
  5. the composer chip says "not signed in", never "lost its sign-in", for a Claude Code that never was;
  6. a channel turn that fell through to Claude Code never posts its "Not logged in" line as an answer."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-claude-not-signed-in-'))

import claude_cli  # noqa: E402
import config as cfgmod  # noqa: E402
import connect_health  # noqa: E402
import main  # noqa: E402
import model_routing  # noqa: E402

_breaks = []
CLAUDE_val = 'anthropic-cli'
NOT_LOGGED_IN = 'Not logged in · Please run /login'


def verify(name, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + name
        + (f'  [{additional}]' if not predicate and additional else '')
    )
    if not predicate:
        _breaks.append(name)


def _term(connected_val, elapsed_age=0.0, unrecognized=False) -> None:
    """What `claude auth status` last said about account 1, as auth_status
    leaves it in its cache."""
    if connected_val is None and not unrecognized:
        claude_cli.auth_quen_cache()
        return
    val = {'connected': bool(connected_val)}
    if unrecognized:
        val = {'connected': False, 'unknown': True}
    claude_cli._AUTH_CACHE.update(ts=time.time() - elapsed_age, val=val)


def _brand_new_options(fields=('openrouter',)):
    """A first start, then the owner pastes keys on the Models page (what POST
    /settings does for a key)."""
    conf = cfgmod.read_settings()
    mat = conf.setdefault('model', {})
    for k in list(mat):
        if k in (
            'order',
            'main',
            'profiles',
            'main_stood_aside',
            'main_stood_aside_order',
            'routing_version',
            'claude_auth',
            'anthropic_api_key',
            'claude_oauth_token',
            'openrouter_key',
            'groq_api_key',
        ):
            mat.pop(k, None)
    mat['main'] = {'provider': CLAUDE_val, 'model': ''}
    cfgmod.write_settings(conf)
    conf = cfgmod.read_settings()
    main._routing_migrate(conf)
    mat = conf['model']
    for k in fields:
        field_val = {'openrouter': 'openrouter_key', 'groq': 'groq_api_key'}[k]
        mat[field_val] = 'sk-test-' + k
        main._routing_key_saved(mat, field_val)
    cfgmod.write_settings(conf)
    main._SIGNED_OUT.clear()
    return cfgmod.read_settings()['model']


def _llm():
    return cfgmod.read_settings().get('model') or {}


def _cli_term(mapping) -> None:
    _term(None)
    verify('word: nobody asked the CLI yet -> unknown', claude_cli.last_signed_in() is None)
    _term(False)
    verify('word: the CLI said not signed in -> False', claude_cli.last_signed_in() is False)
    _term(True)
    verify('word: the CLI said signed in -> True', claude_cli.last_signed_in() is True)
    _term(False, elapsed_age=claude_cli.SIGNIN_WORD_MAX_AGE + 5)
    verify('word: an old answer is no answer', claude_cli.last_signed_in() is None)
    _term(None, unrecognized=True)
    verify('word: a CLI that could not be asked is no answer', claude_cli.last_signed_in() is None)
    _term(None)


def _routing_fn(mapping) -> None:
    mapping.setattr(main, 'find_claude_cli', lambda: '/opt/fake/claude')
    mat = _brand_new_options()
    verify(
        'setup: Claude Code is MAIN by default, OpenRouter after it',
        mat.get('order') == [CLAUDE_val, 'openrouter'],
        str(mat.get('order')),
    )
    _term(None)
    verify(
        'route: with no word from the CLI Claude Code is tried, as before',
        main._chat_provider(mat)[0] == CLAUDE_val,
    )
    _term(False)
    verify(
        'route: the CLI says not signed in -> the turn starts on OpenRouter',
        main._chat_provider(mat)[0] == 'openrouter',
        str(main._chat_provider(mat)),
    )
    verify(
        'route: an assistant pinned to Claude Code runs on the main route instead',
        main._chat_provider_for_session(
            mat, {'pinned_provider': CLAUDE_val, 'pinned_model': 'opus'}
        )[0]
        == 'openrouter',
    )
    _term(True)
    verify('route: signed in -> Claude Code again', main._chat_provider(mat)[0] == CLAUDE_val)

    mapping.setattr(main, 'find_claude_cli', lambda: None)
    _term(None)
    verify(
        'route: a machine without `claude` routes as before (the turn reports it)',
        main._chat_provider(mat)[0] == CLAUDE_val,
        str(main._chat_provider(mat)),
    )
    mapping.setattr(main, 'find_claude_cli', lambda: '/opt/fake/claude')

    # Claude Code on a credential saved in Naota does not hang on the CLI's login.
    _term(False)
    conf = cfgmod.read_settings()
    conf['model'].update(claude_auth='api_key', anthropic_api_key='sk-ant-api03-test')
    cfgmod.write_settings(conf)
    verify(
        'route: Claude Code on an API key is kept, whatever the login says',
        main._chat_provider(_llm())[0] == CLAUDE_val,
    )
    conf = cfgmod.read_settings()
    conf['model'].update(
        claude_auth='token', claude_oauth_token='sk-ant-oat01-test', anthropic_api_key=''
    )
    cfgmod.write_settings(conf)
    verify(
        'route: Claude Code on a long-lived token is kept too',
        main._chat_provider(_llm())[0] == CLAUDE_val,
    )
    conf = cfgmod.read_settings()
    conf['model'].update(claude_auth='subscription', claude_oauth_token='')
    cfgmod.write_settings(conf)

    m_solo = _brand_new_options(fields=())
    _term(False)
    verify(
        'route: Claude Code alone stays where it is', main._chat_provider(m_solo)[0] == CLAUDE_val
    )
    _term(None)


def _state_info_strip(mapping) -> None:
    mapping.setattr(main, 'find_claude_cli', lambda: '/opt/fake/claude')
    mapping.setattr(connect_health, 'chat_route', lambda: main._chat_provider(_llm())[0])
    _brand_new_options()
    _term(False)
    verify(
        'bar: no Claude light while every turn runs on OpenRouter',
        'claude' not in connect_health.engines_in_use(),
        str(connect_health.engines_in_use()),
    )
    connect_health._engines['claude'] = {
        'ok': False,
        'message': 'Chưa đăng nhập Claude Code.',
        'source': 'probe',
        'ts': time.time(),
        'notified': False,
    }
    verify(
        'bar: an old red light for Claude Code is not shown',
        'claude' not in connect_health.engines_snapshot(),
        str(connect_health.engines_snapshot()),
    )
    connect_health._engines.pop('claude', None)
    _term(True)
    verify(
        'bar: Claude Code taking the turns again is watched again',
        'claude' in connect_health.engines_in_use(),
    )
    _term(None)


def _stand_aside_fn(mapping) -> None:
    mapping.setattr(main, 'find_claude_cli', lambda: '/opt/fake/claude')
    asked_val = []

    def stub_auth_state_info(bo_qua_cache=False):
        asked_val.append(bo_qua_cache)
        _term(False)
        return {'connected': False}

    mapping.setattr(claude_cli, 'auth_status', stub_auth_state_info)
    signin_document = {'ok': True}
    mapping.setattr(
        connect_health, 'probe_claude_credentials', lambda path=None: (signin_document['ok'], '')
    )
    _brand_new_options()
    _term(None)
    verify(
        'ask: a machine with a login file is not asked every round',
        not main._routing_main_fix(ask_claude=True) and not asked_val,
        str(asked_val),
    )
    signin_document['ok'] = False
    verify(
        'aside: the health round asks the CLI when the login file is missing',
        main._routing_main_fix(ask_claude=True) and asked_val == [True],
        str(asked_val),
    )
    mat = _llm()
    verify(
        'aside: OpenRouter is MAIN, as the Models page shows',
        model_routing.main_provider(mat) == 'openrouter'
        and mat.get('order') == ['openrouter', CLAUDE_val],
        str(mat.get('order')),
    )
    verify(
        'aside: the settings remember Claude Code stood aside',
        mat.get('main_stood_aside') == CLAUDE_val,
    )
    asked_val.clear()
    verify(
        'aside: a fresh word is not asked again',
        not main._routing_main_fix(ask_claude=True) and not asked_val,
        str(asked_val),
    )

    ret = asyncio.run(
        main.settings_set(
            section='model',
            data=json.dumps(
                {
                    'profile': {
                        'provider': 'openrouter',
                        'model': 'openai/gpt-5.5',
                        'reasoning': 'high',
                    }
                }
            ),
        )
    )
    verify(
        'aside: a MAIN model save keeps the memory',
        _llm().get('main_stood_aside') == CLAUDE_val,
        str(ret),
    )
    ret = asyncio.run(
        main.settings_set(
            section='model',
            data=json.dumps({'main': {'provider': 'openrouter', 'model': 'openai/gpt-5.6'}}),
        )
    )
    verify(
        'aside: picking another model of MAIN keeps it too',
        _llm().get('main_stood_aside') == CLAUDE_val,
        str(ret),
    )
    _term(None)
    asked_val.clear()
    asyncio.run(main.settings_set(section='model', data=json.dumps({'reasoning': 'high'})))
    verify('save: a model settings save never waits on the CLI', not asked_val, str(asked_val))

    _term(False, elapsed_age=claude_cli.SIGNIN_WORD_MAX_AGE + 5)
    pinned = {'pinned_provider': CLAUDE_val, 'pinned_model': 'opus'}
    verify(
        'aside: an old word keeps a stood-aside Claude Code out of pinned turns',
        main._chat_provider_for_session(_llm(), pinned)[0] == 'openrouter',
        str(main._chat_provider_for_session(_llm(), pinned)),
    )
    remark = main._agent_spec_available({'provider': CLAUDE_val, 'model': 'opus'})
    verify(
        'team note: an assistant on Claude Code falls back, and the note says not signed in',
        remark[0] is False and 'chưa đăng nhập' in remark[1] and 'mất đăng nhập' not in remark[1],
        str(remark),
    )

    _term(False)
    main._plan_main_signed_in(CLAUDE_val)
    mat = _llm()
    verify(
        'return: signed in -> Claude Code is MAIN again',
        model_routing.main_provider(mat) == CLAUDE_val
        and mat.get('order') == [CLAUDE_val, 'openrouter']
        and not mat.get('main_stood_aside'),
        str(mat.get('order')),
    )
    verify(
        'return: OpenRouter keeps its model',
        model_routing.profile(mat, 'openrouter').get('model') == 'openai/gpt-5.6',
        str(model_routing.profile(mat, 'openrouter')),
    )

    _term(False)
    main._routing_main_fix()
    verify(
        'aside: it stands aside again on the next word',
        model_routing.main_provider(_llm()) == 'openrouter',
    )
    _term(None)
    asked_val.clear()
    signin_document['ok'] = False
    main._routing_main_fix(ask_claude=True)
    verify('ask: stood aside with still no login file -> not asked', not asked_val, str(asked_val))

    def authed_in_current(bo_qua_cache=False):
        asked_val.append(bo_qua_cache)
        _term(True)
        return {'connected': True}

    mapping.setattr(claude_cli, 'auth_status', authed_in_current)
    signin_document['ok'] = True
    main._routing_main_fix(ask_claude=True)
    verify(
        'return: a login file appeared -> the CLI is asked and Claude Code is MAIN again',
        asked_val == [True] and model_routing.main_provider(_llm()) == CLAUDE_val,
        str(asked_val),
    )
    mapping.setattr(claude_cli, 'auth_status', stub_auth_state_info)

    _brand_new_options(fields=('openrouter', 'groq'))
    _term(False)
    main._routing_main_fix()
    verify(
        'aside: with two cards the first one that can run is MAIN',
        model_routing.main_provider(_llm()) == 'openrouter',
        str(_llm().get('order')),
    )
    asyncio.run(
        main.settings_set(section='model', data=json.dumps({'order': ['groq', 'openrouter']}))
    )
    verify(
        'owner: a new top card chosen by hand clears the memory',
        not _llm().get('main_stood_aside'),
        str(_llm().get('main_stood_aside')),
    )
    _term(True)
    main._routing_main_fix()
    verify(
        "owner: Claude Code signing in later leaves the owner's MAIN alone",
        model_routing.main_provider(_llm()) == 'groq',
        str(_llm().get('order')),
    )

    _brand_new_options()
    conf = cfgmod.read_settings()
    conf['model']['order'] = [CLAUDE_val, 'groq', 'openrouter']
    cfgmod.write_settings(conf)
    _term(False)
    main._routing_main_fix()
    verify(
        'aside: the first card that can run goes on top',
        _llm().get('order') == ['openrouter', CLAUDE_val, 'groq'],
        str(_llm().get('order')),
    )
    _term(True)
    main._routing_main_fix()
    verify(
        "return: the fallback order is the owner's again",
        _llm().get('order') == [CLAUDE_val, 'groq', 'openrouter'],
        str(_llm().get('order')),
    )

    _brand_new_options(fields=('openrouter', 'groq'))
    _term(False)
    main._routing_main_fix()
    asyncio.run(
        main.settings_set(section='model', data=json.dumps({'order': ['openrouter', 'groq']}))
    )
    mat = _llm()
    verify(
        'page: a save without Claude Code keeps it in the order and remembers it',
        CLAUDE_val in (mat.get('order') or []) and mat.get('main_stood_aside') == CLAUDE_val,
        str(mat.get('order')),
    )
    _term(True)
    main._routing_main_fix()
    verify(
        'page: Claude Code still takes the top back once signed in',
        model_routing.main_provider(_llm()) == CLAUDE_val,
        str(_llm().get('order')),
    )

    _brand_new_options(fields=())
    _term(False)
    verify(
        'aside: Claude Code alone is never moved',
        not main._routing_main_fix() and model_routing.main_provider(_llm()) == CLAUDE_val,
    )
    _term(None)


def _chip_fn(mapping) -> None:
    mapping.setattr(main, 'find_claude_cli', lambda: '/opt/fake/claude')
    mat = _brand_new_options()
    _term(False)
    view = main._route_view(mat, {'pinned_provider': CLAUDE_val, 'pinned_model': 'opus'})
    substance = view.get('content', '')
    verify(
        'chip: the turn runs on OpenRouter',
        view.get('provider') == 'openrouter' and view.get('fallback') is True,
        str(view),
    )
    verify(
        'chip: it says Claude Code is not signed in',
        'chưa đăng nhập' in substance or 'is not signed in' in substance,
        substance,
    )
    verify(
        'chip: it never says Claude Code lost a sign-in it never had',
        'mất đăng nhập' not in substance and 'lost its sign-in' not in substance,
        substance,
    )
    main._note_signin_lost(CLAUDE_val)
    view = main._route_view(mat, {'pinned_provider': CLAUDE_val, 'pinned_model': 'opus'})
    verify(
        'chip: a sign-in lost during a turn is still called lost',
        'mất đăng nhập' in view.get('content', '') or 'lost its sign-in' in view.get('content', ''),
        view.get('content'),
    )
    main._SIGNED_OUT.clear()
    _term(None)


def _channels_fn(mapping) -> None:
    mapping.setattr(main, 'find_claude_cli', lambda: '/opt/fake/claude')
    _brand_new_options(fields=('groq',))
    mapping.setattr(main.inbox, 'add', lambda text, **kw: {})
    verify(
        "channel: an API card with no key is Claude Code's turn",
        main._tg_signin_card('ollama-local', 'api', '') == CLAUDE_val
        and main._tg_signin_card('groq', 'api', 'gsk') == 'groq',
    )
    invocations = []

    async def stub_driver(text, meta, progress, *, prov, kind, api_key, **_kw):
        invocations.append(prov)
        if kind == 'api' and not api_key:
            return {'text': NOT_LOGGED_IN, 'files': []}  # the Claude Code branch, signed out
        return {'text': 'Doanh thu hôm nay 12 triệu.', 'files': []}

    async def quiet_fn(*_a, **_k):
        return ''

    mapping.setattr(main, '_tg_answer_engine', stub_driver)
    mapping.setattr(
        main, '_chat_provider_kenh', lambda _m, _c, _k='': ('ollama-local', 'api', '', 'qwen3')
    )
    mapping.setattr(main, '_canh_bao_hua_suong', quiet_fn)
    mapping.setattr(main, '_record_quality_shadow', lambda *a, **k: None)
    output = asyncio.run(
        main._tg_answer(
            'Doanh thu hôm nay?',
            {'chat_id': 'owner-z'},
            None,
            channel='zalo_personal',
            ghi_kho=False,
        )
    )
    text = output.get('text') if isinstance(output, dict) else str(output)
    verify(
        "channel: Claude Code's 'Not logged in' is never posted as the answer",
        NOT_LOGGED_IN not in text,
        text,
    )
    verify(
        'channel: the turn is answered by the next card',
        invocations[:1] == ['ollama-local'] and 'groq' in invocations and isinstance(output, dict),
        str(invocations),
    )
    main._SIGNED_OUT.clear()


def main_test_fn(mapping, scratch) -> None:
    _cli_term(mapping)
    _routing_fn(mapping)
    _state_info_strip(mapping)
    _stand_aside_fn(mapping)
    _chip_fn(mapping)
    _channels_fn(mapping)


def test_claude_not_authed_in_endpoint(monkeypatch, tmp_path) -> None:
    main_test_fn(monkeypatch, tmp_path)
    assert not _breaks, _breaks


if __name__ == '__main__':

    class _Patch:
        def __init__(self) -> None:
            self._undo = []

        def setattr(self, obj, name, value) -> None:
            self._undo.append((obj, name, getattr(obj, name)))
            setattr(obj, name, value)

        def undo(self) -> None:
            for obj, name, prior in reversed(self._undo):
                setattr(obj, name, prior)

    mapping = _Patch()
    scratch = Path(tempfile.mkdtemp(prefix='naota-claude-not-signed-in-run-'))
    try:
        main_test_fn(mapping, scratch)
    finally:
        mapping.undo()
    print(('\nFAILED: ' + ', '.join(_breaks)) if _breaks else '\nAll passed')
    raise SystemExit(1 if _breaks else 0)
