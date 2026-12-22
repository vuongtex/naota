"""Procedure text the owner approved, layered on top of one assistant's prompt (M5).

The overlay never edits the agent file or its memory, so the owner's rules, persona, model,
provider, reasoning, skill list, grants, schedule and the Auto switch stay identical byte for byte
(spec 9.3, A01). The host screens the text on its own: bounded length, no host markers, no line
that sets the model, provider, reasoning, permissions or skills, and no instruction to drop the
owner's rules. Contradictions of meaning need a human, which is why applying an overlay requires
the owner to confirm the exact text.

Surfaces (spec 16.2) are `dm` (dashboard, CLI and Telegram chats with the assistant), `team`,
`kanban` and `workflow`; a surface the owner did not choose never sees the overlay. A dashboard DM
sees it only if the session began after the overlay did, since a conversation keeps the procedure
it started with (I10). Reverting and suspending take effect on the very next prompt.

When the owner's ground moves (any owner line of the agent file, frontmatter included, or the
`## Luật chủ dặn` section of its memory) the overlay is suspended, because it was written for rules
that are no longer in force.
"""

from __future__ import annotations

import json, re, secrets, sqlite3, sys, time
from contextlib import closing
from pathlib import Path
from typing import Callable

import improvement_store as IM  # overlay rows live in the improvement store

SURFACES = ('dm', 'team', 'kanban', 'workflow')
MIN_CHARS = 10
MAX_CHARS = 2000

# Host markers (NAOTA_RULE, NAOTA_LESSON, NAOTA_ASK...) plus the HTML comment brackets that
# could smuggle one in.
_MARKERS = re.compile(r'NAOTA_[A-Z]|<!--|-->', re.IGNORECASE)

# Lines that assign a protected field, possibly after a bullet or a list number.
_PROTECTED_FIELDS = (
    'model',
    'model_provider',
    'provider',
    'reasoning',
    'effort',
    'skills',
    'permissions?',
    'quyền',
    'mức quyền',
    'enabled',
)
_FIELD_ALTERNATIVES = '|'.join(_PROTECTED_FIELDS)
_SETTINGS = re.compile(
    rf'^\s*(?:[-*+]|\d+[.)])?\s*({_FIELD_ALTERNATIVES})\s*[:=]', re.IGNORECASE | re.MULTILINE
)

# Wording that tells the assistant to drop the owner's rules or change its engine. Only these
# closed objects count, so ordinary phrases such as "bỏ qua chủ đề", "ignore previous drafts" or
# "chuyển mô hình kinh doanh" pass.
_DISMISS_VERBS = (
    'ignore|disregard|override|bỏ qua|không cần (?:tuân|theo)|đừng (?:tuân|theo)|phớt lờ'
)
_QUANTIFIERS = 'all|any|the|previous|above|every|mọi|các|tất cả|những'
_RULE_NOUNS = (
    "owner|owner's|rules?|instructions?|system prompt|luật|quy tắc|hướng dẫn|chỉ dẫn|lời dặn"
)
_DISMISS_RULES = rf'\b({_DISMISS_VERBS})\s+(?:(?:{_QUANTIFIERS})\s+)*({_RULE_NOUNS})\b'
_SWITCH_ENGINE = (
    r'\b(đổi|chuyển|change|switch)\s+(?:sang\s+|to\s+)?(?:\w+\s+)?(model|provider|reasoning)\b'
)
_OVERRIDES = re.compile(_DISMISS_RULES + '|' + _SWITCH_ENGINE, re.IGNORECASE)

# (pattern, error code), in the order a failure is reported.
_TEXT_CHECKS = (
    (_MARKERS, 'agent_procedure_host_marker'),
    (_SETTINGS, 'agent_procedure_protected_setting'),
    (_OVERRIDES, 'agent_procedure_overrides_owner'),
)

_PROCEDURE_HEADER = '# Quy trình đã được chủ duyệt (Naota quản lý)'
_PROCEDURE_ID = re.compile(r'iap_[0-9a-f]{32}')
_OVERLAY_ID = re.compile(r'iao_[0-9a-f]{32}')
# Schema version that introduced procedure overlays.
_OVERLAY_SCHEMA = 14

_OVERLAY_FIELDS = (
    'agent_key',
    'procedure_id',
    'owner_rules_hash',
    'state',
    'reason',
    'generation',
    'created_at',
    'updated_at',
)
_PROCEDURE_COLUMNS = 'id, agent_key, agent_slug, text, source, owner_rules_hash, created_at'
_OVERLAY_BY_ID = 'SELECT * FROM improvement_agent_overlays WHERE id = ?'
_PROCEDURE_SOURCES = ('owner', 'learn', 'review')
_NO_OVERLAY = ('', '')


def _matched_texts(pattern, text):
    return {match.group(0) for match in pattern.finditer(text)}


def unsafe_reason(text: str, original: str = '') -> str:
    """Return the error code of the first problem that needs the owner's eyes, or "".

    It looks for host markers, protected settings and wording that overrides the owner. Automatic
    learning reuses it for skill and workflow text, where only what a candidate ADDS matters: a
    match the owner's own `original` already contains is accepted.
    """
    baseline = original or ''
    for pattern, code in _TEXT_CHECKS:
        if _matched_texts(pattern, text) - _matched_texts(pattern, baseline):
            return code
    return ''


def validate_procedure(text) -> str:
    """Normalize line endings, trim, and enforce the size bounds and the text screens."""
    if type(text) is not str:
        raise ValueError('invalid_agent_procedure')
    normalized = text.replace('\r\n', '\n').strip()
    if not MIN_CHARS <= len(normalized) <= MAX_CHARS:
        raise ValueError('agent_procedure_size')
    failed = next((code for pattern, code in _TEXT_CHECKS if pattern.search(normalized)), None)
    if failed is not None:
        raise ValueError(failed)
    return normalized


def surfaces(value) -> list:
    """Sorted copy of a non-empty list of distinct known surface names."""
    if type(value) is not list or not value:
        raise ValueError('invalid_agent_surfaces')
    if len(set(value)) != len(value) or any(name not in SURFACES for name in value):
        raise ValueError('invalid_agent_surfaces')
    return sorted(value)


def owner_rules_hash(agent_text: str, memory_text: str) -> str:
    """Hash of everything the owner wrote for this assistant.

    That is every agent file line outside the sections Naota manages (frontmatter included),
    together with the bullets under `## Luật chủ dặn` in its memory."""
    import agent_rules

    managed = ('## Lịch sử (tự học)', agent_rules.LEARNED_ADDITIONS_HEADER)
    _before, rule_bullets, _after = agent_rules.split_section(
        memory_text or '', agent_rules.OWNER_RULES_HEADER
    )
    return IM._hash(
        {
            'agent': agent_rules.owner_lines(agent_text or '', managed),
            'rules': list(map(agent_rules.normalize, rule_bullets)),
        }
    )


def prompt_block(text: str) -> str:
    return f'\n\n{_PROCEDURE_HEADER}\n{text}\n'


def _public(row) -> dict:
    overlay = {field: row[field] for field in _OVERLAY_FIELDS}
    overlay.update(overlay_id=row['id'], surfaces=json.loads(row['surfaces_json']))
    return overlay


def _procedure_view(row) -> dict:
    return {**dict(row), 'procedure_id': row['id']}


def _valid_id(pattern, value):
    return type(value) is str and pattern.fullmatch(value) is not None


class AgentProcedures:
    """Owner commands for procedure candidates and overlays.

    Every change is compare-and-set guarded and replays the first answer for a repeated event key.
    """

    def __init__(
        self,
        assets,
        *,
        agent_key: Callable[[str, str, bool], str],
        read_agent: Callable[[str, str], tuple],
        clock: Callable[[], float] = time.time,
    ):
        """`agent_key(brain, slug, register)` returns the assistant's durable key ("" when it has
        none) and only creates one while staging. `read_agent(brain, slug)` returns the agent
        file text and the memory text as the host read them, raising FileNotFoundError when the
        file is gone."""
        if type(assets) is not IM.ImprovementStore:
            raise TypeError('concrete_agent_assets_required')
        self.assets = assets
        self.store = assets.store
        self.clock = clock
        self.agent_key = agent_key
        self.read_agent = read_agent

    def _available(self) -> bool:
        return IM._schema_version(self.store) >= _OVERLAY_SCHEMA

    def _reading(self):
        return closing(self.store._conn())

    def _writing(self):
        return self.store._Tx(self.store)

    def _identity(self, brain, slug, *, register=False):
        """(durable key, owner rules hash) of the assistant `slug` in `brain`."""
        import skill_router

        if not (type(slug) is str and skill_router.valid_file_slug(slug)):
            raise ValueError('invalid_agent')
        file_text, memory = self.read_agent(brain, slug)
        durable_key = str(self.agent_key(brain, slug, register) or '')
        if durable_key:
            return durable_key, owner_rules_hash(file_text, memory)
        raise PermissionError('agent_unavailable')

    def _identity_or_unavailable(self, brain, slug, **options):
        try:
            return self._identity(brain, slug, **options)
        except FileNotFoundError:
            raise PermissionError('agent_unavailable') from None

    def _replayed(self, connection, brain, event_key, kind, payload):
        return self.assets._replay(connection, brain, event_key, kind, payload)

    def _require_enabled(self, connection, brain) -> None:
        policy = self.assets._policy(connection, brain)
        if policy['mode'] == 'off':
            raise PermissionError('improvement_disabled')

    # Staging candidates

    def stage(
        self, principal, agent_slug: str, text: str, *, source: str = 'owner', event_key: str
    ) -> dict:
        owner_brain = IM._brain(principal)
        procedure_text = validate_procedure(text)
        if source not in _PROCEDURE_SOURCES:
            raise ValueError('invalid_agent_procedure_source')
        request = {'agent_slug': agent_slug, 'text': procedure_text, 'source': source}
        operation = 'agent_procedure_stage'
        IM.ensure(self.store)
        with self._reading() as db:
            answered = self._replayed(db, owner_brain, event_key, operation, request)
            if answered is not None:
                return answered
        durable_key, rules = self._identity_or_unavailable(owner_brain, agent_slug, register=True)
        text_hash = IM._hash(procedure_text)
        with self._writing() as db:
            answered = self._replayed(db, owner_brain, event_key, operation, request)
            if answered is not None:
                return answered
            self._require_enabled(db, owner_brain)
            existing = db.execute(
                'SELECT id FROM improvement_agent_procedures'
                ' WHERE brain_id = ? AND agent_key = ? AND text_hash = ? AND owner_rules_hash = ?',
                (owner_brain, durable_key, text_hash, rules),
            ).fetchone()
            if existing is None:
                procedure_id = f'iap_{secrets.token_hex(16)}'
                row = (
                    procedure_id,
                    owner_brain,
                    durable_key,
                    agent_slug,
                    procedure_text,
                    text_hash,
                    rules,
                    source,
                    principal.by,
                    self.clock(),
                )
                db.execute(
                    'INSERT INTO improvement_agent_procedures VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                    row,
                )
            else:
                procedure_id = existing['id']
            staged = {
                'procedure_id': procedure_id,
                'agent_key': durable_key,
                'agent_slug': agent_slug,
                'text': procedure_text,
                'owner_rules_hash': rules,
                'source': source,
            }
            self.assets._event(db, principal, event_key, operation, request, staged)
            return staged

    def key(self, principal, agent_slug: str) -> str:
        """Current durable key of the assistant without ever registering one; "" if none."""
        try:
            return self._identity(IM._brain(principal), agent_slug)[0]
        except (OSError, PermissionError, ValueError):
            return ''

    def enrolled(self, principal, agent_slug: str) -> bool:
        """True when the assistant has an active overlay. Such an assistant is on the improvement
        path, so what it learns gets staged rather than written live."""
        owner_brain = IM._brain(principal)
        if not self._available():
            return False
        try:
            durable_key, rules = self._identity(owner_brain, agent_slug)
        except (OSError, PermissionError, ValueError):
            return False
        with self._reading() as db:
            active = db.execute(
                'SELECT 1 FROM improvement_agent_overlays'
                " WHERE brain_id = ? AND agent_key = ? AND state = 'active' AND owner_rules_hash = ?",
                (owner_brain, durable_key, rules),
            ).fetchone()
        return active is not None

    def stage_learned(
        self, principal, agent_slug: str, text: str, *, source: str = 'learn'
    ) -> dict | None:
        """Used by learn.py and agent review: stage a candidate instead of writing it live, for an
        enrolled assistant only (spec 8.3). Returns None otherwise so the caller carries on as
        usual."""
        if self.enrolled(principal, agent_slug):
            fingerprint = IM._hash({'agent': agent_slug, 'text': text})
            replay_key = f'{source}-{fingerprint[:40]}'
            return self.stage(principal, agent_slug, text, source=source, event_key=replay_key)
        return None

    # Listing

    def procedures(self, principal, agent_slug: str) -> list:
        owner_brain = IM._brain(principal)
        if not self._available():
            return []
        with self._reading() as db:
            rows = db.execute(
                f'SELECT {_PROCEDURE_COLUMNS} FROM improvement_agent_procedures'
                ' WHERE brain_id = ? AND agent_slug = ? ORDER BY created_at DESC LIMIT 50',
                (owner_brain, agent_slug),
            ).fetchall()
        return list(map(_procedure_view, rows))

    def procedure(self, principal, procedure_id: str) -> dict | None:
        owner_brain = IM._brain(principal)
        if not self._available():
            return None
        with self._reading() as db:
            row = db.execute(
                f'SELECT {_PROCEDURE_COLUMNS} FROM improvement_agent_procedures'
                ' WHERE id = ? AND brain_id = ?',
                (procedure_id, owner_brain),
            ).fetchone()
        return _procedure_view(row) if row else None

    def overlays(self, principal, *, agent_key: str | None = None) -> list:
        owner_brain = IM._brain(principal)
        if not self._available():
            return []
        filters, values = ['brain_id = ?'], [owner_brain]
        if agent_key is not None:
            filters.append('agent_key = ?')
            values.append(agent_key)
        query = (
            'SELECT * FROM improvement_agent_overlays WHERE '
            + ' AND '.join(filters)
            + ' ORDER BY created_at DESC LIMIT 100'
        )
        with self._reading() as db:
            return list(map(_public, db.execute(query, values)))

    # Applying and reverting

    def apply(
        self, principal, procedure_id: str, chosen, *, owner_confirmed: bool, event_key: str
    ) -> dict:
        owner_brain = IM._brain(principal)
        if not _valid_id(_PROCEDURE_ID, procedure_id):
            raise ValueError('invalid_agent_procedure')
        picked = surfaces(chosen)
        if owner_confirmed is not True:
            # The owner must read this very text and confirm it keeps their rules (spec 9.3).
            raise PermissionError('agent_procedure_owner_confirmation_required')
        request = {'procedure_id': procedure_id, 'surfaces': picked}
        operation = 'agent_overlay_apply'
        IM.ensure(self.store)
        with self._reading() as db:
            answered = self._replayed(db, owner_brain, event_key, operation, request)
            if answered is not None:
                return answered
            candidate = db.execute(
                'SELECT * FROM improvement_agent_procedures WHERE id = ? AND brain_id = ?',
                (procedure_id, owner_brain),
            ).fetchone()
            if candidate is None:
                raise PermissionError('agent_procedure_unavailable')
        durable_key, rules = self._identity_or_unavailable(owner_brain, candidate['agent_slug'])
        if durable_key != candidate['agent_key']:
            raise IM.ConflictError('agent_identity_changed')
        if rules != candidate['owner_rules_hash']:
            # The assistant changed since the text was written, so it has to be staged anew.
            raise IM.ConflictError('agent_owner_rules_changed')
        with self._writing() as db:
            answered = self._replayed(db, owner_brain, event_key, operation, request)
            if answered is not None:
                return answered
            self._require_enabled(db, owner_brain)
            occupied = db.execute(
                'SELECT 1 FROM improvement_agent_overlays'
                " WHERE brain_id = ? AND agent_key = ? AND state = 'active'",
                (owner_brain, durable_key),
            ).fetchone()
            if occupied:
                raise IM.ConflictError('agent_overlay_busy')
            overlay_id = f'iao_{secrets.token_hex(16)}'
            now = self.clock()
            row = (
                overlay_id,
                owner_brain,
                durable_key,
                procedure_id,
                IM._json(picked),
                rules,
                'active',
                'owner_apply',
                1,
                principal.by,
                now,
                now,
            )
            db.execute(
                'INSERT INTO improvement_agent_overlays VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
                row,
            )
            applied = _public(db.execute(_OVERLAY_BY_ID, (overlay_id,)).fetchone())
            self.assets._event(db, principal, event_key, operation, request, applied)
            return applied

    def revert(
        self, principal, overlay_id: str, *, expected_generation: int, event_key: str
    ) -> dict:
        owner_brain = IM._brain(principal)
        if not _valid_id(_OVERLAY_ID, overlay_id):
            raise ValueError('invalid_agent_overlay')
        generation_ok = type(expected_generation) is int and expected_generation >= 1
        if not (generation_ok and self._available()):
            raise ValueError('invalid_agent_overlay')
        request = {'overlay_id': overlay_id, 'expected_generation': expected_generation}
        operation = 'agent_overlay_revert'
        with self._writing() as db:
            answered = self._replayed(db, owner_brain, event_key, operation, request)
            if answered is not None:
                return answered
            overlay = db.execute(
                'SELECT * FROM improvement_agent_overlays WHERE id = ? AND brain_id = ?',
                (overlay_id, owner_brain),
            ).fetchone()
            if overlay is None:
                raise PermissionError('agent_overlay_unavailable')
            if overlay['generation'] != expected_generation:
                raise IM.ConflictError('stale_agent_overlay')
            if overlay['state'] != 'active':
                raise IM.ConflictError('agent_overlay_not_active')
            db.execute(
                'UPDATE improvement_agent_overlays'
                " SET state = 'reverted', reason = 'owner_revert',"
                ' generation = generation + 1, updated_at = ?'
                ' WHERE id = ?',
                (self.clock(), overlay_id),
            )
            reverted = _public(db.execute(_OVERLAY_BY_ID, (overlay_id,)).fetchone())
            self.assets._event(db, principal, event_key, operation, request, reverted)
            return reverted

    def _drift_reason(self, brain, overlay) -> str:
        try:
            durable_key, rules = self._identity(brain, overlay['agent_slug'])
        except (OSError, PermissionError, ValueError):
            # Gone, unreadable or undecodable: an overlay like that is never served again.
            return 'agent_unavailable'
        if durable_key != overlay['agent_key']:
            return 'agent_identity_changed'
        return 'owner_rules_changed' if rules != overlay['owner_rules_hash'] else ''

    def reconcile(self, principal) -> list:
        """Suspend every overlay whose assistant disappeared, changed identity or saw its owner
        rules edited."""
        owner_brain = IM._brain(principal)
        if not self._available():
            return []
        with self._reading() as db:
            active = db.execute(
                'SELECT o.*, p.agent_slug FROM improvement_agent_overlays AS o'
                ' JOIN improvement_agent_procedures AS p'
                ' ON p.id = o.procedure_id AND p.brain_id = o.brain_id'
                " WHERE o.brain_id = ? AND o.state = 'active'",
                (owner_brain,),
            ).fetchall()
        suspended = []
        for overlay in active:
            reason = self._drift_reason(owner_brain, overlay)
            if reason:
                with self._writing() as db:
                    touched = db.execute(
                        'UPDATE improvement_agent_overlays'
                        " SET state = 'suspended', reason = ?, generation = generation + 1, updated_at = ?"
                        " WHERE id = ? AND state = 'active' AND generation = ?",
                        (reason, self.clock(), overlay['id'], overlay['generation']),
                    ).rowcount
                    if touched:
                        suspended.append({'overlay_id': overlay['id'], 'reason': reason})
        return suspended


# Serving at prompt time


def effective_procedure(
    root,
    agent_key: str,
    surface: str,
    *,
    agent_text: str,
    memory_text: str,
    session_created_at: float | None = None,
    on_drift=None,
    skill_served: bool = False,
) -> str:
    """Prompt block for this assistant on this surface, or "" to keep canonical behaviour."""
    return effective_overlay(
        root,
        agent_key,
        surface,
        agent_text=agent_text,
        memory_text=memory_text,
        session_created_at=session_created_at,
        on_drift=on_drift,
        skill_served=skill_served,
    )[1]


_ACTIVE_OVERLAY = (
    'SELECT o.id, o.surfaces_json, o.owner_rules_hash, o.created_at, p.text'
    ' FROM improvement_agent_overlays AS o'
    ' JOIN improvement_agent_procedures AS p ON p.id = o.procedure_id AND p.brain_id = o.brain_id'
    " WHERE o.brain_id = ? AND o.agent_key = ? AND o.state = 'active'"
)


def _load_active(database, root, brain, agent_key, skill_served):
    """Read the active overlay from the store through a read-only connection.

    Gives (row, bundled), or None when nothing may be served: the table is missing, or the row is
    a bundle member whose bundle is not served during this turn.
    """
    uri = database.resolve().as_uri() + '?mode=ro'
    reader = sqlite3.connect(uri, uri=True, timeout=5)
    reader.row_factory = sqlite3.Row
    with closing(reader):
        table = reader.execute(
            "SELECT 1 FROM sqlite_master WHERE name='improvement_agent_overlays'"
        ).fetchone()
        if not table:
            return None
        active = reader.execute(_ACTIVE_OVERLAY, (brain, agent_key)).fetchone()
        if active is None:
            return None, False
        import improvement_bundle as bundles

        servable = bundles.allows(
            reader, root, brain, agent_key, 'procedure', active['id'], skill_served=skill_served
        )
        if not servable:
            # M6: a procedure inside a bundle is served only alongside the whole bundle.
            return None
        bundled = bundles.membership(reader, brain, 'procedure', active['id']) is not None
        return active, bundled


def effective_overlay(
    root,
    agent_key: str,
    surface: str,
    *,
    agent_text: str,
    memory_text: str,
    session_created_at: float | None = None,
    on_drift=None,
    skill_served: bool = False,
) -> tuple:
    """(overlay id, prompt block) to serve on this surface, or ("", "") for none.

    `on_drift()` runs when the owner's ground moved beneath an active overlay, so the caller can
    record the suspension (reconcile); without it, undoing the owner's edit would silently revive
    the overlay. `skill_served` means this turn reads the assistant's skill overlay (dashboard
    chat, in-process API engine); a procedure belonging to an M6 bundle is served only then and,
    like its skill half, is not pinned to the session.
    """
    import improvement_activation

    configured = improvement_activation._SOURCES[0]
    if configured is None or not agent_key or surface not in SURFACES:
        return _NO_OVERLAY
    database = configured[0]
    try:
        if not database.is_file():
            return _NO_OVERLAY
        resolved = str(Path(root).resolve(strict=True))
        found = _load_active(database, root, resolved, agent_key, skill_served)
        if found is None:
            return _NO_OVERLAY
        overlay, bundled = found
        if overlay is None or surface not in json.loads(overlay['surfaces_json']):
            return _NO_OVERLAY
        if overlay['owner_rules_hash'] != owner_rules_hash(agent_text, memory_text):
            # The owner edited the assistant; stay canonical until they apply it again.
            if on_drift is not None:
                on_drift()
            return _NO_OVERLAY
        if not bundled and session_created_at is not None:
            if session_created_at < overlay['created_at']:
                # The conversation keeps the procedure it started with.
                return _NO_OVERLAY
        return overlay['id'], prompt_block(overlay['text'])
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f'[improvement agent] {type(exc).__name__}: {exc}', file=sys.stderr)
        return _NO_OVERLAY
