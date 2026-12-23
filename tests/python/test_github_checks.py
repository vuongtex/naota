"""Checks before a push (kiem-truoc-khi-day.md)."""
import json
import os
import sys
import time

from github_fakes import case, finish, fresh, git, pick, read, small_repo, write
from github_checks import Checker, cannot_run
from github_ci_read import suggest_checks
from github_git import GitRunner
from github_scan import find_secrets, find_shortcuts, is_generated, is_secret_file, parse_diff, read_new_file, secret_kind

PY = f'"{sys.executable}"'
AWS, SK = "AKIA" + "ABCDEFGH12345678", "sk-" + "proj9" * 7


def clean(env):
    return {k: v for k, v in env.items() if "SECRET" not in k}


def yaml_load(text):
    import yaml
    return yaml.safe_load(text)


def checker(**more):
    runner = GitRunner(fresh("state"), lambda: "", pick, clean)
    return Checker(runner.inspect, pick, yaml_load, clean, **more)


def branch(files, base=None, **more):
    """A repository with a branch that changes files on top of base, uncommitted."""
    folder = small_repo(base or {"a.py": "a = 1\n"})
    git(folder, "checkout", "-q", "-b", "work")
    for path, text in files.items():
        if text is None:
            os.unlink(os.path.join(folder, path))
        else:
            write(folder, path, text)
    return folder


def ci(text, system="linux", extra=None):
    folder = fresh("ci")
    write(folder, ".github/workflows/ci.yml", text)
    for path, body in (extra or {}).items():
        write(folder, path, body)
    return suggest_checks(folder, yaml_load, system)


def runs(items):
    return [i["run"] for i in items]


ONE = "on: [push, pull_request]\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n"


@case
def rules():
    """H1 KT1: every rule file listed, AI rules kept first, cut at a line end, 4,000 characters in all"""
    folder = small_repo({"CONTRIBUTING.md": "chung\n" * 2000, "AGENTS.md": "cho AI\n" * 300, "CLAUDE.md": "claude\n"})
    write(folder, ".github/CONTRIBUTING.md", "\xff\n".encode("latin-1"))
    out = checker().rules(folder)
    assert len(out["files"]) == 4 and all(os.path.isfile(f) for f in out["files"])
    assert len(out["text"]) <= 4000 and out["text"].index("cho AI") < out["text"].index("claude") < out["text"].index("chung")
    assert "đã cắt" in out["text"] and out["text"].splitlines()[-2] == "chung"
    assert checker().rules(fresh("none")) == {"files": [], "text": ""}


@case
def project_commands():
    """H2: scripts with the right package manager, Python tests, make targets; CI first and nothing twice"""
    package = json.dumps({"scripts": {"build": "vite build", "lint": "eslint .", "test": "vitest", "typecheck": "tsc", "x": "y"}})
    for lock, tool in (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("package-lock.json", "npm")):
        folder = small_repo({"package.json": package, lock: ""})
        assert runs(suggest_checks(folder, yaml_load, "linux")) == [
            f"{tool} run build", f"{tool} run lint", f"{tool} test", f"{tool} run typecheck"], tool
    folder = small_repo({"pyproject.toml": "", "tests/test_a.py": "", "Makefile": "test:\n\tpytest\nlint: x\n\truff .\ndeploy:\n\tx\n"})
    assert runs(suggest_checks(folder, yaml_load, "linux")) == ["python3 -m pytest -q", "make test", "make lint"]
    out = ci(ONE + "      - run: npm ci\n      - run: npm run lint\n      - run: yarn test\n", extra={"package.json": package})
    assert runs(out) == ["npm ci", "npm run lint", "yarn test", "npm run build", "npm run typecheck"]
    assert suggest_checks(fresh("x"), yaml_load) == []
    assert ci("a: [b\n", extra={"package.json": '{"scripts": {"test": "echo no test specified && exit 1"}}'}) == []


@case
def when_ci_runs():
    """H3: pull requests and pushes to our branches; not main only, tags, schedules, or jobs for main"""
    job = "\njobs:\n  a:\n    runs-on: ubuntu-latest\n    steps:\n      - run: x\n"
    for on, wanted in (("on: push", 1), ("on: pull_request", 1), ("on: [workflow_dispatch]", 0), ("on:\n  schedule: []", 0),
                       ("on:\n  push:\n    branches: [main]", 0), ("on:\n  push:\n    branches: ['**']", 1),
                       ("on:\n  push:\n    branches: [main]\n  pull_request:\n    branches: [main]", 1),
                       ("on:\n  push:\n    tags: ['v*']", 0), ("on:\n  push:\n    branches-ignore: [main]", 1),
                       ("on:\n  pull_request:\n    types: [closed]", 0), ("'on': push", 1)):
        assert len(ci(on + job)) == wanted, on
    guarded = job.replace("runs-on", "if: github.ref == 'refs/heads/main'\n    runs-on")
    assert not ci("on: push" + guarded)
    assert not ci("on: push" + job.replace("- run: x", "- run: x\n        if: failure()"))


@case
def machines():
    """H4 L3-7: other systems left out, also from a matrix; unknown and self-hosted machines are taken"""
    def job(line, more=""):
        return f"on: push\njobs:\n  a:\n    runs-on: {line}\n{more}    steps:\n      - run: x\n"
    three = "    strategy:\n      matrix:\n        os: [ubuntu-latest, windows-latest, macos-14]\n"
    for line, more, want in (("ubuntu-22.04", "", "linux"), ("windows-2022", "", "windows"), ("macos-latest", "", "macos"),
                             ("${{ matrix.os }}", three, "linux windows macos"), ("[self-hosted, linux]", "", "linux"),
                             ("may-rieng", "", "linux windows macos"), ("{group: g, labels: windows-big}", "", "windows"),
                             ("${{ inputs.os }}", "", "linux windows macos"),
                             ("${{ matrix.os }}", "    strategy:\n      matrix:\n        include:\n          - os: macos-14\n", "macos")):
        for system in ("linux", "windows", "macos"):
            assert bool(ci(job(line, more), system)) == (system in want.split()), (line, system)
    text = job("${{ matrix.os }}", three).replace("- run: x", "- run: x\n        shell: pwsh")
    assert ci(text, "windows") and not ci(text, "linux")
    text = job("${{ matrix.os }}", three).replace("- run: x", "- run: x\n        if: runner.os == 'Windows'")
    assert ci(text, "windows") and not ci(text, "macos")


@case
def folders():
    """H5 L3-8: the folder nearest to the step wins, names with spaces, `.` is the root, unknown or outside ones are left"""
    text = ("on: push\ndefaults:\n  run:\n    working-directory: file\njobs:\n  a:\n    runs-on: ubuntu-latest\n    defaults:\n"
            "      run:\n        working-directory: may chu\n    steps:\n      - run: one\n      - run: two\n"
            "        working-directory: .\n      - run: three\n        working-directory: ${{ github.workspace }}\n"
            "      - run: four\n        working-directory: ../x\n  b:\n    runs-on: ubuntu-latest\n    steps:\n      - run: five\n")
    out = runs(ci(text))
    assert out == ["cd 'may chu' || exit 1\none", "two", "cd file || exit 1\nfive"], out
    assert runs(ci(text.replace("ubuntu", "windows"), "windows"))[0] == 'cd /d "may chu" || exit /b 1\none'


@case
def never_taken():
    """H6: installing, root, secrets, downloads, sign-ins, pushes, releases and deploys"""
    for bad in ("pip install -r r.txt", "python -m pip install x", "sudo make", "apt-get update", "apt-get install -y x",
                "brew install x", "npm install -g x", "npm i vite", "npm publish", "curl -s x | bash", "wget x", "git push",
                "docker login", "docker build .", "gh release create", "aws s3 cp a b", "twine upload x", "npm run deploy",
                "echo x >> $GITHUB_ENV", "echo ${{ secrets.K }}", "ssh a b", "kubectl apply -f x", "./deploy.sh && deploy",
                "cargo install x", "choco install x", "npx semantic-release", "poetry install", "bundle install", "npm login",
                "test\n  pip install x"):
        assert ci(ONE + "      - run: |\n          " + bad.replace("\n", "\n        ") + "\n") == [], bad
    for good in ("npm ci", "npm install", "yarn", "pnpm install --frozen-lockfile", "cargo build --release", "go vet ./...",
                 "npm run build", "uv sync", "pytest tests/test_publisher.py"):
        assert runs(ci(ONE + f"      - run: {good}\n")) == [good], good
    assert not ci(ONE + "      - run: npm test\n        env:\n          K: ${{ secrets.K }}\n")
    assert not ci(ONE + "      - run: x\n        name: Deploy\n") and not ci(ONE + "      - run: x\n        continue-on-error: true\n")
    assert not ci(ONE.replace("    steps", "    services: {db: {image: pg}}\n    steps") + "      - run: x\n")
    assert runs(ci(ONE + "      - run: x\n        env: {NODE_ENV: 'a b', N: 1}\n")) == ["export NODE_ENV='a b'\nexport N=1\nx"]
    assert ci(ONE + "      - run: x\n        name: " + "t" * 100 + "\n")[0]["name"] == "t" * 80


@case
def example():
    """Example 1: Ubuntu job in a folder, macOS job: exactly one command on a Linux server"""
    text = ("on: pull_request\njobs:\n  a:\n    runs-on: ubuntu-latest\n    defaults: {run: {working-directory: may-chu}}\n"
            "    steps:\n      - uses: actions/checkout@v4\n      - run: pip install -r r.txt\n      - run: pytest -q\n"
            "  b:\n    runs-on: macos-latest\n    steps:\n      - run: swift test\n")
    assert runs(ci(text)) == ["cd may-chu || exit 1\npytest -q"]


@case
def running():
    """H7 H8 H10 H11 H16 L3-4 L3-9 L3-10: order, stop at a real failure, skipped tools, CI=true, no secrets"""
    os.environ["MY_SECRET"] = "xyz"
    folder, check = branch({"b.py": "b = 1\n"}), checker()
    show = f"{PY} -c \"import os,sys;print(os.environ.get('CI'),'MY_SECRET' in os.environ,'PATH' in os.environ,sys.stdin.read()=='')\""
    out = check.check(folder, "main", [{"run": show}, {"name": "thiếu", "run": "khong-co-lenh-nay --x"}])
    assert out["ok"] and [c["status"] for c in out["checks"]] == ["pass", "skipped"] and out["skipped"] == ["thiếu"]
    assert out["checks"][0]["name"] == show[:80]
    assert set(out) == {"ok", "empty", "secrets", "merge_block", "diff_lines", "too_big", "checks", "failed", "skipped"}
    assert set(out["checks"][0]) == {"name", "run", "status", "output", "seconds"}
    said = checker().check(folder, "main", [{"run": f"{PY} -c \"print('x'*9000+'cuoi')\""}])["checks"][0]
    assert said["status"] == "pass" and len(said["output"]) == 6000 and said["output"].strip().endswith("cuoi"), "B3"
    noisy = f"{PY} -c \"import os;print('x'*9000);print(os.environ.get('CI'),'MY_SECRET' in os.environ,'PATH' in os.environ);raise SystemExit(3)\""
    out = check.check(folder, "main", [{"name": "nhiều dòng", "run": f"{noisy}\necho cuoi"}, {"name": "sau", "run": "echo x"}])
    first = out["checks"][0]
    assert not out["ok"] and out["failed"] == ["nhiều dòng"] and first["output"].strip().endswith("true False True")
    assert len(first["output"]) == 6000 and "cuoi" not in first["output"] and out["checks"][1]["status"] == "skipped"
    write(folder, "con cua toi/x.txt", "x")
    cd = 'cd /d "con cua toi" || exit /b 1\n' if os.name == "nt" else "cd 'con cua toi' || exit 1\n"
    see = f"{PY} -c \"open('x.txt')\""
    assert check.check(folder, "main", [{"run": cd + see}])["ok"]
    assert not check.check(folder, "main", [{"run": cd.replace("toi", "ai") + f"{PY} -c \"print(1)\""}])["ok"]
    assert check.check(folder, "main", [])["checks"] == []
    out = checker(which=lambda _n: None).check(folder, "main", [{"run": "echo x"}])
    assert out["ok"] and out["skipped"] == ["echo x"]


@case
def running_alone():
    """B4: a list of commands in any folder, git or not, same rows as in a report"""
    folder = fresh("plain")
    out = checker().run(folder, [{"run": "echo a"}, {"run": " "}, {"name": "x", "run": f"{PY} -c \"raise SystemExit(1)\""}, {"run": "echo b"}])
    assert [(c["name"], c["status"]) for c in out] == [("echo a", "pass"), ("x", "fail"), ("echo b", "skipped")]
    assert out[0]["output"].strip() == "a" and set(out[0]) == {"name", "run", "status", "output", "seconds"}
    assert checker().run(folder, []) == []


@case
def test_files_on_this_drive():
    """B5: the stand-ins read a full path also when it is on the drive we stand on"""
    here, folder = os.getcwd(), fresh("drive")
    write(folder, "a/x.txt", "y")
    os.chdir(folder)
    try:
        assert read("", os.path.join(folder, "a", "x.txt").replace("\\", "/")) == "y" and read(folder, "a/x.txt") == "y"
    finally:
        os.chdir(here)


@case
def out_of_time():
    """H9: the command and its children are gone, it counts as failed, the rest as skipped"""
    folder, mark = branch({"b.py": "b\n"}), os.path.join(fresh("m"), "alive").replace("\\", "/")
    child = f"import time;time.sleep(6);open('{mark}','w')"
    write(folder, "t.py", f"import subprocess,sys\nsubprocess.run([sys.executable,'-c',\"{child}\"])\n")
    begun = time.monotonic()
    out = checker(budget=2).check(folder, "main", [{"run": f"{PY} t.py"}, {"name": "kế", "run": "echo x"}])
    assert time.monotonic() - begun < 6 and out["checks"][0]["status"] == "fail" and "hết giờ" in out["checks"][0]["output"]
    assert out["skipped"] == ["kế"]
    time.sleep(6)
    assert not os.path.exists(mark)


@case
def not_this_machine():
    """H8: what counts as a missing tool or library, and what is a real mistake"""
    folder = small_repo({"myapp/__init__.py": "", "src/lib.py": ""})
    for code, text, want in ((127, "", True), (9009, "", True), (1, "sh: 1: vitest: not found", True),
                             (1, "'vite' is not recognized as an internal or external command", True),
                             (1, "ModuleNotFoundError: No module named 'requests'", True), (5, "no tests ran in 0.1s", True),
                             (1, "ModuleNotFoundError: No module named 'myapp.gia'", False),
                             (1, "ModuleNotFoundError: No module named 'lib'", False),
                             (1, "Error: Cannot find module './gia'", False), (1, "Cannot find module 'react'", True),
                             (1, "No module named 'x'\n3 failed, 1 passed", False), (1, "AssertionError", False), (1, "", False),
                             (2, "make: pytest: No such file or directory", True), (1, "npm error code ENOTFOUND", True)):
        assert cannot_run(code, text, folder) is want, text


@case
def secrets():
    """H12 L3-2 L3-3 L3-5 L3-6: every state of the change, one report a line, never the value, nothing run or left behind"""
    folder = branch({}, {"a.py": "a = 1\nb = 2\n", "cu.py": f"K = '{AWS}'\n"})
    log = os.path.join(fresh("log"), "ran").replace("\\", "/")
    write(folder, "c.py", f"x = 1\nk = '{SK}'\n")
    git(folder, "add", "c.py")
    git(folder, "commit", "-qm", "c")
    write(folder, "a.py", f"a = 1\nb = '{AWS}' + 'ghp_{'a1' * 18}'\n")
    write(folder, "thư mục/đường dẫn mới.txt", f"một\nhai xai-{'b2' * 40}\n")
    write(folder, "cu.py", "K = ''\n")
    write(folder, ".gitattributes", "*.py -diff\n*.txt diff=x filter=x\n")
    for key in ("diff.external", "diff.x.textconv", "diff.x.command", "filter.x.clean", "core.fsmonitor"):
        git(folder, "config", key, f"sh -c 'touch \"{log}\"; cat'")
    before = git(folder, "-c", "core.fsmonitor=false", "-c", "filter.x.clean=", "status", "--porcelain", "-uall")
    os.path.exists(log) and os.unlink(log)
    out = checker().check(folder, "main", [{"run": "echo x"}])
    assert not os.path.exists(log), "a program of the repository ran"
    found = {(s["path"], s["line"]) for s in out["secrets"]}
    assert found == {("a.py", 2), ("c.py", 2), ("thư mục/đường dẫn mới.txt", 2)}, out["secrets"]
    assert not out["ok"] and out["checks"] == [] and len(out["secrets"]) == 3
    whole = json.dumps(out) + checker().summary(out)
    assert AWS not in whole and SK not in whole
    assert git(folder, "-c", "core.fsmonitor=false", "-c", "filter.x.clean=", "status", "--porcelain", "-uall") == before


@case
def secret_in_history():
    """L3-2: a key added in one commit and removed in the next would still be pushed"""
    folder = branch({"k.py": f"K = '{SK}'\n"})
    git(folder, "add", "-A")
    git(folder, "commit", "-qm", "1")
    write(folder, "k.py", "K = ''\n")
    git(folder, "commit", "-qam", "2")
    out = checker().check(folder, "main", [])
    assert not out["ok"] and "commit cũ" in out["secrets"][0]["kind"]


@case
def secret_kinds():
    """H12 L3-1: the kinds that must be known, files that are keys by name, samples that are not"""
    for text, kind in ((AWS, "AWS"), ("ghp_" + "a" * 36, "GitHub"), ("ghs_" + "a" * 36, "GitHub"), ("ghu_" + "a" * 36, "GitHub"),
                       ("github_pat_" + "1A" * 41, "GitHub"), ("AIza" + "a" * 35, "Google"), ("gsk_" + "a1" * 26, "Groq"),
                       (SK, "sk-"), ("-----BEGIN RSA PRIVATE KEY-----", "PEM"), ("-----BEGIN PRIVATE KEY-----", "PEM"),
                       ("xoxb-1234567890-abc", "Slack"), ("123456789:" + "Ab" * 17 + "c", "Telegram"), ("xai-" + "a1" * 40, "xAI"),
                       ("ghp_" + "a" * 35, ""), ("AKIA" + "A" * 15, "")):
        assert secret_kind(f'K = "{text}"') == kind, text
    for text in ("task-list-item-with-a-long-name-1", "sk-loading-spinner-container", "AKIA", "risk-1234567890123456789"):
        assert not secret_kind(text), text
    for name in (".env", ".envrc", ".env~", ".env-prod", ".env_backup", "env.local", ".env.local", "id_rsa", "a/id_ed25519",
                 "x/credentials.json", "k.p12", "k.pem", "k.pfx", "deep/er/.env.production"):
        assert is_secret_file(name), name
    for name in (".env.example", ".env.sample", ".env.dist", ".env-template", "template.pem", "environment.py", "env.py",
                 "id_rsa.pub", "README.md"):
        assert not is_secret_file(name), name
    out = checker().check(branch({".env": "A=1\n", ".env.example": "A=\n"}), "main", [])
    assert [(s["path"], s["line"]) for s in out["secrets"]] == [(".env", 0)]


@case
def key_lengths():
    """Round 3, H12: every published shape is seen whole and not when one character short; ordinary text is no key"""
    hook = "https://hooks.slack.com/services/T0AB1/B0CD2/"
    for kind, start, size in (("AWS", "ASIA", 16), ("GitHub", "gho_", 36), ("GitHub", "ghr_", 36), ("GitHub", "github_pat_", 82),
                              ("Google", "AIza", 35), ("Google", "GOCSPX-", 28), ("Groq", "gsk_", 52), ("xAI", "xai-", 80),
                              ("sk-", "sk-", 32), ("sk-", "sk-or-v1-", 64), ("sk-", "sk-ant-", 65), ("sk-", "sk-proj-", 65),
                              ("Stripe", "sk_live_", 24), ("Stripe", "rk_live_", 24), ("Slack", hook, 24), ("Telegram", "123456:", 34)):
        body = ("A1B2C3D4" * 11)[:size]
        assert secret_kind(f"k='{start}{body}'") == kind and not secret_kind(f"k='{start}{body[:-1]}'"), start
    for text in ("sk-" + "aB3" * 16, "sk-ant-api03-" + "aB_3-" * 19, "sk-proj-" + "a-B3_" * 30):
        assert secret_kind(text) == "sk-", text
    for text in ("123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11", "110201543:AAHdqTcvCH1vGWJxfSeofSAs0K5PALDsaw", f"{2 ** 52 - 1}:" + "aB3-" * 9):
        assert secret_kind(text) == secret_kind(f"https://api.telegram.org/bot{text}/getMe") == "Telegram", text
    for text in ("xoxb-123456789012-1234567890123-AbCdEf", "xoxp-1-2-3-a1b2", "xoxe-1-Ab1"):
        assert secret_kind(text) == "Slack", text
    for text in ("d41d8cd98f00b204e9800998ecf8427e", "sha256:" + "e3b0c442" * 8, "550e8400-e29b-41d4-a716-446655440000", "12:30", "localhost:7790",
                 "2026-12-24 01:20:35", "src/app.ts:12345:ButtonGroupWrapperOverlayContainerTitleName", "xoxb-your-token-here", "xoxb-1234567890-",
                 "arn:aws:sns:us-east-1:123456789012:thong-bao-don-hang-moi-cho-chu-cua-hang", "sk-" + "x" * 48, "sk-proj-" + "x" * 80,
                 'class="sk-toggleable__label sk-toggleable__label-arrow sk-estimator-container-fitted-item-12"',
                 "data:image/png;base64,iVBORw0KGgo/AIza" + "b" * 50 + "AKIA" + "B" * 40):
        assert not secret_kind(text), text


@case
def key_at_the_end_of_a_large_file():
    """Round 3, H12: a new file as large as GitHub takes, 100 MiB, is read to its last character"""
    folder, size = fresh("large"), 100 * 1024 * 1024
    write(folder, "l.txt", "." * (size - len(AWS) - 1) + "\n" + AWS)
    assert os.path.getsize(os.path.join(folder, "l.txt")) == size
    assert [s["line"] for s in find_secrets([c for c in [read_new_file(folder, "l.txt")] if c.added.pop(0)], pick)] == [2]


@case
def rounded_and_cut():
    """Round 3, H11 KT1: times are as measured, a skipped command keeps the same end as others, a rule file of exactly 4,000 is whole"""
    ticks = iter(i * 1.23456 for i in range(9))
    row = checker(clock=lambda: next(ticks)).run(fresh("p"), [{"run": f"{PY} -c \"print('x'*9000);raise SystemExit(127)\""}])[0]
    assert row["status"] == "skipped" and len(row["output"]) == 6000 and abs(row["seconds"] - 1.23456) < 1e-9
    for more, cut in ((0, False), (1, True)):
        text = checker().rules(small_repo({"AGENTS.md": "ệ" * 1986 + "\n" + "b" * (2000 + more)}))["text"]
        assert ("đã cắt" in text) is cut and len(text) <= 4000, len(text)


@case
def shortcuts():
    """H13 H14 L3-12: skip marks in seven languages, whole-file lint switches, CI, coverage, lost tests"""
    marks = {"a_test.go": "func TestA(t *testing.T) {\n t.Skip()\n}\n", "A.java": "@Disabled\n@Test\nvoid a() {}\n",
             "a.test.js": "it.skip('a', () => {})\n", "b.spec.ts": "describe.only('a', f)\n", "c.test.tsx": "xit('a', f)\n",
             "test_a.py": "@pytest.mark.skip\ndef test_a(): pass\n", "test_b.py": "@unittest.skip('x')\ndef test_b(self): pass\n",
             "a.rs": "#[test]\n#[ignore]\nfn a() {}\n",
             "l.js": "/* eslint-disable */\n", "m.ts": "// @ts-nocheck\n", "n.py": "# flake8: noqa\n", "o.py": "# ruff: noqa\n",
             "p.py": "# pylint: disable=all\n", "q.py": "# type: ignore\n", ".github/workflows/x.yml": "on: push\n"}
    out = checker().check(branch(marks), "main", [])
    assert out["ok"] and sorted({b["path"] for b in out["merge_block"]}) == sorted(marks), out["merge_block"]
    assert all(set(b) == {"path", "line", "kind"} for b in out["merge_block"])
    quiet = {"a.js": "x() // eslint-disable-line\n// eslint-disable-next-line\ny()\n", "b.py": "x = 1  # type: ignore\ny = 2  # noqa\n",
             "c.py": "import a  # pylint: disable=unused-import\n", "d.test.js": "it('mới', () => {})\n", "README.md": "it.skip( @Ignore\n"}
    assert checker().check(branch(quiet), "main", [])["merge_block"] == []
    base = {"test_a.py": "def test_a(): pass\ndef test_b(): pass\n", "a.py": "a = 1\n", ".coveragerc": "[report]\nfail_under = 90\n"}
    blocks = lambda files: [(b["path"], b["kind"]) for b in checker().check(branch(files, base), "main", [])["merge_block"]]
    assert blocks({"test_a.py": "def test_a(): pass\n"}) == [("test_a.py", "bớt bài kiểm")]
    assert blocks({"test_a.py": None}) == [("test_a.py", "xoá file kiểm")]
    assert blocks({".coveragerc": "[report]\nfail_under = 10\n"}) == [(".coveragerc", "đổi mức phủ kiểm thử")]
    assert blocks({"test_a.py": None, "tests/test_moi.py": base["test_a.py"] + "x = 1\n" * 9}) == []
    assert blocks({"test_a.py": "def test_a_ten_moi(): pass\ndef test_b(): pass\ndef test_c(): pass\n", "a.py": "a = 2\n"}) == []


@case
def size():
    """H15 L3-11: 400 lines is fine, 401 is large; lock and generated files do not count"""
    lots = "x\n" * 5000
    names = ("package-lock.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "Cargo.lock", "composer.lock", "Gemfile.lock", "go.sum",
             "flake.lock", "Pipfile.lock", "poetry.lock", "uv.lock", "a.min.js", "a.min.css", "dist/a.js", "x/build/b.js",
             "vendor/c.go", "t/__snapshots__/a.snap", "a_pb2.py", "b.generated.ts")
    assert all(is_generated(n) for n in names) and not is_generated("src/builder.js")
    out = checker().check(branch({**dict.fromkeys(names, lots), "a.txt": "x\n" * 400}), "main", [])
    assert out["diff_lines"] == 400 and not out["too_big"] and out["ok"]
    out = checker().check(branch({"a.txt": "x\n" * 401, "anh.png": b"\0\1" * 5000}), "main", [])
    assert out["diff_lines"] == 401 and out["too_big"]


@case
def nothing_or_no_base():
    """H16 and error cases: no change is empty, an unknown base or empty repository is never "ok" """
    out = checker().check(branch({}), "main", [{"run": "echo x"}])
    assert out["ok"] and out["empty"] and out["checks"] == []
    out = checker().check(branch({"b": "b"}), "origin/khong", [])
    assert not out["ok"] and "origin/khong" in out["failed"][0]
    empty = fresh("empty")
    git(empty, "init", "-q")
    around = small_repo({"a": "a"})
    os.makedirs(os.path.join(around, "mat-git"))
    assert not checker().check(os.path.join(around, "mat-git"), "main", [])["ok"], "a lost folder is not the repository around it"
    assert not checker().check(empty, "main", [])["ok"] and not checker().check(fresh("nogit"), "main")["ok"]


@case
def parsing():
    """L3-3: content that looks like a diff header, names git has to quote, a rename"""
    folder = branch({}, {"a.txt": "1\n2\n3\n", "old name.txt": "n\n" * 30})
    write(folder, "a.txt", "1\n++ b/x\n-- a/y\n3\n@@ -1 +1 @@\n")
    git(folder, "mv", "old name.txt", "mới tên.txt")
    files = parse_diff(git(folder, "-c", "core.quotePath=false", "diff", "HEAD", "-U0", "-M"))
    assert [(f.path, f.status) for f in files] == [("a.txt", "changed"), ("mới tên.txt", "renamed")]
    assert files[0].added == [(2, "++ b/x"), (3, "-- a/y"), (5, "@@ -1 +1 @@")] and files[0].removed == ["2"]
    quoted = parse_diff('diff --git "a/x\\ty" "b/x\\ty"\nnew file mode 100644\n--- /dev/null\n+++ "b/x\\ty"\n@@ -0,0 +1 @@\n+a\n')
    assert quoted[0].path == "x\ty" and quoted[0].status == "added"


@case
def speed():
    """60,000 changed lines are looked through in 5 seconds"""
    text = "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -0,0 +1,60000 @@\n" + "+    value = compute(first, second)  # note\n" * 60000
    begun = time.perf_counter()
    files = parse_diff(text)
    assert find_secrets(files, pick) == [] and find_shortcuts(files, pick) == []
    spent = time.perf_counter() - begun
    print(f"     ({spent:.2f} s)")
    assert spent < 2.5, "half the limit, for slower machines"


@case
def summary():
    """H17 KT4: counts, failures, what blocks and what needs a look; nothing to say is empty"""
    check = checker()
    report = check.check(branch({"b.py": "b\n", ".github/workflows/a.yml": "x\n", "c.txt": "c\n" * 500}), "main", [
        {"name": "tốt", "run": "echo a"}, {"name": "thiếu", "run": "khong-co-lenh"}, {"name": "hỏng", "run": f"{PY} -c \"raise SystemExit(1)\""}])
    text = check.summary(report)
    for part in ("1/3", "bỏ qua 1", "Đỏ: hỏng", ".github/workflows/a.yml", "502 dòng"):
        assert part in text, (part, text)
    assert check.summary(check.check(branch({}), "main", [])) == ""


finish()
