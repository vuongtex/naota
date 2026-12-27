"""An update that leaves an AI tool unable to start: Codex goes back to the old version, Claude Code says so.

    python tests/run.py ai_tool_update_falls_back      (offline)
"""
import _paths  # noqa: F401  - puts server/ on sys.path
import os
import sys
import tempfile
import types

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-toolback-'))

import claude_cli
import claude_update
import codex_update
import deploy_info
import pytest

if __name__ == '__main__':
    sys.exit(pytest.main([__file__, '-q', '-x']))


@pytest.fixture
def codex(monkeypatch):
    """A machine whose Codex version is whatever npm installed last; '' means it does not start."""
    world = types.SimpleNamespace(version='0.150.0', runs=[], npm={}, code=0)

    def run(command):
        spec = command[-1].rsplit('@', 1)[1]
        world.runs.append(spec)
        world.version = world.npm.get(spec, world.version)
        return world.code, ''

    monkeypatch.setattr(codex_update, '_run', run)
    monkeypatch.setattr(codex_update, '_npm_command', lambda: ['npm'])
    monkeypatch.setattr(codex_update, 'installed_version', lambda cli=None: world.version)
    monkeypatch.setattr(codex_update, '_save_state', lambda state: None)
    monkeypatch.setattr(claude_cli, 'find_codex_cli', lambda: '/usr/local/bin/codex')
    monkeypatch.setattr(deploy_info, 'deploy_mode', lambda: 'native')
    return world


def test_a_good_update_installs_once(codex):
    codex.npm = {'latest': '0.160.0'}
    done = codex_update.update('auto', '0.160.0')
    assert done['ok'] and done['changed'] and done['to'] == '0.160.0' and codex.runs == ['latest']


def test_a_broken_update_brings_the_old_version_back(codex):
    codex.npm = {'latest': '', '0.150.0': '0.150.0'}
    done = codex_update.update('auto', '0.160.0')
    assert codex.runs == ['latest', '0.150.0'] and codex.version == '0.150.0'
    assert not done['ok'] and not done['changed'] and done['to'] == '0.150.0'
    assert '0.150.0' in done['error'] and done['for_latest'] == '0.160.0'      # not tried again by itself


def test_when_the_old_one_cannot_come_back_the_owner_is_told_the_command(codex):
    codex.npm = {'latest': '', '0.150.0': ''}
    done = codex_update.update('auto', '0.160.0')
    assert not done['ok'] and done['to'] == '' and done['manual'].endswith('@openai/codex@0.150.0')


def test_a_first_install_that_fails_has_nothing_to_go_back_to(codex):
    codex.version = ''
    codex.npm = {'latest': ''}
    codex_update.update('manual')
    assert codex.runs == ['latest']


@pytest.mark.parametrize('after, fine', [(['', '2.1.340'], True), (['', ''], False)])
def test_claude_code_that_stops_starting_is_not_called_updated(monkeypatch, after, fine):
    versions = iter(['2.1.337', *after])
    monkeypatch.setattr(claude_update, 'phien_ban', lambda cli, timeout=30: next(versions))
    monkeypatch.setattr(claude_update, '_run_update', lambda cli: (0, 'done'))
    monkeypatch.setattr(claude_update, '_save_status', lambda status: None)
    monkeypatch.setattr(claude_cli, 'find_claude_cli', lambda: '/usr/local/bin/claude')
    monkeypatch.setattr(deploy_info, 'deploy_mode', lambda: 'native')
    done = claude_update.cap_nhat('auto')
    assert done['ok'] is fine and done['doi'] is fine
    assert fine or '2.1.337' in done['error']
