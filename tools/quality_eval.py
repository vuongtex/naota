"""Quality eval: do Naota's answers stay as good after a token saving? (2026-11-17)

Usage:

    python tools/quality_eval.py run                  # the sample set, Naota CLI profile
    python tools/quality_eval.py run --set my_set.json --repeat 2 --out before.json
    python tools/quality_eval.py compare before.json after.json   # exits 1 if a task regressed

Why it exists: the owner asked on 17/11/2026 for savings that leave results untouched ("anh cần
vừa tiết kiệm và vừa không ảnh hưởng đến chất lượng kết quả"). Token use is measured elsewhere;
this tool measures answer quality. Every task of a set goes to a RUNNING Naota over the /chat
endpoint the CLI also uses (the token comes from `naota login`, or from NAOTA_URL plus
NAOTA_TOKEN), each in its own fresh session. For every answer it keeps:

  - the text, plus the share of the task's key facts it mentions. Each `must` entry lists the
    spellings that count, compared without accents or case (key-fact coverage in the style of
    Graphify);
  - any forbidden string it contains (`must_not`, such as the em dash the owner banned);
  - the seconds taken and, when Naota runs on this same machine, the tokens of the turn, taken
    from the lines added to usage-events.jsonl meanwhile. Background jobs that run at the same
    time are included, so measure on an idle machine.

Run the set once before a change and once after it (or with a saving off, then on, e.g.
NAOTA_RESULT_REPEAT_REFS=0 and a restart), then call `compare`. It prints, per task, the token
change and the coverage change, and flags WORSE when coverage fell or a banned string showed up.
Models vary from run to run, so --repeat 2 or 3 smooths that out. The answers of both runs are
also written side by side to a .txt beside the second file, easy to read on a phone.

tools/eval/sample_set.json only carries generic tasks. The useful tasks are the owner's own:
copy that file and fill it with real questions and the facts a good answer has to include.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import statistics
import sys
import time
import unicodedata
import uuid
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SET = ROOT / 'tools' / 'eval' / 'sample_set.json'

_LOCAL_HOSTS = ('127.0.0.1', 'localhost', '::1')


def fold(text: str) -> str:
    """Accent-free lowercase, so "Đơn hàng" matches "don hang"."""
    plain = str(text or '').replace('đ', 'd').replace('Đ', 'D')
    decomposed = unicodedata.normalize('NFD', plain)
    kept = (char for char in decomposed if unicodedata.category(char) != 'Mn')
    return ''.join(kept).lower()


def score(answer: str, must: list, must_not: list) -> dict:
    """Coverage of the key facts, the facts missed, and the banned strings present."""
    haystack = fold(answer)
    facts = [fact if isinstance(fact, list) else [fact] for fact in must or []]
    # A fact counts when any one of its spellings shows up; a miss is named by its first one.
    absent = [forms[0] for forms in facts if not any(fold(form) in haystack for form in forms)]
    present = [banned for banned in (must_not or []) if banned and banned in answer]
    coverage = round((len(facts) - len(absent)) / len(facts), 3) if facts else 1.0
    return {'coverage': coverage, 'missing': absent, 'violations': present}


def _cli_profile() -> dict:
    """The Naota CLI profile picked by NAOTA_PROFILE or the config's default; {} if unreadable."""
    config_file = Path.home() / '.naota' / 'config.json'
    try:
        config = json.loads(config_file.read_text(encoding='utf-8'))
        chosen = os.getenv('NAOTA_PROFILE') or config.get('default') or ''
        found = (config.get('profiles') or {}).get(chosen)
    except (OSError, ValueError):
        found = None
    return found or {}


def profile(url: str, token: str) -> tuple[str, str]:
    """Pick URL and token from the flags, then NAOTA_URL/NAOTA_TOKEN, then the CLI profile."""
    saved = {} if url and token else _cli_profile()
    url = url or os.getenv('NAOTA_URL') or saved.get('url') or ''
    token = token or os.getenv('NAOTA_TOKEN') or saved.get('token') or ''
    return url.rstrip('/'), token


class UsageWindow:
    """Sum the tokens appended to usage-events.jsonl from start() to stop().

    Only possible when Naota runs on this machine; otherwise there is no file to read.
    """

    def __init__(self, state_dir: Path | None):
        self.path = state_dir / 'usage-events.jsonl' if state_dir else None
        self.offset = 0

    def _exists(self) -> bool:
        return bool(self.path) and self.path.is_file()

    def start(self) -> None:
        """Remember where the file ends now; later lines belong to this window."""
        size = 0
        if self._exists():
            with contextlib.suppress(OSError):
                size = self.path.stat().st_size
        self.offset = size

    def _appended(self) -> str | None:
        try:
            with self.path.open('rb') as handle:
                handle.seek(self.offset)
                return handle.read().decode('utf-8', 'replace')
        except OSError:
            return None

    def stop(self) -> tuple[int | None, int | None]:
        """Input and output tokens of the events written since start(); None when unreadable."""
        appended = self._appended() if self._exists() else None
        if appended is None:
            return None, None
        events = []
        for line in appended.splitlines():
            with contextlib.suppress(ValueError):
                events.append(json.loads(line))
        spent_in = sum(int(event.get('in') or 0) for event in events)
        spent_out = sum(int(event.get('out') or 0) for event in events)
        return spent_in, spent_out


def _state_dir(args, url: str) -> Path | None:
    if args.state_dir:
        return Path(args.state_dir)
    if (urlparse(url).hostname or '') not in _LOCAL_HOSTS:
        return None
    return Path(os.getenv('NAOTA_STATE_DIR') or ROOT / 'server')


def _ask(client, httpx, url: str, headers: dict, form: dict) -> dict:
    """POST one question; a failure becomes a not-ok body carrying the reason."""
    try:
        response = client.post(url + '/chat', headers=headers, data=form)
        if response.status_code != 200:
            return {'ok': False, 'text': f'HTTP {response.status_code}'}
        return response.json()
    except (httpx.HTTPError, ValueError) as error:
        return {'ok': False, 'text': f'{type(error).__name__}: {error}'}


def _mean(tries: list, key: str):
    known = [attempt[key] for attempt in tries if attempt[key] is not None]
    return round(statistics.mean(known), 3) if known else None


def _summarize(task: dict, tries: list) -> dict:
    return {
        'id': task['id'],
        'ask': task['ask'],
        'tries': tries,
        'coverage': _mean(tries, 'coverage'),
        'tokens_in': _mean(tries, 'tokens_in'),
        'tokens_out': _mean(tries, 'tokens_out'),
        'seconds': _mean(tries, 'seconds'),
        'violations': sorted({banned for attempt in tries for banned in attempt['violations']}),
        'failed': sum(1 for attempt in tries if not attempt['ok']),
    }


def _report_line(row: dict) -> str:
    tokens = '' if row['tokens_in'] is None else f"  in {int(row['tokens_in']):,} tok"
    banned = f"  BANNED {row['violations']}" if row['violations'] else ''
    failed = f"  {row['failed']} failed" if row['failed'] else ''
    return f"  {row['id']:<22} coverage {row['coverage']:.2f}{tokens}  {row['seconds']}s" + (
        banned + failed
    )


def _one_try(ask, window: UsageWindow, task: dict, form: dict) -> dict:
    """Ask once inside a usage window; the answer, its timing, its tokens and its score."""
    window.start()
    began = time.time()
    body = ask(form)
    seconds = round(time.time() - began, 1)
    tokens_in, tokens_out = window.stop()
    answer = str(body.get('text') or '')
    attempt = {'ok': bool(body.get('ok', False)), 'seconds': seconds}
    attempt.update(tokens_in=tokens_in, tokens_out=tokens_out, answer=answer)
    attempt.update(score(answer, task.get('must'), task.get('must_not')))
    return attempt


def _selected_tasks(a) -> list:
    spec = json.loads(Path(a.set).read_text(encoding='utf-8'))
    every = spec.get('tasks') or []
    if not a.only:
        return list(every)
    wanted = a.only.split(',')
    return [task for task in every if task.get('id') in wanted]


def run(a) -> int:
    # httpx lives in Naota's own venv; importing it here keeps `compare` usable anywhere.
    import httpx

    url, token = profile(a.url, a.token)
    if not url:
        print(
            'No Naota to ask: run `naota login <url>` first, or pass --url and --token.',
            file=sys.stderr,
        )
        return 2
    tasks = _selected_tasks(a)
    window = UsageWindow(_state_dir(a, url))
    run_id = time.strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:4]
    headers = {'User-Agent': 'naota-quality-eval'}
    headers.update({'Authorization': 'Bearer ' + token} if token else {})
    unknown = '' if window.path else ' (tokens unknown: Naota is not on this machine)'
    print(f'run {run_id}: {len(tasks)} tasks x {a.repeat} on {url}' + unknown)
    rows = []
    with httpx.Client(timeout=a.timeout) as client:

        def ask(form):
            return _ask(client, httpx, url, headers, form)

        for task in tasks:
            session_prefix = f"eval-{run_id}-{task['id']}"
            attempts = [
                _one_try(
                    ask,
                    window,
                    task,
                    {
                        'message': task['ask'],
                        'brain': a.brain,
                        'session': f'{session_prefix}-{number}',
                        'host': 'quality-eval',
                    },
                )
                for number in range(a.repeat)
            ]
            rows.append(_summarize(task, attempts))
            print(_report_line(rows[-1]))
    out = Path(a.out or f'quality-{run_id}.json')
    document = {'run': run_id, 'url': url, 'set': str(a.set), 'repeat': a.repeat, 'tasks': rows}
    out.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f'written: {out}')
    return 0


def _load_run(path) -> dict:
    return json.loads(Path(path).read_text(encoding='utf-8'))


def _regressed(earlier: dict, later: dict) -> bool:
    """Coverage fell, or a banned string appeared that the earlier run did not have."""
    if later['coverage'] < earlier['coverage'] - 1e-9:
        return True
    return bool(set(later['violations']) - set(earlier['violations']))


def _side_by_side(task: dict, earlier: dict, verdict: str) -> str:
    return (
        f"### {task['id']}  ({verdict})\n{task['ask']}\n\n--- before ---\n"
        f"{earlier['tries'][0]['answer']}\n\n--- after ---\n{task['tries'][0]['answer']}\n"
    )


def compare(a) -> int:
    earlier_run = _load_run(a.before)
    later_run = _load_run(a.after)
    by_id = {task['id']: task for task in earlier_run['tasks']}
    regressions = 0
    sections = []
    tokens_before = tokens_after = 0
    print(f"{'task':<22}{'coverage':>17}{'tokens in':>24}  verdict")
    for task in later_run['tasks']:
        earlier = by_id.get(task['id'])
        if not earlier:
            # A task the earlier run never asked has nothing to compare with.
            continue
        coverage = f"{earlier['coverage']:.2f} -> {task['coverage']:.2f}"
        tokens = ''
        old_in, new_in = earlier.get('tokens_in'), task.get('tokens_in')
        if old_in is not None and new_in is not None:
            tokens_before += old_in
            tokens_after += new_in
            change = (new_in - old_in) * 100 / old_in if old_in else 0.0
            tokens = f'{int(old_in):,} -> {int(new_in):,} ({change:+.0f}%)'
        worse = _regressed(earlier, task)
        regressions += worse
        verdict = 'WORSE' if worse else 'ok'
        print(f"{task['id']:<22}{coverage:>17}{tokens:>24}  {verdict}")
        sections.append(_side_by_side(task, earlier, verdict))
    if tokens_before:
        percent = (tokens_after - tokens_before) * 100 / tokens_before
        print(
            f'\ntotal input tokens: {int(tokens_before):,} -> {int(tokens_after):,} '
            f'({percent:+.1f}%)'
        )
    print(f'tasks worse: {regressions}')
    side = Path(a.after).with_suffix('.compare.txt')
    side.write_text('\n'.join(sections), encoding='utf-8')
    print(f'answers side by side: {side}')
    return 1 if regressions else 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest='cmd', required=True)
    asker = commands.add_parser('run', help='send every task of a set to a running Naota')
    asker.add_argument('--set', default=str(DEFAULT_SET))
    asker.add_argument('--only', default='', help='comma-separated task ids')
    asker.add_argument('--repeat', type=int, default=1)
    asker.add_argument('--brain', default=os.getenv('NAOTA_BRAIN', ''))
    asker.add_argument('--url', default='')
    asker.add_argument('--token', default='')
    asker.add_argument(
        '--state-dir', default='', help='Naota state folder, to read token usage (local Naota only)'
    )
    asker.add_argument('--timeout', type=float, default=900.0)
    asker.add_argument('--out', default='')
    judge = commands.add_parser('compare', help='compare two runs of the same set')
    judge.add_argument('before')
    judge.add_argument('after')
    return parser


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    return run(args) if args.cmd == 'run' else compare(args)


if __name__ == '__main__':
    raise SystemExit(main())
