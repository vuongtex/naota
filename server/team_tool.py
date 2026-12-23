"""The naota_team tool: manage teams and hand them work from any chat.

Answers are short Vietnamese text for the model to retell. Every rule lives in the units
this one calls; nothing here writes the team store.
"""
import logging
import threading
import unicodedata

from team_ports import safe
from team_report import WITH_WHY, classify, standing
from team_service import clean_description, clean_name, clean_slugs, request_key
from team_texts import TeamError, say

log = logging.getLogger("naota.team")

TEAMS_SHOWN, AGENTS_SHOWN, STEPS_SHOWN = 30, 80, 20
RESULT_CHARS = 4000

_tool = None


def install(tool):
    """Called once the services are ready; until then every call answers "not ready"."""
    global _tool
    _tool = tool


async def handle(args, vault_root):
    if _tool is None:
        return "ERROR: " + say(None, "tool.not_ready")
    return await _tool.call(args, vault_root)


def fold(text):
    return " ".join(unicodedata.normalize("NFC", str(text or "")).casefold().split())


def first(args, *names):
    """The first of several accepted spellings of a parameter that was given."""
    return next((args[name] for name in names if args.get(name) not in (None, "")), None)


def is_true(value):
    return value is True or str(value).strip().lower() == "true"


class TeamTool:
    def __init__(self, service, views, profiles, dispatcher, background, acceptance=None):
        self.service, self.views, self.profiles = service, views, profiles
        self.dispatcher, self.background, self.acceptance = dispatcher, background, acceptance
        self.store, self.ports = service.store, service.ports
        self._creating = threading.Lock()
        self.ops = {
            "add_member": self._add_member, "archive": self._archive, "create": self._create,
            "create_agent": self._create_agent, "delete": self._delete,
            "dispatch": self._dispatch, "get": self._get, "job": self._job, "list": self._list,
            "list_agents": self._list_agents, "remove_member": self._remove_member,
            "set_agent_model": self._set_agent_model, "set_leader": self._set_leader,
            "unarchive": self._unarchive, "update": self._update,
        }

    async def call(self, args, vault_root):
        """Run one operation. Never raises: a failure is text that starts with ERROR."""
        try:
            turn = safe(self.ports.current_turn, default={})  # another thread cannot see it
            return await self.background.off_loop(
                self._run, args if isinstance(args, dict) else {}, str(vault_root or ""), turn)
        except TeamError as error:
            return "ERROR: " + error.text()
        except Exception as error:
            log.exception("naota_team failed")
            return "ERROR: " + say(None, "tool.failed", why=f"{type(error).__name__}: {error}")

    def _run(self, args, brain, turn):
        work = self.ops.get(str(args.get("op") or ""))
        if not work:
            raise TeamError("tool.bad_op", op=str(args.get("op"))[:40], ops=", ".join(self.ops))
        if turn.get("la_chu") is False and work != self._dispatch:
            raise TeamError("tool.owner_only")
        if work == self._dispatch:
            self.dispatcher.check_caller(turn)  # before anything tells which teams exist
        if not brain:
            raise TeamError("tool.no_brain")
        return work(args, brain, turn)

    # ---- finding and wording

    def _team(self, args, brain):
        ref = str(args.get("team") or "").strip()
        if not ref:
            raise TeamError("tool.which_team")
        teams = self.store.of_brain(brain, archived=True)
        found = [team for team in teams if team["team_id"].lower() == ref.lower()] or [
            team for team in teams if fold(team["name"]) == fold(ref)]
        if not found:
            raise TeamError("tool.team_missing", ref=ref[:80])
        if len(found) > 1:
            raise TeamError("tool.team_many", ref=ref[:80], teams="; ".join(
                f"{team['team_id']} ({self._status(team)})" for team in found))
        return found[0]

    @staticmethod
    def _status(team):
        return say(None, "tool.status_" + team["status"])

    def _pick_person(self, ref, people):
        """One of [(id, slug, name)] by slug or shown name; two matches are never guessed."""
        ref = str(ref or "").strip()
        found = [person for person in people if ref in person[:2]] or [
            person for person in people if fold(person[2]) == fold(ref)]
        if not found:
            raise TeamError("tool.person_missing", ref=ref[:80])
        if len(found) > 1:
            raise TeamError("tool.person_many", ref=ref[:80],
                            slugs=", ".join(str(person[1]) for person in found))
        return found[0][0]

    def _agent(self, brain, ref):
        return self._pick_person(ref, [(agent["slug"], agent["slug"], agent.get("name"))
                                       for agent in self.ports.agents(brain)])

    def _member(self, team, ref):
        """A member's key by key, slug or shown name."""
        try:
            return self.service.active_member(team["team_id"], ref)["agent_key"]
        except TeamError:
            rows = self.store.members(team["team_id"])
            who = self.views.identities(team["brain_id"], rows)
            return self._pick_person(ref, [(key, one["slug"], one["name"])
                                           for key, one in who.items()])

    def _describe(self, team, rows, who):
        people = []
        for row in rows:
            one, notes = who[row["agent_key"]], []
            if row["agent_key"] == team["leader_key"]:
                notes.append(say(None, "tool.leader"))
            profile = one["profile"] or {}
            if profile.get("model") and not profile.get("model_main"):
                notes.append("model " + profile["model"])
            people.append(f"{one['name']} ({', '.join([one['slug'], *notes])})")
        return say(None, "tool.team", name=team["name"], id=team["team_id"],
                   status=self._status(team), members=", ".join(people) or "-")

    def _say_team(self, key, team_id, **values):
        team = self.service.team(team_id)
        rows = self.store.members(team_id)
        who = self.views.identities(team["brain_id"], rows)
        return say(None, key, **values) + "\n" + self._describe(team, rows, who)

    # ---- reading

    def _list(self, args, brain, turn):
        teams = self.store.of_brain(brain, archived=is_true(args.get("include_archived")))
        if not teams:
            return say(None, "tool.no_teams")
        shown, rows = teams[:TEAMS_SHOWN], {}
        for row in self.store.members_of_brain(brain):
            if row["status"] == "active":
                rows.setdefault(row["team_id"], []).append(row)
        who = self.views.identities(brain, [row for team in shown
                                            for row in rows.get(team["team_id"], [])])
        lines = [self._describe(team, rows.get(team["team_id"], []), who) for team in shown]
        return "\n".join(lines + self._more(len(teams) - len(shown)))

    @staticmethod
    def _more(count):
        return [say(None, "tool.more", count=count)] if count > 0 else []

    def _list_agents(self, args, brain, turn):
        agents = self.ports.agents(brain)
        lines = []
        for agent in agents[:AGENTS_SHOWN]:
            own = agent.get("model") and not agent.get("model_main")
            role = " ".join(str(agent.get("role") or agent.get("title") or "").split())[:120]
            lines.append(f"- {agent['slug']}: {agent.get('name')}" + (f", {role}" if role else "")
                         + ", " + (f"model {agent['model']}" if own
                                   else say(None, "tool.main_model")))
        return "\n".join(lines + self._more(len(agents) - AGENTS_SHOWN)) or say(
            None, "tool.no_agents")

    def _get(self, args, brain, turn):
        team = self._team(args, brain)
        about = team["description"] or "-"
        return self._say_team("tool.about", team["team_id"], text=about)

    # ---- changing teams

    def _create(self, args, brain, turn):
        with self._creating:
            request_id = request_key(args.get("client_req_id"))
            old = self.store.by_request(brain, request_id)
            if old:
                return self._say_team("tool.already", old["team_id"])
            # Everything that can be refused is refused before any agent is written.
            clean_name(args.get("name"))
            clean_description(args.get("description"))
            members = clean_slugs(args.get("members"))
            self.service.check_slugs(brain, members)
            fresh = args.get("new_agents") or []
            if not isinstance(fresh, list) or not all(
                    isinstance(one, dict) and str(one.get("name") or "").strip()
                    for one in fresh):
                raise TeamError("tool.new_agent_name")
            if not members and not fresh:
                raise TeamError("team.no_members")
            leader = self._future_leader(args.get("leader"), brain, members, fresh)
            made = []
            try:
                for one in fresh:
                    made.append(self._new_agent(one, brain))
                if isinstance(leader, int):
                    leader = made[leader]
                team = self.service.create(brain, args.get("name"), [*members, *made], leader,
                                           args.get("description"), request_id)["team"]
            except Exception as error:
                if not made:
                    raise
                why = error.text() if isinstance(error, TeamError) else str(error)
                raise TeamError("tool.team_failed", why=why, slugs=", ".join(made)) from error
        return self._say_team("tool.created", team["team_id"], made=self._made(made))

    @staticmethod
    def _made(slugs):
        return " " + say(None, "tool.new_agents", slugs=", ".join(slugs)) if slugs else ""

    def _future_leader(self, ref, brain, members, fresh):
        """A slug, or the position of an agent that is about to be created, or None."""
        if ref in (None, ""):
            return None
        agents = [(agent["slug"], agent["slug"], agent.get("name"))
                  for agent in self.ports.agents(brain)]
        coming = [(n, self.ports.make_slug(str(one["name"])), str(one["name"]))
                  for n, one in enumerate(fresh)]
        team = [person for person in agents if person[0] in members] + coming
        try:
            return self._pick_person(ref, team)
        except TeamError as error:
            if error.key != "tool.person_missing":
                raise
            return self._pick_person(ref, agents)  # joins the team as its leader

    def _new_agent(self, one, brain):
        return self.profiles.create(brain, one.get("name"), one.get("role"), one.get("prompt"),
                                    one.get("model"), one.get("model_provider"), one.get("tags"))

    def _create_agent(self, args, brain, turn):
        team = self._team(args, brain) if args.get("team") else None
        lead = is_true(args.get("leader"))
        if lead and not team:
            raise TeamError("tool.leader_needs_team")
        slug = self._new_agent(args, brain)
        if not team:
            return say(None, "tool.agent_created", slug=slug)
        try:
            self.service.add_member(team["team_id"], slug)
            if lead:
                self.service.set_leader(team["team_id"], slug)
        except Exception as error:
            why = error.text() if isinstance(error, TeamError) else str(error)
            raise TeamError("tool.team_failed", why=why, slugs=slug) from error
        return self._say_team("tool.agent_created", team["team_id"], slug=slug)

    def _update(self, args, brain, turn):
        team = self._team(args, brain)
        fields = {name: args[name] for name in ("name", "description")
                  if args.get(name) is not None}
        if not fields:
            raise TeamError("tool.nothing_to_change")
        self.service.update(team["team_id"], fields)
        return self._say_team("tool.updated", team["team_id"])

    def _archive(self, args, brain, turn):
        team = self._team(args, brain)
        self.service.update(team["team_id"], {"status": "archived"})
        return self._say_team("tool.archived", team["team_id"])

    def _unarchive(self, args, brain, turn):
        team = self._team(args, brain)
        self.service.update(team["team_id"], {"status": "active"})
        return self._say_team("tool.unarchived", team["team_id"])

    def _delete(self, args, brain, turn):
        team = self._team(args, brain)
        if args.get("confirm") is not True:
            raise TeamError("tool.confirm_delete", name=team["name"])
        self.service.delete(team["team_id"])
        return say(None, "tool.deleted", name=team["name"], id=team["team_id"])

    def _add_member(self, args, brain, turn):
        team = self._team(args, brain)
        ref = first(args, "slug", "member")
        if not ref:
            raise TeamError("tool.which_person")
        self.service.add_member(team["team_id"], self._agent(brain, ref))
        return self._say_team("tool.updated", team["team_id"])

    def _remove_member(self, args, brain, turn):
        team = self._team(args, brain)
        ref = first(args, "member", "slug")
        if not ref:
            raise TeamError("tool.which_person")
        self.service.remove_member(team["team_id"], self._member(team, ref))
        return self._say_team("tool.updated", team["team_id"])

    def _set_leader(self, args, brain, turn):
        team = self._team(args, brain)
        ref = first(args, "member", "slug")
        self.service.set_leader(team["team_id"], self._member(team, ref) if ref else None)
        return self._say_team("tool.updated" if ref else "tool.no_leader", team["team_id"])

    def _set_agent_model(self, args, brain, turn):
        ref = first(args, "slug", "member")
        if not ref:
            raise TeamError("tool.which_person")
        model = str(args.get("model") or "").strip()
        self.profiles.set_model(brain, ref, model, args.get("model_provider"))
        return say(None, "tool.model_set" if model else "tool.model_main", slug=ref, model=model)

    # ---- work

    def _dispatch(self, args, brain, turn):
        team = self._team(args, brain)
        ref = first(args, "assignee", "slug")
        done = self.dispatcher.dispatch(turn, team, first(args, "objective", "description"),
                                        ref and self._member(team, ref), args.get("request_id"))
        task = done["task"]
        lines = [say(None, "tool.sent" if done["new"] else "tool.sent_before", name=team["name"],
                     task=task["id"], correlation=done["correlation_id"],
                     state=self._state(task)),
                 say(None, "tool.report_here" if done["report_to"] else "tool.report_inbox",
                     where=done["report_to"])]
        if team["status"] == "paused":
            lines.append(say(None, "tool.paused"))
        if self.acceptance and (self.acceptance.quality.enabled(team["team_id"])
                                or self.acceptance.contract_of(task["id"])):
            lines.append(say(None, "tool.not_yet_passed"))
        return "\n".join(lines)

    @staticmethod
    def _state(task):
        kind = f" ({task['block_kind']})" if task.get("block_kind") else ""
        return f"{task.get('status')}{kind}"

    def _job(self, args, brain, turn):
        team = self._team(args, brain)
        ref = str(first(args, "task", "request_id") or "").strip()
        if not ref:
            raise TeamError("tool.which_job")
        task = self.ports.task(ref)
        if not task or task.get("team_id") != team["team_id"]:
            task = self.ports.find_task(team["team_id"], ref)
        if not task:
            raise TeamError("tool.job_missing", ref=ref[:80])
        passed = safe(self.acceptance.outcome, task["id"]) if self.acceptance else None
        verdict = {None: "tool.job_unchecked", True: "tool.job_passed",
                   False: "tool.job_not_passed"}[passed]
        core = (task.get("metadata") or {}).get("core") or {}
        steps = safe(self.ports.task_steps, team["team_id"], task["id"], default=[])
        lines = [say(None, "tool.job", title=" ".join(str(task.get("title") or "").split())[:200],
                     task=task["id"], state=self._state(task),
                     correlation=core.get("correlation_id") or "-")]
        code = classify(task, lambda: passed)
        lines += [standing(None, code, task)] if code in WITH_WHY else []
        lines.append(say(None, verdict))
        lines += self._more(len(steps) - STEPS_SHOWN)
        lines += [f"- {step.get('agent')}: {step.get('kind')}, {step.get('status')}"
                  for step in steps[-STEPS_SHOWN:]]
        result = str(task.get("result") or "").strip()
        if result:
            left = len(result) - RESULT_CHARS
            lines += [say(None, "report.result"), result[:RESULT_CHARS]]
            lines += [say(None, "tool.more_text", count=left)] if left > 0 else []
        return "\n".join(lines)
