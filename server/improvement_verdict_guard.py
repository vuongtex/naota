"""Refuse a file map that carries a grader's verdict, so it never becomes reusable evidence.

A procedure an agent wrote can later be shown to other tasks. If it echoed a score or a judge's
finding, those tasks would copy the grade instead of the method. The guard looks at every path
and at the content of files whose extension says they are text.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import PurePath

# Strings the grading side writes into its own reports. The order matters: when several occur
# in one place, the one listed first is reported (tests pin both the strings and this order).
VERDICT_MARKERS: tuple[str, ...] = tuple(
    [
        'deterministic_eval_summary',
        'deterministic_eval_result',
        'judge_scope_and_deterministic_status',
        'Judge findings on the rendered result',
    ]
    + [f'"{key}"' for key in ('passed_count', 'pass_rate', 'test_pass_rate')]
)

# Extensions (compared lowercased) whose content is searched; '' stands for no extension.
_TEXT_LIKE = frozenset(
    ['', '.md', '.txt', '.log', '.patch', '.diff']
    + ['.json', '.csv', '.tsv', '.yaml', '.yml', '.toml', '.ini', '.xml']
    + ['.html', '.htm', '.py', '.js', '.sh']
)

# How much text around a content hit is quoted back: before the hit, and from the hit onward.
_BEFORE_HIT = 60
_FROM_HIT = 120


def _first_marker(haystack: str, markers: Sequence[str]) -> str | None:
    return next((marker for marker in markers if marker in haystack), None)


def refuse_grader_verdicts(
    files: Mapping[str, str], markers: Sequence[str] = VERDICT_MARKERS
) -> None:
    """Raise ValueError on the first path (sorted) whose name, or text content, holds a marker."""
    for rel in sorted(files):
        marker = _first_marker(rel, markers)
        if marker is not None:
            raise ValueError(
                f'refusing {rel!r}: its file name contains grader output {marker!r}; '
                'give the file another name, since graded text must not reach later tasks'
            )
        if PurePath(rel).suffix.lower() not in _TEXT_LIKE:
            continue
        content = str(files[rel])
        marker = _first_marker(content, markers)
        if marker is None:
            continue
        at = content.index(marker)
        excerpt = content[max(0, at - _BEFORE_HIT) : at + _FROM_HIT]
        raise ValueError(
            f'refusing {rel!r}: grader output {marker!r} found at offset {at} ({excerpt!r}); '
            'remove that text or rename the file, since graded text must not reach later tasks'
        )
