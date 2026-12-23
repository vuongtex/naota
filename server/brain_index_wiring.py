"""Connects the capability index of a brain (brain_index.py) to the app's own parts.

brain_index.py imports nothing of the app; this file gives it what the app knows (what a brain
holds, which folders to watch, how to write a file, how to open Claude Code read-only) and
declares the two addresses under their old names:

    GET /naota/index?brain    rebuild Naota/index.md and return it, with a count per kind
    GET /lint?brain           ask Claude Code to check the wiki, read-only

`brain` is what the rest of the app sends: "brain" for the default brain, or a folder path.
Gathering what a brain holds stays in main.py, because improvement_trial_dashboard proves that
function is the code on disk of main.py.
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import shutil
import zlib
from pathlib import Path
from typing import Any, Callable, Iterable, Optional

from fastapi import APIRouter, Query

import brain_index
import claude_cli
import lang_registry
import localefmt
import plugins_host

DEFAULT_BRAIN = 'brain'
# Switched off by name as well: the read-only list alone does not stop a tool Claude Code always has.
_NEVER_FOR_THE_CHECK = ('Bash', 'WebFetch', 'WebSearch', 'Task')
# The event loop serving the request: the Claude engine runs there, like every other turn.
_serving_loop: contextvars.ContextVar = contextvars.ContextVar('wiki_check_serving_loop', default=None)


@contextlib.contextmanager
def _machine_language():
    """Inside, words follow the language set for the whole machine, not the browser that asked:
    otherwise two visitors with two languages would have the index file rewritten back and forth."""
    token = localefmt.dat_ngon_ngu_yeu_cau('')
    try:
        yield
    finally:
        localefmt.bo_ngon_ngu_yeu_cau(token)


class BrainIndexWiring:
    def __init__(
        self,
        *,
        gather: Callable[[str], dict],
        brain_root: Callable[[str], str],
        brains_dir: Callable[[], Any],
        agents_dir: Callable[[str], Path],
        workflows_dir: Callable[[str], Path],
        loop_feature: Callable[[], Any],
        write_text: Callable[[Path, str], None],
        claude_engine: Callable[..., Any],
        empty_mcp_file: Callable[[], Optional[str]],
        system_prompt: Callable[[], Optional[str]],
        read_tools: Iterable[str],
        default_group: str,
    ):
        self._gather, self._brain_root, self._loop_feature = gather, brain_root, loop_feature
        self._agents_dir, self._workflows_dir = agents_dir, workflows_dir
        self._write_text, self._claude_engine = write_text, claude_engine
        self._empty_mcp_file, self._system_prompt = empty_mcp_file, system_prompt
        self._default_group = default_group
        self._file_language = ''  # read from settings once per rebuild, not once per word
        self.index = brain_index.BrainIndex(
            inventory=self.inventory,
            brains_dir=brains_dir,
            pick=localefmt.chu,
            file_pick=self._file_words,
            loop_brains=self._loop_brains,
            folders=self._folders,
            shared_mark=plugins_host.shared_signature,
            write_atomic=self._write,
            run_readonly=self._check_with_claude,
            read_tools=read_tools,
            missing_claude=lambda: claude_cli.cau_thieu_cli('claude', 'Claude'),
            default_group=default_group,
        )
        self.router = APIRouter()
        self._add_routes(self.router)

    # ---- what the rest of the app calls ----

    def rebuild(self, brain: str) -> brain_index.Outcome:
        """Rebuild one brain's index now. Never raises."""
        try:
            root = self._brain_root(str(brain))
        except Exception as error:  # noqa: BLE001 - a stale index never fails the caller
            return brain_index.Outcome('failed', reason=f'{type(error).__name__}: {error}')
        return self.index.rebuild(root)

    def sweep(self) -> list[str]:
        """One pass of the watch. The default brain and the brains with loops are known brains even
        without a Naota folder, so theirs is made; brain_index alone never makes one."""
        try:
            bare = [root for root in self._loop_brains() if Path(root).is_dir() and not Path(root, 'Naota').is_dir()]
        except Exception:  # noqa: BLE001 - the loop side is down: watch the brains folder alone
            bare = []
        made = [root for root in dict.fromkeys(bare) if self.index.rebuild(root).ok]
        return made + self.index.sweep()

    def render(self, inventory: dict) -> str:
        self._look_up_language()
        return brain_index.render(inventory, self._default_group, pick=self._file_words)

    # ---- what brain_index asks for ----

    def _look_up_language(self) -> None:
        with _machine_language():
            self._file_language = localefmt.ngon_ngu_giao_dien()

    def _file_words(self, vi: str, en: str) -> str:
        return lang_registry.chon_ban_dich(self._file_language, {'vi': vi, 'en': en})

    def inventory(self, brain) -> dict:
        """What main.py gathers, told truthfully: a part that failed is a text, not an empty list,
        and a plugin that failed to load does not count as running. Plugin names come in the
        machine's language, like the rest of the file."""
        self._look_up_language()
        with _machine_language():
            return self._held(str(brain))

    def _held(self, root: str) -> dict:
        held = dict(self._gather(root))
        loops = self._loop_feature()
        for kind, read in (
            ('loops', lambda: loops and loops.list_loops(root)),
            ('plugins', lambda: plugins_host.describe(root)),
        ):
            if held.get(kind) == []:
                try:
                    read()
                except Exception as error:  # noqa: BLE001 - the other parts are still listed
                    held[kind] = f'{type(error).__name__}: {error}'
        if isinstance(held.get('plugins'), list):
            held['plugins'] = [
                {**row, 'loaded': bool(row.get('loaded')) and not row.get('error')}
                for row in held['plugins']
            ]
        return held

    def _folders(self, brain) -> dict:
        root = str(brain)
        watched = {'agents': self._agents_dir(root), 'workflows': self._workflows_dir(root)}
        plugins = plugins_host.vault_plugins_dir(root)
        return {**watched, 'plugins': plugins} if plugins else watched

    def _loop_brains(self) -> list[str]:
        return [self._brain_root(name) for name in self._loop_feature().scheduler_brains()]

    def _write(self, target: Path, text: str) -> None:
        """The app's own atomic write. A file saved by another program in an encoding that cannot
        be read is copied next to it first, so nothing typed there is lost."""
        try:
            old = target.read_bytes()
        except FileNotFoundError:
            old = b''
        try:
            old.decode('utf-8')
        except UnicodeDecodeError:
            # Named after its content: a write that keeps failing does not pile up copies.
            spare = target.with_name(f'{target.name}.{zlib.crc32(old):08x}.bak')
            if not spare.exists():
                shutil.copy2(target, spare)
        self._write_text(target, text)

    def _check_with_claude(self, *, prompt: str, cwd: Path, tools: list) -> str:
        """Called from a worker thread; the engine itself runs on the server's event loop."""
        check = self._ask_claude(prompt, str(cwd), list(tools))
        loop = _serving_loop.get()
        if loop is not None and loop.is_running():
            return asyncio.run_coroutine_threadsafe(check, loop).result()
        return asyncio.run(check)  # called outside a request

    async def _ask_claude(self, prompt: str, cwd: str, tools: list) -> str:
        engine = self._claude_engine(
            system_prompt=self._system_prompt(), cwd=cwd, tag='lint', allowed_tools=tools
        )
        no_servers = self._empty_mcp_file()
        if no_servers:
            engine.mcp_config, engine.mcp_strict = no_servers, True
        engine.disallowed_tools = list(_NEVER_FOR_THE_CHECK)
        if not engine.is_available():
            raise brain_index.ClaudeCodeMissing()
        report = ''
        async for event in engine.query(prompt):
            if event['type'] == 'error':
                raise RuntimeError(str(event.get('content') or ''))
            if event['type'] == 'final':
                report = event.get('content') or ''
        return report

    # ---- the two addresses ----

    def page(self, brain: str) -> dict:
        outcome, content, held = self.rebuild(brain), '', None
        try:
            root = self._brain_root(brain)
            content = outcome.text
            if not outcome.ok:  # show the file as it stands
                kept = brain_index.index_file(root)
                content = kept.read_text(encoding='utf-8', errors='replace') if kept.is_file() else ''
            held = self.inventory(root)
        except Exception:  # noqa: BLE001 - the answer is always ok, with what could be read
            pass
        return {'ok': True, 'content': content, 'counts': brain_index.counts(held)}

    def _add_routes(self, router: APIRouter) -> None:
        @router.get('/lint')
        async def lint(brain: str = Query(DEFAULT_BRAIN)):
            """Wiki health check, read only."""
            _serving_loop.set(asyncio.get_running_loop())
            return await asyncio.to_thread(self.index.lint, self._brain_root(brain))

        @router.get('/naota/index')
        def naota_index(brain: str = Query(DEFAULT_BRAIN)):
            """Rebuild Naota/index.md and return it, with a count per kind."""
            return self.page(brain)


def connect(app, **ports) -> BrainIndexWiring:
    """Build the index feature and mount its addresses on `app`."""
    feature = BrainIndexWiring(**ports)
    app.include_router(feature.router)
    return feature
