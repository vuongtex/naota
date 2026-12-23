"""Server-built owner notices must not hardcode the Vietnamese first person "mình".

CLAUDE.md rule 9 (the owner's call, 2026-09-14) says the way Naota addresses someone follows
that person; nothing is fixed. The model already honours a user who picked "em" or "anh", but
some text is assembled by the server alone (a line under the answer, a push into the chat, an
inbox entry), and that text always said "mình", which made Naota look as if it had forgotten
the choice. The background-job note once opened with "Mình đang theo dõi việc chạy nền
của lượt này:", listed the job (`java 300`) and closed with "Xong là mình tự báo về đây, không
cần hỏi lại."

That note carries no pronoun any more. This file parses every module that used to hold such a
line and fails on any string literal outside a docstring that says "mình". "một mình" (alone)
is not the pronoun and is left out; comments never reach the AST. Model prompts that really
need the word are listed in ALLOWED with a reason, and an ALLOWED entry that no string matches
fails as well, so the exception list cannot rot.

Offline, about a second: python tests/python/test_owner_notice_no_fixed_pronoun.py
"""

from _paths import SERVER, main_family_source
import ast
import os
import re
import tempfile
import unicodedata

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-pronoun-test-'))

failed_labels = []


def report(label: str, ok: bool, detail='') -> None:
    if not ok:
        print('FAIL ' + label + f'  {detail}')
        failed_labels.append(label)
    else:
        print('ok   ' + label)


# Each module that puts text together for the owner. Add new ones here.
MODULES_TO_SCAN = (
    'main.py',
    'background_promise.py',
    'memory_receipt.py',
    'workflow_chat.py',
    'resonance.py',
)

# The pronoun on its own; the lookbehind keeps "một mình" (alone) from matching.
PRONOUN = re.compile(r'(?<!một )\bmình\b', re.IGNORECASE)

# Uses that are fine, keyed by (module, a piece of the string). Only model prompts get in.
ALLOWED = {
    ('main.py', 'kèm vai của mình'): 'prompt for a team agent identity, reflexive use ("its role")',
    ('main.py', 'kết thúc phần của mình'): (
        'TEAM_GITHUB_NOTE prompt for team members, reflexive use ("their part")'
    ),
    ('background_promise.py', 'tôi tui tớ'): (
        'word list that recognises a promise in an answer; never shown to anyone'
    ),
    ('workflow_chat.py', 'chị|mình|tôi'): (
        "word lists that recognise what the owner typed; never shown to anyone"
    ),
}

FORBIDDEN_DASHES = ('\u2014', '\u2013')
NODES_WITH_DOCSTRINGS = (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def is_text_constant(node):
    return isinstance(node, ast.Constant) and isinstance(node.value, str)


def leading_docstring(node):
    """The string constant that opens `node`'s body, or None when the body starts otherwise."""
    body = getattr(node, 'body', None) or [None]
    opener = body[0]
    if isinstance(opener, ast.Expr) and is_text_constant(opener.value):
        return opener.value
    return None


def docstring_node_ids(parsed) -> set:
    owners = (node for node in ast.walk(parsed) if isinstance(node, NODES_WITH_DOCSTRINGS))
    docs = (leading_docstring(owner) for owner in owners)
    return {id(doc) for doc in docs if doc is not None}


def literal_strings(source: str):
    """Yield (line, NFC text) for each string constant that is not a docstring.

    Literal pieces of an f-string are constants too, so they are covered.
    """
    parsed = ast.parse(source)
    skip = docstring_node_ids(parsed)
    for node in ast.walk(parsed):
        if is_text_constant(node) and id(node) not in skip:
            yield node.lineno, unicodedata.normalize('NFC', node.value)


def strings_with_pronoun(source: str):
    return [(line, text) for line, text in literal_strings(source) if PRONOUN.search(text)]


def pronoun_free(text):
    return PRONOUN.search(text) is None


# ---- Part 1: the scanner must behave on a tiny hand-written module -------------------------
CANARY_MODULE = '''
"""Docstring of the module: mình ở đây không tính."""


class Notes:
    """Docstring of the class: mình cũng không tính."""

    def build(self, job):
        """Docstring of the method: mình vẫn không tính."""
        # A comment: mình ở đây không tính.
        old_opening = "Mình đang theo dõi việc chạy nền của lượt này:"
        old_closing = f"\\nXong là mình tự báo về đây rồi làm tiếp: {job}"
        alone = "Bật AI tự vận hành nếu muốn nó chạy một mình."
        new_opening = "Đang theo dõi việc chạy nền của lượt này:"
        return old_opening, old_closing, alone, new_opening
'''
canary_hits = [text for _line, text in strings_with_pronoun(CANARY_MODULE)]
report(
    'canary: the old job-tracking wording is flagged in a plain and an f-string',
    len(canary_hits) == 2
    and canary_hits[0].startswith('Mình đang')
    and 'mình tự báo' in canary_hits[1],
    canary_hits,
)
report(
    "canary: docstrings, comments and 'một mình' stay unflagged",
    not any('không tính' in text or 'một mình' in text for text in canary_hits),
    canary_hits,
)


# ---- Part 2: the real server modules -------------------------------------------------------
def allowances_matching(module, text):
    return [entry for entry in ALLOWED if entry[0] == module and entry[1] in text]


used_allowances = set()
for module in MODULES_TO_SCAN:
    offending = []
    for line, text in strings_with_pronoun((SERVER / module).read_text(encoding='utf-8')):
        allowances = allowances_matching(module, text)
        if allowances:
            used_allowances.update(allowances)
        else:
            offending.append(f'{module}:{line}: {text[:90]!r}')
    report(
        f"{module}: holds no hardcoded first-person 'mình' "
        '(write it without a pronoun, CLAUDE.md rule 9)',
        not offending,
        '\n      ' + '\n      '.join(offending),
    )

unused_allowances = sorted(
    f'{module}: {snippet!r}'
    for module, snippet in ALLOWED
    if (module, snippet) not in used_allowances
)
report(
    'each ALLOWED entry is still matched by some string (remove dead ones)',
    not unused_allowances,
    unused_allowances,
)

# ---- Part 3: the reworded notices still carry their message, in Vietnamese -----------------
from localefmt import bo_ngon_ngu_yeu_cau, dat_ngon_ngu_yeu_cau  # noqa: E402
from background_promise import honest_line  # noqa: E402
from memory_receipt import claim_note  # noqa: E402
import workflow_chat_glue  # noqa: E402

language_token = dat_ngon_ngu_yeu_cau('vi')
try:
    promise_text = honest_line('off')
    memory_text = claim_note()
    skipped_run_text = workflow_chat_glue.not_run_notice(
        workflow_chat_glue.route('sửa quy trình đi')
    )
finally:
    bo_ngon_ngu_yeu_cau(language_token)


def contains_every(text, *pieces):
    return all(piece in text for piece in pieces)


report(
    'promise note: pronoun-free, still says nothing stands behind it and how to answer',
    pronoun_free(promise_text)
    and contains_every(promise_text, 'chưa có gì đứng sau', 'làm ngay', 'giao thành việc nền'),
    promise_text,
)
report(
    'memory claim note: pronoun-free, still says memory stayed the same',
    pronoun_free(memory_text) and contains_every(memory_text, 'không đổi gì', 'nhớ giúp'),
    memory_text,
)
report(
    'workflow skipped-run line: pronoun-free, still says nothing ran and how to force a run',
    pronoun_free(skipped_run_text)
    and contains_every(skipped_run_text, 'Chưa chạy gì', 'chạy:'),
    skipped_run_text,
)

main_source = main_family_source()
report(
    'job-tracking line in main.py opens without a pronoun',
    'return f"Đang theo dõi việc chạy nền của lượt này:\\n{listing}' in main_source,
)
reworded_notices = (promise_text, memory_text, skipped_run_text)
report(
    'the reworded notices carry no em dash and no en dash',
    not any(dash in notice for notice in reworded_notices for dash in FORBIDDEN_DASHES),
)

if failed_labels:
    raise SystemExit(f'\nFAIL - test_owner_notice_no_fixed_pronoun: {len(failed_labels)} failed')
print('\nOK - test_owner_notice_no_fixed_pronoun: all passed')
