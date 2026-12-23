"""Team mandates: look at the sources the owner allowed, and act on what changed, as far as allowed.

Everything done in a mandate's name happens under that team's lock, and an opportunity is carried
from 'open' to its resting status inside one hold of it. So an 'open' or 'accepting' one seen while
holding the lock can only be work a dead process left behind. Sources are read without the lock.
"""
import logging
import math
import threading
import uuid

from mandate_spec import (CADENCE_DEFAULT, FIELDS, JOBS_PER_DAY, OBSERVE_PER_DAY, STATUSES, clean_edit_status,
                          clean_mandate, level_for, split_source)
from mandate_store import MandateStore
from mandate_watch import JOBS_PER_LOOK, MARK, judge, read
from mandate_words import job_body, job_line, job_title
from said_error import SaidError

log = logging.getLogger("naota.mandate")

DAY_S = 86400
CARD_LIFE_S = 48 * 3600
STUCK_S = 15 * 60
LOOKS_AT_ONCE = 4
LISTED = 30 + JOBS_PER_LOOK  # one full look must not push the 30 before it off the page
OWNER = "owner"
NOT_STARTED = ("team_queued", "team_blocked")
WATCH_PORTS = ("brain_dir", "failed_jobs", "connection", "run_command", "open_job")
OPP_FIELDS = ("opp_id", "team_id", "mandate_version", "source", "ref", "version_key", "kind", "reason", "benefit",
              "evidence", "decision", "status", "task_id", "approval_id", "created_at", "expires_at", "decided_by")


def _refuse(code, vi, en, status=409):
    return SaidError(vi, en, code, status)


def public_mandate(row, last_look=None):
    out = {"team_id": row["team_id"], "version": row["version"], "status": row["status"]}
    out.update({name: row[name] for name in FIELDS + ("updated_by", "created_at", "updated_at")})
    out["last_observed_at"] = row["last_observed_at"] or last_look
    return out


def public_opportunity(row):
    return {name: row[name] for name in OPP_FIELDS}


class _Ticket:
    """The right of one background run to act. A run that stops reporting loses it."""

    def __init__(self, beat):
        self.beat = beat


class MandateEngine:
    def __init__(self, db_path, **ports):
        """db_path: callable -> path of team.sqlite3. ports: see cach-noi.md. Touches nothing yet."""
        self.store = MandateStore(db_path)
        self.ports = ports
        self.pick = ports["pick"]
        self.now = ports["now"]
        self.observing = all(ports.get(name) for name in WATCH_PORTS)
        self._mutex = threading.Lock()  # guards the three dicts below, for an instant at a time
        self._locks, self._tickets, self._threads = {}, {}, set()

    # -- what the owner does

    def save(self, team_id, body):
        fields, chosen = clean_mandate(body), clean_edit_status(body.get("status"))
        with self._lock(team_id):
            old = self.store.mandate(team_id)
            status = chosen or (old["status"] if old and old["status"] in ("active", "paused") else "off")
            on = status == "active" and not (old and old["status"] in ("active", "paused"))
            version = self.store.save_mandate(team_id, fields, status, OWNER, self.now(),
                                              {"status": status, "switched_on": on})
            self._say(team_id, "mandate_edited", f"Chủ nhóm đã cập nhật mục tiêu phòng ban (bản {version}).",
                      f"The team owner updated the team mandate (version {version}).")
        self._changed(team_id)
        return self.view(team_id)

    def set_status(self, team_id, status):
        if status not in STATUSES:
            raise SaidError("Trạng thái không hợp lệ", "Invalid status")
        cancelled = []
        with self._lock(team_id):
            old = self.store.mandate(team_id)
            if not old:
                raise SaidError("nhóm chưa có mục tiêu", "this team has no mandate yet", status=409)
            if old["status"] == "revoked":
                raise SaidError("mục tiêu đã thu hồi; viết lại mục tiêu mới để dùng tiếp",
                                "the mandate was revoked; write a new one to go on", status=409)
            if status != old["status"]:
                at = self.now()
                detail = {"status": status, "from": old["status"],
                          "switched_on": status == "active" and old["status"] != "paused"}
                if status == "revoked":
                    detail.update(cleaning=True, version=old["version"])
                event_id = self.store.set_status(team_id, status, OWNER, at, detail)
                if status == "revoked":
                    cancelled = self._clean_up(team_id, event_id, old["version"])
                vi, en = {"off": ("tắt", "switched off"), "active": ("bật", "switched on"),
                          "paused": ("tạm dừng", "paused"), "revoked": ("thu hồi", "revoked")}[status]
                self._say(team_id, "mandate_status", f"Chủ nhóm đã {vi} mục tiêu phòng ban.",
                          f"The team owner {en} the team mandate.", status=status)
        self._changed(team_id)
        return {**self.view(team_id), "cancelled": cancelled}

    def decide(self, team_id, opp_id, decision):
        if decision not in ("accept", "reject"):
            raise _refuse("bad_decision", "Chỉ có thể nhận hoặc bác.", "The decision must be accept or reject.")
        with self._lock(team_id):
            self._own(team_id, opp_id)
            self._settle(opp_id)  # past its time, or left half done: bring it to rest first
            opp = self.store.opportunity(opp_id)
            if opp["status"] != "proposed":
                raise _refuse("already_decided", "Cơ hội này đã được quyết rồi.", "This was already decided.")
            if decision == "reject":
                opp = self._close(opp, "rejected", OWNER)
            else:
                opp = self._accept(opp, self._mandate_for_accepting(team_id))
        self._changed(team_id)
        return public_opportunity(opp)

    def _mandate_for_accepting(self, team_id):
        if not self._team(team_id):
            raise _refuse("team_inactive", "Team này đang được cất.", "This team is archived.")
        mandate = self.store.mandate(team_id)
        if not mandate or mandate["status"] not in ("active", "paused"):
            raise _refuse("mandate_off", "Mục tiêu đang tắt nên không nhận việc được. Bật lại rồi nhận.",
                          "The mandate is off, so nothing can be accepted. Switch it on first.")
        if not self.observing:
            raise _refuse("mandate_off", "Máy chủ chưa bật phần nhìn nguồn nên chưa mở việc được.",
                          "This server does not watch sources yet, so no job can be opened.")
        return mandate

    # -- what the pages read

    def view(self, team_id):
        mandate = self.store.mandate(team_id)
        return {"ok": True, "mandate": mandate and public_mandate(mandate, self.store.last_look(team_id)),
                "sources": self._sources_state(mandate),
                "opportunities": [public_opportunity(o) for o in self.store.opportunities(team_id, LISTED)],
                "versions": self.store.versions(team_id), "observing": self.observing}

    def overview(self, team_id):
        """For the team detail page: the mandate and how its sources are, or None."""
        mandate = self.store.mandate(team_id)
        return mandate and {**public_mandate(mandate, self.store.last_look(team_id)),
                            "sources_state": self._sources_state(mandate), "observing": self.observing}

    def trace(self, team_id, opp_id):
        opp = self._own(team_id, opp_id)
        seen = self.store.observation(opp["observation_id"])
        task, job, records = opp["task_id"], None, {}
        if task:
            job = self.ports["job"](task)
            records = self.ports["job_records"](team_id, task) or {}
        return {"mandate": self.store.version(team_id, opp["mandate_version"]),
                "observation": seen and {**{k: seen[k] for k in ("id", "source", "ref", "version_key", "summary",
                                                                 "observed_at")}, "ok": bool(seen["ok"])},
                "opportunity": public_opportunity(opp),
                "decision": opp["decision"],
                "approvals": records.get("approvals") or [],
                "job": job and {"id": task, **{k: job.get(k) for k in ("title", "status", "block_kind", "result",
                                                                       "team_rev")}},
                "steps": records.get("steps") or [], "acceptance": records.get("acceptance")}

    def _sources_state(self, mandate):
        states = []
        for source in mandate["sources"] if mandate else []:
            row = self.store.latest(mandate["team_id"], *split_source(source))
            states.append({"source": source, "state": "never" if not row else "ok" if row["ok"] else "missing",
                           "missing": "" if not row or row["ok"] else str(row["summary"].get("missing") or ""),
                           "observed_at": row["observed_at"] if row else None})
        return states

    # -- the clockwork

    def tick(self):
        """Call every few seconds, from the event loop if you like: the work happens on other threads."""
        self._start("", self._sweep)

    def wait(self, timeout):
        """Wait for background runs to end (tests, shutdown). True when none is left."""
        while True:
            with self._mutex:
                thread = next((t for t in self._threads if t.is_alive()), None)
            if thread is None:
                return True
            thread.join(timeout)
            if thread.is_alive():
                return False

    def _start(self, key, work):
        """Run work(ticket) on a thread unless a run with the same key is alive. key '' is the sweep."""
        now = self.now()
        with self._mutex:
            live = {k for k, t in self._tickets.items() if now - t.beat < STUCK_S}
            if key in live or (key and len(live - {""}) >= LOOKS_AT_ONCE):
                return
            ticket = self._tickets[key] = _Ticket(now)
            thread = threading.Thread(target=self._run, args=(key, ticket, work), daemon=True, name="mandate")
            self._threads = {t for t in self._threads if t.is_alive()}
            thread.start()
            self._threads.add(thread)

    def _run(self, key, ticket, work):
        try:
            work(ticket)
        except Exception:
            log.exception("mandate run failed (%s)", key or "sweep")
        finally:
            with self._mutex:
                if self._tickets.get(key) is ticket:
                    del self._tickets[key]

    def _holds(self, key, ticket):
        now = self.now()
        with self._mutex:
            if self._tickets.get(key) is not ticket or now - ticket.beat >= STUCK_S:
                return False
            ticket.beat = now
            return True

    def _sweep(self, ticket):
        chores = [(e["team_id"], self._clean_up, (e["team_id"], e["id"], e["detail"].get("version")))
                  for e in self.store.unfinished_revocations()]
        chores += [(team_id, self._settle, (opp_id,)) for team_id, opp_id in self.store.needing_care(self.now())]
        for team_id, chore, args in chores:
            lock = self._lock(team_id)
            if not self._holds("", ticket):
                return
            if lock.acquire(blocking=False):  # a busy team is served on the next tick
                try:
                    chore(*args)
                except Exception:
                    log.exception("mandate chore failed, team %s", team_id)
                finally:
                    lock.release()
        for team_id, cadence, last in self.store.active_teams() if self.observing else []:
            try:
                if self._is_due(cadence, last) and self._holds("", ticket) and self._may_look(team_id):
                    self._start(team_id, lambda mine, team_id=team_id: self._look(team_id, mine))
            except Exception:
                log.exception("mandate of team %s skipped", team_id)

    def _is_due(self, cadence, last):
        # A last look in the future means the clock was set back: look, or it would wait for years.
        return not last or not 0 <= self.now() - last < (cadence or CADENCE_DEFAULT) * 60

    def _may_look(self, team_id):
        budget = self.store.mandate(team_id)["budget"].get("observe_per_day", OBSERVE_PER_DAY)
        return bool(self._team(team_id)) and self.store.looks_since(team_id, self.ports["midnight"]()) < budget

    def _look(self, team_id, ticket):
        with self._lock(team_id):
            mandate = self.store.mandate(team_id)
            if not (mandate and mandate["status"] == "active" and self._may_look(team_id)
                    and self._is_due(mandate["cadence_min"], mandate["last_observed_at"])):
                return
            brain, at = self._team(team_id)["brain"], self.now()
            if at == self.store.last_look(team_id):
                at = math.nextafter(at, math.inf)  # looks are told apart by their time
            self.store.set_looked(team_id, at)
        for source in mandate["sources"]:
            kind, ref = split_source(source)
            since = self._jobs_floor(mandate, at) if kind == "kanban" else None
            reading = {**read(kind, ref, brain, since, self.ports), "since": since}
            with self._lock(team_id):
                now = self.store.mandate(team_id)
                if not (self._holds(team_id, ticket) and now and now["status"] == "active"
                        and now["version"] == mandate["version"] and self._team(team_id)):
                    return
                try:
                    self._absorb(mandate, kind, ref, reading, at)
                except Exception:
                    log.exception("mandate source %s failed, team %s", kind, team_id)
        self._changed(team_id)

    def _jobs_floor(self, mandate, at):
        """Failures older than this are not news: a day before the mandate was switched on."""
        switched_on = self.store.switched_on_at(mandate["team_id"])
        if switched_on:
            return switched_on - DAY_S
        # Switched on under an older app: what it had already looked at stays quiet.
        base = self.store.baseline(mandate["team_id"], *split_source("kanban"))
        if base:
            return base["summary"].get("since") or base["observed_at"]
        return (mandate["updated_at"] or at) - DAY_S

    # -- everything below runs under the team's lock

    def _absorb(self, mandate, kind, ref, reading, at):
        team_id = mandate["team_id"]

        def seen(about):
            last = self.store.last_raised(team_id, kind, about)
            return {"at": last["created_at"] if last else float("-inf"),
                    "foreign": bool(last) and f"{MARK}:" not in str(last["version_key"]),
                    "has": lambda key: self.store.was_raised(team_id, kind, about, key)}

        key, ok, summary, findings = judge(kind, ref, reading, self.store.baseline(team_id, kind, ref), at,
                                           mandate["outcome"] or "", self.pick, seen)
        common = {"team_id": team_id, "mandate_version": mandate["version"], "source": kind}
        fresh = self.store.record(
            {**common, "ref": ref, "version_key": key, "ok": ok, "summary": summary, "observed_at": at},
            [{**common, **found, "opp_id": "op_" + uuid.uuid4().hex, "decision": "none", "status": "open",
              "task_id": "", "approval_id": "", "message_id": "", "decided_by": "", "created_at": at,
              "updated_at": self.now(), "expires_at": at + CARD_LIFE_S} for found in findings],
            self.ports["midnight"]())
        for opp_id in fresh:
            try:
                self._settle(opp_id)
            except Exception:  # stays 'open': the sweep takes it up again
                log.exception("opportunity %s left for the next sweep", opp_id)

    def _settle(self, opp_id):
        """Bring one opportunity to a resting status, whatever interrupted it before."""
        opp = self.store.opportunity(opp_id)
        if opp["status"] == "proposed" and (opp["expires_at"] or 0) <= self.now():
            self._close(opp, "expired", "naota")
        if opp["status"] not in ("open", "accepting") or not self._team(opp["team_id"]):
            return
        mandate = self.store.mandate(opp["team_id"])
        status = mandate["status"] if mandate else "off"
        if opp["status"] == "accepting":
            if self.observing and status in ("active", "paused"):
                self._accept(opp, mandate)
            else:
                self._back_to_card(opp)
            return
        fits = self.observing and status == "active" and mandate["version"] == opp["mandate_version"]
        decision = opp["decision"]
        if decision in ("none", "", None):
            decision = self._choose(mandate, opp) if fits else "propose"
        if decision == "watch":
            self.store.change(opp_id, self.now(), status="watched", decision="watch")
        elif decision == "propose" or not fits:
            self._card(opp, decision)
        else:
            self._open_job(opp, mandate, decision)

    def _choose(self, mandate, opp):
        decision = {"act": "enqueue", "approve": "ask", "propose": "propose"}.get(
            level_for(mandate["autonomy"], opp["kind"]), "watch")
        if decision in ("enqueue", "ask"):
            team_id = opp["team_id"]
            allowed = mandate["budget"].get("jobs_per_day", JOBS_PER_DAY)
            ceiling = mandate["stop"].get("max_open_jobs")
            if (self.store.jobs_opened_since(team_id, self.ports["midnight"]()) >= allowed
                    or (ceiling is not None and self._open_jobs(team_id, ceiling) >= ceiling)
                    # A mandate that answers its own failed jobs with more jobs would feed itself.
                    or (opp["source"] == "kanban" and self._is_own_job(team_id, opp["ref"]))):
                return "propose"
        return decision

    def _open_jobs(self, team_id, enough):
        count = 0
        for opp in self.store.opportunities(team_id, with_job=True):
            if count >= enough:
                break
            job = self.ports["job"](opp["task_id"])
            count += bool(job and job.get("status") not in ("done", "cancelled")
                          and not (job.get("status") == "team_blocked" and job.get("block_kind") == "rejected"))
        return count

    def _is_own_job(self, team_id, task_id):
        return any(str(o["task_id"]) == task_id for o in self.store.opportunities(team_id, with_job=True))

    def _card(self, opp, decision):
        """Ask the owner. An interrupted 'ask' or 'enqueue' keeps its decision: a job may exist."""
        now = self.now()
        opp = {**opp, "decision": decision, "status": "proposed", "expires_at": now + CARD_LIFE_S}
        message = self._say(opp["team_id"], "mandate_opportunity", f"Cơ hội theo mục tiêu: {opp['reason']}",
                            f"Opportunity for the mandate: {opp['reason']}", opportunity=public_opportunity(opp))
        self.store.change(opp["opp_id"], now, status="proposed", decision=decision,
                          expires_at=opp["expires_at"], message_id=message)

    def _job(self, opp, scope, waiting):
        """Open the job of an opportunity, or find the one already open. (id, is it new)."""
        job = self.ports["open_job"](
            opp["team_id"], job_title(opp, self.pick), job_body(opp, scope, self.pick),
            source_ref=f"mandate:{opp['opp_id']}", created_by=f"mandate:{opp['team_id']}", waiting=waiting)
        return job["id"], bool(job.get("created", True))

    def _open_job(self, opp, mandate, decision):
        opp_id = opp["opp_id"]
        self.store.change(opp_id, self.now(), decision=decision)
        try:
            task, new = self._job(opp, mandate["scope"], waiting=decision == "ask")
        except Exception:  # no job exists: let the owner decide instead of losing the matter
            log.exception("job of %s could not be opened", opp_id)
            return self._card(opp, "propose")
        if decision == "ask":
            self.store.change(opp_id, self.now(), task_id=task)
            return self._ask(opp, mandate["scope"], task, new)
        self.store.change(opp_id, self.now(), status="enqueued", task_id=task)
        self._announce(opp, task, waiting=False)
        self._quietly("kick")

    def _ask(self, opp, scope, task, new):
        """Put the approval card on a job that is waiting for it; without a card the job goes."""
        opp_id, team_id = opp["opp_id"], opp["team_id"]
        known = [] if new else (self.ports["job_records"](team_id, task) or {}).get("approvals") or []
        try:
            approval = (known[0].get("id") or known[0].get("approval_id")) if known else self.ports["ask_approval"](
                team_id, task, job_title(opp, self.pick), reason=opp["reason"], scope=scope or "",
                benefit=opp["benefit"], evidence=opp["evidence"], requested_by=f"mandate:v{opp['mandate_version']}")
        except Exception:
            log.exception("no approval card for %s", opp_id)
            self.ports["cancel_job"](task, self.pick("Không tạo được thẻ duyệt.", "No approval card could be made."))
            self._say(team_id, "mandate_job", f"Không xin duyệt được nên đã huỷ việc: {opp['reason']}",
                      f"The approval could not be asked for, so the job was cancelled: {opp['reason']}",
                      opp_id=opp_id, task_id=task)
            return self.store.change(opp_id, self.now(), status="dismissed", task_id=task)
        self._announce(opp, task, waiting=True)
        return self.store.change(opp_id, self.now(), status="asked", task_id=task, approval_id=approval or "")

    def _announce(self, opp, task, waiting):
        line = job_line(opp, waiting, self.pick)
        self._say(opp["team_id"], "mandate_job", line, line, opp_id=opp["opp_id"], task_id=task, waiting=waiting)

    def _accept(self, opp, mandate):
        opp_id = opp["opp_id"]
        opp = self.store.change(opp_id, self.now(), OWNER, status="accepting", decision="propose", decided_by=OWNER)
        try:
            task, new = self._job(opp, mandate["scope"], waiting=False)
            if not new and (self.ports["job"](task) or {}).get("status") == "team_blocked":
                # Born waiting just before a crash: it still needs its approval card.
                return self._show(self._ask(opp, mandate["scope"], task, new))
        except Exception as err:
            log.exception("accepted job of %s could not be opened", opp_id)
            self._back_to_card(opp)
            raise SaidError(f"Không mở được việc, thẻ vẫn còn đó để thử lại. Lỗi: {err}",
                            f"The job could not be opened; the card is still there to try again. Error: {err}",
                            status=500) from err
        opp = self._show(self.store.change(opp_id, self.now(), OWNER, status="enqueued", task_id=task))
        self._announce(opp, task, waiting=False)
        self._quietly("kick")
        return opp

    def _back_to_card(self, opp):
        self._show(self.store.change(opp["opp_id"], self.now(), status="proposed", decided_by=""))

    def _close(self, opp, status, by):
        self._drop_stray_job(opp, self.pick("đề xuất này đã được khép lại", "this proposal was closed"))
        return self._show(self.store.change(opp["opp_id"], self.now(), by, status=status, decided_by=by))

    def _show(self, opp):
        if opp["message_id"] not in ("", None):
            self._quietly("patch_message", opp["team_id"], opp["message_id"],
                          {"opportunity": public_opportunity(opp)})
        return opp

    def _drop_stray_job(self, opp, why):
        """A crash can leave a job this row does not know. Opening again, born waiting, finds it."""
        unsure = opp["status"] == "accepting" or (opp["status"] in ("open", "proposed")
                                                  and opp["decision"] in ("ask", "enqueue"))
        if not unsure or opp["task_id"] or not self.observing:
            return False
        opp["task_id"], _ = self._job(opp, "", waiting=True)
        self.store.change(opp["opp_id"], self.now(), task_id=opp["task_id"])
        return self._cancel_unstarted(opp["task_id"], why)

    def _cancel_unstarted(self, task, why):
        job = self.ports["job"](task)
        return bool(job and job.get("status") in NOT_STARTED and self.ports["cancel_job"](task, why))

    def _clean_up(self, team_id, event_id, version):
        """Close all a revoked mandate left waiting. What fails is tried again by the sweep."""
        cancelled, clean = [], True
        why = self.pick("mục tiêu phòng ban đã thu hồi", "the team mandate was revoked")
        for opp in self.store.opportunities(team_id, up_to_version=version):
            try:
                gone = (self._cancel_unstarted(opp["task_id"], why) if opp["task_id"]
                        else self._drop_stray_job(opp, why))
                if gone:
                    cancelled.append(opp["task_id"])
                if opp["status"] in ("open", "accepting", "proposed") or (gone and opp["status"] == "asked"):
                    self._close(opp, "dismissed", OWNER)
            except Exception:
                clean = False
                log.exception("revocation: %s not closed yet", opp["opp_id"])
        if clean:
            self.store.finish_revocation(event_id)
        return cancelled

    # -- small things

    def _lock(self, team_id):
        with self._mutex:
            return self._locks.setdefault(team_id, threading.RLock())

    def _team(self, team_id):
        team = self.ports["team"](team_id)
        return team if team and team.get("active") else None

    def _own(self, team_id, opp_id):
        opp = self.store.opportunity(opp_id)
        if not opp or opp["team_id"] != team_id:
            raise _refuse("not_found", "Không có cơ hội này.", "There is no such opportunity.", 404)
        return opp

    def _say(self, team_id, kind, vi, en, **meta):
        """One system line in the team chat. Returns its id, '' when the chat would not take it."""
        message = self._quietly("post", team_id, self.pick(vi, en), {"kind": kind, **meta})
        return "" if message is None else message

    def _changed(self, team_id):
        self._quietly("team_changed", team_id)

    def _quietly(self, port, *args):
        try:
            return self.ports[port](*args)
        except Exception:
            log.exception("mandate: %s failed", port)
            return None
