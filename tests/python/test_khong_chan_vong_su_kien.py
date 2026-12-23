"""Slow server work runs off the event loop.

Any handler that does sync file, SQLite, CPU or network work as `async def` stalls every other request, /health
included; three missed health checks and Traefik drops the route. These pin the fixes found by the audit."""

from _paths import ROOT, SERVER, main_family_source  # noqa: E402,F401
import ast
import inspect
import os
from pathlib import Path


def _text(path: Path) -> str:
    if path == SERVER / 'main.py':
        return main_family_source()
    return path.read_text(encoding='utf-8')


def _handler(path: Path, name: str):
    tree = ast.parse(_text(path))
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f'{name} not found in {path}')


def test_tasks_bots_and_tasks_stats_run_on_a_worker_thread():
    # Plain `def` = FastAPI runs it in its threadpool. `async def` would run job_map / compute on the loop.
    assert isinstance(_handler(SERVER / 'bot_jobs.py', 'tasks_bots'), ast.FunctionDef)
    # The numbers go through brain_turn.py: a worker thread too, one page of a brain at a time.
    assert 'await brain_turn.run(' in _src(SERVER / 'task_stats_wiring.py', 'tasks_stats')
    assert 'to_thread(build' in _src(SERVER / 'brain_turn.py', 'run')


def _src(path: Path, name: str) -> str:
    return ast.get_source_segment(_text(path), _handler(path, name))


def test_github_status_leaves_the_loop():
    import asyncio, threading  # noqa: E401
    import github_repos
    from github_routes import GitHubRoutes

    seen = []
    hub = github_repos.hub()
    before, hub.account.status = hub.account.status, lambda refresh=False: seen.append(threading.current_thread()) or {}
    try:
        status, _body = asyncio.run(GitHubRoutes(hub).handle('GET', '/github/status', {}, {}))
    finally:
        hub.account.status = before
    assert status == 200 and seen and seen[0] is not threading.main_thread()


def test_optional_tools_leave_the_loop():
    assert 'to_thread(optional_tools.danh_sach)' in _src(
        SERVER / 'routes' / 'tools.py', 'tools_list'
    )


def test_minify_and_fingerprints_leave_the_loop():
    main = SERVER / 'main.py'
    assert 'to_thread(tinh_gon.gzip_of' in _src(main, 'get_response')  # minify + gzip
    assert 'to_thread(_asset_fps, html)' in _src(main, 'app_version')
    assert 'to_thread(_asset_fps, html)' in _src(main, 'root')


def test_github_install_count_failure_is_remembered():
    import httpx
    from github_account import GitHubAccount

    requested = []

    def down(request):
        requested.append(request.url.path)
        raise httpx.ConnectError('down')

    block = {'source': 'app', 'token': 'ghu_x', 'login': 'a'}
    account = GitHubAccount(lambda: block, block.update, lambda: '', lambda vi, en: en, client_id='c',
                            transport=httpx.MockTransport(down))
    assert [account.status()['installs'] for _ in range(2)] == [-1, -1]
    assert requested == ['/user/installations'], 'a failed lookup must not be repeated on every status call'


def test_offline_ear_leaves_a_core_and_runs_niced(monkeypatch):
    import local_stt

    monkeypatch.delenv('NAOTA_LOCAL_STT_THREADS', raising=False)
    monkeypatch.setattr(os, 'cpu_count', lambda: 2)
    assert local_stt._threads() == 1
    monkeypatch.setattr(os, 'cpu_count', lambda: 1)
    assert local_stt._threads() == 1
    monkeypatch.setenv('NAOTA_LOCAL_STT_THREADS', '3')
    assert local_stt._threads() == 3
    assert "'--threads', str(_threads())" in inspect.getsource(local_stt.transcribe)
    worker = (SERVER / 'offline_ear' / 'worker.py').read_text(encoding='utf-8')
    assert 'os.nice(10)' in worker


if __name__ == '__main__':
    import sys

    try:
        import pytest
    except ImportError:
        print('bỏ qua: chưa cài pytest')
        sys.exit(0)
    sys.exit(pytest.main([__file__, '-q']))
