"""Stand-ins for the tests: a GitHub with real git behind it, a stranger's server, the app around us.

All git runs on throw-away repositories in the system's temp folder, with a config of their own.
"""
import asyncio
import base64
import faulthandler
import gzip
import http.server
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from urllib.parse import unquote

import httpx

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "server"))
ROOT = os.path.realpath(tempfile.mkdtemp(prefix="ngh-"))
GLOBAL = os.path.join(ROOT, "global.gitconfig")
open(GLOBAL, "w").close()
for _key in [k for k in os.environ if k.startswith("GIT_")]:
    del os.environ[_key]
os.environ.update(GIT_CONFIG_GLOBAL=GLOBAL, GIT_CONFIG_NOSYSTEM="1", GIT_CEILING_DIRECTORIES=ROOT)
TOKEN = "ghu_" + "Tk9" * 12
_cases = []


def case(func):
    _cases.append(func)
    return func


def finish():
    """Run every case, print each, leave with 1 when one is red."""
    only, bad = sys.argv[1:], 0
    faulthandler.dump_traceback_later(900, exit=True)      # a hang shows where it hangs
    for func in _cases:
        if only and not any(o in func.__name__ for o in only):
            continue
        begun = time.monotonic()
        try:
            out = func()
            if asyncio.iscoroutine(out):
                asyncio.run(out)
            print("ok  ", func.__name__, "-", (func.__doc__ or "").strip(), f"[{time.monotonic() - begun:.0f} s]")
        except Exception:
            bad += 1
            print("FAIL", func.__name__, "-", (func.__doc__ or "").strip())
            traceback.print_exc()
    for server in _servers:
        server.shutdown()

    def unlock(func, path, _exc):
        os.chmod(path, stat.S_IWRITE)
        func(path)
    try:
        shutil.rmtree(ROOT, onerror=unlock)
    except OSError:
        pass
    print(f"{len(_cases) - bad if not only else '?'} ok, {bad} failed")
    sys.stdout.flush()
    os._exit(1 if bad else 0)


def pick(vi, en):
    return vi


def git(folder, *args, data=None, env=None, check=True):
    done = subprocess.run(["git", *args], cwd=folder, input=data or "", capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
                               "GIT_COMMITTER_EMAIL": "t@t", **(env or {})})
    if check and done.returncode:
        raise AssertionError(f"git {args}: {done.stderr}")
    return done.stdout.strip()


def fresh(name="t"):
    return tempfile.mkdtemp(prefix=name + "-", dir=ROOT)


def place(root, path):
    """Joining the pieces of "D:/x" would drop the slash after the drive and mean "x in the current folder of D:"."""
    return path if os.path.isabs(path) else os.path.join(root, *path.split("/"))


def write(root, path, text):
    full = place(root, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "wb") as handle:
        handle.write(text if isinstance(text, bytes) else text.encode("utf-8"))
    return full


def read(root, path):
    with open(place(root, path), encoding="utf-8") as handle:
        return handle.read()


def small_repo(files, name="repo"):
    """A plain local repository with one commit on main."""
    folder = fresh(name)
    git(folder, "init", "-q", "-b", "main")
    for path, text in files.items():
        write(folder, path, text)
    git(folder, "add", "-A")
    git(folder, "commit", "-q", "--allow-empty", "-m", "start")
    return folder


# ---- servers

_servers = []


class _Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_args):
        pass

    def _body(self):
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            out = b""
            while True:
                size = int(self.rfile.readline().strip() or b"0", 16)
                out += self.rfile.read(size)
                self.rfile.readline()
                if not size:
                    return out
        return self.rfile.read(int(self.headers.get("Content-Length") or 0))

    def _answer(self, status, headers, body=b""):
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve(self):
        body = self._body()
        self.server.seen.append((self.command, self.path, dict(self.headers), body))
        self.server.answer(self, body)

    do_GET = do_POST = _serve


def serve(answer):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    server.daemon_threads = True
    server.handle_error = lambda *_a: None          # git hangs up when it has heard enough
    server.seen, server.answer = [], answer
    server.url = f"http://127.0.0.1:{server.server_address[1]}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    _servers.append(server)
    return server


def stranger():
    """A foreign host that writes down everything it is sent."""
    return serve(lambda h, _b: h._answer(401, {"WWW-Authenticate": 'Basic realm="x"'}))


def leaked(server, token=TOKEN):
    basic = base64.b64encode(("x-access-token:" + token).encode()).decode()
    return any(token in repr(s) or basic in repr(s) for s in server.seen)


class FakeGitHub:
    """github.com and api.github.com: bare repositories, pull requests, checks."""

    def __init__(self, token=TOKEN):
        self.root, self.token, self.server = fresh("hub"), token, serve(self._git)
        self.repos, self.pulls, self.checks, self.states, self.logs = {}, {}, {}, {}, {}
        self.calls, self.fail, self.required, self.user = [], {}, {}, {"login": "ancoffee", "id": 77}
        self.scopes, self.reruns, self.draft_ok, self.blocked_push, self.installs = None, [], True, "", 1
        self.git_moved = {}
        self.methods_refused, self.behind, self.oauth = {}, set(), []
        self.lock = threading.RLock()

    # git over http
    def _git(self, handler, body):
        basic = base64.b64encode(("x-access-token:" + self.token).encode()).decode()
        if handler.headers.get("Authorization") != "Basic " + basic:
            handler._answer(401, {"WWW-Authenticate": 'Basic realm="GitHub"'})
            return
        path, _q, query = handler.path.partition("?")
        for old, new in self.git_moved.items():
            if path.startswith(f"/{old}.git"):
                handler._answer(301, {"Location": self.server.url + handler.path.replace(old, new, 1)})
                return
        if self.blocked_push and "receive-pack" in handler.path:
            handler._answer(int(self.blocked_push), {})
            return
        if handler.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
        env = {**os.environ, "GIT_PROJECT_ROOT": self.root, "GIT_HTTP_EXPORT_ALL": "1", "PATH_INFO": unquote(path),
               "QUERY_STRING": query, "REQUEST_METHOD": handler.command, "REMOTE_USER": "x", "REMOTE_ADDR": "127.0.0.1",
               "CONTENT_TYPE": handler.headers.get("Content-Type") or "", "CONTENT_LENGTH": str(len(body)),
               "GIT_PROTOCOL": handler.headers.get("Git-Protocol") or ""}
        out = subprocess.run(["git", "http-backend"], input=body, capture_output=True, env=env).stdout
        head, _sep, rest = out.partition(b"\r\n\r\n")
        headers = dict(line.split(": ", 1) for line in head.decode().split("\r\n") if ": " in line)
        status = int(headers.pop("Status", "200").split()[0])
        handler._answer(status, headers, rest)

    def add_repo(self, name, files=None, private=True, branch="main", **more):
        bare = os.path.join(self.root, *(name + ".git").split("/"))
        os.makedirs(bare)
        git(bare, "init", "-q", "--bare", "-b", branch)
        for key in ("uploadpack.allowFilter", "uploadpack.allowAnySHA1InWant", "http.receivepack"):
            git(bare, "config", key, "true")
        self.repos[name.lower()] = {
            "id": 1000 + len(self.repos), "full_name": name, "private": private, "default_branch": branch,
            "description": "d" * 200, "pushed_at": "2026-01-01T00:00:00Z", "clone_url": f"{self.server.url}/{name}.git",
            "permissions": {"push": True}, "allow_squash_merge": True, "allow_merge_commit": True,
            "allow_rebase_merge": False, "_bare": bare, **more}
        if files is not None:
            self.commit(name, files, "first", branch)
        return self.repos[name.lower()]

    def commit(self, name, files, message="more", branch="main"):
        """A commit made by someone else. None as content deletes."""
        bare, work = self.repos[name.lower()]["_bare"], fresh("other")
        git(work, "init", "-q", "-b", branch)
        if git(bare, "rev-parse", "--verify", "-q", "refs/heads/" + branch, check=False):
            git(work, "pull", "-q", bare, branch)
        for path, text in files.items():
            if text is None:
                os.unlink(os.path.join(work, *path.split("/")))
            else:
                write(work, path, text)
        git(work, "add", "-A")
        git(work, "commit", "-q", "--allow-empty", "-m", message)
        git(work, "push", "-q", bare, "HEAD:refs/heads/" + branch)
        return git(work, "rev-parse", "HEAD")

    def branch(self, name, new, source="main"):
        bare = self.repos[name.lower()]["_bare"]
        git(bare, "update-ref", "refs/heads/" + new, "refs/heads/" + source)

    def sha(self, name, ref):
        return git(self.repos[name.lower()]["_bare"], "rev-parse", "--verify", "-q", ref, check=False)

    def show(self, name, ref, path):
        return git(self.repos[name.lower()]["_bare"], "show", f"{ref}:{path}")

    def check(self, name, sha, conclusion, title="test", log=None, status="completed"):
        """A GitHub Actions job result for a commit."""
        with self.lock:
            number = 5000 + sum(map(len, self.checks.values()))
            self.checks.setdefault((name.lower(), sha), []).append({
                "id": number, "name": title, "status": status, "conclusion": conclusion if status == "completed" else None,
                "app": {"id": 1, "slug": "github-actions"}, "html_url": f"https://github.com/{name}/actions/runs/1/job/{number}"})
            if log is not None:
                self.logs[number] = log
            return number

    # the API
    def transport(self):
        return httpx.MockTransport(self._api)

    def _pull_json(self, pull):
        bare = self.repos[pull["_repo"]]["_bare"]
        if pull["state"] == "open":
            pull["head"]["sha"] = git(bare, "rev-parse", "refs/heads/" + pull["head"]["ref"], check=False) or pull["head"]["sha"]
            git(bare, "update-ref", f"refs/pull/{pull['number']}/head", pull["head"]["sha"])
            clash = subprocess.run(["git", "merge-tree", "--write-tree", "refs/heads/" + pull["base"]["ref"], pull["head"]["sha"]],
                                   cwd=bare, capture_output=True).returncode
            pull["mergeable"] = not clash
            pull["mergeable_state"] = pull.get("_state") or (
                "dirty" if clash else "draft" if pull["draft"] else "behind" if pull["number"] in self.behind else "clean")
        return {k: v for k, v in pull.items() if not k.startswith("_")}

    def _merge(self, pull):
        bare, base = self.repos[pull["_repo"]]["_bare"], pull["base"]["ref"]
        tree = git(bare, "merge-tree", "--write-tree", "refs/heads/" + base, pull["head"]["sha"]).split("\n")[0]
        sha = git(bare, "commit-tree", tree, "-p", "refs/heads/" + base, "-m", pull["title"])
        git(bare, "update-ref", "refs/heads/" + base, sha)
        pull.update(state="closed", merged=True, merged_at="now", merge_commit_sha=sha)
        return sha

    def _api(self, request):
        with self.lock:
            path = unquote(request.url.path)
            self.calls.append((request.method, path, dict(request.headers), request.content))
            for pattern, status in self.fail.items():
                method, _sp, rest = pattern.partition(" ")
                if method == request.method and re.search(rest, path):
                    if status == 0:
                        raise httpx.ConnectError("no network")
                    body = status[1] if isinstance(status, tuple) else {"message": "refused"}
                    return httpx.Response(status[0] if isinstance(status, tuple) else status, json=body)
            if request.url.host == "github.com":
                return self._web(request, path)
            if request.url.host == "logs.example":
                return httpx.Response(200, text=self.logs.get(int(path.split("/")[-1]), ""))
            if request.headers.get("authorization") != "Bearer " + self.token:
                return httpx.Response(401, json={"message": "Bad credentials"})
            return self._route(request, path, json.loads(request.content or b"{}"))

    def _web(self, request, path):
        out = self.oauth.pop(0) if self.oauth else {"error": "authorization_pending"}
        return httpx.Response(200, json=out)

    def _route(self, request, path, body):
        ok, query = (lambda value, status=200: httpx.Response(status, json=value)), dict(request.url.params)
        missing = httpx.Response(404, json={"message": "Not Found"})

        def page(rows):
            size, number = int(query.get("per_page", 30)), int(query.get("page", 1))
            return rows[(number - 1) * size:number * size]
        if path == "/user":
            head = {} if self.scopes is None else {"X-OAuth-Scopes": self.scopes}
            return httpx.Response(200, json=self.user, headers=head)
        if path == "/user/installations":
            return ok({"total_count": self.installs})
        if path == "/user/repos":
            return ok(page([{k: v for k, v in r.items() if k[0] != "_"} for r in self.repos.values()]))
        if path == "/graphql":
            pull = next(p for p in self.pulls.values() if p["node_id"] == body["variables"]["id"])
            pull["draft"] = False
            return ok({"data": {}})
        found = re.match(r"/repos/([^/]+/[^/]+)(/.*)?$", path)
        repo = self.repos.get(found.group(1).lower()) if found else None
        if not repo:
            return missing
        if repo.get("_moved"):
            return httpx.Response(301, headers={"Location": f"https://api.github.com/repos/{repo['_moved']}{found.group(2) or ''}"})
        name, rest, bare = found.group(1).lower(), found.group(2) or "", repo["_bare"]
        if not rest:
            return ok({k: v for k, v in repo.items() if k[0] != "_"})
        if rest == "/branches":
            return ok(page([{"name": n} for n in git(bare, "for-each-ref", "--format=%(refname:lstrip=2)", "refs/heads").split("\n")]))
        found = re.match(r"/branches/(.+)/protection/required_status_checks$", rest)
        if found:
            need = self.required.get(name, [])
            return ok({"contexts": need}) if need else httpx.Response(403 if need is None else 404, json={"message": "no"})
        if rest.startswith("/rules/"):
            return ok([])
        if rest.startswith("/branches/"):
            sha = git(bare, "rev-parse", "--verify", "-q", "refs/heads/" + rest[10:], check=False)
            return ok({"name": rest[10:], "commit": {"sha": sha}}) if sha else missing
        found = re.match(r"/commits/(\w+)/(check-runs|status)$", rest)
        if found:
            key = (name, found.group(1))
            if found.group(2) == "status":
                return ok({"statuses": page(self.states.get(key, []))})
            return ok({"total_count": 0, "check_runs": page(self.checks.get(key, []))})
        found = re.match(r"/actions/jobs/(\d+)/(logs|rerun)$", rest)
        if found:
            number = int(found.group(1))
            if found.group(2) == "rerun":
                self.reruns.append(number)
                return ok({}, 201)
            if number not in self.logs:
                return missing
            return httpx.Response(302, headers={"Location": f"https://logs.example/{number}"})
        if rest == "/pulls" and request.method == "GET":
            branch = query["head"].split(":", 1)[1]
            rows = [self._pull_json(p) for p in self.pulls.values() if p["_repo"] == name and p["head"]["ref"] == branch]
            return ok(page(rows[::-1]))
        if rest == "/pulls":
            if body["draft"] and not self.draft_ok:
                return httpx.Response(422, json={"message": "Draft pull requests are not supported in this repository."})
            number = len(self.pulls) + 1
            self.pulls[number] = {"number": number, "node_id": f"PR_{number}", "state": "open", "draft": body["draft"],
                                  "title": body["title"], "body": body["body"], "merged": False, "merged_at": None,
                                  "merge_commit_sha": None, "head": {"ref": body["head"], "sha": ""},
                                  "base": {"ref": body["base"]}, "_repo": name,
                                  "html_url": f"https://github.com/{name}/pull/{number}"}
            return ok(self._pull_json(self.pulls[number]), 201)
        found = re.match(r"/pulls/(\d+)(/merge|/update-branch)?$", rest)
        pull = self.pulls.get(int(found.group(1))) if found else None
        if not pull:
            return missing
        if not found.group(2):
            return ok(self._pull_json(pull))
        self._pull_json(pull)
        if found.group(2) == "/update-branch":
            base, head = "refs/heads/" + pull["base"]["ref"], pull["head"]["sha"]
            tree = git(bare, "merge-tree", "--write-tree", head, base).split("\n")[0]
            git(bare, "update-ref", "refs/heads/" + pull["head"]["ref"],
                git(bare, "commit-tree", tree, "-p", head, "-p", base, "-m", "Merge main"))
            self.behind.discard(pull["number"])
            return ok({}, 202)
        if pull["draft"]:
            return httpx.Response(405, json={"message": "Pull Request is still a draft"})
        if body["sha"] != pull["head"]["sha"]:
            return httpx.Response(409, json={"message": "Head branch was modified."})
        if body["merge_method"] in self.methods_refused:
            return httpx.Response(405, json={"message": self.methods_refused[body["merge_method"]]})
        return ok({"merged": True, "sha": self._merge(pull)})


# ---- the app around the hub

class FakeFolders:
    """The app's ledger of working folders."""

    def __init__(self):
        self.items, self.chats, self.trees, self.reads = {}, {}, {}, 0

    def add(self, brain, path, source, repo):
        for fid, item in self.items.items():
            if item["path"] == path:
                return fid
        fid = f"f{len(self.items) + 1}"
        self.items[fid] = {"id": fid, "path": path, "source": source, "repo": repo}
        return fid

    def remove(self, brain, fid):
        self.items.pop(fid, None)
        for ids in self.chats.values():
            if fid in ids:
                ids.remove(fid)

    def of_session(self, brain, sid):
        self.reads += 1
        return [self.items[f] for f in self.chats.get(sid, []) if f in self.items]

    def set_session(self, brain, sid, ids):
        self.chats[sid] = list(ids)

    def get_worktree(self, brain, sid, fid):
        return self.trees.get((sid, fid), "")

    def set_worktree(self, brain, sid, fid, path, branch):
        self.trees[(sid, fid)] = path

    def clear_worktree(self, brain, sid, fid):
        self.trees.pop((sid, fid), None)

    def sessions_of(self, brain, fid):
        return [s for s, ids in self.chats.items() if fid in ids]

    def forget_session(self, sid):
        self.chats.pop(sid, None)
        self.trees = {k: v for k, v in self.trees.items() if k[0] != sid}

    def current_branch(self, path):
        return git(path, "symbolic-ref", "--short", "-q", "HEAD", check=False)


class FakeApp:
    def __init__(self, state, brains=("brain",)):
        self.settings, self.backup, self.security = {}, "", []
        self.brains = {b: os.path.join(state, "b", b) for b in brains}
        self.folders, self.told, self.turns, self.inboxed, self.lines = FakeFolders(), [], [], [], []
        self.group, self.can_open, self.chat, self.cards, self.answers, self.asked = None, True, {}, [], [], []
        self.live = []

    def load_settings(self):
        return json.loads(json.dumps(self.settings))

    def save_settings(self, block):
        self.settings = dict(block)

    def backup_token(self):
        return self.backup

    def has_git(self):
        return True

    def log_security(self, event, who, detail):
        self.security.append((event, who, detail))

    def clean_env(self, env):
        return {k: v for k, v in env.items() if "SECRET" not in k and "TOKEN" not in k}

    def yaml_load(self, text):
        import yaml
        return yaml.safe_load(text)

    def brain_path(self, brain):
        return self.brains.get(brain, brain.replace("path:", ""))

    brain_dir = brain_path

    def same_brain(self, one, other):
        return os.path.normcase(self.brain_path(one)) == os.path.normcase(self.brain_path(other))

    def mask_secrets(self, text):
        return re.sub(r"sk-[A-Za-z0-9]{16,}", "[key]", text)

    def session(self, sid):
        return {"title": "Tên cuộc", "task": "", "engine": "claude", "model": "opus", "brain": "brain", **self.chat}

    def group_of(self, sid):
        return self.group

    def group_line(self, gid, text):
        self.lines.append(text)

    def inbox(self, sid, text, good):
        self.inboxed.append((text, good))

    def tell_owner(self, sid, text, good):
        self.told.append((text, good))

    async def open_turn(self, sid, text):
        self.turns.append(text)
        return self.can_open

    def give_group(self, gid, text, key):
        self.turns.append((key, text))
        return self.can_open

    def model_cards(self):
        return self.cards

    async def ask_model(self, prompt, engine, model, effort, folder):
        self.asked.append((prompt, engine, model, effort, os.listdir(folder)))
        answer = self.answers.pop(0)
        if callable(answer):
            answer = await answer()
        if isinstance(answer, Exception):
            raise answer
        return answer

    def running_sessions(self, brain):
        return self.live


class Clock:
    def __init__(self, now=1_800_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


def make_hub(github=None, state=None, app=None, clock=None, connected=True):
    """The whole cluster on fakes. hub.app, hub.github and hub.clock lead back to them."""
    from github_hub import GitHubHub
    github, state = github or FakeGitHub(), state or fresh("state")
    app, clock = app or FakeApp(state), clock or Clock()
    if connected and not app.settings:
        app.settings = {"source": "app", "token": github.token, "login": "ancoffee", "user_id": 77}
    hub = GitHubHub(app, state, pick, {"client_id": "Iv1.x"}, github.transport(), clock)
    hub.github, hub.clock, hub.state = github, clock, state
    return hub
