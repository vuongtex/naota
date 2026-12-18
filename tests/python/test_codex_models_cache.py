"""ChatGPT knows its effort ladder right after a restart: Codex's own models
cache is read as a fallback.

    python tests/run.py codex_models_cache        (no network, no Codex binary)

`codex_models.efforts_for` only knew a model's ladder after `model/list` ran in
this process, so after every restart a bot or a background job set to a rarer
level (xhigh, minimal, ultra) ran at Codex's default until someone opened the
Models page. Codex writes the same ladders to `models_cache.json` in its home;
that file is now read when the live list has not run, re-read only when it
changes, and never raises."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import json
import os
import sys
import tempfile
from pathlib import Path

base_dir = Path(tempfile.mkdtemp(prefix='naota-codex-home-'))
os.environ['CODEX_HOME'] = str(base_dir)

import codex_models as cm  # noqa: E402

_breaks = []


def verify(label2, predicate, additional='') -> None:
    print(
        ('ok   ' if predicate else 'FAIL ')
        + label2
        + (f'  [{additional}]' if additional and not predicate else '')
    )
    if not predicate:
        _breaks.append(label2)


CACHE_val = base_dir / 'models_cache.json'


def write_fn(content_data, text_val=None) -> None:
    CACHE_val.write_text(
        text_val if text_val is not None else json.dumps(content_data), encoding='utf-8'
    )


def levels_fn(*labels):
    return [{'effort': num, 'description': f'{num} effort'} for num in labels]


cm._EFFORTS.clear()
verify('no cache file and no live list: the ladder is unknown', cm.efforts_for('gpt-5.5') == [])

write_fn(
    {
        'fetched_at': '2026-11-26T08:00:00Z',
        'client_version': '0.170.0',
        'models': [
            {
                'slug': 'gpt-5.5',
                'display_name': 'GPT-5.5',
                'supported_reasoning_levels': levels_fn('low', 'medium', 'high', 'xhigh'),
            },
            {
                'slug': 'gpt-5.5-mini',
                'supported_reasoning_levels': levels_fn('minimal', 'low', 'medium'),
            },
            {'slug': 'no-levels', 'supported_reasoning_levels': []},
            'not a model',
        ],
    }
)
verify(
    "the ladder comes from Codex's own cache right after a restart",
    cm.efforts_for('gpt-5.5') == ['low', 'medium', 'high', 'xhigh'],
    cm.efforts_for('gpt-5.5'),
)
verify(
    "so a rarer level is passed through: ultra maps to the model's top rung",
    cm.muc_cho('gpt-5.5', 'ultra') == 'xhigh',
)
verify(
    'minimal is known for the model that has it', cm.muc_cho('gpt-5.5-mini', 'minimal') == 'minimal'
)
verify(
    'a model without levels, or not in the cache, stays unknown',
    cm.efforts_for('no-levels') == []
    and cm.efforts_for('gpt-9') == []
    and cm.efforts_for('') == [],
)

cm._EFFORTS['gpt-5.5'] = ['low', 'high']
verify(
    'the live model/list answer wins over the cache', cm.efforts_for('gpt-5.5') == ['low', 'high']
)
cm._EFFORTS.clear()

earlier = CACHE_val.stat()
text_val = CACHE_val.read_text(encoding='utf-8').replace('"xhigh"', '"xhigg"')
CACHE_val.write_text(text_val, encoding='utf-8')
os.utime(CACHE_val, ns=(earlier.st_atime_ns, earlier.st_mtime_ns))
verify(
    'an unchanged file (same mtime and size) is not parsed again',
    cm.efforts_for('gpt-5.5')[-1] == 'xhigh',
)
os.utime(CACHE_val, ns=(earlier.st_atime_ns, earlier.st_mtime_ns + 5_000_000_000))
verify(
    'a changed file is read again',
    cm.efforts_for('gpt-5.5')[-1] == 'xhigg',
    cm.efforts_for('gpt-5.5'),
)

for caption, unparsed in (
    ('half-written JSON', '{"models": [{"slug": "gpt-5.5", "supported_'),
    ('a list at the top', '[1, 2, 3]'),
    ('models not a list', '{"models": {"slug": "gpt-5.5"}}'),
    ('binary noise', '\x00\x01\x02'),
):
    write_fn(None, unparsed)
    st_val = CACHE_val.stat()
    os.utime(CACHE_val, ns=(st_val.st_atime_ns, st_val.st_mtime_ns + 7_000_000_000))
    try:
        received = cm.efforts_for('gpt-5.5')
        verify(f'{caption}: no ladder, no exception', received == [], received)
    except Exception as exc:  # noqa: BLE001
        verify(f'{caption}: no ladder, no exception', False, f'{type(exc).__name__}: {exc}')

CACHE_val.unlink()
verify('the cache file removed: unknown again', cm.efforts_for('gpt-5.5') == [])
os.environ['CODEX_HOME'] = str(base_dir / 'missing-folder')
verify('a Codex home that does not exist: unknown, no exception', cm.efforts_for('gpt-5.5') == [])

print()
print(f'RED {len(_breaks)}: ' + '; '.join(_breaks) if _breaks else 'GREEN: all passed')
raise SystemExit(1 if _breaks else 0)
