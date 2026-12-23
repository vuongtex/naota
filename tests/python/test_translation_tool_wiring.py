"""The translation tool and its gates as wired into this repo: python tests/run.py translation_tool_wiring

The tool has its own tests (test_check_translations.py). These cover what depends on the rest of the
repo: the app's counts, stamps written by earlier releases, and the commands the guides tell people to run.
"""
from _paths import DASHBOARD, ROOT  # noqa: F401
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import app_counts

TOOL = ROOT / 'tools' / 'check_translations.py'
# Both the source and its stamp as release 1.175.0 wrote them.
OLD_SOURCE = (
    '# Tea house\n\n<!-- flags:start -->\n<p align="center">\n<strong>flags</strong>\n</p>\n'
    '<!-- flags:end -->\n\n[English](a) · [Tiếng Việt](b) · [🌍 Help](c)\n\nOpen from 7 to 22.\n'
)
OLD_STAMP = '<!-- translated-from: README.en.md sha256:efe60d546abe -->'
failures = []


def check(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + ('' if passed else f'  [{detail}]'))
    if not passed:
        failures.append(label)


def run_tool(root, *args):
    command = [sys.executable, str(root / 'tools' / 'check_translations.py'), *args]
    return subprocess.run(command, cwd=root, capture_output=True, encoding='utf-8', errors='replace')


# The counts the README is held to are the ones the running app uses.
import provider_cards  # noqa: E402

cards = [card['id'] for card in provider_cards.PROVIDER_DEFS]
counted = app_counts.ai_provider_count(ROOT)
check('provider count equals the cards the app loads', counted == len(set(cards)), f'{counted} vs {cards}')
sidebar = (DASHBOARD / 'console.js').read_text(encoding='utf-8')
groups = app_counts.sidebar_group_count(ROOT)
named = set(re.findall(r"t\('nav\.group\.(\w+)'\)", sidebar))
check('sidebar group count equals the groups the dashboard names', groups == len(named), f'{groups} vs {named}')

# A translation stamped by an earlier release keeps its verdict, with either line ending.
for ending in ('\n', '\r\n'):
    root = Path(tempfile.mkdtemp())
    page = root / 'docs' / 'i18n' / 'es' / 'README.md'
    page.parent.mkdir(parents=True)
    (root / 'tools').mkdir()
    (root / 'tools' / TOOL.name).write_bytes(TOOL.read_bytes())
    source = root / 'README.en.md'
    source.write_bytes(OLD_SOURCE.replace('\n', ending).encode())
    page.write_bytes((OLD_STAMP + '\n# Casa de té\n').encode())
    before = page.read_bytes()
    report = run_tool(root).stdout
    check(f'old stamp still current ({ending!r})', report.startswith('ok ') and '1 of 1' in report, report)
    source.write_bytes(OLD_SOURCE.replace('22', '21').replace('\n', ending).encode())
    report = run_tool(root).stdout
    check(f'old stamp goes stale after a real edit ({ending!r})', report.startswith('stale '), report)
    check(f'reporting writes nothing ({ending!r})', page.read_bytes() == before)

# What the guides tell a contributor to type has to exist.
known = run_tool(ROOT, '--help').stdout
for guide in ('CONTRIBUTING.md', 'docs/i18n/vi/CONTRIBUTING.md', 'docs/quy-uoc-dev.md'):
    text = (ROOT / guide).read_text(encoding='utf-8')
    options = set(re.findall(r'check_translations\.py (--[a-z]+)', text))
    check(f'{guide}: every option exists', options and all(o in known for o in options), str(options))
    scripts = set(re.findall(r'tests/python/test_\w+\.py', text))
    gone = [name for name in scripts if not (ROOT / name).is_file()]
    check(f'{guide}: every test file it names exists', not gone, str(gone))
    if '`LANGS`' in text:
        check(f'{guide}: LANGS is in the tool', '\nLANGS = ' in TOOL.read_text(encoding='utf-8'))

if failures:
    print(f'\nFAIL - {len(failures)} check(s) failed')
    sys.exit(1)
print('\nOK - test_translation_tool_wiring: all pass')
