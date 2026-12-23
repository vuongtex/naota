"""naota_wiki as the rest of the app sees it: who is offered the tool, the switch, old data.

    python tests/python/test_wiki_hub_wiring.py      (offline, no model engine)

What the tool itself answers is checked in test_naota_wiki.py.
"""

from _paths import ROOT, SERVER  # noqa: F401
import asyncio
import base64
import os
import re
import sqlite3
import sys
import tempfile
import threading
import zlib
from pathlib import Path

STATE = tempfile.mkdtemp(prefix='naota-wiki-state-')
os.environ['NAOTA_STATE_DIR'] = STATE
os.environ['BRAINS_DIR'] = tempfile.mkdtemp(prefix='naota-wiki-brains-')
os.environ.pop('NAOTA_WIKI_RECALL', None)

import engine  # noqa: E402
import mcp_hub  # noqa: E402
import wiki_hub  # noqa: E402

# wiki_recall.db exactly as release 1.176.0 wrote it for a brain with one page (zlib, base64).
OLD_DB = (
    'eNrt3c1v2+YdB3A+1gsl2Y6SNg7t5bAnQDtZsBOLeqPYLd3sxMjcOHbjOkvSoBAo8pFFWCJVUUqdYMAqd7vsP1i3W1EUHRDs'
    'tkNyq0/tZT3ntAzY0EOPe8NOe0gq0YslJ1m3JXG/H5AS+TyUnuf5USL1kDT91uVVs8lo2W7UtCbNCEcFQoQfUSoIQpCP00LX'
    'sU7aQ0R4vKBw5pfHJ+P/FKYDXwvxn8b/cOSN+KWJryc+nJgb/2R8Lvb72HK0GJuO/Dr6itiK1MNvi2+EtsOvhiLBO/wFAPBf'
    '0359WpROnYrsrjS1UpXplZa17RTLTac7dW5jeXFzmf5kZWPzyuIq3VxcWl2m3Wx65a2VtQuUT+XobIx2OLpdZ/OPZptms9oz'
    'W7KNW905ttNsaD3L2tvMMm+zs4mWZeq2wfIybbCafZMVDVPTG2bT1B2aTngvSF6XwlJyhvzMtAy206lV6VaxojkVf266U/+V'
    'tfPL12j/Eo/KXF/r5Mx6T15mUjshSqdnSDs68N6O3WronVBJI97dX2bI+/uBoX5+sq0cd8NPdlUv/HVtixWrJl+uOzXVKcGP'
    'ezfdj7X3dnRz+domXVvn45XVVT+SfgHDcppaY4s1i9vs1rDcNzdWLi1uXKcXl6/313W+54XJWDIzFZYunCKCFxvn3SrfYxS1'
    'VtP25ovdahbl7vSJdu0lUZIk8kG3uV5LnZf3NfI/b982r8KwdK8eI1pdNq0t1qg3TKs5LFuvaA2Hr+PN5QvLG08aMB6k5Mth'
    '6ax0UJA68XGOt3eO+qFZ90LTcniq93CsLzRe0uD3bFiV/Wo//CyPWqLBdK1aZcaItrlazoHZVc1pFvnPBF7J1SHZQ6LT8w3z'
    'v8LJYwdFyWtxUfaeXmqHj4hSIkHaF70oMath6pViqWXwD2bfTLwvan1ZPdEztM6noaeaPeHjodm/1v06q/GwdCkxqs595RXl'
    'vtmj7fyEKM3MkN0LPW3wHyeH1LqnuoPrc2itva3pqPXttGo1rXFr5AemwbQmM/atT7/Nc5Nh6Yczj2lzp7FH7HFRWlgg7cmB'
    '/UpRt62yubUvYaKv6Yl9+YnZ7b720ptJenVl88frVzbpxvrVlfNOTJRkmbSPDRZo2LrDdyf7U8ZHFtlZIDFrdj/6fYU7t+nS'
    '6vpS8nbUL/S7Q1rJP5DN/Smxg9rpLjC6UD3FR5mPaT5mkm0SEaVkkrTPDhZuGjv9c9GRhfLMxKzDtkyDb99ZozZP61uWPd//'
    've1mJweCXhNFaW5uWNC1pjYwGxkdbp47utmlqq1v++F+Mxx2i7vuldb5BDrs3Raz9MFZsa+0gcxZS6uxeT6X3L0R8r6Mv+ht'
    'gf8Y7nsHP63nyzi8unTxyub6yhp/6aXltc35J9tOj96XHbQ/e/S7alSm+ytrVB7fH/Nw8D1686Btu7sQsw7a/I/axfhbjF0h'
    'IEonT5IPrvprzGun03kK9q8hP/FJd20Hh+wxu/NuxXW7ZR0UgVbdGLpBPHAH93D374XgdDAsLZ4ctdHstLoodyZCl4koTU2R'
    'dsgLWI01NXcc6wuVmzL76IdM/0ZRq7YGopJMjIWl70+NqoH7ZkXZfQzw7kDE7RNM8nEsvifE/8IfAAAAAAAAAOB5dWossJB4'
    'z9w2Oydh+CEtVtPchNNewumb8jQJzMz56fzIutU87Z8L4Dkxr///RyH+d/4AAAAAAAAAAC+kqcAC2XdsYCwamIn6k+75fxL/'
    'ncAHAAAAAAAAAHg+rJOwoqpR0dGzqbKSzqfTuUIhlVcyhVJadfv5C0sms2jVNqlVaWnWmZohK2ohlVIUOVPIF5RMOpNKvabk'
    'F+9/cf+rnXO7Ma///6XABwAAAAAAAAB4QSwEFTX6FEcH/PP/rwp8AAAAAAAAAPh2a18j44KiTuk24Tc5fYretZs6JIf+6f27'
    'dMnc+y1Pe3DvIy/1wd071uoen956cO9XdX7LQlOjhq1ZFdqstM7Qa6xGb9w4VzFpvbJ3hz64+6n1zjtnAgGDZUpyLp1mOVku'
    'FRQtlSvn1Wy+nNVTWTWtlnVFZZqslfOGqhdyrFQoMUOWc1ktn0lnZS3l9///JvABAAAAAAAAAA6TKL8dYNT/Jxdu/z8Q/557'
    '/78/8ycAAAAAAACAb7G28vP3ORIUdht89uNASrNImIzFSLDEz+yTCCGBEAnwk/ZuaiRINPc5SELeGXx3mudu2XV3KkACVc1b'
    'jrNN97XBEAl5Fwa4MyG+aN1/oyiZGnqxAX8pCfDLAtxlwiToXmHAJwlP3GE1N1EMRidikYlYLDYZ+05sPB4LCK+47SCEuCMv'
    'JiCcIESMCv7f//9L4AMAAAAAAAAAHDohfoyAjPnX//9G4AMAAAAAAAAAPAMlEhaUy1dH33CAlvpvK9A/y68yoPyag4FbCVB+'
    'iYCbxO8jYFLN8vv//xD4AAAAAAAAAACHi8j/AOB49/r/vwp8AAAAAAAAAIBDZDxwktxkDce0raB7/l84ipgAAAAAAAAAHGYx'
    '9P8BAAAAAAAADj2c/wcAAAAAAAAQcP4fAAAAAAAAAITDcP6fxD8U+AAAAAAAAAAA/3cGEZX2ZDQiDv33fwbLlORcOs1yslwq'
    'KFoqV86r2Xw5q6eyalot64rKNFkr5w1VL+RYqVBihiznslo+k87KWmrx/hf3v9q5+Ll///+PBT4AAAAAAAAAwLP0dsg9EvA/'
    'OQ7gn///SOADAAAAAAAAADw7N/iFAOpUUiVDDwC8Z26bC0sms2jVNqlVaWnWmZrhppb6EmVFLaRSiiJnCvmCkklnUqnXlPzr'
    '/vn/LwU+AAAAAAAAAMALYiGoqNGnOFDgn///TOADAAAAAAAAADy3fkB4lz/xFF1+vWLSemXvDn1w91Mrhv4/AAAAAAAAwAvg'
    'bIh3/6PfrP+P6/8BAAAAAAAAhEN8/b/f/78n8AEAAAAAAAAAnj/ng/yfAnzT+///G8sWR9k=')

failures = []


def check(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + ('' if passed else f'\n     {str(detail)[:400]}'))
    if not passed:
        failures.append(label)


BRAIN = Path(tempfile.mkdtemp(prefix='naota-wiki-brain-'))
OTHER = Path(tempfile.mkdtemp(prefix='naota-wiki-brain2-'))
for root, rel, text in (
    (BRAIN, 'wiki/Biên lợi nhuận.md', '# Biên lợi nhuận\n\nLãi gộp chia doanh thu. Xem [[Chi phí ẩn]].\n'),
    (OTHER, 'wiki/Việc nhà.md', '# Việc nhà\n\nTưới cây mỗi sáng.\n'),
):
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(text, encoding='utf-8')
before = sorted((str(p), p.stat().st_mtime_ns) for p in BRAIN.rglob('*'))


def discover(mode, root=BRAIN, **options):
    _specs, routes = asyncio.run(
        mcp_hub.discover_all(mode, vault_root=str(root), force_refresh=True, **options)
    )
    return routes


def offered(routes):
    """'direct', 'search' (behind naota_search_tools) or '' when the model cannot reach it."""
    if 'naota_wiki' in routes:
        return 'direct'
    finder = routes.get('naota_search_tools')
    found = str(asyncio.run(finder['call']({'query': 'wiki'}))) if finder else ''
    return 'search' if '"naota_wiki"' in found else ''


# ---- who is offered the tool ----
owner = discover('full')
check('owner chats reach naota_wiki', offered(owner), sorted(owner))
check('it is found through the tool search when it is not listed', offered(owner) == 'search' or 'naota_wiki' in owner)
check('the read-only level reaches it', offered(discover('suggest')))
check('the write-drafts level reaches it', offered(discover('auto')))
bot = discover('full', for_bot=True)
check('a customer bot never reaches it', not offered(bot))
check('and its name is nowhere in the bot tool list', 'naota_wiki' not in str(sorted(bot)))
check('a chat without a brain is not offered it', 'naota_wiki' not in discover('full', root=''))

for value in ('0', 'false', 'No', ' OFF '):
    os.environ['NAOTA_WIKI_RECALL'] = value
    check(f'NAOTA_WIKI_RECALL={value.strip()} removes it from owner chats', not offered(discover('full')))
os.environ['NAOTA_WIKI_RECALL'] = '1'
check('any other value keeps it', offered(discover('full')))
os.environ.pop('NAOTA_WIKI_RECALL')

# ---- spec and route ----
spec, route = wiki_hub.build(str(BRAIN), STATE)
check('spec carries what the hub reads', {'fn', 'server', 'namespace', 'name', 'description', 'schema'} <= set(spec))
check('names kept', spec['fn'] == spec['name'] == 'naota_wiki')
check(
    'all seven arguments of the skills are in the schema',
    set(spec['schema']['properties']) == {'op', 'query', 'id', 'page', 'section', 'max_chars', 'limit'},
)
check('it only reads', (route['effect'], route['required_mode']) == ('read', 'readonly'))
check('it is not a core tool', not route.get('hat_nhan') and not spec.get('hat_nhan'))
check('API engines do not cut its answer a second time', 'naota_wiki' in engine.CAT_RONG)

# ---- a database left by the previous release ----
db_file = Path(STATE, 'wiki_recall.db')
db_file.write_bytes(zlib.decompress(base64.b64decode(''.join(OLD_DB))))
with sqlite3.connect(db_file) as old:
    tables = {row[0] for row in old.execute("SELECT name FROM sqlite_master WHERE type='table'")}
old.close()
check('the sample is the old layout', {'chunks_fts', 'pages', 'page_links'} <= tables, tables)


def call(entry, **args):
    return asyncio.run(entry['call'](args))


reply = call(route, query='lai gop')
check('the first call after the update answers, with no error', 'Lãi gộp chia doanh thu' in reply and 'ERROR' not in reply, reply)
check('the map works too', 'Chi phí ẩn' in call(route, op='map') and '1 wiki pages' in call(route, op='map'), call(route, op='map'))
check('arguments that are not a dict do not break it', asyncio.run(route['call'](None)).startswith('ERROR:'))

# ---- brains stay apart in one state folder ----
_spec2, route2 = wiki_hub.build(str(OTHER), STATE)
found = re.search(r'^\[1\] id (\d+)', reply, re.M)
passage = found.group(1) if found else ''
check('the other brain does not find the words', 'Lãi gộp' not in call(route2, query='lai gop'))
check('nor opens the passage by its number', passage.isdigit() and call(route2, op='read', id=passage).startswith('ERROR:'), passage)

# ---- the event loop stays free ----
loop_thread, seen = threading.get_ident(), []
real_run = wiki_hub.naota_wiki.run
wiki_hub.naota_wiki.run = lambda *a: seen.append(threading.get_ident()) or 'x'
try:
    call(route, op='map')
finally:
    wiki_hub.naota_wiki.run = real_run
check('the work runs outside the event loop thread', seen and seen[0] != loop_thread)

check('nothing in the brain changed', before == sorted((str(p), p.stat().st_mtime_ns) for p in BRAIN.rglob('*')))

# ---- the skills that rely on it ----
query_skill = (ROOT / '.claude/skills/query-wiki/SKILL.md').read_text(encoding='utf-8')
lint_skill = (ROOT / '.claude/skills/lint-wiki/SKILL.md').read_text(encoding='utf-8')
check('query-wiki tries the tool before opening files', query_skill.index('naota_wiki') < query_skill.index('Không có tool `naota_wiki`'))
check('lint-wiki begins with the map', 'naota_wiki` op=map' in lint_skill)

print('\nALL OK' if not failures else f'\n{len(failures)} FAIL')
sys.exit(1 if failures else 0)
