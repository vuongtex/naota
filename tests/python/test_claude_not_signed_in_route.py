"""Claude Code installed but not signed in never stands in front of a card that can
run.

    python tests/run.py claude_not_signed_in_route     (no network, no real CLI)

The case found that day: only OpenRouter was connected, on a machine where
`claude` came installed but was never signed in. The status bar said "No AI
model connected", the composer said "Using OpenRouter because Claude Code lost
its sign-in", and a channel reply could be Claude Code's own "Not logged in ·
Please run /login". The server counted Claude Code as connected (it has no key
to look at) and kept it MAIN, the app's default, while the Models page asked the
CLI and drew OpenRouter as MAIN.

Covered here:
  1. the CLI's own word (`claude_cli.last_signed_in`): none, fresh, stale,
     unknown;
  2. routing skips Claude Code when the CLI says it is not signed in; an API key
     or a long-lived token saved in Naota keeps it in;
  3. the status bar's light follows the card a turn runs on
     (`connect_health.chat_route`);
  4. the saved MAIN stands aside to the first card that can run, keeps that
     memory over MAIN's model saves, gives the top back once Claude Code signs
     in, and forgets it when the owner puts another card on top;
  5. the composer chip says "not signed in", never "lost its sign-in", for a
     Claude Code that never was;
  6. a channel turn that fell through to Claude Code never posts its "Not logged
     in" line as an answer.
"""

import _paths  # noqa: F401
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

_fails = []
CLAUDE = 'anthropic-cli'
NOT_LOGGED_IN = 'Not logged in · Please run /login'


def check(name, cond, extra='') -> None:
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{extra}]' if not cond and extra else ''))
    if not cond:
        _fails.append(name)


def _word(connected, age=0.0, unknown=False) -> None:
    """What `claude auth status` last said about account 1, as auth_status leaves
    it in its cache."""
    if connected is None and not unknown:
        claude_cli.auth_quen_cache()
        return
    val = {'connected': bool(connected)}
    if unknown:
        val = {'connected': False, 'unknown': True}
    claude_cli._AUTH_CACHE.update(ts=time.time() - age, val=val)


def _fresh_settings(keys=('openrouter',)):
    """A first start, then the owner pastes keys on the Models page (what POST
    /settings does for a key)."""
    cfg = cfgmod.read_settings()
    model_cfg = cfg.setdefault('model', {})
    for k in list(model_cfg):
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
            model_cfg.pop(k, None)
    model_cfg['main'] = {'provider': CLAUDE, 'model': ''}
    cfgmod.write_settings(cfg)
    cfg = cfgmod.read_settings()
    main._routing_migrate(cfg)
    model_cfg = cfg['model']
    for k in keys:
        field = {'openrouter': 'openrouter_key', 'groq': 'groq_api_key'}[k]
        model_cfg[field] = 'sk-test-' + k
        main._routing_key_saved(model_cfg, field)
    cfgmod.write_settings(cfg)
    main._SIGNED_OUT.clear()
    return cfgmod.read_settings()['model']


def _model():
    return cfgmod.read_settings().get('model') or {}


def _cli_word(patcher) -> None:
    _word(None)
    check('word: nobody asked the CLI yet -> unknown', claude_cli.last_signed_in() is None)
    _word(False)
    check('word: the CLI said not signed in -> False', claude_cli.last_signed_in() is False)
    _word(True)
    check('word: the CLI said signed in -> True', claude_cli.last_signed_in() is True)
    _word(False, age=claude_cli.SIGNIN_WORD_MAX_AGE + 5)
    check('word: an old answer is no answer', claude_cli.last_signed_in() is None)
    _word(None, unknown=True)
    check('word: a CLI that could not be asked is no answer', claude_cli.last_signed_in() is None)
    _word(None)


def _routing(patcher) -> None:
    patcher.setattr(main, 'find_claude_cli', lambda: '/opt/fake/claude')
    model_cfg = _fresh_settings()
    check(
        'setup: Claude Code is MAIN by default, OpenRouter after it',
        model_cfg.get('order') == [CLAUDE, 'openrouter'],
        str(model_cfg.get('order')),
    )
    _word(None)
    check(
        'route: with no word from the CLI Claude Code is tried, as before',
        main._chat_provider(model_cfg)[0] == CLAUDE,
    )
    _word(False)
    check(
        'route: the CLI says not signed in -> the turn starts on OpenRouter',
        main._chat_provider(model_cfg)[0] == 'openrouter',
        str(main._chat_provider(model_cfg)),
    )
    check(
        'route: an assistant pinned to Claude Code runs on the main route instead',
        main._chat_provider_for_session(
            model_cfg, {'pinned_provider': CLAUDE, 'pinned_model': 'opus'}
        )[0]
        == 'openrouter',
    )
    _word(True)
    check('route: signed in -> Claude Code again', main._chat_provider(model_cfg)[0] == CLAUDE)

    patcher.setattr(main, 'find_claude_cli', lambda: None)
    _word(None)
    check(
        'route: a machine without `claude` routes as before (the turn reports it)',
        main._chat_provider(model_cfg)[0] == CLAUDE,
        str(main._chat_provider(model_cfg)),
    )
    patcher.setattr(main, 'find_claude_cli', lambda: '/opt/fake/claude')

    # Claude Code on a credential saved in Naota does not hang on the CLI's login.
    _word(False)
    cfg = cfgmod.read_settings()
    cfg['model'].update(claude_auth='api_key', anthropic_api_key='sk-ant-api03-test')
    cfgmod.write_settings(cfg)
    check(
        'route: Claude Code on an API key is kept, whatever the login says',
        main._chat_provider(_model())[0] == CLAUDE,
    )
    cfg = cfgmod.read_settings()
    cfg['model'].update(
        claude_auth='token', claude_oauth_token='sk-ant-oat01-test', anthropic_api_key=''
    )
    cfgmod.write_settings(cfg)
    check(
        'route: Claude Code on a long-lived token is kept too',
        main._chat_provider(_model())[0] == CLAUDE,
    )
    cfg = cfgmod.read_settings()
    cfg['model'].update(claude_auth='subscription', claude_oauth_token='')
    cfgmod.write_settings(cfg)

    m_alone = _fresh_settings(keys=())
    _word(False)
    check('route: Claude Code alone stays where it is', main._chat_provider(m_alone)[0] == CLAUDE)
    _word(None)


def _status_bar(patcher) -> None:
    patcher.setattr(main, 'find_claude_cli', lambda: '/opt/fake/claude')
    patcher.setattr(connect_health, 'chat_route', lambda: main._chat_provider(_model())[0])
    _fresh_settings()
    _word(False)
    check(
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
    check(
        'bar: an old red light for Claude Code is not shown',
        'claude' not in connect_health.engines_snapshot(),
        str(connect_health.engines_snapshot()),
    )
    connect_health._engines.pop('claude', None)
    _word(True)
    check(
        'bar: Claude Code taking the turns again is watched again',
        'claude' in connect_health.engines_in_use(),
    )
    _word(None)


def _stand_aside(patcher) -> None:
    patcher.setattr(main, 'find_claude_cli', lambda: '/opt/fake/claude')
    asked = []

    def fake_auth_status(bo_qua_cache=False):
        asked.append(bo_qua_cache)
        _word(False)
        return {'connected': False}

    patcher.setattr(claude_cli, 'auth_status', fake_auth_status)
    login_file = {'ok': True}
    patcher.setattr(
        connect_health, 'probe_claude_credentials', lambda path=None: (login_file['ok'], '')
    )
    _fresh_settings()
    _word(None)
    check(
        'ask: a machine with a login file is not asked every round',
        not main._routing_main_fix(ask_claude=True) and not asked,
        str(asked),
    )
    login_file['ok'] = False
    check(
        'aside: the health round asks the CLI when the login file is missing',
        main._routing_main_fix(ask_claude=True) and asked == [True],
        str(asked),
    )
    model_cfg = _model()
    check(
        'aside: OpenRouter is MAIN, as the Models page shows',
        model_routing.main_provider(model_cfg) == 'openrouter'
        and model_cfg.get('order') == ['openrouter', CLAUDE],
        str(model_cfg.get('order')),
    )
    check(
        'aside: the settings remember Claude Code stood aside',
        model_cfg.get('main_stood_aside') == CLAUDE,
    )
    asked.clear()
    check(
        'aside: a fresh word is not asked again',
        not main._routing_main_fix(ask_claude=True) and not asked,
        str(asked),
    )

    outcome = asyncio.run(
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
    check(
        'aside: a MAIN model save keeps the memory',
        _model().get('main_stood_aside') == CLAUDE,
        str(outcome),
    )
    outcome = asyncio.run(
        main.settings_set(
            section='model',
            data=json.dumps({'main': {'provider': 'openrouter', 'model': 'openai/gpt-5.6'}}),
        )
    )
    check(
        'aside: picking another model of MAIN keeps it too',
        _model().get('main_stood_aside') == CLAUDE,
        str(outcome),
    )
    _word(None)
    asked.clear()
    asyncio.run(main.settings_set(section='model', data=json.dumps({'reasoning': 'high'})))
    check('save: a model settings save never waits on the CLI', not asked, str(asked))

    _word(False, age=claude_cli.SIGNIN_WORD_MAX_AGE + 5)
    pinned = {'pinned_provider': CLAUDE, 'pinned_model': 'opus'}
    check(
        'aside: an old word keeps a stood-aside Claude Code out of pinned turns',
        main._chat_provider_for_session(_model(), pinned)[0] == 'openrouter',
        str(main._chat_provider_for_session(_model(), pinned)),
    )
    note = main._agent_spec_available({'provider': CLAUDE, 'model': 'opus'})
    check(
        'team note: an assistant on Claude Code falls back, and the note says not signed in',
        note[0] is False and 'chưa đăng nhập' in note[1] and 'mất đăng nhập' not in note[1],
        str(note),
    )

    _word(False)
    main._plan_main_signed_in(CLAUDE)
    model_cfg = _model()
    check(
        'return: signed in -> Claude Code is MAIN again',
        model_routing.main_provider(model_cfg) == CLAUDE
        and model_cfg.get('order') == [CLAUDE, 'openrouter']
        and not model_cfg.get('main_stood_aside'),
        str(model_cfg.get('order')),
    )
    check(
        'return: OpenRouter keeps its model',
        model_routing.profile(model_cfg, 'openrouter').get('model') == 'openai/gpt-5.6',
        str(model_routing.profile(model_cfg, 'openrouter')),
    )

    _word(False)
    main._routing_main_fix()
    check(
        'aside: it stands aside again on the next word',
        model_routing.main_provider(_model()) == 'openrouter',
    )
    _word(None)
    asked.clear()
    login_file['ok'] = False
    main._routing_main_fix(ask_claude=True)
    check('ask: stood aside with still no login file -> not asked', not asked, str(asked))

    def signed_in_now(bo_qua_cache=False):
        asked.append(bo_qua_cache)
        _word(True)
        return {'connected': True}

    patcher.setattr(claude_cli, 'auth_status', signed_in_now)
    login_file['ok'] = True
    main._routing_main_fix(ask_claude=True)
    check(
        'return: a login file appeared -> the CLI is asked and Claude Code is MAIN again',
        asked == [True] and model_routing.main_provider(_model()) == CLAUDE,
        str(asked),
    )
    patcher.setattr(claude_cli, 'auth_status', fake_auth_status)

    _fresh_settings(keys=('openrouter', 'groq'))
    _word(False)
    main._routing_main_fix()
    check(
        'aside: with two cards the first one that can run is MAIN',
        model_routing.main_provider(_model()) == 'openrouter',
        str(_model().get('order')),
    )
    asyncio.run(
        main.settings_set(section='model', data=json.dumps({'order': ['groq', 'openrouter']}))
    )
    check(
        'owner: a new top card chosen by hand clears the memory',
        not _model().get('main_stood_aside'),
        str(_model().get('main_stood_aside')),
    )
    _word(True)
    main._routing_main_fix()
    check(
        "owner: Claude Code signing in later leaves the owner's MAIN alone",
        model_routing.main_provider(_model()) == 'groq',
        str(_model().get('order')),
    )

    _fresh_settings()
    cfg = cfgmod.read_settings()
    cfg['model']['order'] = [CLAUDE, 'groq', 'openrouter']
    cfgmod.write_settings(cfg)
    _word(False)
    main._routing_main_fix()
    check(
        'aside: the first card that can run goes on top',
        _model().get('order') == ['openrouter', CLAUDE, 'groq'],
        str(_model().get('order')),
    )
    _word(True)
    main._routing_main_fix()
    check(
        "return: the fallback order is the owner's again",
        _model().get('order') == [CLAUDE, 'groq', 'openrouter'],
        str(_model().get('order')),
    )

    _fresh_settings(keys=('openrouter', 'groq'))
    _word(False)
    main._routing_main_fix()
    asyncio.run(
        main.settings_set(section='model', data=json.dumps({'order': ['openrouter', 'groq']}))
    )
    model_cfg = _model()
    check(
        'page: a save without Claude Code keeps it in the order and remembers it',
        CLAUDE in (model_cfg.get('order') or []) and model_cfg.get('main_stood_aside') == CLAUDE,
        str(model_cfg.get('order')),
    )
    _word(True)
    main._routing_main_fix()
    check(
        'page: Claude Code still takes the top back once signed in',
        model_routing.main_provider(_model()) == CLAUDE,
        str(_model().get('order')),
    )

    _fresh_settings(keys=())
    _word(False)
    check(
        'aside: Claude Code alone is never moved',
        not main._routing_main_fix() and model_routing.main_provider(_model()) == CLAUDE,
    )
    _word(None)


def _chip(patcher) -> None:
    patcher.setattr(main, 'find_claude_cli', lambda: '/opt/fake/claude')
    model_cfg = _fresh_settings()
    _word(False)
    view = main._route_view(model_cfg, {'pinned_provider': CLAUDE, 'pinned_model': 'opus'})
    content = view.get('content', '')
    check(
        'chip: the turn runs on OpenRouter',
        view.get('provider') == 'openrouter' and view.get('fallback') is True,
        str(view),
    )
    check(
        'chip: it says Claude Code is not signed in',
        'chưa đăng nhập' in content or 'is not signed in' in content,
        content,
    )
    check(
        'chip: it never says Claude Code lost a sign-in it never had',
        'mất đăng nhập' not in content and 'lost its sign-in' not in content,
        content,
    )
    main._note_signin_lost(CLAUDE)
    view = main._route_view(model_cfg, {'pinned_provider': CLAUDE, 'pinned_model': 'opus'})
    check(
        'chip: a sign-in lost during a turn is still called lost',
        'mất đăng nhập' in view.get('content', '') or 'lost its sign-in' in view.get('content', ''),
        view.get('content'),
    )
    main._SIGNED_OUT.clear()
    _word(None)


def _channels(patcher) -> None:
    patcher.setattr(main, 'find_claude_cli', lambda: '/opt/fake/claude')
    _fresh_settings(keys=('groq',))
    patcher.setattr(main.inbox, 'add', lambda text, **kw: {})
    check(
        "channel: an API card with no key is Claude Code's turn",
        main._tg_signin_card('ollama-local', 'api', '') == CLAUDE
        and main._tg_signin_card('groq', 'api', 'gsk') == 'groq',
    )
    calls = []

    async def fake_engine(text, meta, progress, *, prov, kind, api_key, **_kw):
        calls.append(prov)
        if kind == 'api' and not api_key:
            return {'text': NOT_LOGGED_IN, 'files': []}  # the Claude Code branch, signed out
        return {'text': 'Doanh thu hôm nay 12 triệu.', 'files': []}

    async def quiet(*_a, **_k):
        return ''

    patcher.setattr(main, '_tg_answer_engine', fake_engine)
    patcher.setattr(
        main, '_chat_provider_kenh', lambda _m, _c, _k='': ('ollama-local', 'api', '', 'qwen3')
    )
    patcher.setattr(main, '_canh_bao_hua_suong', quiet)
    patcher.setattr(main, '_record_quality_shadow', lambda *a, **k: None)
    out = asyncio.run(
        main._tg_answer(
            'Doanh thu hôm nay?',
            {'chat_id': 'owner-z'},
            None,
            channel='zalo_personal',
            ghi_kho=False,
        )
    )
    text = out.get('text') if isinstance(out, dict) else str(out)
    check(
        "channel: Claude Code's 'Not logged in' is never posted as the answer",
        NOT_LOGGED_IN not in text,
        text,
    )
    check(
        'channel: the turn is answered by the next card',
        calls[:1] == ['ollama-local'] and 'groq' in calls and isinstance(out, dict),
        str(calls),
    )
    main._SIGNED_OUT.clear()


def main_test(patcher, tmp) -> None:
    _cli_word(patcher)
    _routing(patcher)
    _status_bar(patcher)
    _stand_aside(patcher)
    _chip(patcher)
    _channels(patcher)


def test_claude_not_signed_in_route(monkeypatch, tmp_path) -> None:
    main_test(monkeypatch, tmp_path)
    assert not _fails, _fails


if __name__ == '__main__':

    class _Patch:
        def __init__(self) -> None:
            self._undo = []

        def setattr(self, obj, name, value) -> None:
            self._undo.append((obj, name, getattr(obj, name)))
            setattr(obj, name, value)

        def undo(self) -> None:
            for obj, name, old in reversed(self._undo):
                setattr(obj, name, old)

    patcher = _Patch()
    tmp = Path(tempfile.mkdtemp(prefix='naota-claude-not-signed-in-run-'))
    try:
        main_test(patcher, tmp)
    finally:
        patcher.undo()
    print(('\nFAILED: ' + ', '.join(_fails)) if _fails else '\nAll passed')
    sys.exit(1 if _fails else 0)
