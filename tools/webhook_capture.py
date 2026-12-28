"""Turn one stored webhook delivery into a test fixture without customer data, and check fixtures against rules.

    python tools/webhook_capture.py export --state-dir <STATE_DIR> --event ev_... --expect run \\
        --config hook.json --out tests/fixtures/webhooks/captured/poscake-order.json
    python tools/webhook_capture.py check --config hook.json tests/fixtures/webhooks/captured/*.json

`export` keeps what the dashboard shows and replaces the rest by filler of the same type, so paths, types
and list lengths stay. With `--config` (a file holding {"rules": {...}, "actions": [...]}) a hidden text that
the rules read is replaced by one of the owner's own constants that gets the same answers. Read the file
before committing it. `check` judges each fixture and exits 1 when a decision is not the expected one.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "server"))
import webhook_masking as masking  # noqa: E402
import webhook_rules as rules_of  # noqa: E402
from webhook_json import dumps, is_number, parse_body, plain  # noqa: E402

FILLER = 12
DECISIONS = ("run", "filtered", "invalid", "duplicate")
# Free text may be judged by the rules; only a constant of the owner ever goes back into it.
FREE_TEXT = masking.words_of("note notes message comment content description") + ["ghichu"]


def is_closed(name):
    """A cell about a person, an identity number or a key: nothing the rules say brings it back."""
    if set(masking.words_of(name)) & set(FREE_TEXT):
        return False
    cell = masking._cell(name)
    return cell.secret or cell.identity or cell.person_of_goods


def filler(value, secret=False):
    if value is None or value == "" or isinstance(value, bool):
        return value
    if secret:
        return "REDACTED"
    return "x" * min(len(value), FILLER) if isinstance(value, str) else 0


def scrub(value, shown):
    """`value` where the masked view `shown` has the same leaf, filler elsewhere."""
    if isinstance(value, dict):
        if shown == masking.SECRET:
            return {k: scrub(v, shown) for k, v in value.items()}
        return {k: scrub(v, s) for (k, v), s in zip(value.items(), shown.values(), strict=True)}
    if isinstance(value, list):
        if shown == masking.SECRET:
            return [scrub(v, shown) for v in value]
        return [scrub(v, s) for v, s in zip(value, shown, strict=True)]
    return value if value == shown or is_number(value) and str(value) == shown else filler(value, shown == masking.SECRET)


def conditions(node):
    """Every {path, op, ...} inside a condition tree."""
    if isinstance(node, dict):
        if "op" in node:
            yield node
        for child in node.values():
            yield from conditions(child)
    elif isinstance(node, list):
        for child in node:
            yield from conditions(child)


def read_paths(rules, actions):
    """{path: the conditions on it} for everything the rules and the actions' `when` look at."""
    out = {}
    trees = [rules.get("filter")] + [rules_of.check_filter(a["when"], "when", lenient=True) for a in actions or [] if a.get("when")]
    for leaf in conditions(trees):
        out.setdefault(leaf["path"], []).append(leaf)
    others = [*rules.get("schema", {}).get("fields", {}), rules.get("correlation")]
    others += [spec.get("path") for spec in rules.get("mapping", {}).values()]
    others += [part.get("path") for part in rules.get("dedup", {}).get("parts", [])]
    for path in filter(None, others):
        out.setdefault(path, [])
    return out


def stand_in(value, leaves):
    """What may replace a hidden value: harmless, and judged by every condition as the real one is. None: nothing."""
    if is_number(value):
        return value if masking.mask_text(value) == str(value) else None
    if not isinstance(value, str):
        return None

    def answers(text):
        return [rules_of._test_one(leaf, text, "")[0] for leaf in leaves]

    wanted = [w for leaf in leaves for w in (leaf["value"] if isinstance(leaf.get("value"), list) else [leaf.get("value")])]
    wanted = [w for w in wanted if isinstance(w, str) and w]
    for text in [*wanted, " ".join(wanted), filler(value)]:
        if text and masking.mask_text(text) == text and answers(text) == answers(value):
            return text
    return None


def put_back(clean, real, segments, leaves):
    """(the tree with the hidden values at one path replaced, did all of them get a stand-in)."""
    if not segments:
        if isinstance(real, (dict, list)) or clean == real:
            return clean, True
        text = stand_in(real, leaves) if leaves else None
        return (clean, False) if text is None else (text, True)
    head, rest = segments[0], segments[1:]
    if isinstance(real, dict) and head in real:
        child, ok = put_back(clean[head], real[head], rest, leaves)
        return {**clean, head: child}, ok
    if isinstance(real, list) and not isinstance(head, str):
        spots = range(len(real)) if head is None else [head] if head < len(real) else []
        clean, results = list(clean), []
        for i in spots:
            clean[i], ok = put_back(clean[i], real[i], rest, leaves)
            results.append(ok)
        return clean, all(results)
    return clean, True


def _load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def export(state_dir, event_id, expect, out, config=None):
    from webhook_store import Store
    import time

    store = Store(str(state_dir), time.time)
    store.open()
    try:
        event = store.one("SELECT * FROM events WHERE id=?", (event_id,))
    finally:
        store.close()
    if event is None:
        raise SystemExit(f"no event {event_id} in {state_dir}")
    content_type = event["content_type"] or "application/json"
    real = parse_body(bytes(event["body"]), content_type)
    if isinstance(real, dict) and list(real) == ["_text"]:
        raise SystemExit(f"event {event_id} is plain text: only JSON and form bodies are exported")
    payload = scrub(real, masking.Masker().document(real))
    kept, refused = [], []
    if config:
        rules = rules_of.normalize(config.get("rules") or {}, lenient=True)
        for path, leaves in sorted(read_paths(rules, config.get("actions")).items()):
            segments = rules_of.parse_path(path)
            closed = any(is_closed(s) for s in segments if isinstance(s, str))
            changed, ok = (payload, False) if closed else put_back(payload, real, segments, leaves)
            if ok:
                payload = changed
            (kept if ok else refused).append(path)
    headers = {k: "REDACTED" if masking._cell(k).secret else masking.mask_text(v)
               for k, v in json.loads(event["headers"] or "{}").items()}
    out = Path(out)
    fixture = {
        "name": out.stem, "origin": f"CAPTURED on staging from event {event_id}, customer fields and credentials replaced",
        "content_type": content_type, "headers": headers, "payload": plain(payload), "expect": expect,
        "kept_for_rules": kept, "not_kept": refused,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps(fixture, indent=1) + "\n", encoding="utf-8")
    return fixture


def check(config, fixtures):
    rules, rows = rules_of.normalize(config.get("rules") or {}), []
    for path in fixtures:
        fixture = _load(path)
        verdict = rules_of.evaluate(rules, json.dumps(fixture["payload"], ensure_ascii=False).encode(), "application/json")
        want = fixture.get("expect") or ""
        rows.append({"fixture": str(path), "expect": want, "decision": verdict["decision"], "reason": verdict["reason"],
                     "ok": want in ("", verdict["decision"])})
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("export")
    for flag in ("--state-dir", "--event", "--out"):
        one.add_argument(flag, required=True)
    one.add_argument("--expect", required=True, choices=DECISIONS)
    one.add_argument("--config")
    two = commands.add_parser("check")
    two.add_argument("--config", required=True)
    two.add_argument("fixtures", nargs="+")
    args = parser.parse_args(argv)
    config = _load(args.config) if args.config else None
    if args.command == "export":
        made = export(args.state_dir, args.event, args.expect, args.out, config)
        print(f"written {args.out}: read it before committing (headers {sorted(made['headers'])}; "
              f"kept for the rules {made['kept_for_rules']}; not kept {made['not_kept']})")
        return 0
    rows = check(config, args.fixtures)
    for row in rows:
        why = f" ({row['reason']})" if row["reason"] else ""
        print(f"{'ok' if row['ok'] else 'FAIL':5}{row['fixture']}: expected {row['expect']}, got {row['decision']}{why}")
    return 0 if all(row["ok"] for row in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
