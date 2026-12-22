"""Links already sent to people are not lost when share_links.json cannot be read.

The file read as "no links" while it was damaged or held by another program, and the next Share
wrote that back: every link sent before answered 404 for good.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)
import json
import os
import tempfile
from pathlib import Path
from unittest import mock

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-share-kept-')

import share_store  # noqa: E402
import store_guard  # noqa: E402

folder = share_store.STORE.parent
first = share_store.create('brain', 'a.md')
good = share_store.STORE.read_bytes()

real = Path.read_bytes


def held(self):
    if self.name == share_store.STORE.name:
        raise PermissionError('in use')
    return real(self)


with mock.patch.object(Path, 'read_bytes', held):
    try:
        share_store.create('brain', 'b.md')
        raise AssertionError('saved over a file it could not read')
    except store_guard.StoreLocked as exc:
        assert 'share_links' in str(exc)
    assert share_store.remove(first['token']) is False
assert share_store.STORE.read_bytes() == good
assert share_store.get(first['token'])

share_store.STORE.write_bytes(good[:-9])
share_store.create('brain', 'c.md')
kept = [p for p in folder.iterdir() if '.broken-' in p.name]
assert len(kept) == 1 and first['token'] in kept[0].read_text('utf-8')
assert len(json.loads(share_store.STORE.read_text('utf-8'))) == 1

print('OK - test_share_links_survive_damage: all pass')
