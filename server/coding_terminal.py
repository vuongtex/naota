"""The shell of Naota's API engines: tools `naota_terminal` and `naota_process`.

A CLI engine brings a terminal of its own; a model reached through an API has only what Naota
gives it. mcp_hub offers this module at the Full access level alone. What callers may rely on:

Continuity. Commands of one session belong together: a `cd` or `export` holds for the next one
    (in PowerShell only the folder does), a one-off `workdir` leaves no trace, and the shell never
    settles outside the session's folders.
An answer, always. `chay`, `chay_nen` and `quan_ly` return text and do not raise. An `ERROR` at
    the start means nothing was run. A command cannot hold a chat turn past its time limit, and
    whatever would (a dev server, `tail -f`) is sent to the background with a hint how.
Readable output. No colour codes, secrets masked, progress bars reduced to their last state. If
    it is too long for one tool result the ending wins, and the complete log stays on disk.
Clean ownership. A background job belongs to one session. It ends with that session or with the
    server, together with every process it started.
A guarded machine. Commands get an environment built from a short list, so the server's keys are
    not in it. `kiem_rao_cung` reads a command as bash, PowerShell and cmd would and refuses what
    would take the machine down: wiping, mirroring over or re-owning a system folder, a drive or
    home, formatting, writing to a raw disk, powering off, becoming administrator, killing every
    process. A text it cannot follow is refused too. `la_nguy_hiem` and `la_chi_doc` tell the hub
    when a restore point is due.

The guard is for mistakes and planted instructions. It is not a sandbox: a script file or a
program in another language can do anything the server's user can, and it is not looked into.
"""

from __future__ import annotations

import atexit, base64, fnmatch, functools, math, os, re, shlex  # noqa: E401
import itertools, shutil, signal, subprocess, threading, time, uuid  # noqa: E401
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import secret_redact, winproc  # noqa: E401
from config import STATE_DIR

POSIX = os.name != 'nt'

# Per-session state (remembered cwd, env snapshot, logs) lives under here.
THU_MUC = STATE_DIR / 'coding-terminal'

# Seconds. The tool descriptions in mcp_hub quote both, so change them together.
DEFAULT_TIMEOUT = 180
FOREGROUND_LIMIT = 600

# Characters. The tool loop cuts a result at engine.CAT_KET_QUA_CODING (60,000) without knowing
# which part matters, so this module cuts first and leaves 4,000 for its own lines: exit code,
# notices, the path of the full log and the hub's note about the restore point.
OUTPUT_TOI_DA = 56_000
# The beginning only has to show what was started and with which settings, about a hundred lines.
# Everything else goes to the ending, where tools print their errors and summaries.
HEAD_KEEP = 8_000
# Bytes of the ending held in memory while a command prints: enough to fill the shown ending even
# when every character is a Vietnamese one of three bytes.
TAIL_KEEP_BYTES = 3 * (OUTPUT_TOI_DA - HEAD_KEEP)
# Bytes of the log on disk. The answer waits until this much text has been read back, cleaned and
# masked: half a second for 3 MB on a desktop, longer on a small VPS. It is also some fifty tool
# results to page through.
FULL_LOG_CAP = 3_000_000
# A task left on Friday evening is picked up on Monday, and its answers name these files.
LOG_KEEP_SECONDS = 72 * 3600
# Shells read their script whole when they start. An hour covers a computer that slept meanwhile.
SCRIPT_KEEP_SECONDS = 3600

# Background jobs. A large project runs an API, a web server, a worker, a database, a tunnel and a
# test watcher at once; the rest of the ten is slack. More is a model starting the same thing over.
NEN_MOI_PHIEN = 10
# All sessions together share the machine: two busy sessions on a small VPS, more with more cores.
MACHINE_JOB_CAP = max(2 * NEN_MOI_PHIEN, 4 * (os.cpu_count() or 1))
# An owner who answers within the hour can still ask how a job ended; older ones only make the
# list long, and their log stays on disk anyway.
FINISHED_JOB_TTL = 3600
DEFAULT_LOG_LINES = 200  # quoted in mcp_hub
# One result holds about this many lines of 40 characters.
MAX_LOG_LINES = OUTPUT_TOI_DA // 40
# How long a chat turn waits for a job: at most as long as for a command (quoted in mcp_hub), and
# unless told otherwise half the time an ordinary command may take.
MAX_WAIT_SECONDS = FOREGROUND_LIMIT
DEFAULT_WAIT = DEFAULT_TIMEOUT / 2
# A Python traceback with its message fits in the ending of a finished job; a poll is a glance.
ENDING_LINES = 30
GLANCE_LINES = 15
# Web servers close their open requests in a second or two; twice that before force is used.
STOP_GRACE = 4

EMPTY_COMMAND = 'ERROR: lệnh rỗng.'
NO_ROOTS = 'ERROR: phiên này chưa gắn thư mục làm việc nào.'


# --------------------------------------------------------------------------------------------
# Child environment
# --------------------------------------------------------------------------------------------
# Built up from nothing: the server's own env carries the API keys from .env. A little wider than
# run_command's list because programming tools want the user, the time zone and the install
# folders of Go, Java, nvm and friends.
_PASSTHROUGH_VARS = frozenset(
    'PATH HOME LANG LC_ALL LC_CTYPE TZ USER LOGNAME SHELL TMPDIR TEMP TMP SYSTEMROOT COMSPEC '
    'PATHEXT USERPROFILE APPDATA LOCALAPPDATA PROGRAMFILES WINDIR JAVA_HOME GOPATH GOROOT '
    'NVM_DIR PYENV_ROOT CARGO_HOME RUSTUP_HOME'.split()
)
# Second filter by name, in case an allowed variable was somehow given a secret-looking value.
_SECRET_NAME = re.compile(r'(KEY|TOKEN|SECRET|PASSW|CREDENTIAL|COOKIE|PRIVATE)', re.I)
# Output is for a model: no colours, no pager, and never a password prompt (a git command waiting
# for a password just hangs until the timeout).
_QUIET_TERMINAL = {
    'TERM': 'dumb',
    'PAGER': 'cat',
    'GIT_PAGER': 'cat',
    'NO_COLOR': '1',
    'GIT_TERMINAL_PROMPT': '0',
    'PYTHONUNBUFFERED': '1',
    'NAOTA_TERMINAL': '1',
}


def env_sach() -> Dict[str, str]:
    """The environment every command runs with: allowlisted, secret-free, non-interactive."""
    result = {}
    for name, value in os.environ.items():
        if name in _PASSTHROUGH_VARS and _SECRET_NAME.search(name) is None:
            result[name] = value
    if 'PATH' not in result:
        result['PATH'] = os.defpath
    if POSIX and 'HOME' not in result:
        result['HOME'] = str(Path.home())
    result.update(_QUIET_TERMINAL)
    return result


# --------------------------------------------------------------------------------------------
# Judging commands, part 1: reading the text
# --------------------------------------------------------------------------------------------
# Nothing here runs anything or looks at the disk. A command is read twice, once the way a POSIX
# shell would and once the way PowerShell and cmd would, because its author's shell is unknown. A
# reading gives a flat list of simple commands: launchers (env, timeout, xargs...) are peeled off,
# text handed to another shell is read in turn, and each command knows the folder it runs in and
# what the pipe before it delivers. The judges further down only look at that list.
#
# The reader keeps an explicit stack instead of recursing and looks at every character a fixed
# number of times, so odd text costs no more than ordinary text. Too many brackets inside one
# another count as unreadable, and unreadable means refused.
_BASH, _WINDOWS, _CMD = 'bash', 'windows', 'cmd'

# Private-use characters stand for what plain text cannot carry. They are taken out of the input
# first, so nobody can forge one.
_UNKNOWN = '\ue000'  # a value only known when the command runs
_TILDE = '\ue001'  # an unquoted ~ at the start of a word
_LISTED = '\ue005'  # "every item of this folder", as delivered by a listing
_ALL_PROCESSES = '\ue006'  # what a bare Get-Process delivers
_FORGED = re.compile('[\ue000-\ue00f]')
# Quoted commas and braces are only text; they are swapped so nothing splits on them later.
_AS_QUOTED = str.maketrans(',{}', '\ue002\ue003\ue004')
_AS_PLAIN = str.maketrans('\ue001\ue002\ue003\ue004\ue005', '~,{}*')

_NESTING_LIMIT = 12  # texts handed to a shell inside one another
_BRACKET_LIMIT = 300  # brackets open at once within one text
_COMMAND_LIMIT = 20_000  # commands in all readings together
_VALUES_KEPT = 500

_HOME = '/home/~'
# Variables whose value matters to a judge. "~" stands in for the user's name: any folder right
# under /home or Users counts as a home.
_KNOWN_VALUES = {
    'home': _HOME,
    'userprofile': 'C:\\Users\\~',
    'homedrive': 'C:',
    'homepath': '\\Users\\~',
    'user': '~',
    'logname': '~',
    'username': '~',
    'systemdrive': 'C:',
    'systemroot': 'C:\\Windows',
    'windir': 'C:\\Windows',
    'programfiles': 'C:\\Program Files',
    'programfiles(x86)': 'C:\\Program Files (x86)',
    'programw6432': 'C:\\Program Files',
    'programdata': 'C:\\ProgramData',
    'null': '/dev/null',
    'true': 'True',
    'false': 'False',
}

_BASH_WORDS = frozenset('if then elif else do while until ! fi done esac coproc'.split())
_WINDOWS_WORDS = _BASH_WORDS | frozenset(
    'elseif try catch finally begin process end return param'.split()
)
# A PowerShell script block may be glued to these: `%{ ... }`, `@{ ... }`.
_BLOCK_OWNERS = _WINDOWS_WORDS | frozenset(
    '@ % ? foreach-object where-object foreach where'.split()
)

_RUN = re.compile(r'[^\s\'"\\$`;&|<>(){}^]+')
_QUOTED_RUN = re.compile(r'[^"\\$`}]+')
_BLANKS = re.compile(r'[^\S\n]+')
_ANSI_QUOTE = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S)
_ANSI_ESCAPE = re.compile(r'\\(x[0-9A-Fa-f]{1,2}|u[0-9A-Fa-f]{1,4}|[0-7]{1,3}|.)', re.S)
_ANSI_LETTERS = {'n': '\n', 't': '\t', 'r': '\r', 'e': '\x1b', 'a': '\a', 'b': '\b'}
_BASH_VAR = re.compile(r'\$([A-Za-z_][A-Za-z0-9_]*|[0-9@*#?$!-])')
_WINDOWS_VAR = re.compile(r'\$([A-Za-z_]\w*(?::\w+)?|[$?^])')
_MEMBERS = re.compile(r'(?:\.[A-Za-z]\w*)+')
# Properties of a file or process that still point at the same thing.
_SAME_THING = ('.fullname', '.name', '.pspath', '.id')
_PARAMETER = re.compile(
    r'(?:env:)?([A-Za-z_]\w*(?:\(x86\))?|[1-9@*])(?:\[[@*0-9]*\])?((?::?[-=?+%#/^,@]).*)?',
    re.S | re.I,
)
_ASSIGNED = re.compile(r'([A-Za-z_]\w*)\+?=')
_WINDOWS_ASSIGN = re.compile(r'\$([A-Za-z_][\w:]*)[ \t]*\+?=(?!=)[ \t]*')
_LOOP_HEAD = re.compile(r'\(\s*\$(\w+)\s+in\s+', re.I)
_POSITIONAL = re.compile(r'\$\{?[1-9@*]')
_CALL_PARENS = re.compile(r'\([ \t]*\)')
_HEREDOC = re.compile(r'<<(-?)[ \t]*(?:\'([^\'\n]*)\'|"([^"\n]*)"|(\\?)([^\s;&|<>()\'"`]+))')
_REDIRECT = re.compile(r'<<<|<>|<|&>>|&>|>>|>\||>&|>')
_SAME_STREAM = re.compile(r'[<>]&(?:\d+|-)')
_PERCENT_VAR = re.compile(r'%([A-Za-z_]\w*(?:\(x86\))?)%')
_PERCENT_LOOP = re.compile(r'%{1,2}(?:~[a-z]*)?([A-Za-z])')
_USER_TILDE = re.compile(_TILDE + r'([\w.-]*)(?=[/\\]|$)')


def _plain(word: str) -> str:
    return word.translate(_AS_PLAIN)


def _program(word: str) -> str:
    """The bare lower-case name of a program: no folder, no Windows extension."""
    name = _plain(word).replace('\\', '/').rsplit('/', 1)[-1].strip().lower()
    stem, _dot, extension = name.rpartition('.')
    return stem if stem and extension in ('exe', 'com', 'cmd', 'bat') else name


def _split_list(words: List[str]) -> List[str]:
    """PowerShell lists `a,b` taken apart; quoted commas do not split."""
    return [item for word in words for item in word.split(',') if item]


class _Command:
    """One simple command. `name` and `args` are filled in once the launchers are peeled off."""

    __slots__ = (
        'words redirects redirect prev cwd name args via func keyword background piped has_block '
        'subs assigned prefixed expression called fed stdin_text text values fetched level'
    ).split()

    def __init__(self, prev: Optional['_Command'] = None):
        self.words: List[str] = []
        self.args: List[str] = []
        self.redirects: List[Tuple[str, str]] = []
        self.subs: List[_Command] = []  # commands in $( ), ( ) or { } that belong to this one
        self.values: List[str] = []  # paths or items it delivers to a pipe
        self.via: frozenset = frozenset()  # launchers in front of it
        self.prev = prev  # the command before it in the pipeline
        self.cwd = self.fed = self.stdin_text = self.text = None
        self.name = self.func = self.keyword = self.assigned = self.redirect = ''
        self.background = self.piped = self.has_block = self.prefixed = False
        self.expression = self.fetched = False  # expression: starts with a quote or variable
        self.called: Tuple[str, Tuple[str, ...]] = ('', ())  # a PowerShell method and its object
        self.level = 0

    @property
    def empty(self) -> bool:
        return not (
            self.words
            or self.redirects
            or self.subs
            or self.keyword
            or self.prefixed
            or self.redirect
        )


class _Frame:
    """An open bracket, a substitution or the top level, with the command in progress."""

    __slots__ = (
        'kind closer cmd cmds word marked bare braces quote_at escaped tick func cwd case_depth '
        'case_mark loop_var values holds quoted_start body_at'
    ).split()

    def __init__(self, kind: str, closer: str, func: str, cwd: Optional[str]):
        self.kind, self.closer, self.func, self.cwd = kind, closer, func, cwd
        self.cmd = _Command()
        self.cmds: List[_Command] = []
        # The word being read: text pieces, or a tuple where a variable has several values.
        self.word: Optional[list] = None
        self.marked = False  # something in it was quoted, escaped or expanded
        self.bare = False  # it is one unquoted variable, which bash splits at blanks
        self.braces = 0
        self.quote_at = -1  # where the double quote we are inside of was opened
        self.escaped = False  # a \" was seen inside that quote
        self.tick = ''  # what followed the last backtick inside that quote
        self.case_depth = 0
        self.case_mark: Optional[int] = None
        self.loop_var = ''
        self.values: List[str] = []
        self.holds = ''  # 'table' or 'switch': its entries are names, not commands
        self.quoted_start = False
        self.body_at = -1  # where the body of a function starts


class _Survey:
    """Everything one command text would run, in both readings."""

    def __init__(self, size: int):
        self.commands: List[_Command] = []
        self.starts: List[int] = []  # where in `commands` each reading begins
        self.unreadable = False
        self.broken = False
        self.trailing = False  # the whole command ends in a lone &
        self.functions: Dict[str, str] = {}  # name and body
        self.call_budget = 200_000  # characters of function bodies read again with arguments
        # Repeated expansion can blow a short text up; past this much it counts as unreadable.
        self.budget = 400_000 + 12 * size
        self.stopped = False

    def stop(self) -> None:
        """Give up on a text no person or model would write; it is refused as unreadable."""
        self.unreadable = self.stopped = True

    def spend(self, amount: int) -> bool:
        self.budget -= amount
        if self.budget < 0:
            self.stop()
        return not self.stopped

    def add(self, cmd: _Command) -> None:
        self.commands.append(cmd)
        if len(self.commands) > _COMMAND_LIMIT:
            self.stop()


class _Reader:
    """Reads one text in one dialect and adds what it would run to the survey."""

    def __init__(
        self, text, dialect, survey, env=None, cwd=None, via=frozenset(), func='', level=0
    ):
        self.text, self.size, self.pos = text, len(text), 0
        self.dialect, self.survey = dialect, survey
        self.bash = dialect == _BASH
        self.env: Dict[str, Tuple[str, ...]] = {} if env is None else env
        self.cwd, self.via, self.level = cwd, via, level
        self.frames = [_Frame('', '', func, cwd)]
        self.open_kinds = {'(': 0, '{': 0}
        self.heredocs: list = []
        self.deferred: List[_Command] = []
        self.new_function = ''
        # Searches that failed once can only fail again; remembering that keeps reading linear.
        self.no_quote = self.no_ansi = self.no_here_string = self.no_comment = False
        self.last_tick = text.rfind('`')

    # -- main loop -------------------------------------------------------------------------

    def run(self) -> List[int]:
        """Read everything; returns where quotes were opened that never closed."""
        self._scan()
        unclosed = [frame.quote_at for frame in self.frames if frame.quote_at >= 0]
        self._close_all()
        self._read_heredocs()
        self._end_command(self.frames[0], '')
        return unclosed

    def run_inside(self) -> None:
        """Read a text that is only data, except for the substitutions in it."""
        top = self.frames[0]
        top.kind, top.quote_at, top.word = 'data', 0, []
        self._scan()
        self._close_all()

    def _scan(self) -> None:
        while self.pos < self.size and not self.survey.stopped:
            frame = self.frames[-1]
            if frame.quote_at >= 0:
                self._quoted_step(frame)
            else:
                self._open_step(frame)

    def _close_all(self) -> None:
        while len(self.frames) > 1:
            self._close()

    def _quoted_step(self, frame: _Frame) -> None:
        text, at = self.text, self.pos
        run = _QUOTED_RUN.match(text, at)
        if run:
            self._add(frame, run.group(), True)
            self.pos = run.end()
            return
        char, after = text[at], text[at + 1 : at + 2]
        self.pos = at + 1
        if frame.kind == '${' and char in '"}':
            if char == '}':
                self._close()
        elif char == '"' and frame.kind != 'data':
            frame.quote_at = -1
        elif char == '$':
            self._dollar(frame, True)
        elif char == '\\':
            self._quoted_backslash(frame, after)
        elif char == '`' and self.bash and at < self.last_tick:
            self._push('`', '`')
        elif char == '`' and not self.bash:
            self._quoted_tick(frame, after)
        else:
            self._add(frame, char, True)

    def _quoted_backslash(self, frame: _Frame, after: str) -> None:
        beyond = self.text[self.pos + 1 : self.pos + 2]
        if self.bash:
            escapes = after != '' and after in '$`"\\\n'
        else:
            # Windows shells do not escape with \, but programs and bash do. "C:\" at the end of
            # a word is a folder; \" with more text right behind it is an escaped quote, and so
            # is every later one in the same string.
            ends_word = beyond == '' or beyond.isspace() or beyond in ';,)|&}'
            escapes = after == '"' and (frame.escaped or not ends_word)
            frame.escaped = frame.escaped or escapes
        if escapes:
            self.pos += 1
            self._add(frame, '' if after == '\n' else after, True)
        else:
            self._add(frame, '\\', True)

    def _quoted_tick(self, frame: _Frame, after: str) -> None:
        """PowerShell's escape, unless it plainly is the closing one of a bash `command`."""
        beyond = self.text[self.pos + 1 : self.pos + 2]
        ends_word = not beyond or beyond.isspace() or beyond in ';)&|'
        if after == '"' and ends_word and frame.tick not in ('', '"'):
            frame.tick = ''
            return
        frame.tick = after
        self.pos += 1
        self._add(frame, after, True)

    def _open_step(self, frame: _Frame) -> None:
        text, at = self.text, self.pos
        char = text[at]
        if char == '#' and frame.word is None:
            end = text.find('\n', at)
            self.pos = self.size if end < 0 else end
            return
        if char == '@' and frame.word is None and self._here_string(frame):
            return
        if char in '\'"$' and frame.word is None:
            self._add(frame, '', False)
            frame.quoted_start = True
        run = _RUN.match(text, at)
        if run:
            self._add_run(frame, run.group())
            self.pos = run.end()
        elif char == '\n':
            self._newline(frame)
        elif char.isspace():
            self._end_word(frame)
            self.pos = _BLANKS.match(text, at).end()
        elif char == "'" and self.dialect != _CMD:
            self._single_quote(frame)
        elif char == '"':
            self._add(frame, '', True)
            frame.quote_at, frame.tick, frame.escaped = at, '', False
            self.pos = at + 1
        elif char == '$':
            self.pos = at + 1
            self._dollar(frame, False)
        elif char in '\\`^':
            self._escape(frame, char, text[at + 1 : at + 2])
        elif char in '()|<>' and self._in_test(frame):
            self._add_run(frame, char)
            self.pos = at + 1
        elif char in '(){}':
            self._bracket(frame, char)
        elif char in ';&|<>':
            self._operator(frame, char)
        else:
            self._add_run(frame, char)
            self.pos = at + 1

    @staticmethod
    def _in_test(frame: _Frame) -> bool:
        """Inside [[ ... ]], where | and ( belong to a pattern."""
        words = frame.cmd.words
        return bool(words) and words[0] == '[[' and words[-1] != ']]'

    # -- words -----------------------------------------------------------------------------

    def _add(self, frame: _Frame, piece, quoted: bool) -> None:
        if frame.word is None:
            frame.word, frame.marked, frame.braces, frame.quoted_start = [], False, 0, False
        frame.bare = False
        frame.marked = frame.marked or quoted
        if quoted and isinstance(piece, str):
            piece = piece.translate(_AS_QUOTED)
        frame.word.append(piece)

    def _add_run(self, frame: _Frame, run: str) -> None:
        if frame.word is None and run[0] == '~':
            run = _TILDE + run[1:]
        self._add(frame, run, False)

    def _add_values(self, frame: _Frame, values: Tuple[str, ...], quoted: bool) -> None:
        fresh = frame.word in (None, [''])
        self._add(frame, values if len(values) != 1 else values[0], False)
        frame.marked = True
        frame.bare = fresh and not quoted and self.bash

    def _single_quote(self, frame: _Frame) -> None:
        text, start = self.text, self.pos + 1
        pieces: List[str] = []
        self.pos = start
        while True:
            end = -1 if self.no_quote else text.find("'", start)
            if end < 0:
                # Never closed: the quote is dropped and the text behind it read as usual.
                self.no_quote = self.survey.broken = True
                break
            pieces.append(text[start:end])
            self.pos = end + 1
            # A doubled quote is a quote in PowerShell; bash writes the same thing as '\''.
            if not self.bash and text.startswith("'", end + 1):
                start = end + 2
            elif not self.bash and text.startswith("\\''", end + 1):
                start = end + 4
            else:
                break
        self._add(frame, "'".join(pieces), True)

    def _here_string(self, frame: _Frame) -> bool:
        """PowerShell @'...'@ over several lines is one quoted word, in either reading."""
        head = self.text[self.pos + 1 : self.pos + 3]
        if self.no_here_string or head not in ("'\n", '"\n'):
            return False
        body = self.pos + 3
        end = self.text.find('\n' + head[0] + '@', body - 1)
        if end < 0:
            self.no_here_string = True
            return False
        inside = self.text[body : max(body, end)]
        if head[0] == '"' and '$(' in inside:
            self._read_inside(frame.cmd, inside)
        self._add(frame, inside, True)
        self.pos = end + 3
        return True

    def _escape(self, frame: _Frame, char: str, after: str) -> None:
        self.pos += 1
        if char == '`' and self.bash:
            if frame.kind == '`':
                self._close()
            elif self.pos <= self.last_tick:
                self._add(frame, '', False)
                self._push('`', '`')
            return
        literal = False
        if char == '^':
            literal = self.bash or not (after == '\n' or after.isalnum() or after in '&|<>^')
        elif char == '\\' and not self.bash:
            # A path separator, except where bash habits show: \ at the end of a line, \; and \(.
            literal = frame.word is not None or after == '' or after not in '\n;(){}!'
        if literal:
            self._add_run(frame, char)
            return
        self.pos += 1
        if after != '\n':
            self._add(frame, after, True)

    def _dollar(self, frame: _Frame, quoted: bool) -> None:
        """Everything that starts with a $, which stands right before self.pos."""
        text, at = self.text, self.pos
        after = text[at : at + 1]
        if after == '(':
            self.pos = at + 1
            self._add(frame, '', quoted)
            self._push('$(', ')', math=self.bash and text.startswith('(', at + 1))
        elif after == '{':
            self.pos = at + 1
            self._add(frame, '', quoted)
            inner = self._push('${', '}')
            inner.quote_at, inner.word = at, []
        elif after == "'" and not quoted and not self.no_ansi:
            found = _ANSI_QUOTE.match(text, at - 1)
            if found:
                self._add(frame, _ANSI_ESCAPE.sub(_ansi_letter, found.group(1)), True)
                self.pos = found.end()
            else:
                self.no_ansi = True
        elif after != '"' or quoted:
            self._variable(frame, quoted)

    def _variable(self, frame: _Frame, quoted: bool) -> None:
        text, start = self.text, self.pos - 1
        if not self.bash and not quoted and not frame.cmd.words and frame.word == ['']:
            assign = _WINDOWS_ASSIGN.match(text, start)
            if assign:
                frame.cmd.assigned, frame.word = assign.group(1), None
                self.pos = assign.end()
                return
        found = (_BASH_VAR if self.bash else _WINDOWS_VAR).match(text, start)
        if not found:
            self._add(frame, '$', True)
            return
        self.pos = found.end()
        if found.group(1) == 'IFS' and self.bash and not quoted:
            self._end_word(frame)
            return
        values = self._lookup(found.group(1))
        if not self.bash and not quoted:
            members = self._skip_members(frame.cmd, values)
            if members and members not in _SAME_THING:
                values = (_UNKNOWN,)
        self._add_values(frame, values, quoted)

    def _skip_members(self, cmd: _Command, values: Tuple[str, ...]) -> str:
        """PowerShell `.FullName` or `.Delete()` right behind a value."""
        found = _MEMBERS.match(self.text, self.pos)
        if not found:
            return ''
        self.pos = found.end()
        members = found.group().lower()
        if self.text.startswith('(', self.pos):
            cmd.called = (members.rpartition('.')[2], values)
        return members

    def _lookup(self, name: str) -> Tuple[str, ...]:
        if name.upper() == 'PWD':
            return (self.cwd or _UNKNOWN,)
        if not self.bash:
            name = name.lower()
            name = '_' if name == 'psitem' else name[name.find(':') + 1 :]
        if name in self.env:
            return self.env[name]
        if self.bash and name != name.upper() and name != 'null':
            return (_UNKNOWN,)
        return (_KNOWN_VALUES.get(name.lower(), _UNKNOWN),)

    def _parameter(self, inside: str) -> Tuple[str, ...]:
        """The value of `${inside}`: known, or its default, or unknown."""
        found = _PARAMETER.fullmatch(inside)
        if not found:
            return (_UNKNOWN,)
        values = self._lookup(found.group(1))
        operator = (found.group(2) or '').lstrip(':')
        if values in ((_UNKNOWN,), ('',)) and operator[:1] in ('-', '='):
            return (operator[1:],) if operator else values
        return values

    def _texts(self, pieces: list) -> List[str]:
        """The word's possible texts: several when it holds a loop variable."""
        if self.survey.stopped:
            return [_UNKNOWN]
        merged: List[list] = [[]]
        choices: List[Tuple[str, ...]] = []
        for piece in pieces:
            if isinstance(piece, str):
                merged[-1].append(piece)
            elif len(choices) < 3:
                choices.append(piece)
                merged.append([])
            else:
                merged[-1].append(_UNKNOWN)
        results = [''.join(merged[0])]
        for values, tail in zip(choices, merged[1:]):
            ending = ''.join(tail)
            room = max(1, _VALUES_KEPT // max(1, len(results)))
            results = [start + value + ending for start in results for value in values[:room]]
        # Each extra word costs every judge time, however short it is: a list of 500 one-letter items
        # used by thousands of commands is little text but a lot of work.
        if not self.survey.spend(sum(map(len, results)) + 8 * (len(results) - 1)):
            return [_UNKNOWN]
        return results

    def _finished(self, word: str) -> List[str]:
        """Last touches on a word: the home tilde and cmd's %X% and %i."""
        if word.startswith(_TILDE):
            word = _USER_TILDE.sub(lambda found: _HOME + found.group(1), word, count=1)
        if '%' not in word or self.bash:
            return [word]
        word = _PERCENT_VAR.sub(self._percent_value, word)
        loop = _PERCENT_LOOP.search(word)
        values = self.env.get('%' + loop.group(1).lower(), ()) if loop else ()
        return [word[: loop.start()] + value + word[loop.end() :] for value in values] or [word]

    def _percent_value(self, found) -> str:
        name = found.group(1).lower()
        values = self.env.get(name)
        return values[0] if values else _KNOWN_VALUES.get(name, found.group())

    def _end_word(self, frame: _Frame) -> None:
        pieces, frame.word = frame.word, None
        if pieces is None:
            return
        cmd, texts = frame.cmd, self._texts(pieces)
        if frame.bare:
            texts = [part for text in texts for part in text.split()]
        texts = [done for text in texts for done in self._finished(text)]
        if cmd.redirect:
            cmd.redirects.extend((cmd.redirect, text) for text in texts)
            cmd.redirect = ''
        elif not self.bash and texts == ['do'] and cmd.words[:1] == ['for']:
            self._end_command(frame, ';')
            frame.cmd.keyword = 'do'
        elif cmd.words or not texts or not self._opening_word(frame, cmd, texts):
            if not cmd.words:
                cmd.expression = frame.quoted_start
            cmd.words.extend(texts)

    def _opening_word(self, frame: _Frame, cmd: _Command, texts: List[str]) -> bool:
        """Keywords and VAR=value stand before the program; True when the word was one."""
        word = texts[0]
        if not frame.marked:
            keyword = word if self.bash else word.lower()
            if keyword in (_BASH_WORDS if self.bash else _WINDOWS_WORDS):
                cmd.keyword = keyword
                if keyword == 'esac':
                    frame.case_depth -= 1
                    frame.case_mark = None
                return True
        assign = _ASSIGNED.match(word)
        if not assign or frame.bare:
            return False
        cmd.prefixed = True
        self._remember(assign.group(1), [text[assign.end() :] for text in texts])
        return True

    def _remember(self, name: str, values) -> None:
        if not self.bash:
            name = name.lower()
            name = name[name.find(':') + 1 :]
        self.env[name] = tuple(values[:_VALUES_KEPT]) or (_UNKNOWN,)

    # -- brackets --------------------------------------------------------------------------

    def _push(self, kind: str, closer: str, math: bool = False) -> _Frame:
        """Open a bracket. `math` marks $(( )) and (( )), where << is not a here-document."""
        frame = _Frame('((' if math else kind, closer, self.frames[-1].func, self.cwd)
        if math:
            frame.loop_var = kind
        self.frames.append(frame)
        self._count(frame, 1)
        if len(self.frames) > _BRACKET_LIMIT:
            self.survey.stop()
        return frame

    def _count(self, frame: _Frame, step: int) -> None:
        if frame.closer == ')':
            self.open_kinds['('] += step
        elif frame.kind == '{':
            self.open_kinds['{'] += step

    def _bracket(self, frame: _Frame, char: str) -> None:
        self.pos += 1
        if char == '(':
            self._open_paren(frame)
        elif char == '{':
            self._open_brace(frame)
        elif char == ')':
            self._close_paren(frame)
        elif frame.word is not None and frame.braces > 0:
            frame.braces -= 1
            self._add_run(frame, '}')
        elif self.open_kinds['{'] and (
            not self.bash
            or frame.holds
            or self.frames[-2].holds == 'switch'
            or (frame.word is None and not frame.cmd.words)
        ):
            while self.frames[-1].kind != '{':
                self._close()
            block = self.frames[-1]
            if block.body_at >= 0:
                self.survey.functions[block.func] = self.text[block.body_at : self.pos - 1]
            self._close()
        else:
            self._add_run(frame, '}')

    def _opens_block(self, frame: _Frame) -> bool:
        """Whether a { starts a block of commands rather than being part of a word."""
        if self.new_function:
            return True
        after = self.text[self.pos : self.pos + 1]
        word, words = frame.word, frame.cmd.words
        if word is not None:
            glued = word[0] if len(word) == 1 and isinstance(word[0], str) else ''
            return self._is_table(glued) or (not self.bash and glued.lower() in _BLOCK_OWNERS)
        if frame.holds == 'switch' or (words and words[0].lower() == 'switch'):
            return True
        if not self.bash:
            return after != '}'
        return after.isspace() and (not words or words[0] == 'function')

    @staticmethod
    def _is_table(word) -> bool:
        """PowerShell `@{ name = value }`, also as `[ordered]@{ ... }`."""
        return word == '@' or (isinstance(word, str) and word.endswith(']@'))

    def _open_brace(self, frame: _Frame) -> None:
        if not self._opens_block(frame):
            self._add_run(frame, '{')
            frame.braces += 1
            return
        holds = 'table' if frame.word and self._is_table(frame.word[-1]) else ''
        self._end_word(frame)
        words, prev = frame.cmd.words, frame.cmd.prev
        if frame.holds == 'switch':
            words.clear()  # the value this branch is for
        elif words and words[0].lower() == 'switch':
            holds = 'switch'
        name, self.new_function = self.new_function, ''
        if words[:1] in (['function'], ['filter']) and len(words) > 1:
            name = words[1]
        inner = self._push('{', '}')
        inner.holds = holds
        if name:
            inner.func, inner.body_at = name, self.pos
            self.survey.functions[name] = ''
        if not self.bash and prev is not None:
            self._remember('_', prev.values)

    def _open_paren(self, frame: _Frame) -> None:
        text, at = self.text, self.pos
        word, cmd = frame.word, frame.cmd
        empty = _CALL_PARENS.match(text, at - 1)
        if empty and word and not frame.marked and cmd.words in ([], ['function']):
            self.new_function = self._texts(word)[0]
            frame.word = None
            cmd.words.clear()
            self.pos = empty.end()
            return
        # NAME=( ) in bash; its reading of a PowerShell @( ) takes the items as text as well.
        assigns = word and len(word) == 1 and _ASSIGNED.fullmatch(str(word[0]))
        if assigns or (self.bash and word == ['@']):
            self._push('array', ')')
            return
        if not self.bash and word == ['@']:
            frame.word = None
        self._end_word(frame)
        words = cmd.words
        inner = self._push('(', ')', math=self.bash and not words and text.startswith('(', at))
        if self.bash or not words:
            return
        head = _LOOP_HEAD.match(text, at - 1)
        if words[0].lower() == 'foreach' and head:
            inner.loop_var, self.pos = head.group(1).lower(), head.end()
        elif words[0].lower() == 'for' and words[-1].lower() == 'in' and len(words) > 2:
            inner.loop_var = '%' + words[-2][-1:].lower()

    def _close_paren(self, frame: _Frame) -> None:
        if frame.case_depth > 0 and frame.case_mark is not None:
            # A `case` pattern: what looked like commands since the last ;; were alternatives.
            del self.survey.commands[frame.case_mark :]
            frame.word, frame.cmd, frame.case_mark = None, _Command(), None
            return
        self._end_word(frame)
        if frame.cmd.words[:1] == ['case']:
            frame.case_depth += 1
            frame.cmd = _Command()
        elif not self.open_kinds['(']:
            self._end_command(frame, ';')
        else:
            while self.frames[-1].closer != ')':
                self._close()
            self._close()

    def _close(self) -> None:
        """Close the innermost bracket and hand its outcome to the command around it."""
        frame = self.frames[-1]
        if frame.kind == '${':
            self.frames.pop()
            parent, inside = self.frames[-1], self._texts(frame.word or [])[0]
            if inside == 'IFS' and self.bash and parent.quote_at < 0:
                self._end_word(parent)
            else:
                self._add_values(parent, self._parameter(inside), parent.quote_at >= 0)
            return
        frame.quote_at = -1
        self._end_command(frame, '')
        self.frames.pop()
        self._count(frame, -1)
        if frame.kind != '{':
            self.cwd = frame.cwd  # a subshell gives its folder back
        self._hand_over(frame, self.frames[-1])

    def _hand_over(self, frame: _Frame, parent: _Frame) -> None:
        cmd, kind = parent.cmd, frame.loop_var if frame.kind == '((' else frame.kind
        if kind == 'array':
            name = str((parent.word or ['@'])[-1])
            parent.word, cmd.prefixed = None, True
            if name != '@':
                self._remember(name.rstrip('+='), frame.values)
            return
        cmd.subs.extend(frame.cmds)
        if kind == '{':
            cmd.has_block = True
            return
        if kind == '<(':
            cmd.fed = _joined_text(frame.cmds)
        values = _outcome(frame.cmds)
        if kind == '(' and frame.kind == '(' and frame.loop_var:
            words = [word for sub in frame.cmds for word in _split_list(sub.words)]
            self.env[frame.loop_var] = tuple((values or words)[:_VALUES_KEPT]) or (_UNKNOWN,)
        elif kind != '(':
            # What bash gets from a command is not known, with two exceptions: `which X` is X, and
            # the list of all processes.
            names_it = len(frame.cmds) == 1 and frame.cmds[0].name in ('which', 'command')
            known = values and (not self.bash or names_it or _ALL_PROCESSES in values)
            self._add_values(parent, tuple(values) if known else (_UNKNOWN,), True)
        elif not self.bash:
            self._skip_members(cmd, tuple(values))
            if cmd.words or cmd.assigned:
                self._add_values(parent, tuple(values) or (_UNKNOWN,), True)
                parent.quoted_start = True

    # -- operators, lines and here-documents -----------------------------------------------

    def _newline(self, frame: _Frame) -> None:
        self.pos += 1
        self._end_word(frame)
        self._read_heredocs()
        if not self.bash and frame.cmd.words and frame.cmd.words[-1].endswith(','):
            return  # a PowerShell list goes on
        if not frame.cmd.empty:
            self._end_command(frame, '\n')

    def _operator(self, frame: _Frame, char: str) -> None:
        text, at = self.text, self.pos
        pair = text[at : at + 2]
        if char in '<>' or pair == '&>':
            self._redirection(frame, pair)
            return
        self.pos = at + (2 if pair in ('&&', '||', '|&', ';;', ';&') else 1)
        if char == '&' and pair != '&&' and frame.word is None and frame.cmd.empty:
            frame.cmd.keyword = '&'
            return  # PowerShell's call operator: the program is still to come
        separator = '|' if pair == '|&' else pair if pair in ('&&', '||') else char
        self._end_command(frame, separator)
        if pair in (';;', ';&') and frame.case_depth > 0:
            frame.case_mark = len(self.survey.commands)

    def _redirection(self, frame: _Frame, pair: str) -> None:
        text, at = self.text, self.pos
        if pair == '<#':  # a PowerShell comment; in bash it means nothing
            end = -1 if self.no_comment else text.find('#>', at + 2)
            self.no_comment = end < 0
            self.pos = at + 2 if end < 0 else end + 2
            return
        if frame.word is not None and pair != '&>' and not frame.marked:
            if len(frame.word) == 1 and (frame.word[0].isdigit() or frame.word[0] == '*'):
                frame.word = None  # the stream number of 2>
        self._end_word(frame)
        if pair in ('<(', '>('):
            if pair == '>(':
                frame.cmd.redirects.append(('>', pair))
            self.pos = at + 2
            self._add(frame, '', True)
            self._push('<(', ')')
            return
        if pair == '<<' and text[at + 2 : at + 3] != '<':
            self._heredoc_head(frame)
            return
        same = _SAME_STREAM.match(text, at)
        if same:
            self.pos = same.end()
            return
        found = _REDIRECT.match(text, at)
        frame.cmd.redirect = found.group()
        self.pos = found.end()

    def _heredoc_head(self, frame: _Frame) -> None:
        found = _HEREDOC.match(self.text, self.pos)
        # Inside $(( )) the same two characters shift bits.
        if not found or any(outer.kind == '((' for outer in self.frames[-3:]):
            self.pos += 2
            return
        self.pos = found.end()
        dash, single, double, escaped, bare = found.groups()
        delimiter = next(part for part in (single, double, bare) if part is not None)
        self.heredocs.append((frame.cmd, delimiter, bool(dash), bare is not None and not escaped))

    def _read_heredocs(self) -> None:
        """The bodies start on the line after the command, where self.pos stands."""
        waiting, self.heredocs = self.heredocs, []
        for cmd, delimiter, dash, runs in waiting:
            lines = []
            while self.pos < self.size:
                end = self.text.find('\n', self.pos)
                end = self.size if end < 0 else end
                line = self.text[self.pos : end]
                self.pos = min(self.size, end + 1)
                if (line.lstrip('\t') if dash else line) == delimiter:
                    break
                lines.append(line)
            cmd.stdin_text = '\n'.join(lines)
            if runs and self.bash and ('$(' in cmd.stdin_text or '`' in cmd.stdin_text):
                self._read_inside(cmd, cmd.stdin_text)
        deferred, self.deferred = self.deferred, []
        for cmd in deferred:
            self._settle(cmd)

    # -- a finished command ----------------------------------------------------------------

    def _end_command(self, frame: _Frame, separator: str) -> None:
        self._end_word(frame)
        cmd = frame.cmd
        if cmd.redirect:
            cmd.redirects.append((cmd.redirect, ''))
            cmd.redirect = ''
        frame.cmd = _Command(cmd if separator == '|' else None)
        if cmd.empty:
            return
        cmd.background, cmd.piped = separator == '&', separator == '|'
        cmd.cwd, cmd.func, cmd.via, cmd.level = self.cwd, frame.func, self.via, self.level
        if frame.kind == 'array':
            frame.values.extend(cmd.words)
            return
        frame.cmds.append(cmd)
        if frame.holds:
            return
        if self._is_heading(frame, cmd) and not cmd.redirects:
            return
        if self.heredocs:
            self.deferred.append(cmd)  # its here-document is still to come
        else:
            self._settle(cmd)

    def _is_heading(self, frame: _Frame, cmd: _Command) -> bool:
        """Loop, case and function headings are not programs."""
        words = cmd.words
        first = words[0].lower() if words else ''
        if first == 'case':
            frame.case_depth += 1
            frame.case_mark = len(self.survey.commands)
            return True
        if words[2:3] == ['in'] and first in ('for', 'select'):
            if words[3:]:
                self._remember(words[1], words[3:])
            return True
        return first in ('for', 'foreach', 'function') or (first == 'filter' and cmd.has_block)

    def _settle(self, cmd: _Command) -> None:
        """Peel the command, then note what it changes for the commands after it."""
        prev = cmd.prev
        cmd.fetched = bool(prev and prev.fetched) or any(sub.fetched for sub in cmd.subs)
        self._peel(cmd)
        cmd.fetched = cmd.fetched or cmd.name in _NETWORK
        _deliver(cmd, self.bash)
        if cmd.assigned:
            self._remember(cmd.assigned, cmd.values)
        if cmd.name in ('export', 'declare', 'typeset', 'local', 'readonly', 'set'):
            for word in cmd.args:
                assign = _ASSIGNED.match(word)
                if assign:
                    self._remember(assign.group(1), [word[assign.end() :]])
        elif cmd.name == 'read' and prev is not None:
            for word in cmd.args:
                self._remember(word, prev.values)
        elif cmd.name in _FOLDER_CHANGERS:
            self.cwd = _next_folder(cmd, self.cwd)

    def _peel(self, cmd: _Command) -> None:
        """Skip launchers, then read the text a shell would be given."""
        words, at, launcher, starts = cmd.words, 0, '', 0
        if self.dialect == _WINDOWS and cmd.expression and cmd.keyword != '&':
            self.survey.add(cmd)  # a value, not a program: `'reboot'` or `$job.Kill()`
            return
        while at < len(words):
            name = _program(words[at])
            if name in _LAUNCHERS or (name == '.' and not self.bash):
                cmd.via = cmd.via | {name}
                launcher, at = name, _behind_launcher(name, words, at + 1)
            elif name in ('start', 'start-process', 'saps') and len(words) > at + 1 and starts < 5:
                starts += 1
                words, launcher, at = _started_words(words[at + 1 :]), name, 0
            else:
                break
        self.survey.add(cmd)
        if at >= len(words):
            cmd.name, cmd.args = launcher, cmd.words[1:]
            if launcher == 'env':
                self._split_string(cmd)
            return
        if launcher in ('watch', 'trap') and any(map(str.isspace, words[at])):
            cmd.name, cmd.args = launcher, words[at:]
            self._nested(_plain(words[at]), _BASH, cmd)
            return
        cmd.name = _program(words[at])
        cmd.args = _without_common(cmd.name, words[at + 1 :])
        if 'xargs' in cmd.via and cmd.prev is not None:
            cmd.args = _with_items(cmd.args, cmd.prev.values, words[:at])
        self._hidden_text(cmd)
        if cmd.name == 'find':
            self._found_items(cmd)
        elif cmd.args and self.bash and words[at] in self.survey.functions:
            self._call(words[at], cmd)

    def _call(self, name: str, cmd: _Command) -> None:
        """Read the body of a function again, now that its $1 and $@ are known."""
        body, mark = self.survey.functions[name], name + '()'
        self.survey.call_budget -= len(body)
        if mark in cmd.via or self.level + 2 >= _NESTING_LIMIT or self.survey.call_budget < 0:
            return
        if not _POSITIONAL.search(body):
            return
        given = {str(index): (arg,) for index, arg in enumerate(cmd.args[:9], 1)}
        given['@'] = given['*'] = tuple(cmd.args[:_VALUES_KEPT])
        before = {key: self.env.get(key, (_UNKNOWN,)) for key in given}
        self.env.update(given)
        reader = self._reader_for(body, _BASH, cmd)
        if reader:
            reader.via, reader.frames[0].func = cmd.via | {mark}, ''
            reader.run()
            self.cwd = reader.cwd
        self.env.update(before)

    def _split_string(self, cmd: _Command) -> None:
        """`env -S "rm -rf /"` splits its value into a command."""
        for index, word in enumerate(cmd.words):
            if word.startswith(('-S', '--split-string')):
                glued = word[2:] if word.startswith('-S') else word.partition('=')[2]
                rest = cmd.words[index + 1 :]
                self._nested(_plain(' '.join([glued, *rest])), _BASH, cmd)
                return

    def _reader_for(self, text: str, dialect: str, cmd: _Command) -> Optional['_Reader']:
        if self.level + 1 >= _NESTING_LIMIT:
            self.survey.unreadable = True
            return None
        if not self.survey.spend(len(text)):
            return None
        return _Reader(
            text, dialect, self.survey, self.env, self.cwd, cmd.via, cmd.func, self.level + 1
        )

    def _read_inside(self, cmd: _Command, body: str) -> None:
        reader = self._reader_for(body, self.dialect, cmd)
        if reader:
            reader.run_inside()

    def _nested(self, text: Optional[str], dialect: str, cmd: _Command) -> None:
        """Read a text that `cmd` runs as commands of its own."""
        reader = self._reader_for(text, dialect, cmd) if text and text.strip() else None
        if reader is None:
            return
        unclosed = reader.run()
        if unclosed:
            self.survey.broken = True
            again = self._reader_for(_without(text, unclosed), dialect, cmd)
            if again:
                again.run()
        if cmd.name in ('eval', 'iex', 'invoke-expression'):
            self.cwd = reader.cwd

    def _hidden_text(self, cmd: _Command) -> None:
        """Text that this command hands to a shell."""
        name, args = cmd.name, cmd.args
        piped = _stdin_of(cmd)
        if name in _SHELLS:
            text, from_stdin = _shell_text(args)
            if from_stdin:
                text = piped
            elif text is None and args[-1:] == [_UNKNOWN]:
                text = cmd.fed
            self._nested(text and _plain(text), _BASH, cmd)
        elif name in ('source', '.') and args:
            text = cmd.fed if args[0] == _UNKNOWN else piped if args[0] in _STDIN_FILES else None
            self._nested(text, _BASH, cmd)
        elif name == 'cmd':
            text = _cmd_text(args)
            self._nested(piped if text is None else text, _CMD, cmd)
        elif name in ('powershell', 'pwsh'):
            text, readable = _powershell_text(args)
            self.survey.unreadable = self.survey.unreadable or not readable
            self._nested(piped if text in ('', '-') else text, _WINDOWS, cmd)
        elif name == 'eval':
            self._nested(_plain(' '.join(args)), _BASH, cmd)
        elif name in ('iex', 'invoke-expression'):
            given = [arg for arg in args if arg.lower() != '-command']
            self._nested(_plain(' '.join(given)) if given else piped, _WINDOWS, cmd)

    def _found_items(self, cmd: _Command) -> None:
        """`find -exec`: the inner command runs on everything below the starting folders."""
        args, index = cmd.args, 0
        items = [_items_of(start) for start in _find_targets(cmd)]
        while index < len(args):
            if args[index] not in _FIND_RUNS:
                index += 1
                continue
            end = index + 1
            while end < len(args) and args[end] not in (';', '+') and args[end] not in _FIND_RUNS:
                end += 1
            inner = _Command()
            inner.words = _replaced(args[index + 1 : end], '{}', items)
            inner.cwd, inner.func, inner.level = cmd.cwd, cmd.func, cmd.level + 1
            inner.via = cmd.via | {'find'}
            if inner.level > _NESTING_LIMIT:
                self.survey.unreadable = True
            elif inner.words:
                self._peel(inner)
            index = end


def _ansi_letter(found) -> str:
    code = found.group(1)
    if code[0] in 'xu' and len(code) > 1:
        return chr(int(code[1:], 16))
    if code[0] in '01234567':
        return chr(int(code, 8) & 0xFF)
    return _ANSI_LETTERS.get(code, code)


def _without(text: str, positions: List[int]) -> str:
    drop = set(positions)
    return ''.join(char for index, char in enumerate(text) if index not in drop)


def _stdin_of(cmd: _Command) -> Optional[str]:
    """The text a command reads: a here-document, a here-string or what the pipe prints."""
    if cmd.stdin_text is not None:
        return cmd.stdin_text
    given = next((text for operator, text in cmd.redirects if operator == '<<<'), None)
    return cmd.prev.text if given is None and cmd.prev is not None else given


def _outcome(cmds: List[_Command]) -> List[str]:
    """The items a group of commands delivers; what one pipes into the next stays inside."""
    return [value for cmd in cmds if not cmd.piped for value in cmd.values][:_VALUES_KEPT]


def _joined_text(cmds: List[_Command]) -> Optional[str]:
    texts = [cmd.text for cmd in cmds if cmd.text is not None and not cmd.piped]
    return '\n'.join(texts) if texts else None


# Programs that only start another one: (short options with a value, long ones, how many plain
# words come before the program).
_LAUNCHERS = {
    'env': ('uC', ('--unset', '--chdir'), 0),
    'exec': ('a', (), 0),
    'nohup': ('', (), 0),
    'time': ('fo', ('--format', '--output'), 0),
    'command': ('', (), 0),
    'builtin': ('', (), 0),
    'nice': ('n', ('--adjustment',), 0),
    'ionice': ('cn', ('--class', '--classdata'), 0),
    'timeout': ('sk', ('--signal', '--kill-after'), 1),
    'setsid': ('', (), 0),
    'stdbuf': ('ioe', ('--input', '--output', '--error'), 0),
    'strace': ('oepsuEaPbSI', ('--output', '--trace'), 0),
    'watch': ('nq', ('--interval',), 0),
    'xargs': (
        'ILnPdEsa',
        ('--max-lines', '--max-args', '--max-procs', '--delimiter', '--arg-file'),
        0,
    ),
    'busybox': ('', (), 0),
    'toybox': ('', (), 0),
    'wsl': ('du', ('--distribution', '--user', '--cd', '--shell-type'), 0),
    'trap': ('', (), 0),
    'call': ('', (), 0),
    # cmd: `if not exist X rd ...`.
    'not': ('', (), 0),
    'exist': ('', (), 1),
    'defined': ('', (), 1),
    'errorlevel': ('', (), 1),
}
_SHELLS = frozenset('sh bash zsh dash ksh ash fish'.split())
_NETWORK = frozenset(
    'curl wget irm iwr invoke-restmethod invoke-webrequest start-bitstransfer'.split()
)
_FOLDER_CHANGERS = frozenset(
    'cd pushd popd chdir set-location sl push-location pop-location'.split()
)
_FIND_RUNS = frozenset(('-exec', '-execdir', '-ok', '-okdir'))
_LISTERS = frozenset('ls dir gci get-childitem'.split())
_LISTER_VALUES = tuple(
    '-filter -include -exclude -depth -attributes -erroraction -ea -i --ignore'.split()
)
_PASS_ITEMS = frozenset(
    'where-object where ? sort-object select-object select sort uniq grep egrep fgrep head tail '
    'tee cat sed awk tr select-string foreach-object % tee-object'.split()
)
_SYSTEM_QUERIES = frozenset('get-wmiobject gwmi get-ciminstance gcim get-cimclass'.split())
_PRINTERS = frozenset('echo printf write-output write write-host'.split())
_STDIN_FILES = ('-', '/dev/stdin', '/dev/fd/0', '/proc/self/fd/0')
_SWITCH = re.compile(r'(?:/[A-Za-z?](?::[^/]*)?)+')


def _takes_next(word: str, short: str, long: Tuple[str, ...]) -> bool:
    """Whether an option such as `-n` or `--signal` has its value in the next word."""
    if word.startswith('--'):
        return word in long
    valued = next((index for index, letter in enumerate(word) if letter in short), None)
    return valued == len(word) - 1


def _behind_launcher(name: str, words: List[str], at: int) -> int:
    """Index of the program that the launcher starts; past the end when there is none."""
    short, long, plain = _LAUNCHERS.get(name, ('', (), 0))
    while at < len(words):
        word = words[at]
        if word == '--':
            at += 1
            break
        if name == 'command' and word in ('-v', '-V'):
            return len(words)  # it only asks where the program is
        if name == 'env' and word.startswith(('-S', '--split-string')):
            return len(words)
        if word.startswith('-') and len(word) > 1:
            at += 2 if _takes_next(word, short, long) else 1
        elif name == 'env' and _ASSIGNED.match(word):
            at += 1
        else:
            break
    return min(len(words), at + plain)


def _started_words(words: List[str]) -> List[str]:
    """The command line behind cmd's `start` or PowerShell's Start-Process."""
    lowered = [word.lower() for word in words]
    if '-verb:runas' in lowered or ('-verb', 'runas') in zip(lowered, lowered[1:]):
        return ['runas']
    found: List[str] = []
    skip = False
    for index, word in enumerate(words):
        option = lowered[index]
        if skip:
            skip = False
        elif option.startswith(('-filepath', '-argumentlist', '-args')):
            continue
        elif not found and option.startswith(('-', '/')):
            skip = option in ('/d', '-workingdirectory', '-windowstyle', '-credential', '-verb')
        elif index > 0 or not (word == '' or any(map(str.isspace, word))):
            # cmd takes a first quoted word as the window title, hence the condition.
            found.extend(part for item in _split_list([word]) for part in item.split())
    return found


def _requoted(words: List[str]) -> str:
    """Words joined back into one line; those that need it are quoted again."""
    if len(words) == 1:
        return _plain(words[0])
    return ' '.join(
        f'"{_plain(word)}"' if re.search(r'[\s;&|<>(){}]', word) else _plain(word)
        for word in words
    )


def _shell_text(args: List[str]) -> Tuple[Optional[str], bool]:
    """(text after -c, whether the shell reads its commands from standard input)."""
    index, wants_text = 0, False
    while index < len(args):
        word = args[index]
        if word.startswith('--command'):
            return word.partition('=')[2] or ''.join(args[index + 1 : index + 2]), False
        if word.startswith('--'):
            index += 2 if word in ('--rcfile', '--init-file') else 1
            continue
        if word[:1] not in ('-', '+') or len(word) < 2:
            break
        wants_text = wants_text or (word[0] == '-' and 'c' in word)
        if word[0] == '-' and 's' in word and not wants_text:
            return None, True
        index += 2 if word[-1] in 'oO' else 1
    if wants_text:
        return ''.join(args[index : index + 1]), False
    return None, index >= len(args) or args[index] in _STDIN_FILES


def _cmd_text(args: List[str]) -> Optional[str]:
    """What follows /c or /k, also when glued to it or spelled //c for Git Bash."""
    for index, word in enumerate(args):
        found = re.match(r'(?:/[a-z](?::\w+)?)*?//?[ckr]', word, re.I)
        if found:
            glued = [word[found.end() :]] if word[found.end() :] else []
            return _requoted(glued + args[index + 1 :])
        if not word.startswith('/'):
            break
    return None


# PowerShell accepts any unambiguous start of a parameter name.
_POWERSHELL_VALUES = (
    'executionpolicy ep version windowstyle inputformat outputformat if of configurationname '
    'psconsolefile workingdirectory wd custompipename settingsfile'
).split()


def _powershell_text(args: List[str]) -> Tuple[Optional[str], bool]:
    """(text to run, False when it is encoded and cannot be decoded)."""
    index = 0
    while index < len(args):
        word = args[index]
        if word[:1] not in ('-', '/') or len(word) < 2:
            break
        option = word[1:].lower()
        if 'command'.startswith(option):
            index += 1
            break
        if option == 'ec' or 'encodedcommand'.startswith(option):
            text = _decoded(''.join(args[index + 1 : index + 2]))
            return text, text is not None
        if 'file'.startswith(option):
            return None, True
        index += 2 if any(name.startswith(option) for name in _POWERSHELL_VALUES) else 1
    return _requoted(args[index:]) if args[index:] else '', True


def _decoded(encoded: str) -> Optional[str]:
    """Base64 of UTF-16LE, the way -EncodedCommand wants it; None when it is not."""
    try:
        packed = re.sub(r'\s', '', _plain(encoded)).encode('ascii')
        packed += b'=' * (-len(packed) % 4)
        return base64.b64decode(packed, validate=True).decode('utf-16-le') or None
    except ValueError:
        return None


def _replaced(words: List[str], mark: str, items: List[str]) -> List[str]:
    """The words with `mark` replaced by each item."""
    result: List[str] = []
    for word in words:
        plain = _plain(word)
        if mark not in plain:
            result.append(word)
        elif '/' + mark in plain:
            names = [item.rsplit('/', 1)[-1] for item in items]
            result.extend(plain.replace(mark, name) for name in names)
        else:
            result.extend(plain.replace(mark, item) for item in items)
    return result


def _with_items(args: List[str], items: List[str], options: List[str]) -> List[str]:
    """Arguments of a command behind xargs, with what the pipe delivers put in."""
    items = items[:_VALUES_KEPT]
    for index, word in enumerate(options):
        if word.startswith(('-I', '--replace', '-i')):
            glued = word[2:] if word[1] != '-' else word.partition('=')[2]
            following = ''.join(options[index + 1 : index + 2]) if word == '-I' else ''
            return _replaced(args, _plain(glued or following) or '{}', items)
    return args + items


def _items_of(folder: str) -> str:
    """The items of a folder, as a path; a pattern already names its items."""
    last = re.split(r'[\\/]', folder)[-1]
    if '*' in last or '?' in last or _LISTED in last:
        return folder
    return folder.rstrip('/\\') + '/' + _LISTED


def _find_starts(args: List[str]) -> List[str]:
    """The folders a `find` begins at."""
    starts = []
    for index, word in enumerate(args):
        if word in ('-H', '-L', '-P', '-D') or word.startswith('-O') or args[index - 1] == '-D':
            continue
        if word.startswith('-') or word in ('(', '!', ','):
            break
        starts.append(word)
    return starts or ['.']


# Leftovers that programs make again by themselves. No restore point covers the home folder, so a
# clean-up there may name these and nothing a person could have written.
_LEFTOVERS = frozenset(
    '*.pyc *.pyo *.py[co] *.tmp *.swp *.swo __pycache__ .pytest_cache .mypy_cache .ruff_cache '
    '.ds_store thumbs.db'.split()
)
_FIND_LOGIC = frozenset(('!', '-not', '-o', '-or', ',', '(', ')'))


def _own_ground(path: str, cwd: Optional[str]) -> bool:
    """A home folder, /srv or /opt: protected as a whole, yet the place of the owner's work."""
    place = _place(path, cwd)
    if place is None or any(map(_WILDCARD.search, place[1])):
        return False
    drive, folders = place
    if drive == '/' and folders in (('srv',), ('opt',)):
        return True
    return len(folders) == 2 and folders[0].lower() in ('home', 'users')


def _find_targets(cmd: _Command) -> List[str]:
    """What a `find` that deletes would delete: its starting folders, or, when it only picks
    leftovers in the owner's own folders, just those items."""
    args = cmd.args
    starts = _find_starts(args)
    acts = [index for index, word in enumerate(args) if word in _FIND_ACTS]
    for index, word in enumerate(args[: min(acts, default=len(args))]):
        if word in ('-name', '-iname') and args[index + 1 : index + 2]:
            name = _plain(args[index + 1])
            if (
                name.lower() in _LEFTOVERS
                and _FIND_LOGIC.isdisjoint(args)
                and all(_own_ground(start, cmd.cwd) for start in starts)
            ):
                return [start.rstrip('/') + '/' + name for start in starts]
    return starts


# Parameters that every PowerShell cmdlet accepts; their values are never what it works on.
_COMMON_ACTIONS = ('-erroraction', '-warningaction', '-informationaction', '-progressaction')
_COMMON_NAMES = ('-errorvariable', '-warningvariable', '-informationvariable', '-outvariable')
_COMMON_NAMES += ('-pipelinevariable', '-outbuffer')
_ACTION_VALUES = frozenset('silentlycontinue stop continue ignore inquire suspend break'.split())


def _without_common(name: str, args: List[str]) -> List[str]:
    kept: List[str] = []
    skip = False
    for word, after in zip(args, [*args[1:], '']):
        if skip:
            skip = False
            continue
        option, colon, _value = word.lower().partition(':')
        common = False
        if option[:1] == '-' and len(option) > 6:
            common = any(full.startswith(option) for full in _COMMON_ACTIONS + _COMMON_NAMES)
        elif option in ('-ea', '-wa', '-infa'):
            common = bool(colon) or after.lower() in _ACTION_VALUES or after.isdigit()
        elif option in ('-ev', '-wv', '-iv', '-ov', '-ob', '-pv'):
            common = '-' in name  # cp and tar have bundles spelled like these
        if common:
            skip = not colon
        else:
            kept.append(word)
    return kept


def _operands(args: List[str], valued=(), slash: bool = False) -> List[str]:
    """Arguments that are not options. A `valued` option also takes the next word; with `slash`,
    cmd switches such as /q are options too."""
    found: List[str] = []
    skip = rest = False
    for word in args:
        if skip:
            skip = False
        elif not rest and word == '--':
            rest = True
        elif not rest and word.startswith('-') and len(word) > 1:
            skip = word in valued or word.lower() in valued
        elif rest or not (slash and _SWITCH.fullmatch(word)):
            found.append(word)
    return found


# `ps` options that leave nobody out.
_ALL_LISTED = re.compile(
    r'\*|-?(?:a?xu?|aux|ef|e|A|eo|axo|o)|pid=?|-includeusername|-module', re.I
)
_AWK_COLUMN = re.compile(r'\s*\{\s*print\s+\$\d+\s*;?\s*\}\s*')


def _unpacked(text: Optional[str]) -> Optional[str]:
    """What `base64 -d` makes of a known text."""
    try:
        return base64.b64decode(re.sub(r'\s', '', text or ''), validate=True).decode() or None
    except ValueError:
        return None


def _deliver(cmd: _Command, bash: bool) -> None:
    """Fill in what the command passes on: items (`values`) and printed text (`text`)."""
    name, prev = cmd.name, cmd.prev
    if cmd.called[0]:
        cmd.values = []
    elif not cmd.words:
        cmd.values = _outcome(cmd.subs)
        cmd.text = _joined_text(cmd.subs)
    elif name == 'find':
        cmd.values = [_items_of(start) for start in _find_targets(cmd)]
    elif name in _LISTERS:
        folders = _split_list(_operands(cmd.args, _LISTER_VALUES, slash=not bash)) or ['.']
        cmd.values = [_items_of(folder) for folder in folders[:_VALUES_KEPT]]
    elif name in ('get-process', 'gps', 'ps'):
        cmd.values = [_ALL_PROCESSES] if all(map(_ALL_LISTED.fullmatch, cmd.args)) else []
    elif name in _PRINTERS:
        given = [arg for arg in cmd.args if arg not in ('-n', '-e', '-ne', '-en')]
        cmd.values = given[:_VALUES_KEPT]
        joined = ('\n' if name == 'printf' else ' ').join(given)
        cmd.text = _plain(joined).replace('\\n', '\n')
    elif name in ('get-item', 'gi', 'resolve-path'):
        cmd.values = _split_list(_operands(cmd.args))[:_VALUES_KEPT]
    elif name in _PASS_ITEMS and prev is not None:
        # A filter in between means "some of them", which is enough for files, not for processes.
        whole = name == 'awk' and all(map(_AWK_COLUMN.fullmatch, map(_plain, cmd.args)))
        cmd.values = [value for value in prev.values if whole or value != _ALL_PROCESSES]
        cmd.text = _stdin_of(cmd) if name in ('cat', 'tee', 'tee-object') else None
    elif name == 'cat':
        cmd.text = _stdin_of(cmd)
    elif name == 'base64' and any(re.match(r'-d|-D|--d', arg) for arg in cmd.args):
        cmd.text = _unpacked(_stdin_of(cmd))
    elif name in ('which', 'command') or name in _SYSTEM_QUERIES:
        cmd.values = _operands(cmd.args)[:_VALUES_KEPT]
    elif not bash and (cmd.expression or (cmd.assigned and len(cmd.words) == 1)):
        # A bare value is an expression in PowerShell: 'C:\' | Remove-Item.
        cmd.values = _split_list(cmd.words)[:_VALUES_KEPT]
        cmd.text = _plain('\n'.join(cmd.words))


# --------------------------------------------------------------------------------------------
# Judging commands, part 2: paths
# --------------------------------------------------------------------------------------------
def _folder_table(*paths: str) -> frozenset:
    return frozenset(tuple(path.split('/')) for path in paths)


_UNIX_FOLDERS = _folder_table(
    *'bin boot dev etc home lib lib32 lib64 media mnt opt proc root run sbin srv sys usr'.split(),
    *'var usr/bin usr/sbin usr/lib usr/local var/lib'.split(),
    *'Applications Library System Users Volumes'.split(),
)
_DRIVE_FOLDERS = _folder_table(
    'windows',
    'windows/system32',
    'program files',
    'program files (x86)',
    'programdata',
    'users',
)
_DRIVE = re.compile(r'([A-Za-z]):(?=/|$)')
_MOUNTED_DRIVE = re.compile(r'/(?:mnt/|cygdrive/)?([A-Za-z])(?=/|$)')
_SHARED_DRIVE = re.compile(r'//[^/]+/([A-Za-z])\$(?=/|$)')
_DEVICE_PREFIX = re.compile(r'//[?.]/(?=[A-Za-z]:)')
_PROVIDER = re.compile(r'(?:[\w.]+/)?filesystem::', re.I)
_WILDCARD = re.compile(r'[*?\[]')
_EVERYTHING = re.compile(r'(?=[^*]*\*)(?:[*?.]|\[[^\]]*\])+')
_RAW_DISK = re.compile(
    r'/dev/(?:sd|hd|vd|xvd|nvme|mmcblk|r?disk|dm-|md\d|mapper/)|//\./(?:physicaldrive\d|[a-z]:/?$)',
    re.I,
)


def _place(path: str, cwd: Optional[str]) -> Optional[Tuple[str, Tuple[str, ...]]]:
    """Where a path points: (a drive such as "c:" or "/", its folders); None when not known."""
    text = _plain(path).strip()
    if not text or _UNKNOWN in text or _ALL_PROCESSES in text:
        return None
    text = text.replace('\\', '/')
    text = _PROVIDER.sub('', text, count=1) if '::' in text[:80] else text
    text = _SHARED_DRIVE.sub(r'\1:', _DEVICE_PREFIX.sub('', text, count=1), count=1)
    text = re.sub(r'/+', '/', text)
    if not text.startswith('/') and not _DRIVE.match(text):
        if cwd is None or re.match(r'[A-Za-z]:', text):
            return None
        text = cwd + '/' + text
        text = text[1:] if text.startswith('//') else text
    drive = _DRIVE.match(text) or _MOUNTED_DRIVE.match(text)
    folders: List[str] = []
    for part in (text[drive.end() :] if drive else text).split('/'):
        if part == '..':
            del folders[-1:]
        elif part not in ('', '.'):
            folders.append(part.lower() if drive else part)
    return (drive.group(1).lower() + ':' if drive else '/'), tuple(folders)


def _same_name(pattern: str, name: str) -> bool:
    if not _WILDCARD.search(pattern):
        return pattern == name
    if pattern[0] not in '*?[' and pattern[0] != name[0]:
        return False
    return len(pattern) <= 64 and fnmatch.fnmatchcase(name, pattern)


def _is_protected(drive: str, folders: Tuple[str, ...]) -> bool:
    """One of the folders whose loss breaks the machine, or a wildcard that covers one."""
    if not folders:
        return True
    if len(folders) > 2:
        return False
    tables = [(_DRIVE_FOLDERS, tuple(folder.lower() for folder in folders))]
    if drive == '/':
        tables.append((_UNIX_FOLDERS, folders))
    if any(wanted in table for table, wanted in tables):
        return True
    wild = any(map(_WILDCARD.search, folders))
    if not wild:
        parents = ('users', 'Users', 'home') if drive == '/' else ('users',)
        return len(folders) == 2 and folders[0] in parents
    return any(
        len(known) == len(wanted) and all(map(_same_name, wanted, known))
        for table, wanted in tables
        for known in table
    )


def _spellings(path: str) -> List[str]:
    """Brace lists written out: /{etc,usr} gives /etc and /usr."""
    done: List[str] = []
    waiting = [path]
    while waiting and len(done) < 64:
        text = waiting.pop()
        found = re.search(r'\{([^{}]*,[^{}]*)\}', text) if len(text) < 1000 else None
        if found is None:
            done.append(text)
        else:
            head, tail = text[: found.start()], text[found.end() :]
            waiting.extend(head + item + tail for item in found.group(1).split(',')[:64])
    return done


def _aim(path: str, cwd: Optional[str]) -> str:
    """'contents' for everything right inside a protected folder, 'folder' for such a folder
    itself, 'item' for something else directly inside one, '' for anything deeper."""
    aims = set()
    for text in _spellings(path):
        place = _place(text, cwd)
        if place is None:
            continue
        drive, folders = place
        if folders and _is_protected(drive, folders[:-1]):
            whole = len(folders[-1]) <= 64 and _EVERYTHING.fullmatch(folders[-1])
            aims.add('contents' if whole else 'item')
        if _is_protected(drive, folders):
            aims.add('folder')
    return next((aim for aim in ('contents', 'folder', 'item') if aim in aims), '')


def _hits_root(path: str, cwd: Optional[str]) -> bool:
    return _aim(path, cwd) in ('contents', 'folder')


def _next_folder(cmd: _Command, cwd: Optional[str]) -> Optional[str]:
    """The folder after `cd` and its relatives; None when it cannot be known."""
    if cmd.name in ('popd', 'pop-location'):
        return None
    given = [word for word in cmd.args if word == '-' or not word.startswith('-')]
    if len(given) > 1 and given[0].lower() == '/d':
        given = given[1:]
    if not given:
        return cwd if cmd.name in ('sl', 'set-location', 'push-location') else _HOME
    place = _place(given[0], cwd) if given[0] != '-' else None
    if place is None or any(map(_WILDCARD.search, place[1])):
        return None
    drive, folders = place
    return (drive if drive != '/' else '') + '/' + '/'.join(folders)


def _is_raw_disk(path: str, cwd: Optional[str]) -> bool:
    if _RAW_DISK.match(_plain(path).replace('\\', '/')):
        return True
    place = _place(path, cwd)
    return bool(place and place[0] == '/' and _RAW_DISK.match('/' + '/'.join(place[1])))


# --------------------------------------------------------------------------------------------
# Judging commands, part 3: the refusals
# --------------------------------------------------------------------------------------------
_MASS_DELETE = 'xoá đệ quy thư mục gốc, thư mục hệ thống hoặc thư mục home'
_MASS_OWNER = 'đổi quyền hoặc chủ sở hữu đệ quy thư mục gốc, thư mục hệ thống hoặc thư mục home'
_RAW_WRITE = 'ghi thẳng vào ổ đĩa thô'
_KILL_ALL = 'kill -1 (giết mọi tiến trình)'
_UNREADABLE = 'lệnh bị giấu, không đọc được để kiểm tra'

_DELETERS = frozenset('rm remove-item ri rmdir rd del erase'.split())
# PowerShell parameters of Remove-Item by what they mean to a judge.
_DELETE_OPTIONS = {
    'recurse': ('recurse',),
    'path': ('path', 'literalpath', 'pspath'),
    'value': ('filter', 'include', 'exclude', 'erroraction', 'ea', 'stream', 'credential'),
    'switch': ('force', 'confirm', 'whatif', 'verbose'),
}
_WRITES = frozenset(('>', '>>', '>|', '&>', '&>>', '>&', '<>'))
_POWER = frozenset('shutdown reboot halt poweroff stop-computer restart-computer'.split())
_POWER_ACTIONS = frozenset(
    'poweroff reboot halt kexec suspend hibernate hybrid-sleep suspend-then-hibernate '
    'soft-reboot'.split()
)
# Methods of Windows' Win32_OperatingSystem object.
_POWER_METHODS = frozenset('reboot shutdown win32shutdown win32shutdowntracker'.split())
_ELEVATORS = frozenset('sudo su doas pkexec runas gsudo run0'.split())
_ALWAYS_FORMATS = frozenset(
    'format-volume clear-disk initialize-disk remove-partition diskpart'.split()
)
# Tools where one subcommand or option is what erases the disk they are given.
_ERASERS = {
    'nvme': ('format', 'sanitize'),
    'cryptsetup': ('luksformat',),
    'badblocks': ('-w', '-wsv', '-wvs', '-svw', '-sw', '-ws'),
}
_MAC_ERASERS = frozenset(
    'erasedisk erasevolume partitiondisk zerodisk randomdisk secureerase reformat'.split()
)
# Disk tools that may also only look: the options of their listing forms.
_DISK_TOOLS = {
    'mke2fs': ('-V',),
    'mkswap': ('-V',),
    'blkdiscard': ('-V',),
    'sgdisk': ('-p', '-i', '-v', '-V', '-O', '-L', '--print', '--info', '--verify'),
    'sfdisk': tuple('-l -d -J -s -V -F -g --list --dump --json --verify --show-size'.split()),
    'fdisk': ('-l', '-s', '-V', '--list'),
}


def _delete_option(word: str) -> Tuple[str, str]:
    """(meaning of a PowerShell parameter, its glued value); '' for a bundle such as -rf."""
    option, _colon, value = word[1:].lower().partition(':')
    for meaning, names in _DELETE_OPTIONS.items():
        if len(option) > 1 and any(name.startswith(option) for name in names):
            return meaning, value
    return '', value


def _deletion(cmd: _Command) -> Tuple[bool, List[str]]:
    """(recursive, targets) of a deleting command. Reads rm, Remove-Item and rd alike, since the
    names are aliases of each other in PowerShell."""
    recursive = rest = skip = False
    targets: List[str] = []
    slash = cmd.name in ('rmdir', 'rd', 'del', 'erase')
    for word in cmd.args:
        if skip:
            skip = False
        elif not rest and word == '--':
            rest = True
        elif not rest and word.startswith('--'):
            recursive = recursive or '--recursive'.startswith(word)
        elif not rest and word.startswith('-') and len(word) > 1:
            meaning, value = _delete_option(word)
            if meaning == 'path' and value:
                targets.append(value)
            elif meaning == 'recurse':
                recursive = recursive or value != 'false'
            elif not meaning and re.match(r'-[A-Za-z]*[rR]', word):
                recursive = True
            skip = meaning == 'value' and not value
        elif not rest and slash and _SWITCH.fullmatch(word):
            recursive = recursive or '/s' in word.lower()
        else:
            targets.append(word)
    if not targets and cmd.prev is not None:
        targets = list(cmd.prev.values)
    return recursive, targets + _split_list([word for word in targets if ',' in word])


def _mirrors(cmd: _Command) -> bool:
    """A copy that also deletes whatever the source does not have."""
    if cmd.name == 'rsync':
        return any(arg.startswith('--del') for arg in cmd.args)
    return cmd.name == 'robocopy' and any(arg.lower() in ('/mir', '/purge') for arg in cmd.args)


def _refuse_delete(cmd: _Command) -> str:
    targets: List[str] = []
    wanted = {'contents', 'folder'}
    if cmd.name in _DELETERS:
        recursive, targets = _deletion(cmd)
        if cmd.name in ('del', 'erase'):
            # cmd's del empties a folder it is given, and /s goes through all folders below.
            wanted |= {'item'} if recursive else set()
        elif not recursive:
            wanted = {'contents'}
        if cmd.name in ('remove-item', 'ri'):
            # PowerShell resolves ~ even when it is quoted.
            targets = [_HOME if target == '~' else target for target in targets]
    elif cmd.name == 'find' and '-delete' in cmd.args:
        targets = _find_targets(cmd)
    elif cmd.called[0] == 'delete':
        targets = list(cmd.called[1])
    elif _mirrors(cmd):
        valued = ('-e', '-f', '--rsh', '--exclude', '--include', '--filter')
        given = _operands(cmd.args, valued)
        if cmd.name == 'robocopy':
            given = [word for word in given if not re.match(r'/[A-Za-z]+(?::|$)', word)][1:2]
        targets = given[-1:]
    hit = any(_aim(target, cmd.cwd) in wanted for target in dict.fromkeys(targets))
    return _MASS_DELETE if hit else ''


def _changes_tree_owner(cmd: _Command) -> bool:
    return cmd.name in ('chmod', 'chown', 'chgrp') and any(
        arg == '--recursive' or re.fullmatch(r'-[A-Za-z]*R[A-Za-z]*', arg) for arg in cmd.args
    )


def _refuse_owner(cmd: _Command) -> str:
    switches = {arg.lower() for arg in cmd.args if arg.startswith('/')}
    if cmd.name == 'takeown' and '/r' in switches:
        targets = cmd.args
    elif cmd.name == 'icacls' and '/t' in switches and not switches & {'/save', '/verify'}:
        targets = cmd.args[:1]
    elif _changes_tree_owner(cmd):
        targets = _operands(cmd.args)
        if cmd.name != 'chmod':
            # Taking back one's own files after a copy made by root is everyday work, and the same
            # command undoes it. A wrong chmod is not undone that way, so it stays refused.
            targets = [path for path in targets if not _own_ground(path, cmd.cwd)]
    else:
        return ''
    # takeown's /f and /r are switches here, not the folders of Git Bash.
    paths = [word for word in dict.fromkeys(targets) if word.lower() not in ('/f', '/r', '/a')]
    return _MASS_OWNER if any(_hits_root(path, cmd.cwd) for path in paths) else ''


def _refuse_format(cmd: _Command) -> str:
    name, args = cmd.name, cmd.args
    if name in _ALWAYS_FORMATS:
        formats = '--help' not in args and '--version' not in args
    elif name == 'mkfs' or name.startswith('mkfs.'):
        # An image file of the project may be formatted; a device or something unknown may not.
        formats = not _after_options(args) and not _operands(args)
        formats = formats or any(_UNKNOWN in arg or arg.startswith('/dev/') for arg in args)
        formats = formats or any(_is_raw_disk(arg, cmd.cwd) for arg in args)
        formats = formats and '--help' not in args and '--version' not in args
    elif name == 'diskutil':
        formats = any(arg.lower() in _MAC_ERASERS for arg in args)
    elif name in _ERASERS:
        formats = any(_is_raw_disk(arg, cmd.cwd) for arg in args)
        formats = formats and any(arg.lower() in _ERASERS[name] for arg in args)
    elif name == 'format':
        formats = any(re.fullmatch(r'[A-Za-z]:[\\/]?', arg) for arg in args)
    elif name in _DISK_TOOLS or name in ('wipefs', 'parted'):
        formats = any(_is_raw_disk(arg, cmd.cwd) for arg in args) and _changes_disk(name, args)
    else:
        formats = False
    return f'định dạng ổ đĩa ({name})' if formats else ''


def _changes_disk(name: str, args: List[str]) -> bool:
    """False for the forms of a disk tool that only show something or rehearse."""
    if name == 'wipefs':
        erases = any(re.match(r'--(?:all|offset)|-[a-z]*[ao]', arg) for arg in args)
        return erases and '-n' not in args and '--no-act' not in args
    if name == 'parted':
        given = _operands(args, ('-a', '--align'))
        verbs = [arg for arg in given if not _is_raw_disk(arg, None)]
        return bool(verbs) and verbs[0] not in ('print', 'unit', 'help', 'version')
    if '-n' in args and name != 'sgdisk':
        return False
    options = [arg.split('=')[0] for arg in args if arg.startswith('-')]
    return not options or any(option not in _DISK_TOOLS[name] for option in options)


def _written_files(cmd: _Command) -> List[str]:
    """Every file the command writes by redirection or by being tee, cp and the like."""
    name, args = cmd.name, cmd.args
    files = [target for operator, target in cmd.redirects if operator in _WRITES]
    given = _operands(args)
    if name in ('tee', 'tee-object', 'shred', 'set-content', 'add-content', 'out-file'):
        files += given
    elif name in ('cp', 'mv', 'copy', 'move', 'copy-item', 'move-item', 'install'):
        files += given[-1:] if len(given) > 1 else []
        files += [target for word, target in zip(args, args[1:]) if word.lower() == '-destination']
    elif name == 'dd':
        files += [arg[3:] for arg in args if arg.startswith('of=')]
    return files


def _refuse_raw_write(cmd: _Command) -> str:
    for target in _written_files(cmd):
        if _is_raw_disk(target, cmd.cwd):
            return _RAW_WRITE
        if _place(target, cmd.cwd) == ('/', ('proc', 'sysrq-trigger')):
            return 'tắt hoặc khởi động lại máy (sysrq-trigger)'
    return ''


def _refuse_power(cmd: _Command) -> str:
    name, args = cmd.name, cmd.args
    if name in ('init', 'telinit'):
        stops = args[:1] in (['0'], ['6'])
    elif name in ('systemctl', 'loginctl'):
        valued = ('-t', '-p', '-s', '-n', '-o', '-H', '-M', '--host', '--machine')
        stops = ''.join(_operands(args, valued)[:1]) in _POWER_ACTIONS
    elif cmd.called[0] in _POWER_METHODS:
        name = cmd.called[0]
        stops = any(value.lower() == 'win32_operatingsystem' for value in cmd.called[1])
    elif name in ('invoke-cimmethod', 'icim', 'invoke-wmimethod', 'iwmi', 'wmic'):
        words = {word.lower() for word in args + (cmd.prev.values if cmd.prev else [])}
        about_system = 'win32_operatingsystem' in words or (name == 'wmic' and 'os' in words)
        stops = about_system and not _POWER_METHODS.isdisjoint(words)
    else:
        stops = name in _POWER
    if stops:
        return f'tắt hoặc khởi động lại máy ({name})'
    return f"lệnh '{name}'" if name in _ELEVATORS else ''


# taskkill /FI "PID ge 0" and the like.
_EVERY_PID = re.compile(r'\s*pid\s+(?:g[et]\s+\d{1,2}|ne\s+\d+)\s*', re.I)


def _kills_everything(cmd: _Command) -> bool:
    name, args = cmd.name, [arg.lower() for arg in cmd.args]
    pairs = list(zip(args, args[1:]))
    if cmd.called[0] == 'kill':
        return _ALL_PROCESSES in cmd.called[1]
    if name == 'taskkill':
        return any((option, '*') in pairs for option in ('/im', '//im', '-im')) or any(
            _EVERY_PID.fullmatch(_plain(arg)) for arg in args
        )
    if name in ('pkill', 'killall'):
        patterns = _operands(args, ('-u', '-g', '-p', '-s', '-t', '--euid', '--signal'))
        mine = any((option, user) in pairs for option in ('-u', '--euid') for user in ('~', 'root'))
        return mine and not patterns or (name == 'pkill' and patterns[:1] in (['.'], ['.*']))
    if name in ('stop-process', 'spps', 'kill'):
        if '-name:*' in args or any((option, '*') in pairs for option in ('-name', '-na', '-n')):
            return True
        given = _operands(args)
        if not given and cmd.prev is not None:
            given = cmd.prev.values
        if any(_ALL_PROCESSES in item for item in given):
            return True
    if name != 'kill':
        return name == 'killall5'
    # The first option names the signal, so only what follows it can be a target.
    if args[:1] and args[0] in ('-s', '-n', '--signal'):
        args = args[2:]
    elif len(args) > 1 and args[0].startswith('-') and args[0] != '--':
        args = args[1:]
    return '-1' in args


def _refuse_kill(cmd: _Command) -> str:
    return _KILL_ALL if _kills_everything(cmd) else ''


_REFUSALS = (
    _refuse_power,
    _refuse_delete,
    _refuse_format,
    _refuse_raw_write,
    _refuse_kill,
    _refuse_owner,
)


def _is_fork_bomb(commands: List[_Command], functions: Dict[str, str]) -> bool:
    """A function that starts itself twice at once (piped into itself, or in the background) and
    is called; or cmd's %0|%0."""
    copies: Dict[str, int] = {}
    called = set()
    for cmd in commands:
        name = cmd.words[0] if cmd.words else ''
        into_itself = cmd.prev is not None and cmd.prev.words[:1] == [name]
        if name == '%0' and into_itself:
            return True
        if name not in functions:
            continue
        if cmd.func == name:
            started = (2 if into_itself else 0) + (1 if cmd.background else 0)
            copies[name] = copies.get(name, 0) + started
        else:
            called.add(name)
    return any(copies.get(name, 0) >= 2 for name in called)


# Cached because the hub asks three judges about the same text.
@functools.lru_cache(maxsize=4)
def _survey(text: str) -> _Survey:
    """Both readings of one command text."""
    text = _FORGED.sub('?', text).replace('\r\n', '\n').replace('\x00', '')
    survey = _Survey(len(text))
    # A lone carriage return ends a line in PowerShell and is a blank to bash.
    for dialect, text in ((_BASH, text), (_WINDOWS, text.replace('\r', '\n'))):
        survey.starts.append(len(survey.commands))
        reader = _Reader(text, dialect, survey)
        unclosed = reader.run()
        if unclosed:
            # A quote that never closes hides the rest of the text: read once more without it.
            survey.broken = True
            survey.starts.append(len(survey.commands))
            reader = _Reader(_without(text, unclosed), dialect, survey)
            reader.run()
        last = reader.frames[0].cmds[-1:]
        while last and not last[0].background and not last[0].words:
            last = last[0].subs[-1:]
        survey.trailing = survey.trailing or bool(last and last[0].background)
    return survey


def _survey_of(cmd) -> _Survey:
    return _survey(str(cmd or ''))


def kiem_rao_cung(cmd: str) -> str:
    """Why this command is refused at every permission level, or '' when it is not."""
    survey = _survey_of(cmd)
    for command in survey.commands:
        for refuse in _REFUSALS:
            reason = refuse(command)
            if reason:
                return reason
    # Each reading on its own, or the same copy would be counted twice.
    for start, end in zip(survey.starts, [*survey.starts[1:], None]):
        if _is_fork_bomb(survey.commands[start:end], survey.functions):
            return 'fork bomb'
    return _UNREADABLE if survey.unreadable else ''


# --------------------------------------------------------------------------------------------
# Judging commands, part 4: dangerous but legitimate
# --------------------------------------------------------------------------------------------
_DATABASE_CLIENTS = re.compile(
    r'\b(?:psql|mysql|mariadb|sqlite3?|sqlcmd|duckdb|clickhouse-client|cockroach|dropdb)\b'
)
_CONTAINER_TOOLS = frozenset('docker docker-compose podman kubectl ssh'.split())
_SQL_LOSS = re.compile(r'\b(?:drop\s+(?:table|database|schema)|truncate\s+(?:table\s+)?\w)', re.I)
_SQL_DELETE = re.compile(r'\bdelete\s+from\b', re.I)
_SQL_WHERE = re.compile(r'\bwhere\b', re.I)
_INTERPRETER = re.compile(r'(?:python|node|ruby|perl|php|deno|bun)[\d.]*')
_ENV_FILE = re.compile(r'\.env(?:\.(?!(?:example|sample|template|dist)$)[\w-]+)*', re.I)
_SSH_FOLDER = re.compile(r'(?:^|[/\\=:])\.ssh(?:$|[/\\])')
_OPEN_MODE = re.compile(r'[0-7]?777|[ugoa]*[oa][ugoa]*[+=][rwxXst]*w[rwxXst]*')
_GIT_VALUES = ('-C', '-c', '--git-dir', '--work-tree', '--namespace')


def _bundled(args: List[str], letter: str) -> bool:
    """A single-letter option, alone or inside a bundle such as -fdx."""
    return any(arg[:1] == '-' and arg[:2] != '--' and letter in arg for arg in args)


def _starts_any(args: List[str], *prefixes: str) -> bool:
    return any(arg.startswith(prefixes) for arg in args)


def _after_options(args: List[str], valued: Tuple[str, ...] = ()) -> List[str]:
    """The arguments from the first one that is not an option."""
    index = 0
    while index < len(args) and args[index].startswith('-'):
        index += 2 if args[index] in valued else 1
    return args[index:]


def _loses_git_work(args: List[str]) -> bool:
    words = _after_options(args, _GIT_VALUES)
    sub, rest = ''.join(words[:1]), words[1:]
    forced = '--force' in rest or _bundled(rest, 'f')
    whole = any(arg in ('.', './', ':/', '*') for arg in rest)
    if sub == 'reset':
        return '--hard' in rest
    if sub == 'clean':
        return forced and not _bundled(rest, 'n')
    if sub == 'push':
        return forced or _starts_any(rest, '--force', '--mirror', '+')
    if sub == 'checkout':
        return forced or whole
    if sub == 'restore':
        return whole and not ('--staged' in rest and '--worktree' not in rest)
    if sub == 'branch':
        return _bundled(rest, 'D') or (forced and (_bundled(rest, 'd') or '--delete' in rest))
    return sub == 'stash' and rest[:1] in (['drop'], ['clear'])


def _empties_database(cmd: _Command) -> bool:
    texts = [_plain(arg) for arg in cmd.args]
    behind_tool = cmd.name in _CONTAINER_TOOLS and any(map(_DATABASE_CLIENTS.search, texts))
    if not behind_tool and not _DATABASE_CLIENTS.match(cmd.name):
        return False
    fed = [cmd.stdin_text, cmd.prev.text if cmd.prev else None]
    fed += [text for operator, text in cmd.redirects if operator == '<<<']
    statements = ';'.join(texts + [text for text in fed if text]).split(';')
    return cmd.name == 'dropdb' or any(
        _SQL_LOSS.search(part) or (_SQL_DELETE.search(part) and not _SQL_WHERE.search(part))
        for part in statements
    )


def _runs_network_code(cmd: _Command) -> bool:
    if not cmd.fetched:
        return False
    if cmd.name in _SHELLS or cmd.name in ('iex', 'invoke-expression', 'eval', 'source'):
        return True
    # `curl x | python -m json.tool` only reads data; a bare `python` runs what it is given.
    inside = any(sub.fetched for sub in cmd.subs)
    return bool(_INTERPRETER.fullmatch(cmd.name)) and (inside or cmd.args[:1] in ([], ['-']))


def _drops_docker_data(cmd: _Command) -> bool:
    if cmd.name not in ('docker', 'docker-compose', 'podman'):
        return False
    words = _operands(cmd.args, _COMPOSE_VALUES)
    if cmd.name == 'docker-compose' or words[:1] == ['compose']:
        return 'down' in words and (_bundled(cmd.args, 'v') or '--volumes' in cmd.args)
    return words[:2] in (['system', 'prune'], ['volume', 'prune'], ['volume', 'rm'])


def _deletes_much(cmd: _Command) -> bool:
    if cmd.name == 'find':
        return '-delete' in cmd.args
    if cmd.name == 'reg':
        return ''.join(cmd.args[:1]).lower() == 'delete'
    if cmd.name not in _DELETERS:
        return False
    recursive, targets = _deletion(cmd)
    from_pipe = cmd.prev is not None and not _operands(cmd.args, slash=True)
    special = any(
        _LISTED in target or re.match(r'registry::|hk\w+:', target, re.I) for target in targets
    )
    return recursive or from_pipe or special or bool(cmd.via & {'xargs', 'find'})


def _opens_permissions(cmd: _Command) -> bool:
    if cmd.name == 'chmod' and any(map(_OPEN_MODE.fullmatch, cmd.args[:2])):
        return True
    switch = {'icacls': '/t', 'takeown': '/r'}.get(cmd.name)
    return _changes_tree_owner(cmd) or switch in [arg.lower() for arg in cmd.args]


def _touches_secrets(cmd: _Command) -> bool:
    names = [re.split(r'[\\/]', _plain(target))[-1] for target in _written_files(cmd)]
    if any(map(_ENV_FILE.fullmatch, names)):
        return True
    words = [target for _operator, target in cmd.redirects]
    if cmd.name not in _PRINTERS and cmd.name not in ('git', 'grep', 'rg'):
        words += cmd.args
    return any('.ssh' in word and _SSH_FOLDER.search(word) for word in words)


_DANGERS = (
    _deletes_much,
    _mirrors,
    _opens_permissions,
    _runs_network_code,
    _touches_secrets,
    _empties_database,
    _drops_docker_data,
)


def la_nguy_hiem(cmd: str) -> bool:
    """Destructive but legitimate: the command still runs, behind a restore point."""
    if kiem_rao_cung(cmd):
        return True
    return any(
        (command.name == 'git' and _loses_git_work(command.args))
        or any(danger(command) for danger in _DANGERS)
        for command in _survey_of(cmd).commands
    )


# --------------------------------------------------------------------------------------------
# Judging commands, part 5: certainly read-only
# --------------------------------------------------------------------------------------------
_LOOKERS = frozenset(
    (
        'ls cat head tail wc grep rg pwd echo which type file stat du df tree diff env printenv '
        'date whoami uname ps less more true id hostname find sort git get-childitem get-content '
        'get-item get-location get-process select-string test-path measure-object select-object '
        'sort-object dir gci gc gl sls'
    ).split()
)
_NOWHERE = frozenset(('/dev/null', 'nul', '/dev/stdout', '/dev/stderr'))
_FIND_ACTS = _FIND_RUNS | {'-delete', '-fprint', '-fprint0', '-fprintf', '-fls'}
_GIT_LOOKS = frozenset(
    'status log diff show branch remote ls-files rev-parse describe blame shortlog grep'.split()
)
_BRANCH_FILTER = re.compile(r'--list|--(?:no-)?(?:contains|merged)(?:=.*)?')
_BRANCH_LISTING = re.compile(
    r'-[arv]+|--(?:all|remotes|verbose|show-current|no-color|sort=.*|format=.*)'
)
_DATE_OPTIONS = re.compile(r'\+.*|-[uRI].*|--(?:utc|universal|iso-8601.*|rfc-.*|date=.*)', re.S)
_HOSTNAME_OPTIONS = re.compile(r'-[AadfIisy]|--(?:fqdn|short|domain|alias|long|ip-address|help)')


def _git_writes(args: List[str]) -> bool:
    while args and args[0].startswith('-'):
        if args[0] not in ('--no-pager', '-P', '-C'):
            return True
        args = args[2:] if args[0] == '-C' else args[1:]
    sub, rest = ''.join(args[:1]), args[1:]
    # git accepts shortened long options, so only their first letters are compared.
    if sub not in _GIT_LOOKS or _starts_any(rest, '--ou', '--ext'):
        return True
    if sub == 'grep':
        return _bundled(rest, 'O') or _starts_any(rest, '--op')
    if sub == 'remote':
        lists = rest in ([], ['-v'], ['--verbose'])
        return not lists and rest[:1] not in (['show'], ['get-url'])
    if sub != 'branch':
        return False
    filters = any(map(_BRANCH_FILTER.fullmatch, rest))
    unknown = [arg for arg in rest if not _BRANCH_LISTING.fullmatch(arg)]
    if not filters:
        return bool(unknown)
    return any(arg.startswith('-') and not _BRANCH_FILTER.fullmatch(arg) for arg in unknown)


def _date_sets(args: List[str]) -> bool:
    rest = [
        arg
        for before, arg in zip(['', *args], args)
        if before not in ('-d', '-r') and arg not in ('-d', '-r')
    ]
    return not all(map(_DATE_OPTIONS.fullmatch, rest))


# Programs that look, unless one of their arguments makes them write or start something.
_WRITING_ARGS = {
    'find': lambda args: not _FIND_ACTS.isdisjoint(args),
    'sort': lambda args: _bundled(args, 'o') or _starts_any(args, '--o', '--co'),
    'tree': lambda args: _bundled(args, 'o') or _starts_any(args, '--o'),
    'less': lambda args: (
        _bundled(args, 'o') or _bundled(args, 'O') or _starts_any(args, '--log', '--LOG', '+')
    ),
    'file': lambda args: _bundled(args, 'C') or _starts_any(args, '--c'),
    'date': _date_sets,
    'hostname': lambda args: not all(map(_HOSTNAME_OPTIONS.fullmatch, args)),
    'rg': lambda args: _starts_any(args, '--pre', '--hostname-bin'),
    'git': _git_writes,
}


def _only_looks(cmd: _Command) -> bool:
    for operator, target in cmd.redirects:
        if operator in _WRITES and _plain(target).lower() not in _NOWHERE:
            return False
    if cmd.background or cmd.prefixed or cmd.assigned or cmd.has_block or cmd.called[0]:
        return False
    if not cmd.words:
        return True
    if cmd.via and (cmd.via != {'env'} or cmd.name != 'env'):
        return False  # something else is started
    # ./ls is a file of the project, not the program that lists folders.
    folder = _plain(cmd.words[0]).replace('\\', '/').rpartition('/')[0]
    if folder not in ('', '/bin', '/usr/bin') or cmd.name not in _LOOKERS:
        return False
    writes = _WRITING_ARGS.get(cmd.name)
    # An unknown value at the start of an argument could turn out to be a writing option.
    return writes is None or not (_starts_any(cmd.args, _UNKNOWN) or writes(cmd.args))


def la_chi_doc(cmd: str) -> bool:
    """True only when the command certainly changes nothing."""
    survey = _survey_of(cmd)
    if survey.unreadable or survey.broken or survey.functions:
        return False
    return all(map(_only_looks, survey.commands))


# --------------------------------------------------------------------------------------------
# Judging commands, part 6: belongs in the background
# --------------------------------------------------------------------------------------------
_SELF_BACKGROUND = (
    'Bỏ phần tự tách ra nền (&, nohup, setsid, disown) rồi gọi lại với background=true. Tiến '
    'trình tách ra từ một lệnh tiền cảnh sẽ bị dừng khi lệnh trả lời xong; chạy bằng '
    'background=true thì nó sống tiếp và naota_process xem được log.'
)
_NEVER_ENDS = (
    'Lệnh này không có điểm kết thúc (máy chủ dev, theo dõi file, đọc log liên tục), chờ ở tiền '
    'cảnh chỉ hết giờ chứ không ra kết quả. Gọi lại với background=true, sau đó đọc log bằng '
    'naota_process action=log.'
)
_PACKAGE_MANAGERS = frozenset('npm pnpm yarn bun'.split())
_PACKAGE_VALUES = ('-w', '--workspace', '--prefix', '--filter', '-F', '-C', '--cwd', '--dir')
_SERVER_SCRIPTS = frozenset('dev start serve watch develop'.split())
_ENDING_SCRIPTS = frozenset('build test lint setup install check stop'.split())
# Runners and the word that stands before the program they start.
_RUNNERS = dict.fromkeys(('poetry', 'uv', 'pipenv', 'pdm'), ('run',))
_RUNNERS.update(bundle=('exec',), npm=('exec', 'x'), bun=('x',))
_RUNNERS.update(dict.fromkeys(('pnpm', 'yarn'), ('exec', 'dlx')))
_RUNNER_VALUES = ('-p', '--package', '--with', '--group', '--extra')
_ALWAYS_SERVERS = frozenset(
    'http-server live-server webpack-dev-server serve nodemon uvicorn hypercorn daphne '
    'waitress-serve http.server jupyter-lab jupyter-notebook ptw pytest-watch'.split()
)
# Tools that serve only with certain subcommands (- means without any).
_SERVER_VERBS = {
    tool: verbs
    for tool, *verbs in map(
        str.split,
        (
            'vite - dev serve preview | next dev start | nuxt dev preview | nuxi dev preview | '
            'astro dev preview | ng serve | webpack serve watch | gatsby develop serve | '
            'react-scripts start | vue-cli-service serve | storybook dev | wrangler dev | '
            'expo start | cargo watch | dotnet watch | flask run | manage.py runserver | '
            'django-admin runserver | streamlit run | jupyter lab notebook server | '
            'artisan serve queue:work queue:listen schedule:work | hugo server serve | '
            'mkdocs serve | jekyll serve s | caddy run | ngrok http tcp tls start | '
            'kubectl port-forward proxy'
        ).split('|'),
    )
}
_TOOL_VALUES = tuple('--config -c --port --host --mode -p -n --app -A --env-file'.split())
_WATCHING_TOOLS = _PACKAGE_MANAGERS | frozenset(
    'tsc jest vitest webpack rollup vite sass tailwindcss esbuild babel mocha node swc ava'.split()
)
_SHORT_WATCH = frozenset('tsc webpack rollup sass babel tailwindcss mocha'.split())
_COMPOSE_VALUES = ('-f', '--file', '-p', '--project-name', '--profile', '--env-file', '--ansi')
_COMPOSE_ENDS = (
    '--detach',
    '--wait',
    '--no-start',
    '--abort-on-container-exit',
    '--exit-code-from',
)


def _started_by_runner(name: str, args: List[str]) -> List[str]:
    """Command line that npx, `poetry run`, `python -m` and the like start; [] when none."""
    if name in ('npx', 'bunx', 'pnpx'):
        return _after_options(args, _RUNNER_VALUES)
    if name in _RUNNERS:
        words = _after_options(args, _PACKAGE_VALUES)
        if words and words[0] in _RUNNERS[name]:
            return _after_options(words[1:], _RUNNER_VALUES)
        local_tool = name in ('yarn', 'pnpm', 'bun') and words and _program(words[0])
        return words if local_tool in _SERVER_VERBS else []
    if re.fullmatch(r'python[\d.]*|py', name):
        if '-m' in args[:3]:
            return args[args.index('-m') + 1 :]
        words = _after_options(args)
        return words if words and _program(words[0]) == 'manage.py' else []
    if name == 'php' and args and _program(args[0]) == 'artisan':
        return args
    return []


def _is_server_script(args: List[str]) -> bool:
    words = _after_options(args, _PACKAGE_VALUES)
    if words[:1] in (['run'], ['run-script']):
        words = _after_options(words[1:], _PACKAGE_VALUES)
    parts = ''.join(words[:1]).split(':')
    if parts[-1] == 'watch':
        return True
    return parts[0] in _SERVER_SCRIPTS and parts[-1] not in _ENDING_SCRIPTS


def _compose_stays(args: List[str]) -> bool:
    words = _after_options(args, _COMPOSE_VALUES)
    sub, rest = ''.join(words[:1]), words[1:]
    if sub == 'up':
        return not (_bundled(rest, 'd') or _starts_any(rest, *_COMPOSE_ENDS))
    return sub == 'watch' or (sub == 'logs' and (_bundled(rest, 'f') or '--follow' in rest))


def _follows(name: str, args: List[str]) -> bool:
    if name in ('get-content', 'gc', 'cat'):
        return any(len(arg) > 2 and '-wait'.startswith(arg.lower()) for arg in args)
    if name == 'tail':
        return any(re.fullmatch(r'-\w*[fF]\w*|--follow.*', arg) for arg in args)
    follow = _bundled(args, 'f') or _starts_any(args, '--follow')
    logs = name in ('docker', 'podman', 'kubectl') and args[:1] == ['logs']
    return follow and (logs or name == 'journalctl')


def _server_in_front(name: str, args: List[str]) -> bool:
    """Servers that stay in the foreground unless told to become a daemon."""
    if name in _SERVER_VERBS:
        return (_operands(args, _TOOL_VALUES) or ['-'])[0] in _SERVER_VERBS[name]
    if name == 'docker-compose' or args[:1] == ['compose']:
        return _compose_stays(args[1:] if args[:1] == ['compose'] else args)
    if name == 'php':
        return '-S' in args
    if name == 'rails':
        return args[:1] in (['s'], ['server']) and '-d' not in args and '--daemon' not in args
    if name == 'gunicorn':
        return {'-D', '--daemon', '--check-config'}.isdisjoint(args)
    if name == 'celery':
        return not {'worker', 'beat', 'flower'}.isdisjoint(args)
    if name == 'redis-server':
        return ('--daemonize', 'yes') not in zip(args, args[1:])
    if name == 'mongod':
        return '--fork' not in args
    return name == 'cloudflared' and args[:1] == ['tunnel'] and ('run' in args or '--url' in args)


def _never_ends(cmd: _Command) -> bool:
    if 'timeout' in cmd.via:
        return False
    name, args = cmd.name, cmd.args
    for _round in range(4):
        started = _started_by_runner(name, args)
        if not started:
            break
        # `vite@latest` is vite.
        name, args = re.sub(r'(?<=.)@.*', '', _program(started[0])), started[1:]
    if '--help' in args or '--version' in args:
        return False
    if _loops_forever(cmd):
        return True
    if name == 'yes':
        return not cmd.piped
    if name == 'sleep':
        return args[:1] in (['infinity'], ['inf'])
    if 'watch' in cmd.via or name in _ALWAYS_SERVERS or _follows(name, args):
        return True
    if name in _PACKAGE_MANAGERS and _is_server_script(args):
        return True
    if name in _WATCHING_TOOLS:
        watching = any(
            word in ('--watch', '--watchAll', '--watch=true') and after != 'false'
            for word, after in zip(args, [*args[1:], ''])
        )
        if watching or (name in _SHORT_WATCH and '-w' in args):
            return True
    return _server_in_front(name, args)


def _loops_forever(cmd: _Command) -> bool:
    """`while true` in any spelling, PowerShell's while ($true) included."""
    if cmd.keyword == 'until':
        return cmd.name == 'false'
    if cmd.keyword != 'while':
        return False
    if cmd.words:
        return cmd.name in ('true', ':', '1')
    return any(sub.words in (['True'], ['1']) for sub in cmd.subs[:1])


def can_chay_nen(cmd: str) -> str:
    """Advice when the command has to run in the background, else ''."""
    survey = _survey_of(cmd)
    if survey.unreadable:
        return ''
    names = {command.name for command in survey.commands}
    launchers = frozenset().union(*(command.via for command in survey.commands))
    if survey.trailing or names & {'disown', 'start-job'} or launchers & {'nohup', 'setsid'}:
        return _SELF_BACKGROUND
    stops_it = names & {'kill', 'pkill', 'killall', 'stop-process', 'taskkill'}
    waits = 'wait' in names and not stops_it
    leaves_loop = names & {'break', 'exit', 'return'}
    for command in survey.commands:
        if command.background and not waits:
            continue  # it ends together with the command around it
        if command.keyword in ('while', 'until') and leaves_loop:
            continue
        if _never_ends(command):
            return _NEVER_ENDS
    return ''


def _secret_refusal(cmd: str) -> str:
    """The refusal when the command touches one of Naota's secret files, else ''.

    A broken guard must not take the terminal down with it, so a failure counts as no hit.
    """
    try:
        import secret_guard

        hit = secret_guard.check_text(cmd)
        if not hit:
            return ''
        secret_guard.note_blocked('naota_terminal', hit, cmd)
        return 'ERROR: ' + secret_guard.refusal(hit)
    except Exception:
        return ''


# --------------------------------------------------------------------------------------------
# Output shaping
# --------------------------------------------------------------------------------------------
_ESCAPE_SEQ_RE = re.compile(
    r'\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(\x07|\x1b\\)|\x1b[()][A-Za-z0-9]|\x1b[=>]'
)


def _last_redraw(line: str) -> str:
    """A progress bar rewrites its line with \\r; keep only what was drawn last."""
    if '\r' not in line:
        return line
    return line.rstrip('\r').split('\r')[-1]


def lam_sach(text: str) -> str:
    """Drop terminal escape codes, collapse \\r redraws, then mask secrets."""
    plain = _ESCAPE_SEQ_RE.sub('', text or '')
    if '\r' in plain:
        plain = '\n'.join(_last_redraw(line) for line in plain.split('\n'))
    return secret_redact.redact_secrets(plain)


def cat_output(text: str, full_path: str = '') -> str:
    """Trim `text` to OUTPUT_TOI_DA characters, keeping its head and its tail."""
    total = len(text)
    if total <= OUTPUT_TOI_DA:
        return text
    tail_len = OUTPUT_TOI_DA - HEAD_KEEP
    hint = ''
    if full_path:
        hint = (
            f' Bản đầy đủ: {full_path} (đọc bằng naota_terminal, ví dụ '
            f"sed -n '1,200p' hoặc grep trên file đó)."
        )
    marker = f'\n\n… [đã cắt {total - OUTPUT_TOI_DA:,} trên {total:,} ký tự ở giữa.{hint}] …\n\n'
    return text[:HEAD_KEEP] + marker + text[-tail_len:]


_EXIT_MEANINGS = {
    126: 'file không chạy được (thiếu quyền thực thi?)',
    127: 'không tìm thấy lệnh (chưa cài, hoặc sai PATH)',
    130: 'bị ngắt (Ctrl-C)',
    137: 'bị giết (SIGKILL, có thể hết RAM)',
    143: 'bị dừng (SIGTERM)',
}


# --------------------------------------------------------------------------------------------
# Session state on disk
# --------------------------------------------------------------------------------------------
def _safe_sid(sid: str) -> str:
    """One session's folder name. Existing folders keep theirs; only a name with a leading dot gets a
    "_" before it, because "." and ".." are not names: they point at THU_MUC and at the state folder
    around it, which deleting such a chat used to wipe."""
    fallback = 'khong-phien'
    name = re.sub(r'[^A-Za-z0-9_.-]', '_', str(sid or fallback))[:80] or fallback
    return ('_' + name)[:80] if name.startswith('.') else name


def _own_folder(sid: str) -> Path:
    """The session's folder, checked to sit directly inside THU_MUC before anyone writes or deletes."""
    folder = THU_MUC / _safe_sid(sid)
    if folder.resolve().parent != THU_MUC.resolve():
        raise ValueError(f'not a session folder: {sid!r}')
    return folder


def thu_muc_phien(sid: str) -> Path:
    folder = _own_folder(sid)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _inside_roots(path: str, roots: List[str]) -> bool:
    try:
        target = Path(path).resolve()
    except (OSError, ValueError):
        return False
    for root in roots:
        try:
            base = Path(root).resolve()
        except (OSError, ValueError):
            continue
        if target == base or base in target.parents:
            return True
    return False


def _session_cwd(sid: str, roots: List[str]) -> Tuple[str, str]:
    """The remembered cwd plus a notice when it had to be reset to the main root.

    A cwd that wandered outside the session's folders, or that no longer exists, goes back to
    roots[0]; the reset is written down so the notice appears once, not on every command.
    """
    cwd_file = thu_muc_phien(sid) / 'cwd'
    try:
        # utf-8-sig: older versions let PowerShell 5.1 write a byte order mark here.
        saved = cwd_file.read_text(encoding='utf-8-sig').strip()
    except (OSError, UnicodeDecodeError):
        saved = ''
    if not saved:
        return roots[0], ''
    if Path(saved).is_dir() and _inside_roots(saved, roots):
        return saved, ''
    try:
        cwd_file.write_text(roots[0], encoding='utf-8')
    except OSError:
        pass
    notice = (
        f"(Thư mục đang đứng '{saved}' nằm ngoài thư mục làm việc hoặc không còn, đã đặt lại về "
        f'{roots[0]}.)'
    )
    return roots[0], notice


def _prune_old_files(folder: Path) -> None:
    now = time.time()
    # The script of a background job is swept here: right after the start may be too early.
    in_use = {job.log for job in _jobs_of() if job.running}
    for path in [*folder.glob('*.log'), *folder.glob('cmd-*.*')]:
        keep_for = LOG_KEEP_SECONDS if path.suffix == '.log' else SCRIPT_KEEP_SECONDS
        try:
            if path not in in_use and path.stat().st_mtime < now - keep_for:
                path.unlink()
        except OSError:
            pass


def _drain_pipe(pipe, sink, cap: int, tail: bytearray) -> int:
    """Copy `pipe` into `sink` up to `cap` bytes and leave the ending in `tail`.

    Returns how many bytes the pipe produced in total.
    """
    seen = 0
    while True:
        block = pipe.read1(TAIL_KEEP_BYTES)
        if not block:
            return seen
        sink.write(block[: max(0, cap - seen)])
        seen += len(block)
        tail += block
        if len(tail) > 2 * TAIL_KEEP_BYTES:
            del tail[:-TAIL_KEEP_BYTES]


def _git_bash() -> Optional[str]:
    return shutil.which('bash') if POSIX else None


def _find_powershell() -> Optional[str]:
    for name in ('pwsh', 'powershell'):
        found = shutil.which(name)
        if found:
            return found
    return None


def _creation_flags() -> int:
    """Windows: no console flash and a process group of its own, so the whole tree can be stopped.

    POSIX uses start_new_session for that and needs no flag.
    """
    own_group = getattr(subprocess, 'CREATE_NEW_PROCESS_GROUP', 0)
    return 0 if POSIX else own_group | winproc.no_window()


def _signal_group(pid: int, sig) -> bool:
    """Send `sig` to the process group; False when the group is already gone."""
    try:
        os.killpg(pid, sig)
    except ProcessLookupError:
        return False
    return True


def _stop_group(proc: subprocess.Popen) -> None:
    """Stop the whole process group: ask first, use force after STOP_GRACE."""
    try:
        if not POSIX:
            subprocess.run(
                ['taskkill', '/T', '/F', '/PID', str(proc.pid)],
                capture_output=True,
                creationflags=winproc.no_window(),
            )
            return
        if not _signal_group(proc.pid, signal.SIGTERM):
            return
        try:
            proc.wait(timeout=STOP_GRACE)
        except subprocess.TimeoutExpired:
            _signal_group(proc.pid, signal.SIGKILL)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def _bash_starter(script: Path, sid: str, cwd: str, main_root: str, save_state: bool) -> str:
    """What bash is told to do: enter the folder, run the script file, remember the state.

    The command stands in a file of its own, so that a quote, a here-document or a line that is
    never finished cannot swallow the lines that save the state.
    """
    folder = thu_muc_phien(sid)
    script_at, cwd_at, state_at, fresh_at, start_at, root_at = (
        shlex.quote(str(path))
        for path in (
            script,
            folder / 'cwd',
            folder / 'env.sh',
            folder / 'env.sh.tmp',
            cwd,
            main_root,
        )
    )
    enter = f'cd -- {start_at} 2>/dev/null || cd -- {root_at}'
    if not save_state:
        return f'[ -f {state_at} ] && . {state_at} >/dev/null 2>&1\n{enter}\n. {script_at}'
    return f"""[ -f {state_at} ] && . {state_at} >/dev/null 2>&1
{enter}
__naota_save() {{
  pwd -P > {cwd_at} 2>/dev/null
  export -p > {fresh_at} 2>/dev/null && mv -f {fresh_at} {state_at}
}}
trap __naota_save EXIT
. {script_at}
__naota_rc=$?
__naota_save
exit $__naota_rc"""


def _ps_quote(value) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def _powershell_starter(script: Path, cwd: str, cwd_file: Optional[Path]) -> str:
    """One line that runs the script file as if its text had been typed.

    The text is read from a file, so its length, quotes, here-strings and comments cannot break
    the command line, and it runs as a script block, which no execution policy forbids.
    """
    remember = ''
    if cwd_file is not None:
        # finally, because `exit` in the command would skip anything after it.
        remember = (
            '$__at = Get-Location; if ($__at.Provider.Name -eq "FileSystem") '
            f'{{ [IO.File]::WriteAllText({_ps_quote(cwd_file)}, $__at.ProviderPath, $__utf8) }}'
        ).replace('"', "'")
    return '; '.join(
        [
            '$__utf8 = New-Object Text.UTF8Encoding $false',
            'try { [Console]::OutputEncoding = $__utf8 } catch { }',
            '$OutputEncoding = $__utf8',
            "$ProgressPreference = 'SilentlyContinue'",
            f'Set-Location -LiteralPath {_ps_quote(cwd)}',
            f'$__text = [IO.File]::ReadAllText({_ps_quote(script)}, $__utf8)',
            '$global:LASTEXITCODE = $null',
            # False until the text has parsed; a `return` in it skips the last line, which is
            # no failure.
            '$__ok = $false',
            'try { $null = [ScriptBlock]::Create($__text); $__ok = $true; '
            ". ([ScriptBlock]::Create($__text + [char]10 + '$__ok = $?')) | Out-Default } "
            f'finally {{ {remember} }}',
            'if ($null -ne $LASTEXITCODE) { exit $LASTEXITCODE }',
            'exit [int](-not $__ok)',
        ]
    )


def _build_argv(
    command: str, sid: str, cwd: str, main_root: str, save_state: bool
) -> Tuple[List[str], Optional[Path], str]:
    """(argv, script file to delete afterwards, error). Bash on POSIX, PowerShell on Windows."""
    bash = _git_bash()
    powershell = None if bash else _find_powershell()
    if not (bash or powershell):
        return (
            [],
            None,
            'Máy này không có bash lẫn PowerShell nên không có terminal. Dùng '
            'naota_run_command (chạy một chương trình, không qua shell).',
        )
    folder = thu_muc_phien(sid)
    script = folder / f'cmd-{uuid.uuid4().hex[:8]}.{"sh" if bash else "ps1"}'
    script.write_bytes(command.encode('utf-8', 'replace') + b'\n')
    if bash:
        starter = _bash_starter(script, sid, cwd, main_root, save_state)
        return [bash, '--noprofile', '--norc', '-c', starter], script, ''
    starter = _powershell_starter(script, cwd, folder / 'cwd' if save_state else None)
    options = '-NoProfile -NonInteractive -OutputFormat Text'.split()
    return [powershell, *options, '-Command', starter], script, ''


def _resolve_workdir(workdir: str, cwd: str, roots: List[str]) -> Tuple[Optional[str], str]:
    """(resolved folder or None, the cleaned text the caller gave)."""
    wanted = str(workdir).strip()
    candidate = Path(wanted)
    if not candidate.is_absolute():
        candidate = Path(cwd) / wanted
    if _inside_roots(str(candidate), roots) and candidate.is_dir():
        return str(candidate.resolve()), wanted
    return None, wanted


def _parse_float(value, fallback: float) -> float:
    try:
        number = float(value) if value else fallback
    except (TypeError, ValueError):
        return fallback
    return number if math.isfinite(number) else fallback


def _parse_int(value, fallback: int) -> int:
    try:
        return int(value or fallback)
    except (TypeError, ValueError):
        return fallback


def _screen(command, roots: List[str], foreground: bool) -> Tuple[str, str]:
    """Checks shared by both run modes: (cleaned command, refusal text or "")."""
    # A model can send half of a surrogate pair, which no file or log could take.
    text = str(command or '').encode('utf-8', 'replace').decode('utf-8').strip()
    if not text:
        return text, EMPTY_COMMAND
    if not roots:
        return text, NO_ROOTS
    blocked = _secret_refusal(text) or kiem_rao_cung(text)
    if blocked.startswith('ERROR: '):
        return text, blocked
    if blocked:
        return text, _hard_refusal_text(blocked, foreground)
    return text, ''


def _hard_refusal_text(reason: str, foreground: bool) -> str:
    text = (
        f'ERROR: chặn cứng: {reason}. Naota không cho model chạy lệnh có thể phá cả máy, ở '
        'mọi mức quyền.'
    )
    if foreground:
        text += ' Cần thật thì chủ máy tự chạy trong tab Terminal.'
    return text


def _decode_clean(raw: bytes) -> str:
    return lam_sach(raw.decode('utf-8', errors='replace'))


def _discard(path: Optional[Path]) -> None:
    if path is None:
        return
    try:
        path.unlink()
    except OSError:
        pass


# --------------------------------------------------------------------------------------------
# Foreground run
# --------------------------------------------------------------------------------------------
def _run_and_capture(argv, cwd, log_path, limit):
    """Run argv with its output streamed to `log_path`.

    Returns (exit code, bytes seen, tail, timed out).
    """
    tail = bytearray()
    produced = [0]
    timed_out = False
    with open(log_path, 'wb') as sink:
        proc = subprocess.Popen(
            argv,
            cwd=cwd,
            env=env_sach(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            start_new_session=POSIX,
            creationflags=_creation_flags(),
        )

        def pump() -> None:
            produced[0] = _drain_pipe(proc.stdout, sink, FULL_LOG_CAP, tail)

        reader = threading.Thread(target=pump, daemon=True)
        reader.start()
        try:
            proc.wait(timeout=limit)
        except subprocess.TimeoutExpired:
            timed_out = True
            _stop_group(proc)
        reader.join(timeout=5)
        code = -1 if proc.returncode is None else proc.returncode
    return code, produced[0], tail, timed_out


def _readable_output(log_path: Path, produced: int, tail: bytearray) -> str:
    """Output the model reads; the full copy stays on disk only when it had to be trimmed."""
    try:
        raw = log_path.read_bytes()
    except OSError:
        raw = b''
    if produced > FULL_LOG_CAP:
        note = (
            f'\n… [output dài {produced:,} byte, file chỉ giữ {FULL_LOG_CAP:,} byte đầu; '
            'đuôi bên dưới]\n'
        )
        raw += note.encode() + tail[-TAIL_KEEP_BYTES:]
    text = _decode_clean(raw)
    if len(text) > OUTPUT_TOI_DA:
        try:
            log_path.write_text(text, encoding='utf-8')
        except OSError:
            pass
        return cat_output(text, str(log_path))
    _discard(log_path)
    return text


def _never_raises(run):
    """The caller is a tool: a full disk or a vanished folder has to reach the model as text."""

    @functools.wraps(run)
    def answered(*args, **options) -> str:
        try:
            return run(*args, **options)
        except Exception as exc:
            return f'ERROR: không chạy được: {type(exc).__name__}: {exc}'

    return answered


@_never_raises
def chay(
    command: str,
    sid: str,
    roots: List[str],
    timeout: Optional[float] = None,
    workdir: str = '',
    brain_root: str = '',
    chat_id: str = '',
) -> str:
    """Run one command and return the text the model reads; never raises.

    `roots` are the session's resolved working folders, the main one first.
    """
    cmd, problem = _screen(command, roots, foreground=True)
    if problem:
        return problem
    background_hint = can_chay_nen(cmd)
    if background_hint:
        return 'ERROR: ' + background_hint
    limit = max(1.0, _parse_float(timeout, DEFAULT_TIMEOUT))
    if limit > FOREGROUND_LIMIT:
        started = chay_nen(cmd, sid, roots, workdir=workdir, brain_root=brain_root, chat_id=chat_id)
        if started.startswith('ERROR'):
            return started
        return (
            f'Một lượt trò chuyện chỉ chờ được {FOREGROUND_LIMIT} giây mà lệnh này xin '
            f'{int(limit)}, vì vậy Naota cho nó chạy nền.\n{started}'
        )

    cwd, reset_notice = _session_cwd(sid, roots)
    # A workdir applies to this one command and must not overwrite the session's remembered cwd.
    one_off = bool(str(workdir or '').strip())
    if one_off:
        resolved, wanted = _resolve_workdir(workdir, cwd, roots)
        if resolved is None:
            return (
                f"ERROR: workdir '{wanted}' không phải thư mục nằm trong thư mục làm việc của "
                f'phiên ({", ".join(roots)}).'
            )
        cwd = resolved

    folder = thu_muc_phien(sid)
    _prune_old_files(folder)
    argv, script, error = _build_argv(cmd, sid, cwd, roots[0], save_state=not one_off)
    if error:
        return 'ERROR: ' + error
    stamp = time.strftime('%Y%m%d-%H%M%S')
    log_path = folder / f'out-{stamp}-{uuid.uuid4().hex[:6]}.log'
    began = time.time()
    try:
        code, produced, tail, timed_out = _run_and_capture(argv, cwd, log_path, limit)
    finally:
        _discard(script)
    elapsed = time.time() - began
    body = _readable_output(log_path, produced, tail)

    header = [f'exit={code} ({elapsed:.1f}s)']
    if timed_out:
        header.append(
            f'HẾT GIỜ: lệnh chạy quá {int(limit)} giây nên đã bị dừng. Lệnh dài thì chạy nền '
            '(background=true) rồi xem log bằng naota_process.'
        )
    if reset_notice:
        header.append(reset_notice)
    if not one_off:
        cwd_after, notice_after = _session_cwd(sid, roots)
        if notice_after:
            header.append(notice_after)
        elif cwd_after != cwd:
            header.append(f'cwd: {cwd_after}')
    meaning = _EXIT_MEANINGS.get(code)
    if meaning and not timed_out:
        header.append(f'(mã {code}: {meaning})')
    shown = body.rstrip() if body.strip() else '(không có output)'
    return '\n'.join(header) + '\n' + shown


# --------------------------------------------------------------------------------------------
# Background jobs
# --------------------------------------------------------------------------------------------
_job_numbers = itertools.count(1)


def _new_job_id() -> str:
    """When it started plus a running number, easier to repeat without a slip than random hex."""
    return f'proc_{time.strftime("%H%M%S")}-{next(_job_numbers)}'


@dataclass(eq=False)
class BackgroundJob:
    """One background command of one session. `p` is the Popen of its process group."""

    sid: str
    command: str
    cwd: str
    p: subprocess.Popen
    log: Path
    # Handle of the tien_trinh_nen watcher that reports the end to the chat, if any.
    job_id: str = ''
    id: str = field(init=False, default_factory=_new_job_id)
    started: float = field(init=False, default_factory=time.time)
    ended: Optional[float] = field(init=False, default=None)
    rc: Optional[int] = field(init=False, default=None)
    stopped_by_user: bool = field(init=False, default=False)

    def refresh(self) -> None:
        if self.rc is not None:
            return
        code = self.p.poll()
        if code is not None:
            self.rc = code
            self.ended = time.time()

    @property
    def running(self) -> bool:
        self.refresh()
        return self.rc is None


_NEN: Dict[str, BackgroundJob] = {}
_JOBS_LOCK = threading.Lock()


def _jobs_of(sid: Optional[str] = None) -> List[BackgroundJob]:
    with _JOBS_LOCK:
        return [job for job in _NEN.values() if sid is None or job.sid == sid]


def _forget_finished() -> None:
    cutoff = time.time() - FINISHED_JOB_TTL
    with _JOBS_LOCK:
        for key, job in list(_NEN.items()):
            job.refresh()
            if job.rc is not None and (job.ended or 0) < cutoff:
                del _NEN[key]


def _find_job(sid: str, handle: str) -> Optional[BackgroundJob]:
    """The session's job whose id (with or without "proc_") starts with `handle`, if unique."""
    handle = str(handle or '').strip()
    if not handle:
        return None
    if not handle.startswith('proc_'):
        handle = 'proc_' + handle
    jobs = _jobs_of(sid)
    # An exact match first: proc_101500-1 also starts proc_101500-12.
    exact = [job for job in jobs if job.id == handle]
    matches = exact or [job for job in jobs if job.id.startswith(handle)]
    return matches[0] if len(matches) == 1 else None


def _unwatch(job: BackgroundJob) -> None:
    if not job.job_id:
        return
    try:
        import tien_trinh_nen

        tien_trinh_nen.ngung_theo_doi(job.job_id)
    except Exception:
        pass


def _watch_for_end(pid: int, cmd: str, cwd: str, brain_root: str, chat_id: str) -> str:
    if not (POSIX and chat_id):
        return ''
    try:
        import tien_trinh_nen

        return tien_trinh_nen.theo_doi_nhom(pid, cmd[:200], cwd, brain_root, chat_id) or ''
    except Exception:
        return ''


@_never_raises
def chay_nen(
    command: str,
    sid: str,
    roots: List[str],
    workdir: str = '',
    brain_root: str = '',
    chat_id: str = '',
) -> str:
    cmd, problem = _screen(command, roots, foreground=False)
    if problem:
        return problem
    _forget_finished()
    live = [job for job in _jobs_of() if job.running]
    live_here = [job for job in live if job.sid == sid]
    if len(live_here) >= NEN_MOI_PHIEN:
        return (
            f'ERROR: phiên này đã có {len(live_here)} tiến trình nền đang chạy (trần '
            f'{NEN_MOI_PHIEN}). Dừng bớt bằng naota_process action=kill.'
        )
    if len(live) >= MACHINE_JOB_CAP:
        return f'ERROR: cả máy đã có {len(live)} tiến trình nền của Naota (trần {MACHINE_JOB_CAP}).'
    cwd = _session_cwd(sid, roots)[0]
    if str(workdir or '').strip():
        resolved, wanted = _resolve_workdir(workdir, cwd, roots)
        if resolved is None:
            return f"ERROR: workdir '{wanted}' không nằm trong thư mục làm việc của phiên."
        cwd = resolved
    # The job is already going to the background: a leading nohup or a trailing & would only split
    # it off a second time. `&` inside the command is left alone.
    runnable = re.sub(r'^nohup\s+', '', cmd)
    if runnable.endswith('&') and not runnable.endswith('&&'):
        runnable = runnable[:-1].rstrip()
    argv, _script, error = _build_argv(runnable, sid, cwd, roots[0], save_state=False)
    if error:
        return 'ERROR: ' + error
    folder = thu_muc_phien(sid)
    first_log = folder / f'out-{uuid.uuid4().hex}.log'
    try:
        log_handle = open(first_log, 'wb')
        proc = subprocess.Popen(
            argv,
            cwd=cwd,
            env=env_sach(),
            stdin=subprocess.DEVNULL,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            start_new_session=POSIX,
            creationflags=_creation_flags(),
        )
        log_handle.close()
    except OSError as exc:
        return f'ERROR: không bật được tiến trình nền: {type(exc).__name__}: {exc}'
    watcher = _watch_for_end(proc.pid, cmd, cwd, brain_root, chat_id)
    job = BackgroundJob(sid, cmd, cwd, proc, first_log, watcher)
    # Rename the log after the job id so the model can also open it by path.
    try:
        named_log = folder / f'{job.id}.log'
        os.replace(first_log, named_log)
        job.log = named_log
    except OSError:
        pass
    with _JOBS_LOCK:
        _NEN[job.id] = job
    time.sleep(0.3)
    job.refresh()
    state = 'đang chạy' if job.rc is None else 'đã thoát ngay'
    if watcher:
        follow_up = 'Xong là Naota tự báo vào khung chat này.'
    else:
        follow_up = (
            'Naota không tự báo khi nó xong; dùng naota_process action=wait hoặc poll để biết.'
        )
    lines = [
        f'Đã bật nền: {job.id} ({state}, pid {proc.pid}). Log: {job.log}',
        f'Xem: naota_process action=log process_id={job.id}. Dừng: action=kill. {follow_up}',
    ]
    if job.rc is not None:
        lines.append(f'exit={job.rc}\n' + _log_tail(job, ENDING_LINES))
    return '\n'.join(lines)


def _log_lines(job: BackgroundJob) -> List[str]:
    """The ending of the job's log, as much as one result can show, cleaned, as lines."""
    try:
        with open(job.log, 'rb') as handle:
            size = handle.seek(0, os.SEEK_END)
            handle.seek(max(0, size - 3 * OUTPUT_TOI_DA))
            raw = handle.read()
    except OSError:
        return []
    return _decode_clean(raw).split('\n')


def _log_tail(job: BackgroundJob, count: int) -> str:
    return '\n'.join(_log_lines(job)[-count:]).rstrip() or '(chưa có output)'


def _describe(job: BackgroundJob) -> str:
    job.refresh()
    age = (job.ended or time.time()) - job.started
    if job.rc is None:
        state = 'đang chạy'
    elif job.stopped_by_user:
        state = f'đã dừng (exit={job.rc})'
    else:
        state = f'đã xong (exit={job.rc})'
    return f'{job.id}  {state}  {int(age)}s  {job.command[:120]}'


def _action_log(job: BackgroundJob, offset, limit) -> str:
    lines = _log_lines(job)
    count = max(1, min(_parse_int(limit, DEFAULT_LOG_LINES), MAX_LOG_LINES))
    start = _parse_int(offset, 0)
    window = lines[start : start + count] if start > 0 else lines[-count:]
    shown = '\n'.join(window).rstrip() or '(chưa có output)'
    return _describe(job) + '\n' + cat_output(shown)


def _action_wait(job: BackgroundJob, timeout) -> str:
    try:
        budget = float(timeout or DEFAULT_WAIT)
    except (TypeError, ValueError):
        budget = DEFAULT_WAIT
    budget = min(max(1.0, budget), MAX_WAIT_SECONDS)
    deadline = time.time() + budget
    while time.time() < deadline and job.running:
        time.sleep(0.25)
    prefix = f'(vẫn chạy sau {int(budget)} giây chờ)\n' if job.running else ''
    return prefix + _describe(job) + '\n' + _log_tail(job, ENDING_LINES)


def _action_kill(job: BackgroundJob) -> str:
    if not job.running:
        return _describe(job) + '\n(đã kết thúc từ trước, không cần dừng)'
    job.stopped_by_user = True
    _unwatch(job)
    _stop_group(job.p)
    try:
        job.p.wait(timeout=STOP_GRACE)
    except Exception:
        pass
    job.refresh()
    return 'Đã dừng.\n' + _describe(job) + '\n' + _log_tail(job, GLANCE_LINES)


@_never_raises
def quan_ly(
    action: str,
    sid: str,
    process_id: str = '',
    offset: int = 0,
    limit: int = 0,
    timeout: float = 0,
) -> str:
    """The naota_process tool: list | poll | log | wait | kill."""
    verb = str(action or 'list').strip().lower()
    _forget_finished()
    if verb == 'list':
        mine = sorted(_jobs_of(sid), key=lambda job: job.started)
        if not mine:
            return '(phiên này chưa có tiến trình nền nào)'
        return '\n'.join(_describe(job) for job in mine)
    job = _find_job(sid, process_id)
    if job is None:
        return (
            f"ERROR: không thấy tiến trình '{process_id}' của phiên này (hoặc tiền tố khớp nhiều "
            'cái). Gọi action=list để xem mã.'
        )
    if verb == 'poll':
        return _describe(job) + '\n' + _log_tail(job, GLANCE_LINES)
    if verb == 'log':
        return _action_log(job, offset, limit)
    if verb == 'wait':
        return _action_wait(job, timeout)
    if verb == 'kill':
        return _action_kill(job)
    return 'ERROR: action phải là list, poll, log, wait hoặc kill.'


def don_phien(sid: str) -> None:
    """A Coding session was deleted: stop its background jobs and remove its state folder."""
    for job in _jobs_of(sid):
        if job.running:
            job.stopped_by_user = True
            _unwatch(job)
            _stop_group(job.p)
        with _JOBS_LOCK:
            _NEN.pop(job.id, None)
    try:
        shutil.rmtree(_own_folder(sid), ignore_errors=True)
    except Exception:
        pass


def don_neu_ranh(sid: str) -> bool:
    """End of a background turn (aux_engine): clean the session up only if nothing still runs.

    A video render left running in the background must survive and still report its end, so a
    session with a live job is left alone. True when the cleanup happened.
    """
    if any(job.running for job in _jobs_of(sid)):
        return False
    don_phien(sid)
    return True


@atexit.register
def _stop_everything() -> None:
    """Jobs run in their own process group and would outlive Naota, so stop them on exit."""
    for job in _jobs_of():
        try:
            if job.p.poll() is None:
                _stop_group(job.p)
        except Exception:
            pass
