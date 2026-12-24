"""A brain with more notes than the graph can draw shows its real counts and its best notes.

    python tests/run.py graph_big_brain      (offline)

One number, 2000, used to cut the SCAN of a brain in folder order. A bigger brain lost the rest
of its notes from the graph, links included, and the brain picker said "2000+".

What is guarded here:
1. The scan reads every note (up to SCAN_MAX); only the picture is limited (DRAW_MAX).
2. The picture keeps the best-connected notes, wherever their folder sorts.
3. The stats carry the real counts (all_notes, all_links) and how many were left out, while
   total_notes / total_links stay the drawn numbers.
4. The brain picker counts every note and is no longer "capped" at the draw limit.
5. A small brain is drawn whole, with left_out 0.
6. On a partial picture the browser does not add an edited note that was left out.
"""

from _paths import SERVER  # noqa: F401
import os, re, tempfile
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-graphbig-'))

import graph_builder  # noqa: E402

_fails: list[str] = []


def check(name, ok, detail=''):
    print('ok   ' + name if ok else f'FAIL {name}  [{detail!r}]')
    if not ok:
        _fails.append(name)


brain = Path(tempfile.mkdtemp(prefix='naota-bigbrain-'))
(brain / 'a-notes').mkdir()
(brain / 'z-hubs').mkdir()
# 30 loose notes that sort FIRST, each linking to one partner: few links each.
for i in range(30):
    (brain / 'a-notes' / f'loose-{i:03}.md').write_text(f'[[pair-{i:03}]]')
    (brain / 'a-notes' / f'pair-{i:03}.md').write_text('pair')
# Two hubs that sort LAST and link to each other and to 20 spokes.
spokes = [f'spoke-{i:02}' for i in range(20)]
for hub in ('hub-one', 'hub-two'):
    other = 'hub-two' if hub == 'hub-one' else 'hub-one'
    body = ' '.join(f'[[{name}]]' for name in spokes + [other])
    (brain / 'z-hubs' / f'{hub}.md').write_text(body)
for name in spokes:
    (brain / 'z-hubs' / f'{name}.md').write_text('spoke')
all_notes = 30 * 2 + 2 + len(spokes)

roots = [str(brain)]
_etag, graph = graph_builder.graph_with_etag(roots, include_orphans=True, draw_max=10)
stats = graph['stats']
drawn = {node['id'] for node in graph['nodes']}
check('the picture keeps only draw_max notes', len(drawn) == 10, len(drawn))
check(
    'the best-connected notes are drawn though their folder sorts last',
    {'hub-one', 'hub-two'} <= drawn,
    sorted(drawn),
)
check('the stats carry the real note count', stats.get('all_notes') == all_notes, stats)
check('the stats carry the real link count', stats.get('all_links') == 30 + 41, stats)
check('the stats say how many notes were left out', stats.get('left_out') == all_notes - 10, stats)
check(
    'total_notes / total_links stay the drawn numbers',
    stats['total_notes'] == 10 and stats['total_links'] == len(graph['edges']),
    stats,
)
check(
    'every drawn edge joins two drawn notes',
    all(e['source'] in drawn and e['target'] in drawn for e in graph['edges']),
)
check('the scan guard was not hit', stats.get('scan_capped') is False, stats)

_etag2, again = graph_builder.graph_with_etag(roots, include_orphans=True, draw_max=10)
check(
    'the same brain always gives the same picture',
    [n['id'] for n in again['nodes']] == [n['id'] for n in graph['nodes']],
)

_etag, whole = graph_builder.graph_with_etag(roots, include_orphans=True)
check(
    'a brain under the draw limit is drawn whole',
    whole['stats']['total_notes'] == all_notes and whole['stats']['left_out'] == 0,
    whole['stats'],
)

counts = graph_builder.graph_counts(roots)
check(
    'the brain picker counts every note and is not capped',
    counts == {'nodes': all_notes, 'links': 71, 'capped': False},
    counts,
)
check(
    'the scan guard is far above the draw limit',
    graph_builder.SCAN_MAX >= 20 * graph_builder.DRAW_MAX,
)
check(
    'the picker default is the scan guard, not the draw limit',
    graph_builder.graph_counts.__defaults__ == (graph_builder.SCAN_MAX,),
)

graph_js = (Path(SERVER).parent / 'dashboard' / 'graph.js').read_text(encoding='utf-8')
check(
    'graph.js remembers a partial picture and skips an edited note left out of it',
    'this._partial = Number((data.stats || {}).left_out || 0) > 0;' in graph_js
    and re.search(r'if \(!entry && this\._partial && !isNew\) return \{ created: false', graph_js),
)

if _fails:
    raise SystemExit(f'{len(_fails)} failed: {_fails}')
print('all ok')
