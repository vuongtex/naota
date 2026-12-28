"""tools/webhook_capture.py: a stored order becomes a fixture without customer data that the rules judge the same."""
import json
import re
import sys
from pathlib import Path

from webhook_testkit import case, raises, run
from webhook_lab import Lab, lab

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import webhook_capture as capture  # noqa: E402

ORDER = {
    "id": 1001, "status": 1, "shop_id": 7, "total": 285000, "cod": 0.5, "is_test": False, "tag": "",
    "items": [{"name": "Bánh SanPhamMau", "quantity": 2}, {"name": "Kẹo", "quantity": 1}],
    "shipping_address": {"full_name": "Nguyễn Lan", "phone": "0912345678", "address": "12 Lê Lợi"},
    "customer": {"email": "lan@example.com", "level": "VIP"},
    "note": "Giao GẤP cho chị Lan 0987654321", "partner": {"api_key": "k-123456789"}, "memo": "gọi Lan",
}
PRIVATE = ("Lan", "0912345678", "0987654321", "example.com", "Lê Lợi", "k-123456789", "VIP")
CONFIG = {
    "rules": {
        "filter": {"all": [
            {"path": "status", "op": "eq", "value": 1},
            {"path": "items[*].name", "op": "contains", "value": "sanphammau", "quantifier": "any", "case_sensitive": False},
            {"path": "note", "op": "contains", "value": "gấp", "case_sensitive": False},
            {"path": "memo", "op": "ne", "value": "huỷ"},
        ]},
        "dedup": {"business_paths": ["shop_id", "id"]},
    },
    "actions": [{"id": "a", "kind": "http", "url": "https://a.vn", "when": {"path": "customer.level", "op": "eq", "value": "VIP"}}],
}


def shape(value):
    if isinstance(value, dict):
        return {k: shape(v) for k, v in value.items()}
    return [shape(v) for v in value] if isinstance(value, list) else type(value).__name__


@case("export")
@lab
async def an_order_loses_its_customer_and_keeps_its_decision(folder):
    async with Lab(folder, with_runner=False) as l:
        hook, token = await l.hook()
        reply = await l.http.post(f"/hooks/{hook}", content=json.dumps(ORDER), headers={
            "Authorization": f"Bearer {token}", "Content-Type": "application/json", "User-Agent": "Shop/1.0"})
        event = reply.json()["event_id"]
    out = Path(folder) / "made" / "order.json"
    made = capture.export(folder, event, "run", out, CONFIG)
    text = out.read_text(encoding="utf-8")
    assert not [p for p in PRIVATE if p in text] and token not in text, text
    kept = made["payload"]
    assert shape(kept) == shape({**ORDER, "cod": kept["cod"]})
    assert [kept[k] for k in ("id", "status", "shop_id", "total", "is_test", "tag")] == [1001, 1, 7, 285000, False, ""]
    assert [i["name"] for i in kept["items"]] == ["Bánh SanPhamMau", "Kẹo"] and kept["note"] == "gấp"
    assert made["not_kept"] == ["customer.level"] and "note" in made["kept_for_rules"]
    config, wrong = Path(folder) / "hook.json", Path(folder) / "wrong.json"
    config.write_text(json.dumps(CONFIG), encoding="utf-8")
    wrong.write_text(json.dumps({**made, "expect": "filtered"}), encoding="utf-8")
    assert capture.main(["check", "--config", str(config), str(out)]) == 0
    assert capture.main(["check", "--config", str(config), str(out), str(wrong)]) == 1
    raises(SystemExit, capture.export, folder, "ev_nothing", "run", out)


@case("captured")
def the_pos_sample_holds_no_contact_and_passes_real_rules():
    path = ROOT / "tests" / "fixtures" / "webhooks" / "captured" / "poscake-order-create.json"
    text = path.read_text(encoding="utf-8")
    assert not re.search(r"[\w.+-]+@[\w-]+\.\w|\b0\d{9}\b|pke\.gg/\w", text)
    name = {"op": "contains", "value": "sanphammau", "quantifier": "any", "case_sensitive": False}

    def decide(*leaves):
        return capture.check({"rules": {"filter": {"all": list(leaves)}}}, [path])[0]["decision"]

    assert decide({"path": "event_type", "op": "eq", "value": "create"}, {"path": "items[*].variation_info.name", **name}) == "run"
    assert decide({"path": "status", "op": "eq", "value": 1}, {"path": "items[*].name", **name}) == "filtered"


if __name__ == "__main__":
    run()
