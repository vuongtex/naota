"""Keep grading results out of the procedures an owner saves for reuse.

After a trial the owner can write down how the work was done, so that later jobs follow it. If a
score table or a checker's remarks were pasted along with it, later jobs would learn to chase the
grade instead of the way of working, and the next trial would prove nothing.

This is a second net, not the main one, so it only refuses what Naota's own graders surely wrote:

- a field name nobody types by accident (VERDICT_MARKERS);
- ordinary words such as "pass" or "score" when they sit together as fields of one record, with the
  kind of value a grader puts there (_RECORDS);
- the heading that opens each case in the evidence of the self-learning loop.

A shop's own talk of scores, wins or feedback goes through. When in doubt the text is let through,
because a wrong refusal would stop the owner from saving their own words.
"""

from __future__ import annotations

import csv
import re

# Field names of the reports the graders produce. A test feeds real reports through this module, so
# renaming a field there without touching this list turns it red.
VERDICT_MARKERS = (
    # improvement_loop.paired_report and the report auto_learning stores
    'base_pass_rate',
    'candidate_pass_rate',
    'base_pass',
    'candidate_pass',
    'base_mean',
    'candidate_mean',
    'dropped_pairs',
    'lost_outputs',
    # improvement_comparison_results
    'mechanical_verdict',
    'required_loss_count',
    'selection_supported',
    'numeric_gate',
    'qualification_family_count',
    'unstable_cases',
    'tail_numerator',
    'tail_denominator',
    'threshold_denominator',
    # one graded run, the meaning review and the real-use check
    'mandatory_verdict',
    'business_verdict',
    'native_verdict',
    'canary_fail_sessions',
    'win_rate_interval',
)

# Fields further apart than this are not taken for one record. A checker's remark may run to 1,500
# characters, so the window leaves room for one between two field names.
_RECORD_SPAN = 2000


def _marker_pattern() -> re.Pattern:
    # Hand copying adds spaces, and Markdown puts a backslash before an underscore.
    spellings = (r'\s*\\?_\s*'.join(name.split('_')) for name in VERDICT_MARKERS)
    return re.compile(rf'(?<![A-Za-z0-9_])({"|".join(spellings)})(?![A-Za-z0-9_])', re.IGNORECASE)


_MARKER = _marker_pattern()
_CASE_HEADING = re.compile(
    r'(?:^|\\n)[ \t>#*-]*case[ \t]+\S[^\n(]{0,100}'
    r'\(\s*(?:pass|fail)\s*,\s*score\s+\d+(?:\.\d+)?\s*\)',
    re.IGNORECASE | re.MULTILINE,
)
# "name": value, 'name': value, or name: value at the start of a line or inside { }. What follows the
# colon is only looked at, so the next field is found even when it stands right behind.
_QUOTED_FIELD = re.compile(r"""\\?["']\s*(\w+)\s*\\?["']\s*:(?=[ \t]*([^\n]{0,40}))""")
_PLAIN_FIELD = re.compile(r'(?:^|[{,])[ \t>*-]*(\w+)[ \t*]*:(?=[ \t*]*([^\n]{0,40}))', re.MULTILINE)
_TABLE_RULE = re.compile(r'[\s|:-]+')

# Value shapes. An alternative such as "true|false" describes a format and is not a result.
_VERDICT_WORD = re.compile(r"""\W{0,3}(?:true|false|pass(?:ed)?|fail(?:ed)?)\b(?!\s*\|)""", re.I)
_BOOLEAN = re.compile(r"""\W{0,3}(?:true|false)\b(?!\s*\|)""", re.I)
_NUMBER = re.compile(r"""\\?["']?\d+(?:[.,]\d+)?\s*(?:$|\\?["',}|])""")
_ANY = re.compile('')

# (what to call it, needs quoted names, {field: value shape}). Names people also use in a plain report
# outline ("Verdict: ...", "Summary: ...") count only when written as quoted data.
_RECORDS = (
    ('pass, score, feedback', False, {'pass': _VERDICT_WORD, 'score': _NUMBER, 'feedback': _ANY}),
    (
        'outcomes, win, tie, loss',
        False,
        {'outcomes': _ANY, 'win': _NUMBER, 'tie': _NUMBER, 'loss': _NUMBER},
    ),
    (
        'win, tie, loss, p_value',
        False,
        {'win': _NUMBER, 'tie': _NUMBER, 'loss': _NUMBER, 'p_value': _NUMBER},
    ),
    (
        'p_value, regressions, verdict',
        False,
        {'p_value': _NUMBER, 'regressions': _ANY, 'verdict': _ANY},
    ),
    ('verdict, findings, summary', True, {'verdict': _ANY, 'findings': _ANY, 'summary': _ANY}),
    (
        'kind, verdict, rationale, source_refs',
        False,
        {'kind': _ANY, 'verdict': _ANY, 'rationale': _ANY, 'source_refs': _ANY},
    ),
    (
        'id, category, critical, verdict',
        False,
        {'id': _ANY, 'category': _ANY, 'critical': _BOOLEAN, 'verdict': _ANY},
    ),
)


def _cells(line: str) -> list:
    if '|' in line:
        return [cell.strip(' *`') for cell in line.strip().strip('|').split('|')]
    for mark in ('\t', ';', ','):
        if mark in line:
            return [cell.strip() for cell in next(csv.reader([line], delimiter=mark))]
    return []


def _table_fields(text: str) -> list:
    """Column names of a table paired with the values of its first row, as (at, name, value, True)."""
    fields, position, header, header_at = [], 0, [], 0
    for line in text.splitlines(keepends=True):
        row = _cells(line.rstrip('\r\n'))
        if not _TABLE_RULE.fullmatch(line):
            if header and row:
                fields += [(header_at, name, value, True) for name, value in zip(header, row)]
            # Only a row of bare names can be a header.
            named = len(row) >= 3 and all(re.fullmatch(r'[A-Za-z_]\w*', cell) for cell in row)
            header, header_at = (row if named else []), position
        position += len(line)
    return fields


def _fields(text: str) -> list:
    """Every (position, name, value, is it written as data) found in `text`, in reading order."""
    found = _table_fields(text)
    for pattern, as_data in ((_QUOTED_FIELD, True), (_PLAIN_FIELD, False)):
        found += [(hit.start(), hit[1], hit[2].strip(), as_data) for hit in pattern.finditer(text)]
    return sorted((at, name.casefold(), value, as_data) for at, name, value, as_data in found)


def _record_in(fields: list, needs_quotes: bool, shape: dict) -> bool:
    last_seen = {}
    for at, name, value, as_data in fields:
        if name not in shape or (needs_quotes and not as_data) or not shape[name].match(value):
            continue
        last_seen[name] = at
        if len(last_seen) == len(shape) and at - min(last_seen.values()) <= _RECORD_SPAN:
            return True
    return False


def _grading_trace(text: str) -> str:
    """What in `text` came from a grader, in a few words, or '' when nothing did."""
    marker = _MARKER.search(text)
    if marker:
        return re.sub(r'[\s\\]+', '', marker[1]).lower()
    heading = _CASE_HEADING.search(text)
    if heading:
        return heading[0].removeprefix('\\n').strip()[:80]
    fields = _fields(text)
    for label, needs_quotes, shape in _RECORDS:
        if _record_in(fields, needs_quotes, shape):
            return label
    return ''


def refuse_grader_verdicts(files: dict) -> None:
    """Raise ValueError when a text in `files` ({name: text}) carries results of a grader."""
    for name in sorted(files):
        trace = _grading_trace(files[name])
        if trace:
            raise ValueError(
                f'{name} contains grading results ({trace}). Take the scores and checker remarks '
                'out and keep only how the work is done.'
            )
