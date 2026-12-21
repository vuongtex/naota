"""Team chat T4: tools/team_perf_bench.py still runs from start to finish.

Run with: python tests/run.py team_perf_bench -v

This is a smoke run with tiny sizes (2 teams, 40 messages, 2 runs). The timings in the report are
not judged; only its shape is.
"""

from _paths import ROOT
import json
import subprocess
import sys
import tempfile
from pathlib import Path

TEAM_ROUTES = {'GET /teams', 'GET /teams/{id}', 'GET /teams/{id}/queue', 'GET /teams/{id}/search'}
BENCH_ARGS = {'--teams': '2', '--messages': '40', '--runs': '2'}

failures = []


def check(name, cond, extra=''):
    line = ('ok   ' if cond else 'FAIL ') + name
    if not cond:
        failures.append(name)
        if extra:
            line += f'  {str(extra)[:400]}'
    print(line)


def run_bench(report_path):
    command = [sys.executable, '-X', 'utf8', str(ROOT / 'tools' / 'team_perf_bench.py')]
    for flag, value in BENCH_ARGS.items():
        command.extend((flag, value))
    command.extend(('--out', str(report_path)))
    return subprocess.run(command, capture_output=True, text=True, encoding='utf-8', timeout=600)


def has_median_and_p95(timing):
    return 'median_ms' in timing and 'p95_ms' in timing


report_file = Path(tempfile.mkdtemp(prefix='team-bench-')) / 'r.json'
bench = run_bench(report_file)
check('script đo chạy xong', bench.returncode == 0, bench.stderr[-800:])

report = {}
if report_file.is_file():
    report = json.loads(report_file.read_text(encoding='utf-8'))
timings = report.get('routes', {})
check(
    'ghi rõ là số đo API phía server trên máy local, kèm máy đo',
    report.get('kind') == 'api_server_side_local'
    and 'VPS' in report.get('note', '')
    and report.get('machine', {}).get('platform'),
    report,
)
check(
    'đo đủ các route nhóm, có trung vị và p95',
    TEAM_ROUTES <= set(timings) and all(has_median_and_p95(t) for t in timings.values()),
    report.get('routes'),
)
open_team = report.get('open_team_loads', {})
check('mở nhóm chỉ tải trang đầu', open_team.get('messages') == 20, report.get('open_team_loads'))
raise SystemExit(1 if failures else 0)
