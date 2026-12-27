"""Shared by the usage tests: a temporary machine with logs, a clock and a price table."""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "server"), str(ROOT / "server" / "routes")]

from usage_common import UsageHost  # noqa: E402
from usage_service import UsageService  # noqa: E402

VN = timezone(timedelta(hours=7))
PRICES = {"_note": {"in": 99}, "claude-opus": {"in": 15, "out": 75, "cache_read": 1.5, "cache_write": 18.75},
          "claude-opus-5": {"in": 5, "out": 25, "cache_read": 0.5, "cache_write": 6.25},
          "claude-opus-5-5": {"in": 4, "out": 20, "cache_read": 0.4, "cache_write": 5},
          "deepseek": {"in": 0.14, "out": 0.28, "cache_read": 0, "cache_write": 0},
          "deepseek-r1": {"in": 0.55, "out": 2.19, "cache_read": 0, "cache_write": 0},
          "gpt-5": {"in": 1, "out": 10, "cache_read": 0.1, "cache_write": 0}}
_KEPT = ("team_id", "task_id", "turn_id", "execution_id", "attempt", "role", "cli_session_id", "cli_session_new",
         "experiment_id", "trial_id", "operation_id")


def clean(raw):
    return {key: raw[key] for key in _KEPT if key in raw} or None if isinstance(raw, dict) else None


class Machine:
    """Logs are written through helpers; `service()` starts the app anew on the same disk."""

    def __init__(self, now="2026-06-10T14:20", **handed):
        self.dir = Path(tempfile.mkdtemp(prefix="usage-"))
        self.state, self.claude, self.codex = (self.dir / name for name in ("state", "claude", "codex"))
        for folder in (self.state, self.claude, self.codex):
            folder.mkdir()
        self.prices = self.dir / "usage_pricing.json"
        self.prices.write_text(json.dumps({"prices": PRICES}), encoding="utf-8")
        self.at(now)
        self.zone, self.settings, self.sent, self.handed, self.services = VN, {}, [], handed, []

    def at(self, text):
        self.now = datetime.fromisoformat(text).replace(tzinfo=VN).timestamp()

    def ts(self, text):
        return datetime.fromisoformat(text).replace(tzinfo=VN).timestamp()

    def service(self, **handed):
        def notify(text, **about):
            self.sent.append((text, about))
        given = dict(state_dir=self.state, pricing_file=self.prices, clean_execution=clean, clock=lambda: self.now,
                     timezone=lambda: self.zone, read_settings=lambda: self.settings,
                     write_settings=self.settings.update, notify=notify)
        os.environ["NAOTA_CLAUDE_PROJECTS_DIR"], os.environ["NAOTA_CODEX_SESSIONS_DIR"] = map(
            str, (self.claude, self.codex))
        service = UsageService(UsageHost(**{**given, **self.handed, **handed}))
        self.services.append(service)
        return service

    # logs
    def line(self, when="2026-06-10T09:00", call="m1", session="s1", new=10, out=5, read=100, write=0,
             model="claude-opus-5", entry="sdk-py", side=False, cwd="/home/a/shop", **more):
        usage = {"input_tokens": new, "output_tokens": out, "cache_read_input_tokens": read,
                 "cache_creation_input_tokens": write}
        stamp = datetime.fromtimestamp(self.ts(when), timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.250Z")
        return {"type": "assistant", "sessionId": session, "timestamp": stamp, "cwd": cwd, "entrypoint": entry,
                "isSidechain": side, "uuid": f"u-{call}", "message": {"id": call, "model": model, "usage": usage,
                                                                    "content": [{"type": "text", "text": "x"}]}, **more}

    def log(self, name, *lines, mode="a", tail="\n"):
        path = self.claude / name
        path.parent.mkdir(parents=True, exist_ok=True)
        text = "".join((row if isinstance(row, str) else json.dumps(row, ensure_ascii=False)) + "\n" for row in lines)
        with open(path, mode, encoding="utf-8", newline="\n") as file:
            file.write(text if tail else text[:-1])
        return path

    def event(self, provider="openrouter", new=300, out=100, model="deepseek-r1", when="2026-06-10T09:00", **more):
        row = {"ts": self.ts(when), "day": when[:10], "provider": provider, "model": model, "in": new, "out": out,
               "cost": 0, **more}
        with open(self.state / "usage-events.jsonl", "a", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(row) + "\n")
        return row

    def rollout(self, name, *records, cwd="/w/shop", model="gpt-5"):
        path = self.codex / "2026" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        rows = [{"type": "session_meta", "payload": {"cwd": cwd}}, {"type": "turn_context", "payload": {"model": model}}]
        for when, usage in records:
            stamp = datetime.fromtimestamp(self.ts(when), timezone.utc).isoformat()
            rows.append({"timestamp": stamp, "type": "event_msg", "payload": {
                "type": "token_count", "info": usage and {"total_token_usage": usage}}})
        path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        return path

    def sql(self, text, *values):
        conn = sqlite3.connect(self.state / "usage_index.db")
        try:
            rows = conn.execute(text, values).fetchall()
            conn.commit()
            return rows
        finally:
            conn.close()

    def close(self):
        for service in self.services:
            service.close()
        shutil.rmtree(self.dir, ignore_errors=True)


def equal(found, wanted, note=""):
    assert found == wanted, f"{note} found {found!r}, wanted {wanted!r}"


def run(space):
    """Run every test_* taking a machine; exit code 1 when any fails."""
    failed = 0
    tests = [(name, test) for name, test in space.items() if name.startswith("test_")]
    for name, test in tests:
        machine = Machine()
        try:
            test(machine)
        except Exception:
            failed += 1
            print("FAIL", name)
            traceback.print_exc()
        finally:
            machine.close()
    print(f"{len(tests) - failed}/{len(tests)} passed")
    sys.exit(bool(failed))
