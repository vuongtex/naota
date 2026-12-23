"""Checkpoints for engines that change files with their own tools (Claude Code, Codex, Grok Build, Antigravity).

NAOTA only hears about their work, usually afterwards. So the folder is read before the
message goes out, read again when the turn ends, and every change is weighed against
what the engine said it did.
"""
import asyncio
import fnmatch
import json
import os
import re
import threading
import time

from file_search import expand_braces
from fs_paths import WINDOWS, is_link, key, long_path, real_path, slashes
from undo_activity import before, slack, stamp
from undo_restore import compare
from undo_store import NoRoom

FOLDER_CAP = 300 * 1024 * 1024  # imposed
WAIT = 5.0                      # imposed: longest wait before the message goes out, seconds
SPARE = 0.5                     # of that wait, kept for handing the answer back on a busy server
PATH_CAP = 4096                 # characters of a path, the longest Linux takes
SETTLE = 10                     # seconds the list waits for the weighing of the last turn
VIEWERS = frozenset((           # imposed, compared without case; plus NAOTA's own search tool
    "cat codebase_search exitplanmode file_search glob google_web_search grep grep_search list list_dir list_files ls read "
    "read_file todowrite toolsearch update_plan view view_file webfetch websearch web_fetch web_search search_files").split())
_COMMAND = ("command", "commandline", "cmd", "script")
_PATCH = re.compile(r"^\*\*\* (?:Add File|Update File|Delete File|Move to): (.+?)\s*$", re.M)
_LOOKS = re.compile(r"\s*(?:cd\s+\S+\s*&&\s*)?(?:ls|dir|cat|type|head|tail|less|grep|rg|wc|pwd|echo|find|tree|stat|file"
                    r"|git\s+(?:status|log|diff|show|branch))\b(?!.*(?:>|-delete|-exec|\btee\b|\|\s*xargs))")
_TOKEN = re.compile(r"""[^\s"'`;|&<>()=,]+""")


class _Deed:
    """One thing the engine did: a command, or an edit naming files."""

    def __init__(self, paths, command):
        self.paths, self.command = paths, command
        self.begun, self.ended, self.seen = time.time(), None, {}


class _CliTurn:
    def __init__(self, roots):
        self.roots, self.snaps, self.stop, self.depth = roots, {}, threading.Event(), 1
        self.deeds, self.open, self.owed = [], [], 0
        self.full, self.seen = [], {}
        self.settled = threading.Event()


def in_thread(work):
    """Run on a thread of its own: a hanging disk must not use up the shared pool."""
    loop = asyncio.get_running_loop()
    done = loop.create_future()

    def tell(kind, value):
        if not done.done():
            getattr(done, kind)(value)

    def run():
        try:
            kind, value = "set_result", work()
        except Exception as e:
            kind, value = "set_exception", e
        try:
            loop.call_soon_threadsafe(tell, kind, value)
        except RuntimeError:        # the server is stopping
            pass
    threading.Thread(target=run, daemon=True).start()
    return done


class CliTurns:
    """Part of undo.Undo."""

    def __init__(self):
        self._cli = {}      # chat -> running turn
        self._last = {}     # chat -> turn being weighed, or just weighed

    async def cli_before(self, sid, folders, read_only=False):
        """Call before the message goes to the engine; waits at most 5 seconds.

        Returns a line for the chat when there is no checkpoint, or ''. No pinned folder or a read-only turn: nothing happens.
        """
        try:
            if read_only or not folders:
                return ""
            running = self._cli.get(sid)
            if running:         # two turns at once in one chat share the earlier checkpoint
                running.depth += 1
                return ""
            until = asyncio.get_running_loop().time() + WAIT - SPARE
            turn = self._cli[sid] = _CliTurn([])
            jobs = {}
            for folder in folders:
                job = in_thread(lambda f=folder: self._cli_save(sid, f, turn))
                jobs[job] = folder
            await asyncio.wait(jobs, timeout=max(0, until - asyncio.get_running_loop().time()))
            turn.stop.set()     # from here on an unfinished copy gives up, and a finished one is let go
            errors = []
            for job, folder in jobs.items():
                error = NoRoom("late") if not job.done() else job.exception()
                if not job.done():
                    job.add_done_callback(self._too_late)
                if error:
                    errors.append(error)
                    self._cli_log(sid, folder, error)
                else:
                    snap = job.result()
                    turn.snaps[key(snap.ws)] = snap
            if any(getattr(e, "tell", False) for e in errors):
                return self.pick("⚠ Thư mục quá nặng, chat này không hoàn tác được.",
                                 "⚠ The folder is too large, this chat cannot be undone.")
            if all(isinstance(e, NoRoom) and e.why == "heavy_cli" for e in errors):
                return ""       # nothing wrong, or the chat was told in an earlier turn
        except Exception as e:
            self._cli_log(sid, "", e)
        return self.pick("⚠ Lượt này không hoàn tác được.", "⚠ This turn cannot be undone.")

    def _cli_log(self, sid, folder, error):
        try:
            self.log(self.pick("Lượt của cuộc %s không có mốc hoàn tác, thư mục %s: %s",
                               "A turn of chat %s has no undo point, folder %s: %s") % (sid, folder, self._why(error)))
        except Exception:
            pass        # a log that fails must not stop the turn

    def _too_late(self, job):
        if not job.cancelled() and not job.exception():
            self.store.release(job.result())

    def _cli_save(self, sid, folder, turn):
        last = self._last.get(sid)
        if last and not last.settled.wait(WAIT):
            raise NoRoom("late")    # the turn before is still being weighed; its changes must not mix with new ones
        ws = real_path(folder)
        turn.roots.append(ws)
        self._fit(ws)
        self._heads(sid)

        def admit(weight, need):
            if weight > FOLDER_CAP:
                error, record = NoRoom("heavy_cli"), self._record(sid)
                with record.lock:       # once per chat, also after a restart
                    error.tell, record.told = not record.told, True
                    if error.tell:
                        record.save()
                raise error
            if self.store.size() + need > self.store.cap:
                turn.full.append((ws, need))
                raise NoRoom("full")
        snap = self.store.snapshot(ws, stop=turn.stop.is_set, admit=admit)
        with self._lock:
            if turn.stop.is_set():
                self.store.release(snap)
                raise InterruptedError
        return snap

    # ------------------------------------------------ what the engine says

    async def cli_tool(self, sid, name, args):
        """The engine called a tool; `args` is an object or its JSON text."""
        await self._hear(sid, lambda turn: self._deed(turn, name, args, False))

    async def cli_edited(self, sid, changes):
        """The engine finished changing files: a list of {"path": ...} (Codex tells only afterwards)."""
        paths = [c.get("path") if isinstance(c, dict) else c for c in changes or []]
        await self._hear(sid, lambda turn: self._deed(turn, "edited", {"path": [p for p in paths if isinstance(p, str)]}, True))

    async def cli_done(self, sid):
        """A sign that the tool before has finished: its result, text, an end or an error."""
        turn = self._cli.get(sid)
        if turn and turn.owed:      # every piece of streamed text ends up here, so be quick
            await self._hear(sid, self._finished)

    async def _hear(self, sid, work):
        turn = self._cli.get(sid)
        if turn and (turn.snaps or turn.full):
            try:
                await asyncio.to_thread(work, turn)
            except Exception:
                pass        # one odd event only makes a file less certain

    def _deed(self, turn, name, args, over):
        name = re.sub(r"^naota_", "", str(name or "").rsplit("__", 1)[-1])
        if name.lower() in VIEWERS:
            return
        if isinstance(args, str):
            try:
                args = json.loads(args)
            except ValueError:
                args = {"command": args}
        args = args if isinstance(args, dict) else {}
        words, command = [], ""
        for k, v in args.items():
            if k.lower() in _COMMAND:
                command = " ".join(map(str, v)) if isinstance(v, list) else str(v)
            elif isinstance(v, str) and "\n" in v:
                words += _PATCH.findall(v)
            else:
                words += _strings(v)
        if command and words and not re.search(r"\s", command.strip()) and any(re.search("path|file", k, re.I) for k in args):
            if command.lower() == "view":       # an editor tool whose "command" is a verb
                return
            command = ""
        paths = {key(p): p for w in words for r in turn.roots for p in [_place(r, w)] if p}
        for k in [k for k, p in paths.items() if os.path.isdir(long_path(p))]:
            command += ' "%s"' % slashes(paths.pop(k))      # naming a folder says as much as a command on it
        if not paths and not command:
            return
        deed = _Deed(paths, command)
        turn.deeds.append(deed)
        if over:
            deed.begun = 0
            self._look(deed)
            return
        if turn.open and turn.owed < len(turn.open):    # the calls before were already answered
            turn.open, turn.owed = [], 0
        turn.open.append(deed)
        turn.owed += 1

    def _finished(self, turn):
        """Calls made side by side are answered one by one, so all of them are looked at until the last answer."""
        if turn.owed:
            for deed in turn.open:
                self._look(deed)
            turn.owed -= 1

    @staticmethod
    def _look(deed):
        deed.ended = time.time()
        for k, path in deed.paths.items():
            deed.seen[k] = _sign(path)

    # ------------------------------------------------ after the turn

    async def cli_after(self, sid):
        """The engine is done. Returns at once; the weighing goes on by itself."""
        try:
            turn = self._cli.get(sid)
            if not turn:
                return
            turn.depth -= 1
            if turn.depth > 0:
                return
            del self._cli[sid]
            while turn.owed:
                self._finished(turn)
            self._last[sid] = turn
            threading.Thread(target=self._weigh, args=(sid, turn, time.time()), daemon=True).start()
        except Exception:
            pass

    def cli_settle(self, sid):
        last = self._last.get(sid)
        if last:
            last.settled.wait(SETTLE)

    def cli_forget(self, sid):
        turn = self._cli.pop(sid, None)
        if turn:
            turn.stop.set()
            for snap in turn.snaps.values():
                self.store.release(snap)
        self.cli_settle(sid)
        self._last.pop(sid, None)

    def _weigh(self, sid, turn, ended):
        try:
            changed = False
            for snap in turn.snaps.values():
                try:
                    changed |= self._weigh_folder(sid, turn, snap, ended)
                finally:
                    self.store.release(snap)
            if turn.full and (changed or any(d.paths or not _LOOKS.match(d.command) for d in turn.deeds)):
                self.store.make_room(max(need for _, need in turn.full))
        except Exception:
            pass        # only means a missing checkpoint
        finally:
            turn.settled.set()

    def _weigh_folder(self, sid, turn, snap, ended):
        now = self.store.snapshot(snap.ws, keep=False, force=snap.files, max_files=None)
        items, _ = compare(snap, now)
        if not items:
            return False
        record = self._record(sid)
        rels = [(i, slashes(i.name_now)) for i in items]
        proofs = [(d, _mentions(d.command, snap.ws)) for d in turn.deeds if d.command]
        with record.lock:
            record.notice_owner(snap)
            for i, rel in rels:
                path, sha = os.path.join(snap.ws, i.name_now), i.now[0] if i.now else ""
                moment = stamp(i.now[3], i.now[4]) if i.now else None
                sign = (i.now[1], i.now[3], i.now[5]) if i.now else None
                if self._is_ours(turn, proofs, key(path), rel, sign, moment, snap.moment):
                    record.ours(path, sha)
                else:
                    record.unsure(path, sha)
                if i.name_now != i.rel:
                    record.not_ours.pop(key(os.path.join(snap.ws, i.rel)), None)
            record.active = max(record.active, ended)
            record.save()
        heads = self._heads(sid)
        number = max((int(h.get("luot") or 0) for h in heads), default=0) + 1
        self.store.publish(snap, sid, number, self.pick("trước lượt này", "before this turn"))
        self._trim(sid, snap.ws)
        return True

    @staticmethod
    def _is_ours(turn, proofs, k, rel, sign, moment, start):
        last = next((d for d in reversed(turn.deeds) if k in d.paths), None)
        if last and last.seen.get(k, ()) == sign:
            return True
        for deed, named in proofs:
            if not named(rel):
                continue
            if moment is None:
                return True
            # Changed before this command began yet within the turn: someone else did that.
            # Older than the turn means moved or unpacked with its old time, which only a command does.
            early = moment / 1e9 < deed.begun - slack(moment) and not before(moment, start)
            if not early and before(moment, deed.ended or time.time()):
                return True
        return False


def _strings(value):
    """One-line texts anywhere in an argument."""
    if isinstance(value, str):
        return [value] if 0 < len(value) <= PATH_CAP and "\n" not in value else []
    if isinstance(value, (list, dict)):
        rows = value.values() if isinstance(value, dict) else value
        return [s for v in rows for s in _strings(v)]
    return []


def _place(root, word):
    """The file inside `root` that `word` may name, or None."""
    if "\0" in word or (WINDOWS and re.search(r'[<>"|?*]|^.{2,}:', word)):
        return None
    word = re.sub(r"^file://", "", word)
    path = os.path.normpath(os.path.join(root, word))
    if key(path).startswith(key(root.rstrip(os.sep) + os.sep)):
        return path
    try:
        real = os.path.join(real_path(os.path.dirname(path)), os.path.basename(path)) if os.path.isabs(word) else ""
    except (OSError, ValueError):
        return None
    return real if real and key(real).startswith(key(root.rstrip(os.sep) + os.sep)) else None


def _sign(path):
    try:
        st = os.lstat(long_path(path))
    except OSError:
        return None
    return None if is_link(path, st) else (st.st_size, st.st_mtime_ns, st.st_ino)


def _mentions(command, ws):
    """A test: does this command speak of the file `rel`, by name, by a folder holding it, or by a pattern?"""
    low = (lambda s: s.lower()) if WINDOWS else (lambda s: s)
    # `\ ` is an escaped blank; other backslashes are folder marks on Windows and escapes elsewhere.
    text = re.sub(r"\\(?=[\s\[\]()'\"&$])", "", command)
    text = low(slashes(re.sub(r"\\\\", r"\\", text)))
    root = low(slashes(ws)).rstrip("/")
    whole = bool(_LOOKS.match(command))
    folders, patterns = set(), []
    quoted = re.findall(r'"([^"]+)"|\'([^\']+)\'', text)
    words = [a or b for a, b in quoted] + _TOKEN.findall(text)
    after_cd = {m.group(1).strip("\"'") for m in re.finditer(r"\bcd\s+(?:/d\s+)?(\"[^\"]+\"|'[^']+'|[^\s;&|]+)", text)}
    for word in words:
        bare = word[len(root) + 1:] if word.startswith(root + "/") else "." if word == root else word
        bare = re.sub(r"^(\./)+", "", bare).rstrip("/") or "."
        if bare == ".":
            if not whole and word not in after_cd:
                folders.add("")
        elif not re.search(r"\w", bare) and "*" in bare:
            patterns.append(re.compile(r"[^/]+$"))      # a bare * means the files right here
        elif re.search(r"[*?{]", bare):
            patterns += [re.compile(fnmatch.translate(p)) for p in expand_braces(bare)]
        else:
            folders.add(bare + "/")

    def named(rel):
        rel = low(rel)
        name = rel.rsplit("/", 1)[-1]
        if re.search(r"(?<![\w.-])%s(?![\w-]|\.\w)" % re.escape(name), text):
            return True
        if any(rel.startswith(f) or (f and "/" + f in "/" + rel) for f in folders):
            return True
        return any(p.match(rel) or (p.match(name) and p.pattern != r"[^/]+$") for p in patterns)
    return named
