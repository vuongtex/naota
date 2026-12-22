"""The worker that processes webhook events once they are received (spec sections 5 to 8, 11 to 13).

`WebhookWorker` is mixed into webhook_triggers.WebhookFeature, which holds the configuration, the
routes and the dependencies. Every piece of state is in the store, so a missed wake-up loses
nothing: the next pass reads the database again.

What happens to an event:
    triage     the hook's rules (plain code, never a model) mark a received event ignored,
               quarantined or queued; a queued one gets its business key and its delivery rows,
               all written in one transaction (webhook_store.triage_commit);
    run        a queued event is claimed under a lease. Each delivery that is due passes the
               checks (target unchanged since arrival, permission as it is now, secrets, approval,
               AI budget, circuit breaker, dependencies), is marked dispatched, then executed and
               recorded. A delivery that succeeded never runs twice;
    retry      pauses of 1, 5 and 30 minutes, each with +-20 % jitter, for 4 calls in all. A valid
               Retry-After can stretch a pause up to the delivery's deadline (tests replace the
               clock and the RNG through `self.clock` and `self.rng`);
    notices    written by code into the durable outbox under a dedup key, then sent by the sweep.
               A notice that fails is retried on its own, never the action it reports on.

A model is only called by the hook's own AI action and, if the hook turns it on, incident triage.
"""

from __future__ import annotations

import asyncio, json, random, re, sqlite3, sys, time
from contextlib import suppress
from functools import partial

import localefmt
# Siblings the runner leans on: perform actions, re-check signatures, apply rules, persist state.
import webhook_actions, webhook_auth, webhook_rules, webhook_store

WORKER_MAX = 4  # events running at once in this process, never two of one hook (spec 11)
TRIAGE_BATCH, SWEEP_S = 50, 30.0
RETRY_DELAYS_S = (60.0, 300.0, 1800.0)  # spec 7
RETRY_JITTER, RETRY_DEADLINE_S = 0.2, 24 * 3600.0
AI_PER_HOUR_DEFAULT, AI_GLOBAL_PER_HOUR = 30, 300  # spec 11
DIGEST_HOUR, DIGEST_TRIES = 8, 10
# errors_only: the least time before an incident that is still open is reported a second time.
INCIDENT_REPEAT_S = 6 * 3600.0

dep_state = webhook_store.dep_state

_MASK = '••••'
_TROUBLE = ('failed', 'unknown', 'blocked')  # delivery states that need the owner
_SNAPSHOT_FIELDS = ('target', 'workflow', 'text', 'tool', 'tool_args')
# A daily digest is only sent when one of these outcome counts is above zero.
_DIGEST_STATES = (
    'done',
    'silent',
    'failed',
    'dead',
    'unknown',
    'blocked',
    'filtered',
    'invalid',
    'duplicate',
    'waiting',
)
_DIGITS = re.compile(r'\d+')
_QUOTED = re.compile(r"\"[^\"]*\"|'[^']*'")


def _log(text: str) -> None:
    print(f'[webhooks] {text}', file=sys.stderr)


def _fault(error: BaseException) -> str:
    return f'{type(error).__name__}: {error}'


def _past_deadline(delivery: dict, now: float) -> bool:
    deadline = float(delivery.get('deadline') or 0)
    return now > deadline if deadline else False


async def _store_retry(label: str, fn, *args):
    """A blocking store call run off the loop; a fault is retried four times, pausing 0.5 s and
    doubling."""
    for attempt in range(5):
        try:
            return await asyncio.to_thread(fn, *args)
        except Exception as e:
            if attempt == 4:
                raise
            _log(f'{label} failed, retrying: {_fault(e)}')
        await asyncio.sleep(0.5 * 2**attempt)


def _failure_kind(text) -> str:
    """What KIND of failure a text describes, whatever its exact wording.

    Numbers (order ids, 502 against 504) and quoted values are blanked, so one receiver failing on
    six different orders stays a single incident (spec 12).
    """
    shape = _QUOTED.sub('…', _DIGITS.sub('#', str(text or '').lower()))
    return shape.partition(':')[0][:40]


def _uses_ai(action: dict) -> bool:
    kind = action.get('kind')
    return kind == 'ai' or (kind == 'plugin' and action.get('allow_ai') is True)


def _running_loop() -> asyncio.AbstractEventLoop | None:
    try:
        return asyncio.get_running_loop()
    except RuntimeError:
        return None


async def _first_done(tasks) -> None:
    await asyncio.wait(list(tasks), return_when=asyncio.FIRST_COMPLETED)


def _split_due(rows: list, now: float) -> tuple:
    """(due, doomed): pending or retrying deliveries whose time has come, by dependency state."""
    by_action = {r['action_id']: r for r in rows}
    due, doomed = [], []
    for delivery in rows:
        later = float(delivery['next_at'] or 0) > now + 0.5
        if later or delivery['status'] not in ('pending', 'retry'):
            continue
        readiness = dep_state(delivery, by_action)
        if readiness in ('ready', 'doomed'):
            (due if readiness == 'ready' else doomed).append(delivery)
    return due, doomed


class _EventRun:
    """What the deliveries of one claimed event share while they run."""

    def __init__(self, **shared):
        vars(self).update(shared)
        self.ai_out = {'result': '', 'error': '', 'ran': False}
        self.sent: set = set()  # actions whose dispatch is on record, so they may have acted


class WebhookWorker:
    """Mixin. The host supplies self.deps, self.store(), self.vault, self.worker_id,
    self._find_hook(hid), self._secret(ref, name) and self._migrate_secrets()."""

    def _worker_init(self) -> None:
        self._pump = self._wake = self._sweeper = None
        self._active: dict = {}  # event id -> its run task
        self._ai_active: set = set()  # running events that belong to AI hooks
        self._ai_ids_last = []
        self._tasks = set()
        self.clock, self.rng = time.time, random.Random()

    # ------------------------------------------------------------------------------------ pump

    def _kick(self) -> None:
        """Wake the pump, starting it when it is not running; nothing happens without a loop."""
        loop = _running_loop()
        if loop is not None:
            self._wake = self._wake or asyncio.Event()
            self._wake.set()
            pump = self._pump
            if not pump or pump.done():
                self._pump = pump = loop.create_task(self._pump_loop())
                self._tasks.add(pump)
                pump.add_done_callback(self._tasks.discard)

    def _start_run(self, row: dict, ai_ids: list) -> None:
        eid = row['id']
        task = asyncio.get_running_loop().create_task(self._run_claimed(row))
        self._active[eid] = task
        self._tasks.add(task)
        if row['hook_id'] in ai_ids:
            self._ai_active.add(eid)
        task.add_done_callback(lambda done: self._run_finished(eid, done))

    def _run_finished(self, eid: str, done: asyncio.Task) -> None:
        self._active.pop(eid, None)
        self._ai_active.discard(eid)
        self._tasks.discard(done)
        crash = None if done.cancelled() else done.exception()
        if crash is not None:
            _log(f'{eid} run crashed: {_fault(crash)}')
        self._kick()

    async def _triage_safely(self) -> int:
        try:
            return await self._triage_batch()
        except Exception as e:
            _log(f'triage failed: {_fault(e)}')
            return 0

    async def _current_ai_ids(self) -> list:
        try:
            self._ai_ids_last = await asyncio.to_thread(self._ai_hook_ids)
        except Exception:
            pass  # keep guarding the last slot with the hooks known before
        return self._ai_ids_last

    async def _claim_next(self) -> bool | None:
        """Claim one event and start it: True when started, False when none is due, None when
        the store failed."""
        ai_ids = await self._current_ai_ids()
        # Once AI hooks hold every slot but one, that last one is kept for code-only hooks.
        ai_crowded = WORKER_MAX > 1 and len(self._ai_active) >= WORKER_MAX - 1
        try:
            row = await asyncio.to_thread(
                self.store().claim, self.worker_id, None, ai_ids if ai_crowded else None
            )
        except Exception as e:
            _log(f'claim failed: {_fault(e)}')
            return None
        if row is None:
            return False
        self._start_run(row, ai_ids)
        return True

    async def _pump_loop(self) -> None:
        """Triage what arrived, then claim events while a slot is free.

        The wake flag is cleared BEFORE the store is read and looked at again before leaving, so a
        kick that lands during a claim is never missed.
        """
        wake = self._wake
        while True:
            wake.clear()
            triaged = await self._triage_safely()
            if len(self._active) < WORKER_MAX:
                started = await self._claim_next()
                if started is None:
                    break
                if started or wake.is_set() or triaged >= TRIAGE_BATCH:
                    continue
                if not self._active:
                    break
                woken = asyncio.get_running_loop().create_task(wake.wait())
                await _first_done([*self._active.values(), woken])
                woken.cancel()
            else:
                await _first_done(self._active.values())

    def _running(self) -> list:
        """The pump and the runs not finished yet.

        A finished task stays in `_tasks` until its done callback drops it a loop pass later, and
        is nothing to wait for.
        """
        return [task for task in self._tasks if not task.done() and task is not self._sweeper]

    async def wait_idle(self) -> None:
        """Return when this process has nothing due and nothing running (tests, shutdown).

        Only tasks still running are awaited. Awaiting all of `_tasks` once took in tasks that had
        just ended; since Python 3.12 gather() over ended tasks gives back a done future at once,
        so the loop never got a turn, the done callback that removes them never ran, and this
        loop spun one core without a sound (test_webhook_spec_matrix ran into its 1200 s limit 6
        times in about 830 CI runs). The store query below also gives the loop a pass.
        """
        while True:
            busy = self._running()
            if busy:
                await asyncio.gather(*busy, return_exceptions=True)
                continue
            if await asyncio.to_thread(self.store().has_claimable):
                self._kick()
                await asyncio.sleep(0)
            elif not self._running():
                break
            # otherwise a run ended during the query and started the pump again; wait for it
        await self.deliver_notifications()

    def start(self) -> None:
        current = self._sweeper
        if not current or current.done():
            loop = asyncio.get_running_loop()
            self._sweeper = loop.create_task(self._sweep_loop())

    async def stop(self) -> None:
        sweeper = self._sweeper
        if sweeper:
            sweeper.cancel()
        await self.wait_idle()

    # ---------------------------------------------------------------------------------- triage

    def _revision_config(self, hid: str, rev: int, legacy_snapshot: str = '') -> dict | None:
        """The configuration an event arrived under.

        First its stored revision, then (events from an older build) the snapshot kept with the
        event, and last the hook as it is configured now (None when it was deleted).
        """
        st = self.store()
        stored = st.hook_revision(hid, rev) if rev else None
        if stored is not None:
            return stored
        snapshot = webhook_store._loads(legacy_snapshot, {})
        if snapshot:
            return snapshot
        hook = self._find_hook(hid)
        return None if hook is None else st._config_of(hook)

    def plan_deliveries(self, eid: str, cfg: dict, doc, received_at: float, gen: int = 1) -> list:
        """The delivery rows of an event under a configuration.

        Each action's `when` is settled here (when it is false the delivery is cancelled with the
        reason), dependencies are noted and the deadline is set.
        """
        retry = cfg.get('retry') or {}
        span_h = float(retry.get('deadline_h') or RETRY_DEADLINE_S / 3600)
        deadline = received_at + span_h * 3600
        rows = []
        for action in webhook_actions.effective(cfg.get('actions'), cfg):
            aid = action['id']
            row = {
                'action_id': aid,
                'kind': action['kind'],
                'delivery_id': webhook_actions.delivery_id(eid, aid, gen),
                'deadline': deadline,
                'depends': action.get('depends_on') or [],
            }
            if action.get('when'):
                holds, code, err = webhook_rules.eval_condition(action['when'], doc)
                if not holds:
                    row.update(status='cancelled', detail=f'condition not met ({err or code})')
            rows.append(row)
        return rows

    async def _quarantine_on_error(self, st, event_id: str, error: Exception) -> None:
        """Quarantine an event whose triage raised, with the fault as the reason.

        Triage goes oldest first, so an event that can never be decided would fail on every pass
        and stall every later event of every hook.
        """
        reason = f'triage_error_{type(error).__name__}'[:60]
        verdict = {'decision': 'invalid', 'reason': reason, 'reasons': [reason]}
        try:
            await asyncio.to_thread(st.triage_commit, event_id, verdict, [])
        except Exception as e2:
            _log(f'could not quarantine {event_id}: {type(e2).__name__}')
            await asyncio.to_thread(st.triage_defer, event_id, 300, reason)

    async def _defer_busy(self, st, event_id: str, error: Exception) -> None:
        # A busy or failing store is a passing fault and never a reason to quarantine.
        _log(f'triage of {event_id} deferred: {_fault(error)}')
        with suppress(Exception):
            await asyncio.to_thread(
                st.triage_defer, event_id, 30, f'store busy: {type(error).__name__}'
            )

    async def _triage_batch(self) -> int:
        st = self.store()
        batch = await asyncio.to_thread(st.triage_candidates, TRIAGE_BATCH)
        for row in batch:
            try:
                await self._triage_one(st, row)
            except (webhook_store.Busy, sqlite3.Error, OSError) as e:
                await self._defer_busy(st, row['id'], e)
            except Exception as e:
                _log(f'triage of {row["id"]} failed: {_fault(e)}')
                await self._quarantine_on_error(st, row['id'], e)
        return len(batch)

    async def _rules_verdict(self, cfg: dict, body: bytes, content_type: str, trace: dict) -> dict:
        rules = cfg.get('rules') or {}
        if not rules:
            return {'decision': 'run', 'trace': {}, 'fields': {}, 'reasons': []}
        import webhook_triggers

        return await asyncio.to_thread(
            webhook_triggers.evaluate_closed, rules, body, content_type, trace.get('event')
        )

    async def _triage_one(self, st, r: dict) -> None:
        eid = r['id']
        try:
            cfg = await asyncio.to_thread(
                self._revision_config, r['hook_id'], int(r['hook_rev'] or 0)
            )
        except Exception as e:
            detail = f'configuration unreadable: {type(e).__name__}'
            await asyncio.to_thread(st.triage_defer, eid, 30, detail)
            return
        if cfg is None:
            # The hook was deleted, so this event will never run (forget_hook marks such events
            # too; this covers the race).
            gone = {'decision': 'invalid', 'reason': 'hook_deleted', 'reasons': ['hook_deleted']}
            await asyncio.to_thread(st.triage_commit, eid, gone, [])
            return
        trace = webhook_store._loads(r.get('trace'), {})
        body, content_type = bytes(r.get('body') or b''), r.get('content_type') or ''
        verdict = await self._rules_verdict(cfg, body, content_type, trace)
        plan = []
        if verdict.get('decision') == 'run':
            doc = webhook_rules.parse_payload(body, content_type)[0]
            if trace.get('event') and isinstance(doc, dict):
                doc = dict(doc, _event=webhook_auth.run_event(trace['event'], doc))
            plan = self.plan_deliveries(eid, cfg, doc, float(r['received_at']))
        if await asyncio.to_thread(st.triage_commit, eid, verdict, plan) == 'invalid':
            # Quarantined: the owner hears of it (grouped under errors_only), from counts and
            # reason codes alone.
            stored = await asyncio.to_thread(st.get, eid)
            if stored:
                await self._notify(stored)

    # ----------------------------------------------------------------------------------- sweep

    async def sweep(self) -> dict:
        """Regular housekeeping, then whatever is due runs.

        Expired leases are recovered, notices lost in a crash queued again, digests and space
        alerts sent, old events expired and the outbox flushed.
        """
        st = await asyncio.to_thread(self.store)
        recovered = await asyncio.to_thread(st.recover)
        for lost in await asyncio.to_thread(st.unnotified):
            stored = await asyncio.to_thread(st.get, lost['id'])
            await self._notify(dict(stored, fence=lost.get('fence')) if stored else lost)
        for chore in (self._digest, self._space_alert, self._expire):
            try:
                await chore()
            except Exception as e:
                _log(f'{chore.__name__} failed: {_fault(e)}')
        await self.deliver_notifications()
        self._kick()
        return recovered

    async def _prune_with_retention(self) -> None:
        hooks = await asyncio.to_thread(self.store().hooks_all)
        keep_days = {h['id']: int(h['retention_days']) for h in hooks if h.get('retention_days')}
        await asyncio.to_thread(self.store().prune, None, keep_days)

    async def _sweep_loop(self) -> None:
        try:
            moved = await asyncio.to_thread(self._migrate_secrets)
            if moved:
                _log(f'moved {moved} secret(s) into the encrypted vault')
        except Exception as e:
            _log(f'secret migration failed: {_fault(e)}')
        rounds = 0
        while True:
            try:
                await self.sweep()
                rounds += 1
                if rounds % 120 == 1:  # the first pass, then roughly hourly
                    await self._prune_with_retention()
            except Exception as e:
                _log(f'sweep failed: {_fault(e)}')
            await asyncio.sleep(SWEEP_S)

    async def _expire(self) -> int:
        total = 0
        for hook in await asyncio.to_thread(self.store().hooks_all):
            hours = int(hook.get('expire_after_h') or 0)
            if hours:
                total += await asyncio.to_thread(self.store().expire, hook['id'], hours * 3600.0)
        return total

    async def _space_alert(self) -> None:
        """A system alert when the event store is close to its cap or the disk runs short.

        Spec 12: system alerts are sent even to a hook whose notices are set to `none`.
        """
        space = await asyncio.to_thread(self.store().space_state)
        level = space['level']
        if level == 'ok':
            return
        used_mb, free_mb, cap_mb = (
            space[part] // webhook_store.MiB for part in ('used', 'disk_free', 'cap')
        )
        full = level == 'full'
        text = localefmt.chu(
            f'⚠ Kho sự kiện webhook {"đã đầy" if full else "sắp đầy"}: {used_mb} MB '
            f'(trần {cap_mb} MB), đĩa còn {free_mb} MB. Khi đầy, Naota trả lỗi tạm '
            'thời để bên gửi gửi lại sau, không mất sự kiện đã nhận. Xoá bớt nhật ký cũ hoặc tăng đĩa.',
            f'⚠ The webhook event store is {"full" if full else "nearly full"}: {used_mb} MB '
            f'(cap {cap_mb} MB), {free_mb} MB free on disk. When full, Naota answers '
            'a temporary error so senders retry later; no accepted event is lost. Clear old logs or '
            'add disk.',
        )
        today = time.strftime('%Y-%m-%d', time.gmtime(self.clock()))
        card = {'kind': 'webhook', 'status': 'failed', 'title': 'webhook store', 'id': ''}
        await asyncio.to_thread(
            self.store().notify_enqueue,
            f'whsys:space:{level}:{today}',
            'system',
            text,
            brain='brain',
            web=text[2:],
            viec=card,
        )

    # ------------------------------------------------------------------------------------- run

    async def _heartbeat(self, eid: str, fence: int, run: asyncio.Task | None = None) -> None:
        """Keep renewing the lease; once it is lost, cancel the run so no two workers act on one
        event."""
        while await self._lease_renewed(eid, fence):
            pass
        if run and not run.done():
            _log(f'{eid}: lease lost, stopping this run')
            run.cancel()

    async def _lease_renewed(self, eid: str, fence: int):
        await asyncio.sleep(webhook_store.HEARTBEAT_S)
        try:
            return await asyncio.to_thread(self.store().heartbeat, eid, fence)
        except Exception as e:
            _log(f'{eid} heartbeat failed, retrying: {_fault(e)}')
            return True

    def _ai_hook_ids(self) -> list:
        """Hooks with an AI action, whose runs may be long.

        No more than WORKER_MAX - 1 of their events run at once, so a slot is always left for
        code-only hooks (spec 11: one slow hook never starves the others).
        """
        hooks = self.store().hooks_all()
        return [
            h['id']
            for h in hooks
            if any(map(_uses_ai, webhook_actions.effective(h.get('actions'), h)))
        ]

    async def _run_claimed(self, row: dict) -> None:
        eid, fence = row['id'], int(row['fence'])
        spawn = asyncio.get_running_loop().create_task
        run = spawn(self._run_event(self.store(), row, eid, fence))
        beat = spawn(self._heartbeat(eid, fence, run))
        try:
            await run
        except asyncio.CancelledError:
            # The heartbeat cancels after losing the lease: swallow that. Cancelled from outside:
            # pass it on.
            if not beat.done():
                raise
        finally:
            beat.cancel()

    def _backoff(
        self, tries: int, cfg: dict, retry_after: float, deadline: float, now: float
    ) -> float:
        """When to try next, or 0 once the attempts are used up or the deadline would pass."""
        retry = cfg.get('retry') or {}
        delays = [float(d) for d in (retry.get('delays_s') or RETRY_DELAYS_S)]
        if tries >= int(retry.get('max_attempts') or webhook_actions.MAX_BRANCH_TRIES):
            return 0.0
        pause = delays[min(tries, len(delays)) - 1]
        spread = retry.get('jitter_ratio')
        spread = float(RETRY_JITTER if spread is None else spread)
        pause *= 1 + self.rng.uniform(-spread, spread)
        when = now + (max(pause, retry_after) if retry_after else pause)
        return 0.0 if deadline and when > deadline else when

    async def _ai_wait(self, cur: dict, hid: str) -> float:
        """0 when the AI budget allows one more run now, else when a slot frees (inf: budget 0)."""
        st = self.store()
        now = self.clock()
        per_hour = cur.get('ai_per_hour')
        hourly = AI_PER_HOUR_DEFAULT if per_hour is None else int(per_hour)
        if not hourly:
            return float('inf')

        def runs_since(scope: str, since: float):
            return asyncio.to_thread(st.ai_runs_since, scope, since)

        async def free_in_hour(scope: str) -> float:
            return await asyncio.to_thread(st.ai_oldest_since, scope, now - 3600) + 3600.0

        if await runs_since(hid, now - 3600) >= hourly:
            return await free_in_hour(hid)
        daily = int(cur.get('ai_per_day') or 0)
        if daily:
            import webhook_triggers

            midnight = webhook_triggers._day_start(now)
            if await runs_since(hid, midnight) >= daily:
                return midnight + 86400.0 + 60.0
        if await runs_since('', now - 3600) >= AI_GLOBAL_PER_HOUR:
            return await free_in_hour('')
        return 0.0

    @staticmethod
    def _tightened(action: dict, now_cfg: dict) -> None:
        if action.get('headers') and webhook_actions.same_target(action, now_cfg):
            latest = now_cfg.get('headers') or {}
            action['headers'] = {k: latest.get(k, v) for k, v in action['headers'].items()}
        kind = action['kind']
        if kind in webhook_actions.OUTSIDE + ('tool',):
            # When the owner no longer trusts the receiver's dedup, that wins.
            trusted = webhook_actions.retry_safe(action) and webhook_actions.retry_safe(now_cfg)
            if not trusted:
                action['retry_safety'], action['retry'] = 'manual_on_ambiguous', 'never'
        if kind == 'plugin':
            # The AI grant is a permission, needed at arrival AND now (spec 3).
            granted = action.get('allow_ai') is True
            action['allow_ai'] = granted and now_cfg.get('allow_ai') is True

    @staticmethod
    def _merge_with_current(actions: list, current: dict) -> list:
        """The actions as they were at arrival, made stricter by what the owner set since.

        Header values follow today's secrets while the target is the same; retry safety and a
        plugin's AI grant take the stricter of then and now.
        """
        merged = []
        for original in actions:
            copy = json.loads(json.dumps(original))
            now_cfg = current.get(copy['id'])
            if now_cfg is not None:
                WebhookWorker._tightened(copy, now_cfg)
            merged.append(copy)
        return merged

    async def _requeue(self, st, eid: str, fence: int, error: Exception) -> None:
        await asyncio.to_thread(st.requeue_before_dispatch, eid, fence, _fault(error))

    async def _run_event(self, st, row: dict, eid: str, fence: int) -> None:
        hid = row['hook_id']
        try:
            cur = await asyncio.to_thread(self._find_hook, hid)
            snap = None
            if cur is not None:
                snap = await asyncio.to_thread(
                    self._revision_config,
                    hid,
                    int(row.get('hook_rev') or 0),
                    row.get('hook_snapshot') or '',
                )
        except Exception as e:
            await self._requeue(st, eid, fence, e)
            return
        if cur is None:
            if await asyncio.to_thread(st.finish, eid, fence, 'cancelled', '', 'hook deleted'):
                await asyncio.to_thread(st.mark_notified, eid, fence)
            return
        snap = snap or {}
        # Instruction, targets and rules are those of the revision the event arrived under. The
        # permission level is the hook's level NOW (spec 3: permission is checked before every
        # effect): a right the owner took back is gone for queued events, and a level raised to
        # free a delivery applies to it.
        import webhook_triggers as wt

        hook = dict(cur, **{k: snap[k] for k in _SNAPSHOT_FIELDS if snap.get(k) is not None})
        level = cur.get('level') if cur.get('level') in wt.VALID_LEVELS else wt.DEFAULT_LEVEL
        brain = cur.get('brain') or 'brain'
        current = {a['id']: a for a in webhook_actions.effective(cur.get('actions'), cur)}
        arrived = webhook_actions.effective(snap.get('actions'), hook)
        actions = self._merge_with_current(arrived, current)
        rows = await asyncio.to_thread(
            st.branches_init, eid, fence, actions, webhook_actions.delivery_id
        )
        if rows is None:
            return
        now = self.clock()
        due, doomed = _split_due(rows, now)
        for delivery in doomed:
            await asyncio.to_thread(
                st.branch_finish,
                eid,
                fence,
                delivery['action_id'],
                'cancelled',
                webhook_store.DEP_CANCEL,
            )
        run = self._event_run(st, row, eid, fence, cur, hook, snap, level, brain, current, now)
        run.by_action = {a['id']: a for a in actions}
        await asyncio.gather(*(self._guarded_delivery(run, d) for d in due))
        await self._conclude_event(run, actions)

    def _event_run(self, st, row, eid, fence, cur, hook, snap, level, brain, current, now):
        body = bytes(row.get('body') or b'')
        content_type = row.get('content_type') or ''
        fields = webhook_store._loads(row.get('fields'), {})
        trace = webhook_store._loads(row.get('trace'), {})
        signed_by = (trace.get('event') or {}).get('provider', 'none')
        base = {
            'event_id': eid,
            'hook_id': row['hook_id'],
            'received_at': float(row.get('received_at') or now),
            'brain': brain,
            'source': row.get('source') or 'http',
            'fields': fields,
            'body': body,
            'content_type': content_type,
            'payload': webhook_rules.parse_payload(body, content_type)[0],
            'generation': int(row.get('generation') or 1),
            'revision': int(row.get('hook_rev') or 0) or None,
            'business_key': row.get('biz_key') or '',
            'verified': {
                'provider': signed_by,
                'verified_at': row.get('verified_at') or 0,
                'key_version': row.get('key_version') or '',
            },
        }
        return _EventRun(
            st=st,
            eid=eid,
            fence=fence,
            hid=row['hook_id'],
            cur=cur,
            hook=hook,
            snap=snap,
            level=level,
            brain=brain,
            current=current,
            current_has_ai=any(a['kind'] == 'ai' for a in current.values()),
            base=base,
            body=body,
            content_type=content_type,
            fields=fields,
            now=now,
        )

    async def _guarded_delivery(self, run: _EventRun, delivery: dict) -> None:
        """Run one delivery, recording a fault inside Naota itself rather than raising it.

        Once its dispatch is on record the delivery may have acted, so the owner decides
        (unknown); before that nothing went out, so it is tried again soon within its deadline.
        The other deliveries go on under the heartbeat either way.
        """
        try:
            await self._run_delivery(run, delivery)
        except Exception as e:
            aid, name = delivery['action_id'], type(e).__name__
            _log(f'{run.eid}/{aid} crashed: {name}: {e}')
            if aid in run.sent:
                state = ('unknown', f'internal error while it ran ({name}): it may have acted', 0.0)
            elif _past_deadline(delivery, run.now):
                state = ('failed', f'not sent: internal error ({name}) until the deadline', 0.0)
            else:
                state = ('retry', f'not sent yet: internal error ({name})', run.now + 60)
            with suppress(Exception):
                await self._close_delivery(run, aid, *state)

    async def _close_delivery(
        self, run: _EventRun, aid: str, status: str, detail: str, nxt: float = 0.0
    ):
        await asyncio.to_thread(
            run.st.branch_finish, run.eid, run.fence, aid, status, detail, None, '', nxt
        )

    async def _plugin_gate(self, run: _EventRun, action: dict, delivery: dict, ctx: dict):
        """Checks before a plugin call: (handler info, a closing (state, detail, next) or None)."""
        found = await asyncio.to_thread(
            self._plugin_handler, run.brain, action['plugin'], action['handler']
        )
        refusal = webhook_actions.plugin_precheck(action, found, run.level, ctx)
        if refusal:
            closing = (refusal.status, refusal.detail, 0.0)
        elif webhook_actions.plugin_busy(delivery['delivery_id']):
            closing = self._still_running(delivery, run.now)
        elif not webhook_actions.plugin_slot_free(action['plugin'], found):
            # Not its turn (this plugin or every plugin is busy): no attempt is spent, but the
            # wait ends at the deadline, where it fails (never sent) and the owner is told;
            # hanging calls must never hold deliveries forever out of sight.
            closing = self._slot_wait(delivery, run.now)
        else:
            closing = None
        return found, closing

    @staticmethod
    def _still_running(delivery: dict, now: float) -> tuple:
        if _past_deadline(delivery, now):
            # The earlier call never came back and the deadline is over: tell the owner rather
            # than wait in silence. That call may still end and act, so unknown, never resent.
            return (
                'unknown',
                "the plugin's earlier call of this delivery never returned "
                'before the deadline: check the plugin, then Retry or Mark done',
                0.0,
            )
        return 'retry', 'not sent: the previous call of this delivery is still running', now + 60

    @staticmethod
    def _slot_wait(delivery: dict, now: float) -> tuple:
        if not _past_deadline(delivery, now):
            return 'retry', 'not sent yet: plugin handlers are busy', now + 30
        return (
            'failed',
            "not sent: the plugin's earlier calls kept hanging until the "
            'deadline (check the plugin, then Retry)',
            0.0,
        )

    async def _with_secrets(self, run: _EventRun, action: dict) -> dict:
        aid = action['id']

        def resolve_all() -> dict:
            return {
                name: self._secret(ref, f'{run.hid}/a/{aid}/{name}')
                for name, ref in action['headers'].items()
            }

        return dict(action, headers=await asyncio.to_thread(resolve_all))

    async def _execute(self, run: _EventRun, action: dict, ctx: dict, found, args, held):
        kind, deps = action['kind'], self.deps
        try:
            if kind in ('http', 'apps_script'):
                send = (
                    webhook_actions.run_http if kind == 'http' else webhook_actions.run_apps_script
                )
                return await send(action, ctx, deps.http_transport, deps.resolve)
            if kind == 'tool':
                return await webhook_actions.run_tool(action, ctx, deps.call_tool, run.level, args)
            return await webhook_actions.run_plugin(
                action, ctx, found, run.level, reserved=bool(held)
            )
        except Exception as e:
            return webhook_actions.Outcome('unknown', _fault(e)[:300], maybe_acted=True)

    @staticmethod
    def _hide_secrets(outcome, action: dict) -> None:
        """Mask header values a receiver may have echoed into the detail or the receipt."""
        headers = (action.get('headers') or {}).values()
        secrets_used = [v for v in headers if isinstance(v, str) and len(v) >= 4]
        if secrets_used:

            def masked(text) -> str:
                text = str(text or '')
                for secret in secrets_used:
                    text = text.replace(secret, _MASK)
                return text

            outcome.detail = masked(outcome.detail)
            receipt = json.dumps(outcome.receipt, ensure_ascii=False, default=str)
            outcome.receipt = json.loads(masked(receipt))

    async def _record_breaker(
        self, run: _EventRun, aid: str, target: str, status: str, detail: str
    ):
        succeeded = status in ('completed', 'accepted')
        try:
            change = ''
            if target and (succeeded or status in ('retry', 'unknown')):
                change = await asyncio.to_thread(run.st.breaker_record, '*', target, succeeded)
            if change == 'opened':
                await self._breaker_notice(run.cur, aid, detail)
        except Exception as e:
            _log(f'breaker {run.hid}/{aid}: {_fault(e)}')

    async def _budget_refusal(self, run: _EventRun, kind: str, found) -> tuple | None:
        """Brain folder and AI budget checks of a delivery that calls a model."""
        if kind == 'ai' and self.deps.brain_exists and not self.deps.brain_exists(run.brain):
            return 'blocked', "the webhook's brain folder no longer exists"
        if not (kind == 'ai' or (kind == 'plugin' and bool((found or {}).get('ai')))):
            return None
        free_at = await self._ai_wait(run.cur, run.hid)
        if free_at == float('inf'):
            return 'blocked', 'the AI budget of this webhook is 0: raise it to run AI actions'
        # Spec 7: an engine held back by its quota WAITS; that is neither an attempt nor a call.
        return ('retry', 'waiting for the AI budget (runs per hour)', free_at) if free_at else None

    async def _run_delivery(self, run: _EventRun, delivery: dict) -> None:
        st, eid, fence = run.st, run.eid, run.fence
        action = run.by_action.get(delivery['action_id'])
        action = action or {'id': delivery['action_id'], 'kind': delivery['kind']}
        aid, kind = action['id'], action['kind']
        close = partial(self._close_delivery, run, aid)
        if kind == 'ai':
            moved = not run.current_has_ai
        else:
            moved = not webhook_actions.same_target(action, run.current.get(aid))
        if moved:
            # Never sent to another target than the one the event arrived for (its secrets
            # belong there); "Process again" sends it with today's setup after a preview.
            return await close(
                'cancelled',
                'action removed or changed since the event arrived: use Process '
                'again with the current setup to send it there',
            )
        header_values = (action.get('headers') or {}).values()
        if _MASK in [v for v in header_values if isinstance(v, str)]:
            return await close(
                'blocked', 'a header secret of this action is missing: enter it again'
            )
        ctx = dict(
            run.base,
            action_id=aid,
            delivery_id=delivery['delivery_id'],
            attempt=int(delivery.get('tries') or 0) + 1,
        )
        found, closing = None, None
        if kind == 'plugin':
            found, closing = await self._plugin_gate(run, action, delivery, ctx)
        elif kind != 'ai':
            reason = webhook_actions.level_ok(action, run.level)
            closing = ('blocked', reason) if reason else None
        if closing:
            return await close(*closing)
        approval = action.get('approve') or (run.current.get(aid) or {}).get('approve')
        if approval and not float(delivery.get('approved_at') or 0):
            await close('approval', 'waiting for your approval')
            await self._approval_notice(run.cur, eid, [aid])
            return
        if action.get('headers'):
            try:
                action = await self._with_secrets(run, action)
            except Exception as e:
                return await close(
                    'blocked',
                    f'a header secret is not available ({type(e).__name__}): enter it again',
                )
        try:
            args = webhook_actions.tool_args(action, ctx) if kind == 'tool' else None
        except webhook_rules.TemplateError as e:
            return await close('failed', f'not sent: {e}')
        calls_model = kind == 'ai' or (kind == 'plugin' and bool((found or {}).get('ai')))
        closing = await self._budget_refusal(run, kind, found)
        if closing:
            return await close(*closing)
        target = '' if kind == 'ai' else webhook_actions.target_key(action)
        paused_until = target and await asyncio.to_thread(st.breaker_open_until, '*', target)
        if paused_until:
            return await close(
                'retry', 'paused: this receiver failed several times in a row', paused_until
            )
        repeat_safe = webhook_actions.retry_safe(action) or (
            kind == 'plugin' and bool((found or {}).get('idempotent'))
        )
        # The slot is taken together with the check, so a delivery that lost the race for the
        # last slot waits like the others (no attempt spent) rather than being sent and refused.
        held = webhook_actions.plugin_reserve(action['plugin'], found) if kind == 'plugin' else None
        if held is False:
            return await close(*self._slot_wait(delivery, run.now))
        dispatched = False
        try:
            dispatched = await asyncio.to_thread(
                st.branch_dispatch,
                eid,
                fence,
                aid,
                self.worker_id,
                repeat_safe,
                webhook_actions.request_fingerprint(action, ctx),
                calls_model,
            )
        finally:
            if held and not dispatched:
                webhook_actions.plugin_unreserve(action['plugin'])
        if not dispatched:
            return
        run.sent.add(aid)
        if kind == 'ai':
            await self._finish_ai_delivery(run, aid, delivery)
        else:
            await self._finish_sent(run, action, delivery, ctx, found, args, held, target)

    async def _finish_sent(self, run, action, delivery, ctx, found, args, held, target) -> None:
        aid, kind = action['id'], action['kind']
        outcome = await self._execute(run, action, ctx, found, args, held)
        webhook_store._crash('after_dispatch')
        self._hide_secrets(outcome, action)
        status, next_at = outcome.status, 0.0
        if status == 'retry':
            tries = int(delivery.get('tries') or 0) + 1
            deadline = float(delivery.get('deadline') or 0)
            next_at = self._backoff(tries, run.snap, outcome.retry_after, deadline, self.clock())
            if not next_at:
                # No attempts or time left. A sure "not done" ends as failed; a send that may
                # have acted goes to the owner as unknown.
                status = 'unknown' if outcome.maybe_acted is not False else 'failed'
                outcome.detail = f'{outcome.detail} (gave up after {tries} attempts)'
        # A tool's answer is the run's result in the log, the way an AI reply is.
        answered = kind == 'tool' and status == 'completed'
        said = str(outcome.receipt.get('result') or '') if answered else ''
        await self._branch_finish(
            run.st,
            run.eid,
            run.fence,
            aid,
            status,
            outcome.detail,
            outcome.receipt,
            said,
            next_at,
            http_status=outcome.http_status,
            maybe_acted=outcome.maybe_acted,
        )
        await self._record_breaker(run, aid, target, status, outcome.detail)

    async def _finish_ai_delivery(self, run: _EventRun, aid: str, delivery: dict) -> None:
        status, detail, result = await self._run_ai(
            run.hook,
            run.brain,
            run.level,
            run.body,
            run.content_type,
            run.base,
            run.fields,
            delivery,
        )
        failed = status == 'failed'
        run.ai_out.update(result=result, error=detail if failed else '', ran=True)
        webhook_store._crash('after_dispatch')
        # A failed AI run may already have used tools (a timeout halfway through a turn at level
        # full, say), so it counts as "maybe acted": deleting the event must never free the order
        # for a second run.
        await self._branch_finish(
            run.st,
            run.eid,
            run.fence,
            aid,
            status,
            detail,
            {},
            result,
            maybe_acted=True if failed else None,
        )

    async def _incident_triage(self, run: _EventRun, rows: list, actions: list) -> None:
        # Incident triage may call a model: only after an AI action failed, only when the hook
        # turned it on, and it is counted in the same AI ledger (spec 12).
        with suppress(Exception):
            await asyncio.to_thread(run.st.ai_record, run.hid, run.eid)
            _, error = self._event_text(rows, actions, run.ai_out)
            self.deps.incident_hook(
                'webhook',
                run.hid,
                brain=run.brain,
                title=str(run.cur.get('name') or ''),
                error=run.ai_out['error'] or error,
                request=str(run.hook.get('text') or run.hook.get('workflow') or ''),
            )

    async def _conclude_event(self, run: _EventRun, actions: list) -> None:
        st, eid, fence, hid = run.st, run.eid, run.fence, run.hid
        final, _ = await _store_retry(
            f'{eid} settle', self._settle, st, eid, fence, actions, run.ai_out
        )
        if final == 'queued':
            self._kick()
            return
        if not final:
            _log(f'{eid}: the event was taken over; delivery outcomes are kept on the deliveries')
            return
        rows = await asyncio.to_thread(st.branches, eid)
        ai_failed = bool(run.ai_out.get('ran')) and any(
            r['kind'] == 'ai' and r['status'] == 'failed' for r in rows
        )
        if ai_failed and self.deps.incident_hook and self._ai_triage(run.cur):
            await self._incident_triage(run, rows, actions)
        await asyncio.to_thread(st.hook_ran, hid, final)
        if final in ('silent', 'cancelled'):
            await asyncio.to_thread(st.mark_notified, eid, fence)
            return
        stored = await asyncio.to_thread(st.get, eid)
        fallback = {'id': eid, 'hook_id': hid, 'status': final}
        await self._notify(dict(stored or fallback, fence=fence))

    def _settle(self, st, eid, fence, actions, ai_out):
        return st.settle(eid, fence, lambda rows: self._event_text(rows, actions, ai_out))

    @staticmethod
    def _ai_triage(h: dict) -> bool:
        """Whether a failed AI run may start model triage of the incident (spec 12).

        `ai_triage` decides once it is set. Hooks older than the setting keep the earlier
        behaviour (on) until the owner turns it off; new hooks begin with it off.
        """
        flag = h.get('ai_triage')
        return bool(h.get('legacy') if flag is None else flag)

    async def _run_ai(
        self,
        hook: dict,
        brain: str,
        level: str,
        body: bytes,
        ct: str,
        base: dict,
        fields: dict,
        b: dict,
    ) -> tuple:
        """Run the hook's task or workflow, the one delivery that calls a model.

        The prompt carries the event and delivery ids (spec 8.4), so the run can be traced back
        from the workflow history. Returns (status, detail, result).
        """
        from webhook_triggers import _is_silent, event_prompt, payload_text

        ids = {'event': base['event_id'], 'delivery': b.get('delivery_id', '')}
        prompt = event_prompt(
            hook, payload_text(body, ct, compact=True), base['received_at'], fields, ids=ids
        )
        reply, problem, asks_owner = await self._call_engine(hook, brain, prompt, level)
        if problem and not reply:
            return 'failed', str(problem)[:1000], ''
        if problem and not asks_owner:
            # Output that comes with an error is not "done" (spec 15, AI row): the owner judges.
            return 'unknown', f'partial result with an error: {str(problem)[:600]}', reply
        if asks_owner:
            return 'waiting', '', reply
        return ('silent' if _is_silent(reply) else 'completed'), '', reply

    async def _call_engine(self, hook: dict, brain: str, prompt: str, level: str) -> tuple:
        """(reply, error, owner input needed) from the hook's workflow or its plain task run."""
        asks_owner = False
        try:
            if hook.get('target') == 'workflow':
                flow = hook.get('workflow', '')
                reply, problem, asks_owner = await self.deps.run_workflow(
                    brain, flow, prompt, level
                )
            else:
                reply, problem = await self.deps.run_task(brain, prompt, level)
        except Exception as e:
            return '', _fault(e), False
        return reply, problem, asks_owner

    async def _branch_finish(
        self,
        st,
        eid,
        fence,
        aid,
        status,
        detail,
        receipt,
        result,
        next_at=0.0,
        http_status=0,
        maybe_acted=None,
    ) -> None:
        """Save a delivery's outcome, retrying store faults; after a lost lease branch_late keeps
        it anyway."""
        outcome = (status, detail, receipt, result)

        def record() -> None:
            if not st.branch_finish(
                eid, fence, aid, *outcome, next_at, None, http_status, maybe_acted
            ):
                st.branch_late(eid, aid, *outcome)

        await _store_retry(f'{eid}/{aid} delivery finish', record)

    @staticmethod
    def _event_text(rows: list, actions: list, ai_out: dict) -> tuple:
        """(result, error) of the whole event, for the log and the notice.

        A single AI delivery, or a single tool that answered, reads exactly as before.
        """
        if len(rows) == 1 and (rows[0]['kind'] == 'ai' or rows[0].get('result')):
            alone = rows[0]
            trouble = alone['status'] in _TROUBLE
            return str(alone.get('result') or ''), str(alone.get('detail') or '') if trouble else ''
        fine, broken = [], []
        for r in rows:
            note = str(r.get('detail') or '').strip()
            line = f'{r["action_id"]}: {webhook_store.spec_delivery_state(r["status"])}'
            line += f' ({note[:160]})' if note else ''
            (broken if r['status'] in _TROUBLE else fine).append(line)
            if r['kind'] == 'ai' and r.get('result') and r['status'] != 'silent':
                fine.append(str(r['result'])[:1500])
        return '\n'.join(fine), '\n'.join(broken)

    def _plugin_handler(self, brain: str, slug: str, name: str) -> dict | None:
        lookup = self.deps.plugin_handler
        try:
            return lookup(brain, slug, name) if lookup else None
        except Exception as e:
            _log(f'plugin handler lookup {slug}/{name} failed: {_fault(e)}')
            return None

    # ------------------------------------------------------------- notices (durable outbox only)

    async def _send_notice(self, item: dict) -> tuple:
        """(ok, error) of handing one outbox item to the channel."""
        try:
            answer = await self.deps.send(
                item['chat_id'],
                item['text'],
                viec=webhook_store._loads(item['viec'], {}),
                web=item['web'],
                brain=item['brain'] or 'brain',
                dedup=item['dkey'],
            )
            if not (isinstance(answer, tuple) and answer and not answer[0]):
                return True, ''
            return False, str(answer[1]) if len(answer) > 1 else 'not delivered'
        except Exception as e:
            return False, _fault(e)

    async def deliver_notifications(self) -> int:
        st = self.store()
        sent = 0
        for item in await asyncio.to_thread(st.notify_due, self.clock()):
            ok, error = await self._send_notice(item)
            await asyncio.to_thread(st.notify_result, item['id'], ok, error, self.clock())
            sent += ok
        return sent

    async def _enqueue(self, dkey, kind, text, h, eid='', mark=None, status='', web=None) -> None:
        if web is None:
            web = text[2:] if text.startswith('⚠ ') else text
        hook_id = str(h.get('id') or '')
        card = {
            'kind': 'webhook',
            'status': status or kind,
            'title': str(h.get('name') or '')[:160],
            'id': hook_id,
        }
        await asyncio.to_thread(
            self.store().notify_enqueue,
            dkey,
            kind,
            text,
            hook_id=hook_id,
            event_id=eid,
            chat_id=h.get('chat_id', ''),
            brain=h.get('brain') or 'brain',
            web=web,
            viec=card,
            mark_event=mark,
        )

    @staticmethod
    def _approval_text(name, listed: str) -> str:
        return localefmt.chu(
            f'Webhook "{name}" cần bạn duyệt trước khi chạy: {listed}. Mở nhật ký webhook, bấm '
            'Chi tiết rồi Duyệt hoặc Từ chối.',
            f'Webhook "{name}" needs your approval before it runs: {listed}. Open the webhook log, '
            'press Details, then Approve or Reject.',
        )

    @staticmethod
    def _silenced(h: dict) -> bool:
        return (h.get('notify') or 'all') == 'none'

    async def _approval_notice(self, h: dict, eid: str, aids: list) -> None:
        if self._silenced(h):
            return
        text = self._approval_text(h.get('name') or h.get('id'), ', '.join(aids))
        try:
            dkey = 'wha:' + eid + ':' + ','.join(sorted(aids))
            await self._enqueue(dkey, 'approval', text, h, eid, status='waiting')
            await self.deliver_notifications()
        except Exception as e:
            _log(f'approval notice failed: {_fault(e)}')

    async def _breaker_notice(self, h: dict, aid: str, detail: str) -> None:
        """Tell the owner once per opening that a receiver is paused (plain text, every mode but
        none)."""
        if self._silenced(h):
            return
        name, fails, last = h.get('name') or h.get('id'), webhook_store.BREAKER_FAILS, detail[:200]
        text = localefmt.chu(
            f'⚠ Webhook "{name}": nơi nhận "{aid}" lỗi {fails} lần liền nên '
            f'Naota tạm ngừng gửi tới đó một lúc rồi thử lại. Lỗi cuối: {last}',
            f'⚠ Webhook "{name}": receiver "{aid}" failed {fails} times in a '
            f'row, so Naota pauses sending there for a while, then tries again. Last error: {last}',
        )
        slot = int(self.clock() // 600)  # one notice per receiver per ten minutes at most
        await self._enqueue(f'whb:{h.get("id")}:{aid}:{slot}', 'breaker', text, h, status='failed')
        await self.deliver_notifications()

    @staticmethod
    def _known_signatures(state: dict) -> dict:
        if state.get('sigs'):
            known = state['sigs']
        else:
            known = {state['sig']: state.get('told_at') or 0} if state.get('sig') else {}
        return {sig: float(at) for sig, at in known.items()}

    def _incident(self, h: dict, ev: dict, prefix: str = 'inc', defer: bool = False) -> tuple:
        """errors_only grouping (spec 12): (send?, text suffix).

        A failure that repeats an open one (same action, same kind of error) is not reported
        again before INCIDENT_REPEAT_S; a different failure is. The "qinc" prefix keeps
        quarantines in an incident of their own, which a good run does not close. With `defer` a
        send hands back the new state as a third item instead of saving it, and the caller saves
        it only once the notice is queued: a crash in between must never mark as told a notice
        that was never sent.
        """
        st = self.store()
        parts = sorted(
            f'{b["action_id"]}:{b["status"]}:{_failure_kind(b.get("detail"))}'
            for b in ev.get('branches') or []
            if b.get('status') in _TROUBLE
        )
        signature = ','.join(parts) or f'event:{ev.get("status")}:{_failure_kind(ev.get("error"))}'
        key = f'{prefix}:{h.get("id")}'
        state = webhook_store._loads(st.meta_get(key), {})
        now = self.clock()
        # Every open kind is remembered, so two errors taking turns are not each re-reported.
        told = self._known_signatures(state)
        # count: failures over the whole incident (the recovery notice uses it); untold: since
        # the last notice that went out.
        total = int(state.get('count') or 0) + 1
        quiet = int(state.get('untold') or 0)
        last_told = told.get(signature)
        if last_told is not None and now - last_told < INCIDENT_REPEAT_S:
            state.update(count=total, sigs=told, sig=signature, untold=quiet + 1)
            st.meta_set(key, json.dumps(state))
            return False, ''
        told[signature] = now
        fresh = json.dumps(
            {
                'sig': signature,
                'sigs': dict(sorted(told.items(), key=lambda item: item[1])[-20:]),
                'count': total,
                'untold': 0,
                'since': state.get('since') or now,
                'told_at': now,
            }
        )
        suffix = (
            localefmt.chu(
                f' (thêm {quiet} lần lỗi không báo riêng từ lần báo trước)',
                f' ({quiet} more failures since the last notice)',
            )
            if quiet > 0
            else ''
        )
        if not defer:
            st.meta_set(key, fresh)
            return True, suffix
        return True, suffix, (key, fresh)

    async def _notify(self, ev: dict) -> None:
        """Settle one hook's notices one at a time in this process, then flush the outbox.

        Reading the incident state, queuing the notice and saving the state all happen under the
        hook's lock, so two events failing together make one notice, not two.
        """
        locks = vars(self).setdefault('_notify_locks', {})
        async with locks.setdefault(str(ev.get('hook_id') or ''), asyncio.Lock()):
            await self._notify_one(ev)
        # Sending goes over the network: never under the lock, or the pump would wait behind it.
        await self.deliver_notifications()

    async def _notify_quarantine(self, st, h: dict, ev: dict, name, mark, fence) -> None:
        """Quarantines are reported in every mode but none and the digest, always grouped by hook
        and kind of reason: a broken rule on a busy shop makes one notice, not one per event
        (spec 12)."""
        hid = str(ev.get('hook_id') or '')
        quiet = (h.get('notify') or 'all') in ('none', 'daily_digest')
        send, suffix, *pending_state = (
            (False, '') if quiet else await asyncio.to_thread(self._incident, h, ev, 'qinc', True)
        )
        if not send:
            return await self._mark_told(st, ev, fence)
        reason = str(ev.get('error') or '')[:200]
        text = (
            localefmt.chu(
                f'⚠ Webhook "{name}": sự kiện bị cách ly vì quy tắc không đọc được ('
                f'{reason}). Nội dung được giữ lại. Sửa quy tắc rồi bấm Chạy lại với '
                'cấu hình hiện tại, hoặc Xoá nếu không cần.',
                f'⚠ Webhook "{name}": events are quarantined because the rules could not read '
                f'them ({reason}). Their bodies are kept. Fix the rules, then press '
                'Process again with the current setup, or Delete them if not needed.',
            )
            + suffix
        )
        await self._enqueue(
            f'wh:{hid}:{ev["id"]}:{fence}', 'event', text, h, ev['id'], mark, 'invalid'
        )
        if pending_state:
            await asyncio.to_thread(st.meta_set, *pending_state[0])

    async def _notify_recovery(self, st, h: dict, ev: dict, name, mark) -> bool:
        """errors_only: a run went well after an incident. Say so once and drop the incident."""
        hid = str(ev.get('hook_id') or '')
        incident = webhook_store._loads(await asyncio.to_thread(st.meta_get, f'inc:{hid}'), {})
        if incident.get('sig'):
            await asyncio.to_thread(st.meta_del, f'inc:{hid}')
            failures = incident.get('count', 1)
            text = localefmt.chu(
                f'Webhook "{name}" đã chạy bình thường trở lại sau {failures} lần lỗi.',
                f'Webhook "{name}" runs normally again after {failures} failures.',
            )
            dkey = f'whr:{hid}:{ev["id"]}'
            await self._enqueue(dkey, 'recovered', text, h, ev['id'], mark, 'done')
            return True
        return False

    @staticmethod
    def _failed_text(ev: dict, name, error: str, suffix: str) -> str:
        some_ok = any(b.get('status') in webhook_store.BRANCH_OK for b in ev.get('branches') or [])
        if some_ok:
            head = localefmt.chu(
                f'⚠ Webhook "{name}" chạy được một phần, phần lỗi: ',
                f'⚠ Webhook "{name}" partly ran, failed part: ',
            )
        else:
            head = localefmt.chu(
                f'⚠ Webhook "{name}" chưa chạy được: ', f'⚠ Webhook "{name}" could not run: '
            )
        return head + error + suffix

    @staticmethod
    def _blocked_text(name, error: str) -> str:
        lead = localefmt.chu(
            f'⚠ Webhook "{name}" đang chờ bạn sửa cấu hình (khoá, quyền hoặc plugin): ',
            f'⚠ Webhook "{name}" waits for you to fix its configuration (key, permission or plugin): ',
        )
        tail = localefmt.chu(
            ' Sửa trong webhook thì nó tự chạy lại; sửa ở bên ngoài (bật plugin, đổi khoá ở nơi '
            'nhận) thì bấm Chạy lại mọi sự kiện bị chặn.',
            ' A fix in the webhook runs it again by itself; after a fix outside '
            '(plugin switched on, key changed at the receiver) press Retry all blocked.',
        )
        return lead + error + tail

    @staticmethod
    def _unknown_text(ev: dict, name, error: str, approvals: list) -> str:
        text = localefmt.chu(
            f'⚠ Webhook "{name}": không rõ việc đã chạy xong chưa (máy dừng giữa chừng hoặc bên '
            'nhận không xác nhận). Kiểm tra bên ngoài rồi bấm Chạy lại hoặc Đã xong trong nhật ký '
            'webhook.',
            f'⚠ Webhook "{name}": not known whether the run finished (the server stopped mid-run '
            'or a receiver did not confirm). Check outside, then press Retry or Mark done in the '
            'webhook log.',
        )
        if ev.get('error'):
            text += '\n' + error
        if approvals:
            listed = ', '.join(approvals)
            text += localefmt.chu(
                f'\nCũng đang chờ bạn duyệt: {listed}.',
                f'\nAlso waiting for your approval: {listed}.',
            )
        return text

    @staticmethod
    def _event_notice_text(ev: dict, status: str, name, approvals: list, suffix: str) -> str:
        error = str(ev.get('error') or '')[:300]
        if status in ('failed', 'dead'):
            return WebhookWorker._failed_text(ev, name, error, suffix)
        if status == 'waiting' and approvals:
            return WebhookWorker._approval_text(name, ', '.join(approvals))
        if status == 'blocked':
            return WebhookWorker._blocked_text(name, error)
        if status == 'unknown':
            return WebhookWorker._unknown_text(ev, name, error, approvals)
        return str(ev.get('result') or '').strip() or localefmt.chu(
            'Webhook đã chạy nhưng không trả về nội dung.', 'The webhook ran but returned nothing.'
        )

    @staticmethod
    async def _mark_told(st, ev: dict, fence) -> None:
        """End the event's duty to notify without sending anything."""
        await asyncio.to_thread(st.mark_notified, ev['id'], fence)

    @staticmethod
    def _stays_quiet(mode: str, status: str) -> bool:
        needs_owner = status in ('unknown', 'waiting', 'blocked')
        if mode == 'errors_only':
            return status not in ('failed', 'dead') and not needs_owner
        return mode == 'none' or (mode == 'daily_digest' and not needs_owner)

    async def _notify_one(self, ev: dict) -> None:
        """Queue the owner's notice of a finished event as the hook's mode asks (spec 12).

        The dedup key names the ATTEMPT (fence): queuing again after a crash reuses it, while the
        outcome of an owner's Retry gets a fresh one.
        """
        st = self.store()
        hid = str(ev.get('hook_id') or '')
        h = await asyncio.to_thread(self._find_hook, hid) or {}
        status = str(ev.get('status') or '')
        fence = int(ev['fence']) if ev.get('fence') is not None else None
        mark = (ev['id'], fence)
        if not h or status in ('silent', 'cancelled'):
            return await self._mark_told(st, ev, fence)
        name = h.get('name') or hid
        if status == 'invalid':
            return await self._notify_quarantine(st, h, ev, name, mark, fence)
        mode = h.get('notify') or 'all'
        if self._stays_quiet(mode, status):
            recovered = mode == 'errors_only' and status == 'done'
            if recovered and await self._notify_recovery(st, h, ev, name, mark):
                return None
            return await self._mark_told(st, ev, fence)
        suffix, pending_state = '', []
        if mode == 'errors_only' and status in ('failed', 'dead', 'blocked', 'unknown'):
            # Repeated failures, blocks and unclear results of one hook make one incident, told
            # again only when it changes or after INCIDENT_REPEAT_S (spec 12). Approvals stay one
            # notice per event, since each asks for a decision.
            send, suffix, *pending_state = await asyncio.to_thread(
                self._incident, h, ev, 'inc', True
            )
            if not send:
                return await self._mark_told(st, ev, fence)
        approvals = sorted(
            b['action_id'] for b in ev.get('branches') or [] if b.get('status') == 'approval'
        )
        text = self._event_notice_text(ev, status, name, approvals, suffix)
        asks = status == 'waiting' and approvals
        dkey = f'wha:{ev["id"]}:{",".join(approvals)}' if asks else f'wh:{hid}:{ev["id"]}:{fence}'
        await self._enqueue(dkey, 'event', text, h, ev['id'], mark, status)
        if pending_state:
            await asyncio.to_thread(st.meta_set, *pending_state[0])

    @staticmethod
    def _digest_text(name, hours: int, counts: dict) -> str:
        def tally(*states) -> int:
            return sum(counts.get(k, 0) for k in states)

        finished = tally('done', 'silent')
        troubled = tally('failed', 'dead', 'unknown', 'blocked')
        skipped = tally('filtered', 'invalid', 'duplicate')
        waiting, partly = tally('waiting'), tally('partial_failed')
        if hours > 25:
            span_vi = f'{hours} giờ qua (từ bản tóm tắt trước)'
            span_en = f'the last {hours} hours (since the last digest)'
        else:
            span_vi, span_en = '24 giờ qua', 'the last 24 hours'
        return localefmt.chu(
            f'Webhook "{name}" trong {span_vi}: {finished} lần chạy xong, {troubled} lần lỗi hoặc '
            f'chưa rõ ({partly} chạy được một phần), {waiting} đang chờ bạn, {skipped} sự '
            'kiện bị lọc, trùng hoặc cách ly.',
            f'Webhook "{name}" in {span_en}: {finished} runs done, {troubled} failed or '
            f'unknown ({partly} partly), {waiting} waiting for you, {skipped} events '
            'filtered, duplicate or quarantined.',
        )

    async def _digest_one(self, st, h: dict, now: float, today: str) -> int:
        """Queue one hook's digest for today when it is due and something happened; 1 if
        queued."""
        hook_id = h['id']
        day_key, cursor_key = f'digest_day:{hook_id}', f'digest_at:{hook_id}'
        if await asyncio.to_thread(st.meta_get, day_key) == today:
            return 0
        # Begin at the previous digest's cursor, so days the server was off end up in one
        # catch-up digest (spec 12: at most one per period), no more than a week back; the first
        # digest covers the last day.
        cut = float(await asyncio.to_thread(st.meta_get, cursor_key) or 0)
        start = max(cut, now - 7 * 86400) if cut else now - 86400
        span_h = max(1, int(round((now - start) / 3600)))
        counts = await asyncio.to_thread(st.finished_counts, hook_id, start, now)
        busy = any(counts.get(k, 0) for k in _DIGEST_STATES)
        if busy:
            text = self._digest_text(h.get('name') or hook_id, span_h, counts)
            await self._enqueue(f'whd:{hook_id}:{today}', 'digest', text, h, status='digest')
        await asyncio.to_thread(st.meta_set, day_key, today)
        await asyncio.to_thread(st.meta_set, cursor_key, str(now))
        return 1 if busy else 0

    async def _digest(self, now: float | None = None) -> int:
        """`daily_digest` mode: one plain message of counts per hook and day.

        Sent once a day after DIGEST_HOUR in the hook's time zone (`digest_timezone`, else the
        owner's), made of counts only (no model). The outbox key `whd:<hook>:<day>` keeps a
        restart from sending more than one per period.
        """
        moment = self.clock() if now is None else now
        store = self.store()
        hooks = await asyncio.to_thread(store.hooks_all)
        queued = 0
        for h in hooks:
            if (h.get('notify') or 'all') == 'daily_digest':
                queued += await self._digest_if_due(store, h, moment)
        if queued:
            await self.deliver_notifications()
        return queued

    async def _digest_if_due(self, st, h: dict, now: float) -> int:
        import webhook_triggers

        local_now = webhook_triggers._local(now, h.get('digest_timezone'))
        if local_now.hour < DIGEST_HOUR:
            return 0
        try:
            return await self._digest_one(st, h, now, local_now.strftime('%Y-%m-%d'))
        except Exception as e:
            _log(f'digest of {h["id"]} failed: {_fault(e)}')
            return 0
