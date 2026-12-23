"""Puts the GitHub parts together. The app hands in one object; every call on it is listed in cach-noi.md."""
import os
import time

from github_account import GitHubAccount
from github_book import RepoBook
from github_brief import build_brief
from github_checks import Checker
from github_git import GitRunner
from github_panel import TOOL_MODE, TOOL_NAME, TOOL_PARAMS, TOOL_TEXT, ChatTool, Panel, repo_settings
from github_desk import RepoDesk
from github_review import Reviewer
from github_jobs import JobRunner
from github_work_store import WorkStore


class GitHubHub:
    def __init__(self, app, state_dir, pick, options=None, transport=None, clock=time.time):
        self.pick, self.app = pick, app
        self.account = GitHubAccount(app.load_settings, app.save_settings, app.backup_token, pick, app.has_git,
                                     app.log_security, self._connected, transport=transport, clock=clock,
                                     **(options or {}))
        self.api, self.book = self.account.api, RepoBook(state_dir, app.same_brain)
        self.git = GitRunner(state_dir, self.account.token, pick, app.clean_env, self.book.by_git_dir, app.has_git)
        self.checker = Checker(self.git.inspect, pick, app.yaml_load, app.clean_env)
        self.desk = RepoDesk(state_dir, self.book, self.git, app.folders, self.api, self.account.account, pick,
                             app.brain_path, repo_settings, clock=clock)
        self.store = WorkStore(os.path.join(state_dir, "github_work.db"), clock)
        self.jobs = JobRunner(self.store, self.desk, self.api, self.checker, repo_settings, app, pick,
                              app.mask_secrets, clock)
        self.reviewer = Reviewer(self.jobs, self.desk, repo_settings, app.model_cards, app.ask_model, app.session, pick,
                                 self.jobs.mask)
        self.jobs.review_gate, self.jobs.review_dismissed = self.reviewer.gate, self.reviewer.dismissed
        self.desk.busy_jobs = self.jobs.users_of
        self.panel = Panel(self.jobs, self.desk, self.reviewer, self.checker.suggest, pick)
        self.tool = ChatTool(self.jobs, self.desk, self.reviewer, app.running_sessions, app.session, pick)

    def _connected(self):
        self.jobs.connected()

    def start(self):
        """Inside the running event loop, once."""
        return self.jobs.start(self.reviewer.recover)

    async def stop(self):
        await self.jobs.stop()
        await self.reviewer.stop()
        self.api.close()
        await self.jobs.ledger(self.store.close)         # after everything still being written

    def brief(self, sid, brain):
        return build_brief(sid, brain, self.desk, self.checker.rules, self.store.rows, self.jobs.lessons, self.pick)

    def chat_deleted(self, brain, sid):
        """Returns the working folders kept because they still hold work. Slow: call it in a thread."""
        kept = self.desk.forget_session(brain, sid)
        self.jobs.forget(sid)
        return kept

    def tool_spec(self):
        """name, text, parameters, permission level, and the async call (brain, **arguments)."""
        return TOOL_NAME, TOOL_TEXT, TOOL_PARAMS, TOOL_MODE, self.tool.run
