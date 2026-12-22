"""The host side of a native Claude run: it owns the preflight and the query and records them.

Authority comes from the existing M0 checks; this module only re-asks them at every step.
What the release registry proves is limited to the declared source, runtime and import bytes,
and the native image and lifetime owners report what they observed. None of those records says
which page was loaded, that the provider accepted the request, or that the model understood it.
"""

from __future__ import annotations

import asyncio, hashlib, inspect, secrets, subprocess, tempfile, time
from contextlib import aclosing, closing, nullcontext
from pathlib import Path

# Store and size limit first, then the native protocol pieces this boundary drives.
import improvement_store as IM
from improvement_blobs import MAX_ASSET_BYTES
from improvement_native_decisions import NativeImageDecisionStore, attempt_scope
from improvement_native_protocol import _digest, _fields, _parse, _canonical
from improvement_native_release import qualified_launch
# The guardian session and worker launch, plus the scrubbed environment handed to the worker.
from improvement_native_transport import GuardianSessionV2, execute_worker_v2
from improvement_sandbox import worker_environment

# Scratch folders whose guardian never confirmed it closed. Deleting them could pull files out
# from under a process that may still run, so they are kept referenced here instead.
_KEPT_SCRATCH_DIRS = set()

# Every invocation a native run may ask the host to allow, in order. A preflight only uses the
# first two; a query adds the SDK version probe and the query itself.
_INVOCATION_PURPOSES = ('adapter_version', 'auth_status', 'sdk_version', 'query')
_PREFLIGHT_PURPOSES = _INVOCATION_PURPOSES[:2]

# Extra CLI arguments of each probe invocation (everything but the query).
_PROBE_ARGS = {
    'adapter_version': ('--version',),
    'auth_status': ('auth', 'status', '--json'),
    'sdk_version': ('-v',),
}

# The Windows creation flags the guardian must report for every launch it performed.
_LAUNCH_FLAGS = 0x08000006

_DISPATCH_FIELDS = frozenset(
    (
        'version',
        'purpose',
        'basis',
        'argument_consistency',
        'environment_hash',
        'source_policy_hash',
    )
)

_QUERY_ARGUMENT_FIELDS = frozenset(
    (
        'version',
        'verdict',
        'basis',
        'model',
        'reasoning',
        'prompt_hash',
        'tools',
        'argv_hash',
        'command_line_hash',
        'cli_path_hash',
        'cwd_hash',
        'settings_hash',
        'mcp_config_hash',
        'expected_hash',
        'creationflags',
        'coverage',
        'tool_policy',
    )
)

# What a query dispatch can never vouch for; each must be reported as unknown.
_UNPROVEN_AREAS = ('os_boundary', 'image', 'provider_acceptance', 'internal_reasoning')

_FIXTURE_TOOL = 'mcp__fixture__fixture_read'
_SKILL_TOOL = 'mcp__skill__skill_asset_read'

# Folders a preflight workspace must point each variable at, relative to its scratch folder.
_PREFLIGHT_WORKSPACE = {
    'TEMP': 'tmp',
    'TMP': 'tmp',
    'NAOTA_STATE_DIR': 'host-state',
    'BRAINS_DIR': 'empty-brains',
    'OBSIDIAN_VAULT_PATH': 'empty-vault',
    'BRAIN_PATH': 'empty-brain',
    'SOURCES_PATH': 'empty-sources',
}


def _text_digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


async def _await_owned(coroutine):
    """Run `coroutine` as a task the caller cannot abandon halfway: if the caller is cancelled,
    the task still finishes first, and the cancellation is raised afterwards."""
    from improvement_claude import _settled_owned

    outcomes, interruption = await _settled_owned(
        asyncio.gather(asyncio.create_task(coroutine), return_exceptions=True)
    )
    outcome = outcomes[0]
    if isinstance(outcome, BaseException):
        raise outcome
    if interruption is not None:
        raise interruption
    return outcome


async def _settle(awaitable):
    """(result, None) once `awaitable` finishes, or (None, error) for any BaseException it raised."""
    try:
        return await awaitable, None
    except BaseException as failure:
        return None, failure


async def _failure_of(awaitable):
    """Await `awaitable` and hand back what it raised, or None."""
    return (await _settle(awaitable))[1]


def _fresh_invocations(purposes):
    return [{'purpose': purpose, 'nonce': secrets.token_hex(32)} for purpose in purposes]


def _query_tools(tool_policy):
    tools = [_FIXTURE_TOOL]
    if tool_policy == 'pinned_skill':
        tools.append(_SKILL_TOOL)
    return tools


def _expected_environment(purpose, environment, pin, cwd):
    expected = dict(environment)
    if purpose == 'query':
        # The SDK itself sets these three on top of what the host gives the query process.
        expected.update(
            CLAUDE_CODE_ENTRYPOINT='sdk-py',
            CLAUDE_AGENT_SDK_VERSION=pin['sdk_version'],
            PWD=cwd,
        )
    return expected


def _probe_matches(observed, purpose, pin, cwd):
    """True when a probe launch is exactly the fixed command this host would run."""
    argv = [pin['cli_path'], *_PROBE_ARGS[purpose]]
    wanted = {
        'version': 1,
        'argv_hash': IM._hash(argv),
        'command_line_hash': _text_digest(subprocess.list2cmdline(argv)),
        'cwd_hash': _text_digest(cwd),
        'creationflags': _LAUNCH_FLAGS,
    }
    return _canonical(observed) == _canonical(wanted)


def _query_matches(observed, pin, cwd, query_policy):
    """True when the query launch carries the arguments its policy fixed; raises on bad shape."""
    if query_policy is None:
        raise ValueError('native_parent_query_forbidden')
    _fields(observed, _QUERY_ARGUMENT_FIELDS)
    with_skill = query_policy['tool_policy'] == 'pinned_skill'
    mcp_servers = ('fixture', 'skill') if with_skill else ('fixture',)
    wanted = {
        'version': 2,
        'verdict': 'pass',
        'basis': 'query_argument_consistency',
    }
    for field in ('model', 'reasoning', 'prompt_hash', 'tools', 'tool_policy'):
        wanted[field] = query_policy[field]
    wanted.update(
        cli_path_hash=_text_digest(pin['cli_path']),
        cwd_hash=_text_digest(cwd),
        expected_hash=IM._hash(query_policy),
        settings_hash=IM._hash({'fastMode': False, 'disableAllHooks': True}),
        mcp_config_hash=IM._hash(
            {'mcpServers': {server: {'type': 'sdk', 'name': server} for server in mcp_servers}}
        ),
        creationflags=_LAUNCH_FLAGS,
        coverage=dict.fromkeys(_UNPROVEN_AREAS, 'unknown'),
    )
    if any(_canonical(observed[field]) != _canonical(value) for field, value in wanted.items()):
        return False
    # The guardian hashed these two from the real command line; only their form is checked here.
    _digest(observed['argv_hash'])
    _digest(observed['command_line_hash'])
    return True


def _dispatch(joined, pin, launch_env, cwd, query_policy):
    """Check the guardian's account of a launch against what this host chose to launch.

    Returns None when everything matches and raises otherwise.
    """
    summary, purpose = joined['dispatch'], joined['purpose']
    _fields(summary, _DISPATCH_FIELDS)
    environment_hash = IM._hash(_expected_environment(purpose, launch_env, pin, cwd))
    drifted = (
        summary['version'] != 1
        or summary['basis'] != 'native_argument_consistency'
        or summary['source_policy_hash'] != pin['profile_hash']
        or summary['environment_hash'] != environment_hash
        or joined['image']['comparison']['selected']['sha256'] != pin['cli_hash']
    )
    if not drifted:
        observed = summary['argument_consistency']
        matches = (
            _query_matches(observed, pin, cwd, query_policy)
            if purpose == 'query'
            else _probe_matches(observed, purpose, pin, cwd)
        )
        drifted = not matches
    if drifted:
        raise ValueError('native_parent_dispatch_drift')


def _session_scratch(prefix, root):
    """A scratch folder under `root` that only an explicit cleanup removes."""
    folder = tempfile.TemporaryDirectory(prefix=prefix, dir=root)
    # The session's map of live owners decides when the folder goes, never garbage collection.
    folder._finalizer.detach()
    return folder


def _is_sync_callable(candidate):
    if not callable(candidate) or inspect.iscoroutinefunction(candidate):
        return False
    return not inspect.iscoroutinefunction(getattr(candidate, '__call__', None))


def _session_type():
    """QualificationSession, imported late: that module imports this one."""
    from improvement_qualification_session import QualificationSession

    return QualificationSession


def _admitted(admission):
    return type(admission) is dict and admission.get('admitted') is True


def _exited_cleanly(*codes):
    return all(type(code) is int and code == 0 for code in codes)


class NativeParentBoundary:
    def __init__(self, pin, assets, principal, *, scope_hash, current, lock=None):
        # Only the real store class is accepted here; a look-alike or subclass is refused.
        if type(assets) is not IM.ImprovementStore:
            raise TypeError('concrete_native_parent_store_required')
        IM._brain(principal)
        _digest(scope_hash)
        plain_lock = lock is None or type(lock) is asyncio.Lock
        if not (_is_sync_callable(current) and plain_lock):
            raise ValueError('native_parent_authority_required')
        self.pin = _parse(_canonical(pin))
        self.assets = assets
        self.principal = principal
        self.scope_hash = scope_hash
        self.current = current
        self.lock = lock
        self.decisions = NativeImageDecisionStore(assets)
        self._preflight_begun = False
        self._query_begun = False
        self._qualification = None

    @classmethod
    def _require_session(cls, session):
        exact = cls is NativeParentBoundary and type(session) is _session_type()
        if not exact:
            raise TypeError('concrete_qualification_session_required')

    @classmethod
    def _session_owned(cls, session, scope_of):
        """A boundary whose authority is a qualification session rather than a product caller.

        `scope_of(pin)` gives its scope hash once the pin is known."""
        boundary = cls.__new__(cls)
        boundary._qualification = session
        boundary.pin = _parse(_canonical(session._pin))
        boundary.assets = session.assets
        boundary.principal = session.principal
        boundary.scope_hash = scope_of(boundary.pin)
        boundary.current = None
        boundary.lock = None
        boundary.decisions = NativeImageDecisionStore(boundary.assets)
        boundary._preflight_begun = False
        boundary._query_begun = False
        boundary._guardian = None
        boundary._scratch = None
        boundary._qualification_seed = None
        boundary._qualification_packets = {}
        boundary._joined_by_purpose = {}
        boundary._qualification_complete = False
        boundary._evidence_settled = False
        boundary._owner_state = 'PREPARED'
        boundary._close_lock = asyncio.Lock()
        return boundary

    @classmethod
    def for_qualification(cls, session):
        cls._require_session(session)
        session._assert_native_current()
        if session._native_parent is not None:
            raise PermissionError('qualification_preflight_already_used')
        run_scope = {
            'version': 1,
            'domain': 'qualification',
            'run_hash': session.run_hash,
            'phase': 'preflight',
        }
        boundary = cls._session_owned(session, lambda pin: IM._hash(run_scope))
        session._native_started = True
        session._native_parent = boundary
        return boundary

    async def _locked_thread(self, work):
        """Run blocking `work` in a thread, under the caller's lock when one was given."""
        held = nullcontext() if self.lock is None else self.lock
        async with held:
            return await _await_owned(asyncio.to_thread(work))

    @classmethod
    def for_qualification_query(cls, session, binding):
        cls._require_session(session)
        context = session._query_current(binding)
        if context['boundary'] is not None:
            raise PermissionError('qualification_query_already_used')

        def query_scope(pin):
            return attempt_scope(
                kind='trial',
                brain_id=session.principal.brain_id,
                receipt=context['receipt'],
                config_pin=pin,
                capability_hash=binding.authority_hash,
            )

        boundary = cls._session_owned(session, query_scope)
        boundary._query_binding = binding
        boundary._ack_witness = None
        context['boundary'] = boundary
        return boundary

    def _assert_query_current(self, *, connection=None):
        """The live query context (None for a preflight), after the session re-checks itself."""
        if not hasattr(self, '_query_binding'):
            self._qualification._assert_native_current(connection=connection)
            return None
        return self._qualification._query_current(self._query_binding, connection=connection)

    def _ack_accounting(self):
        from improvement_telemetry import NativeUsageRecorder

        live = self._assert_query_current()
        binding = self._query_binding
        with closing(self.assets.store._conn()) as connection:
            attempt_row = connection.execute(
                'SELECT * FROM improvement_trial_attempts WHERE trial_id=? AND attempt=?',
                (binding.subject_id, binding.attempt),
            ).fetchone()
            call_row = connection.execute(
                'SELECT * FROM agent_calls WHERE id=?', (live['link']['call_id'],)
            ).fetchone()
            committed = (
                type(live.get('recorder')) is NativeUsageRecorder
                and attempt_row['status'] == 'running'
                and call_row['status'] == 'running'
                and call_row['engine_at'] is not None
                and call_row['engine_at'] == attempt_row['engine_at']
            )
            if not committed:
                raise PermissionError('qualification_accounting_uncommitted')
            self._assert_query_current(connection=connection)
            return {'call_id': call_row['id'], 'engine_at': call_row['engine_at']}

    async def _current(self):
        # The inner function keeps the name `check`: a test recognises this exact frame.
        def check():
            store = self.assets.store
            with store._Tx(store) as connection:
                if self._qualification is not None:
                    self._assert_query_current(connection=connection)
                elif self.current(connection, None) != 'allow':
                    raise PermissionError('native_parent_authority_changed')

        await self._locked_thread(check)

    def _allowed_purposes(self):
        querying = hasattr(self, '_query_binding')
        return _INVOCATION_PURPOSES if querying else _PREFLIGHT_PURPOSES

    def _persist(self, *, environment, cwd, scope_hash, query_policy=None):
        """The callback the guardian awaits before it lets an invocation run: it checks the launch,
        asks for authority once more and stores the decision durably."""
        launch_environment = dict(environment)
        pin = self.pin

        def authorize(connection, joined):
            _dispatch(joined, pin, launch_environment, cwd, query_policy)
            if self._qualification is None:
                return self.current(connection, joined)
            if joined['purpose'] not in self._allowed_purposes():
                raise PermissionError('qualification_query_forbidden')
            self._assert_query_current(connection=connection)
            return 'allow'

        async def persist_decision(joined):
            if self._qualification is not None:
                self._joined_by_purpose[joined['purpose']] = _parse(_canonical(joined))

            def store_decision():
                return self.decisions.persist(
                    self.principal, joined, scope_hash=scope_hash, current=authorize
                )

            return await self._locked_thread(store_decision)

        return persist_decision

    def _save_preflight(self, nonce, trace):
        encoded = _canonical(trace)
        trace_hash = hashlib.sha256(encoded).hexdigest()
        payload = {
            'scope_hash': self.scope_hash,
            'launch_nonce': nonce,
            'trace_hash': trace_hash,
            'engine_config_hash': IM._hash(self.pin),
        }
        # A qualification run also keys on the trace itself, so a changed trace is a new event.
        qualifying = self._qualification is not None
        key_parts = [self.scope_hash, nonce, *([trace_hash] if qualifying else [])]
        event_key = 'native-preflight:' + IM._hash(key_parts)
        assets = self.assets
        with assets.store._Tx(assets.store) as connection:
            stored = assets._replay(
                connection,
                IM._brain(self.principal),
                event_key,
                'native_preflight_evidence',
                payload,
            )
            if stored is None:
                # One blob holds at most MAX_ASSET_BYTES, so a long trace goes in as a run of them.
                blob_hashes = [
                    assets.blobs.write(
                        IM._brain(self.principal), encoded[at : at + MAX_ASSET_BYTES]
                    )
                    for at in range(0, len(encoded), MAX_ASSET_BYTES)
                ]
                stored = {'version': 1, **payload, 'blob_hashes': blob_hashes}
                assets._event(
                    connection,
                    self.principal,
                    event_key,
                    'native_preflight_evidence',
                    payload,
                    stored,
                )
            return stored

    def _seed_paths(self):
        from improvement_blobs import check_ancestry
        from improvement_qualification_environment import validate_dummy_environment

        planned = self._qualification_seed
        dummy_env = validate_dummy_environment(planned['environment'])
        scratch = Path(self._scratch.name)
        home = Path(dummy_env['HOME'])
        for folder in (scratch, home):
            check_ancestry(folder)
        return planned, dummy_env, scratch, home

    @staticmethod
    def _workspace_untouched(scratch, home, root):
        """Scratch and home are real folders where the session put them, and home is still empty."""
        return (
            scratch.is_dir()
            and scratch.is_relative_to(root)
            and home.is_dir()
            and home.parent == root / 'homes'
            and not tuple(home.iterdir())
        )

    def _check_query_seed(self, guardian, session):
        live = self._assert_query_current()
        seed, _, scratch, home = self._seed_paths()
        unchanged = (
            seed['kind'] == 'trial'
            and seed['request'] == self._query_request
            and seed['qualification'] == self._query_qualification
            and self._workspace_untouched(scratch, home, session.root)
            and guardian._policy['scratch'] == str(scratch)
            and seed['request']['receipt'] == live['receipt']
        )
        if not unchanged:
            raise PermissionError('qualification_query_start_changed')
        return seed

    def _check_preflight_seed(self, guardian, session):
        seed, environment, scratch, home = self._seed_paths()
        consistent = (
            self._workspace_untouched(scratch, home, session.root)
            and environment['USERPROFILE'] == str(home)
            and environment['APPDATA'] == str(home / 'AppData' / 'Roaming')
            and environment['LOCALAPPDATA'] == str(home / 'AppData' / 'Local')
            and seed['qualification']['scope'] == session.scope()
            and seed['qualification']['run_hash'] == session.run_hash
            and seed['qualification']['environment_hash'] == IM._hash(environment)
            and seed['qualification']['attempt_link'] is None
            and seed['request'] == {'version': 1, 'config_pin': self.pin}
            and guardian._policy['scratch'] == str(scratch)
        )
        if not consistent:
            raise PermissionError('qualification_home_inconsistent')
        foreign = any(
            Path(environment[variable]) != scratch / leaf
            for variable, leaf in _PREFLIGHT_WORKSPACE.items()
        )
        if foreign:
            raise PermissionError('qualification_workspace_foreign')
        return seed

    def _check_qualification_start(self, guardian):
        """A fresh copy of the start packet the guardian is about to send, once it has been
        checked again against what this boundary prepared."""
        run_session = self._qualification
        owned = (
            type(run_session) is _session_type()
            and self._guardian is guardian
            and run_session._native_boundaries.get(guardian) is self
            and guardian in run_session._owners
            and self._owner_state == 'ATTACHED'
            and self._qualification_seed is not None
        )
        if not owned:
            raise PermissionError('qualification_native_owner_foreign')
        run_session._assert_native_current()
        querying = hasattr(self, '_query_binding')
        check_seed = self._check_query_seed if querying else self._check_preflight_seed
        return _parse(_canonical(check_seed(guardian, run_session)))

    def _keep_packets(self, packets):
        """Remember trace packets by sequence number; the same number must never change."""
        by_sequence = self._qualification_packets
        for original in packets:
            packet = _parse(_canonical(original))
            if by_sequence.setdefault(packet['sequence'], packet) != packet:
                raise ValueError('qualification_trace_changed')

    async def _close_qualification(self):
        """Close the guardian, save its trace, then let the session forget it.

        Each step runs even when an earlier one failed, and the first failure is raised at the
        end. The owner is only DETACHED when it closed and its trace was saved; otherwise it stays
        RETAINED_UNKNOWN and the session keeps holding it."""
        async with self._close_lock:
            guardian = self._guardian
            if guardian is not None and self._owner_state != 'DETACHED':
                await self._shut_down(guardian)

    async def _shut_down(self, guardian):
        self._owner_state = 'CLOSING'
        failures = [await _failure_of(_await_owned(guardian.aclose()))]
        self._evidence_settled = False
        failures.append(await _failure_of(self._store_trace(guardian)))
        if guardian.closed is True and self._evidence_settled:
            self._owner_state = 'DRAINED'
            released = await _failure_of(self._release_owner(guardian))
            if released is not None:
                self._evidence_settled = False
            failures.append(released)
        if self._owner_state != 'DETACHED':
            self._owner_state = 'RETAINED_UNKNOWN'
        first = next((failure for failure in failures if failure is not None), None)
        if first is not None:
            raise first

    async def _store_trace(self, guardian):
        """Save every packet seen, closing ones included, in sequence order."""
        self._keep_packets(guardian.closing_observations)
        packets = self._qualification_packets
        ordered = [packets[sequence] for sequence in sorted(packets)]
        self._trace_record = await _await_owned(
            asyncio.to_thread(self._save_preflight, guardian._nonce, ordered)
        )
        self._evidence_settled = True

    async def _release_owner(self, guardian):
        self._scratch.cleanup()
        self._qualification._detach_native(guardian, self)

    def _preflight_guardian(self, launch, folder, nonce, environment, lifetime):
        """A guardian session that may only run the two preflight probes from `folder`."""
        return GuardianSessionV2(
            launch['guardian_manifest'],
            launch['policy'],
            image_policy=launch['image_policy'],
            fences=[str(Path(folder) / 'admission.lock'), str(Path(folder) / 'preflight.lock')],
            launch_nonce=nonce,
            invocations=_fresh_invocations(_PREFLIGHT_PURPOSES),
            persist_before_allow=self._persist(
                environment=environment, cwd=folder, scope_hash=self.scope_hash
            ),
            timeout=30,
            close_timeout=8,
            lifetime_timeout=lifetime,
        )

    @staticmethod
    async def _await_runtime(guardian, keep, failure_reason):
        """Read packets until the worker reports its runtime; `keep` sees every packet."""
        kind = None
        while kind != 'preflight_complete':
            packet = await guardian.receive()
            keep(packet)
            kind = packet['body']['type']
            if kind == 'worker_error':
                raise RuntimeError(failure_reason)
        return packet['body']['runtime']

    def _preflight_seed(self, session, environment):
        return {
            'kind': 'preflight',
            'request': {'version': 1, 'config_pin': self.pin},
            'environment': environment,
            'qualification': {
                'version': 1,
                'run_hash': session.run_hash,
                'scope': session.scope(),
                'environment_hash': IM._hash(environment),
                'attempt_link': None,
            },
        }

    def _cleanup_proven(self, guardian, runtime):
        if runtime is None or guardian.closed is not True:
            return False
        if not guardian.native_drained or not guardian._worker_complete:
            return False
        codes = (
            getattr(guardian, '_worker_exit_code', None),
            getattr(guardian, '_guardian_exit_code', None),
        )
        if not _exited_cleanly(*codes):
            return False
        return guardian._allowed == set(_PREFLIGHT_PURPOSES) and self._owner_state == 'DETACHED'

    def _allowed_decision_hashes(self):
        hashes = []
        for purpose in _PREFLIGHT_PURPOSES:
            joined = self._joined_by_purpose.get(purpose)
            if joined is None:
                raise PermissionError('qualification_decisions_required')
            recorded = self.decisions.read(self.principal, joined, scope_hash=self.scope_hash)
            if recorded['decision'] != 'allow':
                raise PermissionError('qualification_decisions_required')
            hashes.append(recorded['durable_evidence_hash'])
        return tuple(hashes)

    async def verify_qualification(self):
        from improvement_qualification_protocol import validate_technical_observation
        from improvement_qualification_session import QualificationPreflight

        run_session = self._qualification
        if run_session is None or self._preflight_begun:
            raise PermissionError('qualification_preflight_already_used')
        self._preflight_begun = True
        run_session._assert_native_current()
        self._scratch = _session_scratch('preflight-', run_session.root)
        launch_nonce = secrets.token_hex(32)
        started, failure = await _settle(self._run_preflight(run_session, launch_nonce))
        runtime, worker_env = started or (None, None)
        attached = (
            self._guardian is not None
            and run_session._native_boundaries.get(self._guardian) is self
        )
        if attached:
            closing_failure = await _failure_of(self._close_qualification())
            if failure is None:
                failure = closing_failure
        else:
            self._scratch.cleanup()
        if failure is not None:
            raise failure
        if not self._cleanup_proven(self._guardian, runtime):
            raise RuntimeError('qualification_preflight_cleanup_unproven')
        observation = validate_technical_observation(runtime, pin=self.pin)
        decision_hashes = self._allowed_decision_hashes()
        await self._current()
        self._result_fields = {
            'version': 1,
            'domain': 'qualification',
            'supported': False,
            'account_ready': False,
            'technical_ready': True,
            'run_hash': run_session.run_hash,
            'pin_hash': IM._hash(self.pin),
            'release_fingerprint': run_session._scope['release_fingerprint'],
            'review_hash': run_session._scope['review_hash'],
            'launch_nonce': launch_nonce,
            'environment_hash': IM._hash(worker_env),
            'observation_hash': IM._hash(observation),
            'trace_hash': self._trace_record['trace_hash'],
            'decision_hashes': decision_hashes,
            'cleanup': 'proven',
        }
        self._qualification_complete = True
        return QualificationPreflight._from_parent(self)

    async def _run_preflight(self, run_session, launch_nonce):
        """Launch the guardian for the two probes and wait for the runtime it reports.

        Returns (runtime, worker environment)."""
        launch = await _await_owned(
            asyncio.to_thread(run_session._preflight_launch, self._scratch.name)
        )
        worker_env = run_session.environment(self._scratch.name)
        self._qualification_seed = self._preflight_seed(run_session, worker_env)
        time_left = run_session._scope['deadline_at'] - time.time()
        if time_left <= 0:
            raise PermissionError('qualification_session_expired')
        self._guardian = self._preflight_guardian(
            launch, self._scratch.name, launch_nonce, worker_env, min(60, time_left)
        )
        run_session._attach_native(self._guardian, self)
        await self._guardian.start_qualification(self)
        self._owner_state = 'ACTIVE'
        runtime = await self._await_runtime(
            self._guardian,
            lambda packet: self._keep_packets((packet,)),
            'qualification_preflight_worker_failed',
        )
        return runtime, worker_env

    @staticmethod
    def _release_scratch(scratch, error):
        """Delete a scratch folder unless the error says its guardian may still be running."""
        guardian = getattr(error, 'owner', None)
        may_still_run = guardian is not None and not guardian.closed
        if may_still_run:
            _KEPT_SCRATCH_DIRS.add(scratch)
        else:
            scratch.cleanup()

    def _requested_engine(self):
        return {field: self.pin[field] for field in ('provider', 'engine_id', 'model', 'reasoning')}

    async def verify(self, adapter):
        if self._qualification is not None:
            raise PermissionError('qualification_product_forbidden')
        if self._preflight_begun:
            raise ValueError('native_parent_preflight_already_used')
        self._preflight_begun = True
        admission = await _await_owned(asyncio.to_thread(adapter.admit_preflight))
        if not _admitted(admission):
            reason = (
                admission.get('reason') if type(admission) is dict else 'native_preflight_refused'
            )
            return {'supported': False, 'reason': reason, 'requested': self._requested_engine()}
        scratch_dir = tempfile.TemporaryDirectory(prefix='jnp-')
        guardian = None
        failure = None
        trace = []
        runtime = None
        launch_nonce = secrets.token_hex(32)
        try:
            launch = await _await_owned(
                asyncio.to_thread(
                    qualified_launch, self.pin, kind='preflight', scratch=scratch_dir.name
                )
            )
            await self._current()
            worker_env = worker_environment(Path(scratch_dir.name))
            guardian = self._preflight_guardian(
                launch, scratch_dir.name, launch_nonce, worker_env, 60
            )
            await guardian.start(
                {
                    'kind': 'preflight',
                    'request': {'version': 1, 'config_pin': self.pin},
                    'environment': worker_env,
                }
            )
            runtime = await self._await_runtime(
                guardian, trace.append, 'native_preflight_worker_failed'
            )
        except BaseException as problem:
            failure = problem
        finally:
            if guardian is not None:
                # A failed close replaces the earlier error; a failed save only fills a gap.
                closing_failure = await _failure_of(_await_owned(guardian.aclose()))
                if closing_failure is not None:
                    failure = closing_failure
                trace.extend(guardian.closing_observations)
                saving = asyncio.to_thread(self._save_preflight, launch_nonce, trace)
                saving_failure = await _failure_of(_await_owned(saving))
                if failure is None:
                    failure = saving_failure
            self._release_scratch(scratch_dir, failure)
        if failure is not None:
            raise failure
        clean = runtime is not None and _exited_cleanly(
            guardian._worker_exit_code, guardian._guardian_exit_code
        )
        if not clean:
            raise RuntimeError('native_preflight_exit_failed')
        return await _await_owned(asyncio.to_thread(adapter.verify_observed, runtime))

    @staticmethod
    def _policy_allowed(kind, tool_policy):
        if type(kind) is not str or type(tool_policy) is not str:
            return False
        if kind == 'trial':
            return tool_policy in ('pinned_skill', 'baseline_inline')
        return kind == 'operation' and tool_policy == 'fixture_only'

    def _query_policy(self, prompt, cwd, tool_policy):
        policy = {'version': 2}
        for field in ('cli_path', 'model', 'reasoning'):
            policy[field] = self.pin[field]
        policy['prompt_hash'] = _text_digest(prompt)
        policy['cwd'] = cwd
        policy['tools'] = _query_tools(tool_policy)
        policy['tool_policy'] = tool_policy
        return policy

    async def execute(
        self,
        kind,
        request,
        receipt,
        *,
        adapter,
        workspace_root,
        brain_id,
        before_engine_start,
        system_prompt,
        tool_policy,
        on_closing_observations,
    ):
        if self._qualification is not None:
            raise PermissionError('qualification_product_forbidden')
        if not self._policy_allowed(kind, tool_policy):
            raise ValueError('native_parent_query_policy_invalid')
        if self._query_begun:
            raise ValueError('native_parent_query_already_used')
        self._query_begun = True
        hook_is_async = inspect.iscoroutinefunction(on_closing_observations)
        if not hook_is_async:
            raise ValueError('native_parent_closing_evidence_required')
        admission = await _await_owned(asyncio.to_thread(adapter.admit_preflight))
        if not _admitted(admission):
            raise ValueError('native_parent_query_unqualified')
        attempt_hash = attempt_scope(
            kind=kind,
            brain_id=brain_id,
            receipt=receipt,
            config_pin=self.pin,
            capability_hash=request['capability_hash'],
        )
        scratch = tempfile.TemporaryDirectory(prefix='jnq-')
        try:
            launch = await _await_owned(
                asyncio.to_thread(qualified_launch, self.pin, kind=kind, scratch=scratch.name)
            )
            await self._current()
            workspace = receipt['path']
            environment = worker_environment(Path(workspace))
            policy = self._query_policy(system_prompt, workspace, tool_policy)
            launch_parts = {
                part: launch[part] for part in ('guardian_manifest', 'policy', 'image_policy')
            }
            worker = execute_worker_v2(
                kind,
                request,
                receipt,
                config_pin=self.pin,
                workspace_root=workspace_root,
                brain_id=brain_id,
                before_engine_start=before_engine_start,
                **launch_parts,
                launch_nonce=secrets.token_hex(32),
                invocations=_fresh_invocations(_INVOCATION_PURPOSES),
                persist_before_allow=self._persist(
                    environment=environment,
                    cwd=workspace,
                    scope_hash=attempt_hash,
                    query_policy=policy,
                ),
                on_closing_observations=on_closing_observations,
                environment=environment,
            )
            async with aclosing(worker) as packets:
                async for packet in packets:
                    yield packet
        except BaseException as problem:
            self._release_scratch(scratch, problem)
            raise
        self._release_scratch(scratch, None)

    def _same_query_owner(self, binding, context, claimed):
        return (
            binding is self._query_binding
            and claimed['owner'] is context['owner']
            and claimed['principal'] is context['principal']
            and claimed['identifier'] == context['identifier']
            and claimed['expected_generation'] == context['expected_generation']
            and claimed['lease_token'] == context['lease_token']
            and not self._query_begun
        )

    async def execute_qualification(
        self,
        binding,
        *,
        owner,
        principal,
        identifier,
        expected_generation,
        lease_token,
        before_engine_start,
        on_closing_observations,
    ):
        from dataclasses import asdict
        from improvement_native_transport import execute_worker_qualification
        from improvement_sandbox import trial_system_prompt

        live = self._assert_query_current()
        claimed = {
            'owner': owner,
            'principal': principal,
            'identifier': identifier,
            'expected_generation': expected_generation,
            'lease_token': lease_token,
        }
        if not self._same_query_owner(binding, live, claimed):
            raise PermissionError('qualification_query_owner_changed')
        self._query_begun = True
        owning_session = self._qualification
        self._scratch = _session_scratch('query-', owning_session.root)
        try:
            launch = await _await_owned(
                asyncio.to_thread(owning_session._query_launch, 'trial', self._scratch.name)
            )
            self._assert_query_current()
            query_env = owning_session.environment(live['receipt']['path'])
            workspace_receipt = live['receipt']
            self._query_request = {
                'version': 1,
                'config_pin': self.pin,
                'workspace_root': str(owner.workspace.root),
                'receipt': workspace_receipt,
                'capability_hash': binding.authority_hash,
            }
            self._query_qualification = {
                'version': 2,
                'run_hash': owning_session.run_hash,
                'scope': owning_session.scope(),
                'environment_hash': IM._hash(query_env),
                'attempt_link': live['link'],
                'preflight_hash': binding.preflight_hash,
                'query_binding': asdict(binding),
            }
            self._qualification_seed = {
                'kind': 'trial',
                'request': self._query_request,
                'environment': query_env,
                'qualification': self._query_qualification,
            }
            policy = self._query_policy(
                trial_system_prompt(live['manifest']), workspace_receipt['path'], 'baseline_inline'
            )
            deadline = min(live['request']['deadline_at'], owning_session._scope['deadline_at'])
            self._query_execution = {
                'launch': launch,
                'environment': query_env,
                'deadline_at': deadline,
                'persist': self._persist(
                    environment=query_env,
                    cwd=workspace_receipt['path'],
                    scope_hash=self.scope_hash,
                    query_policy=policy,
                ),
            }
            worker = execute_worker_qualification(
                self,
                before_engine_start=before_engine_start,
                on_closing_observations=on_closing_observations,
            )
            async with aclosing(worker) as packets:
                async for packet in packets:
                    self._keep_packets((packet,))
                    yield packet
            # Imported late: the results module itself depends on this one.
            from improvement_qualification_results import _NativeCompletion

            await self._close_qualification()
            self._qualification_complete = True
            live['completion'] = _NativeCompletion._from_boundary(self)
        finally:
            still_attached = (
                self._guardian is not None
                and owning_session._native_boundaries.get(self._guardian) is self
            )
            if still_attached:
                await self._close_qualification()
            elif self._scratch is not None:
                self._scratch.cleanup()
