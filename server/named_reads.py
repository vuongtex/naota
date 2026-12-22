"""Does an outside tool that nobody described to NAOTA only read?

Used by the approval gate of a team (team_gate.py) for tools whose level no catalogue entry states:
the connectors of a Claude account, and connections the owner added by hand. What is there to go
by is the tool's name, its arguments and, for a hand-added connection, the hints its server
declares. The answer leans towards asking the owner, but the usual read names (`get_order`,
`list_posts`, `get_workflow_run`) must not ask: words such as "order" or "post" are things as
often as they are actions, so those count as actions only behind "and", "or" or "then".

A name is still only a claim. A tool called `get_report` that secretly deletes cannot be told from
an honest one; the owner decides which connections to trust.
"""

from __future__ import annotations

import re

# First words of a name that say "this reads".
READ_VERBS = tuple(
    'get list search read fetch query find describe lookup view count download export '
    'suggest'.split()
)
# Words that say so anywhere in the name; hand-added connections often put the subject first
# (`pos_customer_list`) or use a noun (`sales_report`).
_READ_WORDS = frozenset(READ_VERBS) | frozenset(
    'show check compare inspect inspection stat stats statistics analytics report reports summary '
    'overview browse history status info detail details preview validate whoami ping'.split()
)
# Actions wherever they appear in a name.
_ACTIONS = frozenset(
    'create delete remove erase purge wipe destroy truncate send write edit modify insert upsert '
    'replace overwrite upload publish submit execute exec trigger refund purchase buy withdraw pay '
    'revoke kick ban unsubscribe uninstall rename terminate'.split()
)
# Also the names of things (an order, a post, a workflow run), so they count only after a
# conjunction: `get_order` reads, `get_and_order` does not.
_ACTIONS_AFTER_JOIN = _ACTIONS | frozenset(
    'add append apply approve archive assign block book cancel change charge checkout clear close '
    'commit confirm copy deploy disable drop empty enable extend forward grant import install '
    'invite join kill launch like mark merge message migrate move notify order patch post pause '
    'print put react register reject release reply reset resolve restart restore resume run save '
    'schedule set share sign start stop subscribe sync tag transfer trash unlock update'.split()
)
_JOINS = frozenset({'and', 'or', 'then', 'n'})
_WORD_PARTS = re.compile(r'[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+')

# Arguments that name the command of a tool holding several.
_COMMAND_KEYS = frozenset({'method', 'http_method', 'action', 'operation', 'command', 'verb'})
_HTTP_WRITES = frozenset({'post', 'put', 'patch', 'delete'})
_SQL_KEYS = ('sql', 'statement', 'query', 'queries')
_SQL_WRITE = re.compile(
    r'\b(?:insert\s+into|update\s+\S+\s+set|delete\s+from|merge\s+into|replace\s+into|truncate\s+\w'
    r'|(?:drop|alter|create)\s+(?:table|view|index|database|schema|function|role|user|policy)'
    r'|grant\s+\w+|revoke\s+\w+)\b',
    re.I,
)
_GRAPHQL_WRITE = re.compile(r'^\s*mutation\b', re.I)


def _words(name) -> list:
    return [word.lower() for word in _WORD_PARTS.findall(str(name or ''))]


def _names_an_action(words) -> bool:
    joined = False
    for word in words:
        if word in _JOINS:
            joined = True
        elif word in (_ACTIONS_AFTER_JOIN if joined else _ACTIONS):
            return True
    return False


def _split_first(words) -> list:
    """`getandsend` written as one word: the read verb, then what is glued to it."""
    first = words[0]
    verb = next((v for v in READ_VERBS if first.startswith(v) and first != v), None)
    if verb is None:
        return words
    rest = first[len(verb) :]
    glued = next((j for j in ('and', 'then') if rest.startswith(j) and rest != j), None)
    tail = [glued, rest[len(glued) :]] if glued else [rest]
    return [verb, *tail, *words[1:]]


def acts_by_args(tool, args) -> bool:
    """The arguments ask a tool with a reading name to change something."""
    if not isinstance(args, dict):
        return False
    for key, value in args.items():
        if str(key).lower() in _COMMAND_KEYS and isinstance(value, str):
            words = _words(value)
            if _names_an_action(words) or (words and words[0] in _ACTIONS_AFTER_JOIN):
                return True
            if value.strip().lower() in _HTTP_WRITES:
                return True
    # Free text of a search may well hold "update" or "delete"; a query tool's text is a command.
    keys = _SQL_KEYS if 'query' in _words(tool) or 'sql' in _words(tool) else _SQL_KEYS[:2]
    texts = [args[key] for key in keys if isinstance(args.get(key), str)]
    return any(_SQL_WRITE.search(text) or _GRAPHQL_WRITE.match(text) for text in texts)


def starts_as_read(tool, args=None) -> bool:
    """For a tool known only by its name: it opens with a read verb and names no action."""
    words = _words(tool)
    if not words or not words[0].startswith(READ_VERBS):
        return False
    return not _names_an_action(_split_first(words)) and not acts_by_args(tool, args)


def reads(tool, args=None, hints=None) -> bool:
    """For a tool of a hand-added connection. hints: the MCP `annotations` its server declares."""
    declared = hints if isinstance(hints, dict) else {}
    if declared.get('readOnlyHint') is False or declared.get('destructiveHint') is True:
        return False
    words = _words(tool)
    if not words or _names_an_action(_split_first(words)) or acts_by_args(tool, args):
        return False
    says_read = words[0].startswith(READ_VERBS) or not _READ_WORDS.isdisjoint(words)
    return says_read or declared.get('readOnlyHint') is True
