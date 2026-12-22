"""Forgetting, editing and tidying memories never damages the files around them.

- Forgetting takes the memory's line out of a secondary index too, not only out of MEMORY.md.
- A damaged list of forgotten memories is set aside, never replaced by a list of one.
- Power lost while saving leaves the old file, for a memory, an index and the learning switch.
- The curator does not touch the index while something else is writing in the brain.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)
import contextlib
import json
import tempfile
from pathlib import Path
from unittest import mock

import git_brain
import memory_control as mc

FACT = '---\ntype: user\norigin: user\n---\n%s\n'


def brain(folder):
    memory = Path(folder) / 'memory'
    (memory / 'facts').mkdir(parents=True)
    for slug in ('mot', 'hai'):
        (memory / 'facts' / f'{slug}.md').write_text(FACT % f'Điều {slug}', encoding='utf-8')
    (memory / 'MEMORY.md').write_text('# Nhớ\n- [Một](facts/mot.md) - x\n', encoding='utf-8')
    (memory / 'muc-luc-cu.md').write_text('- [Hai](facts/hai.md) - y\n- [Ba](facts/ba.md)\n', 'utf-8')
    return memory


def test_forget_reaches_secondary_indexes(folder):
    memory = brain(folder)
    assert mc.forget_memory(memory, 'hai')['index_line_removed'] is True
    assert (memory / 'muc-luc-cu.md').read_text('utf-8') == '- [Ba](facts/ba.md)\n'
    assert 'facts/mot.md' in (memory / 'MEMORY.md').read_text('utf-8')


def test_damaged_forgotten_list_is_set_aside(folder):
    memory = brain(folder)
    store = memory / mc.FORGOTTEN
    store.write_text('{"items": [{"slug": "cu", "fp": "abc"}', encoding='utf-8')
    mc.forget_memory(memory, 'mot')
    assert mc.is_forgotten(memory, slug='mot')
    aside = [p for p in memory.iterdir() if p.name.startswith(mc.FORGOTTEN + '.')]
    assert len(aside) == 1 and '"cu"' in aside[0].read_text('utf-8')


def test_unreadable_forgotten_list_stops_the_forget(folder):
    memory = brain(folder)
    store = memory / mc.FORGOTTEN
    store.write_text(json.dumps({'items': [{'slug': 'cu', 'fp': 'abc'}]}), encoding='utf-8')
    real = Path.read_text

    def locked(self, *args, **kw):
        if self.name == mc.FORGOTTEN:
            raise PermissionError('in use')
        return real(self, *args, **kw)

    with mock.patch.object(Path, 'read_text', locked), contextlib.suppress(OSError):
        mc.forget_memory(memory, 'mot')
    assert mc.is_forgotten(memory, slug='cu'), 'the earlier list was replaced'


def test_cut_save_leaves_the_old_file(folder):
    memory = brain(folder)
    mc.set_learning(memory, False)
    real = Path.write_text

    def cut(self, text, *args, **kw):
        real(self, text[: len(text) // 2], *args, **kw)
        raise OSError('no space left')

    changes = {
        'facts/mot.md': lambda: mc.edit_memory(memory, 'mot', 'Điều mới ' * 20),
        mc.LEARNING: lambda: mc.set_learning(memory, True),
        'MEMORY.md': lambda: mc._drop_index_line(memory / 'MEMORY.md', 'mot'),
    }
    for name, change in changes.items():
        before = (memory / name).read_bytes()
        with mock.patch.object(Path, 'write_text', cut), contextlib.suppress(OSError):
            change()
        assert (memory / name).read_bytes() == before, name


def test_curator_waits_for_another_writer(folder):
    from test_learn_tu_viec_nen import make_learner

    memory = brain(folder)
    learner = make_learner(Path(folder))
    learner.deps.brain_memory_dir = lambda name: memory
    (memory / 'facts' / 'moi.md').write_text(FACT % 'Mới', encoding='utf-8')
    before = (memory / 'MEMORY.md').read_bytes()
    other = git_brain.BrainLock(folder, timeout=1)
    assert other.acquire()
    try:
        with mock.patch.object(learner, '_CURATOR_LOCK_S', 0.2, create=True):
            learner._curator_reindex_memory('brain', folder)
        assert (memory / 'MEMORY.md').read_bytes() == before
    finally:
        other.release()
    report = learner._curator_reindex_memory('brain', folder)
    assert 'facts/moi.md' in (memory / 'MEMORY.md').read_text('utf-8') and '+1' in report


def test_too_long_warning_counts_after_the_tidy(folder):
    from test_learn_tu_viec_nen import make_learner

    memory = brain(folder)
    learner = make_learner(Path(folder))
    learner.deps.brain_memory_dir = lambda name: memory
    dead = ''.join(f'- [Cũ {n}](facts/da-xoa-{n}.md)\n' for n in range(160))
    (memory / 'MEMORY.md').write_text('- [Một](facts/mot.md)\n' + dead, encoding='utf-8')
    report = learner._curator_reindex_memory('brain', folder)
    assert '-160' in report and 'vượt trần' not in report, report


if __name__ == '__main__':
    failed = 0
    for name, test in list(globals().items()):
        if name.startswith('test_') and callable(test):
            with tempfile.TemporaryDirectory() as folder:
                try:
                    test(folder)
                    print(f'ok   {name}')
                except Exception as exc:  # noqa: BLE001
                    failed += 1
                    print(f'FAIL {name}: {exc!r}')
    raise SystemExit(1 if failed else 0)
