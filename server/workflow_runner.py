"""The parts of a workflow run around its engines, and the prompts an assistant works with.

A workflow is a list of steps, each handed to one assistant (an "agent" file under agents/),
optionally checked by a second assistant and retried. This module holds:

- the two runners (`_execute_workflow_raw`, the linear one, and `execute_workflow_graph`), the
  engine builder they share (`_workflow_agent_helpers`), the history-recording entry points.
  Tests swap these as `main.<name>`, so they reach one another through `host`;
- one graph step (`_run_workflow_step`), the verifier's verdict, model routing per step;
- the assistant's prompt blocks: learning rule, toolkit rules, chat prompt, private-chat context;
- the run history wrapper, closing runs a restart cut short, resuming an approved run;
- the /workflows/* routes and /studio/seed.

main.py is never imported here (routes/__init__.py, rule 1). Its globals are read through `host`,
which looks each name up in main.py at the moment it is used.
"""

import asyncio
import json
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Form, Query
from fastapi.responses import JSONResponse, StreamingResponse

import agent_lessons
import agent_review
import agent_rules
import agent_runtime
import agent_tags
import aux_engine
import claude_install_wait
import cli_autoinstall
import config as cfgmod
import engine
import feedback_projector
import localefmt
import mcp_hub
import memory_control
import model_router
import openai_oauth
import plugins_host
import project_context
import reaction_values
import resonance_store
import system_sync
import review_criteria
import workflow_graph
import workflow_runtime


@dataclass
class WorkflowRunnerDeps:
    """`main_global(name)` gives the main.py global called `name`, as it is right now."""

    main_global: Callable[[str], Any]


_wired: dict = {}


class _MainGlobals:
    """Reads main.py globals at call time.

    A lookup on every use, not a copy taken at import: tests replace `main.<name>` after the app
    is built, and the code here has to see the replacement just as main.py's own code does."""

    def __getattr__(self, name: str):
        return _wired['main_global'](name)


host = _MainGlobals()
router = APIRouter()


def register(app, deps: WorkflowRunnerDeps) -> None:
    """Called once from main.py at the old spot of these routes (routes/__init__.py, rules 2 and 3)."""
    _wired['main_global'] = deps.main_global
    app.on_event('startup')(_close_cut_workflow_runs)
    app.include_router(router)


# main.py helpers called by their own names, because tests read those very calls in the source.
def _step_reasoning_kw(prompt_builder, agent_slug: str) -> dict:
    return host._step_reasoning_kw(prompt_builder, agent_slug)


def _step_run(build, prompt):
    return host._step_run(build, prompt)


def _brain_memory_dir(brain) -> Path:
    return host._brain_memory_dir(brain)


# ---- Model of one step --------------------------------------------------------------------
# Steps run on a CLI engine (Claude Code or Codex) and nothing else. The router may well name a
# model of an API vendor that such an engine cannot reach, so only these providers have a family.
_STEP_ENGINE_FAMILY = {
    'cli': 'claude',
    'claude': 'claude',
    'anthropic-cli': 'claude',
    'codex': 'codex',
    'openai-oauth': 'codex',
}
# Room kept for the answer. Generous on purpose: skipping a model near the end of its window is
# cheaper than routing there and overflowing halfway through the step.
_STEP_OUTPUT_TOKENS = 4000


def _unusable_route(choice) -> str:
    """Why the workflow engine cannot run the routed model, or "" when it can."""
    family = _STEP_ENGINE_FAMILY.get(choice.provider)
    if family is None:
        return 'provider_not_reachable_from_workflow_engine'
    if family == 'codex' and not host._is_codex_model(choice.model):
        return 'routed_model_not_valid_for_codex'
    return ''


def _route_step_model(router, prompt, agent_model, session_id) -> tuple[str | None, str]:
    """(model, reason) for ONE step. Wherever routing cannot help, the agent keeps its own model.

    A choice the workflow engine cannot call is turned down: running it anyway would quietly use
    another model than the one decided. The prompt's real size is passed along too, otherwise the
    context-window filter does nothing and a long prompt still lands on a small window.
    """
    if router is None:
        return agent_model, ''
    # chars / 3, rounded up: the runtime's usual estimate, on the safe side.
    prompt_tokens = max(1, int(len(str(prompt or '')) / 3) + 1)
    try:
        wants = model_router.requirements_for('model_step', needs_tools=True)
        request = model_router.RoutingRequest(
            step_kind='model_step', requires=wants, risk='none',
            estimated_input_tokens=prompt_tokens, reserved_output_tokens=_STEP_OUTPUT_TOKENS)
        choice = router.route(request, session_id or 'workflow', current_model=agent_model or '')
    except Exception:  # noqa: BLE001 - a router fault keeps the agent's model
        return agent_model, ''
    if choice.action != 'route':
        return agent_model, choice.reason
    refusal = _unusable_route(choice)
    if refusal:
        return agent_model, refusal
    return choice.model, choice.reason


# ---- The verifier's verdict ---------------------------------------------------------------
# It FAILS CLOSED. An engine error once turned into a synthetic pass, and an answer nobody could
# read counted as a pass too, so a verifier told to answer in words "passed" every time.
_FAIL_WORDS = re.compile(r'(CHƯA\s+ĐẠT|KHÔNG\s+ĐẠT|KHÔNG\s+QUA|\bFAIL(ED)?\b|\bNOT\s+PASS)', re.IGNORECASE)
_PASS_WORDS = re.compile(r'(\bĐẠT\b|\bPASS(ED)?\b)', re.IGNORECASE)
_TRUTHY_PASS = ('true', 'pass', 'yes', 'đạt', '1')


def _json_in(text: str):
    """The widest {...} part of `text` as parsed JSON; {} when there is none or it does not parse."""
    span = re.search(r'\{.*\}', text, re.DOTALL)
    try:
        return json.loads(span.group(0)) if span else {}
    except json.JSONDecodeError:
        return {}


def _workflow_verdict(v_out: str, v_error: str = '') -> tuple[bool, str, str]:
    """(passed, reason, fixes) of a verifier's answer; whatever is unclear is a fail."""
    if v_error:
        # A verifier that errored certifies nothing, even when a "pass" streamed before the error.
        return False, f'Agent kiểm chứng lỗi, không kết luận được: {v_error[:200]}', ''
    answer = v_out or ''
    found = _json_in(answer)
    if isinstance(found, dict) and 'pass' in found:
        flag = found.get('pass')
        passed = flag if isinstance(flag, bool) else str(flag).strip().lower() in _TRUTHY_PASS
        return passed, str(found.get('reason') or ''), str(found.get('fixes') or '')
    # Plain words: only a clear verdict counts. The negative phrases are tried first because the
    # Vietnamese "not passed" contains the word for "passed".
    for pattern, passed in ((_FAIL_WORDS, False), (_PASS_WORDS, True)):
        if pattern.search(answer):
            return passed, answer.strip()[:300], ''
    return False, 'Agent kiểm chứng không trả kết luận đọc được (cần JSON có trường pass).', ''


def _verify_failed_message(step_no: int, agent_name: str, attempts: int, reason) -> str:
    """What the owner reads when a step still fails its check after the last retry."""
    why = ': ' + str(reason).strip()[:300] if str(reason or '').strip() else ''
    return localefmt.chu(
        f'Bước {step_no} ({agent_name}) chưa qua kiểm chứng sau {attempts} lượt{why}. Quy trình '
        'dừng ở đây, không chạy tiếp các bước sau.',
        f'Step {step_no} ({agent_name}) still failed its check after {attempts} tries{why}. The '
        'workflow stopped here and did not run the steps after it.',
    )


def _node_step_index(node) -> int:
    """Where a graph node sits in the declared step list; Studio places its text by this index."""
    info = node.metadata or {}
    return int(info.get('legacy_index', info.get('declared_index', 0)) or 0)


async def _collect_verifier(verifier, prompt) -> tuple:
    """(answer, error) of one call to a verify agent."""
    answer = error = ''
    async for event in verifier.query(prompt):
        if event['type'] == 'final':
            answer = event.get('content') or answer
        elif event['type'] == 'error':
            error = event.get('content') or error or 'engine error'
    return answer, error


# ---- One graph step -----------------------------------------------------------------------
async def _run_workflow_step(node, prompt, mk, agent_sysprompt, sink, router=None, session_id='',
                             log_run=None, learn=None) -> dict:
    """One graph step, meaning what a step of the linear runner means: agent, check, retry.

    Events go to `sink`, so the graph path streams the very SSE the linear path does.
    `log_run(slug, task, out)` writes the run log under memory/agents/<slug>/runs/; before it was
    passed here, only the linear runner logged and every graph run went unrecorded.
    """
    agent_name, system_text, model, provider = agent_sysprompt(node.agent, 'workflow')
    # Studio streams text into a step by its INDEX, not by node id. An event without `i` still
    # goes out but the page drops it, and the step stays blank.
    step_i = _node_step_index(node)
    where = {'i': step_i, 'node': node.id}

    async def emit(kind, **fields):
        await sink({'type': kind, **where, **fields})

    picked, why = _route_step_model(router, prompt, model, session_id)
    if picked != model:
        await emit('step_model', model=picked, reason=why)
        model = picked
        # The router only picks Claude or Codex models, so the stored provider no longer fits.
        # Empty, it lets _agent_model_provider work the provider out from the new model.
        provider = ""
    recall = getattr(agent_sysprompt, 'recall', None)   # the agent's own memory for this task
    recalled = await asyncio.to_thread(recall, node.agent, prompt) if recall else ''
    extra_tools = tuple((node.metadata or {}).get('tools') or ())

    def build_engine():
        return mk(system_text, model, provider, extra_tools,
                  **_step_reasoning_kw(agent_sysprompt, node.agent))

    current = recalled + prompt
    verified, attempt, reason = None, 0, ''
    while True:
        output = engine_error = ''
        # `_step_run` builds the engine itself, so a plan card that lost its sign-in can retry elsewhere.
        async for ev in _step_run(build_engine, current):
            kind = ev['type']
            if kind == 'final':
                output = ev.get('content') or output
            elif kind == 'error':
                engine_error = ev['content'] or engine_error
                await emit('step_error', content=ev['content'])
            elif kind == 'text':
                await emit('step_text', content=ev['content'])
            elif kind == 'tool_call':
                await emit('step_tool', tool=ev['name'])
        # A spent subscription is not reported as an error: the vendor's English notice arrives
        # as the answer. Unchecked it became the workflow's result, and the verifier spent one more
        # turn of the empty plan. Both runners share this check.
        exhausted = host._loi_het_luot_cua_buoc(output, engine_error, provider, agent_name)
        if exhausted:
            await emit('step_error', content=exhausted)
            return {'output': '', 'error': exhausted, 'agent_name': agent_name}
        if not node.verify_agent:
            break
        checker_name, checker_body, checker_model, checker_provider = agent_sysprompt(
            node.verify_agent, 'workflow')
        await emit('step_verify', agent=checker_name, attempt=attempt)
        # The wording is shared by every review (review_criteria.py).
        check_system = review_criteria.step_review_system(checker_body)
        check_prompt = review_criteria.step_review_prompt(prompt, output)
        checker = mk(check_system, checker_model, checker_provider,
                     **_step_reasoning_kw(agent_sysprompt, node.verify_agent))
        check_answer, check_error = await _collect_verifier(checker, check_prompt)
        verified, reason, fixes = _workflow_verdict(check_answer, check_error)
        await emit('step_verify_result', passed=verified, reason=reason, attempt=attempt)
        if log_run:
            # The verifier worked too: it saw the task and the result it judged.
            log_run(node.verify_agent, f'[kiểm chứng bước của {agent_name}] {prompt}', check_answer)
        if verified or attempt >= node.max_retries:
            break
        attempt += 1
        await emit('step_retry', attempt=attempt)
        current = review_criteria.step_retry_prompt(prompt, output, reason, fixes)
    if learn:
        output = learn(node.agent, output)   # NAOTA_LESSON lines go to memory before output moves on
    if log_run:
        log_run(node.agent, prompt, output)
    tries = attempt + 1
    if verified is False:
        # Still failing after the last retry: the node fails rather than passing its output on.
        message = _verify_failed_message(step_i + 1, agent_name, tries, reason)
        await emit('step_error', content=message)
        return {'output': '', 'error': message, 'verified': False, 'attempts': tries,
                'agent_name': agent_name}
    return {'output': output, 'verified': verified, 'attempts': tries, 'agent_name': agent_name}


# Native tools a step may add to a gated background run with `tools:`: read-only web lookups.
# Bash and Task can never be granted this way.
_STEP_NATIVE_TOOLS = ('WebFetch', 'WebSearch')


def _step_grant(extra_tools) -> tuple[list, list]:
    """(allowlist additions, native tools) for the `tools:` list of one step.

    Lower-case names are plugin tools, granted one by one through plugins_host.grant_patterns;
    each still has its own min_mode checked against the run's mode when called, so a step cannot
    raise its own level. Upper-case names are native Claude tools, and only the read-only web
    ones above are taken."""
    names = [str(raw or '').strip() for raw in extra_tools or ()]
    natives = [name for name in names if name in _STEP_NATIVE_TOOLS]
    plugins = [name for name in names if name not in _STEP_NATIVE_TOOLS and name[:1].islower()]
    return plugins_host.grant_patterns(plugins) + natives, natives


# ---- What every assistant is told ---------------------------------------------------------
def _owner_rule_note() -> str:
    """How an assistant records a lasting rule its owner gives it (NAOTA_RULE)."""
    header = agent_rules.OWNER_RULES_HEADER
    return (
        '\n# Luật chủ dặn: khi CHỦ nói rõ một luật lâu dài cho vai này ("từ giờ", "luôn", '
        '"đừng bao giờ", vd "nhắn Zalo thì không dùng markdown"), làm theo ngay VÀ kết thúc câu '
        'trả lời bằng một dòng riêng `NAOTA_RULE: <luật một câu, giữ nguyên ý chủ>`. Naota ghi vào '
        f'mục `{header}` của file bộ nhớ trên, mục này không bao giờ bị tự xoá. CHỈ dùng cho lời '
        'chủ dặn; bài học bạn tự rút ra thì vẫn là NAOTA_LESSON. Luật đã có trong mục đó thì đừng '
        'phát lại.\n'
    )


# Goes into every assistant's prompt, so each sentence has to earn its place. The model only
# proposes a lesson; Naota checks its three parts and does the writing. The example sits inside a
# sentence, never at the start of a line, so it cannot be read back as a real lesson.
_LESSON_RULE = (
    '\n# A lesson for next time\n'
    'When this turn taught you something that would help this role with a DIFFERENT job (a way of '
    "working, or a checked fact about the owner's business), end your answer with one line of its "
    'own: `NAOTA_LESSON: when: <how to recognise the situation> | do: <the step to take> | '
    'evidence: <what you saw in this turn>`. Example of the three parts: "when: a Zalo customer '
    'asks if an item is in stock | do: open the stock sheet before answering | evidence: the sheet '
    'showed size M sold out while the post still offered it".\n'
    '- Nothing worth keeping? Leave the line out; most turns need none.\n'
    '- `evidence` is something you really saw: a tool result, a figure, a correction from the '
    'owner. Naota drops a line that has none, so do not fill it with a guess.\n'
    "- At most 2 lines per answer, each under 300 characters, in the owner's language. Skip a "
    'lesson your memory already holds, unless you have new evidence; then keep its `when` and `do` '
    'word for word.\n'
    '- Naota stores the line itself (the owner does not see it in the answer) and keeps the latest '
    '{cap} lessons. Leave the memory file alone; if the owner asks you to change it, use '
    '`naota_improve` op=save.\n'
)
# Sent to EVERY agent, in chat and in workflow steps alike. It comes from a real chat: a
# specialist refused to upload a file as "outside its role", told the owner to copy the command
# to another agent, then made up a hand-over to a colleague who does not exist and promised to
# report back. A role is a way of working, not a fence around tools (agents share Naota's hub);
# the three rules below shut those three failures.
_TWO_WAYS_LINE = (
    'Chỉ hai lối đúng: làm xong ngay trong lượt và trả kết quả thật, hoặc giao việc nền / nhắc '
    'hẹn rồi nói rõ đã giao gì, kết quả về đâu. Không làm được cả hai thì nói thẳng là chưa '
    'làm.'
)
_TOOLKIT_RULES = (
    '\n# Công cụ và giới hạn thật của bạn\n'
    '- Vai trò ở trên là CHUYÊN MÔN CHÍNH, không phải hàng rào. Bạn có TOÀN BỘ bộ công cụ của '
    'Naota qua hub: đọc/ghi file trong brain (`naota_read_file`, `naota_write_file`, '
    '`naota_list_dir`), gọi các kết nối ngoài đã nối như Google Drive, Composio, POS, Zalo... '
    '(`naota_connections` để xem đang nối gì, `naota_search_tools` rồi `naota_run_tool` để '
    'gọi), chạy skill (`naota_use_skill`), giao việc nền Kanban (`naota_task`), đặt nhắc hẹn '
    '(`naota_schedule`). Việc ngoài chuyên môn mà công cụ làm được (đẩy file lên Drive, đăng '
    'bài, gửi tin) thì LÀM LUÔN bằng tool; KHÔNG từ chối vì "không phải việc của vai này" và '
    'KHÔNG bảo chủ tự đi copy lệnh sang agent khác. Việc nền (`naota_task`) CHỈ khi chủ bảo rõ '
    'một việc cần làm mà lượt này không làm xong được; bàn kế hoạch, nhắc tới chữ "việc", hay '
    'bước tiếp theo do chính bạn nghĩ ra thì KHÔNG giao việc nền, nói ra trong câu trả lời.\n'
    '- KHÔNG có cơ chế "gọi agent khác" hay "bàn giao cho đồng nghiệp". Chỉ được nói đã giao '
    'việc khi CHÍNH BẠN vừa gọi `naota_task` trong lượt này và đọc được kết quả tool trả về. '
    'Tuyệt đối không bịa tên agent, không kể rằng một agent khác "đang làm" hay "vừa phản '
    'hồi". Thiếu kết nối (ví dụ chưa nối Drive) thì kiểm tra bằng `naota_connections` trước, '
    'rồi nói đúng cái đang thiếu.\n'
    '- Lượt trả lời của bạn KẾT THÚC khi bạn nói xong, không ai đánh thức bạn làm nốt. Không '
    'hẹn "có kết quả em báo lại", "sếp chờ em chút". '
    + _TWO_WAYS_LINE
    # Owner, 2026-11-15: asked to improve, an assistant may change itself and the whole system,
    # with an undo code.
    + '\n- CHỦ bảo cải tiến (chính bạn, trợ lý khác, skill, quy trình, cả Naota): làm luôn bằng '
    '`naota_improve` (op=save có sao lưu cho file của bạn agents/<slug>.md, skill, workflow, '
    'bộ nhớ; op=source để sửa mã nguồn Naota qua GitHub; op=update để biết có bản mới mà mời chủ bấm Cập nhật), rồi '
    'báo đổi gì và mã hoàn tác. Không ai yêu cầu thì không tự sửa, chỉ đề xuất.\n'
)
# "Two ways" holds while Resonance is off for the assistant. Once it is on a third way exists
# (naota_goal), and the old line would tell the model otherwise, so the chat prompt swaps exactly
# that line, in conversations only.
_THREE_WAYS_LINE = (
    'Ba lối đúng: làm xong ngay trong lượt và trả kết quả thật; giao việc nền / nhắc hẹn rồi '
    'nói rõ đã giao gì, kết quả về đâu; hoặc, khi chủ giao trách nhiệm theo đuổi tới khi đạt, '
    'lập mục tiêu bằng naota_goal rồi nói rõ Naota làm tiếp ở nền trong hạn mức và kết quả tự '
    'về khung chat này. Không làm được lối nào thì nói thẳng là chưa làm.'
)

# Where the owner is talking from, as the closing line of an assistant's chat prompt puts it.
_OWNER_CHANNEL_WORDS = {
    'cli': 'through the Naota CLI (a terminal or HTTP /chat)',
    'telegram': 'on Telegram',
    'inbox': 'in the "Bàn với Agent" panel of the Conversations page (Hội thoại) on the Naota '
             'dashboard, right next to the chat with one customer you answer through the chatbot',
    'voice': 'in a voice call on the Naota dashboard (your chat on the Partners page, Cộng sự); '
             'what you write is read aloud, so keep it short and use no tables',
}


def _owner_channel_phrase(channel) -> str:
    return _OWNER_CHANNEL_WORDS.get(channel, 'on the Naota dashboard (the Partners page, Cộng sự)')


def _agent_chat_prompt(brain, slug, channel='dashboard', conv_sid='', skill_served=False) -> str:
    """System prompt of the OWNER talking straight to one assistant (Partners page).

    It is the prompt a workflow step gives that assistant (role, file body, skills, own memory,
    the NAOTA_LESSON rule) plus a closing line saying this is a conversation. CLAUDE.md, the
    owner's memory and the channel block stay out on purpose: the owner came to talk to that
    assistant, not to Naota wearing its hat.

    `channel` is "dashboard" (Partners page), "cli" (POST /chat with `agent`), "telegram"
    (`@<agent>` or /agent on the owner's bot), "inbox" (panel of the Conversations page) or
    "voice" (a call from the partner chat, `_voice_ask_naota`). It only changes the closing line;
    the CLI and Telegram engines add their own channel block after this prompt.
    """
    if not (host._agents_dir(brain) / f'{slug}.md').exists():
        raise FileNotFoundError(slug)
    agent_prompt = host._workflow_agent_helpers(brain, None)[1]
    pin = host._dm_session_pin(conv_sid) or {}  # through main: tests patch main._dm_session_pin
    # A conversation keeps the procedure it started with, dated by its pin or else its session row.
    # `skill_served`: only a dashboard turn on an in-process API engine reads the skill overlay.
    started = _dm_session_started(conv_sid, pin or None)
    name, prompt, _model, _provider = agent_prompt(slug, 'dm', pin.get('agent_key'), started, skill_served)
    # Resonance follows the TURN's permission. On: the hint and the "three ways" rule. Off, or
    # outside a turn: the prompt stays exactly as it was.
    if host._resonance_turn_enabled(brain):
        prompt = (prompt.replace(_TWO_WAYS_LINE, _THREE_WAYS_LINE)
                  + '\n# Resonance (on for you)\n- ' + host._RESONANCE_GOAL_HINT + '\n')
    closing = ('\n\n# Channel: you are talking directly with your owner '
               f'{_owner_channel_phrase(channel)}. Answer as in a conversation, in the language '
               'the owner is using; no task-style report unless you were given a specific job.')
    if conv_sid and channel in ('dashboard', 'voice', 'inbox'):
        # The chat id, so a chat_id/owner_chat the model passes names this chat (a voice call
        # runs in the same dashboard chat). Without it an assistant's jobs reported to Naota Core.
        closing += (f' This chat is `web:{conv_sid}`: background jobs (`naota_task`), reminders and '
                    'recurring jobs (`naota_schedule`) created here report their results back to '
                    'this very chat; reminders and recurring jobs run in your own role when they '
                    'are due.')
    if channel == 'dashboard' and conv_sid:
        closing += _DM_REACT_HINT
    return prompt + _agent_builder_block(brain) + host._agent_identity_block(name) + closing


def _background_agent_prompt(brain, slug: str) -> str:
    """Prompt of a reminder or loop made in a partner chat, so the job runs AS that assistant.

    Role, body, assets, memory and owner rules, but no procedure overlay: that belongs to a
    surface the host knows. FileNotFoundError once the assistant's file is gone, and the caller
    then runs the job as Naota."""
    if not (host._agents_dir(brain) / f'{slug}.md').is_file():
        raise FileNotFoundError(slug)
    role_prompt = host._workflow_agent_helpers(brain, None)[1](slug)[1]
    return (role_prompt + _agent_builder_block(brain)
            + '\n\n# Kênh: đây là việc nền chủ đã hẹn từ khung chat với bạn, không có ai ngồi '
            'cạnh. Kết quả bạn viết sẽ được gửi về khung chat đó.')


def _finish_background_agent_run(brain, slug: str, task: str, out: str) -> str:
    """After a background run as an assistant: lessons into its memory, the run into its log, as a
    workflow step does. Returns the cleaned text that gets posted."""
    _make, _prompt, log_run, learn = host._workflow_agent_helpers(brain, None)
    cleaned = learn(slug, out)
    try:
        log_run(slug, task, cleaned)
    except Exception as failure:  # noqa: BLE001 - the run log is a nice-to-have
        print(f'[agent bg log] {slug}: {type(failure).__name__}: {failure}', file=sys.stderr)
    return cleaned


# ---- Private chat with an assistant: session pin, procedure overlay, lessons --------------
def _resonance_store_present() -> bool:
    """Whether the identity store is open or on disk. A read must never create it."""
    if host._RESONANCE_STORE is not None:
        return True
    return (Path(cfgmod.STATE_DIR) / 'resonance.sqlite3').is_file()


def _dm_session_pin(conv_sid: str) -> dict | None:
    """The session-to-assistant pin of a private chat; None with no session, no store, or on error."""
    if not conv_sid:
        return None
    try:
        return host._resonance_store().session_pin(conv_sid) if _resonance_store_present() else None
    except Exception as failure:  # noqa: BLE001
        print(f'[dm session pin] {type(failure).__name__}: {failure}', file=sys.stderr)
        return None


def _dm_session_started(conv_sid: str, pin: dict | None = None):
    """When a private chat began: its pin, else its session row; None while neither is stored."""
    if pin and pin.get('created_at'):
        return pin['created_at']
    if not conv_sid:
        return None
    try:
        begun = (host.get_store().get_session(conv_sid) or {}).get('created_at')
        return float(begun) if begun else None
    except Exception as failure:  # noqa: BLE001
        print(f'[dm session start] {type(failure).__name__}: {failure}', file=sys.stderr)
        return None


def _text_or_empty(path) -> str:
    return path.read_text(encoding='utf-8') if path.is_file() else ''


def _agent_memory_file(brain, slug) -> Path:
    return _brain_memory_dir(brain) / 'agents' / slug / 'MEMORY.md'


def _agent_overlay(brain, slug, surface, agent_key=None, session_created_at=None,
                   skill_served=False) -> tuple:
    """(overlay id, prompt block) of the procedure the owner applied to this assistant on this
    surface, or ("", "").

    The key comes from the caller (session pin, team member, Kanban job) or else the slug's live
    identity, and is never registered here. Any failure keeps the canonical prompt: an overlay
    makes a turn better, it is never a reason for one to fail."""
    try:
        import improvement_agent
        root = host._brain_key(brain)
        agent_file = host._agent_md_path(root, slug)
        key = (agent_key or host._agent_jobs_key(root, slug)) if agent_file is not None else ''
        if not key:
            return '', ''
        memory_text = _text_or_empty(_agent_memory_file(brain, slug))

        def reconcile():
            owner = resonance_store.Principal('owner', 'owner', str(Path(root).resolve(strict=True)))
            return host._improvement_agents().reconcile(owner)

        return improvement_agent.effective_overlay(
            root, key, surface, agent_text=agent_file.read_text(encoding='utf-8'),
            memory_text=memory_text, session_created_at=session_created_at,
            skill_served=skill_served, on_drift=reconcile)
    except Exception as failure:  # noqa: BLE001
        print(f'[agent procedure] {slug}: {type(failure).__name__}: {failure}', file=sys.stderr)
        return '', ''


def _agent_procedure_block(brain, slug, surface, agent_key=None, session_created_at=None,
                           skill_served=False) -> str:
    _overlay_id, block = _agent_overlay(brain, slug, surface, agent_key, session_created_at, skill_served)
    return block


def _stage_learned_procedure(brain, slug, text, source='learn'):
    """Hook for learn.py: the staged procedure id when the assistant has an active overlay, else
    None, and the caller writes live as it always did. For an enrolled assistant a store failure
    refuses outright instead of falling back to a live write."""
    try:
        if host._improvement_read_store() is None:
            return None
        owner = resonance_store.Principal(
            'owner', 'owner', str(Path(host._brain_root(brain)).resolve(strict=True)))
        procedures = host._improvement_agents()
        if not procedures.enrolled(owner, slug):
            return None
    except Exception as failure:  # noqa: BLE001 - enrollment unknown, so no overlay is served either
        print(f'[agent procedure stage] {slug}: {type(failure).__name__}: {failure}', file=sys.stderr)
        return None
    try:
        staged = procedures.stage_learned(owner, slug, text, source=source)
    except ValueError:
        raise
    except Exception as failure:  # noqa: BLE001 - enrolled yet unstored: never write live
        print(f'[agent procedure stage] {slug}: {type(failure).__name__}: {failure}', file=sys.stderr)
        raise ValueError('agent_procedure_unavailable') from None
    return staged['procedure_id'] if staged else None


def _agent_review_proposals(agent_key: str) -> list:
    """Open self-review ideas of one assistant, drafts for the owner's procedure text."""
    try:
        store = host._pulse_store()
        return agent_review.open_proposals(store, agent_key) if store is not None and agent_key else []
    except Exception as failure:  # noqa: BLE001
        print(f'[agent review proposals] {type(failure).__name__}: {failure}', file=sys.stderr)
        return []


def _improvement_agent_key(root, slug: str, register: bool) -> str:
    if host._agent_md_path(root, slug) is None:
        return ''
    return host._agent_jobs_key(root, slug, register=register) or ''


def _improvement_read_agent(root, slug: str) -> tuple:
    agent_file = host._agent_md_path(root, slug)
    if agent_file is None:
        raise FileNotFoundError('agent_unavailable')
    return agent_file.read_text(encoding='utf-8'), _text_or_empty(_agent_memory_file(root, slug))


def _agent_builder_block(brain: str) -> str:
    """Where and how to create agents, workflows and skills, for a chat with an assistant.

    `_agent_chat_prompt` leaves out CLAUDE.md and the "LỚP AGENTIC" block, the only places these
    paths were named. Claude Code coped anyway (it runs in the brain folder and loads the
    naota-builder skill by itself), but an API engine only knows what the prompt says and answered
    that it could not create an agent. Each line here is a hub tool or a vault path any engine
    can reach.
    """
    loops = Path(host._brain_root(brain)) / 'Naota' / 'loops'
    agents, workflows, skills = host._agents_dir(brain), host._workflows_dir(brain), host._skills_dir(brain)
    return (
        '\n# Tạo năng lực mới khi chủ nhờ (mọi engine, kể cả engine API)\n'
        '- Trước khi tạo, nạp mẫu chuẩn: `naota_use_skill` name=naota-builder, rồi ghi bằng '
        f'`naota_write_file` đường dẫn TUYỆT ĐỐI: agent `{agents}/<slug>.md`, workflow '
        f'`{workflows}/<slug>.md`, skill `{skills}/<slug>/SKILL.md`, loop `{loops}/<slug>.md`.\n'
        '- Tạo trợ lý kèm model riêng, hay đổi model của trợ lý đang có: tool `naota_team` '
        'op=create_agent / op=set_agent_model (slug, model, model_provider). Chưa thấy tool thì '
        'tìm bằng `naota_search_tools`.\n'
        '- Nhắc hẹn, việc định kỳ: `naota_schedule`. Đừng nói là không tạo được khi các tool trên '
        'có sẵn.\n'
    )


def _dm_feedback_prompt(brain, slug: str, conv_sid: str) -> str:
    """The "recent feedback from the owner" block of an `agent:<slug>` turn, for this assistant
    alone (context `dm:<agent_key>`, all its private chats together).

    The key is the session pin's, else the slug's live row; nothing is created just to read.
    Empty on any error."""
    try:
        if not _resonance_store_present():
            return ''
        store = host._resonance_store()
        pin = store.session_pin(conv_sid) if conv_sid else None
        key = pin['agent_key'] if pin else (store.agent(host._brain_key(brain), slug) or {}).get('agent_key') or ''
        return feedback_projector.dm_feedback_block(host.get_store(), key) if key else ''
    except Exception as failure:  # noqa: BLE001
        print(f'[dm feedback block] {type(failure).__name__}: {failure}', file=sys.stderr)
        return ''


def _agent_project_block(slug: str, conv_sid: str) -> str:
    """The project a private chat with an assistant belongs to, for its turn; "" outside one.

    One assistant serves several projects, and a chat opened from a project in its history
    column belongs to that project. The assistant keeps its own prompt; the project adds what any
    Naota chat in it already gets (owner instructions, attached documents, what was learnt). Its
    GitHub repos reach the chat through `_inherited_repos` already."""
    if not conv_sid:
        return ''
    try:
        project_id = (host.get_store().get_session(conv_sid) or {}).get('project_id') or ''
        project = host.get_store().get_project(project_id) if project_id else None
    except Exception as failure:  # noqa: BLE001 - a store hiccup only leaves the project out this turn
        print(f'[agent project] {type(failure).__name__}: {failure}', file=sys.stderr)
        return ''
    if not project:
        return ''
    title = str(project.get('name') or '').strip()
    intro = (
        f'\n\n# Project of this chat: {title}\n'
        f'The owner put this chat in their project "{title}". You stay yourself, with your own '
        "role and voice; the project's instructions below are the owner's rules for this work and "
        'apply on top of your role. Facts, decisions and documents about the project go to the '
        f'project (`naota_project` project="{project_id}"); `agent="{slug}"` is only for '
        'documents you use across every project.'
    )
    return intro + host._project_block(project_id) + host._project_learned_block(project_id)


def _dm_lessons_prompt(brain, slug: str, conv_sid: str) -> str:
    """Private (`dm:<agent_key>`) and shared lessons of an assistant for a private turn, with the
    rule saying NAOTA_LESSON lands in the private store now. Team lessons never come in; on error
    only the rule is left."""
    lessons = ''
    try:
        key = _dm_agent_key(brain, slug, conv_sid)
        if key:
            lessons = agent_lessons.prompt_block(host._resonance_store(), key, f'dm:{key}')
    except Exception as failure:  # noqa: BLE001
        print(f'[dm lessons block] {type(failure).__name__}: {failure}', file=sys.stderr)
        lessons = ''
    # Since 2026-11-13 an assistant also keeps its own documents in order (naota_project
    # agent=<slug>). That sits in this block, which every composition shares, so dashboard, CLI
    # and Telegram turns stay identical.
    middle = f'\n{lessons}\n' if lessons else ''
    return agent_lessons.DM_LESSON_RULE + middle + project_context.AGENT_GUIDE.format(slug=slug)


def _dm_agent_key(brain, slug, conv_sid='', register=False):
    """The assistant's lasting key for the private context `dm:<agent_key>`: the session pin's,
    else the slug's live row. With `register` a missing key is issued (Auto stays off), as a
    private reaction needs. "" when none can be found."""
    try:
        if not register and not _resonance_store_present():
            return ''
        store = host._resonance_store()
        pin = store.session_pin(conv_sid) if conv_sid else None
        if pin and pin.get('agent_key'):
            return pin['agent_key']
        root = host._brain_key(brain)
        live = store.agent(root, slug)
        if live and live.get('status') == 'active':
            return live['agent_key']
        if register and host._agent_md_path(root, slug) is not None:
            owner = resonance_store.Principal('owner', 'owner', root)
            return store.agent_register(owner, slug)['agent_key']
    except Exception as failure:  # noqa: BLE001
        print(f'[dm agent key] {slug}: {type(failure).__name__}: {failure}', file=sys.stderr)
    return ''


# ---- The assistant's emoji on the owner's message -----------------------------------------
def _reaction_name_in(marker: str) -> str:
    """The known reaction a NAOTA_REACT marker names, by emoji or by word; "" for none."""
    for name, emoji in reaction_values.REACTION_EMOJI.items():
        if emoji in marker or emoji.replace('\ufe0f', '') in marker:
            return name
    word = re.search(r'NAOTA_REACT:\W*([A-Za-z_]+)', marker)
    guess = word.group(1).lower() if word else ''
    return guess if guess in reaction_values.REACTIONS else ''


# The hidden HTML block, a line of its own with its line break, then the inline form running from
# the marker to the end of its line, tried in that order.
_REACT_MARKERS = (
    re.compile(r'<!--\s*NAOTA_REACT:[\s\S]*?-->'),
    re.compile(r'^[ \t]*`?NAOTA_REACT:[^\n]*\n?', re.MULTILINE),
    re.compile(r'[ \t]*`?NAOTA_REACT:[^\n]*'),
)


def _strip_dm_react(text) -> tuple[str, str]:
    """(the text without the assistant's emoji marker, the first known reaction name or "").

    The prompt asks for `<!-- NAOTA_REACT: love -->` at the very end, a block the chat and the
    speaker already hide while streaming. Models still write a bare line, backticks, an inline
    tail after a sentence, `<love>` or the emoji itself, so every form is cut from the marker to
    the end of its line, valid or not, and none reaches the owner, the session or the memory."""
    cleaned = str(text or '')
    if 'NAOTA_REACT' not in cleaned:
        return cleaned, ''
    names = []

    def drop(match):
        if not names:
            name = _reaction_name_in(match.group(0))
            if name:
                names.append(name)
        return ''

    for marker in _REACT_MARKERS:
        cleaned = marker.sub(drop, cleaned)
    cleaned = re.sub(r'\n{3,}', '\n\n', re.sub(r'[ \t]+\n', '\n', cleaned)).strip()
    return cleaned, (names[0] if names else '')


# How the assistant reacts, explained in its chat prompt (dashboard only: the one place showing it).
_DM_REACT_HINT = (
    "\n# Emoji on the owner's message\n"
    "- Like a person pressing on a message, you may put ONE emoji on the owner's message you "
    'are answering: end your answer with `<!-- NAOTA_REACT: <name> -->`, the name one of '
    + ', '.join(reaction_values.REACTIONS)
    + '. Only when a person in your role would (thanks, praise, good or bad news, a joke); most '
    'messages get none. Still answer in words; the block is hidden from the owner.\n'
)


def _finish_agent_turn(brain, slug, user_message, final_text, conv_sid='', react_out=None) -> str:
    """End of a chat turn with an assistant; gives back the CLEAN text to store and show.

    NAOTA_LESSON lines go to the private lesson store (`dm:<agent_key>`), not MEMORY.md, so a
    private lesson cannot leak into team turns. Owner rules are recorded as before and the run
    goes to the assistant's log (memory/agents/<slug>/runs). The `NAOTA_REACT: <name>` line is
    cut too; its reaction is appended to `react_out` (a list) when one is given, and the caller
    puts it on the owner's message once the answer is saved (`_dm_agent_react`)."""
    final_text, reaction = _strip_dm_react(final_text)
    if reaction and isinstance(react_out, list):
        react_out.append(reaction)
    log_run = host._workflow_agent_helpers(brain, None)[2]
    owner_spoke = bool((user_message or '').strip())
    if owner_spoke:
        host._pulse_wake_dm(brain, slug)   # writing to the assistant wakes its private beat
    rules, text = agent_rules.extract_rules(final_text or '')
    if rules and owner_spoke:
        host._ghi_luat_chu(brain, slug, rules)
        rules = []
    # Without an owner message a NAOTA_RULE has nobody behind it: it survives only as a lesson that
    # passes the evidence check, as on the workflow and team paths.
    found, clean = host._boc_bai_hoc(text)
    lessons = [*found, *host._rules_without_owner(rules, f'dm {slug}')]
    if lessons and memory_control.learning_enabled(_brain_memory_dir(brain)):
        _store_dm_lessons(brain, slug, conv_sid, lessons)
    # With learning off the lines are still cut from the answer, only not kept.
    log_run(slug, user_message or '', clean or '')
    return clean


def _store_dm_lessons(brain, slug, conv_sid, lessons) -> None:
    key = _dm_agent_key(brain, slug, conv_sid, register=True)
    if not key:
        print(f'[dm lessons] {slug}: không tra được mã trợ lý, bỏ {len(lessons)} bài học', file=sys.stderr)
        return
    # A lesson learnt while a procedure overlay shaped this conversation names that overlay.
    started = _dm_session_started(conv_sid, host._dm_session_pin(conv_sid))
    overlay_id = _agent_overlay(brain, slug, 'dm', key, started)[0]
    refs = [f'session:{conv_sid}'] if conv_sid else []
    refs += [f'overlay:{overlay_id}'] if overlay_id else []
    try:
        agent_lessons.record_self_lessons(host._resonance_store(), agent_key=key, context_ref=f'dm:{key}',
                                          lessons_=lessons, source_refs=refs)
    except Exception as failure:  # noqa: BLE001
        print(f'[dm lessons] {slug}: {type(failure).__name__}: {failure}', file=sys.stderr)
    memory_control.note_change(_brain_memory_dir(brain))   # a promise to remember is backed by a lesson


# ---- Graph runs: ending, events, capability nodes, replanning ------------------------------
def _graph_owner_stop(canary, graph, result) -> dict | None:
    """The closing event of a graph run whose failed steps ALL still failed their check after the
    last retry, or None.

    The linear runner ends such a run with `error` + `needs_input`, which the owner can answer
    (say what is missing, or loosen the check). The graph runner used to end with `done` and an
    empty result, so a Kanban job took the step's `step_error` for an engine fault while the
    history said "done". A step broken any other way (engine error, timeout, plan limit) is not
    the owner's to answer, and a runtime stop (checkpoint, revision) is no failed step; those runs
    keep the ending they had."""
    if getattr(result, 'status', '') not in ('FAILED', 'STOPPED'):
        return None
    if getattr(result, 'stop_reason', '') in agent_runtime._RUNTIME_TERMINAL_REASONS:
        return None
    saved = None
    if getattr(result, 'task_id', ''):
        try:
            saved = canary.load_state(result.task_id)
        except Exception:  # noqa: BLE001 - nothing saved to read: the run keeps its old ending
            saved = None
    failed = [(node_id, item) for node_id, item in ((saved or {}).get('nodes') or {}).items()
              if isinstance(item, dict) and item.get('status') == 'FAILED']
    if not failed or any(item.get('verified') is not False or not item.get('error') for _id, item in failed):
        return None
    first_id, first = failed[0]
    closing = {'type': 'error', 'needs_input': True, 'content': str(first['error'])}
    node = graph.node(first_id) if graph is not None else None
    if node is not None:
        closing.update(i=_node_step_index(node), node=first_id, agent=str(node.agent or ''))
    return closing


async def _graph_run_events(queue: asyncio.Queue, task, canary, graph, end: dict):
    """The events of one graph run, in queue order, with `done` held back until the end is known.

    A run that stopped on a step still failing its check closes with the `_graph_owner_stop`
    event in place of that `done`, as the linear runner does. When the queue closes,
    `end["result"]` holds the run's result."""
    held = None
    event = await queue.get()
    while event is not None:
        if held is not None:
            yield held
        held = event if event.get('type') == 'done' else None
        if held is None:
            yield event
        event = await queue.get()
    end['result'] = await task
    stop = _graph_owner_stop(canary, graph, end['result'])
    if stop is not None or held is not None:
        yield stop if stop is not None else held


async def _run_capability_node(brain, node, approved) -> dict:
    """One capability node of a workflow, run through the hub behind `workflow_capability_guard`.

    Its arguments are STATIC, written by the workflow's author and not produced by a model, so
    this path is a notch safer than tool calls a model picks; a writing node still goes through
    the same write ledger, keeping duplicate protection and the UNKNOWN state."""
    try:
        _tools, routes = await mcp_hub.discover_all('full', vault_root=host._brain_root(brain))
    except Exception as failure:  # noqa: BLE001
        return {'output': '', 'error': f'discover_failed:{type(failure).__name__}'}
    entry = (routes or {}).get(node.capability_name or node.capability_id)
    refusal = workflow_capability_guard(node, entry, approved)
    if refusal:
        return {'output': '', 'error': refusal}
    try:
        answer = str(await entry['call'](dict(node.arguments or {})))
    except Exception as failure:  # noqa: BLE001
        return {'output': '', 'error': f'capability_error:{type(failure).__name__}'}
    if answer.startswith('ERROR:'):
        return {'output': '', 'error': 'capability_returned_error'}
    return {'output': answer[:20000]}


def _graph_node_runner(helpers, sink, run_session):
    """The model-step executor a graph run gives the runtime, bound to the helpers of one run."""
    make_engine, agent_prompt, log_run, learn = helpers

    async def run_node(node, prompt):
        if node.kind != 'model_step':
            # Capability and sub-workflow nodes belong to the runtime, and a writing node has
            # already stopped to ask before it could get here.
            return {'output': '', 'error': f'node_kind_not_executable:{node.kind}'}
        step_router = model_router.ModelRouter(cfgmod.read_settings)
        return await _run_workflow_step(node, prompt, make_engine, agent_prompt, sink,
                                        router=step_router, session_id=run_session,
                                        log_run=log_run, learn=learn)

    return run_node


_PLAN_STEP_SCHEMA_DESCRIPTION = 'Đề xuất thêm bước để đạt mục tiêu. Chỉ dùng agent/capability đã cấp.'
_PLAN_STEP_SYSTEM = (
    'Bạn lập thêm bước cho một agent đang chạy dở. CHỈ dùng agent và capability trong danh '
    'sách đã cấp. Không đủ căn cứ để làm thêm thì trả mảng rỗng - đó là câu trả lời hợp lệ và '
    'tốt hơn việc bịa ra việc.'
)


def _extra_steps_tool(agents, capabilities) -> dict:
    """The function schema a replanning model answers with; its enums allow only what was granted."""
    text = {'type': 'string'}
    proposed_step = {
        'type': 'object',
        'properties': {
            'kind': {**text, 'enum': ['model_step', 'capability']},
            'agent': {**text, 'enum': agents or ['-']},
            'capability': {**text, 'enum': capabilities or ['-']},
            'task': {**text, 'maxLength': 2000},
            'depends_on': {'type': 'array', 'items': dict(text)},
        },
        'required': ['kind'],
        'additionalProperties': False,
    }
    answer_shape = {
        'type': 'object',
        'properties': {'steps': {'type': 'array', 'maxItems': 3, 'items': proposed_step}},
        'required': ['steps'],
        'additionalProperties': False,
    }
    return {'type': 'function', 'function': {'name': 'submit_extra_steps',
                                             'description': _PLAN_STEP_SCHEMA_DESCRIPTION,
                                             'parameters': answer_shape}}


async def _plan_extra_steps(objective, summary, granted) -> list:
    """Ask a model which more steps would reach the goal, WITHIN what was granted.

    The granted agents and capabilities are in the prompt only so the model guesses less; the
    prompt is not the fence. CapabilityGrant checks each proposal again in code, and one node
    beyond the grant blocks the whole batch."""
    agents = list(granted.get('agents') or [])
    capabilities = list(granted.get('capabilities') or [])
    if not (agents or capabilities):
        return []
    open_nodes = {node_id: info for node_id, info in (summary.get('nodes') or {}).items()
                  if (info or {}).get('status') != 'COMPLETED'}
    brief = json.dumps({
        'objective': objective,
        'granted_agents': agents,
        'granted_capabilities': capabilities,
        'allows_write': bool(granted.get('allows_write')),
        'nodes_not_completed': open_nodes,
    }, ensure_ascii=False)
    provider, kind, api_key, api_model = host._chat_provider(cfgmod.read_settings().get('model', {}))
    if kind != 'api' or not api_key:
        return []   # replanning needs a controlled tool call, which the CLI engines do not take
    messages = [{'role': 'system', 'content': _PLAN_STEP_SYSTEM}, {'role': 'user', 'content': brief[:8000]}]
    try:
        planned = await engine.single_tool_plan(provider, api_key, api_model, messages, 'off',
                                                _extra_steps_tool(agents, capabilities))
    except Exception:  # noqa: BLE001 - no plan is a valid answer
        return []
    if planned.get('status') != 'ok':
        return []
    steps = (planned.get('arguments') or {}).get('steps') or []
    return [step for step in steps if isinstance(step, dict)][:3]


# Trace status per graph result; ESCALATED and STOPPED are deliberate stops, not runtime failures.
_GRAPH_TRACE_STATUS = {
    'COMPLETED': 'COMPLETED',
    'WAITING_USER': 'WAITING_USER',
    'ESCALATED': 'COMPLETED_WITH_ERROR',
    'STOPPED': 'COMPLETED_WITH_ERROR',
}


def _prepare_vault_skills(vault_root) -> None:
    """Workflow agents run with cwd=brain and, in the background, no MCP at all, so only the
    native skills under .claude/skills load. Make sure migration and mirroring happened; both
    are cheap and idempotent, and a failure is ignored."""
    try:
        system_sync.ensure_synced(vault_root)
        system_sync.mirror_skills(vault_root)
    except Exception:  # noqa: BLE001 - skills then load as they are
        pass


# ---- Run history ---------------------------------------------------------------------------
def _runs_store():
    """The workflow run history (workflow_runs.py), imported on first use like main.py did."""
    import workflow_runs
    return workflow_runs.get_store()


async def _record_run_history(gen, *, brain, slug, name, input, source, session_id, run_id=None):
    """Pass the events of one workflow run through, recording them in the run history.

    Nothing is dropped or changed except `start`, which gains a `run_id`. Wrapping here rather
    than at each caller records Partners, Kanban, reminders and loops alike with nobody having to
    remember it. `run_id` is given when CONTINUING a run that waited for approval, so its record
    is updated rather than duplicated. A stream closed halfway (stopped, client gone) is closed
    as an error in `finally` and never stays "running" for ever.
    """
    history = _runs_store()
    record_id = run_id or history.bat_dau(brain=brain, slug=slug, name=name, input=input or '',
                                          source=source or 'other', session_id=session_id or '')
    ending = None
    try:
        async for ev in gen:
            kind = ev.get('type')
            step_no = int(ev.get('i', 0)) if kind in ('step_start', 'step_done', 'step_error') else 0
            if kind == 'start':
                ev = dict(ev, run_id=record_id)
            elif kind == 'step_start':
                agent_slug = str(ev.get('agent_slug') or '')
                agent_key = await _lasting_agent_key(brain, agent_slug)
                history.ghi_buoc(record_id, step_no, agent=ev.get('agent', ''), task=ev.get('task', ''),
                                 agent_slug=agent_slug, agent_key=agent_key)
            elif kind == 'step_done':
                history.ghi_buoc(record_id, step_no, output=ev.get('output', ''), verified=ev.get('verified'))
            elif kind == 'step_error':
                history.ghi_buoc(record_id, step_no, error=ev.get('content', ''))
            elif kind == 'wait_user':
                ending = 'waiting'
                history.ket_thuc(record_id, 'waiting', task_id=str(ev.get('task_id') or ''))
            elif kind == 'error':
                ending = 'error'
                history.ket_thuc(record_id, 'error', error=str(ev.get('content') or ''))
            elif kind == 'done':
                ending = 'done'
                result_text = str(ev.get('result') or '')
                history.ket_thuc(record_id, 'done', output=result_text)
                await _observe_workflow_episode(brain, slug, record_id, input, result_text, session_id, source)
            yield ev
    finally:
        if ending is None:
            try:
                history.ket_thuc(record_id, 'error', error='dừng giữa chừng')
            except Exception:  # noqa: BLE001 - the history store is gone too; nothing left to close
                pass


async def _lasting_agent_key(brain, agent_slug) -> str:
    """The assistant's lasting key, so a later assistant reusing the slug inherits no runs."""
    if not agent_slug:
        return ''
    try:
        return await asyncio.to_thread(host._agent_jobs_key, brain, agent_slug) or ''
    except Exception:  # noqa: BLE001
        return ''


async def _observe_workflow_episode(brain, slug, record_id, input, result_text, session_id, source) -> None:
    """A finished run is one workflow episode for automatic learning."""
    try:
        await asyncio.to_thread(host._auto_learner().observe_workflow, host._brain_key(brain), slug,
                                record_id, input or '', result_text, session_id or '', source or '')
    except Exception as failure:  # noqa: BLE001
        print(f'[auto-learning workflow] {type(failure).__name__}: {failure}', file=sys.stderr)


def close_cut_workflow_runs() -> list[dict]:
    """Close the workflow runs the last restart cut short (owner, 16/11/2026: an update must not
    lose work that was in flight).

    A run still `running` when the process died used to say so for ever; now it is closed with
    the reason. What comes next depends on who started it:
    - Kanban, a reminder, a loop or a webhook: that scheduler runs the job again by itself, which
      starts a new run.
    - The owner in the workflow chat (source "web"): NOT rerun from the start, because finished
      steps may have sent or posted something and a run keeps no once-only record. The chat gets
      one stored line saying where it stopped, and Run starts it again."""
    reason = localefmt.chu('Máy chủ khởi động lại giữa chừng', 'The server restarted in the middle of this run')
    closed = _runs_store().close_cut(host._PROCESS_STARTED, reason)
    for run in closed:
        if run.get('source') == 'web' and run.get('session_id'):
            _note_cut_run_in_chat(run)
    return closed


def _note_cut_run_in_chat(run) -> None:
    done_steps = sum(1 for step in run.get('steps') or [] if step.get('output'))
    label = str(run.get('name') or run.get('slug') or '')
    note = localefmt.chu(
        f'Máy chủ khởi động lại khi quy trình "{label}" đang chạy (đã xong {done_steps} bước). '
        'Naota không tự chạy lại từ đầu, vì các bước đã xong có thể đã gửi hoặc đăng gì đó. Bấm '
        'Chạy để chạy lại.',
        f'The server restarted while the workflow "{label}" was running ({done_steps} steps '
        'done). Naota did not run it again from the start, because the finished steps may have '
        'sent or posted something. Press Run to run it again.')
    try:
        host.get_store().append_message(str(run['session_id']), 'assistant', note)
    except Exception as failure:  # noqa: BLE001 - the chat is gone; the history row still tells it
        print(f'[workflow cut note] {type(failure).__name__}: {failure}', file=sys.stderr)


async def _close_cut_workflow_runs() -> None:
    """Startup hook for `close_cut_workflow_runs`."""
    try:
        await asyncio.to_thread(close_cut_workflow_runs)
    except Exception as failure:  # noqa: BLE001 - this must never keep the server from starting
        print(f'[workflow cut runs] {type(failure).__name__}: {failure}', file=sys.stderr)


# Sources that start a workflow with nobody pressing a button. A switched-off workflow does not
# run from these; Studio and the workflow chat ("web") still run it, since the owner asked for that
# one run in person, usually to try it before switching it on.
_WORKFLOW_UNATTENDED_SOURCES = ('kanban', 'reminder', 'loop', 'webhook')


def workflow_capability_guard(node, route_entry: dict | None, approved: bool) -> str:
    """The last fence before a capability node runs; "" means it may.

    A function of its own on purpose: workflow_runtime already stops at writing nodes before this
    point, so this SECOND layer is never reached by normal runs, and a fence nobody can test is a
    fence nobody can trust.
    """
    if not route_entry or not callable(route_entry.get('call')):
        return 'capability_route_missing'
    effect = str(route_entry.get('effect') or 'read')
    if effect == 'write':
        return '' if approved else 'write_without_approval'
    return '' if effect in ('none', 'read') else f'effect_not_allowed:{effect}'


async def _execute_workflow_resume_raw(brain, slug, task_id, node_id, code, tools=None, session_id='',
                                       mode=None):
    """Pick a paused workflow up again once its node was approved; same events as /workflows/run."""
    graph = host.load_workflow_graph(brain, slug)
    trace = None if graph is None else host._CONTEXT_RUNTIME.resume_trace(task_id)
    if graph is None:
        yield {'type': 'error', 'content': 'workflow not found'}
        return
    if trace is None:
        yield {'type': 'error', 'content': localefmt.chu('Không tìm thấy hoặc không resume được task này.',
                                                         'This task was not found or cannot be resumed.')}
        return
    if await asyncio.to_thread(_waits_for_claude, brain, slug, tools, mode):
        yield {'type': 'error', 'content': cli_autoinstall.not_yet_text()}
        return
    canary = host._get_workflow_canary(brain)
    helpers = host._workflow_agent_helpers(brain, tools, mode)
    events = asyncio.Queue()
    # `events.put` is the sink itself: every node event lands on the queue drained below.
    sink = events.put
    run_node = _graph_node_runner(helpers, sink, session_id or f'wf:{slug}')

    async def run_capability(node, approved):
        return await _run_capability_node(brain, node, approved)

    async def resume_then_close():
        try:
            return await canary.resume(trace, task_id, graph, run_node, events.put,
                                       confirmed_node_id=str(node_id or ''),
                                       confirmation_code=str(code or ''),
                                       capability_runner=run_capability)
        finally:
            await events.put(None)   # wakes the reader even when resume raised

    outcome = {}
    runner = asyncio.create_task(resume_then_close())
    async for event in _graph_run_events(events, runner, canary, graph, outcome):
        yield event
    result = outcome['result']
    finished = 'COMPLETED' if result.status == 'COMPLETED' else 'COMPLETED_WITH_ERROR'
    host._CONTEXT_RUNTIME.finish(trace, finished, result.stop_reason)
    if result.status == 'WAITING_USER':
        yield {'type': 'wait_user', 'node': result.pending_node_id, 'task_id': task_id,
               'reason': result.stop_reason}


# ---- The runners themselves and the engine builder they share ----------------------------
# Tests swap these as `main.<name>`, so every call from one of them to another goes through
# `host`: the swap then reaches the other runner as well. The small wrappers below keep the
# helper names readable in the source, where tests look for the calls.
def _step_engine(step_engine, provider: str):
    return host._step_engine(step_engine, provider)


def _step_subscription_limit(output, engine_error, provider) -> dict:
    return host._step_subscription_limit(output, engine_error, provider)


def _session_block(conv_sid) -> str:
    return host._session_block(conv_sid)


def _workflow_agent_helpers(brain, tools, mode=None):
    """(make_engine, agent_prompt, log_run, learn) shared by the linear runner and the graph path.

    The two paths behave alike because they run this same code, not because one was copied
    from the other; a change here applies to both.

    `mode` is the run's permission level (e.g. a Kanban job's execution_mode). A GATED run
    (tools is not None) checks the plugin tools a step declares against it, defaulting to "auto";
    an UNGATED run gets the hub at that level, defaulting to "full".
    """
    vault_root = str(host._brain_root(brain))
    gated = tools is not None
    asked = str(mode or 'auto')
    gated_mode = asked if asked in ('suggest', 'auto') else 'auto'
    # Ungated: Kanban passes its execution_mode ("full" there); a run started from chat passes
    # nothing and belongs to the owner, so it runs at "full" like a chat turn.
    level = str(mode or 'full').strip().lower()
    ungated_mode = level if level in ('suggest', 'auto', 'full') else 'suggest'

    def effort(reasoning):
        return reasoning if reasoning in engine.REASONING_LEVELS else "off"

    def reroute_signed_out(prov):
        """(model, provider) a chat turn would use right now, or None to keep the signed-out card.

        Since 2026-11-12 an ungated step whose card lost its sign-in runs where a chat turn runs
        (`_chat_provider`: MAIN, or the next usable card) instead of failing every run until the
        owner signs in again. Nothing saved changes."""
        try:
            picked = host._chat_provider(cfgmod.read_settings().get('model', {}) or {})
            if picked[0] and picked[0] != prov:
                print(f'[workflow] {prov} is signed out: this step runs on {picked[0]}', file=sys.stderr)
                return str(picked[3] or ''), picked[0]
        except Exception as err:  # noqa: BLE001 - the step then reports the provider's own error
            print(f'[workflow] signed-out route {prov}: {type(err).__name__}: {err}', file=sys.stderr)
        return None

    def gated_codex(model, system_text, extra_tools, reasoning):
        """Gated step of an agent set to ChatGPT (owner, 2026-11-12): Codex with its rail.

        Read-only sandbox, no native shell, web, sub-agent or app tools, and the hub answers only
        the step's own tool list at the run's level (`workflow_codex`). None when that cannot be
        built (no Codex CLI, no hub profile, a tool the list cannot express); the step then takes
        the gated Claude Code path every such step used before."""
        import workflow_codex

        try:
            granted = _step_grant(extra_tools)[0]
            safe_model = host._codex_safe_model(model) if model else None
            codex = workflow_codex.build(
                cwd=vault_root, model=safe_model, instructions=system_text,
                allowed=[*tools, *granted], mode=gated_mode, apply_hub=host._apply_codex_hub,
                extra_servers=host._codex_user_mcp_servers())
        except ValueError as err:
            print(f'[workflow] restricted ChatGPT step runs on Claude Code instead: {err}',
                  file=sys.stderr)
            return None
        openai_oauth.write_codex_auth()
        host._apply_step_reasoning(codex, reasoning, codex=True)
        return codex

    def open_codex(model, system_text, reasoning):
        """Ungated ChatGPT step: the Codex CLI with the Naota hub, on the normal service tier."""
        openai_oauth.write_codex_auth()
        codex = host.CodexCLI(cwd=vault_root, tag="workflow", model=host._codex_safe_model(model),
                              instructions=system_text)
        host._apply_codex_hub(codex, vault_root)
        # Steps run in the background, so fast mode never applies to them.
        kept = [item for item in codex.extra_config if not str(item).startswith('service_tier=')]
        codex.extra_config[:] = kept + ['service_tier="default"']
        host._apply_step_reasoning(codex, reasoning, codex=True)
        return codex

    def gated_ollama(prov, model, system_text, granted, reasoning):
        """Gated step of an agent set to Ollama (local or cloud) runs on Ollama, not on Claude Code.

        The rail moves with it: the hub answers only the step's own tools
        (`workflow_codex.hub_allowlist`, Read -> naota_read_file...) at the run's level, there is
        no terminal and no fallback chain, so an unreachable Ollama fails the step with its own
        error. A grant the list cannot express refuses the step rather than widening it."""
        import workflow_codex

        runner = aux_engine._ApiAuxEngine(
            prov, str(model or ''), system_prompt=system_text, vault_root=vault_root,
            mode=gated_mode, tag='workflow', reasoning=effort(reasoning), terminal=False)
        try:
            runner.tool_allowlist = workflow_codex.hub_allowlist(granted)
        except ValueError as err:
            runner.tool_allowlist = []
            runner.refuse = localefmt.chu(
                f'Bước này chạy Ollama nhưng xin một công cụ Ollama không dùng được an toàn ({err}).',
                f'This step runs on Ollama but asks for a tool Ollama cannot use safely ({err}).')
        runner.max_wall_s = aux_engine.bg_max_wall_s()
        return runner

    def claude_step(prov, model, system_text, extra_tools, reasoning):
        """The Claude Code engine of a step, fenced when gated, hub-connected when not."""
        granted, natives = _step_grant(extra_tools) if gated else ([], [])
        allowed = [*tools, *granted] if gated else None
        claude = host.claude_engine(system_prompt=system_text, cwd=vault_root, tag='workflow',
                                    allowed_tools=allowed)
        # Only a real Claude Code model goes into this engine. Another vendor's model name here
        # used to run Claude silently on a name it does not know.
        claude.model = (model if prov == 'anthropic-cli' else '') or host._aux_model() or None
        host._apply_step_reasoning(claude, reasoning)
        if not gated:
            # Ungated (a workflow from chat, a Kanban `wf:` job at full): the Naota hub at the
            # run's level, as on the Codex branch. With only naota_vault set, plugins worked but no
            # MCP registered in Naota did, and the step stopped at its acceptance check.
            host._apply_mcp(claude, mode=ungated_mode, brain=vault_root)
            claude.naota_vault = vault_root
            return claude
        no_servers = host._empty_mcp_file()
        if no_servers:
            claude.mcp_config, claude.mcp_strict = no_servers, True
        claude.disallowed_tools = [t for t in ('Bash', 'WebFetch', 'WebSearch', 'Task') if t not in natives]
        if plugins_host.granted_plugin_tools(allowed):
            # A granted plugin tool needs the brain (images land in attachments/) and the level
            # to check its min_mode against.
            claude.naota_vault, claude.naota_mode = vault_root, gated_mode
        # Shared wall-clock cap of background forks (env NAOTA_BG_MAX_WALL_S, unlimited by
        # default): a step scanning real data may run past 300 s like a scheduled job.
        claude.max_wall_s = aux_engine.bg_max_wall_s()
        return claude

    def make_engine(sysprompt, model=None, provider="", extra_tools=(), reasoning=""):
        # An interactive step whose agent pins nothing runs on the owner's MAIN model, like a chat
        # turn (it used to fall back to Claude whatever brain was chosen). A pinned agent keeps its
        # pin. Gated runs stay on Claude Code by design except two vendors that bring their own
        # rail: ChatGPT (Codex, 2026-11-12) and Ollama.
        pinned = bool(str(model or '').strip() or str(provider or '').strip())
        from_main = not gated and not pinned
        if from_main:
            chosen = host._effective_main(cfgmod.read_settings())
            model, provider = str(chosen.get('model') or ''), str(chosen.get('provider') or '')
        prov = host._agent_model_provider(model, provider)
        signed_out = bool(host._signed_out_until(prov))
        moved = reroute_signed_out(prov) if signed_out and not gated else None
        if moved is not None:
            model, provider = moved
            from_main, signed_out = True, False
            prov = host._agent_model_provider(model, provider)
        if prov == 'openai-oauth':
            if gated and not signed_out:
                codex = gated_codex(model, sysprompt, extra_tools, reasoning)
                if codex is not None:
                    # The ChatGPT account with quota; the next one when it runs out.
                    return _step_engine(codex, "openai-oauth")
            elif not gated and (model or from_main) and host.find_codex_cli():
                return _step_engine(open_codex(model, sysprompt, reasoning), 'openai-oauth')
        if gated and prov in ("ollama", "ollama-local"):
            allowed = [*tools, *_step_grant(extra_tools)[0]]
            return gated_ollama(prov, model, sysprompt, allowed, reasoning)
        claude = claude_step(prov, model, sysprompt, extra_tools, reasoning)
        # A gated background step must stay on Claude Code: its safety rail is that CLI's own
        # allowed/disallowed tools, which another vendor's engine (tools via the hub) cannot carry.
        # This is the behaviour promised in docs/07; ChatGPT and Ollama above are the exceptions.
        if not gated and prov not in ('anthropic-cli', 'openai-oauth'):
            # Other vendors borrow the background engine builder instead of a second copy:
            # aux_engine.swap handles keys, availability, hub tools and the fallback chain. It
            # runs after naota_vault and the system prompt are set because it reads them back.
            try:
                return aux_engine.swap(claude, tag='workflow', codex_profile=host._write_codex_profile,
                                       spec={'provider': prov, 'model': model or '',
                                             "reasoning": effort(reasoning)})
            except Exception as err:
                print(f'[agent engine] {prov}: {type(err).__name__}: {err}', file=sys.stderr)
        # Claude Code runs it, on whichever Claude account has quota; only the account moves.
        return _step_engine(claude, 'anthropic-cli')

    def agent_prompt(aslug, surface=None, agent_key=None, session_created_at=None, skill_served=False):
        """(name, system prompt, model, provider) of one agent.

        `surface` (dm, team, kanban, workflow) says where the prompt runs; only with it can an
        owner-applied procedure overlay be added, narrowed by `agent_key`/`session_created_at`."""
        meta, body = host._read_md(host._agents_dir(brain) / f'{aslug}.md')
        memory = host._agent_memory(brain, aslug)
        # A large memory becomes its rules plus a map; the rest is searched per message.
        recall = host._agent_recall_prepare(brain, aslug, memory, meta)
        if recall is not None:
            memory = recall.memory_text
        # The memory block and the learning rule go in even when memory is empty: an agent never
        # told it HAS a memory never writes its first lesson. Learning happens during real work,
        # never in a background sweep.
        where = _brain_memory_dir(brain) / 'agents' / aslug / 'MEMORY.md'
        shown = meta.get('name', aslug)
        skill_names = ', '.join(meta.get('skills', []) or []) or '(không)'
        text = [
            f"Bạn là agent **{shown}**.\nVai trò: {meta.get('role', '')}\n{body}\n\n",
            f'Skills khả dụng: {skill_names}. Dùng skill khi cần.\n',
            host._agent_assets_block(brain, meta),
            f"\n# Bộ nhớ của bạn (file: {where}):\n{memory or '(chưa có ký ức nào)'}\n",
        ]
        if recall is not None and recall.indexed:
            text.append(host._AGENT_RECALL_NOTE.replace('{slug}', aslug))
        text += [_LESSON_RULE.replace('{cap}', str(host._BAI_HOC_TRAN)), _owner_rule_note(), _TOOLKIT_RULES]
        if surface:
            text.append(_agent_procedure_block(brain, aslug, surface, agent_key, session_created_at,
                                               skill_served))
        text.append('\nLàm việc trong vault. Tập trung hoàn thành nhiệm vụ, trả kết quả rõ ràng, ngắn gọn.')
        own_model = (meta.get('model') or '').strip() or None
        return shown, ''.join(text), own_model, (meta.get("model_provider") or "").strip()

    def own_reasoning(aslug):
        try:
            frontmatter = host._read_md(host._agents_dir(brain) / f'{aslug}.md')[0]
            return host._agent_own_reasoning(frontmatter)
        except Exception:  # noqa: BLE001 - an unreadable file means "no level set"
            return ''

    # Attributes rather than extra return values: the 4-tuple of agent_prompt is unpacked in many
    # places (chat, team, Kanban) that have their own rules. `own_reasoning` is read by
    # _step_reasoning_kw; `recall` gives the graph step runner, which knows the task but not the
    # brain, the recalled-memory block of one agent for one task.
    agent_prompt.own_reasoning = own_reasoning
    agent_prompt.recall = lambda aslug, query: host._agent_recall_block(brain, aslug, query)

    def log_run(aslug, task, out):
        host._log_agent_run(brain, aslug, task, out)

    def learn(aslug, out):
        """Strip NAOTA_LESSON lines from a step's output into the agent's memory; return the clean
        output so no marker reaches {{prev}} of the next step or the screen."""
        # A NAOTA_RULE in a background step has no owner speaking behind it, so it is not an owner
        # rule: it survives only as a lesson that passes the evidence gate. The owner chat path
        # (_ket_luot_agent) strips NAOTA_RULE before it gets here.
        rules, rest = agent_rules.extract_rules(out or '')
        lessons, clean = host._boc_bai_hoc(rest or '')
        lessons = [*lessons, *host._rules_without_owner(rules, f'workflow {aslug}')]
        # Learning switched off means strip but do not write.
        if lessons and memory_control.learning_enabled(_brain_memory_dir(brain)):
            host._ghi_bai_hoc(brain, aslug, lessons)
        return clean

    return make_engine, agent_prompt, log_run, learn


def _improvement_agents():
    import improvement_agent

    return improvement_agent.AgentProcedures(host._improvement_write_store(),
                                             agent_key=_improvement_agent_key,
                                             read_agent=_improvement_read_agent)


def _agent_turn_system_prompt(brain, slug, conv_sid, channel='dashboard') -> str:
    """System prompt of one private turn with an assistant (`agent:<slug>`): its chat prompt, the
    chat's project block, the session block, the owner's recent reactions to THIS assistant, and
    its private plus shared lessons.

    `channel` as in `_agent_chat_prompt`; the CLI agent turn uses this same composition."""
    parts = (
        _agent_chat_prompt(brain, slug, channel, conv_sid),
        _agent_project_block(slug, conv_sid),
        _session_block(conv_sid),
        _dm_feedback_prompt(brain, slug, conv_sid),
        _dm_lessons_prompt(brain, slug, conv_sid),
    )
    return ''.join(parts)


async def execute_workflow_graph(brain, slug, input='', tools=None, session_id='', mode=None):
    """The Phase 10 path: the linear runner's engines and prompts, but with saved state.

    Emits the events the dashboard already handles, plus `node` for tracing the graph. When the
    run is not admitted nothing is emitted at all, and the caller falls back to the linear runner.
    """
    graph = host.load_workflow_graph(brain, slug)
    if graph is None:
        return
    run_session = session_id or f'wf:{slug}'
    trace = host._CONTEXT_RUNTIME.start_turn(run_session, host._brain_root(brain), 'workflow')
    canary = host._get_workflow_canary(brain)
    admission = canary.prepare(trace, graph, run_session)
    if admission.action != 'execute':
        host._CONTEXT_RUNTIME.finish(trace, 'COMPLETED', admission.reason)
        return
    helpers = host._workflow_agent_helpers(brain, tools, mode)
    policy = agent_runtime.AgentPolicy.from_settings(cfgmod.read_settings() or {})
    replanning = graph.allows_replan and policy.admits(graph.slug, run_session)[0]
    events = asyncio.Queue()
    # `events.put` is the sink: node events go straight onto the queue drained below.
    sink = events.put
    run_node = _graph_node_runner(helpers, sink, run_session)

    async def run_capability(node, approved):
        return await _run_capability_node(brain, node, approved)

    async def run_graph():
        # Both runners take the same leading arguments.
        common = (trace, graph, input or '', run_session, run_node)
        if not replanning:
            return await canary.run(*common, sink, capability_runner=run_capability)
        planner = agent_runtime.AgentRunner(canary, cfgmod.read_settings, host._QUALITY_GATE)
        done = await planner.run(*common, _plan_extra_steps, sink, capability_runner=run_capability)
        # Carry the true status over: waiting for approval or being handed to a person are
        # ordinary endings, and squashing them into FAILED would put a lie in the trace.
        return workflow_runtime.WorkflowRunResult(done.status, done.output, done.stop_reason,
                                                  done.task_id, pending_node_id=done.output_node_id)

    async def run_then_close():
        try:
            return await run_graph()
        finally:
            await sink(None)  # the reader stops on None, even after a crash

    outcome = {}
    runner = asyncio.create_task(run_then_close())
    async for event in _graph_run_events(events, runner, canary, graph, outcome):
        yield event
    result = outcome['result']
    status = _GRAPH_TRACE_STATUS.get(result.status, 'FAILED')
    host._CONTEXT_RUNTIME.finish(trace, status, result.stop_reason)
    if result.status == 'WAITING_USER':
        yield {'type': 'wait_user', 'node': result.pending_node_id, 'task_id': result.task_id,
               'reason': result.stop_reason}


def _workflow_meta(source_file) -> dict:
    """Frontmatter of one workflow file. The async runners read it inline as main.py did; it is
    a small local file read, the same work the old code did on the loop."""
    return host._read_md(source_file)[0]


def _paused_run(task_id) -> dict:
    """The history row of a run waiting for approval, {} when there is none."""
    import workflow_runs

    return workflow_runs.get_store().tim_theo_task(task_id) or {}


_HALFWAY_STOP = (
    'Workflow dừng giữa chừng ở đường mới. Không tự chạy lại để tránh làm hai lần; bạn chạy lại'
    ' nếu cần.',
    'The workflow stopped halfway on the new path. It will not rerun by itself to avoid doing the'
    ' work twice; run it again if needed.',
)


def _waits_for_claude(brain, slug, tools, mode) -> bool:
    """True when a scheduled run would reach a step, or a check of a step, that only Claude Code can
    do while the container is still installing it.

    Asked before the first step: a workflow that stops halfway cannot be put off without doing its
    first steps again."""
    if not (claude_install_wait.comes_back() and cli_autoinstall.claude_pending()):
        return False
    make_engine, agent_prompt = host._workflow_agent_helpers(brain, tools, mode)[:2]
    for step in _workflow_meta(host._workflows_dir(brain) / f'{slug}.md').get('steps') or []:
        for agent in (step.get('agent'), (step.get('verify_agent') or '').strip()):
            if not agent:
                continue
            try:
                _name, system_text, model, provider = agent_prompt(agent, 'workflow')
                if claude_install_wait.needs_claude(make_engine(system_text, model, provider)):
                    return True
            except Exception as err:  # noqa: BLE001 - the run itself reports a step it cannot build
                print(f'[workflow] {slug}/{agent}: {type(err).__name__}: {err}', file=sys.stderr)
    return False


async def _execute_workflow_raw(brain, slug, input='', tools=None, session_id='', mode=None):
    """Run a multi-agent workflow one step at a time, YIELDING plain event dicts (no SSE framing).

    Two callers:
      - /workflows/run, when the owner presses Run in Studio (full permissions, sent on as SSE);
      - the Kanban dispatcher, unattended, with tools=SAFE_FILE_TOOLS so agents only touch files
        and the MCP set is isolated (strict, empty); a job that needs outside action stops for review.
    tools=None means full access; a list narrows the tools and isolates MCP for safe background runs."""
    source_file = host._workflows_dir(brain) / f'{slug}.md'
    if not source_file.exists():
        yield {'type': 'error', 'content': 'workflow not found'}
        return
    if await asyncio.to_thread(_waits_for_claude, brain, slug, tools, mode):
        yield {'type': 'error', 'content': cli_autoinstall.not_yet_text()}
        return
    # The Phase 10 canary has allocation 0 by default, so the linear loop is usually the only path.
    # A failure on the graph path must not sink the run: the linear runner takes over.
    spoke = False
    try:
        async for event in host.execute_workflow_graph(brain, slug, input, tools, session_id, mode):
            spoke = True
            yield event
    except Exception as err:
        print(f'[workflow graph] {type(err).__name__}', file=sys.stderr)
        if spoke:
            # The client already has events: running the linear path now would do the work a
            # second time. Report and stop; the owner decides whether to run it again.
            yield {'type': 'error', 'content': localefmt.chu(*_HALFWAY_STOP)}
            return
    else:
        if spoke:
            return
    meta = _workflow_meta(source_file)
    steps = meta.get('steps', []) or []
    if not steps:
        # Used to end as done with an empty result, as if the work had been carried out.
        title = meta.get('name', slug)
        yield {'type': 'error', 'needs_input': True, 'content': localefmt.chu(
            f"Quy trình '{title}' chưa có bước nào nên chưa chạy gì. Thêm bước ở trang Cộng sự rồi chạy lại.",
            f"The workflow '{title}' has no step yet, so nothing ran. Add a step in Studio, then run it again.")}
        return
    _prepare_vault_skills(str(host._brain_root(brain)))
    make_engine, agent_prompt, log_run, learn = host._workflow_agent_helpers(brain, tools, mode)
    yield {'type': 'start', 'workflow': meta.get('name', slug), 'steps': len(steps)}
    handed_on = ''
    for index, step in enumerate(steps):

        def event(kind, **fields):
            # Every step event carries the step index right after its type.
            return {'type': kind, 'i': index, **fields}

        agent_slug = step.get('agent', '')
        verify_slug = (step.get('verify_agent') or '').strip()
        try:
            retry_budget = int(step.get('max_retries', 1) or 0)
        except (TypeError, ValueError):
            retry_budget = 1  # not a number in the file: the usual one more try
        extra_tools = workflow_graph.step_tools(step)
        agent_name, system_text, model, provider = agent_prompt(agent_slug, 'workflow')
        task_text = workflow_runtime.fill_task(step.get('task'), input, handed_on)
        # The slug rides along so run history can tie the step to its agent.
        opening = event('step_start', agent=agent_name)
        opening.update({"agent_slug": agent_slug, "task": task_text})
        yield opening

        # Bits of the agent's own memory that fit this task (agent_recall.py).
        recalled = await asyncio.to_thread(host._agent_recall_block, brain, agent_slug, task_text)
        attempt_text = recalled + task_text
        output, reason, failure = '', '', ''  # failure: why the step broke, "" while it works
        verified, attempt = None, 0
        plan_reset: dict = {}  # when the step ran into a used-up plan, the moment it resets
        while True:
            output, engine_error = '', ''

            def build_engine():
                # A test reads these two lines whole, so the formatter leaves them as written.
                # fmt: off
                return make_engine(system_text, model, provider, extra_tools,
                                   **_step_reasoning_kw(agent_prompt, agent_slug))
                # fmt: on

            # The agent runs on its own model. `_step_run` builds the engine itself, so a plan card
            # that lost its sign-in runs the step again somewhere else (2026-11-12).
            async for ev in _step_run(build_engine, attempt_text):
                kind = ev['type']
                if kind == 'final':
                    output = ev.get('content') or output
                elif kind == 'text':
                    yield event('step_text', content=ev['content'])
                elif kind == 'tool_call':
                    yield event('step_tool', tool=ev['name'])
                elif kind == 'error':
                    engine_error = ev['content'] or engine_error
                    yield event('step_error', content=ev['content'])

            # Settle here, before any check, whether the step broke. An engine error once slid on
            # to `step_done`, so a dead step got a green tick and its raw error became the
            # workflow's result; asking a verifier about a used-up plan also wasted a turn.
            used_up = host._loi_het_luot_cua_buoc(output, engine_error, provider, agent_name)
            failure = used_up or engine_error
            if failure:
                plan_reset = _step_subscription_limit(output, engine_error, provider)
                break
            if not verify_slug:
                break

            # A SECOND agent checks the result on its own model, assuming it is wrong.
            checker_name, checker_body, checker_model, checker_provider = agent_prompt(verify_slug, 'workflow')
            yield event('step_verify', agent=checker_name, attempt=attempt)
            # Same wording as the graph path.
            check_system = review_criteria.step_review_system(checker_body)
            check_prompt = review_criteria.step_review_prompt(task_text, output)
            # fmt: off
            checker = make_engine(check_system, checker_model, checker_provider,
                                  **_step_reasoning_kw(agent_prompt, verify_slug))
            # fmt: on
            check_answer, check_error = await _collect_verifier(checker, check_prompt)
            passed, reason, fixes = _workflow_verdict(check_answer, check_error)
            yield event('step_verify_result', passed=passed, reason=reason, attempt=attempt)
            log_run(verify_slug, f'[kiểm chứng bước của {agent_name}] {task_text}', check_answer)
            verified = passed
            if passed or attempt >= retry_budget:
                break
            attempt += 1
            yield event('step_retry', attempt=attempt)
            # Evaluator-optimizer: the next try SEES the last result and the feedback and improves
            # on it, rather than a blind redo that tends to make the same mistake again.
            attempt_text = review_criteria.step_retry_prompt(task_text, output, reason, fixes)

        if failure:
            # A broken step ends the WHOLE run: no `step_done`, no `done`, and nothing passed on as
            # {{prev}}. `error` carries `i` and `agent` so the chat can name the broken step and
            # who ran it. When the engine sent no `step_error` (the used-up plan case) one is sent
            # first: it stores the reason on the step row of the run store and stops Studio's
            # spinner for that step. Consumers overwrite a single field, so nothing counts twice.
            if failure != engine_error:
                yield event('step_error', content=failure)
            closing = event('error', agent=agent_name, content=failure)
            if plan_reset:
                closing["limit"] = plan_reset  # the Kanban queue waits for this reset
            yield closing
            return
        # Lessons come out of the text (into memory) before it is logged or passed on as {{prev}}.
        output = learn(agent_slug, output)
        if verified is False:
            # The last retry still failed its check. This used to count as done, ending the run as
            # "done" with the verdict lost; now the run stops and goes to a person.
            log_run(agent_slug, task_text, output)
            message = _verify_failed_message(index + 1, agent_name, attempt + 1, reason)
            yield event('step_error', content=message)
            yield event('error', agent=agent_name, content=message, needs_input=True)
            return
        handed_on = output
        yield event('step_done', agent=agent_name, output=output, verified=verified)
        log_run(agent_slug, task_text, output)
    yield {'type': 'done', 'result': handed_on}


async def run_and_record(brain, slug, input, tools, session_id, source, stored_input, mode):
    """Run a workflow AND record its history (main.execute_workflow, every caller comes there).

    `stored_input` is the text to RECORD when it differs from what the engine receives: automatic
    context (documents attached to the chat, pinned file contents) must reach the engine but is not
    what the user typed, and stored as-is the history would show a wall of documents instead of the
    request. None records exactly what the engine got."""
    source_file = host._workflows_dir(brain) / f'{slug}.md'
    if not source_file.exists():
        yield {'type': 'error', 'content': 'workflow not found'}
        return
    meta = _workflow_meta(source_file)
    title = meta.get('name', slug)
    if source in _WORKFLOW_UNATTENDED_SOURCES and workflow_graph.workflow_status(meta) != 'active':
        # The status was never read here before, so a workflow the owner had switched off still
        # ran from Kanban or a reminder.
        refusal = localefmt.chu(
            f"Quy trình '{title}' đang tắt nên không chạy nền. Bật nó ở trang Cộng sự rồi chạy lại"
            ' việc này.',
            f"The workflow '{title}' is switched off, so it does not run in the background. Switch"
            ' it on in Studio, then rerun this job.')
        yield {'type': 'error', 'needs_input': True, 'content': refusal}
        return
    events = host._execute_workflow_raw(brain, slug, input, tools, session_id, mode)
    record = _record_run_history(events, brain=host._brain_key(brain), slug=slug, name=title,
                                 input=input if stored_input is None else stored_input,
                                 source=source, session_id=session_id)
    async for ev in record:
        yield ev


async def execute_workflow_resume(brain, slug, task_id, node_id, code, tools=None,
                                  session_id='', source='other', mode=None):
    """Continue a run waiting for approval, recording into the SAME `waiting` history row."""
    paused = _paused_run(task_id)
    source_file = host._workflows_dir(brain) / f'{slug}.md'
    meta = _workflow_meta(source_file) if source_file.exists() else {}
    events = _execute_workflow_resume_raw(brain, slug, task_id, node_id, code, tools, session_id, mode)
    record = _record_run_history(
        events, brain=host._brain_key(brain), slug=slug, name=meta.get('name', slug),
        input=paused.get('input', ''), source=source,
        session_id=session_id or paused.get('session_id', ''), run_id=paused.get('id'))
    async for ev in record:
        yield ev


# ---- Routes ---------------------------------------------------------------------------------
def _sse_stream(events):
    """An async iterator of event dicts as a server-sent-events response."""
    async def frames():
        async for ev in events:
            yield f'data: {json.dumps(ev, ensure_ascii=False)}\n\n'

    return StreamingResponse(frames(), media_type='text/event-stream',
                             headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})


@router.get('/workflows/resume')
async def resume_workflow(task_id: str = Query(...), node: str = Query(...), code: str = Query(...),
                          slug: str = Query(...), brain: str = Query('brain')):
    """Approve a waiting node and continue. A wrong code leaves the workflow where it is."""
    return _sse_stream(host.execute_workflow_resume(brain, slug, task_id, node, code))


@router.get('/workflows/runs')
def workflow_runs_list(brain: str = Query('brain'), slug: str = Query(''), limit: int = Query(20)):
    """Workflow run history, newest first, in short form (without full results)."""
    rows = _runs_store().gan_nhat(host._brain_key(brain), slug=slug or None,
                                    limit=min(max(int(limit or 20), 1), 100))
    return {'runs': rows}


@router.get('/workflows/runs/{run_id}')
def workflow_runs_get(run_id: str):
    record = _runs_store().lay(run_id)
    return record if record else JSONResponse({'error': 'not found'}, status_code=404)


@router.get('/workflows/run')
async def run_workflow(slug: str = Query(...), brain: str = Query('brain'), input: str = Query('')):
    """Run a workflow from Studio with full permissions, streaming progress as SSE."""
    if (host._workflows_dir(brain) / f'{slug}.md').exists():
        return _sse_stream(host.execute_workflow(brain, slug, input))
    return JSONResponse({'error': 'workflow not found'}, status_code=404)


# Starter agents, already in the "Nội dung" group: a new brain shows a meaningful group column
# straight away instead of three agents under "Chung" that make grouping look broken.
_STARTER_AGENTS = (
    ('Researcher', 'Chuyên nghiên cứu, tìm tư liệu và tổng hợp nguồn đáng tin cậy.', ['deep-research'],
     'Bạn tìm 5-7 nguồn chất lượng, trích dẫn rõ ràng, tổng hợp insight chính.'),
    ('Writer', 'Chuyên viết bài chuẩn SEO và hấp dẫn từ tư liệu nghiên cứu.', ['salepage-16-buoc'],
     'Bạn viết bài có cấu trúc, hook mạnh, dùng tư liệu được cung cấp.'),
    ('Kiểm chứng viên', 'Đánh giá độc lập - luôn giả định kết quả SAI và phải chứng minh.', [],
     'Bạn KHÔNG tạo nội dung, chỉ ĐÁNH GIÁ. Mặc định kết quả đang sai/thiếu. Kiểm tra thực tế: có '
     'bám nhiệm vụ không, có bịa/thiếu dẫn chứng không, có lỗi rõ ràng không. Khắt khe nhưng công '
     'bằng.'),
)
_STARTER_WORKFLOW_STEPS = (
    {'agent': 'researcher', 'task': 'Nghiên cứu kỹ chủ đề: {{input}}. Tìm nguồn, tổng hợp insight chính.'},
    {'agent': 'writer', 'task': "Viết một bài hoàn chỉnh về '{{input}}' dựa trên nghiên cứu sau:\n{{prev}}",
     'verify_agent': 'kiem-chung-vien', 'max_retries': 2},
)


@router.post('/studio/seed')
async def studio_seed(brain: str = Form('brain')):
    """Create a starter set of agents and one workflow to begin with."""
    await asyncio.to_thread(_write_starter_set, brain)   # file writes stay off the event loop
    return {'ok': True}


def _write_starter_set(brain) -> None:
    agents_folder = host._agents_dir(brain)
    for title, role, skills, prompt in _STARTER_AGENTS:
        agent_slug = host._ascii_slug(title)
        meta = {'type': 'agent', 'name': title, 'slug': agent_slug, 'role': role,
                'skills': list(skills), 'model': 'sonnet', 'updated': host._today()}
        agent_tags.write_tags(meta, ['Nội dung'])   # agents are grouped by tag (agent-tags)
        host._write_md(agents_folder / f'{agent_slug}.md', meta, prompt)
    workflow = {
        'type': 'workflow', 'name': 'Research → Write (có kiểm chứng)', 'slug': 'research-and-write',
        'status': 'active', 'group': 'Nội dung',
        'description': 'Nghiên cứu → viết bài → kiểm chứng độc lập, tự sửa nếu chưa đạt.',
        'steps': [dict(step) for step in _STARTER_WORKFLOW_STEPS], 'updated': host._today(),
    }
    host._write_md(host._workflows_dir(brain) / 'research-and-write.md', workflow, workflow['description'])
