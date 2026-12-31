"""A stuck job handed out again: the old card leaves the board, and what waited for it waits for
the new one.

    python tests/run.py kanban_hand_out_again
"""

import asyncio
import importlib.util
import sys

import test_kanban_cancel_from_chat as base  # also puts server/ on sys.path
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location('naota_task_plugin', base.TASK_PLUGIN_FILE)
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)


def board(monkeypatch, tmp_path):
    feature, brain, _other = base.build_feature(tmp_path)
    monkeypatch.setattr(plugin, '_feature', lambda: (feature, ''))
    ctx = SimpleNamespace(vault_root=brain)

    def add(**args):
        return asyncio.run(plugin._chay({'op': 'add', **args}, ctx))

    return feature, brain, add


def stuck(feature, brain, title='Lấy số liệu'):
    old = base.queue_ready_job(feature, brain, title)
    set_row(feature, "UPDATE tasks SET status='blocked', block_kind='capability' WHERE id=?", old)
    child = feature.store.enqueue(feature._ensure(brain), 'Viết báo cáo', 'x', deps=[old], status='todo')
    return old, child


def set_row(feature, sql, job):
    with feature.store._writing():
        feature.store._exec(sql, job)


def live_id(text):
    return next(line.split(': ')[1] for line in text.splitlines() if line.startswith('Mã việc'))


def parents(feature, job):
    return feature.store.get_task(job)['deps']


def test_replaced(monkeypatch, tmp_path):
    feature, brain, add = board(monkeypatch, tmp_path)
    old, child = stuck(feature, brain)
    refused = add(title='Lấy số liệu')
    assert 'CHƯA TẠO' in refused or live_id(refused) == old, 'same title: no second copy by itself'
    said = add(title='Lấy số liệu', replaces=old)
    new = live_id(said)
    assert new != old and 'rời bảng' in said
    assert base.status_of(feature, old) == 'archived'
    assert parents(feature, child) == [new]
    feature.store.promote_dependencies(feature._ensure(brain))
    assert base.status_of(feature, child) == 'todo', 'it waits for the new job, it does not start early'
    set_row(feature, "UPDATE tasks SET status='done' WHERE id=?", new)
    feature.store.promote_dependencies(feature._ensure(brain))
    assert base.status_of(feature, child) == 'ready'


def test_cancelled_then_given_again(monkeypatch, tmp_path):
    feature, brain, add = board(monkeypatch, tmp_path)
    old, child = stuck(feature, brain)
    feature.store.move(old, 'cancelled')
    new = live_id(add(title='Khác tên', replaces=old))
    assert parents(feature, child) == [new]


def test_new_job_waiting_for_the_child_makes_no_ring(monkeypatch, tmp_path):
    feature, brain, add = board(monkeypatch, tmp_path)
    old, child = stuck(feature, brain)
    new = live_id(add(title='Gộp', deps=child, replaces=old))
    assert parents(feature, new) == [child] and parents(feature, child) == []


def test_only_stuck_jobs(monkeypatch, tmp_path):
    feature, brain, add = board(monkeypatch, tmp_path)
    running = base.queue_ready_job(feature, brain)
    assert add(title='Mới', replaces=running).startswith('ERROR')
    assert add(title='Mới', replaces='t_khong_co').startswith('ERROR')
    assert base.status_of(feature, running) == 'ready'
    assert len(feature.store.list_tasks(feature._ensure(brain))) == 1


if __name__ == '__main__':
    if importlib.util.find_spec('pytest') is None:
        print('skipped: pytest is not installed')
        sys.exit(0)
    import pytest

    sys.exit(pytest.main([__file__, '-q']))
