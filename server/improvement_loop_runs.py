"""Self-learning runs on one user skill, started by the owner (the product side of server/improvement_loop.py).

Next to the skill the owner keeps examples with known answers: `skills/<slug>/examples.json`, a list of
`{"prompt": ..., "expected": ..., "family"?: ...}` that Naota can also write from chat. They are split
deterministically into tuning cases and sealed qualification cases (10 sealed at least, so a verdict is
possible). The loop then runs on the skill BODY alone with the brain's selected engine in text-only mode
(no tools, no MCP, no files), and the report is stored. The improver never receives the frontmatter
(name, description, group...).

Nothing changes before the owner presses Apply. Apply is offered only for a "helped" verdict on a sealed
set that was never used before, keeps a backup under the state folder, and writes the original
frontmatter plus the chosen body only while the skill file still holds the exact bytes the run began
with. System and pack skills are refused.

Each run is a file under `<state>/improvement/loops/<brain-key>/`, one at a time per brain, carrying the
server boot id and a heartbeat. A run still "running" after a restart or a hung engine is marked
interrupted, and the owner may cancel. No setup at all: no key, package or setting beyond the engine the
user already picked.
"""

import hashlib
import json
import re
import secrets
import threading
import time
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

import improvement_loop as L
from improvement_store import ConflictError

# Upper bounds on the examples file the owner keeps next to a skill.
MAX_EXAMPLES, MAX_EXAMPLES_BYTES = 40, 1_000_000
MIN_TUNING = 3
MIN_QUALIFICATION = 10
MAX_PROMPT_CHARS = 6000
# A run silent for fifteen minutes will not come back.
STALE_AFTER_S = 900
_RUN = re.compile(r'ilr_[0-9a-f]{24}')
# Different for every server process.
BOOT_ID = secrets.token_hex(8)

_SUMMARY_KEYS = ('run_id', 'slug', 'state', 'created_at')
_FILE_RETRIES = 20
_FILE_RETRY_PAUSE = 0.05
_BAD_JSON_FEEDBACK = "the answer must be JSON in the skill's format"


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _canonical(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def _norm(value):
    """An answer in comparable form: strings trimmed, keys sorted, lists as sets, booleans tagged."""
    match value:
        case bool():
            # The tag keeps True from ever equalling 1.
            return ('bool', value)
        case dict():
            return {str(key): _norm(item) for key, item in sorted(value.items())}
        case list():
            items = [_norm(item) for item in value]
            with suppress(TypeError):
                items = sorted(items, key=_canonical)
            return items
        case str():
            return value.strip()
    return value


def parse_json_output(text: str):
    body = text.strip()
    if '```' in body:
        # Use the first fenced block and drop a leading "json" language tag.
        body = body.split('```')[1].removeprefix('json')
    starts = [found for found in (body.find('{'), body.find('[')) if found >= 0]
    if not starts:
        raise ValueError('no_json')
    end = max(body.rfind('}'), body.rfind(']'))
    return json.loads(body[min(starts) : end + 1])


def _verdict(ok: bool, wrong_feedback: str, right_feedback: str = 'correct') -> dict:
    feedback = right_feedback if ok else wrong_feedback
    return {'pass': ok, 'score': 1.0 if ok else 0.0, 'feedback': feedback}


def _compare_fields(expected: dict, got: dict) -> dict:
    fields = sorted(expected)
    misses = [
        f'{field}: expected {json.dumps(expected[field], ensure_ascii=False)}, '
        f'got {json.dumps(got.get(field), ensure_ascii=False)}'
        for field in fields
        if _norm(got.get(field)) != _norm(expected[field])
    ]
    feedback = '; '.join(misses)[:1500] if misses else 'all fields correct'
    score = (len(fields) - len(misses)) / max(1, len(fields))
    return {'pass': not misses, 'score': score, 'feedback': feedback}


def _parsed_answer(expected, output: str):
    if expected is None:
        return json.loads(output.strip() or 'null')
    return parse_json_output(output)


def check(case, output: str) -> dict:
    """Structured answers are compared field by field (lists as sets); plain text once trimmed."""
    want = case.answer
    if want is not None and not isinstance(want, (dict, list)):
        same_text = output.strip().casefold() == str(want).strip().casefold()
        return _verdict(same_text, f'expected {want}')
    try:
        answer = _parsed_answer(want, output)
    except Exception:  # noqa: BLE001 - anything unreadable is simply a wrong answer
        return {'pass': False, 'score': 0.0, 'feedback': _BAD_JSON_FEEDBACK}
    if isinstance(want, dict) and isinstance(answer, dict):
        return _compare_fields(want, answer)
    return _verdict(_norm(answer) == _norm(want), 'different answer')


def split_frontmatter(text: str) -> tuple:
    """(the frontmatter block including its fences, the body); only the body goes to the improver.

    A BOM and CRLF endings are cleaned up first, so a file saved on Windows still splits (Apply
    writes LF).
    """
    cleaned = text.lstrip('\ufeff').replace('\r\n', '\n')
    fence = cleaned.find('\n---\n', 4) if cleaned.startswith('---\n') else -1
    if fence <= 0:
        return '', cleaned
    return cleaned[: fence + 5], cleaned[fence + 5 :]


def _example(position: int, item) -> tuple:
    if type(item) is not dict:
        raise ValueError('examples_shape')
    prompt = item.get('prompt')
    well_formed = (
        type(prompt) is str and 'expected' in item and 1 <= len(prompt) <= MAX_PROMPT_CHARS
    )
    if not well_formed:
        raise ValueError('examples_shape')
    return str(item.get('family') or f'example-{position}'), prompt, item['expected']


def _read_examples(path: Path) -> list:
    """(family, prompt, expected) for each example, once size, count and shape have been checked."""
    if not path.is_file():
        raise ValueError('examples_missing')
    if path.stat().st_size > MAX_EXAMPLES_BYTES:
        raise ValueError('examples_too_large')
    entries = json.loads(path.read_text(encoding='utf-8'))
    count_ok = type(entries) is list and (
        MIN_TUNING + MIN_QUALIFICATION <= len(entries) <= MAX_EXAMPLES
    )
    if not count_ok:
        raise ValueError('examples_count')
    examples = []
    families = set()
    for position, item in enumerate(entries, start=1):
        entry = _example(position, item)
        if entry[0] in families:
            raise ValueError('examples_family_repeated')
        families.add(entry[0])
        examples.append(entry)
    return examples


def _numbered(prefix: str, split: str, examples) -> list:
    cases = []
    for number, (family, prompt, expected) in enumerate(examples, start=1):
        cases.append(L.Case(f'{prefix}{number:02d}', family, split, prompt, expected))
    return cases


def load_cases(root: Path, slug: str, consumed: frozenset = frozenset()) -> list:
    """`consumed` holds sealed families that have already judged a candidate of this skill.

    Their answers are out in the open now, so they join the tuning side and the sealed side is
    drawn from fresh families alone.
    """
    examples = _read_examples(Path(root) / 'skills' / slug / 'examples.json')
    # A fixed split by family hash: about a quarter for tuning (at least 3), the rest sealed (at
    # least 10).
    reused = sorted((e for e in examples if e[0] in consumed), key=lambda e: e[0])
    unseen = sorted((e for e in examples if e[0] not in consumed), key=lambda e: _sha256(e[0]))
    take = max(MIN_TUNING - len(reused), len(examples) // 4 - len(reused), 0)
    if len(unseen) - take < MIN_QUALIFICATION:
        raise ValueError('examples_need_fresh_sealed' if reused else 'examples_count')
    tuning_side = reused + unseen[:take]
    return _numbered('t', 'tuning', tuning_side) + _numbered('q', 'qualification', unseen[take:])


def _judged_a_candidate(run) -> bool:
    """A finished run whose sealed set judged something other than the base skill."""
    picked = (run.get('result') or {}).get('chosen')
    return run.get('state') == 'done' and picked not in (None, 'base')


def consumed_families(runs: list, slug: str) -> frozenset:
    """Sealed families of earlier runs on this skill that judged a real candidate."""
    return frozenset(
        family
        for earlier in runs
        if earlier.get('slug') == slug and _judged_a_candidate(earlier)
        for family in earlier.get('sealed_families', [])
    )


def _sealed_families(cases: list) -> list:
    return sorted(case.family for case in cases if case.split == 'qualification')


def sealed_hash(cases: list) -> str:
    pairs = sorted((case.family, case.prompt) for case in cases if case.split == 'qualification')
    return _sha256(json.dumps(pairs, ensure_ascii=False))


def _tuning_count(cases: list) -> int:
    return sum(1 for case in cases if case.split == 'tuning')


def estimate_calls(cases: list, k: int = 1) -> int:
    tuning = _tuning_count(cases)
    # Tuning rolls, the improver's calls, then two arms twice each over the sealed set.
    return tuning * (1 + 3 * k) + 3 * k + 4 * (len(cases) - tuning)


def _summary(run: dict) -> dict:
    return {key: run[key] for key in _SUMMARY_KEYS}


def _start_thread(fn):
    worker = threading.Thread(target=fn, daemon=True, name='naota-improvement-loop')
    worker.start()


def _retry_on_lock(action):
    """Run `action`, retrying while Windows refuses because a poll still has the file open."""
    for _attempt in range(_FILE_RETRIES):
        try:
            return True, action()
        except PermissionError:
            time.sleep(_FILE_RETRY_PAUSE)
    return False, None


class LoopRuns:
    def __init__(
        self,
        state_dir: Path,
        *,
        engines: Callable,
        protected: Callable[[str, str], bool],
        clock: Callable[[], float] = time.time,
        spawn: Callable = None,
    ):
        """`engines(brain)` returns (solve, improve) for the brain's chosen engine in text-only mode
        and raises when that engine cannot run that way. `protected(brain, slug)` is True for
        system and pack skills."""
        self.root = Path(state_dir)
        self.engines = engines
        self.protected = protected
        self.clock = clock
        self.spawn = spawn or _start_thread
        self._guard = threading.Lock()
        self._stop_requested = set()
        # Runs with a worker inside this process; these are never marked interrupted.
        self._local = set()

    # Run files

    def _folder(self, brain: str) -> Path:
        folder = self.root.joinpath('improvement', 'loops', _sha256(brain)[:24])
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def _store(self, brain, run):
        target = self._folder(brain) / f'{run["run_id"]}.json'
        partial = target.with_name(f'{target.name}.{threading.get_ident()}.tmp')
        partial.write_bytes(json.dumps(run, ensure_ascii=False, indent=1).encode('utf-8'))
        replaced, _nothing = _retry_on_lock(lambda: partial.replace(target))
        if not replaced:
            partial.replace(target)

    def _load_file(self, path: Path):
        try:
            _loaded, data = _retry_on_lock(lambda: json.loads(path.read_text(encoding='utf-8')))
        except (OSError, ValueError):
            # Half written or already gone: leave it out this time.
            return None
        return data

    def _is_abandoned(self, run) -> bool:
        if run.get('state') != 'running' or run['run_id'] in self._local:
            return False
        if run.get('boot_id') == BOOT_ID:
            return self.clock() - run.get('heartbeat_at', 0) > STALE_AFTER_S
        return True

    def _runs(self, brain: str) -> list:
        listed = []
        for path in self._folder(brain).glob('ilr_*.json'):
            record = self._load_file(path)
            if record is None:
                continue
            if self._is_abandoned(record):
                # Such a run never returns after a restart or a hung engine; it must not block.
                record.update(state='failed', error='interrupted', finished_at=self.clock())
                self._store(brain, record)
            listed.append(record)
        return sorted(listed, key=lambda record: record['created_at'], reverse=True)

    def get(self, brain: str, run_id: str) -> dict:
        if not (type(run_id) is str and _RUN.fullmatch(run_id)):
            raise ValueError('invalid_loop_run')
        for record in self._runs(brain):
            if record['run_id'] == run_id:
                return record
        raise PermissionError('loop_run_unavailable')

    @staticmethod
    def _skill_router(slug):
        import skill_router

        if not (type(slug) is str and skill_router.valid_file_slug(slug)):
            raise ValueError('invalid_skill')
        return skill_router

    def _examples_view(self, brain, slug, history) -> dict:
        try:
            cases = load_cases(Path(brain), slug, consumed_families(history, slug))
        except (OSError, ValueError) as problem:
            return {'ok': False, 'reason': str(problem)}
        return {
            'ok': True,
            'tuning': _tuning_count(cases),
            'qualification': len(_sealed_families(cases)),
            'estimated_calls': estimate_calls(cases),
        }

    def status(self, brain: str, slug: str) -> dict:
        router = self._skill_router(slug)
        history = [record for record in self._runs(brain) if record.get('slug') == slug]
        examples = self._examples_view(brain, slug, history)
        return {
            'examples': examples,
            'protected': bool(self.protected(brain, slug)),
            'exists': router.read_skill_asset(Path(brain), slug) is not None,
            'runs': history[:10],
        }

    # Starting and running

    def _new_run(self, slug, event_key, k, skill, cases, history) -> dict:
        seal = sealed_hash(cases)
        seal_used = any(
            earlier.get('slug') == slug
            and earlier.get('sealed_hash') == seal
            and _judged_a_candidate(earlier)
            for earlier in history
        )
        created = self.clock()
        return {
            'run_id': 'ilr_' + secrets.token_hex(12),
            'slug': slug,
            'state': 'running',
            'k': int(k),
            'event_key': event_key,
            'base_hash': skill.content_hash,
            'sealed_hash': seal,
            'sealed_reused': seal_used,
            'sealed_families': _sealed_families(cases),
            'boot_id': BOOT_ID,
            'created_at': created,
            'heartbeat_at': self.clock(),
            'estimated_calls': estimate_calls(cases, k),
            'progress': [],
            'result': None,
            'error': '',
        }

    def start(self, brain: str, slug: str, *, event_key: str, k: int = 1) -> dict:
        router = self._skill_router(slug)
        if self.protected(brain, slug):
            raise PermissionError('skill_protected')
        skill = router.read_skill_asset(Path(brain), slug)
        if skill is None:
            raise PermissionError('skill_unavailable')
        try:
            text = skill.content.decode('utf-8')
        except UnicodeDecodeError:
            raise ValueError('skill_not_utf8') from None
        frontmatter, body = split_frontmatter(text)
        # This raises when the chosen engine cannot run text-only.
        solve, improve = self.engines(brain)
        with self._guard:
            history = self._runs(brain)
            repeat = next((old for old in history if old.get('event_key') == event_key), None)
            if repeat is not None:
                # The exact same request arrived again.
                return _summary(repeat)
            if any(old.get('state') == 'running' for old in history):
                raise ConflictError('loop_run_busy')
            cases = load_cases(Path(brain), slug, consumed_families(history, slug))
            run = self._new_run(slug, event_key, k, skill, cases, history)
            self._local.add(run['run_id'])
            self._store(brain, run)
        self.spawn(lambda: self._work(brain, run, cases, solve, improve, frontmatter, body))
        return _summary(run)

    def _progress_saver(self, brain, run):
        def on_event(kind, data):
            note = {'kind': kind}
            note.update((key, value) for key, value in data.items() if key != 'tuning')
            run['progress'].append(note)
            run['heartbeat_at'] = self.clock()
            # Progress is a nicety only; the run goes on and stores its result at the end.
            with suppress(OSError):
                self._store(brain, run)

        return on_event

    def _finished_result(self, run, outcome, frontmatter, body) -> dict:
        report = dict(outcome.report)
        if run['sealed_reused'] and report.get('verdict') == 'helped':
            # This sealed set already judged an earlier candidate, so a repeat proves nothing.
            report.update(verdict='inconclusive', reason='sealed_set_reused')
        result = outcome.to_dict()
        result['report'] = report
        result['chosen_text'] = frontmatter + outcome.versions.get(outcome.chosen, body)
        return result

    def _work(self, brain, run, cases, solve, improve, frontmatter, body):
        run_id = run['run_id']
        try:
            outcome = L.Loop(
                cases,
                solve=solve,
                improve=improve,
                check=check,
                width=3,
                on_event=self._progress_saver(brain, run),
                stop=lambda: run_id in self._stop_requested,
            ).run(body, k=run['k'], qualification_repeats=2)
            run['result'] = self._finished_result(run, outcome, frontmatter, body)
            run['state'] = 'done'
        except L.LoopStopped:
            run.update(state='cancelled', error='owner_cancel')
        except L.EngineUnavailable as problem:
            run.update(state='failed', error=f'engine_unavailable: {problem}'[:300])
        except Exception as problem:  # noqa: BLE001 - the failure is reported, nothing gets applied
            run.update(state='failed', error=f'{type(problem).__name__}: {problem}'[:300])
        run['finished_at'] = self.clock()
        self._stop_requested.discard(run_id)
        self._local.discard(run_id)
        # If this fails the heartbeat lapses and the next read marks the run interrupted.
        with suppress(OSError):
            self._store(brain, run)

    def cancel(self, brain: str, run_id: str) -> dict:
        record = self.get(brain, run_id)
        if record.get('state') != 'running':
            raise ConflictError('loop_run_not_running')
        self._stop_requested.add(run_id)
        record['cancel_requested'] = True
        self._store(brain, record)
        return {'run_id': run_id, 'cancelling': True}

    # Applying the chosen text

    def _applicable(self, brain, record) -> None:
        if record.get('applied_at') or not _judged_a_candidate(record):
            raise PermissionError('loop_run_nothing_to_apply')
        verdict = ((record.get('result') or {}).get('report') or {}).get('verdict')
        if verdict != 'helped':
            # Per the spec, inconclusive, hurt or a regression all leave the skill alone.
            raise PermissionError(f'loop_run_{verdict or "unknown"}')
        if self.protected(brain, record['slug']):
            raise PermissionError('skill_protected')

    def apply(self, brain: str, run_id: str) -> dict:
        """Put the chosen text into the owner's skill: helped verdicts only, onto unchanged bytes."""
        import skill_router

        with self._guard:
            record = self.get(brain, run_id)
            result = record.get('result') or {}
            self._applicable(brain, record)
            slug = record['slug']

            def still_original(asset):
                return asset is not None and asset.content_hash == record['base_hash']

            skill = skill_router.read_skill_asset(Path(brain), slug)
            if not still_original(skill):
                raise ConflictError('loop_run_skill_changed')
            backups = self._folder(brain) / 'backups'
            backups.mkdir(exist_ok=True)
            backup = backups / f'{slug}-{run_id}.md'
            backup.write_bytes(skill.content)
            target = Path(brain) / skill.relative_path
            partial = target.with_name(f'{target.name}.{run_id}.tmp')
            # LF line ends always, CRLF never, Windows included.
            partial.write_bytes((result['chosen_text'].rstrip() + '\n').encode('utf-8'))
            if not still_original(skill_router.read_skill_asset(Path(brain), slug)):
                partial.unlink(missing_ok=True)
                raise ConflictError('loop_run_skill_changed')
            partial.replace(target)
            record['applied_at'] = self.clock()
            record['backup'] = str(backup)
            self._store(brain, record)
            return {'run_id': run_id, 'applied': True, 'backup': backup.name}
