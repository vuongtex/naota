"""The part of a pack that lives inside the owner's brains.

Copies a pack's agents, workflows and skills into a brain, refreshes them,
and removes them again, without ever touching something the owner rewrote.
Everything app-specific is handed to PackContent; importing does no I/O.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import os
import re
import shutil
import stat
import threading
import uuid
from pathlib import Path
from typing import Any, Callable, Iterable

KINDS = ("agents", "workflows", "skills")
MODEL_FIELDS = ("model", "model_provider", "reasoning")
OFF = ".disabled"
STAGING = ".naota-goi-tam"
RETIRED_MIRRORS = "skills-da-go"

# Where an item stands compared with what the ledger says we placed.
MISSING, CLEAN, SHARED, EDITED, FOREIGN = "missing", "clean", "shared", "edited", "foreign"

_FRONT = re.compile(r"\A(\ufeff?---[ \t]*\r?\n)(.*?)(^---[ \t]*(?:\r?\n|\Z))", re.S | re.M)
_BARE_YAML = re.compile(r"[A-Za-z][\w./-]*\Z", re.A)
_YAML_WORDS = {"true", "false", "null", "yes", "no", "on", "off", "y", "n"}

_write_lock = threading.RLock()  # one install or removal at a time, across instances
_ledger_lock = threading.Lock()  # Windows cannot replace a file while it is being read


# ---------- small file helpers ----------

def _plain(name: Any) -> bool:
    """True when the name is one visible path segment, so joining it cannot escape."""
    return isinstance(name, str) and bool(name) and name[0] != "." and not re.search(r'[/\\:\0]', name)


def _is_link(path: Path) -> bool:
    if os.path.islink(path):
        return True
    try:  # a Windows junction; os.path.isjunction only exists from Python 3.12
        tag = getattr(os.lstat(path), "st_reparse_tag", 0)
    except OSError:
        return False
    return bool(tag) and tag == getattr(stat, "IO_REPARSE_TAG_MOUNT_POINT", None)


def _inside(path: Path, root: Path) -> bool:
    """True when path really lies below root once every link is followed."""
    real, base = (os.path.normcase(os.path.realpath(p)) for p in (path, root))
    try:
        return real != base and os.path.commonpath([real, base]) == base
    except ValueError:  # different Windows drives
        return False


def _same_dir(a: str | Path, b: str | Path) -> bool:
    if os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b)):
        return True
    try:
        return os.path.samefile(a, b)  # case-insensitive macOS volumes
    except OSError:
        return False


def _raise(error: OSError) -> None:
    raise error


def _files(folder: Path) -> list[Path]:
    """Every file below folder, in the order the stored hashes were built with."""
    found = []
    for here, dirs, names in os.walk(folder, onerror=_raise):
        dirs[:] = [d for d in dirs if not _is_link(Path(here, d))]  # os.walk follows junctions before 3.12
        found += [p for p in (Path(here, n) for n in names) if p.is_file()]

    def order(path: Path) -> tuple[str, ...]:
        parts = path.relative_to(folder).parts
        return tuple(p.lower() for p in parts) if os.name == "nt" else parts

    return sorted(found, key=order)


def _write(path: Path, data: bytes) -> None:
    with open(path, "wb") as out:
        out.write(data)
        out.flush()
        os.fsync(out.fileno())


def _discard(path: Path) -> None:
    """Delete a staging tree. Leftovers are harmless and retried by the next run."""
    for here, dirs, names in os.walk(path):
        dirs[:] = [d for d in dirs if not _is_link(Path(here, d))]
        for name in names:
            try:
                target = os.path.join(here, name)
                if not os.path.islink(target):
                    os.chmod(target, stat.S_IWRITE | stat.S_IREAD)  # rmtree fails on read-only files
            except OSError:
                pass
    shutil.rmtree(path, ignore_errors=True)


# ---------- front matter ----------

def _text(data: bytes) -> str:
    return data.decode("utf-8", "surrogateescape")  # lossless round trip for stray bytes


def _yaml_scalar(value: Any) -> str:
    if isinstance(value, str) and _BARE_YAML.match(value) and value.lower() not in _YAML_WORDS:
        return value
    return json.dumps(value, ensure_ascii=False, default=str)


def _set_front(text: str, values: dict[str, Any], drop: Iterable[str] = ()) -> str:
    """Set top-level keys in the front matter and leave every other line alone."""
    match = _FRONT.match(text)
    if not match:
        return text
    newline = "\r\n" if match[1].endswith("\r\n") else "\n"
    lines, left = [], dict(values)
    for line in match[2].splitlines(keepends=True):
        key = re.match(r"([\w-]+)[ \t]*:", line)
        name = key[1] if key else None
        if name in left:
            lines.append(f"{name}: {_yaml_scalar(left.pop(name))}{newline}")
        elif name not in drop and name not in values:
            lines.append(line)
    lines += [f"{k}: {_yaml_scalar(v)}{newline}" for k, v in left.items()]
    return match[1] + "".join(lines) + match[3] + text[match.end():]


# ---------- places inside a brain ----------

def _home(brain: Path, kind: str) -> Path:
    """Folder new items go to. An old-style brain keeps its old folder: creating
    the new one would hide every agent the owner already has."""
    root, old = brain / kind, brain / "Naota" / kind
    return old if kind != "skills" and not root.is_dir() and old.is_dir() else root


def _places(brain: Path, kind: str, slug: str) -> list[Path]:
    """Every place an item we placed may be now, the one the app shows first."""
    if kind == "skills":
        return [brain / "skills" / slug, brain / "skills" / OFF / slug]
    dirs = [_home(brain, kind), brain / kind, brain / "Naota" / kind]
    return [d / f"{slug}.md" for d in dict.fromkeys(dirs)]


def _present(path: Path) -> bool:
    if path.is_dir() and path.suffix != ".md" and not _is_link(path):
        try:
            return bool(_files(path))  # an emptied skill folder counts as deleted
        except OSError:
            return True
    return os.path.lexists(path)


def _full(path: str | Path) -> str:
    """The full path in this system's spelling: what the ledger and the screens get."""
    return os.path.abspath(path)


def _linked_homes(brain: Path) -> list[Path]:
    """Kind folders the owner replaced by a link to another place: part of the brain too."""
    homes = [brain / k for k in KINDS] + [brain / "Naota" / k for k in KINDS[:2]]
    return [h for h in homes if _is_link(h) and (h.parent == brain or _inside(h.parent, brain))]


def _within(path: Path, brain: Path) -> bool:
    """Really inside the brain, or inside a linked kind folder with no further link on the way."""
    return _inside(path, brain) or any(
        h in path.parents and _inside(path, h) for h in _linked_homes(brain))


def _staging(brain: Path, path: Path) -> Path:
    """Scratch folder on the same volume as path, so the final rename stays one step."""
    return next((h for h in _linked_homes(brain) if h in path.parents), brain) / STAGING


def _tidy(brain: Path) -> None:
    for folder in (brain, *_linked_homes(brain)):
        _discard(folder / STAGING)


# ---------- the ledger ----------

def _clean_items(raw: Any, root: str) -> dict[str, dict]:
    """Valid records only, each with the full path of its item (older ledgers
    stored it relative to the brain root, or not at all)."""
    items = {}
    for key, rec in raw.items() if isinstance(raw, dict) else ():
        kind, _, name = str(key).partition("/")
        if kind not in KINDS or not isinstance(rec, dict) or not isinstance(rec.get("hash"), str):
            continue
        where = rec["duong"].replace("\\", "/") if isinstance(rec.get("duong"), str) else ""
        slug = rec.get("slug") or re.sub(r"\.md$", "", where.rsplit("/", 1)[-1]) or name
        if _plain(slug):
            full = os.path.join(root, where) if where else _places(Path(root), kind, slug)[0]
            items[key] = {**rec, "duong": _full(full), "loai": kind, "slug": slug}
    return items


class _Ledger:
    """packs-state/<pack id>.json. A damaged file reads as an empty ledger."""

    def __init__(self, folder: Path, pack_id: str):
        self.path = folder / f"{pack_id}.json"
        self.brains: dict[str, dict[str, dict]] = {}
        try:
            with _ledger_lock:
                raw = json.loads(self.path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError, RecursionError):
            raw = None
        if not isinstance(raw, dict):
            return
        groups = raw["brains"].items() if isinstance(raw.get("brains"), dict) else ()
        for root, part in groups:
            self._merge(root, part.get("items") if isinstance(part, dict) else None)
        flat = raw.get("brain")
        if isinstance(flat, str) and flat and self.root_of(flat) is None:
            self._merge(flat, raw.get("items"))

    def _merge(self, root: str, raw_items: Any) -> None:
        items = _clean_items(raw_items, root) if root else {}
        if items:
            known = self.brains.setdefault(self.root_of(root) or root, {})
            for key, rec in items.items():
                known.setdefault(key, rec)

    def root_of(self, brain: str | Path) -> str | None:
        """The spelling this brain is stored under, if it is stored at all."""
        return next((r for r in self.brains if _same_dir(r, brain)), None)

    def save(self) -> None:
        held = {root: {"items": items} for root, items in self.brains.items() if items}
        with _ledger_lock:
            if not held:
                self.path.unlink(missing_ok=True)
                return
            first = next(iter(held))
            # The flat pair repeats the first brain for older Naota versions.
            body = {"brains": held, "brain": first, "items": held[first]["items"]}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_name(f".{self.path.name}.{uuid.uuid4().hex}.tmp")
            try:
                _write(temp, json.dumps(body, ensure_ascii=False, indent=1).encode("utf-8", "replace"))
                os.replace(temp, self.path)
            finally:
                temp.unlink(missing_ok=True)


# ---------- the unit itself ----------

class PackContent:
    """Everything the app needs to know or do about pack items inside brains.

    data_dir       folder that holds packs-state/
    normalise      text -> text, the shared normaliser behind the stored hashes
    read_front     file text -> dict of its YAML front matter
    say            (vietnamese, english) -> the sentence to show
    skill_name_ok  skill name -> bool, asked before a mirror is deleted
    assign_model   (agent file path, fields to keep) edits the file; optional
    """

    def __init__(self, data_dir: str | Path, *, normalise: Callable[[str], str],
                 read_front: Callable[[str], dict], say: Callable[[str, str], str],
                 skill_name_ok: Callable[[str], bool],
                 assign_model: Callable[[Path, dict], Any] | None = None):
        self._state = Path(data_dir) / "packs-state"
        self._normalise, self._read_front, self._say = normalise, read_front, say
        self._skill_name_ok, self._assign_model = skill_name_ok, assign_model

    # ----- questions -----

    @staticmethod
    def carried(pack_dir: str | Path) -> dict[str, list[str]]:
        """Names of what the pack brings. A folder that cannot be read counts as empty."""
        try:
            return PackContent._list_pack(Path(pack_dir))
        except OSError:
            return {kind: [] for kind in KINDS}

    @staticmethod
    def _list_pack(pack: Path) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {kind: [] for kind in KINDS}
        if not os.listdir(pack):  # a pack always has a manifest; this one was wiped
            raise FileNotFoundError(f"empty folder: {pack}")
        for kind in KINDS:
            if not (pack / kind).is_dir():
                continue
            for entry in sorted((pack / kind).iterdir(), key=lambda p: p.name):
                if kind == "skills":
                    # Exact spelling, also on file systems that ignore case.
                    exact = (entry / "SKILL.md").is_file() and "SKILL.md" in os.listdir(entry)
                    name = entry.name if exact else ""
                else:
                    name = entry.stem if entry.suffix.lower() == ".md" and entry.is_file() else ""
                if _plain(name) and name not in out[kind]:
                    out[kind].append(name)
        return out

    def status(self, pack_id: str, brain: str | Path | None = None) -> dict:
        """{con, tong, brains, dang_mo}: items left, items placed, brains that still
        hold some, and whether the open brain is one of them. Never raises."""
        out: dict[str, Any] = {"con": 0, "tong": 0, "brains": [], "dang_mo": False}
        try:
            for root, items in self._ledger(pack_id).brains.items():
                left = sum(any(map(_present, _places(Path(root), r["loai"], r["slug"])))
                           for r in items.values())
                out["con"] += left
                out["tong"] += len(items)
                if left:
                    out["brains"].append(root)
            out["dang_mo"] = bool(brain) and any(_same_dir(r, brain) for r in out["brains"])
        except Exception:
            pass
        return out

    def placed_agents(self, brain: str | Path) -> dict[str, str]:
        """{agent slug: pack id} for agents a pack placed and nobody edited. Never raises."""
        out: dict[str, str] = {}
        try:
            for pack_id in self._pack_ids():
                ledger = self._ledger(pack_id)
                for rec in ledger.brains.get(ledger.root_of(brain) or "", {}).values():
                    if rec["loai"] == "agents" and self._locate(Path(brain), rec, [])[1] == CLEAN:
                        out[rec["slug"]] = pack_id
        except Exception:
            pass
        return out

    def preview_removal(self, pack_id: str) -> dict:
        """What remove() would delete (xoa) and keep (giu), in every brain. Never raises."""
        out: dict[str, Any] = {"brain": "", "brains": [], "xoa": [], "giu": []}
        try:
            for root, items in self._ledger(pack_id).brains.items():
                brain = Path(root)
                if not brain.is_dir():
                    continue
                out["brains"].append(root)
                others = self._other_claims(pack_id, brain)
                for key, rec in items.items():
                    path, state = self._locate(brain, rec, others)
                    if path is not None:
                        out["xoa" if state == CLEAN else "giu"].append({
                            "khoa": key, "slug": rec["slug"], "loai": rec["loai"],
                            "duong": _full(path), "brain": root})
            out["brain"] = next(iter(out["brains"]), "")
        except Exception:
            pass
        return out

    # ----- install and update -----

    def install(self, pack_id: str, pack_dir: str | Path, brain: str | Path | None) -> dict:
        """Put the pack into brain and refresh every other brain that holds it.
        brain=None only refreshes. Problems end up in `loi`, they are not raised."""
        out = self._blank_result()
        pack = Path(pack_dir)
        with _write_lock:
            try:
                ledger, carried = self._ledger(pack_id), self._list_pack(pack)
            except (OSError, ValueError) as err:
                # Reading this as "the pack is empty" would disown everything it placed.
                out["loi"].append(self._say(f"Không đọc được gói {pack_id}: {err}",
                                            f"Could not read pack {pack_id}: {err}"))
                return out
            done = None
            if brain is not None:
                own = ledger.root_of(brain) or os.path.abspath(brain)
                if Path(own).is_dir():
                    out, done = self._sync(ledger, pack_id, pack, carried, own), own
                else:
                    out["loi"].append(self._say(f"Không thấy thư mục bộ não {own}",
                                                f"Brain folder not found: {own}"))
            for root in [r for r in ledger.brains if r != done]:
                self._refresh_other(ledger, pack_id, pack, carried, root, out)
            try:
                ledger.save()
            except OSError as err:
                out["loi"].append(self._say(f"Không ghi được sổ của gói: {err}",
                                            f"Could not save the pack record: {err}"))
        return out

    @staticmethod
    def _blank_result() -> dict[str, list]:
        return {k: [] for k in ("them", "cap_nhat", "doi_ten", "bo_qua", "loi", "brains_khac")}

    def _refresh_other(self, ledger: _Ledger, pack_id: str, pack: Path, carried: dict,
                       root: str, out: dict) -> None:
        brain, name = Path(root), os.path.basename(os.path.normpath(root)) or root
        others = self._other_claims(pack_id, brain) if brain.is_dir() else []
        if not brain.is_dir() or not any(self._locate(brain, rec, others)[0]
                                         for rec in ledger.brains[root].values()):
            del ledger.brains[root]  # the owner threw it away; do not bring it back
            return
        done = self._sync(ledger, pack_id, pack, carried, root)
        out["loi"] += [f"{name}: {line}" for line in done["loi"]]
        if done["them"] or done["cap_nhat"] or done["doi_ten"]:
            out["brains_khac"].append(name)

    def _sync(self, ledger: _Ledger, pack_id: str, pack: Path, carried: dict, root: str) -> dict:
        out, brain = self._blank_result(), Path(root)
        items = ledger.brains.setdefault(root, {})
        others = self._other_claims(pack_id, brain)
        for kind in KINDS:
            for name in carried[kind]:
                job = _Job(ledger, items, brain, kind, name, pack, carried[kind], others, out)
                try:
                    self._sync_item(job)
                except Exception as err:  # one broken item must not stop the rest
                    out["loi"].append(self._say(f"Không cài được {job.key}: {err}",
                                                f"Could not install {job.key}: {err}"))
        for key in [k for k in items if k.partition("/")[2] not in carried[k.partition("/")[0]]]:
            del items[key]  # the pack stopped shipping it: the file is the owner's now
        _tidy(brain)
        if not items:
            del ledger.brains[root]
        return out

    def _sync_item(self, job: "_Job") -> None:
        rec = job.items.get(job.key)
        if rec:
            path, state = self._locate(job.brain, rec, job.others)
            if state == EDITED:
                rec["duong"] = _full(path)  # the owner may have switched the skill on or off
                job.out["bo_qua"].append({"khoa": job.key, "vi_sao": self._say(
                    "Bạn đã sửa mục này nên bản của bạn được giữ nguyên.",
                    "You edited this item, so your version was left as it is.")})
                return
            if state in (CLEAN, SHARED):
                self._place(job, rec["slug"], path, "cap_nhat", replacing=rec)
                return
            if state == MISSING:
                folder = _home(job.brain, job.kind)
                if job.kind == "skills" and Path(rec["duong"]).parent.name == OFF:
                    folder /= OFF
                self._place(job, rec["slug"], folder / job.file_name(rec["slug"]), "them")
                return
        self._place_new(job)

    def _place_new(self, job: "_Job") -> None:
        """First free name: x, x-2, x-3... An identical copy met on the way is adopted."""
        ours = {r["slug"].casefold() for k, r in job.items.items()
                if k != job.key and r["loai"] == job.kind}
        wanted = ours | {n.casefold() for n in job.siblings}
        for slug in itertools.chain([job.name], (f"{job.name}-{n}" for n in itertools.count(2))):
            if slug != job.name and slug.casefold() in wanted:
                continue  # another item of this pack uses, or will want, that name
            places = _places(job.brain, job.kind, slug)[:2 if job.kind == "skills" else 1]
            taken = next((p for p in places if _present(p)), None)
            if taken is None:
                if slug.casefold() not in ours:
                    self._place(job, slug, places[0], "them" if slug == job.name else "doi_ten")
                    return
            elif (slug.casefold() not in ours and self._touchable(taken, job.brain)
                  and not any(r["loai"] == job.kind and r["slug"].casefold() == slug.casefold()
                              for r in job.others)
                  and self._print(job.kind, taken) == self._source_print(job, slug)):
                self._record(job, slug, taken)
                job.out["cap_nhat"].append({"khoa": job.key, "duong": _full(taken)})
                return

    def _place(self, job: "_Job", slug: str, target: Path, outcome: str,
               replacing: dict | None = None) -> None:
        if not _within(target, job.brain):
            raise OSError(self._say("thư mục này nằm ngoài bộ não", "this folder is outside the brain"))
        keep = self._model_of(target) if replacing and job.kind == "agents" else {}
        staged = _staging(job.brain, target) / uuid.uuid4().hex
        self._stage(job, slug, staged, keep)
        if replacing:
            # If power fails after the swap, this mark proves the new content is still ours.
            job.items[job.key] = {**replacing, "dang_ghi": self._print(job.kind, staged)}
            job.ledger.save()
        target.parent.mkdir(parents=True, exist_ok=True)
        if job.kind == "skills":
            self._swap_folder(staged, target)
        else:
            os.replace(staged, target)
        if job.kind == "agents" and self._assign_model:
            before = target.read_bytes()
            try:
                self._assign_model(target, keep)
            except Exception as err:
                _write(target, before)  # it may have stopped halfway through the file
                job.out["loi"].append(self._say(
                    f"Đã cài {job.key} nhưng chưa gán được mô hình: {err}",
                    f"Installed {job.key}, but no model could be assigned: {err}"))
        self._record(job, slug, target)
        entry = {"khoa": job.key, "duong": _full(target)}
        if outcome == "doi_ten":
            entry |= {"slug": slug, "goc": job.name, "loai": job.kind}
        job.out[outcome].append(entry)

    def _record(self, job: "_Job", slug: str, path: Path) -> None:
        digest = self._hash(job.kind, path)
        if digest is None:
            raise OSError(self._say("không đọc lại được bản vừa chép", "the new copy cannot be read back"))
        job.items[job.key] = {"duong": _full(path), "hash": digest,
                              "loai": job.kind, "slug": slug}
        job.ledger.save()

    def _pack_text(self, job: "_Job", slug: str, data: bytes) -> str:
        text = _text(data)
        return text if slug == job.name else _set_front(text, {"slug": slug})

    def _stage(self, job: "_Job", slug: str, staged: Path, keep: dict) -> None:
        staged.parent.mkdir(exist_ok=True)
        if job.kind != "skills":
            text = self._pack_text(job, slug, job.source.read_bytes())
            if keep:
                text = _set_front(text, keep, drop=MODEL_FIELDS)
            _write(staged, text.encode("utf-8", "surrogateescape"))
            return
        for src in _files(job.source):
            inner = src.relative_to(job.source)
            dest, data = staged / inner, src.read_bytes()
            if inner == Path("SKILL.md"):
                data = self._pack_text(job, slug, data).encode("utf-8", "surrogateescape")
            dest.parent.mkdir(parents=True, exist_ok=True)
            _write(dest, data)
            if os.name != "nt":  # helper scripts must stay executable
                dest.chmod(stat.S_IMODE(src.stat().st_mode) | stat.S_IWUSR | stat.S_IRUSR)

    @staticmethod
    def _swap_folder(staged: Path, target: Path) -> None:
        old = staged.with_name(staged.name + ".old")
        had = os.path.lexists(target)
        if had:
            os.rename(target, old)
        try:
            os.rename(staged, target)
        except OSError:
            if had:
                os.rename(old, target)
            raise

    def _model_of(self, path: Path) -> dict:
        try:
            front = self._front(_text(path.read_bytes()))
        except Exception:
            return {}
        return {f: front[f] for f in MODEL_FIELDS if front.get(f) not in (None, "")}

    # ----- removal -----

    def remove(self, pack_id: str) -> dict:
        """Delete untouched items from every brain, keep edited ones, forget the pack.
        An item that could not be deleted stays on record so removal can be retried."""
        gone: dict[str, None] = {}
        kept: dict[str, None] = {}
        errors: list[str] = []
        with _write_lock:
            try:
                ledger = self._ledger(pack_id)
                for root in list(ledger.brains):
                    self._remove_from(ledger, pack_id, root, gone, kept, errors)
                ledger.save()
            except (OSError, ValueError) as err:
                errors.append(self._say(f"Chưa gỡ xong gói {pack_id}: {err}",
                                        f"Pack {pack_id} was not fully removed: {err}"))
        return {"da_xoa": list(gone), "giu_lai": list(kept), "loi": errors}

    def _remove_from(self, ledger: _Ledger, pack_id: str, root: str,
                     gone: dict, kept: dict, errors: list[str]) -> None:
        brain, items = Path(root), ledger.brains[root]
        others = self._other_claims(pack_id, brain) if brain.is_dir() else []
        for key, rec in list(items.items()):
            try:
                path, state = self._locate(brain, rec, others) if brain.is_dir() else (None, MISSING)
                if state == CLEAN:
                    if rec["loai"] == "skills":
                        # Mirror first: if it is locked, the skill stays and a retry finds both.
                        self._drop_mirrors(brain, rec, errors)
                    self._delete(brain, path)
                    gone[key] = None
                elif path is not None:
                    kept[key] = None
                del items[key]
            except Exception as err:
                errors.append(self._say(f"Không xoá được {key}: {err}", f"Could not delete {key}: {err}"))
        _tidy(brain)

    @staticmethod
    def _delete(brain: Path, path: Path) -> None:
        """Move out in one step, then delete, so a locked file cannot leave half an item."""
        bin_dir = _staging(brain, path)
        bin_dir.mkdir(exist_ok=True)
        os.rename(path, bin_dir / uuid.uuid4().hex)

    def _drop_mirrors(self, brain: Path, rec: dict, errors: list[str]) -> None:
        slug, claude = rec["slug"], brain / ".claude"
        if not self._skill_name_ok(slug):
            return
        for mirror in (claude / "skills" / slug, claude / "skills" / OFF / slug):
            if not os.path.lexists(mirror):
                continue
            if not _inside(mirror.parent, brain):
                errors.append(self._say(
                    f"Bản soi của {slug} nằm ngoài bộ não nên không xoá: {mirror}",
                    f"The mirror of {slug} is outside the brain and was not deleted: {mirror}"))
            elif _is_link(mirror):
                os.unlink(mirror)  # only the link, never what it points at
            elif self._hash("skills", mirror) == rec["hash"]:
                self._delete(brain, mirror)
            else:
                # Stale, or written in by the owner: stop it running without losing the text.
                attic = claude / RETIRED_MIRRORS
                attic.mkdir(exist_ok=True)
                names = itertools.chain([slug], (f"{slug}-{n}" for n in itertools.count(2)))
                os.rename(mirror, next(attic / n for n in names if not os.path.lexists(attic / n)))

    # ----- comparing -----

    def _hash(self, kind: str, path: Path) -> str | None:
        """The stored-hash formula. Copies already on customers' machines depend on it."""
        try:
            digest = hashlib.sha256()
            for file in _files(path) if kind == "skills" else [path]:
                if kind == "skills":
                    digest.update(file.relative_to(path).as_posix().encode("utf-8", "replace"))
                digest.update(self._normalise(file.read_bytes().decode("utf-8", "replace")).encode("utf-8"))
            return digest.hexdigest()
        except Exception:
            return None  # unreadable never equals a stored hash, so it is left alone

    def _front(self, text: str) -> dict:
        front = self._read_front(text.replace("\r\n", "\n").lstrip("\ufeff"))
        return front if isinstance(front, dict) else {}

    def _agent_print(self, text: str) -> str:
        """Agent content without its model choice, however the front matter is laid out."""
        text = self._normalise(text)
        match = _FRONT.match(text)
        if match:
            try:
                front = {str(k): v for k, v in self._front(text).items() if k not in MODEL_FIELDS}
                text = json.dumps(front, sort_keys=True, default=str) + text[match.end():]
            except Exception:
                pass  # front matter that does not parse is compared as written
        return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()

    def _print(self, kind: str, path: Path) -> str | None:
        if kind != "agents":
            return self._hash(kind, path)
        try:
            return self._agent_print(path.read_bytes().decode("utf-8", "replace"))
        except Exception:
            return None

    def _source_print(self, job: "_Job", slug: str) -> str | None:
        """What the pack's copy would look like under this name; a rename changes its slug."""
        staged = job.brain / STAGING / uuid.uuid4().hex
        self._stage(job, slug, staged, {})
        return self._print(job.kind, staged) or ""

    @staticmethod
    def _touchable(path: Path, brain: Path) -> bool:
        return not _is_link(path) and _within(path, brain)

    def _matches(self, brain: Path, rec: dict, path: Path) -> bool:
        if not self._touchable(path, brain):
            return False
        digest = self._hash(rec["loai"], path)
        if digest is None:
            return False
        return digest == rec["hash"] or (
            bool(rec.get("dang_ghi")) and self._print(rec["loai"], path) == rec["dang_ghi"])

    def _locate(self, brain: Path, rec: dict, others: list[dict]) -> tuple[Path | None, str]:
        """Find an item we placed and say what happened to it since."""
        found = [p for p in _places(brain, rec["loai"], rec["slug"]) if _present(p)]
        rivals = [o for o in others if o["loai"] == rec["loai"]
                  and o["slug"].casefold() == rec["slug"].casefold()]
        for path in found:
            if self._matches(brain, rec, path):
                shared = any(self._matches(brain, o, path) for o in rivals)
                return path, SHARED if shared else CLEAN
        for path in found:
            if not any(self._matches(brain, o, path) for o in rivals):
                return path, EDITED
        return None, FOREIGN if found else MISSING

    # ----- ledgers -----

    def _ledger(self, pack_id: str) -> _Ledger:
        if not _plain(pack_id):
            raise ValueError(self._say(f"mã gói không hợp lệ: {pack_id!r}", f"invalid pack id: {pack_id!r}"))
        return _Ledger(self._state, pack_id)

    def _pack_ids(self) -> list[str]:
        if not self._state.is_dir():
            return []
        return sorted(p.stem for p in self._state.glob("*.json") if _plain(p.stem))

    def _other_claims(self, pack_id: str, brain: Path) -> list[dict]:
        """Items other packs placed in this brain: neither ours to adopt nor to delete."""
        out: list[dict] = []
        for other in self._pack_ids():
            if other.casefold() != pack_id.casefold():
                ledger = self._ledger(other)
                out += ledger.brains.get(ledger.root_of(brain) or "", {}).values()
        return out


class _Job:
    """One pack item on its way into one brain."""

    def __init__(self, ledger: _Ledger, items: dict, brain: Path, kind: str, name: str,
                 pack: Path, siblings: list[str], others: list[dict], out: dict):
        self.ledger, self.items, self.brain, self.kind, self.name = ledger, items, brain, kind, name
        self.siblings, self.others, self.out = siblings, others, out
        self.key = f"{kind}/{name}"
        self.source = pack / kind / self.file_name(name)
        if kind != "skills" and not self.source.is_file():
            # The pack may spell the extension .MD or .Md; the brain copy is always .md.
            twins = sorted(p for p in (pack / kind).iterdir()
                           if p.stem == name and p.suffix.lower() == ".md" and p.is_file())
            self.source = twins[0] if twins else self.source

    def file_name(self, slug: str) -> str:
        return slug if self.kind == "skills" else f"{slug}.md"
