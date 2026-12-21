"""Entry point of the `naota` command.

The Naota CLI is a THIN CLIENT: Naota itself is NOT inside it. It only talks to a Naota server that
is already running, on this machine or on a VPS, and every capability (brains, MCP, skills, loops,
jobs) lives on that server. The cli spec explains why it was built this way.
"""

import argparse
import sys

from . import commands as cmd
from . import render as r
from .client import LoiNaota

_AGENT_HELP = "answer as this agent of the brain (its prompt, skills and model)"
_PROJECT_HELP = "put the conversation in this project of the brain (its rules apply)"

# Options of the main parser that take a value: the next word is that value, never part of the
# question and never a command name (`naota --agent quick-check "..."`, `naota --brain brain "..."`).
_VALUE_OPTIONS = {"--profile", "--brain", "--agent", "--project"}
_COMMANDS = {"chat", "login", "status", "profiles", "up", "task", "tasks", "brain", "loops"}


def _add_chat(sub):
    chat = sub.add_parser("chat", help="phiên hỏi đáp liên tục")
    chat.add_argument("--session", default="", help="mã phiên (giữ mạch giữa các lần chạy)")
    # SUPPRESS: a default on the subparser would overwrite `naota --agent x chat` with "".
    chat.add_argument("--agent", default=argparse.SUPPRESS, metavar="SLUG", help=_AGENT_HELP)
    chat.add_argument(
        "--project", default=argparse.SUPPRESS, metavar="ID_OR_NAME", help=_PROJECT_HELP
    )


def _add_login(sub):
    login = sub.add_parser("login", help="lưu địa chỉ + token của một Naota")
    login.add_argument("url")
    login.add_argument("--token", default="")
    login.add_argument("--name", default="", help="tên hồ sơ (mặc định: mac-dinh)")
    login.add_argument("--brain", default="")


def _add_task(sub):
    task = sub.add_parser("task", help="việc Kanban")
    task_sub = task.add_subparsers(dest="task_lenh")
    add = task_sub.add_parser("add", help="giao một việc")
    add.add_argument("title")
    add.add_argument("--mode", default="suggest", choices=["suggest", "auto", "full"])


def _add_brain(sub):
    brain = sub.add_parser("brain", help="duyệt brain")
    brain_sub = brain.add_subparsers(dest="brain_lenh")
    ls = brain_sub.add_parser("ls", help="liệt kê thư mục")
    ls.add_argument("path", nargs="?", default="")
    cat = brain_sub.add_parser("cat", help="in nội dung file")
    cat.add_argument("path")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="naota",
        description="Nói chuyện với NAOTA từ terminal. Cần một máy chủ Naota đang chạy.",
        epilog='Gõ nhanh:  naota "doanh thu tuần này thế nào"',
    )
    parser.add_argument("--profile", default="", help="hồ sơ kết nối (mặc định: hồ sơ default)")
    parser.add_argument("--brain", default="", help="brain dùng cho lệnh này")
    parser.add_argument("--agent", default="", metavar="SLUG", help=_AGENT_HELP)
    parser.add_argument("--project", default="", metavar="ID_OR_NAME", help=_PROJECT_HELP)
    parser.add_argument(
        "-q", "--quiet", action="store_true", help="không in tiến độ, chỉ in câu trả lời"
    )

    sub = parser.add_subparsers(dest="lenh")
    _add_chat(sub)
    _add_login(sub)
    sub.add_parser("status", help="phiên bản, bộ não, mức tiết kiệm")
    sub.add_parser("profiles", help="các hồ sơ đã lưu")
    up = sub.add_parser("up", help="bật Naota đã cài trên máy này rồi gắn vào")
    up.add_argument("--port", type=int, default=7777)
    up.add_argument("--url", default="")
    _add_task(sub)
    sub.add_parser("tasks", help="liệt kê việc")
    _add_brain(sub)
    sub.add_parser("loops", help="liệt kê loop")
    return parser


def _split(argv):
    """(options, plain words). An option that takes a value swallows the next word with it."""
    options, words = [], []
    stream = iter(argv)
    for word in stream:
        if word in _VALUE_OPTIONS:
            options.extend([word, next(stream, "")])
        elif word.startswith("-"):
            options.append(word)
        else:
            words.append(word)
    return options, words


def _handler(args):
    """The command function for parsed args, or None. Looked up now, on `cmd`, every time."""
    if args.lenh == "task":
        return cmd.task_add if getattr(args, "task_lenh", "") == "add" else None
    if args.lenh == "brain":
        return {"ls": cmd.brain_ls, "cat": cmd.brain_cat}.get(getattr(args, "brain_lenh", ""))
    simple = {
        "chat": cmd.chat,
        "login": cmd.login,
        "status": cmd.status,
        "profiles": cmd.profiles,
        "tasks": cmd.tasks,
        "loops": cmd.loops,
        "up": cmd.up,
    }
    return simple.get(args.lenh)


def _ask(parser, options, words) -> int:
    question = " ".join(words).strip()
    args = parser.parse_args(options)
    if not question:
        parser.print_help(sys.stderr)
        return 1
    try:
        return cmd.hoi(args, question)
    except LoiNaota as e:
        r.loi(str(e))
        return 1


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # `naota "question"` is the MAIN path, so it has to be the easiest thing to type: anything that
    # is not a subcommand name is taken as the question. Making people type `naota ask "..."` just
    # to spare the argument parser some thought would put the code's comfort ahead of the user's.
    options, words = _split(argv)
    has_command = any(word in _COMMANDS for word in words)

    parser = _parser()
    if not argv:
        parser.print_help(sys.stderr)
        return 1
    if not has_command:
        return _ask(parser, options, words)

    args = parser.parse_args(argv)
    handler = _handler(args)
    if handler is None:
        parser.print_help(sys.stderr)
        return 1
    try:
        return handler(args)
    except LoiNaota as e:
        r.loi(str(e))
        return 1
    except KeyboardInterrupt:
        sys.stderr.write("\n")
        return 130


if __name__ == "__main__":
    sys.exit(main())
