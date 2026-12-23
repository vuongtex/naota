"""Joins the workflow chat box (`workflow_chat`, which knows nothing of the app) to the app.

It supplies what that module asks for: the words in the reader's language (`localefmt.chu`),
the test for the Naota Core channel, and where on the screen a waiting step is approved and
the Run button sits. The callers (the turn dispatcher, the chat socket, the routes that ask whose chat a
session is) come here instead of passing those around.
"""

from __future__ import annotations

import sys
from typing import Any, Awaitable, Callable, Optional, Tuple

import localefmt
import naota_core
import workflow_chat
from workflow_chat import Decision, Outcome, Workflow


def _pick(vi: str, en: str) -> str:
    return localefmt.chu(vi, en)


def partner_of(row: Optional[dict]) -> Optional[Tuple[str, str]]:
    """('agent' | 'workflow', id) when the chat session belongs to a partner, else None."""
    channel = str((row or {}).get('channel') or '')
    target = workflow_chat.chat_target(channel, naota_core.is_core_channel)
    if target.kind == 'general':
        return None
    return target.kind, target.id


def open_workflow(path: Any, slug: str, read_markdown: Callable[[Any], tuple]) -> Workflow:
    """The workflow of the open chat, read from its file through the app's own reader.

    A file that cannot be read still gives the id and the path: the main model can open the
    file itself, but it must be told which one the owner means.
    """
    name, steps = slug, []
    try:
        meta = read_markdown(path)[0] or {}
        name = str(meta.get('name') or slug)
        for step in meta.get('steps') or []:
            step = step if isinstance(step, dict) else {}
            steps.append(workflow_chat.Step(str(step.get('agent') or ''), str(step.get('task') or '')))
    except Exception as exc:  # noqa: BLE001 - the chat goes on with the id and the path
        print(f'[open workflow] {type(exc).__name__}: {exc}', file=sys.stderr)
    return Workflow(slug, name, str(path), tuple(steps))


def route(message: str, workflow_name: str = '', run_button: bool = False) -> Decision:
    """Run the message as a brief, or answer it as talk about the open workflow."""
    return workflow_chat.decide(message, name=workflow_name, button=run_button)


def _run_button_place() -> str:
    return _pick('ở cột bên phải của trang Cộng sự', 'in the right column of the Assistants page')


def not_run_notice(decision: Decision, workflow_name: str = '') -> str:
    """Nothing ran: names the open workflow and says where the Run button is."""
    return workflow_chat.talk_notice(decision, _pick, name=workflow_name, run_at=_run_button_place())


def talk_block(workflow: Workflow) -> str:
    return workflow_chat.talk_context(workflow)


def brief_with_previous(brief: str, previous_result: Optional[str]) -> str:
    return workflow_chat.with_previous(brief, previous_result, _pick)


async def follow(events, send: Callable[[dict], Awaitable[Any]]) -> Outcome:
    return await workflow_chat.follow(events, send, _pick)


def _approve_place() -> str:
    return _pick('cột bên phải của trang Cộng sự, nút Duyệt',
                 'the right column of the Assistants page, the Approve button')


def reply(outcome: Outcome, run_number: int, seconds: float) -> str:
    """The one chat message that closes a run. Send and store this same string."""
    return workflow_chat.final_text(outcome, _pick, run_no=max(1, int(run_number or 0)),
                                    seconds=seconds, approve_at=_approve_place())


def runs_in_chat(session_id: str) -> int:
    """How many runs this chat has started, 0 when the run history cannot say."""
    try:
        import workflow_runs

        return int(workflow_runs.get_store().dem_theo_phien(session_id) or 0)
    except Exception:  # noqa: BLE001 - the count only words the message
        return 0


def crash_reply(reason: str, run_number: int) -> str:
    """The chat message for a run the app itself could not carry through."""
    crashed = Outcome(state='error', broken=False, error=str(reason or '').strip())
    return reply(crashed, run_number, 0)
