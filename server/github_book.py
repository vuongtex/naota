"""github.json: which repositories are downloaded, per brain, and what each chat chose."""
import json
import os
import threading

from github_common import write_atomic


class RepoBook:
    def __init__(self, state_dir, same_brain):
        self.path = os.path.join(state_dir, "github.json")
        self._same = same_brain
        self._lock = threading.RLock()

    def read(self):
        with self._lock:
            try:
                with open(self.path, encoding="utf-8") as handle:
                    data = json.load(handle)
                if not isinstance(data, dict) or not isinstance(data.get("repos", []), list):
                    raise ValueError
            except FileNotFoundError:
                data = {}
            except ValueError:                   # broken: keep it beside us, start again, delete no download
                os.replace(self.path, self.path + ".broken")
                data = {}
            data["version"] = 1
            data["repos"] = [r for r in data.get("repos") or [] if isinstance(r, dict) and r.get("full_name")]
            for part in ("bases", "seeded"):
                kept = data.get(part)
                data[part] = kept if isinstance(kept, dict) else {}
            return data

    def change(self, edit):
        """edit(data) changes the ledger in place; what it returns is handed back."""
        with self._lock:
            data = self.read()
            out = edit(data)
            write_atomic(self.path, json.dumps(data, ensure_ascii=False, indent=1))
            return out

    def same(self, one, other):
        if one == other:
            return True
        try:
            return bool(one and other and self._same(one, other))
        except Exception:
            return False                         # an unknown or deleted brain is nobody else's

    def find(self, data, brain, name):
        """The row written exactly like the brain wins over one that merely means the same brain."""
        rows = [r for r in data["repos"] if str(r["full_name"]).lower() == str(name).lower()]
        return (next((r for r in rows if r.get("brain") == brain), None)
                or next((r for r in rows if self.same(r.get("brain"), brain)), None))

    def entry(self, brain, name):
        return self.find(self.read(), brain, name)

    def of_brain(self, brain):
        seen = {}
        for row in self.read()["repos"]:
            if self.same(row.get("brain"), brain):
                key = str(row["full_name"]).lower()
                if key not in seen or row.get("brain") == brain:
                    seen[key] = row
        return list(seen.values())

    def by_git_dir(self, shared):
        """The row whose download owns this git folder: how a folder is recognised as ours."""
        want = os.path.normcase(os.path.realpath(shared))
        return next((r for r in self.read()["repos"] if r.get("path")
                     and os.path.normcase(os.path.realpath(os.path.join(str(r["path"]), ".git"))) == want), None)

    @staticmethod
    def mark_seeded(data, sid, name):
        kept = data["seeded"].get(str(sid))
        data["seeded"][str(sid)] = [*(kept if isinstance(kept, list) else []), name.lower()]

    @staticmethod
    def set_base(data, sid, name, branch):
        """branch "" forgets the choice, and an empty choice leaves no trace."""
        chosen = data["bases"].get(str(sid))
        chosen = chosen if isinstance(chosen, dict) else {}
        chosen.pop(name.lower(), None)
        if branch:
            chosen[name.lower()] = branch
        if chosen:
            data["bases"][str(sid)] = chosen
        else:
            data["bases"].pop(str(sid), None)
