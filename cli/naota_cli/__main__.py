"""The `naota` command line.

This package is only a THIN CLIENT. Naota itself does not live in it: the CLI talks to a Naota
server that is already running (on this computer or on a VPS), and everything Naota can do
(brains, MCP, skills, loops, background jobs) happens on that server. The CLI spec gives the
reasons for this split.

Two ways in:
    naota "doanh thu tuần này thế nào"     anything that does not start with a subcommand is a question
    naota <subcommand> ...                 chat, login, status, profiles, up, task, tasks, brain, loops
"""

import argparse
import sys

from . import commands as cmd
from . import render as r
from .client import NaotaError

AGENT_HELP = "answer as this agent of the brain (its prompt, skills and model)"
PROJECT_HELP = "put the conversation in this project of the brain (its rules apply)"

# Top-level options that are followed by a value. That next word belongs to the option, so it is
# never read as part of the question nor as a subcommand (`naota --brain brain "..."`).
TAKES_VALUE = frozenset({"--profile", "--brain", "--agent", "--project"})

SUBCOMMANDS = frozenset(
    {"chat", "login", "status", "profiles", "up", "task", "tasks", "brain", "loops"}
)


def _parser() -> argparse.ArgumentParser:
    top = argparse.ArgumentParser(
        prog="naota",
        description="Nói chuyện với NAOTA từ terminal. Cần một máy chủ Naota đang chạy.",
        epilog='Gõ nhanh:  naota "doanh thu tuần này thế nào"',
    )
    top.add_argument("--profile", default="", help="hồ sơ kết nối (mặc định: hồ sơ default)")
    top.add_argument("--brain", default="", help="brain dùng cho lệnh này")
    top.add_argument("--agent", default="", metavar="SLUG", help=AGENT_HELP)
    top.add_argument("--project", default="", metavar="ID_OR_NAME", help=PROJECT_HELP)
    top.add_argument(
        "-q", "--quiet", action="store_true", help="không in tiến độ, chỉ in câu trả lời"
    )
    subs = top.add_subparsers(dest="lenh")

    def command(name, help_text, handler=None):
        """Register a subcommand; `handler` names the function in commands.py that runs it."""
        sub = subs.add_parser(name, help=help_text)
        if handler:
            sub.set_defaults(handler=handler)
        return sub

    chat = command("chat", "phiên hỏi đáp liên tục", "chat")
    chat.add_argument("--session", default="", help="mã phiên (giữ mạch giữa các lần chạy)")
    # SUPPRESS keeps `naota --agent x chat` working: a real default here would reset it to "".
    chat.add_argument("--agent", default=argparse.SUPPRESS, metavar="SLUG", help=AGENT_HELP)
    chat.add_argument(
        "--project", default=argparse.SUPPRESS, metavar="ID_OR_NAME", help=PROJECT_HELP
    )

    login = command("login", "lưu địa chỉ + token của một Naota", "save_login")
    login.add_argument("url")
    login.add_argument("--token", default="")
    login.add_argument("--name", default="", help="tên hồ sơ (mặc định: mac-dinh)")
    login.add_argument("--brain", default="")

    command("status", "phiên bản, bộ não, mức tiết kiệm", "show_status")
    command("profiles", "các hồ sơ đã lưu", "list_profiles")

    up = command("up", "bật Naota đã cài trên máy này rồi gắn vào", "start_local")
    up.add_argument("--port", type=int, default=None, help="cổng (mặc định: 7777)")
    up.add_argument("--url", default="")

    task_actions = command("task", "việc Kanban").add_subparsers(dest="task_lenh")
    add = task_actions.add_parser("add", help="giao một việc")
    add.set_defaults(handler="add_task")
    add.add_argument("title")
    add.add_argument("--mode", default="suggest", choices=["suggest", "auto", "full"])

    command("tasks", "liệt kê việc", "list_tasks")

    brain_actions = command("brain", "duyệt brain").add_subparsers(dest="brain_lenh")
    ls = brain_actions.add_parser("ls", help="liệt kê thư mục")
    ls.set_defaults(handler="list_dir")
    ls.add_argument("path", nargs="?", default="")
    cat = brain_actions.add_parser("cat", help="in nội dung file")
    cat.set_defaults(handler="print_file")
    cat.add_argument("path")

    command("loops", "liệt kê loop", "list_loops")
    return top


def _split(argv):
    """Separate options from plain words. A TAKES_VALUE option keeps the word after it."""
    options, words = [], []
    rest = iter(argv)
    for word in rest:
        if word in TAKES_VALUE:
            options += [word, next(rest, "")]
        elif word.startswith("-"):
            options.append(word)
        else:
            words.append(word)
    return options, words


def _dispatch(parser, argv) -> int:
    args = parser.parse_args(argv)
    name = getattr(args, "handler", None)
    if not name:
        # `naota task` or `naota brain` with nothing after it.
        parser.print_help(sys.stderr)
        return 1
    # Looked up on the module at call time, so whatever commands.<name> is right now runs.
    return getattr(cmd, name)(args)


def _ask(parser, options, question: str) -> int:
    args = parser.parse_args(options)
    if not question:
        parser.print_help(sys.stderr)
        return 1
    return cmd.hoi(args, question)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    parser = _parser()
    if not argv:
        parser.print_help(sys.stderr)
        return 1
    # The quick form `naota "question"` is the one people use most, so it gets the shortest
    # spelling: unless the first plain word is a subcommand, all the plain words are the question.
    # Making everyone type `naota ask "..."` would only save the argument parser some work.
    options, words = _split(argv)
    try:
        if words and words[0] in SUBCOMMANDS:
            return _dispatch(parser, argv)
        return _ask(parser, options, " ".join(words).strip())
    except NaotaError as problem:
        r.error(str(problem))
        return 1
    except KeyboardInterrupt:
        # Ctrl+C: end the half-printed line, exit with the usual 128 + SIGINT code.
        print(file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
