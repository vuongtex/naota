"""Refuse a procedure tree that carries text from a grader's verdict.

A tree an agent wrote may later be shown to other tasks as evidence. If it quotes a score or a
judge finding, those tasks would read the grade instead of the work, so such a tree is stopped
before it is rolled out or stored. The check looks at file names and at the text of files whose
extension is a plain-text kind.
"""

from __future__ import annotations

from pathlib import Path
from typing import Mapping, Sequence

GRADER_VERDICT_MARKERS: tuple[str, ...] = (
    'deterministic_eval_summary',
    'deterministic_eval_result',
    'judge_scope_and_deterministic_status',
    'Judge findings on the rendered result',
    '"passed_count"',
    '"pass_rate"',
    '"test_pass_rate"',
)

# Extensions whose body is read as text ('' is a file with no extension).
_TEXT_SUFFIXES = frozenset(
    '.md .txt .json .csv .tsv .yaml .yml .html .htm .log .py .js .sh .xml .ini .toml .patch'
    ' .diff'.split()
) | {''}

_EXCERPT_BEFORE = 60
_EXCERPT_AFTER = 120


def _first_marker(text: str, markers: Sequence[str]) -> str | None:
    return next((marker for marker in markers if marker in text), None)


def assert_tree_has_no_grader_verdicts(
    tree: Mapping[str, str], markers: Sequence[str] = GRADER_VERDICT_MARKERS
) -> None:
    """Raise ValueError at the first file (in path order) that names or contains a marker."""
    for rel in sorted(tree):
        named = _first_marker(rel, markers)
        if named is not None:
            raise ValueError(
                f'harness file {rel!r} has the grader-verdict marker {named!r} in its name; '
                'rename it, because a file carrying that text can never be shown to a later '
                'task as evidence'
            )
        if Path(rel).suffix.lower() not in _TEXT_SUFFIXES:
            continue
        body = str(tree[rel])
        found = _first_marker(body, markers)
        if found is None:
            continue
        at = body.index(found)
        excerpt = body[max(0, at - _EXCERPT_BEFORE) : at + _EXCERPT_AFTER]
        raise ValueError(
            f'harness file {rel!r} holds the grader-verdict marker {found!r} at offset {at} '
            f'({excerpt!r}); take that text out or rename it, because a file carrying it can '
            'never be shown to a later task as evidence'
        )
