"""Stop a procedure tree that quotes a grader before it can be reused as evidence.

Trees written by an agent may later be shown to other tasks. Should one of them repeat a score
or a judge's finding, the later task would learn the grade rather than the work. So every file
name is checked, and so is the body of each file whose extension marks it as plain text.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

# Fixed list: tests pin these exact strings and their order.
GRADER_VERDICT_MARKERS: tuple[str, ...] = (
    'deterministic_eval_summary',
    'deterministic_eval_result',
    'judge_scope_and_deterministic_status',
    'Judge findings on the rendered result',
    '"passed_count"',
    '"pass_rate"',
    '"test_pass_rate"',
)

# Lowercased extensions whose content is scanned; the empty string covers extensionless files.
_SCANNED_EXTENSIONS = frozenset({
    '', '.md', '.txt', '.json', '.csv', '.tsv', '.yaml', '.yml', '.html', '.htm', '.log',
    '.py', '.js', '.sh', '.xml', '.ini', '.toml', '.patch', '.diff',
})

# Characters of context kept around a hit in the error: before it, and from its start on.
_LEAD, _TAIL = 60, 120
_NEVER_EVIDENCE = 'can never be shown to a later task as evidence'


def _hit(text: str, markers: Sequence[str]) -> str | None:
    """The earliest-listed marker that occurs in the text, or None."""
    for marker in markers:
        if marker in text:
            return marker
    return None


def _named_error(rel: str, marker: str) -> ValueError:
    return ValueError(
        f'harness file {rel!r} has the grader-verdict marker {marker!r} in its name; rename it, '
        f'because a file carrying that text {_NEVER_EVIDENCE}'
    )


def _body_error(rel: str, marker: str, text: str) -> ValueError:
    offset = text.index(marker)
    snippet = text[max(0, offset - _LEAD) : offset + _TAIL]
    return ValueError(
        f'harness file {rel!r} holds the grader-verdict marker {marker!r} at offset {offset} '
        f'({snippet!r}); take that text out or rename it, because a file carrying it '
        f'{_NEVER_EVIDENCE}'
    )


def assert_tree_has_no_grader_verdicts(
    tree: Mapping[str, str], markers: Sequence[str] = GRADER_VERDICT_MARKERS
) -> None:
    """Raise ValueError for the first path, in sorted order, whose name or text carries a marker."""
    for path_key in sorted(tree):
        in_name = _hit(path_key, markers)
        if in_name is not None:
            raise _named_error(path_key, in_name)
        if Path(path_key).suffix.lower() in _SCANNED_EXTENSIONS:
            text = str(tree[path_key])
            in_text = _hit(text, markers)
            if in_text is not None:
                raise _body_error(path_key, in_text, text)
