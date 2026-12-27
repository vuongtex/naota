"""Cash, plan, cap, brake, saving levels, marks, the Monday letter (T1 to T17)."""
import json

from usage_kit import equal, run  # first: it sets the import path

from fastapi import FastAPI
from fastapi.testclient import TestClient

import usage_marks
from usage import build_usage_router
from usage_money import forecast, plan_verdict, tokens_in_words

PRICE = {"prices": {"cash": {"in": 1}, "plan": {"in": 1}, "warm": {"in": 5, "cache_read": 0.5}}}


def client(service):
    app = FastAPI()
    app.include_router(build_usage_router(service))
    return TestClient(app)


def spend(m, provider="openai", dollars=1.0, when="2026-06-10T09:00"):
    """One turn worth so many dollars: the test price is 1 USD a million."""
    m.prices.write_text(json.dumps(PRICE))
    m.event(provider, int(dollars * 1e6), 0, "cash" if provider == "openai" else "plan", when)


def test_t1_t3_t4_overview(m):
    spend(m, "openai", 2.5)
    spend(m, "cli", 1500)
    spend(m, "openai", 1, "2026-05-10T09:00")
    m.settings.update(gia_goi_thang_usd=200, tran_5h=2_000_000_000)
    s = m.service(openrouter_balance=lambda: {"remaining": 7}, engine_info=lambda: {"loai": "x"})
    s.scanner.refresh()
    api = client(s)
    found = api.get("/usage/tong-quan").json()
    equal(set(found), {"period", "range", "ten_ky", "cau", "engine", "tien", "ngan_sach", "tiet_kiem", "cua_so", "cache",
                       "du_bao", "luot", "nhip_engine", "bao_cao_tuan", "moc"})
    equal(found["tien"], {"that": {"usd": 2.5, "usd_thang": 2.5, "openrouter": {"remaining": 7}}, "quy_doi": {"usd": 1500},
                          "goi": {"gia_thang_usd": 200, "so_duoc": True, "roi_lan": 7.5}})
    equal((found["period"], found["ten_ky"], found["engine"]), ("this_month", "Tháng này", {"loai": "x"}))
    for piece in ("$200", "$1,500", "7.5 lần", "$2.50"):
        assert piece in found["cau"], found["cau"]
    equal(found["luot"], {"so_luot": 2, "moi_luot": 751250000})
    window = found["cua_so"]
    equal((window["tokens"], window["dinh"], window["tran_khai"], window["moc_so_sanh"], window["ty_le"], window["dinh_luc"]),
          (0, 1502500000, 2 * 10 ** 9, 2 * 10 ** 9, 0, "2026-06-10T09"))
    last = api.get("/usage/tong-quan?period=last_month").json()
    equal((last["tien"]["that"]["usd"], last["tien"]["that"]["usd_thang"], last["du_bao"]), (1, 2.5, {"co": False}))
    today = api.get("/usage/tong-quan?period=today").json()
    equal(today["tien"]["goi"]["so_duoc"], False)
    assert "$200" not in today["cau"] and "$1,500" in today["cau"]
    english = client(m.service(pick=lambda vi, en: en)).get("/usage/tong-quan?period=yesterday").json()
    equal((english["ten_ky"], "$0" in english["cau"], "<" in english["cau"]), ("Yesterday", True, False))


def test_t2_verdict(m):
    say = lambda vi, en: vi
    equal([plan_verdict(times, say) for times in (1.2, 1.1, 0.8, 0.7)],
          [", tức gói đang lời 1.2 lần.", *[", tức gói đang hoà vốn so với giá API."] * 2,
           ", tức với nhịp dùng này thì gói đang đắt hơn trả theo API."])
    equal([tokens_in_words(n, say) for n in (1_200_000, 35_000, 2 * 10 ** 9, 850)], ["1.2 triệu", "35 nghìn", "2.0 tỉ", "850"])
    equal([tokens_in_words(n, lambda vi, en: en) for n in (1_200_000, 35_000, 2 * 10 ** 9)], ["1.2M", "35K", "2.0B"])


def test_t3_broken_side_parts_and_cache_money(m):
    def broken(*_):
        raise RuntimeError
    m.prices.write_text(json.dumps(PRICE))
    m.log("a.jsonl", m.line(new=0, out=0, read=10_000_000, model="warm"), m.line(call="2", new=0, out=0, read=50, model="nobody"))
    s = m.service(openrouter_balance=broken, engine_info=broken, level_costs=broken, current_level=broken)
    s.reports.window = broken
    found = client(s).get("/usage/tong-quan?refresh=1").json()
    equal((found["cache"], found["tiet_kiem"], found["cua_so"], found["engine"], found["tien"]["that"]["openrouter"]),
          ({"ty_le": 1, "token": 10_000_050, "usd": 45}, {}, {}, {}, None))


def test_t7_forecast(m):
    equal(forecast("this_month", 1_000_000, 1, "2026-06-10"),
          {"co": True, "tokens": 3_000_000, "cost": 3, "het_ngay": "2026-06-30", "con_ngay": 20, "da_qua_ngay": 10, "ca_ky_ngay": 30})
    equal((forecast("this_week", 1, 0, "2026-06-10")["con_ngay"], forecast("this_year", 1, 0, "2028-01-01")["ca_ky_ngay"]), (4, 366))
    for period, today in (("last_month", "2026-06-10"), ("this_month", "2026-06-30"), ("this_month", "nonsense"),
                          ("this_month", None), ("today", "2026-06-10")):
        equal(forecast(period, 1, 1, today), {"co": False})


def test_t8_budget_limits(m):
    s = m.service()
    equal(s.money.budget_state(), {"co": False, "da_tieu": 0})
    m.settings["ngan_sach_thang_usd"] = 10
    for more, level in ((7.99, "ok"), (0.01, "sap_het"), (1.99, "sap_het"), (0.01, "het"), (5, "het")):
        spend(m, dollars=more)
        s.scanner.refresh()
        equal(s.money.budget_state()["muc_do"], level, str(more))
    equal(s.money.budget_state(), {"co": True, "tran": 10, "da_tieu": 15, "con": 0, "ty_le": 1.5, "muc_do": "het",
                                   "du_bao": 45, "du_bao_vuot": True})
    found = s.money.budget_state("today")
    equal((found["da_tieu"], found["du_bao"], found["du_bao_vuot"]), (15, 0, False))


def test_t9_t10_brake_and_one_warning_a_month(m):
    m.settings.update(ngan_sach_thang_usd=10, tu_phanh=True)
    s = m.service()
    equal(s.money.brake(), {"bat": False, "ly_do": "", "ts": 0})
    spend(m, dollars=8)
    s.money.check_budget()
    s.money.check_budget()
    equal((len(m.sent), m.sent[0][1], s.money.brake()["bat"]),
          (1, {"kind": "system", "source": "cost", "level": "important", "to": None}, False))
    for piece in ("80%", "$8.00", "$10.00", "$2.00"):
        assert piece in m.sent[0][0], m.sent[0][0]
    spend(m, dollars=3)
    s = m.service()  # restarted
    s.money.check_budget()
    s.money.check_budget()
    equal((len(m.sent), m.sent[1][1]["level"], s.money.brake()["bat"], s.money.last_check), (2, "urgent", True, m.now))
    assert "đã hết" in m.sent[1][0] and "đã tự chuyển" in m.sent[1][0]
    equal([mark["den"] for mark in s.marks.read(kind="ngan_sach")], ["sap_het", "het"])
    for change in ({"tu_phanh": "0"}, {"tu_phanh": "1", "ngan_sach_thang_usd": "0"}, {"ngan_sach_thang_usd": "50"}):
        s.money.save({"tu_phanh": "1", "ngan_sach_thang_usd": "10"})
        equal(s.money.brake()["bat"], True)
        equal(s.money.save(change)["dang_phanh"]["bat"], False)
    equal(len(m.sent), 2)
    m.at("2026-07-02T09:00")
    spend(m, dollars=20, when="2026-07-02T08:00")
    m.settings.update(ngan_sach_thang_usd=10, tu_phanh=False)
    s.money.check_budget()
    equal((len(m.sent), "vẫn tiêu" in m.sent[2][0], s.money.brake()["bat"]), (3, True, False))


def test_t10_failures(m):
    m.settings.update(ngan_sach_thang_usd=10, tu_phanh=True)
    spend(m, dollars=11)
    tries = []

    def broken(*given, **_):
        tries.append(given)
        raise RuntimeError
    s = m.service(notify=broken)
    s.money.check_budget()
    s.money.check_budget()
    equal((len(tries), s.marks.read()), (2, []))
    s = m.service()
    s.marks.add = lambda *_: False  # the mark cannot be written: still told only once
    s.money.check_budget()
    s.money.check_budget()
    equal(len(m.sent), 1)
    s.reports.summary = broken
    equal((s.money.check_budget()["da_tieu"], s.money.brake()["bat"], len(m.sent)), (0, False, 1))


FEES = {"muc": {"off": {"token_moi_request": 20000}, "balanced": {"token_moi_request": 9999}, "tight": {}},
        "phi_tinh_cong_don": {"balanced": 8000}}


def saving(m, level="balanced", **handed):
    s = m.service(**{"level_costs": lambda brain: FEES, "current_level": lambda: level, "main_price": lambda: (3, "bang"),
                     "level_names": lambda: {"balanced": "Cân bằng"}, **handed})
    s.scanner.refresh()
    return s


def test_t11_example(m):
    m.log("a.jsonl", *(m.line("2026-06-08T09:00", f"a{i}") for i in range(10)),
          *(m.line("2026-06-09T09:00", f"b{i}") for i in range(5)))
    m.at("2026-06-09T08:00")
    s = saving(m)
    s.marks.add("muc", "off", "balanced", "Cân bằng")
    m.at("2026-06-10T14:20")
    found = s.money.savings("this_month")
    equal(found, {"token": 60000, "so_luot": 15, "moi_luot": 4000, "phi_goc": 20000, "phi_dang_chay": 8000, "phan_tram": 60,
                  "muc_chinh": "off", "theo_ngay": [{"day": "2026-06-08", "muc": "off", "turns": 10, "token": 0},
                                                    {"day": "2026-06-09", "muc": "balanced", "turns": 5, "token": 60000}],
                  "suy_doan": False, "du_du_lieu": True, "khong_do_duoc": False, "tien": {"usd": 0.18, "gia_1m_usd": 3},
                  "nguon_gia": "bang", "nhan_muc": "Cân bằng"})
    equal(client(s).get("/usage/tong-quan").json()["tiet_kiem"]["token"], 60000)
    assert "60 nghìn" in s.money.overview()["cau"]


def test_point2_percent_is_whole_and_may_be_negative(m):
    m.log("a.jsonl", m.line())
    for base, running, percent in ((17709, 17910, -1), (20000, 8000, 60), (17709, 616, 97), (0, 500, 0)):
        costs = {"muc": {"off": {"token_moi_request": base}, "balanced": {"token_moi_request": running}}}
        found = saving(m, level_costs=lambda brain: costs).money.savings("this_month")
        equal((found["phan_tram"], type(found["phan_tram"])), (percent, int))
        equal((found["token"], found["moi_luot"]), (max(base - running, 0),) * 2)


def test_point3_point4_levels_are_rebuilt_backwards(m):
    for day in range(1, 11):
        m.log("a.jsonl", *(m.line(f"2026-06-{day:02d}T09:00", f"d{day}-{i}") for i in range(3 if day < 4 else 1)))

    def levels(*marks):
        rows = [{"ts": i, "day": f"2026-06-{day:02d}", "loai": "muc", "den": after, **({"tu": before} if before else {})}
                for i, (day, before, after) in enumerate(marks)]
        (m.state / "usage-marks.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
        found = saving(m).money.savings("this_month")
        return "".join(row["muc"][0] for row in found["theo_ngay"]), found["muc_chinh"], found["suy_doan"]
    equal(levels(), ("b" * 10, "balanced", True))
    equal(levels((4, "off", "tight")), ("ooobbbbbbb", "off", False))  # `den` does not match the running level
    equal(levels((4, "off", "tight"), (6, "tight", "off"), (6, "off", "balanced")), ("ooottbbbbb", "off", False))
    equal(levels((4, "off", "tight"), (6, "", "balanced")), ("ooobbbbbbb", "off", False))
    equal(saving(m, "custom").money.savings("this_month")["muc_chinh"], "off")
    equal(saving(m).money.savings("last_month")["muc_chinh"], "balanced")


def test_point5_english_names_same_form_and_file(m):
    s = m.service()
    s.marks.add(kind="muc", before="a", after="b", label="c")
    row = json.loads((m.state / "usage-marks.jsonl").read_text())
    equal(list(row), ["ts", "day", "loai", "tu", "den", "nhan"])
    equal([row[name] for name in ("loai", "tu", "den", "nhan")], ["muc", "a", "b", "c"])
    schema = client(s).get("/openapi.json").json()["components"]["schemas"]
    equal([set(body["properties"]) for name, body in schema.items() if name.startswith("Body_")],
          [{"gia_goi_thang_usd", "ngan_sach_thang_usd", "tran_5h", "tu_phanh", "bao_cao_tuan"}])


def test_t12_guess_custom_and_off(m):
    m.log("a.jsonl", m.line(), m.line(call="2"))
    found = saving(m).money.savings("this_month")
    equal((found["suy_doan"], found["token"], found["moi_luot"], found["phan_tram"]), (True, 24000, 12000, 60))
    found = saving(m, "custom").money.savings("this_month")
    equal([found[name] for name in ("khong_do_duoc", "token", "moi_luot", "phan_tram", "theo_ngay", "du_du_lieu", "suy_doan",
                                    "so_luot", "tien")], [True, 0, 0, 0, [], False, False, 2, {"usd": 0, "gia_1m_usd": 3}])
    equal(saving(m, "off").money.savings("this_month")["token"], 0)
    empty = saving(m).money.savings("last_month")
    equal((empty["du_du_lieu"], empty["khong_do_duoc"], empty["so_luot"]), (False, False, 0))


def test_t11_fees_measured_every_ten_minutes(m):
    asked = []

    def costs(brain):
        asked.append(brain)
        if len(asked) > 2:
            raise RuntimeError
        return FEES
    m.log("a.jsonl", m.line())
    s = saving(m, level_costs=costs)
    for wait, times in ((0, 1), (599, 1), (1, 2), (600, 3)):
        m.now += wait
        equal((s.money.savings("this_month")["token"], len(asked)), (12000, times))
    s.money.savings("this_month", "other")
    equal(asked[-1], "other")


def test_t13_marks(m):
    s = m.service()
    s.marks.add("m" * 99, "t" * 99, "d" * 99, "n" * 199)
    row = s.marks.read()[0]
    equal([len(row[name]) for name in ("loai", "tu", "den", "nhan")], [20, 80, 80, 120])
    equal((row["ts"], row["day"]), (m.now, "2026-06-10"))
    path = m.state / "usage-marks.jsonl"
    with open(path, "ab") as file:
        file.write(b"broken\n\xff\n[1]\n")
        file.write(b"".join(json.dumps({"ts": i, "day": "2026-06-0%d" % (i % 9 + 1), "loai": "model", "den": "ế" * 50}).encode() + b"\n"
                            for i in range(2500)))
    found = s.marks.read()
    equal((len(found), found[0]["ts"], found[-1]["ts"]), (usage_marks.NEWEST_READ, 500, 2499))
    equal({mark["day"] for mark in s.marks.read("2026-06-02", "2026-06-03", "model")}, {"2026-06-02", "2026-06-03"})
    equal(s.marks.read(kind="muc"), [])
    path.unlink()
    path.mkdir()
    equal((s.marks.add("muc"), s.marks.read()), (False, []))


def test_t14_told_by_an_earlier_version(m):
    m.settings["ngan_sach_thang_usd"] = 10
    spend(m, dollars=9)
    (m.state / "usage-marks.jsonl").write_text(
        json.dumps({"ts": 1, "day": "2026-06-01", "loai": "ngan_sach", "tu": "", "den": "sap_het", "nhan": "x"}) + "\n")
    m.service().money.check_budget()
    equal(m.sent, [])


def test_t15_saving_the_form(m):
    m.settings.update(gia_goi_thang_usd=100, other="kept")
    s = m.service(phone_channel=lambda: (False, "Telegram"))
    api = client(s)
    found = api.post("/usage/ngan-sach", data={"ngan_sach_thang_usd": "1,030.5", "tran_5h": "2000.7", "tu_phanh": "Có",
                                               "bao_cao_tuan": "AUTO"}).json()
    equal({name: found[name] for name in ("ok", "gia_goi_thang_usd", "ngan_sach_thang_usd", "tran_5h", "tu_phanh", "bao_cao_tuan")},
          {"ok": True, "gia_goi_thang_usd": 100, "ngan_sach_thang_usd": 1030.5, "tran_5h": 2000, "tu_phanh": True,
           "bao_cao_tuan": "auto"})
    equal((m.settings["other"], len(found["canh_bao"]), "Telegram" in found["canh_bao"][0]), ("kept", 1, True))
    equal(api.post("/usage/ngan-sach", data={"ngan_sach_thang_usd": "abc", "tran_5h": "", "gia_goi_thang_usd": "nan"}).json()
          ["ngan_sach_thang_usd"], 1030.5)
    found = api.post("/usage/ngan-sach", data={"ngan_sach_thang_usd": "30", "gia_goi_thang_usd": "-5", "tran_5h": "0",
                                               "tu_phanh": "no", "bao_cao_tuan": "Chat-9"}).json()
    equal([found[name] for name in ("gia_goi_thang_usd", "tran_5h", "tu_phanh", "bao_cao_tuan")], [0, 0, False, "Chat-9"])
    equal(len(found["canh_bao"]), 2)
    equal([(mark["tu"], mark["den"]) for mark in s.marks.read(kind="ngan_sach")], [("$0", "$1030.5"), ("$1030.5", "$30")])
    for word in ("0", "off", "tat", "Tắt", "khong", "không"):
        m.settings["bao_cao_tuan"] = "auto"
        equal(api.post("/usage/ngan-sach", data={"bao_cao_tuan": word}).json()["bao_cao_tuan"], "")
    equal([api.post("/usage/ngan-sach", data={"tu_phanh": word}).json()["tu_phanh"] for word in ("1", "true", "on", "yes", "co", "2")],
          [True] * 5 + [False])

    def broken(patch):
        raise OSError
    equal(client(m.service(write_settings=broken)).post("/usage/ngan-sach", data={"tran_5h": "5"}).json()["ok"], False)


def test_t16_letter(m):
    spend(m, "openai", 2)
    spend(m, "cli", 3)
    spend(m, "cli", 1, "2026-06-01T09:00")
    m.settings["ngan_sach_thang_usd"] = 10
    s = m.service(pick=lambda vi, en: en)
    s.scanner.refresh()
    text = client(s).get("/usage/bao-cao").json()["text"]
    lines = text.split("\n")
    wanted = ("tuần này", "5.0 triệu", "tăng 400%", "$2.00", "$10.00", "plan", "(events)", "- Cache")
    places = [next((i for i, line in enumerate(lines) if piece in line), -1) for piece in wanted]
    assert -1 not in places and places == sorted(places), (places, text)
    assert "|" not in text and "\u2014" not in text and "$3." in lines[places[3]]
    reply = client(s).get("/usage/bao-cao?period=someday")
    equal((reply.status_code, "\n" in reply.json()["text"]), (200, False))


def test_t17_monday_letter(m):
    s = m.service()
    s.reports.summary = lambda *_: 1 / 0  # off: must not even look at the numbers
    m.at("2026-06-15T08:00")
    equal(s.letter.send_if_due(), False)
    m.settings["bao_cao_tuan"] = "auto"
    s = m.service()
    for when, due in (("2026-06-14T09:00", False), ("2026-06-15T07:59", False), ("2026-06-15T08:00", True),
                      ("2026-06-15T20:00", False), ("2026-06-16T09:00", False)):
        m.at(when)
        equal(s.letter.send_if_due(), due, when)
    equal(m.sent[0][1], {"kind": "system", "source": "cost", "level": "info", "to": None})
    assert "BÁO CÁO TOKEN - tuần trước\n" in m.sent[0][0], m.sent[0][0]
    m.at("2026-06-15T09:00")
    equal(m.service().letter.send_if_due(), False)
    equal(s.marks.read(kind="ngan_sach")[0]["den"], "tuan-2026-25")
    m.settings["bao_cao_tuan"] = "chat-7"
    m.at("2026-06-22T08:00")
    equal((s.letter.send_if_due(), m.sent[1][1]["to"]), (True, "chat-7"))
    m.at("2026-06-29T08:00")
    equal((m.service(notify=lambda *_, **__: False).letter.send_if_due(), len(s.marks.read(kind="ngan_sach"))), (False, 2))


if __name__ == "__main__":
    run(globals())
