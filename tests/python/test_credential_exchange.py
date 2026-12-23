"""Tests for credential_exchange. Run: python tests/run.py credential_exchange (no network needed).

Each test names the behaviour codes of mo-ta.md it covers: "5-3" is the third bullet of
section 5, "5-4a".."5-4f" the rows of the Google table, "L2-n" section 9.2, "9.x-n" the rest.
"""
from _paths import SERVER  # noqa: F401  (puts server/ on the import path)
import ast
import copy
import inspect
import pathlib
import re
import threading
import time

import credential_exchange as cx

SOURCE = (pathlib.Path(SERVER) / "credential_exchange.py").read_text(encoding="utf-8")
VI = lambda vi, en: vi
EN = lambda vi, en: en
PASSWORD = "qwer tyui opas dfgh"
EXCHANGE = {"handler": "google_master_token", "inputs": ["google_email", "app_password", "oauth_token"],
            "output": "master_token", "drop": ["app_password", "oauth_token"]}
KEEP = {"id": "google-keep", "auth": {"exchange": EXCHANGE, "fields": [
    {"key": "google_email", "label": "Email Google"},
    {"key": "app_password", "label": "App Password 16 ký tự", "optional": True},
    {"key": "oauth_token", "label": "Hoặc dán oauth_token", "optional": True},
    {"key": "master_token", "label": "Hoặc dán master token", "optional": True},
    {"key": "edit_all_notes", "label": "Cho sửa mọi ghi chú", "optional": True}]}}
# Built by hand from 9.3: the old pack has one field and no auth.exchange.
OLD_FACEBOOK = {"id": "facebook-monitor", "auth": {"fields": [{"key": "apify_token", "label": "Apify token"}]}}


class FakeGoogle:
    def __init__(self, reply=None, raises=None):
        self.reply, self.raises, self.calls = reply or {"Token": "aas_et/MASTER"}, raises, []

    def _answer(self, *call):
        self.calls.append(call)
        if self.raises:
            raise self.raises
        return self.reply

    def perform_master_login(self, email, password, android_id):
        return self._answer("login", email, password, android_id)

    def exchange_token(self, email, oauth_token, android_id):
        return self._answer("oauth", email, oauth_token, android_id)


def keep(fields, google=None, pick=VI, template=KEEP, **more):
    google = google or FakeGoogle()
    return (*cx.run_exchange(template, fields, pick, load_gpsoauth=lambda: google, **more), google)


def apify(fields, status=200, pick=VI, template=OLD_FACEBOOK, seen=None):
    def http_get(url, headers, timeout):
        if seen is not None:
            seen.append((url, headers, timeout))
        if isinstance(status, Exception):
            raise status
        return status
    return cx.run_exchange(template, fields, pick, http_get=http_get)


def with_exchange(**changes):
    return {"auth": {"fields": KEEP["auth"]["fields"], "exchange": {**EXCHANGE, **changes}}}


def test_no_declaration_returns_fields():  # 5-1, 9.1-3
    saved, error = cx.run_exchange({"id": "x", "auth": {"fields": []}}, {"a": "1"}, VI)
    assert (saved, error) == ({"a": "1"}, "") and isinstance(error, str)


def test_none_inputs_do_not_crash():  # L2-10
    assert cx.run_exchange(None, None, VI) == ({}, "")
    assert cx.run_exchange({"id": "x"}, {"a": 1}, VI) == ({"a": 1}, "")
    assert cx.run_exchange({"auth": None}, None, VI) == ({}, "")
    assert keep(None)[1] != ""


def test_example_1_app_password_with_spaces():  # 6-1, 5-5, 4-2, 4-3, 4-7, 7-1, L2-7, L2-12
    saved, error, google = keep({"google_email": "  me@gmail.com ", "app_password": PASSWORD})
    assert error == "" and saved["master_token"] == "aas_et/MASTER"
    assert "app_password" not in saved and PASSWORD not in repr(saved)  # 7-3
    kind, email, password, android_id = google.calls[0]
    assert (kind, email, password) == ("login", "me@gmail.com", "qwertyuiopasdfgh")
    assert re.fullmatch(r"[0-9a-f]{16}", android_id)  # 9.3 device id


def test_device_id_is_stable_per_account():  # 9.3 device id, 9.1-2
    first = keep({"google_email": "Me@gmail.com", "app_password": PASSWORD})[2].calls[0][3]
    again = keep({"google_email": "me@gmail.com", "app_password": PASSWORD})[2].calls[0][3]
    other = keep({"google_email": "you@gmail.com", "app_password": PASSWORD})[2].calls[0][3]
    assert first == again != other


def test_example_2_pasted_master_token_skips_google():  # 6-2, 4-5, 5-2
    saved, error, google = keep({"google_email": "me@gmail.com", "master_token": "MT", "app_password": "x"})
    assert error == "" and google.calls == [] and saved == {"google_email": "me@gmail.com", "master_token": "MT"}


def test_stored_keep_connection_from_earlier_version():  # 9.3 stored data: saved Keep has master_token
    stored = {"google_email": "me@gmail.com", "master_token": "aas_et/OLD", "edit_all_notes": True}
    saved, error, google = keep(dict(stored))
    assert (saved, error, google.calls) == (stored, "", [])


def test_example_3_unknown_handler_refused():  # 6-3, 4-1
    for name in ("chay_lenh", "__import__", None, ["google_master_token"]):
        saved, error, google = keep({"google_email": "a@b.c", "app_password": PASSWORD, "master_token": "MT"},
                                    template=with_exchange(handler=name))
        assert "Cập nhật Naota" in error and google.calls == [] and "app_password" not in saved
    assert "Update Naota" in keep({}, template=with_exchange(handler="chay_lenh"), pick=EN)[1]


def test_example_4_oauth_token_wins():  # 9.5-4, 5-5
    saved, error, google = keep({"google_email": "me@gmail.com", "oauth_token": " oauth2_4/abc ",
                                 "app_password": PASSWORD})
    assert error == "" and [c[:3] for c in google.calls] == [("oauth", "me@gmail.com", "oauth2_4/abc")]
    assert saved == {"google_email": "me@gmail.com", "master_token": "aas_et/MASTER"}


def test_example_5_old_facebook_pack():  # 9.5-5, 4-6, 4-7, 5-7, L2-7, 9.3 old template
    seen = []
    saved, error = apify({"apify_token": "  apify_api_XyZ  "}, 200, seen=seen)
    assert (saved, error) == ({"apify_token": "apify_api_XyZ"}, "")
    url, headers, timeout = seen[0]
    assert url == "https://api.apify.com/v2/users/me" and headers == {"Authorization": "Bearer apify_api_XyZ"}
    assert timeout == cx.DEADLINE_SECONDS  # 9.1-1: the outbound call gets a timeout
    for status in (401, 403):
        error = apify({"apify_token": "apify_api_XyZ"}, status)[1]
        assert "console.apify.com/settings/integrations" in error and "apify_api_XyZ" not in error


def test_apify_other_statuses_say_try_later():  # 5-7 boundaries around 200, 401, 403
    for status in (199, 201, 400, 402, 404, 500):
        error = apify({"apify_token": "k"}, status)[1]
        assert "bấm Kết nối lại" in error and "console.apify.com" not in error, status


def test_example_6_only_required_label_listed():  # 9.5-6, 5-3, L2-5
    template = {"auth": {"fields": [{"key": "ten", "label": "Tên"}, {"key": "ma", "label": "Mã", "optional": True}],
                         "exchange": {"handler": "probe", "inputs": ["ten", "ma"], "output": "out"}}}
    called = []
    error = cx.run_exchange(template, {}, VI, handlers={"probe": lambda ctx: called.append(1)})[1]
    assert "Tên" in error and "Mã" not in error and called == []


def test_missing_labels_in_inputs_order_and_key_fallback():  # L2-5, L2-3
    template = {"auth": {"fields": [{"key": "b", "label": "Bê"}, {"key": "a", "label": "A lớn"}, {"key": "c"}],
                         "exchange": {"handler": "probe", "inputs": ["a", "nolabel", "c", "b"], "output": "out"}}}
    called = []
    error = cx.run_exchange(template, {"a": None, "c": "  ", "b": "\t"}, EN,
                            handlers={"probe": lambda ctx: called.append(1)})[1]
    assert "A lớn, nolabel, c, Bê" in error and called == []


def test_optional_must_be_true_to_excuse():  # 9.3 field declaration
    template = copy.deepcopy(KEEP)
    template["auth"]["fields"][1]["optional"] = "yes"
    assert "App Password 16 ký tự" in keep({"google_email": "a@b.c", "oauth_token": "t"}, template=template)[1]


def test_drop_removed_even_on_failure():  # 5-2, 4-4, 7-3
    saved, error, _ = keep({"google_email": "me@gmail.com", "app_password": PASSWORD, "oauth_token": ""},
                           FakeGoogle({"Error": "BadAuthentication"}))
    assert error and saved == {"google_email": "me@gmail.com"}


def test_returned_fields_are_a_copy():  # L2-1
    given = {"google_email": "me@gmail.com", "app_password": PASSWORD, "tags": ["a"]}
    before = copy.deepcopy(given)
    saved = keep(given)[0]
    saved["tags"].append("b")
    assert given == before and saved is not given


def test_unrelated_fields_survive():  # L2-2
    saved = keep({"google_email": "me@gmail.com", "app_password": PASSWORD, "edit_all_notes": True, "n": 0})[0]
    assert saved["google_email"] == "me@gmail.com" and saved["edit_all_notes"] is True and saved["n"] == 0


def test_whitespace_output_still_exchanges():  # L2-3
    saved, error, google = keep({"google_email": "me@gmail.com", "app_password": PASSWORD, "master_token": "  "})
    assert len(google.calls) == 1 and saved["master_token"] == "aas_et/MASTER"


def test_handler_sees_only_declared_inputs():  # L2-4, L2-8
    seen = {}
    def probe(ctx):
        seen.update(ctx.inputs)
        return "v", ""
    fields = {"google_email": "a@b.c", "app_password": "p", "oauth_token": "o", "secret_other": "s", "master_token": ""}
    saved, error = cx.run_exchange(with_exchange(handler="probe", inputs=["google_email"]), fields, VI,
                                   handlers={"probe": probe})
    assert seen == {"google_email": "a@b.c"} and saved["master_token"] == "v" and error == ""


def test_builtin_can_be_replaced_but_table_is_not_shared():  # L2-8, 9.1-2
    fake = {"google_master_token": lambda ctx: ("FAKE", "")}
    assert cx.run_exchange(KEEP, {"google_email": "a@b.c"}, VI, handlers=fake)[0]["master_token"] == "FAKE"
    assert cx.BUILTIN_HANDLERS["google_master_token"] is cx.google_master_token
    try:
        cx.BUILTIN_HANDLERS["chay_lenh"] = print
    except TypeError:
        return
    raise AssertionError("the built-in table must be read-only")


def test_handler_without_value_or_reason():  # L2-6
    for empty in (None, "", "   "):
        saved, error = cx.run_exchange(with_exchange(handler="h", inputs=[]), {}, VI, handlers={"h": lambda c: (empty, "")})
        assert "Không đổi được" in error and "master_token" not in saved


def test_bad_authentication_shows_the_way_out():  # 5-4b, L2-9, 7-2
    for pick, word in ((VI, "máy chủ thuê"), (EN, "rented server")):
        error = keep({"google_email": "me@gmail.com", "app_password": PASSWORD},
                     FakeGoogle({"Error": "BadAuthentication"}), pick)[1]
        for needed in ("oauth_token", "accounts.google.com/EmbeddedSetup", "myaccount.google.com/apppasswords", word):
            assert needed in error, needed
    assert "email" in error


def test_refusals_offer_pasting_a_master_token():  # L2-9, 5-4b, 5-4f, L2-13, 7-2
    replies = ({"Error": "BadAuthentication"}, {"Error": "ServiceDisabled"}, {"x": 1}, {"Error": ""})
    routes = ("App Password", "myaccount.google.com/apppasswords", "oauth_token", "accounts.google.com/EmbeddedSetup")
    for pick, paste in ((VI, "lấy master token ở máy cá nhân rồi dán thẳng vào ô master token trên form này"),
                        (EN, "get a master token on your own computer and paste it straight into the master token field")):
        for reply in replies:
            error = keep({"google_email": "me@gmail.com", "app_password": PASSWORD}, FakeGoogle(reply), pick)[1]
            for needed in (*routes, paste):
                assert needed in error, (reply, needed)


def test_sentences_name_the_app_password_field_as_labelled():  # L2-15, 9.3 labels
    def failing(password, code=None):
        return {"google_email": "me@gmail.com", "app_password": password}, FakeGoogle({"Error": code})
    cases = {"both empty": failing(""), "15 characters": failing("a" * 15), "17 characters": failing("a" * 17),
             "BadAuthentication": failing(PASSWORD, "BadAuthentication"),
             "NotAvailable": failing(PASSWORD, "NotAvailable"), "other code": failing(PASSWORD, "Weird")}
    for name, (fields, google) in cases.items():
        for pick in (VI, EN):
            error = keep(fields, google, pick)[1]
            assert "App Password" in error and "app password" not in error, name


def test_neither_password_nor_oauth_names_both():  # L2-9, 5-3
    error, google = keep({"google_email": "me@gmail.com", "app_password": " "})[1:]
    assert "App Password" in error and "oauth_token" in error and google.calls == []


def test_app_password_length_boundary():  # 5-4a, L2-12, 9.3 length 16
    for raw, count in (("abcd efgh ijkl mno", 15), ("abcd efgh ijkl mnopq", 17), ("a b\tc", 3)):
        error, google = keep({"google_email": "me@gmail.com", "app_password": raw})[1:]
        assert f"có {count} ký tự" in error and "myaccount.google.com/apppasswords" in error
        assert "không phải mật khẩu Gmail" in error and google.calls == [] and raw not in error
    assert keep({"google_email": "me@gmail.com", "app_password": " abcd efgh  ijkl mnop "})[1] == ""


def test_browser_and_two_step_codes():  # 5-4c, 5-4d
    for code in ("NeedsBrowser", "DeviceManagementRequiredOrSyncDisabled"):
        error = keep({"google_email": "a@b.c", "app_password": PASSWORD}, FakeGoogle({"Error": code}))[1]
        assert "trình duyệt" in error and "cảnh báo" in error and "bấm Kết nối" in error
    error = keep({"google_email": "a@b.c", "app_password": PASSWORD}, FakeGoogle({"Error": "NotAvailable"}))[1]
    assert "xác minh 2 bước" in error


def test_oauth_token_rejected():  # 5-4e
    error = keep({"google_email": "a@b.c", "oauth_token": "oauth2_4/abc"}, FakeGoogle({"Error": "BadAuthentication"}))[1]
    assert "một lần" in error and "ẩn danh" in error and "hết hạn" in error and "oauth2_4/abc" not in error


def test_other_code_named_with_three_routes():  # 5-4f, L2-13
    error = keep({"google_email": "a@b.c", "app_password": PASSWORD}, FakeGoogle({"error": "ServiceDisabled"}))[1]
    assert "ServiceDisabled" in error and "apppasswords" in error and "EmbeddedSetup" in error
    assert "Captcha_1" in keep({"google_email": "a@b.c", "app_password": PASSWORD}, FakeGoogle({"Error": "Captcha_1"}))[1]
    for reply in ({"Other": 1}, {"Error": ""}, "not a dict"):
        assert "không rõ mã" in keep({"google_email": "a@b.c", "app_password": PASSWORD}, FakeGoogle(reply))[1]
    assert "no error code" in keep({"google_email": "a@b.c", "app_password": PASSWORD}, FakeGoogle({"x": 1}), EN)[1]


def test_keep_without_email():  # 5-6
    template = copy.deepcopy(KEEP)
    template["auth"]["fields"][0]["optional"] = True
    error, google = keep({"app_password": PASSWORD}, template=template)[1:]
    assert "Cần email" in error and google.calls == []
    assert "Email Google" in keep({"app_password": PASSWORD})[1]  # required: the generic check names the label


def test_network_library_and_internal_errors():  # 5-8, L2-14, 8-2
    secret = "qwertyuiopasdfgh"
    error = keep({"google_email": "a@b.c", "app_password": PASSWORD}, FakeGoogle(raises=OSError(secret)))[1]
    assert "OSError" in error and "mạng của máy đang chạy Naota" in error and secret not in error
    error = keep({"google_email": "a@b.c", "app_password": PASSWORD}, FakeGoogle(raises=KeyError(secret)))[1]
    assert "KeyError" in error and "mạng" in error and secret not in error  # L2-14: any error counts
    error = apify({"apify_token": "tok_123"}, ConnectionError("tok_123"))[1]
    assert "ConnectionError" in error and "mạng" in error and "tok_123" not in error
    def no_library():
        raise ModuleNotFoundError("No module named 'gpsoauth'")
    error = cx.run_exchange(KEEP, {"google_email": "a@b.c", "app_password": PASSWORD}, VI, load_gpsoauth=no_library)[1]
    assert "pip install gpsoauth" in error
    assert cx.run_exchange(OLD_FACEBOOK, {"apify_token": "k"}, VI, load_gpsoauth=no_library,
                           http_get=lambda *a: 200) == ({"apify_token": "k"}, "")  # 8-2: others still run
    def broken(ctx):
        raise ValueError("boom " + secret)
    error = cx.run_exchange(with_exchange(handler="h"), {"google_email": "a@b.c", "app_password": secret}, VI,
                            handlers={"h": broken})[1]
    assert "ValueError" in error and "boom" not in error and secret not in error


def test_google_code_echoing_typed_text_is_hidden():  # 5-4
    error = keep({"google_email": "a@b.c", "app_password": PASSWORD}, FakeGoogle({"Error": "Xqwertyuiopasdfgh"}))[1]
    assert "qwertyuiopasdfgh" not in error and "không rõ mã" in error
    assert "<b>" not in keep({"google_email": "a@b.c", "app_password": PASSWORD}, FakeGoogle({"Error": "<b> x"}))[1]


def test_skip_if_output_only_real_false_verifies():  # L2-11, 4-5
    for value in (None, 0, "false", "", True):
        assert keep({"google_email": "a@b.c", "master_token": "MT"}, template=with_exchange(skip_if_output=value))[2].calls == []
    google = keep({"google_email": "a@b.c", "app_password": PASSWORD, "master_token": "MT"},
                  template=with_exchange(skip_if_output=False))[2]
    assert len(google.calls) == 1


def test_verify_step_checks_stored_value_when_input_empty():  # 4-5, 9.3 old template on an edit
    seen = []
    assert apify({"apify_token": " stored_key "}, 200, seen=seen)[0] == {"apify_token": "stored_key"}
    template = {"auth": {"fields": [{"key": "new_token", "label": "Khoá mới"}], "exchange": {
        "handler": "apify_verify_token", "inputs": ["new_token"], "output": "apify_token", "skip_if_output": False}}}
    saved, error = apify({"new_token": "", "apify_token": "stored_key"}, 200, template=template, seen=seen)
    assert error == "" and saved["apify_token"] == "stored_key" and seen[-1][1]["Authorization"] == "Bearer stored_key"
    assert "Khoá mới" in apify({"new_token": " ", "apify_token": None}, 200, template=template)[1]
    assert "Apify token" in apify({}, 200)[1] and apify({"apify_token": "k"}, 200, template={"id": "other"})[0] == {"apify_token": "k"}


def error_cases(pick):
    full = {"google_email": "me@gmail.com", "app_password": PASSWORD, "oauth_token": "oauth2_4/abc"}
    by_password = {**full, "oauth_token": ""}
    codes = ("BadAuthentication", "NeedsBrowser", "NotAvailable", "Weird", "")
    yield from (keep(by_password, FakeGoogle({"Error": c}), pick)[1] for c in codes)
    yield from (keep(full, FakeGoogle({"Error": c}), pick)[1] for c in codes)
    yield keep({**by_password, "app_password": "short"}, pick=pick)[1]
    yield keep({"google_email": "me@gmail.com"}, pick=pick)[1]
    yield keep({"app_password": PASSWORD}, pick=pick)[1]
    yield keep(full, FakeGoogle(raises=RuntimeError("oauth2_4/abc")), pick)[1]
    yield keep(full, template=with_exchange(handler="chay_lenh"), pick=pick)[1]
    yield keep(full, template=with_exchange(output=""), pick=pick)[1]
    yield from (apify({"apify_token": "apify_api_XyZ"}, s, pick)[1] for s in (401, 500, OSError("apify_api_XyZ")))
    yield cx.run_exchange(with_exchange(handler="h"), full, pick, handlers={"h": lambda c: (None, "")})[1]
    yield cx.run_exchange(with_exchange(handler="h"), full, pick, handlers={"h": lambda c: 1 / 0})[1]
    yield cx.run_exchange(with_exchange(handler="h"), full, pick, handlers={"h": lambda c: time.sleep(2)}, deadline=0.2)[1]


def test_errors_never_quote_typed_text_and_follow_ui_language():  # 5-4, 9.3 pick, 9.1-3, 8-4
    typed = ("me@gmail.com", PASSWORD, "qwertyuiopasdfgh", "oauth2_4/abc", "apify_api_XyZ", "short")
    spoken = []
    def recording(vi, en):
        spoken.append(en)
        return en
    vi, en, via_pick = list(error_cases(VI)), list(error_cases(EN)), list(error_cases(recording))
    assert len(vi) == len(en) == 22
    for index, (a, b, c) in enumerate(zip(vi, en, via_pick)):
        assert a.strip() and b.strip() and a != b, index
        assert c in spoken, index  # every sentence came out of pick()
        assert not any(t in a or t in b for t in typed), index
        assert "\u2014" not in a + b


def test_deadline_stops_the_wait():  # 9.1-1 (numbers from thu_con_so.py)
    start = time.perf_counter()
    saved, error = cx.run_exchange(with_exchange(handler="slow"), {"google_email": "a@b.c", "app_password": "p"}, VI,
                                   handlers={"slow": lambda ctx: time.sleep(2)}, deadline=0.2)
    assert time.perf_counter() - start < 1 and "0.2 giây" in error and "mạng" in error
    assert saved == {"google_email": "a@b.c"}
    assert 20 <= cx.DEADLINE_SECONDS < 100  # "a few tens of seconds"


def test_plain_function_safe_for_two_presses_at_once():  # 9.1-2
    assert not inspect.iscoroutinefunction(cx.run_exchange)
    results = {}
    def press(name):
        google = FakeGoogle({"Token": "MT-" + name})
        for _ in range(50):
            results[name] = keep({"google_email": name + "@gmail.com", "app_password": PASSWORD}, google)[0]
    threads = [threading.Thread(target=press, args=(n,)) for n in ("an", "binh")]
    [t.start() for t in threads], [t.join() for t in threads]
    assert results["an"] == {"google_email": "an@gmail.com", "master_token": "MT-an"}
    assert results["binh"] == {"google_email": "binh@gmail.com", "master_token": "MT-binh"}


def test_source_rules():  # 8-1, 8-2, 8-4, 8-6 ceilings, 9.4-1, 9.3 no language branching
    tree = ast.parse(SOURCE, feature_version=(3, 10))
    top = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom))]
    names = {a.name.split(".")[0] for n in top if isinstance(n, ast.Import) for a in n.names}
    names |= {n.module.split(".")[0] for n in top if isinstance(n, ast.ImportFrom)}
    assert names == {"__future__", "copy", "hashlib", "threading", "dataclasses", "types", "typing"}
    every = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert every - names == {"gpsoauth", "httpx"}  # loaded lazily, nothing from Naota
    assert "\u2014" not in SOURCE and "\u2014" not in pathlib.Path(__file__).read_text(encoding="utf-8")
    assert not re.search(r"\bopen\(|logging|print\(", SOURCE)  # nothing stored or logged
    constants = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    assert not constants & {"vi", "en", "lang", "language", "locale"}  # no branching on a language code
    count = lambda text: sum(1 for line in text.splitlines() if line.strip())
    assert count(SOURCE) <= 330 and count(pathlib.Path(__file__).read_text(encoding="utf-8")) <= 350


if __name__ == "__main__":
    tests = [(name, fn) for name, fn in list(globals().items()) if name.startswith("test_")]
    for name, fn in tests:
        fn()
    print(f"OK: {len(tests)} tests")
