"""Thinking depth per engine, fast mode, and wiring each CLI engine to Naota's MCP hub.

Naota speaks one ladder of thinking levels (off, low, medium, high, xhigh, ultra). Every engine
takes that level its own way, and this module holds the translations:

- Claude Code: the `--effort` flag when the installed CLI has it, else a keyword in the prompt
  (the keyword fallback itself, `_cli_do_sau`, stays in main.py);
- Codex: `-c model_reasoning_effort=...`, read from the ladder Codex declares for the model;
- Grok Build and Antigravity: the highest effort flag the CLI declares at or below the level,
  else a plain sentence asking for that depth.

The second half points each CLI engine at the MCP hub (or, with the hub off, at the plain
per-server configuration), scoped to the brain the turn runs in.

Functions that tests replace on main.py (`_codex_effort`, `_co_effort_lui`, `_reasoning_level`,
`_write_codex_profile`, and main's `_hub_enabled` / `_brain_root`) are reached through
`ReasoningDeps`, so a replacement is honoured by the callers in this module too."""

import contextlib
import re
import sys
from collections.abc import Callable
from typing import Any, NamedTuple

import antigravity_cli
import claude_cli
import codex_models
import config
import context_compiler
import engine
import fast_mode
import grok_cli
import lang as lang_mod
import mcp_hub
import mcp_store   # the owner's MCP servers, used directly when the hub is off
import model_routing


class ReasoningDeps(NamedTuple):
    """Lookups into main.py, each made at call time."""

    hub_enabled: Callable[[], bool]
    brain_root: Callable[[Any], Any]
    write_codex_profile: Callable[[], Any]
    codex_effort: Callable[[Any, Any], str]
    effort_at_or_below: Callable[[Any, Any], list]
    reasoning_level: Callable[[Any], str]


_deps: ReasoningDeps | None = None


def configure(deps: ReasoningDeps) -> None:
    """Called once by main.py right after the import."""
    global _deps
    _deps = deps


def _warn(text: str) -> None:
    print(text, file=sys.stderr)


# ---- Names and levels ----

_API_PROVIDER_LABELS = {
    'openrouter': 'OpenRouter',
    'openai': 'OpenAI',
    'anthropic-api': 'Anthropic API',
    'openai-oauth': 'ChatGPT (OAuth)',
    'gemini': 'Google Gemini',
    'groq': 'Groq',
    'deepseek': 'DeepSeek',
    'ollama': 'Ollama',
    'openai-compat': 'OpenAI Compatible',
    'anthropic-compat': 'Claude Compatible',
    'muse': 'Muse',
}


def _api_label(prov: str) -> str:
    """How an API provider id is shown; an id with no label is shown unchanged."""
    return _API_PROVIDER_LABELS.get(prov, prov)


def _reasoning_level(mcfg) -> str:
    """The main chat's level from the model settings, or the shared default."""
    return model_routing.level_or_default((mcfg or {}).get('reasoning'))


# An assistant keeps its own level in its frontmatter (`reasoning`) for its chat and team turns.
# One that never chose runs at this default, not at whatever the main chat uses. Workflow steps
# follow a stricter rule, see `_agent_own_reasoning`.
AGENT_REASONING_DEFAULT = model_routing.DEFAULT_LEVEL


def _declared_reasoning(frontmatter) -> str:
    """The `reasoning` value written in an assistant's frontmatter, stripped."""
    return str((frontmatter or {}).get('reasoning') or '').strip()


def _agent_reasoning(frontmatter) -> str:
    """The level of an assistant's chat or team turn: its own valid pick, else the default."""
    picked = _declared_reasoning(frontmatter)
    return picked if picked in engine.REASONING_LEVELS else AGENT_REASONING_DEFAULT


def _agent_own_reasoning(frontmatter) -> str:
    """The level an assistant chose itself; '' when it chose none, chose 'off' or wrote junk.

    Workflow steps read this rather than `_agent_reasoning`, so a step whose assistant never
    chose keeps the engine's default depth instead of jumping to the shared default."""
    picked = _declared_reasoning(frontmatter)
    valid = picked != 'off' and picked in engine.REASONING_LEVELS
    return picked if valid else ''


def _core_reasoning(model_cfg) -> str:
    """The level of Naota Core (`model.core_reasoning`).

    Core follows the main chat until the owner picks a level inside Core's own chat; from then
    on that pick stays."""
    picked = str((model_cfg or {}).get('core_reasoning') or '').strip()
    if picked not in engine.REASONING_LEVELS:
        picked = _deps.reasoning_level(model_cfg)
    return picked


# ---- Claude Code ----

# Thinking keywords Claude Code understands, used only by the fallback for a CLI without
# `--effort`. The two top levels share "ultrathink", one more reason to prefer the flag.
_CLI_THINK_KW = {
    'low': 'think',
    'medium': 'think hard',
    'high': 'think harder',
    'xhigh': 'ultrathink',
    'ultra': 'ultrathink',
}

# Naota level -> value of `claude --effort` (the agent SDK uses the same ladder). Four levels map
# one to one; what Naota calls "ultra" Claude Code calls "max".
_CLI_EFFORT = {'low': 'low', 'medium': 'medium', 'high': 'high', 'xhigh': 'xhigh', 'ultra': 'max'}


def think_prompt(reasoning, message):
    """The prompt with Claude Code's thinking keyword appended; 'off' leaves it as it is."""
    keyword = _CLI_THINK_KW.get(reasoning)
    if keyword:
        message = f'{message}\n\n(Suy nghĩ kỹ trước khi trả lời - {keyword})'
    return message


def with_resume_clock(cli, prompt, lang: str = ''):
    """Put the send time in front of the prompt when the turn resumes a Claude Code session.

    A resumed session keeps the system prompt of its first turn, so the clock line in it is old
    (see context_compiler.dong_ho_ngan). A new session was just built with a fresh one. Any
    failure gives the prompt back untouched: a missing time line never breaks a turn."""
    if not getattr(cli, 'session_id', None) or not isinstance(prompt, str):
        return prompt
    try:
        clock = context_compiler.dong_ho_ngan(lang=lang or lang_mod.detect(prompt)[0])
    except Exception:  # noqa: BLE001 - the prompt simply goes without a time line
        return prompt
    return f'{clock}\n{prompt}'


def _set_codex_effort_entry(entries, level) -> None:
    """Swap any `model_reasoning_effort=` item of a Codex `-c` list for one at `level`."""
    entries[:] = [item for item in entries if not str(item).startswith('model_reasoning_effort=')]
    entries.append(f'model_reasoning_effort={level}')


def _apply_step_reasoning(step_engine, reasoning, codex=False) -> None:
    """Give the engine of a workflow step the depth its assistant chose.

    The prompt is never touched; an engine that cannot take the level as a real setting just
    runs at its default."""
    if not reasoning:
        return
    try:
        if codex:
            effort = _deps.codex_effort(getattr(step_engine, 'model', '') or '', reasoning)
            if effort:
                _set_codex_effort_entry(step_engine.extra_config, effort)
        elif _CLI_EFFORT.get(reasoning) and claude_cli.co_co('--effort'):
            step_engine.effort = _CLI_EFFORT[reasoning]
    except Exception as exc:  # noqa: BLE001 - a depth setting never fails a step
        _warn(f'[workflow] step reasoning {reasoning}: {type(exc).__name__}: {exc}')


def _step_reasoning_kw(prompts, slug) -> dict:
    """Extra keyword arguments for a step's `mk(...)` call.

    Only `reasoning`, and only when the assistant chose a level, so a caller with its own plain
    `mk` (tests, older runners) gets exactly the arguments it expects."""
    own_level = getattr(prompts, 'own_reasoning', None)
    level = own_level(slug) if callable(own_level) else ''
    return {'reasoning': level} if level else {}


# ---- Grok Build, Antigravity and Codex ----

# Depth asked for in plain words, for CLI engines other than Claude Code: the keywords above
# only mean something to Claude Code, while any model can follow these sentences.
DEPTH_HINTS = {
    'low': 'Trả lời gọn, không cần cân nhắc nhiều.',
    'medium': 'Suy nghĩ kỹ trước khi trả lời.',
    'high': 'Suy nghĩ thật kỹ, cân nhắc vài hướng rồi mới trả lời.',
    'xhigh': 'Suy nghĩ rất kỹ: liệt kê các hướng có thể, tự phản biện, rồi mới trả lời.',
    'ultra': 'Dồn công sức tối đa: liệt kê các hướng có thể, tự phản biện từng hướng, '
             'kiểm lại kết luận một lượt nữa rồi mới trả lời.',
}

# Effort names other CLIs understand, lightest first (`co_effort` checks them against the CLI's
# `--help`), and the rung each Naota level stands on.
_EFFORT_LADDER = ('low', 'medium', 'high', 'xhigh', 'max')
_LADDER_POSITION = {level: rung for rung, level in
                    enumerate(('low', 'medium', 'high', 'xhigh', 'ultra'))}


def depth_hint(reasoning, message):
    """The prompt with the plain-words depth sentence; 'off' or an unknown level: untouched."""
    sentence = DEPTH_HINTS.get(reasoning or '')
    return f'{message}\n\n({sentence})' if sentence else message


def effort_at_or_below(mod, reasoning) -> list:
    """The highest effort flag the installed CLI declares, at the chosen level or under it.

    Going down a rung keeps the order sensible: with `max` missing but `xhigh` there, "ultra"
    becomes xhigh rather than a prompt hint that would make the top level weaker than the next."""
    top = _LADDER_POSITION.get(reasoning or '')
    names = () if top is None else reversed(_EFFORT_LADDER[:top + 1])
    for name in names:
        flag = mod.co_effort(name)
        if flag:
            return flag
    return []


def _model_names_its_effort(mod, model) -> bool:
    """True when the engine module says this model id already carries its depth."""
    check = getattr(mod, 'model_khoa_effort', None)
    return bool(check and check(model))


def other_cli_depth(cli, mod, reasoning, message):
    """Depth for Grok Build or Antigravity: a real flag when the CLI has one, else the hint.

    `mod` is the engine module (`grok_cli` or `antigravity_cli`), which owns `co_effort` and
    knows what the local CLI declares. Flag and hint are never used together.

    A model whose id already names its depth (an Antigravity id ending in -low, -medium or
    -high) gets the message as it is: that CLI exits with "conflicts with --effort" when the
    flag is added, and a hint on top of such a variant once doubled the wait for the first word."""
    if _model_names_its_effort(mod, getattr(cli, 'model', '') or ''):
        return message
    flag = _deps.effort_at_or_below(mod, reasoning)
    if flag:
        try:
            cli.effort = flag[1]
            return message
        except Exception:  # noqa: BLE001 - an engine without the attribute gets the hint
            pass
    return depth_hint(reasoning, message)


def _link_effort(target, prov, level) -> bool:
    """Set the effort of a Codex, Grok Build or Antigravity engine built for background work.

    The rules of a chat turn apply: Codex reads its model's own ladder, Grok Build and
    Antigravity take the highest declared flag at or below the level, and an Antigravity model
    that names its own depth is left alone. True when a level was applied."""
    level = str(level or '')
    if level in ('', 'off'):
        return False
    model = str(getattr(target, 'model', '') or '')
    if prov == 'openai-oauth':
        effort = _deps.codex_effort(model, level)
        entries = getattr(target, 'extra_config', None)
        applied = bool(effort) and entries is not None
        if applied:
            _set_codex_effort_entry(entries, effort)
        return applied
    mod = {'grok-cli': grok_cli, 'antigravity-cli': antigravity_cli}.get(prov)
    if mod is None or not hasattr(target, 'effort') or _model_names_its_effort(mod, model):
        return False
    flag = _deps.effort_at_or_below(mod, level)
    if flag:
        target.effort = flag[1]
    return bool(flag)


# Levels every reasoning Codex model accepts. The model's real ladder (`model/list`) only lives in
# memory, so right after a restart a background bot would otherwise drop to the config.toml
# default. These three go through before the ladder is known; minimal, xhigh and ultra wait.
_CODEX_COMMON_EFFORTS = ('low', 'medium', 'high')


def _codex_effort(model: str, reasoning: str) -> str:
    """The Codex effort to pass for this model and Naota level; '' means pass none."""
    model, reasoning = str(model or ''), str(reasoning or '')
    try:
        mapped = codex_models.muc_cho(model, reasoning)
    except Exception:  # noqa: BLE001 - a failed lookup never breaks the turn
        return ''
    if mapped or reasoning not in _CODEX_COMMON_EFFORTS:
        return mapped
    # A common level is passed as it is only while the model's ladder is still unknown.
    known = True
    with contextlib.suppress(Exception):
        known = bool(codex_models.efforts_for(model))
    return '' if known else reasoning


def codex_depth(cli, reasoning, message):
    """Depth for Codex CLI as `-c model_reasoning_effort=<level>`.

    The value comes from the ladder Codex declares for the model in use, so the model never
    refuses it. With no usable value Codex runs at its default and the prompt gets the hint."""
    effort = _deps.codex_effort(getattr(cli, 'model', '') or '', reasoning)
    if not effort:
        return depth_hint(reasoning, message)
    setting = f'model_reasoning_effort={effort}'
    if setting not in cli.extra_config:
        cli.extra_config.append(setting)
    return message


# ---- Fast mode and browser tools ----

def _cli_fast(cli) -> None:
    """Fast mode for Claude Code, through the SDK `settings` option.

    Used when the turn has the bolt on and the model supports it; the settings keep the
    repository's CLAUDE.md excluded either way (claude_cli.naota_claude_settings). Without the
    attribute the turn just runs at the normal tier."""
    with contextlib.suppress(Exception):
        model = getattr(cli, 'model', '') or ''
        cli.fast_settings = claude_cli.naota_claude_settings(
            fast_mode.claude_sdk_settings(model, fast_mode.current()))


def _chrome_allowed() -> bool:
    """The owner's Claude in Chrome switch; a broken import counts as off."""
    try:
        import claude_chrome   # optional; loaded only on an owner turn
        return claude_chrome.default_on()
    except Exception:  # noqa: BLE001 - browser tools never cost a turn
        return False


def _cli_chrome(cli, owner=True) -> None:
    """Offer the Claude in Chrome tools on owner turns, when the owner switched them on.

    Customer bots never get them. Set on every turn, since the engine object outlives the turn."""
    cli.chrome = _chrome_allowed() if owner else False


def _codex_fast(cli) -> None:
    """Fast mode for Codex CLI: a single `-c service_tier=...` entry, replacing older ones.

    On asks for `priority` when the model offers it; off forces `default`, because some models
    start at priority and the user's config.toml may set it too. A failure leaves the speed
    tier as it was."""
    with contextlib.suppress(Exception):
        model = getattr(cli, 'model', '') or ''
        tier = fast_mode.codex_override(model, fast_mode.current(), codex_models.tiers_for(model))
        others = [entry for entry in (cli.extra_config or [])
                  if not str(entry).startswith('service_tier=')]
        cli.extra_config[:] = others + ([tier] if tier else [])


# ---- The MCP hub for each CLI engine ----

def _toml_str(s) -> str:
    """A TOML basic string, with backslashes and double quotes escaped."""
    body = str(s).replace('\\', '\\\\').replace('"', '\\"')
    return '"' + body + '"'


def _codex_server_block(name: str, url, headers: dict) -> list:
    """The TOML lines of one HTTP MCP server in a Codex profile, ending with a blank line."""
    lines = [f'[mcp_servers.{name}]', f'url = {_toml_str(url)}', 'startup_timeout_sec = 20']
    if headers:
        lines.append(f'[mcp_servers.{name}.http_headers]')
        lines += [f'{_toml_str(key)} = {_toml_str(value)}' for key, value in headers.items()]
    return lines + ['']


def _write_profile_file(profile, lines) -> str | None:
    """Write (or, with no server left, delete) the Codex profile; its name, or None."""
    if not lines:
        if profile.exists():
            profile.unlink()
        return None
    profile.parent.mkdir(parents=True, exist_ok=True)
    profile.write_text('\n'.join(lines), encoding='utf-8')
    return mcp_hub.codex_profile_name()


def _write_codex_profile() -> str | None:
    """Write the profile that lets `codex exec -p <profile>` see Naota's MCP servers.

    Hub on (the default): one hub entry, which brings every transport, several accounts and the
    permission levels. Hub off: each HTTP server listed on its own. Returns the profile name, or
    None when there is nothing to list. The name (`mcp_hub.codex_profile_name()`) includes the
    port when it is not the default, so several installs under one $HOME stay apart."""
    if _deps.hub_enabled():
        return mcp_hub.codex_profile('full')
    # No `default_tools_approval_mode` here on purpose: without the hub nothing checks the
    # permission header, so Codex's own approval prompt is what keeps a sandboxed suggest/auto
    # job away from outside actions. A full job runs unsandboxed and is never asked.
    profile = mcp_hub.codex_profile_path()
    lines = []
    listed = set()
    for server in mcp_store.servers_for_client():
        name = re.sub(r'[^A-Za-z0-9_]', '_', (server.get('name') or '').strip())
        url = server.get('url')
        if name and url and name not in listed:
            listed.add(name)
            lines += _codex_server_block(name, url, server.get('headers') or {})
    try:
        return _write_profile_file(profile, lines)
    except Exception as exc:  # noqa: BLE001 - Codex then runs without Naota's servers
        _warn(f'[codex profile] {exc}')
        return None


def _hub_headers(mode: str, root, engine_name: str) -> dict:
    """The headers every CLI engine sends to the hub.

    One set for all of them, so the hub applies a single permission rule. X-Naota-Engine lets
    the hub name the servers from that engine's own user config (mcp_hub._ambient_kind)."""
    return {
        'Authorization': f'Bearer {mcp_hub.hub_token()}',
        'X-Naota-Mode': mode,
        'X-Naota-Engine': engine_name,
        'X-Naota-Vault': mcp_hub.vault_header_value(root),
    }


def _apply_grok_hub(cli, vault_root=None, mode='full'):
    """Point the `grok` process at the hub, scoped to the open brain.

    Grok reads `[mcp_servers.*]` from the config.toml of its working folder, and Naota always
    starts it in the brain root, so a file inside the brain is the right place and keeps brains
    apart. The user's own `~/.grok/config.toml` is never written.

    The entry comes from `grok_cli.hub_entry`: each CLI spells the URL key its own way (Grok
    `url`, `agy` `serverUrl`), and a key copied from one engine to another once left a brain
    without any Naota tools."""
    root = vault_root or getattr(cli, 'cwd', None)
    if root:
        entry = None
        if _deps.hub_enabled():
            entry = grok_cli.hub_entry(mcp_hub.hub_url(), _hub_headers(mode, root, 'grok'))
        grok_cli.ghi_mcp_settings(root, entry)
    return cli


def _apply_antigravity_hub(cli, vault_root=None, mode='full'):
    """Point the `agy` process at the hub.

    Two things differ from the other engines. The entry is built by
    `antigravity_cli.hub_entry()`, because `agy` reads `serverUrl` and quietly ignores any
    other key. And its settings file lives in `agy`'s HOME config, shared by every brain (see
    `antigravity_cli.ghi_mcp_settings`), so a per-brain config is added when the CLI takes one
    and two brains running at once keep their own headers (Codex does the same through
    `mcp_hub.codex_vault_override`)."""
    root = vault_root or getattr(cli, 'cwd', None)
    if not root:
        return cli
    entry = None
    if _deps.hub_enabled():
        headers = _hub_headers(mode, root, 'antigravity')
        entry = antigravity_cli.hub_entry(mcp_hub.hub_url(), headers)
    antigravity_cli.ghi_mcp_settings(root, entry)
    # `agy acp` gets the entry on the session itself instead of from the shared HOME file.
    cli.hub_entry = entry
    try:
        cli.mcp_config = mcp_hub.antigravity_config_path(mode, root) if entry else None
    except Exception as exc:  # noqa: BLE001 - agy falls back to the shared HOME file
        _warn(f'[antigravity hub] config riêng: {exc}')
    return cli


def _apply_codex_hub(cli, vault_root=None):
    """Give this one Codex process the MCP profile and the current brain."""
    cli.profile = _deps.write_codex_profile()
    # Images Codex draws go to this brain, even in a Coding session working inside a repo.
    cli.vault_root = vault_root
    hub_on = _deps.hub_enabled()
    if hub_on:
        # Replace the earlier brain override instead of adding one: a Telegram engine keeps one
        # CodexCLI across turns, and with stacked overrides the last one would win.
        mcp_hub.dat_codex_vault(cli.extra_config, vault_root)
    # Only a hub profile needs the per-turn key added to every query.
    cli.hub_turn = hub_on
    return cli


def _strict_mcp_setting() -> bool:
    """The owner's switch "use only Naota's MCP servers"."""
    return bool(config.read_settings().get('mcp', {}).get('strict'))


def _apply_mcp(cli, mode='full', brain=None):
    """Hand the Naota-managed MCP servers to a Claude engine.

    Hub on: one config entry pointing at the hub with X-Naota-Mode, so deny lists, permissions
    and the audit are enforced there. Hub off: the per-server config plus --disallowedTools. An
    empty registry changes nothing, and the machine's own MCP setup is used."""
    try:
        # The SDK engine enforces a plugin's min_mode inside the process with this.
        cli.naota_mode = mode
        # The brain of the run is set explicitly for plugin context, never guessed from the cwd,
        # so it is right wherever the engine was built.
        cli.naota_vault = _deps.brain_root(brain) if brain else None
        if _deps.hub_enabled():
            # The run's own brain goes along as X-Naota-Vault; otherwise the hub's file tools of
            # a scheduled job would work in whichever brain the owner chatted in last.
            cli.mcp_config = mcp_hub.claude_config_path(mode, vault_root=cli.naota_vault)
            # Strict is ignored at full on purpose: the Claude account's own connectors (Gmail,
            # Drive, Calendar) exist only as native tools, and a job given full access must
            # really have it. Strict only tightens the lower levels.
            cli.mcp_strict = (mode != "full" and cli.mcp_config is not None and _strict_mcp_setting())
        else:
            cli.mcp_config = mcp_store.config_path()
            cli.mcp_strict = _strict_mcp_setting() and cli.mcp_config is not None
            cli.disallowed_tools = mcp_store.disallowed_tools() or None
    except Exception as exc:  # noqa: BLE001 - the engine then runs with the machine's own MCP
        _warn(f'[mcp apply] {exc}')
    return cli
