"""Host side of team chats and of the per-assistant judge, next to main.py.

Here: plan-account rotation for workflow steps and team turns, the checks behind a gated Team
step, the usage line of a member turn, the leader's admin commands, team notices, the judge (its
store, hooks and private-chat release), the learned-knowledge mirror loop, team documents and
skills, and what a department mandate may read. Also the engine factory of a team member, the
member lookup by durable key and the Codex config readers.

This module reads main.py's names through ``host`` each time it needs one, so a test that patches
``main.<name>`` reaches the code here too. That holds for the functions that live here and are
patched on main (``_team_engine_for``, ``_team_agent_info``, ``_codex_user_mcp_servers``): wherever this module calls one of them it goes through ``host``.
main.py hands its namespace over in ``register`` and imports these functions back under their old
names.
"""
import asyncio
import contextlib
import os
import re
import sys
import time
import uuid
from pathlib import Path
from typing import NamedTuple

import agent_judge
import agent_judge_store
import agent_ledger
import agent_lessons
import agent_rules
import agent_tags
import aux_engine
import claude_cli
import coding_store
import config as cfgmod
import connect_health
import inbox
import learned_mirror
import limit_learner
import localefmt
import mcp_hub
import mcp_store
import model_routing
import naota_core
import openai_oauth
import plan_accounts
import plan_ban
import project_context
import resonance_store
import skill_router
import steer_inbox
import team_engine
import team_gate
import team_runner
import turn_context
import usage_store


class MainNames:
    """main.py's globals as attributes, looked up on every access and never cached."""

    def __init__(self):
        self.names = {}

    def __getattr__(self, name):
        names = self.__dict__.get('names') or {}
        if name in names:
            return names[name]
        raise AttributeError(f'main.py has no {name!r}')


host = MainNames()


class TeamHostDeps(NamedTuple):
    namespace: dict  # globals() of main.py


def register(app, deps):
    """Take main.py's namespace and add the learned-mirror startup hook at its old place."""
    host.names = deps.namespace
    app.on_event('startup')(_learned_mirror_loop)


def _model_settings():
    return cfgmod.read_settings().get('model') or {}


def _warn(label, exc):
    print(f'{label}: {type(exc).__name__}: {exc}', file=sys.stderr)


def _text_of(event):
    return str((event or {}).get('content') or '')


# ================================================================ a member's memory and effort


def member_recall_block(root, agent_key, query):
    """The [RECALLED MEMORY] block of one member for this turn (agent_recall.py), or ''."""
    try:
        member = host._resonance_store().agent_by_key(root, agent_key)
    except Exception:  # noqa: BLE001 - without a registry there is nothing to recall
        return ''
    slug = (member or {}).get('slug')
    return host._agent_recall_block(root, slug, query).rstrip() if slug else ''


# Cards that take the effort level through a setting of their own instead of the prompt.
EFFORT_SETTING_CARDS = ('openai-oauth', 'grok-cli', 'antigravity-cli')


def apply_member_effort(eng, level, prompt, prov=''):
    """Make `eng` think at the member's own level and give back the prompt to send.

    ChatGPT (Codex), Grok Build and Antigravity get their effort setting through `prov`, Claude
    Code its effort flag (or the legacy prompt keyword), API engines `reasoning`; any other engine
    keeps its default."""
    if prov in EFFORT_SETTING_CARDS:
        host._link_effort(eng, prov, level)
    elif hasattr(eng, 'effort'):
        prompt = host._cli_do_sau(eng, level, prompt)
    elif hasattr(eng, 'reasoning'):
        with contextlib.suppress(Exception):
            eng.reasoning = level
    return prompt


# ================================================================ can a gated step run here

# Only a name like this can be spelled in a `-c mcp_servers.<name>.enabled=false` override.
CODEX_SERVER_NAME = re.compile('[A-Za-z0-9_-]+')
_NO_PRETOOL_HOOK = ('bản claude-agent-sdk đang cài chưa có móc PreToolUse nên Naota không chặn được'
                    ' công cụ trước khi chạy')
_HUB_OFF = 'MCP Hub đang tắt nên Codex gọi thẳng các kết nối, không qua cổng duyệt của Naota'


def gate_refusal(reason):
    return dict(ok=False, approved_actions=False, reason=reason)


def _codex_blockers():
    """Why Codex cannot take a gated step on this machine, or None.

    The user's own top-level Codex servers are switched off for the gated process
    (mcp_hub.dat_codex_team_gated) instead of refusing the step (field report: `node_repl`). What
    still blocks is a name no override can spell, or a server inside Naota's own profile."""
    if not host._hub_enabled():
        return gate_refusal(_HUB_OFF)
    odd_names = [n for n in host._codex_user_mcp_servers() if not CODEX_SERVER_NAME.fullmatch(n)]
    stuck = odd_names + list(host._codex_profile_mcp_servers())
    listed = ', '.join(stuck[:5])
    message = (f'Codex trên máy này có MCP riêng ngoài Naota ({listed}) mà Naota không tắt riêng'
               ' cho lượt này được')
    return gate_refusal(message) if stuck else None


def _grok_refuses_tools():
    """Whether the installed Grok Build can deny a tool call (an unknown build cannot)."""
    with contextlib.suppress(Exception):
        import grok_cli

        return bool(grok_cli.co_co('--deny'))
    return False


def gate_support(provider):
    """Can a gated Team step run on `provider` with what this machine really has? The last word is
    team_gate.provider_support; the checks here feed it."""
    card = str(provider or aux_engine.CLAUDE)
    if card == aux_engine.CLAUDE:
        from claude_sdk_engine import ClaudeSDK

        if not ClaudeSDK.pre_tool_hooks_supported():
            return gate_refusal(_NO_PRETOOL_HOOK)
    blocked = _codex_blockers() if card == aux_engine.CODEX else None
    if blocked:
        return blocked
    can_deny = _grok_refuses_tools() if card == aux_engine.GROK_CLI else True
    sandbox = claude_cli.codex_sandbox_cho_mode('auto')
    return team_gate.provider_support(card, codex_sandbox=sandbox, grok_deny=can_deny,
                                      api_providers=tuple(aux_engine.API_PROVIDERS))


def _gate_usable(card, settings):
    with contextlib.suppress(Exception):  # a probe that fails just leaves this card out
        return gate_support(card)['ok'] and aux_engine.availability({'provider': card}, settings)[0]
    return False


def gate_alternatives(current, settings):
    """Names of connected cards a refused gated step could move to on THIS machine, `current` left
    out (on Docker that keeps out a Codex with no sandbox). Grok Build and Antigravity are refused
    everywhere by team_gate.provider_support, so they are never probed."""
    cards = (aux_engine.CLAUDE, aux_engine.CODEX, *aux_engine.API_PROVIDERS)
    usable = [card for card in cards if card != current and _gate_usable(card, settings)]
    extra = {'ollama-local': 'Ollama Local'}
    return [host._TG_NHAN_NGAN.get(card) or extra.get(card, card) for card in usable]


# ================================================================ usage of a member turn


def record_member_usage(provider, model, outcome, *, execution=None, status=None,
                        expected_requests=None):
    """Write one member turn into the usage ledger (Settings > Usage, usage-events.jsonl) as a chat
    turn does; before this, team runs on Claude Code or Codex never showed there. An API engine
    already logs each model call itself (`_ApiAuxEngine`), so it only adds the execution event. A
    broken ledger never fails the turn."""
    try:
        card = str(provider or '')
        if card in aux_engine.API_PROVIDERS:
            _log_api_execution(card, model, execution, status, expected_requests)
        else:
            _log_cli_turn(card, model, outcome, execution, status)
    except Exception as exc:  # noqa: BLE001
        usage_store.note_telemetry_error(execution)
        _warn('[team usage]', exc)


def _log_api_execution(card, model, execution, status, expected_requests):
    if execution:
        errors = usage_store.telemetry_errors(execution['team_id'], execution.get('task_id'),
                                              execution.get('execution_id'))
        usage_store.record(card, model or '?', None, None, execution=execution, event_kind='execution',
                           status=status, expected_requests=expected_requests, telemetry_errors=errors)


def _log_cli_turn(card, model, outcome, execution, status):
    spent_in, spent_out = outcome.tokens_in, outcome.tokens_out
    if execution or spent_in or spent_out:
        cost = getattr(outcome, 'cost_usd', None)
        usage_store.record(card, model or '?', spent_in, spent_out, cost,
                           execution=execution, event_kind='cli_fallback', status=status)


# ================================================================ plan accounts of a step or turn


def aim_at_plan_account(eng, provider):
    """Point the engine of a team turn or workflow step at the plan account due now, the way chat
    and background work do, and give back that account id.

    Up to 10/11/2026 these engines always took account 1, so once it reached its weekly limit every
    member reported the limit while the card's other account still had quota. API engines and
    single-account cards are left alone, and a failure here never stops the turn."""
    try:
        return plan_accounts.apply(eng, provider, _model_settings())
    except Exception as exc:  # noqa: BLE001
        _warn(f'[plan accounts] step {provider}', exc)
        return plan_accounts.MAIN


def plan_limit_hit(provider, text):
    """(True, reset epoch) when `text` says the subscription plan ran out, otherwise (False, 0.0).
    The chat turn's detector decides, and only plan CLIs have a plan that can run out."""
    hint = host._NHA_SANG_ENGINE.get(str(provider or ''), '')
    if hint and str(text or '').strip():
        try:
            found = limit_learner.parse_subscription_limit(text, engine_hint=hint)
            if found is not None:
                return True, float(getattr(found, 'reset_epoch', 0) or 0)
            if hint == 'grok-cli':
                # Grok has no fixed sentence for it, so plain quota wording counts, as in chat.
                import plan_limits

                return bool(plan_limits.la_het_han_muc(text)), 0.0
        except Exception as exc:  # noqa: BLE001 - one failure must not turn into two
            _warn(f'[plan accounts] step limit {provider}', exc)
    return False, 0.0


def rest_and_pick_next_account(provider, eng, text):
    """After a team turn or workflow step failed with `text`: if the plan account ran out, rest it
    (chat, background work and later steps skip it too) and give back the next runnable account of
    the SAME card as {"id", "status"}. {} for any other error or when no other account can run;
    never another card, since these turns stay on the model chosen for them."""
    card = str(provider or '')
    exhausted, reset_at = plan_limit_hit(card, text)
    if not exhausted:
        return {}
    tired = getattr(eng, 'account_id', None)
    if not isinstance(tired, str) or not tired:
        tired = plan_accounts.MAIN
    host._note_pin_limit(host._NHA_SANG_ENGINE[card], reset_at, account=tired)
    try:
        return _next_account(card, tired)
    except Exception as exc:  # noqa: BLE001 - the turn falls back to the provider's own error
        _warn(f'[plan accounts] step next {card}', exc)
        return {}


def _next_account(card, tired):
    models = _model_settings()
    fresh = None
    if plan_accounts.in_use(card) and plan_accounts.has_extra(models, card):
        fresh = plan_accounts.pick(models, card)
    if not fresh or fresh['id'] == tired:
        return {}
    return {'id': fresh['id'], 'status': _account_switch_note(models, card, tired, fresh['id'])}


def _account_switch_note(models, card, tired, fresh):
    old_no, old_label = host._route_account_no(models, card, tired)
    new_no, new_label = host._route_account_no(models, card, fresh)
    name = host._route_name(card)
    return localefmt.chu(
        f"Đang dùng {name} ({new_label or f'tài khoản {new_no}'}) vì "
        f"{old_label or f'tài khoản {old_no}'} hết lượt.",
        f"Using {name} ({new_label or f'account {new_no}'}) because "
        f"{old_label or f'account {old_no}'} is out of quota.",
    )


# ================================================================ which model a member turn uses


def own_model_available(spec, settings=None):
    """`aux_engine.availability` for an assistant's own model that also honours the signed-out mark
    (2026-11-12): a plan card known to have lost its sign-in cannot run it, so
    `team_engine.choose_spec` moves the turn to the main model and says why. The reason is part of
    that Vietnamese note."""
    card = str((spec or {}).get('provider') or '')
    if not host._signed_out_until(card):
        return aux_engine.availability(spec, settings)
    name = host._route_name(card)
    if plan_ban.paused(card):
        why = f'{name} tạm ngắt vì một tài khoản bị nhà cung cấp khoá, xem trang Chọn Models'
    elif card == 'anthropic-cli' and not float(host._SIGNED_OUT.get(card, 0) or 0) > time.time():
        # The CLI says "not signed in", which may mean it never was (see _route_view).
        why = f'{name} chưa đăng nhập, cần đăng nhập ở trang Chọn Models'
    else:
        why = f'{name} mất đăng nhập, cần đăng nhập lại ở trang Chọn Models'
    return False, why


def _stand_in_card(models, conf, main_card, tools):
    connected = host._routing_connected_ids(conf)
    fits = team_engine.tools_supported if tools else team_engine.text_only_supported
    for card in host._routing_order(models, connected):
        usable = card != main_card and card in connected and fits(card)
        if usable and host._route_ready(models, card):
            return {'provider': card, 'model': model_routing.profile(models, card).get('model') or ''}
    return None


def fallback_main_model(settings, tools=False):
    """The main model a member turn falls back to when its own cannot run: MAIN when it is ready,
    otherwise the first ready card, in usage order, that supports this kind of turn.

    Seen in the field: Claude Code (MAIN) and ChatGPT signed out, Antigravity signed in, and members
    "fell back" to the very Claude Code that could not run. Text-only turns run on Claude Code,
    ChatGPT or API cards (`team_engine.text_only_supported`); turns with tools also on Grok Build
    and Antigravity."""
    conf = settings or {}
    main_spec = host._effective_main(conf)
    models = conf.get('model') or {}
    stand_in = None
    try:
        if not host._route_ready(models, main_spec['provider']):
            stand_in = _stand_in_card(models, conf, main_spec['provider'], tools)
    except Exception as exc:  # noqa: BLE001 - MAIN runs and reports its own error
        _warn('[team] fallback card', exc)
    return stand_in or main_spec


def member_turn_level(info, used, settings):
    """Thinking level of one member turn: the member's own, on its own model or on the main model
    it follows on purpose. When the turn changed card (a `choose_spec` note) or the followed main
    model is out of quota and another card stands in, that card's Models page level applies."""
    own_level = (info or {}).get('reasoning') or host.AGENT_REASONING_DEFAULT
    ran_on = used or {}
    if ran_on.get('source') == 'main':
        card = str(ran_on.get('provider') or '')
        if ran_on.get('note') or card != host._effective_main(settings or {}).get('provider'):
            return host._chat_reasoning((settings or {}).get('model') or {}, card)
    return own_level


def rest_after_member_failure(provider, eng, error):
    """`rest_and_pick_next_account` for a failed member turn, counting only errors the ENGINE
    reported (not a tool call refused by the text-only contract, nor an empty answer).

    Since 2026-11-12 an error showing the plan lost its sign-in marks the card (`_note_signin_lost`).
    The turn does not move then (no fallback chain); while the mark lasts a retry is built on the
    main model (`own_model_available`)."""
    reported = isinstance(error, team_runner.EngineOutcomeError)
    if not reported or error.kind not in ('final_error', 'error_event'):
        return {}
    if not host._signin_lost_text(provider, error.detail):
        return rest_and_pick_next_account(provider, eng, error.detail)
    account = getattr(eng, 'account_id', None)
    account = account if isinstance(account, str) and account else None
    host._note_signin_lost(provider, account=account, text=error.detail)
    return {}


# ================================================================ a workflow step on a plan card

# A step's text is held back while shorter than this, or while it reads like the provider's
# out-of-quota sentence (Claude Code prints that sentence as text before sending it as the answer).
HOLD_BACK_CHARS = 80


class PlanRotation:
    """Wraps the engine of ONE workflow step on a plan card with several accounts (10/11/2026).

    A step once ran on account 1 only and stopped the run with "the plan is out of quota" while
    another account still had some. Now the tired account rests and, when the step has neither
    shown text nor called a tool yet, it runs again at once on the card's next account. A step
    that already acted never runs twice: its error shows as before, the account still rests, and
    the next run picks another account. The provider never changes, so a gated run keeps its limits.

    Reading or setting an attribute goes straight to the wrapped engine."""

    def __init__(self, engine, provider):
        vars(self).update(_engine=engine, _provider=str(provider or ''))

    def __getattr__(self, name):
        return getattr(vars(self)['_engine'], name)

    def __setattr__(self, name, value):
        setattr(vars(self)['_engine'], name, value)

    def _is_limit(self, text, whole=False):
        """With `whole` the text is the engine's own error; otherwise it must be the quota sentence."""
        return (whole or host._het_luot_ap_dao(text)) and plan_limit_hit(self._provider, text)[0]

    def _undecided(self, text_so_far):
        return len(text_so_far.strip()) < HOLD_BACK_CHARS or self._is_limit(text_so_far)

    async def _spare_account(self, event, kind, inner):
        said = _text_of(event)
        engine_error = kind == 'error' or bool(event.get('is_error'))
        if self._is_limit(said, whole=engine_error):
            return await asyncio.to_thread(rest_and_pick_next_account, self._provider, inner, said)
        return None

    async def _move_to(self, spare, events, inner, thread_before):
        with contextlib.suppress(Exception):  # the refused run is over either way
            await events.aclose()
        if hasattr(inner, 'session_id'):
            # The refused run's own thread belongs to the tired account.
            inner.session_id = thread_before
        await asyncio.to_thread(plan_accounts.use, inner, self._provider, spare['id'])
        print(f'[plan accounts] workflow step: {self._provider} account out of quota, running again on '
              f"{spare['id']}", file=sys.stderr)

    async def query(self, prompt):
        inner = vars(self)['_engine']
        moves = 0
        while True:
            thread_before = getattr(inner, 'session_id', None)
            withheld, text_seen, released, spare = [], '', False, None
            events = inner.query(prompt)
            async for event in events:
                kind = (event or {}).get('type')
                if kind == 'text' and not released:
                    withheld.append(event)
                    text_seen += _text_of(event)
                    if self._undecided(text_seen):
                        continue
                elif kind in ('final', 'error') and not event.get('resume_failed'):
                    spare = await self._spare_account(event, kind, inner)
                    if spare and not released and moves < host.REROUTE_MAX_HOPS:
                        break
                    spare = None
                if not released:
                    # The first event to go out lets what was held before it go first, in order.
                    released = True
                    for earlier in [held for held in withheld if held is not event]:
                        yield earlier
                    withheld = []
                yield event
            if spare is not None:
                await self._move_to(spare, events, inner, thread_before)
                moves += 1
                continue
            # No move: whatever is still held is shown after all.
            for earlier in withheld:
                yield earlier
            break


# Step events that do not yet tell whether the step can run.
UNDECIDED_STEP_EVENTS = ('session', 'retry', 'status')


def _still_unclear(kind, written):
    if kind == 'text':
        return len(written.strip()) < HOLD_BACK_CHARS
    return kind in UNDECIDED_STEP_EVENTS


async def _second_engine(build, first, provider, refusal, stream):
    """Mark the lost sign-in and build the step again; None when there is no other route."""
    with contextlib.suppress(Exception):  # the refused stream is over anyway
        await stream.aclose()
    account = getattr(first, 'account_id', None) or None
    if not isinstance(account, str):
        account = None
    detail = refusal if isinstance(refusal, str) else ""
    await asyncio.to_thread(host._note_signin_lost, provider, account, None, detail)
    try:
        again = build()
    except Exception as exc:  # noqa: BLE001 - the first refusal stands
        print(f'[workflow] rebuilding the step after {provider} lost its sign-in failed: '
              f'{type(exc).__name__}: {exc}', file=sys.stderr)
        return None
    again_account = getattr(again, 'account_id', None)
    same_route = (getattr(again, 'account_provider', None) == provider
                  and (again_account if isinstance(again_account, str) else None) == account)
    return None if same_route else again  # same provider on the same account: nowhere else to go


async def stream_step(build, prompt):
    """Stream one workflow step whose engine comes from `build()` (`_mk` of `_workflow_agent_helpers`).

    A plan-card engine gets exactly one second chance: when the card refuses because its sign-in is
    gone, before the step wrote real text or called a tool, the card is marked (`_note_signin_lost`)
    and `build()` runs again. By then `_mk` routes elsewhere (the chat route for an ungated step,
    gated Claude Code for a gated ChatGPT step, the next account of a multi-account card). Work that
    already happened never repeats (spec 2.7); with nowhere else to go the refusal shows unchanged.
    Engines that are not plan cards stream as they are."""
    first = build()
    provider = getattr(first, 'account_provider', None)
    plan_card = isinstance(provider, str) and provider in host._ROUTING_PLAN_PROVIDERS
    stream = first.query(prompt)
    held = []  # kept back until the step clearly runs
    written = ''
    passing = not plan_card
    refusal = False  # True, or the engine's error text, once the sign-in is known to be gone
    async for item in stream:
        if passing:
            yield item
            continue
        held.append(item)
        kind = (item or {}).get('type')
        content = _text_of(item)
        if kind == 'error' and not item.get('resume_failed') and host._signin_lost_text(provider, content):
            refusal = content or True  # only an engine error can tell the account was locked
            break
        if kind == 'final' and host._signin_lost_text(provider, content, answer=True):
            refusal = True
            break
        if kind == 'text':
            written += content
        if not _still_unclear(kind, written):
            passing = True
            while held:
                yield held.pop(0)

    retry = await _second_engine(build, first, provider, refusal, stream) if refusal else None
    if retry is None:
        for item in held:  # nothing left to try: what the engine said still shows
            yield item
    else:
        label = (getattr(retry, 'account_provider', None) or getattr(retry, 'provider', None)
                 or type(retry).__name__)
        print(f'[workflow] step: sign-in gone on {provider}, running it again on {label}',
              file=sys.stderr)
        async for item in retry.query(prompt):
            yield item


# ================================================================ the leader's admin commands


def _free_agent_slug(folder, stem):
    """`stem`, else stem-2, stem-3...: the first that is neither a Naota Core slug nor a file."""
    def taken(slug):
        return naota_core.is_core_slug(slug) or (folder / f'{slug}.md').exists()

    suffix = 1
    slug = stem
    while taken(slug):
        suffix += 1
        slug = f'{stem}-{suffix}'
    return slug


def _agent_file(root, slug):
    """(frontmatter, body, path) of an assistant. A missing file is FileNotFoundError, and a file
    whose frontmatter is missing or unreadable is refused: writing it back would wipe the
    assistant's name, role, model and tags (review T3)."""
    md_file = host._agent_md_path(root, slug)
    if md_file is None:
        raise FileNotFoundError(slug)
    fields, body = host._read_md(md_file)
    if not fields:
        raise ValueError('file trợ lý không có frontmatter đọc được, không sửa')
    return fields, body, md_file


class TeamAdmin:
    """What a full-authority team leader's admin commands do on the host (T3, spec 13). The runner
    calls these during acceptance, on a worker thread, holding `accept_lock` (lock order:
    accept_lock, then _AGENT_META_LOCK, as in `delete_agent`)."""

    def exists(self, root, slug):
        return bool(host._agent_md_path(root, slug))

    def register(self, root, slug):
        return host._TEAM_API.register_agent(root, slug)

    def create_agent(self, root, name, role, prompt, model="", model_provider="", tags=None) -> str:
        """Create a new assistant and never overwrite an existing one: a taken slug becomes -2, -3
        and so on. It is tagged "Nhóm" (or with `tags`) so it never shows untagged. `model` and
        `model_provider` come from the `naota_team` tool; an unknown provider is dropped and
        `_agent_model_provider` infers it."""
        stem = host._ascii_slug(name) or 'tro-ly'
        own_model = str(model or '').strip()
        own_card = str(model_provider or '').strip()
        tag_list = list(tags or [])
        # No model given: pick one that suits the job from the cards this machine runs (agent_model_pick).
        job = {'name': name, 'role': role, 'tags': tag_list}
        picked = {} if own_model else host._auto_agent_model(job, prompt or '')
        body = (prompt or '').strip() or role or name
        with host._AGENT_META_LOCK:
            folder = host._agents_dir(root)
            folder.mkdir(parents=True, exist_ok=True)
            slug = _free_agent_slug(folder, stem)
            fields = {'type': 'agent', 'name': name, 'slug': slug, 'role': role, 'skills': [],
                      'model': own_model, 'updated': host._today()}
            if own_model and own_card in host.AGENT_PROVIDERS:
                fields['model_provider'] = own_card
            fields.update(picked)
            agent_tags.write_tags(fields, agent_tags.normalize_tags(tag_list or ['Nhóm']))
            host._write_md(folder / f'{slug}.md', fields, body)
        return slug

    def set_model(self, root, slug, model, model_provider="") -> dict:
        """Give an assistant its own model; an empty `model` sends it back to the main one. Only the
        model fields of the file change."""
        new_model = str(model or '').strip()
        new_card = str(model_provider or '').strip()
        with host._AGENT_META_LOCK:
            fields, body, md_file = _agent_file(root, slug)
            fields['model'] = new_model
            if new_model and new_card in host.AGENT_PROVIDERS:
                fields['model_provider'] = new_card
            else:
                fields.pop('model_provider', None)
            fields['updated'] = host._today()
            host._write_md(md_file, fields, body)
        return {'slug': slug, 'model': new_model, 'model_provider': fields.get('model_provider', '')}

    @staticmethod
    def providers() -> list:
        return list(host.AGENT_PROVIDERS)

    def edit_prompt(self, root, slug, prompt) -> None:
        with host._AGENT_META_LOCK:
            fields, _old_body, md_file = _agent_file(root, slug)
            fields['updated'] = host._today()
            host._write_md(md_file, fields, prompt)

    _load = staticmethod(_agent_file)

    def set_resonance(self, root, slug, on, by) -> dict:
        """The leader's `set_resonance` command, rules already checked by the runner (an assistant
        this team manages, under the full-authority line pinned for the turn,
        `team_runner._apply_admin`). Turning it on wakes the assistant's goals right away, like the
        owner's own toggle (`POST /resonance/agents/toggle`), instead of waiting up to 6 hours for
        `agent_recheck` (GOAL T1)."""
        enable = bool(on)
        if enable and not host._agent_md_path(root, slug):
            raise FileNotFoundError(slug)
        store = host._resonance_store()
        brain_key = host._brain_key(root)
        owner = resonance_store.Principal('owner', by, brain_key)
        row = store.agent_set_enabled(owner, slug, enable)
        if not enable or row is None:
            return {'enabled': False}
        # Auto is on and saved already, so a failed wake-up must not make the whole command "not
        # applied" (review T1 #5): the error goes back for the team log and agent_recheck still
        # wakes the goals later.
        try:
            store.wake_agent_goals(brain_key, row['agent_key'])
        except Exception as exc:  # noqa: BLE001
            print(f'[team set_resonance wake] {slug}: {type(exc).__name__}: {exc}', file=sys.stderr)
            return {'enabled': True, 'wake_error': f'{type(exc).__name__}: {str(exc)[:200]}'}
        return {'enabled': True}


# ================================================================ team notices

# Notices that wait on the owner (named in the team, acceptance, approval, still waiting) count as
# urgent questions; the rest (a blocked job, a failed acceptance) is an important team notice. The
# phrases are the ones team_runner writes.
_OWNER_WAIT_PHRASES = (
    'gọi bạn trong nhóm', 'called you in team',
    'chờ bạn nghiệm thu', 'waits for your acceptance',
    'xin duyệt', 'asks for approval',
    'vẫn đang chờ bạn', 'still waiting for you',
)
OWNER_WAIT_PATTERN = re.compile('|'.join(_OWNER_WAIT_PHRASES), re.I)


async def notify_team_owner(session_id, text, ref=''):
    message = str(text or '')
    waits_on_owner = OWNER_WAIT_PATTERN.search(message) is not None
    bucket, weight = ("question", "urgent") if waits_on_owner else ("team", "important")
    # filed under `ref`, so `clear_team_notice` (main._team_notice_done) marks it read on an answer
    await host._bo_vao_hom_thu(host.WEB_CHAT_PREFIX + str(session_id), text, kind='report',
                               label=localefmt.chu('Team', 'Team'), source='team',
                               group=bucket, level=weight, dedup=str(ref or ""))
    # A team notice always means blocked, failed or waiting on the owner, so the phone gets it as
    # urgent too (Naota Core rings only for urgent by default; the team or group can be muted).
    try:
        await host._alert_owner_telegram(message, source='team', group=bucket, level='urgent')
    except Exception as exc:  # noqa: BLE001 - a missing phone copy never breaks the team
        print(f'[team notify] Telegram copy failed: {type(exc).__name__}: {exc}', file=sys.stderr)


async def clear_team_notice(ref):
    """The owner answered a team's approval request: its bell notice turns read and open tabs
    reload the bell."""
    if await asyncio.to_thread(inbox.read_by_dedup, str(ref or '')):
        try:
            await host._CHAT_RUNTIME.publish({'type': 'inbox', 'session_id': '', 'cleared': True})
        except Exception as exc:  # noqa: BLE001 - the bell catches up on its next load
            print(f'[inbox] bắn WebSocket lỗi: {type(exc).__name__}: {exc}', file=sys.stderr)


# ================================================================ team members and their engines

# The engine builders as imported, before any test swaps them (see `_refuse_real_builder`).
TEAM_ENGINE_BUILD_REAL = team_engine.build
TEAM_ENGINE_BUILD_TOOLS_REAL = team_engine.build_tools
# A team Work/Help turn runs at the level of a private chat with that member.
TEAM_WORK_MODE = 'full'


def team_agent_info(root, agent_key, surface=None):
    """A team member found by its durable key: slug, name, system prompt (role, memory, owner
    rules, lessons), own model and thinking level.

    None when the key is retired, the agent file is gone or no identity store exists yet; the
    runner then treats the member as having left. Only the team runner passes surface="team";
    pulse scans and self-review borrow the persona without being a surface a procedure overlay
    can target."""
    try:
        if host._RESONANCE_STORE is None and not (Path(cfgmod.STATE_DIR) / 'resonance.sqlite3').is_file():
            return None
        member = host._resonance_store().agent_by_key(root, agent_key)
    except Exception:  # noqa: BLE001
        return None
    if not member or member.get('status') != 'active':
        return None
    slug = member['slug']
    if not host._agent_md_path(root, slug):
        return None
    persona = host._workflow_agent_helpers(root, None)[1]
    name, system, model, provider = persona(slug, surface, agent_key)
    role, level = '', host.AGENT_REASONING_DEFAULT
    try:
        front = host._read_md(host._agent_md_path(root, slug))[0]
        role = str((front or {}).get('role') or '')
        level = host._agent_reasoning(front)
    except Exception:  # noqa: BLE001
        pass
    return {'slug': slug, 'name': name, 'system': system, 'model': model or '',
            'model_provider': provider or '', 'role': role, 'reasoning': level}


def _codex_config():
    """The user's ~/.codex/config.toml as a dict ({} when missing or unreadable)."""
    try:
        import tomllib

        path = claude_cli._codex_home() / 'config.toml'
        return tomllib.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
    except Exception:  # noqa: BLE001
        return {}


def _other_than_naota(servers) -> list:
    return sorted(name for name in (servers or {}) if name != 'naota')


def codex_user_mcp_servers():
    """Top-level MCP servers in the user's Codex config, Naota's hub left out (Codex would call
    them past the gate).

    Only the top level counts: a restricted run switches each one off with
    `-c mcp_servers.<name>.enabled=false`, which merges into that table, while servers that only
    exist under another `[profiles.X]` are never loaded, since Naota runs its own profile."""
    return _other_than_naota(_codex_config().get('mcp_servers'))


def codex_profile_mcp_servers():
    """MCP servers declared in the Codex profile Naota runs; no override can turn those off."""
    try:
        ours = (_codex_config().get('profiles') or {}).get(mcp_hub.codex_profile_name()) or {}
    except Exception:  # noqa: BLE001
        return []
    return _other_than_naota(ours.get('mcp_servers'))


def step_engine(eng, provider: str):
    """Aim a workflow step's plan engine at the account whose turn it is. A card with extra
    accounts comes back wrapped in `PlanRotation`; one account (or Claude Code on an API key)
    gives the engine itself."""
    aim_at_plan_account(eng, provider)
    try:
        settings = _model_settings()
        if plan_accounts.in_use(provider) and plan_accounts.has_extra(settings, provider):
            return PlanRotation(eng, provider)
    except Exception as exc:  # noqa: BLE001 - account rotation must never cost the step
        print(f'[plan accounts] rotation for step engine {provider} skipped: {type(exc).__name__}: {exc}',
              file=sys.stderr)
    return eng


def report_failure(where, exc):
    """Log a failure that is then ignored, as one line: `[where] ExcType: message`."""
    print(f'[{where}] {type(exc).__name__}: {exc}', file=sys.stderr)


@contextlib.contextmanager
def failure_logged(where):
    """Run the block; any Exception it raises is logged through `report_failure` and dropped."""
    try:
        yield
    except Exception as exc:  # noqa: BLE001
        report_failure(where, exc)


def _refuse_real_builder(current, real):
    """With NAOTA_NO_REAL_TEAM_ENGINE=1, a test that forgot to fake the team engine stops here
    instead of starting a real CLI (team, scan and learning turns share this factory). A faked
    builder is not the real one and passes."""
    if current is real and os.environ.get('NAOTA_NO_REAL_TEAM_ENGINE') == '1':
        raise team_runner.EngineUnavailable('NAOTA_NO_REAL_TEAM_ENGINE: không dựng engine nhóm thật')


def _built_or_refused(build):
    """Run one `team_engine` builder; its refusal becomes the runner's."""
    try:
        return build()
    except team_engine.TeamEngineUnavailable as refusal:
        raise team_runner.EngineUnavailable(refusal.reason)


def _ready(engine, card):
    is_available = getattr(engine, 'is_available', None)
    if callable(is_available) and not is_available():
        raise team_runner.EngineUnavailable(f'engine {card} chưa sẵn sàng (kiểm tra trang Chọn Models)')
    return engine


def _tool_calls(tracker) -> int:
    return int(getattr(tracker, 'tool_calls', 0) or 0)


class _MemberTurns:
    """Engine factory of one team member (see `team_engine_for`)."""

    def __init__(self, team, agent_key, role):
        self.team, self.agent_key, self.role = team, agent_key, role
        self.brain = team['brain_id']
        self.info = host._team_agent_info(self.brain, agent_key) or {}
        self.cfg = cfgmod.read_settings() or {}
        self.text_spec = self._spec(False)
        self.tool_spec = self._spec(True)

    def _spec(self, tools):
        """The member's own model, or the main model when it has none or cannot run it."""
        settings = self.cfg
        return team_engine.choose_spec(
            self.info.get('model') or '', self.info.get('model_provider') or '',
            fallback_main_model(settings, tools=tools), host._agent_model_provider,
            lambda spec: own_model_available(spec, settings), tools=tools)

    def _team_folder(self):
        sid = self.team.get('session_id') or ''
        # A broken folder binding means working in the brain itself.
        with contextlib.suppress(Exception):
            return coding_store.cwd_cua_phien(sid) if sid else ''
        return ''

    def tool_engine(self, system, tag, gate_id=''):
        """Engine of a Work/Help step.

        It works in the team's pinned folder (or the brain), with the hub at private-chat level
        and brain files through `naota_vault`. Behind a gate (`work_mode`, team_gate.py) the hub
        runs `gated`, native tools run at `auto` (Codex sandbox, Grok deny) and Claude gets a
        PreToolUse hook; a provider that cannot stop its own tools beforehand is refused here,
        with the reason, before anything starts."""
        _refuse_real_builder(team_engine.build_tools, TEAM_ENGINE_BUILD_TOOLS_REAL)
        spec, cfg = self.tool_spec, self.cfg
        card = str(spec.get('provider') or aux_engine.CLAUDE)
        codex = card == aux_engine.CODEX
        if gate_id:
            support = gate_support(card)
            if not support['ok']:
                raise team_runner.EngineUnavailable(team_gate.unsupported_text(
                    support['reason'], assistant=self.info.get('name') or '',
                    choices=tuple(gate_alternatives(card, cfg))))
        brain_dir = str(host._brain_root(self.brain))
        folder = self._team_folder()
        if gate_id and codex and not folder:
            # Codex's own file tools write anywhere below their folder with no hook in between,
            # so an unpinned gated step works in the team's folder inside the brain, away from
            # plugins/ and settings. Other brain files stay reachable through the gated hub tool.
            own = Path(brain_dir) / 'teams' / str(self.team['team_id'])
            own.mkdir(parents=True, exist_ok=True)
            folder = str(own)
        folder = folder or brain_dir
        hub_mode = team_gate.HUB_MODE if gate_id else TEAM_WORK_MODE
        shell = host.claude_engine(system_prompt=system, cwd=folder, tag=tag)
        host._apply_mcp(shell, mode=hub_mode, brain=self.brain)
        native_mode = TEAM_WORK_MODE
        if gate_id:
            shell.team_gate = gate_id
            team_gate.set_roots(gate_id, [folder, brain_dir])
            native_mode = 'auto' if card in (aux_engine.CODEX, aux_engine.GROK_CLI) else hub_mode
        engine = _built_or_refused(lambda: team_engine.build_tools(
            spec, shell, tag, cfg, mode=native_mode, codex_profile=host._write_codex_profile))
        if gate_id and codex:
            # Codex natives keep their offline `auto` sandbox; hub tools get the gated level and
            # the turn key, so only an approved outside action goes out. ChatGPT apps outside the
            # hub and shell network stay off.
            mcp_hub.dat_codex_team_gated(engine.extra_config, tat_server=host._codex_user_mcp_servers())
            engine.hub_turn = True
        if codex:
            with contextlib.suppress(Exception):  # Codex reports a sign-in problem by itself
                openai_oauth.write_codex_auth()
        aim_at_plan_account(engine, card)  # same account choice (rotation) as a chat turn
        if card == aux_engine.CLAUDE and steer_inbox.INBOX.has_tag(tag):
            # The owner's messages to this member reach the step after each tool call. ClaudeSDK
            # turns its steer hook on only for chat tags, so this engine gets it here, and
            # claude_sdk_engine.py keeps the bytes its qualification pinned (test_plan_limits
            # CANARY). The hook finds the step by tag.
            engine._steer_on = lambda _t=tag: steer_inbox.INBOX.has_tag(_t)
        return _ready(engine, spec['provider'])

    def text_engine(self, system, tag):
        _refuse_real_builder(team_engine.build, TEAM_ENGINE_BUILD_REAL)
        spec = self.text_spec
        # bare=False: member turns keep the preset their sessions and gate hooks were checked with.
        sandbox = host._reply_policy_sandbox_engine(system, tag, cwd_name='team_cwd', bare=False)
        engine = _built_or_refused(lambda: team_engine.build(spec, sandbox, tag, self.cfg))
        aim_at_plan_account(engine, str(spec.get('provider') or aux_engine.CLAUDE))
        return _ready(engine, spec['provider'])

    async def attempt(self, req, tag, tools, spec, card):
        """Build an engine and stream one try: (engine, tracker, outcome or None, error or None)."""
        if tools:
            engine = await asyncio.to_thread(self.tool_engine, req['system'], tag,
                                             str(req.get('team_gate') or ''))
        else:
            engine = await asyncio.to_thread(self.text_engine, req['system'], tag)
        prompt = apply_member_effort(engine, member_turn_level(self.info, spec, self.cfg), req['prompt'], card)
        # The tool spec can differ from the text one (Grok Build, Antigravity): report what runs.
        await req['engine_started'](*((spec['provider'], spec['model']) if tools else ()))
        tracker = team_runner.ToolTurnOutcome() if tools else team_runner.TextOnlyOutcome()
        execution = dict((turn_context.current() or {}).get('execution') or {})
        resumed = bool(getattr(engine, 'session_id', None))
        events = engine.query(prompt)
        outcome = failure = None
        status = 'error'
        try:
            async for event in events:
                tracker.note(event)
            outcome = tracker.result()
            # Claude Code may print its out-of-quota sentence as the answer instead of an error;
            # posted as a reply, it would keep every other account from ever getting the turn.
            said = outcome['text']
            if host._het_luot_ap_dao(said) and plan_limit_hit(card, said)[0]:
                raise team_runner.EngineOutcomeError('final_error', said.strip()[:200])
            status = 'completed'
        except asyncio.CancelledError:
            status = 'cancelled'
            try:
                await asyncio.to_thread(claude_cli.cancel_all, tag)
            finally:
                with contextlib.suppress(BaseException):  # the generator is being cancelled
                    await events.aclose()
            raise
        except Exception as exc:
            # The runner learns how many tools a failed turn called (team_retry): only zero lets a
            # Work/Help step retry by itself. A text-only turn never calls any.
            with contextlib.suppress(Exception):  # some exception types take no new attributes
                exc.team_tool_calls = _tool_calls(tracker)
            failure = exc
        finally:
            execution['cli_session_id'] = getattr(engine, 'session_id', None)
            execution['cli_session_new'] = not resumed
            # Usage is written on every way out and never changes how the turn ran.
            record_member_usage(spec['provider'], getattr(engine, 'model', None) or spec.get('model') or '',
                                tracker, execution=execution, status=status,
                                expected_requests=getattr(engine, 'usage_request_count', None))
        return engine, tracker, outcome, failure

    def _lessons(self, req, text):
        """(lessons and rules to keep, text without them).

        A NAOTA_RULE counts as the owner's rule only when the turn answers the owner's own
        message (team_runner.REPLY_ROLES); otherwise it has to pass the evidence check, like a
        workflow step's. Kept rules are stored as team-scoped lessons."""
        rules, rest = agent_rules.extract_rules(text)
        lessons, cleaned = host._boc_bai_hoc(rest)
        if req.get('role') not in team_runner.REPLY_ROLES:
            rules = host._rules_without_owner(rules, f"team {self.info.get('slug') or ''}")
        return [*lessons, *rules], cleaned

    async def answer(self, req):
        # Each turn has its own tag: a cancelled or timed-out turn (team_runner.TURN_TIMEOUT_S)
        # kills exactly its own engine process before the busy lock goes, so a retry never
        # overlaps a process that is still alive.
        tag = f"team-{str(req['team_id'])[-8:]}-{str(req.get('turn_id') or '')[-10:]}"
        tools = bool(req.get('tool_turn'))
        spec = self.tool_spec if tools else self.text_spec
        card = str(spec.get('provider') or aux_engine.CLAUDE)
        if tools and req.get('steer_sid'):
            # The owner's messages to this member reach the step at its next tool call (Claude
            # Code hook by tag; the API engines read the turn's inbox from context).
            steer_inbox.INBOX.attach_tag(str(req.get('steer_sid')), tag)
        # An account out of quota rests and the turn moves to the card's next account, like a chat
        # turn (spec 6.4); `switched` is the line the message carries when that happened.
        hops, switched = 0, ''
        engine, tracker, outcome, failure = await self.attempt(req, tag, tools, spec, card)
        while failure is not None:
            # The tired account rests in any case. The turn only runs again when it called no tool:
            # a refusal comes before any work, and doing real work twice could send or post twice.
            spare = await asyncio.to_thread(rest_after_member_failure, card, engine, failure)
            if not spare or hops >= host.REROUTE_MAX_HOPS or _tool_calls(tracker):
                raise failure
            hops, switched = hops + 1, spare['status']
            print(f"[plan accounts] team {tag}: {card} account has no quota left, retrying on {spare['id']}",
                  file=sys.stderr)
            engine, tracker, outcome, failure = await self.attempt(req, tag, tools, spec, card)
        slug = self.info.get('slug') or ''
        learned, cleaned = self._lessons(req, outcome['text'])

        def commit():
            now = (host._team_agent_info(self.brain, self.agent_key) or {}).get('slug')
            if not slug or now != slug:
                raise RuntimeError('agent đã đổi danh tính, không ghi bài học')
            if learned and self.team.get('session_id'):
                # Lessons of a team turn go to this team's own scope (self source, tagged with the
                # turn, job and step), never to MEMORY.md, so nothing leaks into other teams or
                # private chats.
                refs = ['turn:' + str(req.get('turn_id') or '')]
                for label, field in (('task', 'task_id'), ('step', 'step_id')):
                    if req.get(field):
                        refs.append(f'{label}:{req[field]}')
                agent_lessons.record_self_lessons(host._resonance_store(), agent_key=self.agent_key,
                                                  context_ref=f"team:{self.team['team_id']}",
                                                  lessons_=learned, source_refs=refs)
            host._log_agent_run(self.brain, slug, '', cleaned)

        return {
            'text': cleaned,
            'tokens_in': outcome['tokens_in'],
            'tokens_out': outcome['tokens_out'],
            'cost_usd': outcome.get('cost_usd'),
            'lessons': learned,
            'commit': commit,
            'engine_note': ' '.join(note for note in (spec.get('note') or '', switched) if note),
        }

    async def run(self, req):
        # Bind the turn context before any asyncio.to_thread, so engine constructors and CLI
        # correlation see it.
        context = turn_context.current() or turn_context.make('team', chat_id=req.get('team_id'))
        if req.get('once_key'):
            # A tool step logs its outside actions once per step chain (once_ledger.py, keyed on
            # `job`), so after a restart it can run again without sending or posting twice.
            context['job'] = str(req.get('once_key'))
        fields = ('team_id', 'task_id', 'step_id', 'turn_id', 'attempt', 'job_revision')
        meta = {field: req.get(field) for field in fields}
        meta.update(role=self.role, purpose=req.get('purpose') or self.role, execution_id=uuid.uuid4().hex)
        context['execution'] = turn_context.execution_metadata(meta)
        token = turn_context.bind(context)
        try:
            return await self.answer(req)
        finally:
            turn_context.reset(token)


def team_engine_for(team, agent_key, role):
    """Engine factory for one team member's turns: (provider, model, run).

    A text turn runs in the reply-policy sandbox (empty folder, no MCP, every tool refused). A
    Work/Help turn (`tool_turn`) runs like a private chat with the member, behind the team's tool
    gate when there is one. The model is the member's own, or the main model when it has none or
    cannot run it (`team_engine.choose_spec`); the background model is never used here.

    The engine is fully built and checked before `req["engine_started"]` is awaited, so a failed
    build raises `EngineUnavailable` early and the turn is refunded. Outcomes follow the text-only
    contract (`team_runner.TextOnlyOutcome`): an error, a sign-in failure, a tool call or a missing
    or empty final is a failed turn. NAOTA_LESSON / NAOTA_RULE lines are only read here; `commit`
    writes them once the runner accepted the output, after checking that the durable key still
    names the same slug."""
    turns = _MemberTurns(team, agent_key, role)

    async def member_turn(req):
        return await turns.run(req)

    member_turn.marks_engine = True
    return turns.text_spec['provider'], turns.text_spec['model'], member_turn


def resonance_db_present():
    """True when the resonance store is open or its file exists (nothing is created to find out)."""
    return host._RESONANCE_STORE is not None or (Path(cfgmod.STATE_DIR) / 'resonance.sqlite3').is_file()


# ================================================================ the per-assistant judge (T3 J)

# One-item lists so main.py and tests share the very same slot (tests reset them in place).
JUDGE_SLOT = [None]
JUDGE_STORE_SLOT = [None]
JUDGE_VIEW_ADDED = [False]
# The correction labels the judge store takes, for the judge routes main.py registers.
JUDGE_LABELS = agent_judge_store.LABELS


def judge_store(create=True):
    """The `agent_judge.sqlite3` store, opened on first use. With `create=False` and no file yet it
    gives None, so a plain read never makes the file."""
    if JUDGE_STORE_SLOT[0] is None:
        db_file = Path(cfgmod.STATE_DIR) / agent_judge_store.STORE_NAME
        if not create and not db_file.is_file():
            return None
        with host._LAZY_LOCK:
            if JUDGE_STORE_SLOT[0] is None:
                JUDGE_STORE_SLOT[0] = agent_judge_store.JudgeStore(db_file)
    return JUDGE_STORE_SLOT[0]


# ================================================================ learned-knowledge mirror


def mirror_resonance_store(create: bool):
    """Resonance store for the mirror; a plain read never creates it."""
    wanted = create or host._resonance_db_present()
    return host._resonance_store() if wanted else None


def mirror_judge_store(create):
    return judge_store(create=create)


def configure_learned_mirror():
    """Point the learned mirror at its two stores; main.py calls this at its old place."""
    learned_mirror.configure(resonance=mirror_resonance_store, judge=mirror_judge_store)


MIRROR_TASKS: set = set()


async def _sync_mirror_forever():
    pause = learned_mirror.FIRST_TICK_S
    while True:
        await asyncio.sleep(pause)
        pause = learned_mirror.TICK_S
        try:
            report = await asyncio.to_thread(learned_mirror.sync_all)
        except Exception as exc:  # noqa: BLE001 - the next tick tries again
            host._report_failure('learned mirror', exc)
            report = None
        if report:
            print(f'[learned mirror] {report}', file=sys.stderr)


async def _learned_mirror_loop():
    """Sync the learned mirror shortly after startup (which imports it on a fresh machine), then
    every 10 minutes. Plain code, no model: a tick with nothing new reads a few SQLite rows and
    writes nothing."""
    # a strong reference, since asyncio keeps only a weak one and the task could be collected
    MIRROR_TASKS.add(asyncio.create_task(_sync_mirror_forever()))


# ================================================================ the judge's model call

_JUDGE_SANDBOX_PROMPT = ("Bạn là bộ phán xử nói/chờ/im của một nhóm trợ lý. Chỉ trả về đúng "
                         "khuôn JSON được yêu cầu, không thêm lời dẫn.")


async def _agent_judge_ask(prompt: str, purpose: str = '', started=None) -> str:
    """Ask the judge one text-only question on the background model of the Models page and give
    back its final text. The engine works in an empty folder with no MCP and refuses every tool,
    since the prompt carries chat text; the model is never picked here. An engine that is not
    ready raises `agent_judge.EngineUnavailable` before any model call, which refunds the turn.
    `started()`, when given, runs right before the call goes out. main.py reads this back as
    `main._agent_judge_ask`."""
    # The test latch (tests/run.py, tests/python/_paths.py) is checked before anything is built,
    # with the same `== "1"` test agent_judge.real_engine_blocked and the learning engine use.
    if os.environ.get("NAOTA_NO_REAL_JUDGE_ENGINE") == "1":
        raise agent_judge.EngineUnavailable(
            'NAOTA_NO_REAL_JUDGE_ENGINE: không dựng engine phán xử thật')
    sandbox = host._reply_policy_sandbox_engine(
        _JUDGE_SANDBOX_PROMPT, 'agent-judge', cwd_name='agent_judge_cwd')
    swapped = host._aux_swap(sandbox, mode='suggest', tag='agent-judge')
    engine = aux_engine.strip_tools(swapped, sandbox)
    if not engine.is_available():
        raise agent_judge.EngineUnavailable(
            'engine việc nền chưa sẵn sàng (kiểm tra trang Chọn Models)')
    if callable(started):
        started()
    final_text = ''
    async for event in engine.query(prompt):
        if event.get('type') == 'error':
            raise RuntimeError((_text_of(event) or 'lỗi engine')[:200])
        if event.get('type') == 'final':
            final_text = event.get('content', '') or ''
    return final_text


# ================================================================ judge hooks


def _agent_judge_engine_label():
    try:
        spec = aux_engine.read_spec() or {}
    except Exception:  # noqa: BLE001 - no background model is set up yet
        return 'aux', ''
    return str(spec.get('provider') or 'aux'), str(spec.get('model') or '')


def auto_is_on(agent_key):
    found = None
    with contextlib.suppress(Exception):
        found = host._resonance_store().agent_any(agent_key) if host._resonance_db_present() else {}
    if found is None:
        return False
    found = found or {}
    return found.get('status') == 'active' and bool(found.get('enabled'))


def resumed_at_of(agent_key, context_ref):
    with contextlib.suppress(Exception):
        return host._resonance_store().resumed_at(agent_key, context_ref)
    return None


def team_history(context_ref):
    api = host._TEAM_API
    if not api.exists():
        return []
    team = api.teams().get(context_ref.split(':', 1)[1])
    return api.runner()._judge_history(team) if team else []


def _chat_belongs(chat, pins, agent_key):
    pinned_to = pins.get(chat['id'])
    return (not pinned_to or pinned_to == agent_key) and int(chat.get('msg_count') or 0) != 0


def private_chat_history(ref):
    agent_key = ref.split(':', 1)[1]
    store = host._resonance_store()
    row = store.agent_any(agent_key) or {}
    slug = row.get('slug')
    chat = None
    if slug:
        chats = host.get_store()
        recent = chats.list_sessions(limit=20, channel=f"agent:{row['slug']}")
        pins = store.session_pins([one['id'] for one in recent]) if recent else {}
        chat = next((one for one in recent if _chat_belongs(one, pins, agent_key)), None)
    if chat is None:
        return []
    page = chats.get_messages_page(chat['id'], limit=12).get('messages') or []
    return [{'who': 'Chủ' if msg.get('role') == 'user' else slug, 'text': msg.get('content') or ''}
            for msg in page]


def context_history(context_ref):
    """Recent messages of `context_ref` only: the team's session for a team, otherwise the
    assistant's newest private chat that has messages (pinned to this key or not pinned)."""
    ref = str(context_ref)
    try:
        return team_history(context_ref) if ref.startswith('team:') else private_chat_history(ref)
    except Exception as exc:  # noqa: BLE001
        host._report_failure('agent judge history', exc)
        return []


def assistant_meta(agent_key):
    with contextlib.suppress(Exception):
        row = host._resonance_store().agent_any(agent_key) or {}
        front = {}
        if row.get('slug'):
            md_file = host._agent_md_path(row.get('brain_id') or '', row.get('slug') or '')
            front = (host._read_md(md_file)[0] or {}) if md_file else {}
        return {'name': str(front.get('name') or row.get('slug') or agent_key),
                'role_text': str(front.get('role') or '')}
    return {}


def ignore_policy_change(agent_key, context_ref, change):
    """Threshold moves caused by the owner's own labels ("should have spoken" / "should have stayed
    quiet") get no observation window (6.4): that is direct teaching and must not undo itself
    (8.3). Self-review opens its own window in part L (agent_review), so nothing is logged."""


def shared_judge():
    """The process-wide judge, wired into `agent_judge.default()` so parts P and L reach it."""
    judge = JUDGE_SLOT[0]
    if judge is None:
        with host._LAZY_LOCK:
            judge = build_judge()
    return judge


def _judge_hooks():
    def call_ledger():
        return agent_ledger.CallLedger(host._resonance_store())

    def wake_reasons():
        return agent_ledger.WakeReasons(host._resonance_store())

    return dict(
        store=judge_store, ledger=call_ledger, wake=wake_reasons, ask=host._agent_judge_ask,
        engine_label=_agent_judge_engine_label, resonance_on=auto_is_on, resumed_at=resumed_at_of,
        history=context_history, agent_meta=assistant_meta, policy_change=ignore_policy_change,
    )


def build_judge():
    if JUDGE_SLOT[0] is None:
        judge = agent_judge.wire(agent_judge.Judge(**_judge_hooks()))
        add_judge_view_part()
        hook_judge_into_pulse()
        # published last: whoever sees the judge also sees its sender and view part in place
        JUDGE_SLOT[0] = judge
    return JUDGE_SLOT[0]


def clarify_sentence():
    """The fixed host sentence for a proactive private-chat message that waited over 30 minutes and
    still lacks information."""
    return localefmt.chu(
        'Có một tin định gửi nhưng còn thiếu thông tin nên đã chờ và chưa gửi. '
        'Khi tiện, cứ nhắn để làm rõ.',
        'I had a message ready but some information was missing, so I waited and did not send it. '
        'Message me whenever you want to clarify.',
    )


def _outgoing_text(info, mode):
    """(text, go) for a judge send: the held draft, or the fixed clarify sentence."""
    if mode != 'ask_clarify':
        return info.get('draft'), True
    # The judge model's own words never go out (review T3 J P2-3): written from chat data they are
    # a prompt-injection path into the owner's private chat, and spoken words must come from the
    # agent (7.1). A fixed host sentence is sent; the judge's text stays in the decision history.
    asked = bool(str(info.get('ask_clarify') or '').strip())
    return (clarify_sentence() if asked else None), asked


def send_for_judge(decision, payload, mode):
    """The judge's send hook, where parts P and J meet: a held proactive message judged again as
    "speak", or a clarifying question once the wait ran out, leaves through the pulse's proactive
    path (`_pulse_send`, with `proactive` and `decision_id`)."""
    info = payload or {}
    if str(info.get('origin') or '') == 'reaction_review':
        # Part L sends reaction-review messages itself (`agent_review.ReviewHost.on_judge_send`,
        # which also records state on the reaction); sending here as well would post twice.
        return None
    who = decision.get('agent_key') or info.get('agent_key') or ''
    where = decision.get('context_ref') or info.get('context_ref') or ''
    text, go = _outgoing_text(info, mode)
    if not (go and who and where and str(text or '').strip()):
        return None
    extra = {'source_ref': info.get('source_ref') or decision.get('source_event') or '',
             'decision_id': decision.get('decision_id')}
    return host._pulse_send(who, where, str(text), extra)


def _judged_in_place(_pulse, reason):
    return agent_judge.serve_reason(int(reason['id']))


def hook_judge_into_pulse():
    """Hook the judge into the layer-3 pulse (T3 contract 1b, 2): the pulse hands `related_review`
    and `wait_unblocked` reasons to `agent_judge.serve_reason` (judged in place, no turn of their
    own), and the judge sends through `send_for_judge`."""
    with host._failure_logged('agent judge wire pulse'):
        agent_judge.register_sender(send_for_judge)
        for kind in ('related_review', 'wait_unblocked'):
            host.agent_pulse_host.register_reason_handler(kind, _judged_in_place)


def judge_contexts(root, agent_key):
    """Where the judge works for this assistant: each team of this brain it is an active member of,
    then its private chat."""
    places = []
    with contextlib.suppress(Exception):
        api = host._TEAM_API
        registry = api.teams() if api.exists() else None
        for row in registry.teams_of_agent(agent_key) if registry else ():
            if row.get('brain_id') == root and registry.is_active_member(row['team_id'], agent_key):
                places.append({'context_ref': f"team:{row['team_id']}", 'label': row.get('name') or ''})
    places.append({'context_ref': f'dm:{agent_key}', 'label': ''})
    return places


def judge_view(agent_key, root=None):
    known = host._resonance_store().agent_any(agent_key) or {}
    judge = shared_judge()
    return judge.view(agent_key, judge_contexts(root or known.get('brain_id') or '', agent_key))


def _judge_part(*args, **kwargs):
    # part P calls fn(store, agent_key) and part J's tests fn(agent_key): the key comes last
    return judge_view(kwargs.get('agent_key') or args[-1])


def add_judge_view_part():
    """Add the "judge" part to part P's `GET /agents/{slug}/pulse`
    (`agent_pulse_host.register_view_part`) once. Without part P nothing happens;
    `GET /agents/{slug}/judge` serves the same data either way."""
    if JUDGE_VIEW_ADDED[0]:
        return True
    try:
        import agent_pulse_host  # type: ignore
    except ImportError:
        return False
    add_part = getattr(agent_pulse_host, 'register_view_part', None)
    if add_part is None:
        return False
    try:
        add_part('judge', _judge_part)
    except Exception as exc:  # noqa: BLE001
        host._report_failure('agent judge view part', exc)
        return False
    JUDGE_VIEW_ADDED[0] = True
    return True


def release_dm_waits(brain, slug, conv_sid):
    """The store work behind `_judge_dm_owner_message`, on a worker thread: (judge, waits released)."""
    if judge_store(create=False) is None:
        return None, []
    store = host._resonance_store()
    pinned = store.session_pin(conv_sid) if conv_sid else None
    if pinned:
        agent_key = pinned['agent_key']
    else:
        agent_key = (store.agent(host._brain_key(brain), slug) or {}).get('agent_key') or ''
    if not agent_key:
        return None, []
    judge = shared_judge()
    return judge, judge.release_waits('dm:' + agent_key, {'kind': 'owner_message'})


async def release_dm_waits_later(brain, slug, conv_sid):
    with host._failure_logged('agent judge dm release'):  # a failed release never breaks the chat turn
        judge, freed = await asyncio.to_thread(release_dm_waits, brain, slug, conv_sid)
        if freed:
            await judge.process_released(freed)


DM_RELEASE_TASKS = set()


def _loop_is_running():
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return False
    return True


def _judge_dm_owner_message(brain, slug, conv_sid):
    """The owner wrote in an assistant's private chat: release the "new owner message" waits of
    `dm:<agent_key>` (7.4) through `judge.release_waits`, in `release_dm_waits`. On the event loop
    the store work runs in the background and the chat turn does not wait (T3 performance); off
    the loop it runs inline."""
    on_loop = _loop_is_running()
    with host._failure_logged('agent judge dm release'):  # a failed release never breaks the chat turn
        if on_loop:
            job = asyncio.ensure_future(release_dm_waits_later(brain, slug, conv_sid))
            DM_RELEASE_TASKS.add(job)
            job.add_done_callback(DM_RELEASE_TASKS.discard)
        else:
            release_dm_waits(brain, slug, conv_sid)


# ================================================================ team-scoped lessons (T3 L)

LEARNING_SLOT = [None]


def _job_state(task_id):
    row = host.tasks_feature.store.get_task(task_id)
    return (row.get('status'), row.get('team_rev')) if row else None


def _lessons_db():
    return host._resonance_store() if host._resonance_db_present() else None


def team_learning():
    """T3 part L: team-scoped lessons and teammates' feedback for the runner. Never creates the
    resonance store just to read it."""
    if LEARNING_SLOT[0] is None:
        LEARNING_SLOT[0] = agent_lessons.TeamLearning(_lessons_db, task_state=_job_state)
    return LEARNING_SLOT[0]


# ================================================================ team documents


def doc_adder(store, sid, team_dir_rel):
    """An `add(rel, name)` for team documents that makes room when the list is full
    (team_docs.rows_to_drop): the oldest team picture or picture description goes, then the file is
    added. None only when nothing may go (every row is a document the owner attached)."""
    import team_docs

    def add(rel, name):
        added = store.add_session_file(sid, rel, name)
        victims = [] if added else team_docs.rows_to_drop(store.list_session_files(sid), team_dir_rel, 1)
        if added or not victims:
            return added or None
        for file_id in victims:
            store.remove_session_file(sid, file_id)
        return store.add_session_file(sid, rel, name)

    return add


def team_files_folder(team, brain_root):
    return brain_root.joinpath('attachments', 'teams', str(team.get('team_id') or 'team'))


def _inside_brain(brain, attachments):
    """A file picked from the brain (create-team dialog, Info tab search) comes as `brain_path`, the
    path /files/search gives. It is resolved inside the brain's own fence; one that escapes is
    dropped. Everything else passes as it is."""
    for entry in list(attachments or []):
        picked = entry.get('brain_path') if isinstance(entry, dict) and not entry.get('path') else None
        resolved = None
        if picked:
            with contextlib.suppress(ValueError):
                resolved = str(host._safe_path(brain, str(picked)))
            if resolved is None:
                continue
            entry = {**entry, 'path': resolved}
        yield entry


def attach_files(team, attachments):
    """Files attached in a team chat (composer or the team info panel) become team documents."""
    import doc_text
    import team_docs
    brain = team.get('brain_id') or 'brain'
    root_dir = Path(host._brain_root(brain)).resolve()
    files_root = host._files_root(brain)
    chats = host.get_store()
    sid = team.get('session_id') or ''
    if not sid:
        return []
    kept = list(_inside_brain(brain, attachments))
    dest = team_files_folder(team, root_dir)
    return team_docs.save(
        kept, staging=host.STAGING, brain_root=root_dir, dest_dir=dest,
        to_rel=lambda p: host._files_rel(files_root, Path(p)),
        add=doc_adder(chats, sid, host._files_rel(files_root, dest)),
        pin=lambda fid: chats.set_session_file_pinned(sid, fid, True),
        readable=host.PROJECT_GHIM_DUOI, extract=doc_text.extract, extract_suffixes=doc_text.SUFFIXES,
    )


async def describe_pictures(team, pics, caption):
    """Pictures posted in a team are described by another connected brain (borrowed_eyes, the eyes a
    Zalo bot uses) and the description is pinned as a team document, so text-only member turns know
    what the picture shows."""
    import team_docs
    brain = team.get('brain_id') or 'brain'
    sid = team.get('session_id') or ''
    paths = []
    for pic in (pics or []) if sid else []:
        with contextlib.suppress(ValueError):
            paths.append(str(host._safe_path(brain, pic.get('path') or '')))
    where = 'team:' + str(team.get('team_id') or '')
    seen = await host._bot_xem_ho(paths, caption or '', '', '', chat_id=where) if paths else None
    text, helper, _why = seen or ('', '', '')
    if text:
        names = [pic.get('name') or '' for pic in pics]
        # The session store and the brain folders are opened on the worker thread too.
        await asyncio.to_thread(_pin_description, team_docs, team, brain, sid, names, text, helper)


def _pin_description(team_docs, team, brain, sid, names, text, helper):
    files_root = host._files_root(brain)
    chats = host.get_store()
    dest = team_files_folder(team, Path(host._brain_root(brain)).resolve())
    team_docs.save_description(
        names, text, helper,
        dest_dir=dest,
        to_rel=lambda p: host._files_rel(files_root, Path(p)),
        add=doc_adder(chats, sid, host._files_rel(files_root, dest)),
        pin=lambda fid: chats.set_session_file_pinned(sid, fid, True))


def asset_notes(chats, sid, files, links):
    """The "which document holds what" lines, one per team document (written by Naota or the owner)."""
    notes = chats.session_asset_notes(sid)
    if not notes:
        return ''

    def described(kind, row, key):
        note = notes.get((kind, row.get(key) or '')) or {}
        return {**row, 'description': note.get('description', '')}

    shown, more = project_context.asset_lines([described('file', row, 'path') for row in files],
                                              [described('link', row, 'url') for row in links])
    tail = f'\n({more} more descriptions)' if more else ''
    return '\n\nWhich document holds what:\n' + '\n'.join(shown) + tail if shown else ''


def _documents_text(team_docs, team, sid, tools):
    brain = team.get('brain_id') or 'brain'
    chats = host.get_store()
    files = chats.list_session_files(sid)
    links = chats.list_session_links(sid)
    has_any = bool(files or links)
    listed, loaded = host._liet_ke_tai_lieu(brain, files, links) if has_any else ([], [])
    text = team_docs.block(listed, loaded, coding_store.cwd_cua_phien(sid), tools=bool(tools))
    return text + asset_notes(chats, sid, files, links) if has_any else text


def _github_text(team, sid):
    """GitHub repos attached to the team chat, for a Work/Help turn (github_repos.prompt_block), as
    a private chat sees them; a text-only turn never touches a worktree."""
    try:
        import github_repos
        repo_text = github_repos.prompt_block(sid, team.get('brain_id') or '')
    except Exception as exc:  # noqa: BLE001 - a GitHub hiccup never costs the turn
        host._report_failure('team github prompt', exc)
        repo_text = ''
    # TEAM_GITHUB_NOTE stays in main.py: test_owner_notice_no_fixed_pronoun allows its wording there.
    return repo_text + host.TEAM_GITHUB_NOTE + '\n' if repo_text else ''


def docs_block(team, tools=False):
    """Documents, links and the pinned working folder of a team for every member turn
    (team_docs.block). `tools=True` uses the wording for a Work/Help turn that can open them."""
    import team_docs
    sid = team.get('session_id') or ''
    if not sid:
        return ''
    try:
        text = _documents_text(team_docs, team, sid, tools)
    except Exception as exc:  # noqa: BLE001 - one broken document must not keep the team silent
        host._report_failure('team docs', exc)
        text = ''
    return text + _github_text(team, sid) if tools else text


SKILL_TEXT_LIMIT = 12000


def after_team_job(team, task):
    """A team job closed as done: its GitHub repos go through the private-chat pipeline (gate,
    commit, push, PR, CI watch; github_work.after_turn). Free when the team chat has no repo."""
    sid = str(team.get('session_id') or '')
    if sid:
        job = task or {}
        goal = job.get('intent') or job.get('description') or job.get('title') or ''
        with host._failure_logged('team github after job'):
            import github_work
            running = asyncio.get_running_loop()
            push = running.create_task(github_work.after_turn(sid, team.get('brain_id') or '', str(goal)))
            host._PUSH_TASKS.add(push)
            push.add_done_callback(host._PUSH_TASKS.discard)


# ================================================================ skills named with /skill

SKILL_HEADER = ('\n\n# === SKILL CHỦ NHÓM GỌI BẰNG LỆNH /skill ===\n'
                'Chủ nhóm gọi các skill dưới đây cho tin hay việc này. Làm theo hướng dẫn của skill'
                ' trong phạm vi vai của bạn.\n')


def skill_section(root_dir, slug):
    asset = skill_router.read_skill_asset(root_dir, slug) if skill_router.valid_slug(slug) else None
    if asset is None:
        return None
    front, text = skill_router.split_frontmatter(asset.text)
    text = str(text or '').strip()
    if len(text) > SKILL_TEXT_LIMIT:
        text = text[:SKILL_TEXT_LIMIT].rstrip() + '\n…'
    title = str((front or {}).get('name') or slug)
    return f'## Skill {title} (`{slug}`)\n{text}'


def skill_block(team, slugs):
    """Skills the owner named with /skill in a team message, read from the team's brain. A member's
    chat turn has no tool to load a skill, so its text goes into the prompt; unknown slugs are left
    out."""
    root_dir = host._brain_root(team.get('brain_id') or 'brain')
    sections = [s for s in (skill_section(root_dir, slug) for slug in slugs or []) if s]
    return SKILL_HEADER + '\n\n'.join(sections) + '\n' if sections else ''


# ================================================================ department mandates


class MandateSources:
    """What a department mandate may read (team_mandate.MandateEngine): granted sources only, plain
    code."""

    def brain_root(self, team):
        return host._brain_root(team['brain_id'])

    def kanban_failures(self, brain, since) -> list:
        import sentinel
        brain_dir = str(host._brain_root(brain))
        return [item for item in sentinel.kanban_failures(cfgmod.STATE_DIR, since)
                if str(item.get('brain') or '') == brain_dir]

    def mcp_status(self, conn_id) -> dict:
        conn = mcp_store.get_connection(conn_id)
        if not conn:
            return {'known': False}
        label = conn.get('label') or conn_id
        probe = connect_health.snapshot().get(conn_id)
        if probe is None:
            # not checked yet: unknown is not "down", so there is nothing to report
            return {'known': True, 'ok': True, 'label': label, 'error': ''}
        problem = probe.get('message') or probe.get('kind') or ''
        return {'known': True, 'ok': bool(probe.get('ok')), 'label': label, 'error': str(problem)}

    def run_test(self, command, cwd) -> dict:
        import coding_ctx
        import run_command
        folder = str(cwd)
        ctx = coding_ctx.CodingToolContext(session_id="mandate", workspace_root=folder,
                                           workspace_roots=(folder,), permission_mode='auto')
        done = run_command.chay(command, ctx, '.', timeout_s=120)
        if not done.da_chay:
            return {'ran': False, 'error': done.error or done.output}
        if int(done.exit_code or 0) == 0 and not done.ok:
            # a check that timed out failed and must never read as a pass
            return {'ran': True, 'exit': 124, 'output': (done.error or '') + '\n' + (done.output or '')}
        return {'ran': True, 'exit': int(done.exit_code), 'output': done.output}

    def open_job(self, team, title, intent, source_ref, blocked_kind='') -> tuple:
        tid = team['team_id']
        why = 'Chờ chủ nhóm duyệt' if blocked_kind else ''
        task_id, created = host.tasks_feature.store.enqueue_team(
            team['brain_id'], tid, title, intent, source_ref=source_ref, chat_id=f'team:{tid}',
            created_by=f'mandate:{tid}', blocked_kind=blocked_kind, blocked_reason=why)
        if created:
            opened = {'task_id': task_id, 'title': title, 'source_ref': source_ref, 'via': 'mandate'}
            host._TEAM_API.teams().log_event(tid, 'job_opened', 'mandate', None, opened)
        return task_id, created

    def clock(self) -> float:
        return time.time()


def pinned_folder(team):
    sid = team.get('session_id')
    return coding_store.cwd_cua_phien(sid) if sid else ''


# ================================================================ what main.py wires at its old places


def forward(names, name):
    """A function that calls main.py's `name` as it is at call time (through `names`, a
    MainNames), so a test that replaces `main.<name>` after import is still the one called."""
    return lambda *args, **kwargs: getattr(names, name)(*args, **kwargs)


FEEDBACK_PROJECTOR_SLOT = [None]


def _open_team_store():
    api = host._TEAM_API
    return api.teams() if api.exists() else None


def _team_message_view(team_id, session_id, message_id):
    api = host._TEAM_API
    if api.exists():
        return api.runner().team_message_view(team_id, session_id, message_id)
    return None


def shared_feedback_projector():
    """The one feedback projector (T2) of every surface: private chats through the session
    store, teams once their store exists, and the reason log kept in resonance. Built the first
    time anything asks for it."""
    if FEEDBACK_PROJECTOR_SLOT[0] is None:
        FEEDBACK_PROJECTOR_SLOT[0] = host.feedback_projector.FeedbackProjector(
            resonance=forward(host, '_resonance_store'), sessions=forward(host, 'get_store'),
            teams=_open_team_store, team_view=_team_message_view,
            judge_label=lambda *args, **kwargs: host._agent_judge().label(*args, **kwargs))
    return FEEDBACK_PROJECTOR_SLOT[0]


def team_ceiling():
    """The ledger every team turn books its slot in (resonance.sqlite3) before its engine runs
    (T2, design 3.1 and 9.1)."""
    return agent_ledger.TeamCeiling(host._resonance_store())


def _owner_username():
    auth = cfgmod.read_settings().get('auth') or {}
    return auth.get('username') or ''


def _member_info(root, key):
    return host._team_agent_info(root, key, 'team')


def _team_brain_root(team):
    return Path(host._brain_root(team['brain_id']))


def _run_check(command, cwd):
    return host._MandateDeps().run_test(command, cwd)


# TeamApiDeps fields taken from main.py once, when the deps are built: name on main.py.
_TEAM_API_TAKEN = {
    'agents_meta': '_resonance_agents_meta', 'engine_for': '_team_engine_for',
    'notify': '_team_notify', 'notice_done': '_team_notice_done', 'ceiling': '_team_ceiling',
    'projector': '_feedback_projector', 'learning': '_team_learning', 'attach': '_team_attach',
    'docs_block': '_team_docs_block', 'describe': '_team_describe',
    'work_dir': '_team_pinned_cwd', 'report': '_notify_owner', 'job_done': '_team_job_done',
    'skill_block': '_team_skill_block',
}
# TeamApiDeps fields that call main.py's name anew on every use.
_TEAM_API_FORWARDED = {
    'brain_key': '_brain_key', 'session_store': 'get_store', 'resonance_store': '_resonance_store',
    'judge': '_agent_judge', 'contrib_reader': '_team_contrib_reader',
    'recall_block': '_team_recall_block', 'mandate_deps': '_MandateDeps',
}


def team_api_deps(deps_type):
    """The hooks main.py's `team_api.register` gets, as a `deps_type` (team_api.TeamApiDeps)."""
    hooks = {field: getattr(host, name) for field, name in _TEAM_API_TAKEN.items()}
    hooks.update({field: forward(host, name) for field, name in _TEAM_API_FORWARDED.items()})
    return deps_type(
        **hooks,
        task_store=lambda: host.tasks_feature.store,
        agent_info=_member_info,
        broadcast=lambda event: host._CHAT_RUNTIME.publish(event),
        admin=host._TeamAdmin(),
        owner_name=_owner_username,
        check_command=_run_check,
        brain_root=_team_brain_root,
    )
