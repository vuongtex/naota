"""Running git: plain, inspecting (nothing of the repository runs) and with the GitHub token.

A repository is untrusted: whoever can write its config can make git start programs or talk to
another address. For the last two modes the config files are read first, and git is told which folder they
belong to. What starts a program is overridden, whatever else is not known to be harmless is refused beside
the token (github_git_config.py), and the token is tied to one address.
"""
import base64
import os
import re
import tempfile
from urllib.parse import quote, urlsplit

from github_common import ERROR_CHARS, HubError, plain_env, remove_tree, run_process
from github_git_config import config_bytes, git_dirs, harmless, split_config, split_key

PLAIN_S = 300         # imposed: writing a tree out may take 5 minutes
NETWORK_S = 1800      # 2 GB, the most GitHub takes in one push, over a 10 Mbit/s line is 27 minutes

OLDEST_GIT = (2, 31)  # the first to take config from the environment

_FIXED = (("core.askPass", ""), ("credential.helper", ""), ("core.fsmonitor", "false"), ("push.gpgSign", "false"),
          ("commit.gpgSign", "false"), ("tag.gpgSign", "false"), ("merge.verifySignatures", "false"),
          ("log.showSignature", "false"), ("gpg.program", "false"), ("gpg.openpgp.program", "false"),
          ("gpg.x509.program", "false"), ("gpg.ssh.program", "false"), ("gpg.ssh.defaultKeyCommand", ""),
          ("gc.auto", "0"), ("maintenance.auto", "false"),
          ("submodule.recurse", "false"), ("fetch.recurseSubmodules", "false"), ("push.recurseSubmodules", "no"),
          ("http.followRedirects", "false"), ("http.lowSpeedLimit", "1"), ("http.lowSpeedTime", "300"))
# Flags beat every setting, also those kept per submodule, per branch or in .gitmodules. Looking into a submodule would
# read its config, which nobody has checked.
_LOOK = ("--no-ext-diff", "--no-textconv", "--submodule=short", "--ignore-submodules=dirty")
_FLAGS = {"diff": _LOOK, "log": (*_LOOK, "--no-show-signature"), "show": (*_LOOK, "--no-show-signature"),
          "fetch": ("--no-recurse-submodules",), "push": ("--no-recurse-submodules",), "checkout": ("--quiet",),
          "merge": ("--no-verify-signatures", "--no-gpg-sign", "--no-stat")}
_BUILT_IN = {*_FLAGS, "ls-remote", "worktree", "reset"}      # git never looks for an alias of these


class Result:
    """What git answered."""

    def __init__(self, code, out, err):
        self.code, self.out, self.err = code, out, err


def _scheme(url):
    helper = re.match(r"([A-Za-z0-9+.-]+)::", url)
    if helper:
        return helper.group(1).lower()
    found = re.match(r"([A-Za-z][A-Za-z0-9+.-]*)://", url)
    if found:
        return found.group(1).lower()
    if re.match(r"[A-Za-z]:[\\/]", url) or url.startswith(("/", ".")):
        return "file"
    return "ssh" if ":" in url else "file"


def _command_at(args):
    """Where the command stands behind leading "-c name=value" pairs."""
    at = 0
    while args[at:at + 1] == ["-c"]:
        at += 2
    return at


class GitRunner:
    """entry_of(shared git folder) gives the ledger row of a clone Naota made, or None."""

    def __init__(self, state_dir, token, pick, clean_env, entry_of=lambda _dir: None, has_git=lambda: True,
                 environ=None):
        self._state, self._token, self._pick = state_dir, token, pick
        self._clean, self._entry_of, self._has_git, self._environ = clean_env, entry_of, has_git, environ
        self._recent = []
        self._version = ()
        self.moved = lambda entry: ""        # asks GitHub for the address after a rename; set by RepoDesk

    # KH8
    def mask(self, text):
        text = str(text or "")
        try:
            tokens = [*self._recent, self._token()]
        except Exception:
            tokens = list(self._recent)
        for token in filter(None, tokens):
            for form in (token, self._basic(token), quote(token, safe="")):
                text = text.replace(form, "***")
        return text

    @staticmethod
    def _basic(token):
        return base64.b64encode(("x-access-token:" + token).encode()).decode()

    def _env(self, config, extra=None):
        env = plain_env(self._clean, self._environ)
        env["LC_ALL"] = "C.UTF-8"           # git's own words are matched in English
        env.update(extra or {})
        rows = [("core.quotePath", "false"), ("core.longpaths", "true"), *config]
        env["GIT_CONFIG_COUNT"] = str(len(rows))
        for index, (key, value) in enumerate(rows):
            env[f"GIT_CONFIG_KEY_{index}"], env[f"GIT_CONFIG_VALUE_{index}"] = key, value
        return env

    def _go(self, folder, args, env, data, timeout, check, mask=False):
        if not self._has_git():
            raise HubError(self._pick("Máy này chưa có git. Vào trang Kết nối dữ liệu, thẻ GitHub, để cài.",
                                      "Git is not installed here. Install it from the GitHub card on Data connections."),
                           "no_git")
        # a folder that lost its .git must not be taken for part of whatever repository lies around ours
        env.setdefault("GIT_CEILING_DIRECTORIES", os.path.dirname(os.path.realpath(folder)))
        try:
            code, out, err, late = run_process(["git", *args], folder, env, timeout, data=data)
        except (OSError, ValueError) as exc:
            code, out, err, late = 127, "", str(exc), False
        if late:
            err += "\n" + self._pick("Git chạy quá lâu nên đã bị dừng.", "Git took too long and was stopped.")
        # plain output is left as it is: a token of ours inside a changed file must still be found there
        result = Result(code or (1 if late else 0), self.mask(out) if mask else out, self.mask(err))
        return self._checked(args, result, check)

    @staticmethod
    def _checked(args, result, check):
        if check and result.code:
            raise HubError(result.err.strip()[-ERROR_CHARS:] or f"git {args[0]}: {result.code}", "git")
        return result

    # KH4
    def plain(self, folder, args, data=None, env=None, timeout=PLAIN_S, check=True):
        return self._go(folder, args, self._env([], env), data, timeout, check)

    def inspect(self, folder, args, data=None, env=None, timeout=PLAIN_S, check=True):
        """Read a repository without letting anything it configured run. No token."""
        try:
            pins = self._pins(folder)
            rows = self._own_config(folder)
        except OSError as exc:                   # what we cannot read we cannot silence, so git is not started
            return self._checked(args, Result(128, "", self.mask(exc)), check)
        quiet = [*_FIXED, ("core.hooksPath", self._no_hooks()), *self._neutral(folder, rows)]
        return self._go(folder, self._no_programs(args), self._env(quiet, {**(env or {}), **pins}), data, timeout, check)

    @staticmethod
    def _pins(folder):
        """git works on the folders whose config was read, not on what it would find by itself."""
        own, shared = git_dirs(folder)
        return {"GIT_DIR": own, "GIT_COMMON_DIR": shared, "GIT_WORK_TREE": os.path.realpath(folder)}

    # KH5
    def with_token(self, folder, args, data=None, env=None, timeout=NETWORK_S, check=True):
        ready = self.token_env(folder, env)
        self._need_command(folder, args[_command_at(args)])
        done = self._go(folder, self._no_programs(args), ready, data, timeout, False, mask=True)
        if done.code and re.search(r"returned error: 30[1278]|redirect", done.err) \
                and self.moved(self._entry_of(git_dirs(folder)[1])):
            return self.with_token(folder, args, data, env, timeout, check)    # GitHub gave the new address itself
        return self._checked(args, done, check)

    def token_env(self, folder, env=None):
        """The very environment a git command with the token gets in this folder. Asks nothing of the network
        and raises HubError where the token must not be used. with_token has no other way to it."""
        token = self._need_token()
        try:
            _own, shared = git_dirs(folder)
        except OSError:
            shared = ""
        entry = self._entry_of(shared) if shared else None
        if not entry or not entry.get("clone_url"):
            raise HubError(self._pick("Thư mục này không phải kho do Naota tải về nên không dùng tài khoản GitHub ở đây.",
                                      "Naota did not download this folder, so the GitHub account is not used here."),
                           "not_ours")
        try:
            pins = self._pins(folder)
            rows = self._own_config(folder)
        except (OSError, HubError) as exc:
            raise HubError(self._pick("Không đọc được cấu hình git của kho nên không dùng tài khoản GitHub: ",
                                      "The repository's git config cannot be read, so the account is not used: ")
                           + self.mask(exc), "guard") from exc
        self._refuse_unknown(rows, entry["clone_url"])
        return self._guarded(folder, entry["clone_url"], token, rows, {**(env or {}), **pins})

    def _need_command(self, folder, name):
        """git looks for a command it lacks among the aliases, and those are the repository's to write."""
        if name in _BUILT_IN:
            return
        if name == "lfs" and name not in self._go(tempfile.gettempdir(), ["--list-cmds=main,others"], self._env([]), None,
                                                  PLAIN_S, False).out.split():
            raise HubError(self._pick(
                "Kho này có file lớn nằm ở Git LFS mà máy này chưa cài Git LFS. Cài Git LFS từ git-lfs.com, Naota sẽ tự đẩy tiếp.",
                "This repository keeps big files in Git LFS, which is not installed here. Install Git LFS from "
                "git-lfs.com and Naota pushes again."), "no_lfs")
        for key, _value in self._own_config(folder):
            if key.lower() in (f"alias.{name}", f"alias.{name}.command"):
                self._refuse(key)

    def clone(self, url, target):
        """First download. The parent folder may sit in some other repository, whose config must not count."""
        parent = os.path.dirname(target)
        os.makedirs(parent, exist_ok=True)
        ready = self._guarded(parent, url, self._need_token(), [], None)
        return self._go(parent, ["clone", "--filter=blob:none", "--no-recurse-submodules", "--", url, target], ready,
                        None, NETWORK_S, True, mask=True)

    def _need_token(self):
        token = self._token()
        if not token:
            raise HubError(self._pick("Chưa đăng nhập GitHub hoặc phiên đã hết hạn. Vào trang Kết nối dữ liệu để nối lại.",
                                      "GitHub is not signed in or the session expired. Reconnect on Data connections."),
                           "auth")
        if token not in self._recent:
            self._recent = [*self._recent, token]          # still masked after a renewal
        return token

    def _guarded(self, folder, url, token, rows, env):
        if not self._version:
            found = re.search(r"(\d+)\.(\d+)", self._go(folder, ["version"], self._env([]), None, PLAIN_S, False).out)
            self._version = (int(found.group(1)), int(found.group(2))) if found else ()
        if self._version and self._version < OLDEST_GIT:
            raise HubError(self._pick("Git trên máy quá cũ, cần bản 2.31 trở lên.", "Git is too old, 2.31 or newer is needed."),
                           "guard")
        config = [*_FIXED, ("core.hooksPath", self._no_hooks()), *self._neutral(folder, rows)]
        safe = dict(env or {}, GIT_ASKPASS="", SSH_ASKPASS="",
                    GIT_CEILING_DIRECTORIES=os.path.dirname(os.path.realpath(folder)),
                    GIT_ALLOW_PROTOCOL=":".join(self._protocols(folder, url)))
        if urlsplit(url).scheme in ("http", "https"):
            config.append((f"http.{url}.extraheader", "Authorization: Basic " + self._basic(token)))
            config.append((f"http.{url}.followredirects", "false"))
        return self._env(config, safe)

    @staticmethod
    def _no_programs(args):
        at = _command_at(args)
        return [*args[:at + 1], *_FLAGS.get(args[at], ()), *args[at + 1:]]

    def _no_hooks(self):
        """An empty folder of ours stands in for every hooks folder; anything dropped into it goes first."""
        folder = os.path.join(self._state, "git-no-hooks")
        try:
            if os.path.islink(folder) or os.path.isfile(folder):
                os.unlink(folder)
            os.makedirs(folder, exist_ok=True)
            for name in os.listdir(folder):
                path = os.path.join(folder, name)
                if os.path.isdir(path) and not os.path.islink(path):
                    remove_tree(path, folder)
                else:
                    os.unlink(path)
            if os.listdir(folder):
                raise OSError("not empty")
        except OSError as exc:
            raise HubError(self._pick("Không dọn được thư mục chặn móc git nên không dùng tài khoản GitHub: ",
                                      "The git hook guard folder cannot be cleaned, so the account is not used: ")
                           + folder, "guard") from exc
        return folder.replace("\\", "/")                  # git reads "/" on every system

    def _own_config(self, folder):
        """Config of the clone and of this worktree, read straight from the files: includes show as keys."""
        own, shared = git_dirs(folder)
        rows = []
        for path in dict.fromkeys((os.path.join(shared, "config"), os.path.join(shared, "config.worktree"),
                                   os.path.join(own, "config.worktree"))):
            if os.path.exists(path) or path.endswith("config"):
                found = self._go(tempfile.gettempdir(), ["config", "--file", "-", "--no-includes", "--list", "-z"],
                                 self._env([]), config_bytes(path), PLAIN_S, False)
                if found.code:
                    raise OSError(found.err.strip() or path)
                rows += split_config(found.out)
        return rows

    def _machine_config(self, folder):
        """Only what the owner set for the whole machine."""
        found = self._go(folder, ["config", "--list", "--show-scope", "-z"], self._env([]), None, PLAIN_S, False).out
        parts, rows = found.split("\0"), []
        for scope, item in zip(parts[::2], parts[1::2]):
            if scope in ("system", "global"):
                key, _nl, value = item.partition("\n")
                rows.append((key, value))
        return rows

    def _neutral(self, folder, rows):
        """Overrides for programs the repository named itself. A driver the machine installed keeps running."""
        names = {}
        for key, _value in rows:
            section, sub, name = split_key(key)
            if section in ("filter", "hook", "merge", "branch") and sub is not None:
                names.setdefault((section, sub), set()).add(name)
        if not names:
            return []
        machine = {}
        for key, value in self._machine_config(folder):
            section, sub, name = split_key(key)
            machine[(section, sub, name)] = value
        out = []
        for (section, sub), keys in names.items():
            if section == "hook":
                out.append((f"hook.{sub}.enabled", "false"))
            elif section == "filter":
                out += [(f"filter.{sub}.{n}", machine.get((section, sub, n), "false" if n == "required" else ""))
                        for n in ("clean", "smudge", "process", "required") if n in keys]
            elif section == "branch":            # options of every merge into it, --verify-signatures among them
                out += [(f"branch.{sub}.mergeoptions", "")] if "mergeoptions" in keys else []
            else:                                # "false" as a merge program reports a conflict and changes nothing
                out.append((f"merge.{sub}.driver", machine.get((section, sub, "driver"), "false")))
        return out

    def _protocols(self, folder, url):
        """The scheme of the address, plus what the machine itself rewrites that address to (ssh, mostly)."""
        allowed = [_scheme(url)]
        for key, value in self._machine_config(folder):
            section, sub, name = split_key(key)
            if section == "url" and name in ("insteadof", "pushinsteadof") and value and url.startswith(value):
                allowed.append(_scheme(sub))
        return [p for p in dict.fromkeys(allowed) if p in ("https", "http", "ssh", "git", "file")]

    def _refuse_unknown(self, rows, url):
        bad = next((k for k, v in rows if not harmless(k, v)), "")
        if not bad and [v for k, v in rows if k == "remote.origin.url"] != [url]:
            bad = "remote.origin.url"
        if bad:
            self._refuse(bad)

    def _refuse(self, key):
        raise HubError(self._pick(
            "Cấu hình git \"{k}\" trong kho có thể đổi đường nối hay chạy chương trình khác nên Naota không dùng tài khoản "
            "GitHub ở đây. Gỡ bằng lệnh: git config --unset-all {k} , hoặc gỡ kho khỏi bộ não rồi thêm lại.",
            "The git setting \"{k}\" in this repository may redirect the connection or start another program, so Naota will "
            "not use the GitHub account here. Remove it with: git config --unset-all {k} , or remove the repository from "
            "the brain and add it again.").replace("{k}", self.mask(key)), "guard")
