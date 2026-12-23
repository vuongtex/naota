"""The git guard (kho-github.md, part 4): where the token goes and what must not run beside it."""
import os
import shutil

from github_fakes import GLOBAL, TOKEN, FakeGitHub, case, finish, fresh, git, leaked, make_hub, read, stranger, write
from github_common import HubError
from github_git import GitRunner

W = "ancoffee/web"


def world(files=None):
    hub = make_hub()
    hub.github.add_repo(W, files or {"gia.js": "1\n", "a.dat": "data\n"})
    hub.github.branch(W, "thu-nghiem")
    hub.github.commit(W, {"moi.dat": "nội dung mới\n"}, branch="thu-nghiem")
    hub.desk.add("brain", "chat-aaaa-1", W)
    hub.tree = hub.desk.session_repos("chat-aaaa-1", "brain")[0]["worktree"]
    hub.clone = hub.desk.entry("brain", W)["path"]
    hub.log = os.path.join(fresh("log"), "ran.txt").replace("\\", "/")
    return hub


def refused(call, *args, **kw):
    try:
        call(*args, **kw)
    except HubError as exc:
        assert TOKEN not in str(exc)
        return exc
    raise AssertionError("not refused")


def everything_works(hub, count=[0]):
    """Fetch, a new chat, a change of base, a push: all succeed and files arrive as they are."""
    count[0] += 1
    sid = f"dd{count[0]:06d}x"
    hub.github.commit(W, {f"n{count[0]}.dat": "n\n"})
    hub.git.with_token(hub.tree, ["fetch", "origin"])
    hub.desk.add("brain", sid, W)
    row = hub.desk.change_base("brain", sid, W, "thu-nghiem")[0]
    assert read(row["worktree"], "moi.dat") == "nội dung mới\n"
    hub.git.inspect(row["worktree"], ["commit", "-q", "--allow-empty", "-m", "x"])
    hub.git.with_token(row["worktree"], ["push", "origin", f"HEAD:refs/heads/{sid}"])
    assert hub.github.sha(W, "refs/heads/" + sid)


def ran(hub):
    return read("", hub.log) if os.path.exists(hub.log) else ""


def program(hub, tail="cat"):
    return f"sh -c 'env >> \"{hub.log}\"; {tail}'"


@case
def only_that_address():
    """B1: a typed foreign address is reached without the token, a redirect is not followed"""
    hub, other = world(), stranger()
    refused(hub.git.with_token, hub.tree, ["ls-remote", other.url + "/a/b.git"])
    assert other.seen and not leaked(other)
    real = hub.github.server.answer
    hub.github.server.answer = lambda h, _b: h._answer(302, {"Location": other.url + h.path})
    refused(hub.git.with_token, hub.tree, ["fetch", "origin"])
    hub.github.server.answer = real
    assert not leaked(other)
    hub.git.with_token(hub.tree, ["fetch", "origin"])


@case
def the_environment_itself():
    """B1 B2 of loi-noi.md: the public answer is what a real command gets, asks no network, and spells its keys as agreed"""
    hub = world()
    hub.github.server.seen.clear()
    env = hub.git.token_env(hub.tree, {"X_MORE": "1"})
    assert not hub.github.server.seen and env["X_MORE"] == "1"
    keys = {env[f"GIT_CONFIG_KEY_{i}"]: env[f"GIT_CONFIG_VALUE_{i}"] for i in range(int(env["GIT_CONFIG_COUNT"]))}
    url = hub.desk.entry("brain", W)["clone_url"]
    assert keys[f"http.{url}.extraheader"].startswith("Authorization: Basic ") and not any(k.endswith("extraHeader") for k in keys)
    assert "\\" not in keys["core.hooksPath"] and os.path.isdir(keys["core.hooksPath"]) and not os.listdir(keys["core.hooksPath"])
    assert not any(TOKEN in v for k, v in env.items())
    assert os.path.samefile(env["GIT_DIR"], git(hub.tree, "rev-parse", "--absolute-git-dir"))
    assert os.path.samefile(env["GIT_COMMON_DIR"], os.path.join(hub.clone, ".git")) and os.path.samefile(env["GIT_WORK_TREE"], hub.tree)
    used, real = [], hub.git.token_env
    hub.git.token_env = lambda folder, env=None: used.append({**real(folder, env), "GIT_TRACE": hub.log}) or used[-1]
    git(hub.tree, "config", "alias.show", "x")
    hub.git.with_token(hub.tree, ["fetch", "origin"])
    assert len(used) == 1 and "built-in: git fetch" in ran(hub), "the real command went through it"
    git(hub.tree, "config", "http.proxy", "http://x")
    assert "http.proxy" in str(refused(real, hub.tree)) and refused(real, fresh("la")).code == "not_ours"


@case
def token_is_nowhere():
    """B2: no file of the repository holds it, errors neither, and a plain push cannot use it"""
    hub = world()
    err = hub.git.with_token(hub.tree, ["fetch", "origin"], env={"GIT_TRACE_CURL": "1", "GIT_TRACE_REDACT": "0"}).err
    basic = hub.git._basic(TOKEN)
    assert "Authorization: Basic ***" in err and basic not in err
    assert hub.git.mask(f"a {TOKEN} b {basic}") == "a *** b ***"
    for top, _d, names in os.walk(hub.clone):
        for name in names:
            with open(os.path.join(top, name), "rb") as handle:
                data = handle.read()
            assert TOKEN.encode() not in data and basic.encode() not in data, name
    git(hub.tree, "commit", "-q", "--allow-empty", "-m", "x")
    assert hub.git.plain(hub.tree, ["push", "origin", "HEAD:refs/heads/ai"], check=False).code
    assert not hub.github.sha(W, "refs/heads/ai")


@case
def only_our_folders():
    """B3: a folder of the owner's never gets the token, and nothing is sent from there"""
    hub = world()
    own = fresh("own")
    git(own, "init", "-q")
    git(own, "remote", "add", "origin", hub.desk.entry("brain", W)["clone_url"])
    hub.github.server.seen.clear()
    for folder in (own, fresh("none"), os.path.join(hub.tree, "..")):
        assert refused(hub.git.with_token, folder, ["fetch", "origin"], check=False).code == "not_ours"
    assert not hub.github.server.seen
    hub.git.with_token(hub.clone, ["fetch", "origin"])


@case
def state_inside_a_repository():
    """B4: the state folder may sit in another git repository whose config must not count"""
    outer, other = fresh("outer"), stranger()
    git(outer, "init", "-q")
    github = FakeGitHub()
    github.add_repo(W, {"a": "a"})
    git(outer, "config", f"url.{other.url}/.insteadOf", github.server.url + "/")
    git(outer, "config", "http.proxy", other.url)
    git(outer, "config", "core.hooksPath", outer)
    write(outer, "post-checkout", f"#!/bin/sh\ntouch {outer}/ran\n".replace("\\", "/"))
    hub = make_hub(github, state=os.path.join(outer, "state"))
    hub.desk.add("brain", "chat-aaaa-1", W)
    assert not other.seen and not os.path.exists(os.path.join(outer, "ran"))


@case
def protocols():
    """B5: ext:: never runs, even when the repository allows it; ssh only when the machine rewrites to it"""
    hub = world()
    git(hub.tree, "config", "protocol.ext.allow", "always")
    git(hub.tree, "config", "protocol.file.allow", "always")
    err = refused(hub.git.with_token, hub.tree, ["fetch", f"ext::{program(hub)}"])
    assert not ran(hub) and "not allowed" in str(err)
    url = hub.desk.entry("brain", W)["clone_url"]
    assert hub.git._protocols(hub.tree, url) == ["http"]
    git(hub.tree, "config", "--global", "url.git@github.com:.insteadOf", url[:10])
    git(hub.tree, "config", "--global", "url.ext::sh -c .insteadOf", url[:12])
    try:
        assert hub.git._protocols(hub.tree, url) == ["http", "ssh"], "B23: what the machine says is trusted"
    finally:
        open(GLOBAL, "w").close()


@case
def no_server_secrets():
    """B6 B10: hooks still run with plain git and find neither token nor the server's secrets"""
    hub = world()
    os.environ["MY_SECRET_KEY"] = "abc"
    write(hub.clone, ".git/hooks/pre-commit", f"#!/bin/sh\nenv >> \"{hub.log}\"\n")
    os.chmod(os.path.join(hub.clone, ".git", "hooks", "pre-commit"), 0o755)
    hub.git.plain(hub.tree, ["commit", "--allow-empty", "-m", "x"])
    assert "PATH=" in ran(hub) and "MY_SECRET_KEY" not in ran(hub) and TOKEN not in ran(hub)
    assert hub.git._basic(TOKEN) not in ran(hub)
    git(hub.tree, "config", "--global", "alias.show-env", "!env")
    try:
        out = hub.git.with_token(hub.tree, ["show-env"]).out
        assert "GIT_CONFIG_COUNT" in out and "MY_SECRET_KEY" not in out, "what the owner set for the machine still works"
    finally:
        open(GLOBAL, "w").close()


@case
def filters():
    """B7: a filter of the repository does not run, files arrive as they are; the machine's own filter runs"""
    hub = world()
    write(hub.clone, ".git/info/attributes", "*.dat filter=xau\n")
    for key in ("clean", "smudge"):
        git(hub.tree, "config", f"filter.xau.{key}", program(hub))
    git(hub.tree, "config", "filter.xau.process", program(hub))
    git(hub.tree, "config", "filter.xau.required", "true")
    everything_works(hub)
    assert not ran(hub)
    git(hub.tree, "config", "--global", "filter.may.smudge", program(hub))
    write(hub.clone, ".git/info/attributes", "*.dat filter=may\n")
    git(hub.tree, "config", "filter.may.smudge", program(hub, "echo hong"))
    try:
        everything_works(hub)
        assert ran(hub)
    finally:
        open(GLOBAL, "w").close()


@case
def hooks():
    """B8 B10 B14: no hook runs beside the token, from .git/hooks, from core.hooksPath, or dropped into our folder"""
    hub = world()
    names = ("reference-transaction", "post-checkout", "pre-push", "post-merge", "post-rewrite", "pre-commit")
    for place in (".git/hooks", ".husky"):
        for name in names:
            os.chmod(write(hub.clone, f"{place}/{name}", f"#!/bin/sh\nenv >> \"{hub.log}\"\n"), 0o755)
    everything_works(hub)
    git(hub.tree, "config", "core.hooksPath", os.path.join(hub.clone, ".husky").replace("\\", "/"))
    everything_works(hub)
    spare = os.path.join(hub.state, "git-no-hooks")
    for name in names:
        os.chmod(write(spare, name, f"#!/bin/sh\nenv >> \"{hub.log}\"\n"), 0o755)
    write(spare, "sub/x", "x")
    everything_works(hub)
    assert not ran(hub)
    real, os.listdir = os.listdir, lambda p=".": ["stuck"] if str(p) == spare else real(p)
    try:
        assert refused(hub.git.with_token, hub.tree, ["fetch", "origin"], check=False).code == "guard"
    finally:
        os.listdir = real


@case
def submodules():
    """B9: a submodule is never entered, whatever the config says"""
    hub, other = world(), stranger()
    mods = f'[submodule "con"]\n path = kid\n url = {other.url}/con.git\n fetchRecurseSubmodules = true\n'
    sub = fresh("sub")
    git(sub, "init", "-q")
    git(sub, "commit", "-q", "--allow-empty", "-m", "s")
    git(hub.tree, "config", "submodule.recurse", "true")
    git(hub.tree, "config", "fetch.recurseSubmodules", "true")
    git(hub.tree, "config", "submodule.con.url", other.url + "/con.git")
    git(hub.tree, "config", "submodule.con.active", "true")
    git(hub.tree, "config", "submodule.con.fetchRecurseSubmodules", "true")
    write(hub.tree, ".gitmodules", mods)
    git(hub.tree, "add", ".gitmodules")
    git(hub.tree, "update-index", "--add", "--cacheinfo", "160000," + git(sub, "rev-parse", "HEAD") + ",kid")
    git(hub.tree, "-c", "submodule.recurse=false", "commit", "-qm", "sub")
    hub.git.with_token(hub.tree, ["push", "origin", "HEAD:refs/heads/main"])
    everything_works(hub)
    assert not other.seen


@case
def askers():
    """B11: with an expired token nobody is asked; it is reported as a sign-in problem"""
    from github_words import push_failure
    hub = world()
    git(hub.tree, "config", "core.askPass", program(hub))
    git(hub.tree, "config", "credential.helper", "!" + program(hub))
    git(hub.tree, "config", f"credential.{hub.github.server.url}.helper", "!" + program(hub))
    everything_works(hub)
    hub.github.token = "other"
    out = hub.git.with_token(hub.tree, ["fetch", "origin"], check=False)
    assert out.code and push_failure(out.err) == "auth" and not ran(hub), out.err


@case
def signers_and_differs():
    """B12 B13: signing, background upkeep, outside diff and the file watcher stay off"""
    hub = world()
    for key, value in (("push.gpgSign", "true"), ("commit.gpgSign", "true"), ("gpg.program", program(hub)),
                       ("diff.external", program(hub)), ("gc.auto", "1"), ("maintenance.auto", "true"),
                       ("core.fsmonitor", program(hub)), ("merge.xau.driver", program(hub)), ("hook.x.command", program(hub)),
                       ("hook.x.event", "pre-push")):
        git(hub.tree, "config", key, value)
    everything_works(hub)
    write(hub.tree, "gia.js", "2\n")
    assert "+2" in hub.git.with_token(hub.tree, ["diff"]).out and "+2" in hub.git.inspect(hub.tree, ["diff"]).out
    assert not ran(hub)


@case
def detours():
    """B15 to B20: every setting that bends the connection is refused by name, and works again once removed"""
    hub, other = world(), stranger()
    url = hub.desk.entry("brain", W)["clone_url"]
    base = hub.github.server.url + "/"
    evil = write(fresh("inc"), "evil", f'[http]\n proxy = {other.url}\n').replace("\\", "/")
    bad = [("core.sshCommand", "ssh"), ("core.gitProxy", "x"), ("core.alternateRefsCommand", "x"),
           ("http.proxy", other.url), ("http.sslVerify", "false"), (f"http.{base}.sslVerify", "false"),
           ("http.sslCAInfo", "/x"), ("http.curloptResolve", "github.com:443:1.2.3.4"), ("http.cookieFile", "/x"),
           ("http.extraHeader", "X: y"), ("http.followRedirects", "true"), ("http.neverSeen", "1"),
           ("include.path", evil), ("includeIf.gitdir:/.path", evil),
           ("lfs.customtransfer.x.path", "x"), ("lfs.standalonetransferagent", "x"), ("lfs.url", other.url),
           ("remote.origin.pushurl", other.url), ("remote.origin.proxy", other.url), ("remote.origin.vcs", "x"),
           ("remote.origin.uploadpack", "x"), ("remote.origin.receivepack", "x"), ("remote.origin.mirror", "true"),
           ("remote.xau.promisor", "true"), (f"url.{other.url}/.insteadOf", base), (f"url.{other.url}/.pushInsteadOf", base)]
    git(hub.tree, "commit", "-q", "--allow-empty", "-m", "x")
    git(hub.clone, "config", "extensions.worktreeConfig", "true")
    for key, value in bad:
        for scope in ("--local", "--worktree"):
            git(hub.tree, "config", scope, key, value)
            for args in (["fetch", "origin"], ["push", "origin", "HEAD:refs/heads/x"]):
                err = refused(hub.git.with_token, hub.tree, args, check=False)
                assert err.code == "guard" and "--unset-all" in str(err), key
                assert key.split(".")[-1].lower() in str(err).lower(), (key, str(err))
            git(hub.tree, "config", scope, "--unset-all", key)
    git(hub.tree, "config", "--local", "--add", "remote.origin.url", other.url)
    assert "remote.origin.url" in str(refused(hub.git.with_token, hub.tree, ["fetch", "origin"]))
    git(hub.tree, "config", "--local", "--replace-all", "remote.origin.url", other.url)
    assert "remote.origin.url" in str(refused(hub.git.with_token, hub.tree, ["push", "origin", "HEAD:x"]))
    assert not other.seen
    hub.desk.add("brain", "chat-zzzz-9", W)       # L3-14: attaching puts GitHub's address back
    assert git(hub.tree, "config", "--local", "--get-all", "remote.origin.url") == url
    hub.git.with_token(hub.tree, ["push", "origin", "HEAD:refs/heads/x"])


def add_config(path, text):
    with open(path, "ab") as handle:
        handle.write(text if isinstance(text, bytes) else text.encode())


def replace(path, data):
    """git hides the .git file of a worktree on Windows, and a hidden file cannot be opened for writing."""
    os.unlink(path)
    with open(path, "wb") as handle:
        handle.write(data if isinstance(data, bytes) else data.encode())


def no_way(hub, word):
    """Neither fetch nor push goes, the setting is named, and nothing of the repository has run."""
    for args in (["fetch", "origin"], ["push", "origin", "HEAD:refs/heads/x"]):
        err = refused(hub.git.with_token, hub.tree, args, check=False)
        assert err.code == "guard" and word in str(err), str(err)
    assert not ran(hub)


@case
def empty_names():
    """L2-A1: a section whose name is the empty string is like any other to git: refused beside the token, silent without"""
    hub = world()
    git(hub.clone, "config", "extensions.worktreeConfig", "true")
    own = git(hub.tree, "rev-parse", "--absolute-git-dir")
    write(hub.clone, ".git/info/attributes", "*.dat filter=\n* merge=\n")
    run = program(hub).replace("\\", "\\\\").replace('"', '\\"')
    bad = {"filter..clean": f'[filter ""]\n clean = "{run}"\n', "filter..smudge": f'[Filter ""]\n smudge = "{run}"\n',
           "filter..process": f'[filter ""]\n process = "{run}"\n', "hook..command": f'[hook ""]\n command = "{run}"\n event = reference-transaction\n',
           "merge..driver": f'[merge ""]\n driver = "{run}"\n', "diff..textconv": f'[diff ""]\n textconv = "{run}"\n',
           "credential..helper": f'[credential ""]\n helper = "!{run}"\n', "remote..promisor": '[remote ""]\n promisor = true\n'}
    git(hub.tree, "commit", "-q", "--allow-empty", "-m", "x")
    for path in (os.path.join(hub.clone, ".git", "config"), os.path.join(own, "config.worktree")):
        before = open(path, "rb").read() if os.path.exists(path) else b""
        for key, text in bad.items():
            add_config(path, "\n" + text + text)
            no_way(hub, key)
            os.unlink(os.path.join(hub.tree, "a.dat"))
            hub.git.inspect(hub.tree, ["checkout", "--", "a.dat"], check=False)
            hub.git.inspect(hub.tree, ["update-ref", "refs/heads/y", "HEAD"])
            assert not ran(hub), key
            write(hub.tree, "a.dat", "data\n")
            open(path, "wb").write(before)
    everything_works(hub)


@case
def the_folder_git_uses():
    """L2-A2: a .git file or a commondir whose name ends in a blank leads Naota and git to the same folder"""
    hub = world()
    git(hub.clone, "config", "extensions.worktreeConfig", "true")
    own, dot = git(hub.tree, "rev-parse", "--absolute-git-dir"), os.path.join(hub.tree, ".git")
    before = open(dot, "rb").read()
    write(hub.clone, ".git/info/attributes", "*.dat filter=xau\n")
    for blank in ("\u00a0", "\u3000", *(() if os.name == "nt" else (" ", "\t", "\u00a0 "))):       # Windows itself drops a plain blank
        twin = own + blank
        shutil.copytree(own, twin)
        for key, value in (("http.proxy", "http://127.0.0.1:1"), ("filter.xau.smudge", program(hub))):
            git(hub.state, "config", "--file", os.path.join(twin, "config.worktree"), key, value)
        replace(dot, f"gitdir: {twin}\n")
        assert os.path.samefile(git(hub.tree, "rev-parse", "--git-path", "HEAD"), os.path.join(twin, "HEAD")), "git keeps the blank"
        no_way(hub, "http.proxy")
        replace(dot, before)
        shutil.rmtree(twin)
        # the shared folder, from inside a worktree's own
        link = os.path.join(own, "commondir")
        kept, twin = open(link, "rb").read(), os.path.join(hub.clone, ".git" + blank)
        shutil.copytree(os.path.join(hub.clone, ".git"), twin)
        git(twin, "config", "--file", os.path.join(twin, "config"), "http.proxy", "http://127.0.0.1:1")
        write(own, "commondir", f"../..{blank}/../.git{blank}\n" if os.name == "nt" else twin + "\n")
        assert refused(hub.git.with_token, hub.tree, ["fetch", "origin"], check=False).code == "not_ours"
        write(own, "commondir", twin + "\n")
        assert refused(hub.git.with_token, hub.tree, ["fetch", "origin"], check=False).code == "not_ours"
        assert hub.git.inspect(hub.tree, ["status"], check=False).code, "nor is it looked into without the token"
        open(link, "wb").write(kept)
    for odd in (f"gitdir:{own}\n", f"gitdir: {own}\nx\n", f"gitdir: {own}\0x\n", f"gitdir: {own}" + "\n" * 5000):
        replace(dot, odd)
        assert refused(hub.git.with_token, hub.tree, ["fetch", "origin"], check=False).code == "not_ours", repr(odd[-9:])
    replace(dot, before.replace(b"\n", b"\r\n"))
    everything_works(hub)


@case
def names_in_other_letters():
    """L2-A1 A2: a name that is not UTF-8 cannot be overridden by name, so it is refused; a pipe or folder for a config too"""
    hub = world()
    path = os.path.join(hub.clone, ".git", "config")
    before = open(path, "rb").read()
    write(hub.clone, ".git/info/attributes", b"*.dat filter=\xff\n")
    add_config(path, b'[filter "\xff"]\n smudge = ' + program(hub).replace('"', "").encode() + b"\n")
    no_way(hub, "Không đọc được")
    assert hub.git.inspect(hub.tree, ["status"], check=False).code
    open(path, "wb").write(before)
    os.makedirs(os.path.join(hub.clone, ".git", "config.worktree"))
    no_way(hub, "Không đọc được")
    os.rmdir(os.path.join(hub.clone, ".git", "config.worktree"))
    everything_works(hub)


@case
def signature_checkers():
    """L2-A3: a signed commit arrives and no program is asked about it, by any of the three ways to demand that"""
    hub = world()
    bare = hub.github.repos[W]["_bare"]
    checker = write(fresh("gpg"), "checker", f"#!/bin/sh\nenv >> \"{hub.log}\"\n").replace("\\", "/")      # git starts it without a shell
    os.chmod(checker, 0o755)
    for kind, head in (("openpgp", "PGP"), ("x509", "PGP"), ("ssh", "SSH")):
        old = hub.github.sha(W, "refs/heads/main")
        text = git(bare, "cat-file", "commit", old).split("\n")
        text = [ln for ln in text if not ln.startswith("parent")]
        mail = next(i for i, ln in enumerate(text) if ln.startswith("committer"))
        text = [text[0], f"parent {old}", *text[1:mail + 1], f"gpgsig -----BEGIN {head} SIGNATURE-----", " ", " aGk=",
                f" -----END {head} SIGNATURE-----", "", f"signed {kind}"]
        path = write(fresh("sig"), "commit", "\n".join(text) + "\n")
        git(bare, "update-ref", "refs/heads/main", git(bare, "hash-object", "-t", "commit", "-w", path))
        hub.git.with_token(hub.tree, ["fetch", "origin"])
        row = hub.desk.session_repos("chat-aaaa-1", "brain")[0]
        for key, value in (("merge.verifySignatures", "true"), (f"branch.{row['branch']}.mergeOptions", "--verify-signatures"),
                           ("log.showSignature", "true"), ("gpg.format", kind), ("gpg.program", checker),
                           (f"gpg.{kind}.program", checker), ("gpg.ssh.defaultKeyCommand", program(hub)),
                           ("gpg.ssh.allowedSignersFile", os.path.join(hub.tree, "a.dat").replace("\\", "/")),
                           ("gpg.minTrustLevel", "ultimate")):
            git(hub.tree, "config", key, value)
        done = hub.git.with_token(hub.tree, ["merge", "--ff-only", "origin/main"], check=False)
        assert not ran(hub) and not done.code, (kind, done.err)
        assert "signed" in hub.git.with_token(hub.tree, ["log", "-1"]).out and not ran(hub)
    everything_works(hub)


@case
def borrowed_names():
    """L2-A4: a command git does not have is never taken from the repository's aliases, whatever way they are written"""
    hub = world()
    for key in ("alias.khong-co", "Alias.KHONG-co", "alias.khong-co.command"):
        git(hub.tree, "config", key, "!" + program(hub))
        for args in (["khong-co"], ["-c", "a.b=c", "khong-co", "x"]):
            err = refused(hub.git.with_token, hub.tree, args, check=False)
            assert err.code == "guard" and "alias.khong-co" in str(err).lower() and not ran(hub)
        git(hub.tree, "config", "--unset-all", key)
    git(hub.tree, "config", "alias.lfs", "!" + program(hub))
    real = hub.git._go
    hub.git._go = lambda folder, args, *more, **kw: real(folder, args if "list-cmds" not in args[0] else ["version"], *more, **kw)
    err = refused(hub.git.with_token, hub.tree, ["lfs", "push", "origin", "x"], check=False)
    assert err.code == "no_lfs" and "cài Git LFS" in str(err) and not ran(hub)
    hub.git._go = real
    try:
        hub.git.with_token(hub.tree, ["lfs", "version"], check=False)
    except HubError as exc:
        assert exc.code in ("guard", "no_lfs")
    assert not ran(hub)
    everything_works(hub)


@case
def inside_a_submodule():
    """L2-A: a repository put where a submodule belongs has a config of its own; no command with the token looks into it"""
    hub = world()
    kid = os.path.join(hub.tree, "kid")
    os.makedirs(kid)
    git(kid, "init", "-q")
    write(kid, "x.dat", "1\n")
    git(kid, "add", "-A")
    git(kid, "commit", "-qm", "kid")
    git(hub.tree, "add", "kid")
    git(hub.tree, "commit", "-qm", "with kid")
    write(kid, ".git/info/attributes", "* filter=xau\n")
    git(kid, "config", "filter.xau.clean", program(hub))
    git(kid, "config", "diff.external", program(hub))
    git(hub.tree, "config", "diff.submodule", "diff")
    git(hub.tree, "config", "submodule.kid.ignore", "none")
    write(kid, "x.dat", "2\n")
    base = hub.github.sha(W, "refs/heads/main")
    for args in (["diff"], ["diff", f"{base}...HEAD"], ["checkout", "--no-track", "-B", "naota/moi", "HEAD"],
                 ["push", "origin", "HEAD:refs/heads/kid"], ["merge", "--ff-only", "HEAD"], ["reset", "--hard", "HEAD"]):
        write(kid, "x.dat", "3\n")
        hub.git.with_token(hub.tree, args)
        assert not ran(hub), args
    assert "Subproject commit" in hub.git.with_token(hub.tree, ["diff", f"{base}...HEAD"]).out


@case
def only_what_is_known():
    """L2-A: a setting nobody knows, or a known one with a program in it that cannot be silenced, is refused by name"""
    hub = world()
    for key, value in (("core.unsetEnvVars", "GIT_ALLOW_PROTOCOL"), ("core.neverSeen", "1"), ("la.hoac", "1"), ("remotes.origin", "x"),
                       ("gc.recentObjectsHook", program(hub)), ("submodule.x.update", "!" + program(hub)), ("ssh.variant", "simple"),
                       ("fetch.bundleURI", "http://127.0.0.1:1"), ("extensions.partialClone", "xau"), ("remote.xau.vcs", "x"),
                       ("filter.x.neverSeen", "1"), ("bundle.x.uri", "http://127.0.0.1:1"), ("core.worktree", hub.state)):
        old = git(hub.tree, "config", "--get", key, check=False)
        git(hub.clone, "config", key, value)
        no_way(hub, key[:key.index(".")])
        git(hub.clone, "config", *(["--unset-all", key] if not old else [key, old]))
    everything_works(hub)


@case
def unreadable_config():
    """B21: config that cannot be read means no token, with the reason"""
    hub = world()
    path = os.path.join(hub.clone, ".git", "config")
    text = open(path, encoding="utf-8").read()
    write(hub.clone, ".git/config", text + "\n[broken")
    err = refused(hub.git.with_token, hub.tree, ["fetch", "origin"], check=False)
    assert err.code == "guard" and "cấu hình" in str(err)
    write(hub.clone, ".git/config", text)
    hub.git.with_token(hub.tree, ["fetch", "origin"])


@case
def harmless():
    """B22: ordinary settings do not get in the way"""
    hub = world()
    for key, value in (("user.name", "x"), ("user.email", "x@y"), ("pull.rebase", "true"), ("http.postBuffer", "524288000"),
                       ("branch.main.remote", "origin"), ("branch.main.merge", "refs/heads/main"), ("push.default", "current"),
                       ("core.autocrlf", "input"), ("core.fileMode", "false"), ("init.defaultBranch", "main"), ("color.ui", "always"),
                       ("rerere.enabled", "true"), ("advice.detachedHead", "false"), ("gc.pruneExpire", "now"), ("maintenance.strategy", "none"),
                       ("submodule.kid.url", "https://github.com/x/kid.git"), ("submodule.kid.active", "true"), ("fetch.prune", "true"),
                       ("alias.co", "checkout"), ("alias.up", "!git pull"), ("diff.tool", "vimdiff"), ("mergetool.x.cmd", "x"),
                       ("branch.main.vscode-merge-base", "origin/main"), ("gitflow.branch.master", "main"), ("core.editor", "vim"),
                       ("lfs.https://github.com/x/y.git/info/lfs.access", "basic"),
                       ("lfs.repositoryformatversion", "0"), ("remote.origin.gh-resolved", "base"),
                       ("remote.upstream.url", "https://github.com/x/y.git")):
        git(hub.tree, "config", key, value)
    everything_works(hub)


@case
def no_token():
    """KH5: without a token it is a sign-in error, also when failures are to be returned; too old git is said"""
    hub = world()
    hub.app.settings = {}
    assert refused(hub.git.with_token, hub.tree, ["fetch", "origin"], check=False).code == "auth"
    old = GitRunner(hub.state, lambda: "t", lambda vi, en: vi, dict, lambda _d: hub.desk.entry("brain", W))
    old._version = (2, 20)
    err = str(refused(old.with_token, hub.tree, ["fetch", "origin"]))
    assert "2.31" in err, err


@case
def missing_files():
    """KH5 TL H27: after fetch_objects a merge needs no network and no token"""
    hub = world()
    hub.github.commit(W, {"gia.js": "main đổi\n", "big.txt": "to\n"})
    write(hub.tree, "a.dat", "nhánh đổi\n")
    git(hub.tree, "commit", "-qam", "mine")
    row = hub.desk.session_repos("chat-aaaa-1", "brain")[0]
    hub.desk.ready_to_merge(row, "refs/remotes/origin/main")
    hub.github.server.seen.clear()
    hub.git.plain(hub.tree, ["merge", "--no-edit", "origin/main"])
    assert not hub.github.server.seen and read(hub.tree, "big.txt") == "to\n"


finish()
