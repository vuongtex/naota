"""The note graph and names written another way.

- macOS stores "Phễu" with separate accents in file names, while notes typed elsewhere hold the
  joined form: the line between two such notes was missing.
- "README.MD" is a note too.
- A brain with exactly as many notes as the limit is counted in full, not "at least".
"""

import _paths  # noqa: F401  (puts server/ on sys.path)
import os
import tempfile
import unicodedata
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-graph-')

import graph_builder as gb  # noqa: E402
from routes import graph as live  # noqa: E402

root = tempfile.mkdtemp(prefix='naota-graph-names-')


def note(name, text):
    (Path(root) / name).write_text(text, encoding='utf-8')


SPLIT = unicodedata.normalize('NFD', 'Phễu bán hàng')
JOINED = unicodedata.normalize('NFC', 'Phễu bán hàng')
note(f'{SPLIT}.md', 'nội dung')
note('a.md', f'xem [[{JOINED}]] và [[README]]')
note('README.MD', f'xem [[{SPLIT}]]')

graph = gb.build_graph([root], include_orphans=True)
ids = {n['id'] for n in graph['nodes']}
assert ids == {JOINED.lower(), 'a', 'readme'}, ids
pairs = {frozenset((e['source'], e['target'])) for e in graph['edges']}
wanted = {('a', JOINED.lower()), ('a', 'readme'), ('readme', JOINED.lower())}
assert pairs == {frozenset(pair) for pair in wanted}, pairs

# The live feed names the same notes the same way.
node, targets = live._node_payload(os.path.join(root, f'{SPLIT}.md'), [root])
assert node['id'] == JOINED.lower()
assert live._node_payload(os.path.join(root, 'README.MD'), [root])[1] == [JOINED.lower()]
assert len(live._scan_md_mtimes([root])) == 3

counts = gb.graph_counts([root], max_files=3)
assert (counts['nodes'], counts['links'], counts['capped']) == (3, 3, False), counts
assert gb.graph_counts([root], max_files=2)['capped'] is True
assert gb.graph_counts([root], max_files=50)['capped'] is False
other = tempfile.mkdtemp(prefix='naota-graph-other-')
(Path(other) / 'x.md').write_text('x', encoding='utf-8')
assert gb.graph_counts([root, other], max_files=3)['capped'] is True

print('OK - test_graph_names: all pass')
