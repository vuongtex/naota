"""Shared by the tests of this group: import path and a tiny runner."""
import _paths  # noqa: F401 - private temp folders, server/ on the import path
import asyncio
import inspect
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(ROOT, "server"), os.path.join(ROOT, "server", "routes")]


def vi(viet, _english):
    return viet


def en(_viet, english):
    return english


# Made-up sentences, with the holes the real word files have.
WORDS = {
    "nv.title": "Việc", "nv.tab.ai": "AI làm", "nv.l.rep": "Lặp đều", "nv.a.resume": "Cho chạy",
    "page.logins.label": "Kho đăng nhập", "lv.update": "Làm mới",
    "ww.m.change": "trang khác rồi", "ww.m.phrase": "có chữ [{phrase}]", "ww.m.price": "giá {price} < {limit}",
    "ww.m.failing": "dừng sau {n} lần", "ww.m.failing_how": "Vì: {reason}\nVào {page}/{tab}/{view} bấm {resume}",
    "ww.m.signed_out": "{login} hết phiên",
    "ww.m.signed_out_how": "{login}: vào {logins} bấm {renew}, rồi {page}/{tab}/{view} bấm {resume}",
    "ww.m.more": "… còn {n} dòng nữa",
    "ww.e.cond": "kiểu lạ", "ww.e.phrase": "thiếu cụm chữ", "ww.e.price": "giá khó đọc", "ww.e.same": "trùng mục {id}",
    "ww.e.logins": "kho chưa sẵn sàng", "ww.e.action": "thao tác lạ", "ww.e.missing": "mục không có",
    "ww.e.scheme": "cần http://", "ww.e.port": "sai cổng", "ww.e.host": "không thấy máy {host}",
    "ww.e.inside": "vào mạng nội bộ", "ww.e.nowhere": "không nói đi đâu", "ww.e.loops": "chuyển quá nhiều lần",
    "ww.e.status": "mã lỗi {code}", "ww.e.load": "không tải được: {why}"}
words = WORDS.__getitem__


def run(module):
    """Run every test_ function of a module; exit code 1 when one fails."""
    tests = [(n, f) for n, f in module.items() if n.startswith("test_") and callable(f)]
    failed = 0
    for name, test in tests:
        try:
            result = test()
            if inspect.isawaitable(result):
                asyncio.run(result)
        except Exception:
            failed += 1
            print("FAIL", name)
            traceback.print_exc()
    print(f"{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
