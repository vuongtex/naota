"""Connecting the GitHub account and asking GitHub (noi-github.md)."""
import json
import threading
import time

import httpx

from github_fakes import TOKEN, FakeGitHub, case, finish, make_hub
from github_account import GitHubAccount, is_classic, options_from_env
from github_api import GitHubApi
from github_common import GitHubError, HubError

ME = {"ip": "1.2.3.4", "device": "Chrome", "actor": "vuong", "source": "session"}
KEYS = {"connected", "login", "source", "missing", "backup_token", "has_git", "install_url", "app_signin", "installs"}


def world(**settings):
    hub = make_hub(connected=False)
    hub.app.settings = settings
    return hub, hub.account, hub.github


def refused(call, *args, **kw):
    try:
        call(*args, **kw)
    except (HubError, GitHubError) as exc:
        assert TOKEN not in str(exc)
        return exc
    raise AssertionError("not refused")


def app_block(hub, **more):
    return {"source": "app", "token": TOKEN, "refresh_token": "ghr_1", "login": "ancoffee", "user_id": 77,
            "expires_at": hub.clock.now + 100, "missing": [], **more}


@case
def paste_token():
    """H13 H14 H17 example 1 2: spaces go, the account is asked first, missing permissions only for classic tokens"""
    hub, account, github = world()
    github.token, github.scopes = "ghp_" + "a" * 36, "repo, gist"
    out = account.connect(" ghp_" + "a" * 20 + "\n" + "a" * 16 + " ", who=ME)
    assert set(out) == KEYS and out["connected"] and out["login"] == "ancoffee" and out["source"] == "own"
    assert out["missing"] == ["workflow"] and out["installs"] == -1
    assert hub.jobs._reconnected and hub.app.settings["user_id"] == 77 and hub.app.settings["connected_at"] == int(hub.clock.now)
    assert github.token not in json.dumps(out)
    github.token, github.scopes = "github_pat_" + "b" * 30, ""
    assert account.connect(github.token)["missing"] == []
    assert is_classic("0" * 40) and is_classic("gho_x") and not is_classic("ghu_x") and not is_classic("0" * 39)


@case
def wrong_token():
    """H13: wrong, unreachable and empty tokens are told apart, and the old one stays"""
    hub, account, github = world(source="own", token=TOKEN, login="ancoffee", user_id=77)
    assert "sai hoặc đã hết hạn" in str(refused(account.connect, "ghp_wrong"))
    github.fail["GET ^/user$"] = 0
    assert "Không gọi được GitHub" in str(refused(account.connect, "ghp_wrong"))
    refused(account.connect, "")
    refused(account.connect, "tiếng việt")
    refused(account.connect, use_backup=True)
    assert account.token() == TOKEN and not hub.app.security


@case
def backup():
    """H15 L3-15 example 6: only a pointer; a swapped token counts at once, a deleted one is said"""
    hub, account, github = world()
    hub.app.backup = TOKEN
    out = account.connect(use_backup=True)
    assert out["source"] == "backup" and hub.app.settings["token"] == "" and account.token() == TOKEN
    github.token, github.user = "ghp_moi", {"login": "khac", "id": 5}
    hub.app.backup = "ghp_moi"
    assert account.token() == "ghp_moi" and account.status()["login"] == "khac" and account.account() == ("khac", 5)
    hub.app.backup = ""
    out = account.status()
    assert not out["connected"] and out["source"] == "backup" and not out["backup_token"] and account.account() == ("", 0)


@case
def security_log():
    """H20: connect, change, disconnect with who and from where; the same again, and renewals, are not written"""
    hub, account, github = world()
    account.connect(TOKEN, who=ME)
    account.connect(TOKEN, who=ME)
    github.user = {"login": "khac", "id": 5}
    account.connect(TOKEN)
    account.disconnect({"source": "api_key:bot"})
    account.disconnect(ME)
    log = hub.app.security
    assert [e for e, _w, _d in log] == ["github_connected", "github_changed", "github_disconnected"]
    assert log[0][1] == ME and log[1][1] == {"source": "internal"} and log[2][1]["source"] == "api_key:bot"
    assert "@ancoffee (own) -> @khac (own)" == log[1][2] and TOKEN not in repr(log)
    account._log = lambda *_a: 1 / 0
    assert account.connect(TOKEN)["connected"] and not account.disconnect()["connected"]


@case
def device_flow():
    """H6 H7 L3-1 L3-2 H9: only the short code leaves, GitHub's pace is kept, a dropped line waits on"""
    hub, account, github = world()
    github.oauth = [{"device_code": "DEV", "user_code": "AB-12", "verification_uri": "https://github.com/login/device",
                     "interval": 5, "expires_in": 900}]
    out = account.signin_start()
    assert out == {"user_code": "AB-12", "verification_uri": "https://github.com/login/device", "interval": 5, "expires_in": 900}
    count = len(github.calls)
    assert account.signin_poll() == {"status": "pending"} and len(github.calls) == count
    hub.clock.now += 5
    github.oauth = [{"error": "slow_down"}]
    assert account.signin_poll() == {"status": "pending"} and len(github.calls) == count + 1
    hub.clock.now += 9
    assert account.signin_poll() == {"status": "pending"} and len(github.calls) == count + 1, "slower from now on"
    hub.clock.now += 1
    github.fail["POST /login"] = 0
    assert account.signin_poll() == {"status": "pending"}
    github.fail.clear()
    hub.clock.now += 10
    github.oauth, github.fail["GET ^/user$"] = [{"access_token": TOKEN, "refresh_token": "ghr_1", "expires_in": 28800}], 0
    assert account.signin_poll(ME) == {"status": "pending"}, "the code is spent, the token is kept"
    github.fail.clear()
    hub.clock.now += 10
    out = account.signin_poll(ME)
    assert out["status"] == "connected" and out["login"] == "ancoffee" and out["installs"] == 1 and out["missing"] == []
    assert hub.app.settings["expires_at"] == int(hub.clock.now + 28800) and hub.app.security[0][1] == ME
    assert account.signin_poll()["status"] == "error", "finished: not started"


@case
def device_flow_ends():
    """H8 H10 H11 example 3: refusal, expiry, wrong app, switched off, cancel, a restart"""
    hub, account, github = world()
    start = {"device_code": "D", "user_code": "U", "interval": 5, "expires_in": 900}
    for code, word in (("access_denied", "từ chối"), ("expired_token", "hết hạn"), ("device_flow_disabled", "chưa bật"),
                       ("incorrect_client_credentials", "không đúng"), ("la_lam", "la_lam")):
        github.oauth = [dict(start), {"error": code}]
        account.signin_start()
        hub.clock.now += 5
        out = account.signin_poll()
        assert out["status"] == "error" and out["ok"] is False and word in out["error"], out
        assert "đã đóng" in account.signin_poll()["error"].lower()
    github.oauth = [dict(start)]
    account.signin_start()
    hub.clock.now += 1200
    assert "hết hạn" in account.signin_poll()["error"]
    github.oauth = [dict(start)]
    account.signin_start()
    account.signin_cancel()
    assert account.signin_poll()["status"] == "error"
    github.oauth = [{"error": "device_flow_disabled"}]
    assert "chưa bật" in str(refused(account.signin_start))
    account._client_id = ""
    assert refused(account.signin_start).code == "app_signin_off" and account.status()["app_signin"] is False


@case
def renewal():
    """H12 L3-3: renewed once for many threads, the new refresh token kept, a refusal is a sign-out"""
    hub, account, github = world()
    hub.app.settings = app_block(hub)
    github.oauth = [{"access_token": "ghu_new", "refresh_token": "ghr_2", "expires_in": 28800}]
    got = []
    threads = [threading.Thread(target=lambda: got.append(account.token())) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert got == ["ghu_new"] * 8 and hub.app.settings["refresh_token"] == "ghr_2"
    assert sum(c[1] == "/login/oauth/access_token" for c in github.calls) == 1 and not hub.app.security
    hub.clock.now += 28800
    github.oauth = [{"error": "bad_refresh_token"}]
    assert account.token() == "" and account.token() == "" and not account.status()["connected"]
    assert account.status()["source"] == "app", "so that the page can say the session ran out"


@case
def renewal_races():
    """L3-4: the owner disconnects or connects otherwise during a renewal: their choice stands. No network: keep trying"""
    hub, account, github = world()
    for block in ({}, {"source": "own", "token": "ghp_own", "login": "x"}):
        hub.app.settings = app_block(hub)

        def swap(*_a, **_k):
            hub.app.settings = dict(block)
            return {"access_token": "ghu_new"}
        account._web_post = swap
        assert account.token() == block.get("token", "") and hub.app.settings == block
    del account._web_post
    hub.app.settings = app_block(hub)
    github.fail["POST /login"] = 0
    assert account.token() == TOKEN, "still good for a moment"
    hub.clock.now += 200
    calls = len(github.calls)
    assert account.token() == "" and account.token() == "" and len(github.calls) == calls + 1
    github.fail.clear()
    github.oauth = [{"access_token": "ghu_new", "expires_in": 100}]
    hub.clock.now += 31
    assert account.token() == "ghu_new" and hub.app.settings["refresh_token"] == "ghr_1"


@case
def installs():
    """H4 L3-5 L3-7: the count, "unknown" remembered for a moment, asked again on refresh or a new connection"""
    hub, account, github = world()
    hub.app.settings = app_block(hub, expires_at=0)
    github.installs = 0
    assert account.status()["installs"] == 0
    github.fail["GET /user/installations"] = 0
    assert account.status(refresh=True)["installs"] == -1
    github.fail.clear()
    calls = len(github.calls)
    assert account.status()["installs"] == -1 and len(github.calls) == calls
    assert account.status(refresh=True)["installs"] == 0
    github.installs = 3
    account.connect(TOKEN)
    hub.app.settings["source"] = "app"
    assert account.status()["installs"] == 3
    hub.app.has_git = lambda: False
    account._has_git = lambda: False
    assert account.status()["has_git"] is False


@case
def old_settings():
    """Stored data: a missing-permission mark from an older app sign-in, a text as expiry, fields gone, wrong types"""
    hub, account, _g = world(source="app", token=TOKEN, missing=["workflow"], expires_at="mai", login="ancoffee")
    out = account.status()
    assert out["connected"] and out["missing"] == [] and account.account() == ("ancoffee", 0)
    for block in ({}, {"source": "la"}, {"source": "own"}, {"source": "own", "token": 5}, {"source": ["x"], "token": "x"}, None, []):
        hub.app.settings = block
        account._load = lambda b=block: b
        assert account.status()["connected"] is False and account.token() == "" and set(account.status()) == KEYS
    account._load = lambda: 1 / 0
    assert account.token() == "" and account.account() == ("", 0)


@case
def environment():
    """Contract: environment variables and the page where repositories are chosen"""
    out = options_from_env({"NAOTA_GITHUB_API": "http://a/api/v3", "NAOTA_GITHUB_WEB": "http://w/", "NAOTA_GITHUB_CLIENT_ID": "I"})
    account = GitHubAccount(dict, print, str, lambda vi, en: en, **out)
    assert account.status()["install_url"] == "http://w/apps/naota/installations/new" and account.api.base == "http://a/api/v3"
    assert options_from_env({})["api_url"] == "https://api.github.com"


def api(handler, token="tok"):
    return GitHubApi(lambda: token, lambda vi, en: vi, transport=httpx.MockTransport(handler))


@case
def redirects():
    """L3-16: the job log is followed to another host without the token; a renamed repository with it"""
    seen = []

    def handler(request):
        seen.append((request.method, request.url.host, request.headers.get("authorization"), str(request.url)))
        if request.url.path.endswith("/logs"):
            return httpx.Response(302, headers={"Location": "https://blob.example/x?sig=1"})
        if request.url.path == "/repos/a/old/pulls":
            return httpx.Response(307, headers={"Location": "https://api.github.com/repositories/9/pulls"})
        if request.url.path == "/repos/a/evil/pulls":
            return httpx.Response(307, headers={"Location": "https://evil.example/"})
        return httpx.Response(200, text="nhật ký" if "blob" in request.url.host else '{"number": 4}')
    client = api(handler)
    assert client.job_log("a/b", 5) == "nhật ký" and seen[-1][1:3] == ("blob.example", None)
    assert client.open_pull("a/old", "t", "b", "h", "main")["number"] == 4 and seen[-1][0] == "POST" and seen[-1][2] == "Bearer tok"
    refused(client.open_pull, "a/evil", "t", "b", "h", "main")
    assert all(s[2] is None for s in seen if s[1] != "api.github.com") and not any("evil" in s[1] for s in seen)
    assert all(client._http.headers.get("authorization") is None for _ in "x")


@case
def errors():
    """TK4 L3-14: status and GitHub's sentence with its first detail; not JSON is cut; no network is 0; not connected 401"""
    answers = [httpx.Response(422, json={"message": "Validation Failed", "errors": [{"message": "No commits between"}]}),
               httpx.Response(422, json={"message": "Bad", "errors": [{"resource": "PullRequest", "field": "head", "code": "invalid"}]}),
               httpx.Response(502, text="<html>" + "x" * 900), httpx.Response(403, json={"message": "no tok here"})]
    client = api(lambda _r: answers.pop(0))
    found = [refused(client.repo, "a/b") for _ in range(4)]
    assert [f.status for f in found] == [422, 422, 502, 403]
    assert found[0].message == "Validation Failed: No commits between" and found[1].message == "Bad: PullRequest head invalid"
    assert len(found[2].message) <= 80 and "tok" not in found[3].message
    down = api(lambda _r: (_ for _ in ()).throw(httpx.ConnectTimeout("x")))
    assert refused(down.repo, "a/b").status == 0
    none = refused(api(None, "").repo, "a/b")
    assert none.status == 401 and "Kết nối dữ liệu" in none.message
    assert refused(api(None).repo, "../x").status == 422


@case
def pages():
    """TK4 L3-13: every page is read: 1,250 repositories, 1,050 branches, 320 checks"""
    def handler(request):
        size, page = int(request.url.params["per_page"]), int(request.url.params["page"])
        path = request.url.path
        total = 1250 if path == "/user/repos" else 320 if path.endswith("check-runs") else 1050
        rows = [{"name": f"n{i}", "full_name": f"a/n{i}"} for i in range(total)][(page - 1) * size:page * size]
        if path == "/user/repos":
            assert request.url.params["sort"] == "pushed"
            assert request.url.params["affiliation"] == "owner,collaborator,organization_member"
        return httpx.Response(200, json={"check_runs": rows} if path.endswith("check-runs") else rows)
    client = api(handler)
    assert len(client.repos()) == 1250 and len(client.branches("a/b")) == 1050 and len(client.check_runs("a/b", "s")) == 320


@case
def single_calls():
    """TK4: required checks, branch heads with slashes, pull lookup, GraphQL errors, headers"""
    log = []

    def handler(request):
        log.append(request)
        raw = request.url.raw_path.decode()
        if "/protection/" in raw:
            return httpx.Response({"mo": 404, "an": 403}.get(raw.split("/")[5], 200), json={"contexts": ["t"], "checks": [{"context": "u"}]})
        if "/rules/" in raw:
            return httpx.Response(200, json=[{"type": "required_status_checks", "parameters": {
                "required_status_checks": [{"context": "r"}]}}] if "co" in raw.split("/")[-1] else [])
        if "/branches/" in raw:
            return httpx.Response(200, json={"commit": {"sha": "abc"}}) if "%2F" in raw else httpx.Response(404, json={})
        if raw.startswith("/repos/a/b/pulls?"):
            return httpx.Response(200, json=[{"number": 2, "state": "closed"}, {"number": 1, "state": "open"}])
        return httpx.Response(200, json={"errors": [{"type": "FORBIDDEN", "message": "không được"}]})
    client = api(handler)
    assert client.required_checks("a/b", "mo") == [] and client.required_checks("a/b", "an") is None
    assert client.required_checks("a/b", "co") == ["r", "t", "u"]
    assert client.branch_head("a/b", "x/y") == "abc" and client.branch_head("a/b", "none") == ""
    assert client.find_pull("a/b", "x")["number"] == 1
    err = refused(client.mark_ready, "PR_1")
    assert err.status == 403 and err.message == "không được" and log[-1].url.path == "/graphql"
    assert log[0].headers["user-agent"] and log[0].headers["x-github-api-version"]


@case
def quick_when_down():
    """Error case, example 4: with GitHub down the status answers at once the second time"""
    hub, account, _g = world(source="app", token=TOKEN, login="ancoffee")

    def slow(*_a, **_k):
        time.sleep(0.4)
        raise GitHubError(0, "x")
    account.api.send = slow
    account.status()
    begun = time.monotonic()
    out = account.status()
    assert out["connected"] and out["installs"] == -1 and time.monotonic() - begun < 0.1


finish()
