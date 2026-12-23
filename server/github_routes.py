"""The web addresses of the GitHub parts, free of any web framework.

handle(method, path, params, who) gives (status, body). params holds query and form fields as text;
who is {"ip", "device", "actor", "source"} for the security log.
"""
import re

from github_common import GitHubError, HubError

ROUTES = (("GET", "/github/status"), ("POST", "/github/connect"), ("POST", "/github/disconnect"),
          ("POST", "/github/oauth/start"), ("POST", "/github/oauth/poll"), ("POST", "/github/oauth/cancel"),
          ("GET", "/github/repos"), ("GET", "/github/branches"), ("GET", "/github/local"), ("POST", "/github/local/remove"),
          ("GET", "/github/local/checks"), ("POST", "/github/local/checks"), ("POST", "/github/local/automerge"),
          ("POST", "/github/local/review"), ("GET", "/github/local/metrics"), ("GET", "/github/reviewers"),
          ("GET", "/github/icons"), ("GET", "/github/session/{sid}"), ("POST", "/github/session/{sid}/repos"),
          ("POST", "/github/session/{sid}/detach"), ("POST", "/github/session/{sid}/base"),
          ("POST", "/github/session/{sid}/merge"), ("POST", "/github/session/{sid}/push"),
          ("POST", "/github/session/{sid}/review"), ("POST", "/github/session/{sid}/review/fix"),
          ("POST", "/github/session/{sid}/review/skip"), ("POST", "/github/session/{sid}/next"))


def _yes(value):
    return str(value if value is not None else "").strip().lower() in ("1", "true", "on", "yes")


class GitHubRoutes:
    def __init__(self, hub):
        self.hub = hub

    async def handle(self, method, path, params=None, who=None):
        hub, params = self.hub, params or {}
        try:
            found = re.fullmatch(r"/github/session/([^/]+)(/.*)?", path)
            if found:
                body = await self._session(method, found.group(1), found.group(2) or "", params)
            else:
                body = await self._plain(method, path, params, who)
            if body is None:
                return 404, {"ok": False, "error": hub.pick("Không có địa chỉ này.", "No such address.")}
            return 200, {"ok": True, **body}
        except HubError as exc:
            return 400, {"ok": False, "error": hub.jobs.mask(exc), "code": exc.code, **exc.data}
        except GitHubError as exc:
            return 400, {"ok": False, "error": hub.jobs.mask(exc.message)}
        except ValueError as exc:
            return 400, {"ok": False, "error": hub.jobs.mask(exc)}
        except Exception as exc:
            text = hub.pick("Naota gặp lỗi khi làm việc này: ", "Naota hit an error doing this: ") + type(exc).__name__
            return 400, {"ok": False, "error": text}

    async def _plain(self, method, path, params, who):
        hub, run, get = self.hub, self.hub.jobs._run, params.get
        desk, panel, account = hub.desk, hub.panel, hub.account
        brain, name = get("brain") or "", get("full_name") or ""
        call = (method, path)
        if call == ("GET", "/github/status"):
            return await run(account.status, _yes(get("refresh")))
        if call == ("POST", "/github/connect"):
            return await run(account.connect, get("token") or "", _yes(get("use_backup")), who)
        if call == ("POST", "/github/disconnect"):
            return await run(account.disconnect, who)
        if call == ("POST", "/github/oauth/start"):
            return await run(account.signin_start)
        if call == ("POST", "/github/oauth/poll"):
            return await run(account.signin_poll, who)
        if call == ("POST", "/github/oauth/cancel"):
            return account.signin_cancel()
        if call == ("GET", "/github/repos"):
            return {"items": await run(desk.account_repos, get("q") or "", brain, _yes(get("refresh")))}
        if call == ("GET", "/github/branches"):
            return await run(desk.branches, name)
        if call == ("GET", "/github/local"):
            return {"items": await run(desk.local, brain)}
        if call == ("POST", "/github/local/remove"):
            return {"removed": await run(desk.remove, brain, name), "github_untouched": True}
        if call == ("GET", "/github/local/checks"):
            return await run(panel.checks, brain, name)
        if call == ("POST", "/github/local/checks"):
            return await run(panel.save_checks, brain, name, get("commands") or "", _yes(get("reset")))
        if call == ("POST", "/github/local/automerge"):
            return await run(panel.save_auto_merge, brain, name, _yes(get("on")))
        if call == ("POST", "/github/local/review"):
            return await run(panel.save_review, brain, name, _yes(get("on")), get("provider") or "")
        if call == ("GET", "/github/local/metrics"):
            return {"rows": await run(panel.metrics, name)}
        if call == ("GET", "/github/reviewers"):
            return {"items": await run(hub.reviewer.reviewers)}
        if call == ("GET", "/github/icons"):
            return {"icons": await run(panel.icons, (get("sids") or "").split(","))}
        return None

    async def _session(self, method, sid, tail, params):
        hub, run, get = self.hub, self.hub.jobs._run, params.get
        desk, jobs, reviewer = hub.desk, hub.jobs, hub.reviewer
        brain, name = get("brain") or "", get("full_name") or ""
        if (method, tail) == ("GET", ""):
            return {"repos": await run(desk.session_repos, sid, brain), **await run(hub.panel.session, sid)}
        if method != "POST":
            return None
        if tail == "/repos":
            if get("add"):
                return {"repos": await run(desk.add, brain, sid, get("add"))}
            return {"repos": await run(desk.set_all, brain, sid, (get("repos") or "").split(","))}
        if tail == "/detach":
            return {"detached": await run(desk.detach, brain, sid, name, _yes(get("force")))}
        if tail == "/base":
            return {"repos": await run(desk.change_base, brain, sid, name, get("branch") or "")}
        if tail == "/merge":
            return {"row": hub.panel.shown(await jobs.merge_now(sid, name))}
        if tail == "/push":
            return {"row": hub.panel.shown(await jobs.push_now(sid, name))}
        if tail == "/review":
            return await reviewer.start(sid, name, get("provider") or "")
        if tail == "/review/fix":
            return {"row": hub.panel.shown(await reviewer.fix(sid, name))}
        if tail == "/review/skip":
            row, note = await reviewer.skip(sid, name)
            return {"row": hub.panel.shown(row), "note": note}
        if tail == "/next":
            if get("cancel"):
                done = await run(jobs.queue_cancel, sid, get("cancel"))
                if not done:
                    raise HubError(hub.pick("Việc này đã bắt đầu hoặc không còn trong hàng nên không bỏ được.",
                                            "This job has started or is no longer in the queue."))
                return {"cancelled": done, "queue": jobs.queue_list(sid)}
            item = await run(jobs.queue_add, sid, get("text"))
            return {"id": item, "queue": jobs.queue_list(sid)}
        return None
