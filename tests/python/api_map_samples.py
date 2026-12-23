"""Experiments behind the numbers this unit chose. Run: python api_map_samples.py [name ...]
Results are copied into the "Con so" table of quyet-dinh.md."""
import _paths  # noqa: F401  - puts server/ on sys.path
import asyncio
import ctypes
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tracemalloc


# ---- how well search answers sentences (loi-noi 10) ----------------------

KINDS = ("order customer invoice product variant shipment payment refund warehouse inventory supplier coupon category "
         "cart return address webhook employee store price discount tax transfer purchase receipt loyalty campaign "
         "message ticket report").split()
CHILDREN = "line note status history tag attachment metafield event document comment".split()


def many(word: str) -> str:
    return word[:-1] + "ies" if word.endswith("y") else word + "s"


def op(method, path, op_id, summary, tag="", params=()):
    return {"method": method, "path": path, "operation_id": op_id, "summary": summary, "tags": [tag] if tag else [],
            "params": [{"name": n, "in": "query", "required": False, "type": "string", "description": ""} for n in params],
            "body": None, "source": "openapi", "verified": False}


def shop_map() -> list:
    """The map loi-noi.md item 10 describes: 30 kinds, 10 child kinds each."""
    ops, paging = [], ("page", "limit", "status")
    for kind in KINDS:
        root, big = f"/admin/{many(kind)}", kind.capitalize()
        one = f"{root}/{{{kind}_id}}"
        ops += [op("GET", root, f"listAdmin{many(big)}", f"List {many(kind)}", kind, paging),
                op("POST", root, f"createAdmin{big}", f"Create a {kind}", kind),
                op("GET", one, f"getAdmin{big}", f"Get one {kind}", kind),
                op("PUT", one, f"updateAdmin{big}", f"Update a {kind}", kind),
                op("DELETE", one, f"deleteAdmin{big}", f"Delete a {kind}", kind)]
        for child in CHILDREN:
            rows, small = f"{one}/{many(child)}", child.capitalize()
            ops += [op("GET", rows, f"listAdmin{big}{many(small)}", f"List {many(child)} of a {kind}", kind, paging),
                    op("POST", rows, f"addAdmin{big}{small}", f"Add a {child} to a {kind}", kind),
                    op("GET", f"{rows}/{{{child}_id}}", f"getAdmin{big}{small}", f"Get a {child} of a {kind}", kind),
                    op("DELETE", f"{rows}/{{{child}_id}}", f"removeAdmin{big}{small}", f"Remove a {child} from a {kind}", kind)]
    return ops


def own_map() -> list:
    """A second map with other words: Vietnamese summaries, and an English part with action paths."""
    ops = []
    for slug, name in (("phieu-nhap", "phiếu nhập"), ("phieu-xuat", "phiếu xuất"), ("khach-hang", "khách hàng"),
                       ("don-hang", "đơn hàng"), ("hoa-don", "hoá đơn"), ("nha-cung-cap", "nhà cung cấp"),
                       ("san-pham", "sản phẩm"), ("nhan-vien", "nhân viên"), ("cua-hang", "cửa hàng"), ("the-tag", "thẻ")):
        root = f"/{slug}"
        ops += [op("GET", root, "", f"Danh sách {name}", name), op("POST", root, "", f"Tạo {name} mới", name),
                op("GET", root + "/{id}", "", f"Xem {name}", name), op("PUT", root + "/{id}", "", f"Sửa {name}", name),
                op("DELETE", root + "/{id}", "", f"Xoá {name}", name),
                op("GET", root + "/{id}/ghi-chu", "", f"Danh sách ghi chú của {name}", name),
                op("POST", root + "/{id}/ghi-chu", "", f"Thêm ghi chú cho {name}", name),
                op("DELETE", root + "/{id}/ghi-chu/{so}", "", f"Xoá ghi chú của {name}", name)]
    for kind in ("booking", "guest", "room", "driver"):
        root = f"/v1/{many(kind)}"
        ops += [op("GET", root, f"{kind}Index", ""), op("POST", root, f"{kind}Store", ""),
                op("GET", root + "/{id}", f"{kind}Show", ""), op("PATCH", root + "/{id}", f"{kind}Update", ""),
                op("DELETE", root + "/{id}", f"{kind}Destroy", ""),
                op("POST", root + "/{id}/photos", f"{kind}PhotoStore", "Upload a photo")]
    return ops + [op("POST", "/v1/bookings/{id}/cancel", "bookingCancel", "Cancel a booking"),
                  op("POST", "/v1/bookings/{id}/approve", "bookingApprove", "Approve a booking"),
                  op("POST", "/v1/rooms/{id}/clean", "roomClean", "Mark a room as cleaned"),
                  op("GET", "/v1/bookings/export", "bookingExport", "Export bookings to a file")]


OWN_QUESTIONS = (
    ("tôi muốn xoá phiếu nhập này", "DELETE /phieu-nhap/{id}"),
    ("làm sao để tạo đơn hàng cho khách hàng", "POST /don-hang"),
    ("giúp mình sửa thông tin của nhân viên", "PUT /nhan-vien/{id}"),
    ("cho tôi xem danh sách các cửa hàng", "GET /cua-hang"),
    ("toi muon xoa hoa don nay", "DELETE /hoa-don/{id}"),
    ("thêm một ghi chú vào phiếu xuất", "POST /phieu-xuat/{id}/ghi-chu"),
    ("tạo một thẻ mới", "POST /the-tag"),
    ("thêm nhà cung cấp", "POST /nha-cung-cap"),
    ("the guest called and the booking has to be cancelled", "POST /v1/bookings/{id}/cancel"),
    ("booking cancellation", "POST /v1/bookings/{id}/cancel"),
    ("please approve this booking", "POST /v1/bookings/{id}/approve"),
    ("remove the driver from the system", "DELETE /v1/drivers/{id}"),
    ("I need to add a guest", "POST /v1/guests"),
    ("exporting all bookings", "GET /v1/bookings/export"),
    ("could you change the room of a guest", "PATCH /v1/rooms/{id}"),
    ("uploading photos of a room", "POST /v1/rooms/{id}/photos"),
    ("which rooms were cleaned", "POST /v1/rooms/{id}/clean"),
    ("delete booking because the driver and the guest and the room are gone", "DELETE /v1/bookings/{id}"),
)


# Sentences written before item 21 was coded, to see that it works for more than cau-hoi.json asks.
SHOP_MORE = tuple((text, "GET /admin/{so_nhieu}" + tail) for text, tail in (
    ("fetch the list of all {so_nhieu}", ""), ("show all {so_nhieu}", ""), ("I want to view the complete list of {so_nhieu}", ""),
    ("get every {ten}", ""), ("show me the {ten} list", ""), ("please display all of the {so_nhieu} created this week", ""),
    ("read all {so_nhieu}", ""), ("find all {so_nhieu}", ""), ("how can I get all of my {so_nhieu}", ""),
    ("get all unpaid {so_nhieu}", ""), ("get {so_nhieu}", ""), ("cho tôi xem danh sách {ten}", ""), ("lấy tất cả {ten}", ""),
    ("lay toan bo {ten} thang nay", ""), ("liệt kê {ten}", ""),
    ("show me all the details of this {ten}", "/{{ten}_id}"), ("get all information about one {ten}", "/{{ten}_id}"),
    ("get the {ten} from the list", "/{{ten}_id}"), ("view {ten} details", "/{{ten}_id}"),
    ("get all notes of the {ten}", "/{{ten}_id}/notes"), ("show the note list of this {ten}", "/{{ten}_id}/notes"),
    ("show me all comments on this {ten}", "/{{ten}_id}/comments")))
LIBRARY_QUESTIONS = (
    ("show me the list of members", "GET /members"), ("show the member list", "GET /members"), ("get the loans list", "GET /loans"),
    ("get all reading lists", "GET /reading-lists"), ("show me the list of reading lists", "GET /reading-lists"),
    ("show me the reading list with this id", "GET /reading-lists/{id}"), ("display every loan", "GET /loans"),
    ("get all overdue loans", "GET /loans/overdue"), ("show me all copies of this book", "GET /books/{id}/copies"),
    ("add a book to all reading lists", "POST /reading-lists/{id}/books"),
    ("show me the opening hours of all branches", "GET /branches/{id}/hours"),
    ("liệt kê bác sĩ", "GET /bac-si"), ("cho xem các bác sĩ", "GET /bac-si"), ("lấy hết danh sách bác sĩ", "GET /bac-si"),
    ("xem tất cả các toa thuốc của bệnh nhân này", "GET /benh-nhan/{id}/toa-thuoc"),
    ("xoá tất cả lịch khám", "DELETE /lich-kham/{id}"))


# Sentences written before item 26 was coded: about many things without the word "list", then orders to do something
# and questions about one thing, which must stay what they are.
_LIST, _ONE_OF = "GET /admin/{so_nhieu}", "/admin/{so_nhieu}/{{ten}_id}"
SHOP_MANY = tuple((text, right) for right, texts in (
    (_LIST, ("everything inside {so_nhieu}", "give me anything under {so_nhieu} from this quarter", "{so_nhieu} added since Friday",
             "which {so_nhieu} have been updated in the last 7 days", "which {ten} was created last", "{so_nhieu} modified yesterday",
             "show me the deleted {so_nhieu}", "did any {ten} arrive this morning", "are there {so_nhieu} not approved yet",
             "the newest {so_nhieu} first please", "I want to see the oldest {so_nhieu}", "{so_nhieu} ordered by price",
             "how many {so_nhieu} were removed in May", "what {so_nhieu} changed today", "find {so_nhieu} created by Nam",
             "{ten} nào bị xoá tuần này", "cho anh xem mấy {ten} mới nhất", "{ten} mới thêm hôm nay", "có {ten} nào chưa xử lý không",
             "{ten} được sửa từ thứ hai", "xem {ten} sắp xếp theo ngày", "co bao nhieu {ten} hom nay", "trong {ten} có gì mới")),
    ("GET " + _ONE_OF + "/tags", ("which tags were removed from this {ten} yesterday",)),
    ("GET " + _ONE_OF + "/comments", ("any new comments on this {ten} today?", "show me the latest comments of this {ten}")),
    ("GET " + _ONE_OF, ("everything about the {ten}", "the {ten} with this id", "show me the {ten} created yesterday with this id",
                        "xem chi tiết {ten} này")),
    ("DELETE " + _ONE_OF, ("remove the {ten} that was added today", "deleted {ten}", "please delete the latest {ten}",
                           "xoá {ten} được tạo hôm qua")),
    ("PUT " + _ONE_OF, ("update the {ten} created this morning", "sửa {ten} hôm qua")),
    ("POST /admin/{so_nhieu}", ("I need to create a {ten} dated yesterday", "tạo {ten} cho hôm nay", "thêm {ten} mới")),
    ("POST " + _ONE_OF + "/notes", ("add a note to this {ten} about the call yesterday",)),
) for text in texts)
LIBRARY_MANY = (
    ("which books are new", "GET /books"), ("loans made since Monday", "GET /loans"), ("show me the returned loans", "GET /loans"),
    ("the most recent members", "GET /members"), ("which branches opened this year", "GET /branches"),
    ("reading lists updated last night", "GET /reading-lists"), ("are any loans overdue today", "GET /loans/overdue"),
    ("which books were put on this reading list", "GET /books"), ("which loans were renewed yesterday", "GET /loans"),
    ("lịch khám ngày mai", "GET /lich-kham"), ("những lịch khám bị huỷ hôm qua", "GET /lich-kham"),
    ("lịch khám đã xác nhận tuần này", "GET /lich-kham"), ("bệnh nhân mới nhất", "GET /benh-nhan"),
    ("xem hết thuốc", "GET /thuoc"), ("thuốc có gì", "GET /thuoc"), ("co thuoc nao moi khong", "GET /thuoc"),
    ("bệnh nhân này được kê toa thuốc nào hôm qua", "GET /benh-nhan/{id}/toa-thuoc"),
    ("bệnh nhân xếp theo ngày khám", "GET /benh-nhan"),
    ("renew the loan made yesterday", "POST /loans/{id}/renew"), ("block the members who joined yesterday", "POST /members/{id}/block"),
    ("xác nhận lịch khám ngày mai", "POST /lich-kham/{id}/xac-nhan"), ("hôm nay kê toa thuốc cho bệnh nhân này", "POST /benh-nhan/{id}/toa-thuoc"),
    ("huy lich kham duoc tao hom qua", "DELETE /lich-kham/{id}"), ("xem lịch khám này", "GET /lich-kham/{id}"),
    ("everything about this member", "GET /members/{id}"), ("mọi thông tin của bệnh nhân này", "GET /benh-nhan/{id}"))
OWN_MANY = (
    ("đơn hàng nào được tạo hôm nay", "GET /don-hang"), ("xem hết phiếu nhập tuần trước", "GET /phieu-nhap"),
    ("những ghi chú được thêm vào đơn hàng này hôm qua", "GET /don-hang/{id}/ghi-chu"), ("nhân viên mới tháng này", "GET /nhan-vien"),
    ("có gì trong hoá đơn", "GET /hoa-don"), ("sản phẩm nào sắp hết", "GET /san-pham"), ("hoa don chua thanh toan", "GET /hoa-don"),
    ("show me the cancelled bookings", "GET /v1/bookings"), ("bookings approved today", "GET /v1/bookings"),
    ("guests who arrived yesterday", "GET /v1/guests"), ("which drivers are free tonight", "GET /v1/drivers"),
    ("cancel the booking made yesterday", "POST /v1/bookings/{id}/cancel"), ("xoá đơn hàng tạo hôm qua", "DELETE /don-hang/{id}"),
    ("thêm ghi chú mới cho đơn hàng hôm nay", "POST /don-hang/{id}/ghi-chu"), ("sửa hoá đơn hôm qua", "PUT /hoa-don/{id}"))


def questions_file() -> dict:
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "api_map_questions.json"), encoding="utf-8") as handle:
        return json.load(handle)


def library_map() -> list:
    """The second map of cau-hoi.json."""
    return [op(row["method"], row["path"], "", row["summary"], row["tag"]) for row in questions_file()["lenh_so_do_hai"]]


def ranks(index, ops, questions) -> list:
    """Place of the right operation for each (question, 'METHOD path'), 0 when it is not in the first ten."""
    out = []
    for question, right in questions:
        rows = [f"{ops[i]['method']} {ops[i]['path']}" for i in index.search(question, 10)]
        out.append(rows.index(right) + 1 if right in rows else 0)
    return out


def shop_ranks(index, ops, text: str, right: str) -> list:
    """The same for one sentence of the shop map, asked about each of its 30 kinds."""
    return ranks(index, ops, [tuple(t.replace("{ten}", k).replace("{so_nhieu}", many(k)) for t in (text, right)) for k in KINDS])


def shop_questions() -> dict:
    one = {k: f"/admin/{many(k)}/{{{k}_id}}" for k in KINDS}
    return {
        "I want to delete the X with this id": [(f"I want to delete the {k} with this id", f"DELETE {one[k]}") for k in KINDS],
        "how do I create a new X for a customer": [
            (f"how do I create a new {k} for a customer", f"POST /admin/{many(k)}") for k in KINDS],
        "deleted X": [(f"deleted {k}", f"DELETE {one[k]}") for k in KINDS],
        "list Xs": [(f"list {many(k)}", f"GET /admin/{many(k)}") for k in KINDS],
        "createX": [(f"create{k.capitalize()}", f"POST /admin/{many(k)}") for k in KINDS],
        "path of the list": [(f"/admin/{many(k)}", f"GET /admin/{many(k)}") for k in KINDS],
        "path of one note": [(f"{one[k]}/notes/{{note_id}}", f"GET {one[k]}/notes/{{note_id}}") for k in KINDS],
        "I want to remove the X": [(f"I want to remove the {k}", f"DELETE {one[k]}") for k in KINDS]}


def search_quality() -> None:
    from api_map.store import Index
    ops = shop_map()
    index = Index(ops)
    print(f"shop map: {len(ops)} operations")
    for name, questions in shop_questions().items():
        got = ranks(index, ops, questions)
        print(f"  {name:42} first {got.count(1):2}/30, in ten {sum(1 for r in got if r):2}/30")

    given = [(row["cau"], row["dung"], row["san_dung_dau"], row["san_trong_10"]) for row in questions_file()["cua_hang"]]
    for text, right, first, ten in given + [(*pair, "-", "-") for pair in SHOP_MORE + SHOP_MANY]:
        got = shop_ranks(index, ops, text, right)
        print(f"  first {got.count(1):2}/30, in ten {30 - got.count(0):2}/30 (floor {first}, {ten})  {text}")
    ops = library_map()
    index = Index(ops)
    for name, rows in (("cau-hoi.json", [(r["cau"], r["dung"]) for r in questions_file()["so_do_hai"]]), ("more", LIBRARY_QUESTIONS),
                       ("many", LIBRARY_MANY)):
        got = ranks(index, ops, rows)
        print(f"  library map, {name}: first {got.count(1)}/{len(got)}", [(place, q) for (q, _), place in zip(rows, got) if place != 1])
    ops = own_map()
    index = Index(ops)
    plain = [q for name in ("phiếu nhập", "phieu nhap", "hoá đơn", "hoa don", "khách hàng", "khach hang")
             for q in [(f"danh sách {name}" if name[-1] != "x" else name, "")]]
    got = ranks(index, ops, OWN_QUESTIONS)
    print(f"own map: {len(ops)} operations, sentences first {got.count(1)}/{len(got)}")
    for (question, _), place in zip(OWN_QUESTIONS, got):
        if place != 1:
            print(f"    place {place}: {question}")
    got = ranks(index, ops, OWN_MANY)
    print(f"  many: first {got.count(1)}/{len(got)}", [(place, q) for (q, _), place in zip(OWN_MANY, got) if place != 1])
    print("  plain Vietnamese:", [f"{ops[i]['method']} {ops[i]['path']}" for q, _ in plain for i in index.search(q, 1)])


# ---- a kind named in full is whole in the first ten, whatever the verb (loi-noi 28) ----

FIVE = (("GET", ""), ("POST", ""), ("GET", "/{id}"), ("PUT", "/{id}"), ("DELETE", "/{id}"))
UNKNOWN_VI = ("zưng %s", "zưng %s hôm qua", "zưng mấy %s mới nhất", "zung giup minh %s", "anh muốn zưng %s này", "%s nào chưa zưng",
              "khách zưng %s từ tuần trước", "xem hết %s đã zưng", "cho anh danh sách %s", "bán %s", "kho báo zưng %s", "cập nhật %s")
UNKNOWN_EN = ("blorf the %s", "blorf %ss from last week", "which %ss got blorfed", "please blorf all %ss now", "show me all %ss",
              "the boss wants to blorf a %s", "%ss to blorf by friday", "I blorfed the %s this morning", "list the last ten %ss")


def bare_map() -> list:
    """English paths with Vietnamese summaries that mostly do not say what of, and a deed on each kind."""
    ops = []
    for slug, name in (("aaas", "khách hàng"), ("bbbs", "đơn hàng"), ("cccs", "kho hàng"), ("ddds", "bàn ăn"), ("eees", "vé"), ("fffs", "xe")):
        base = f"/api/{slug}"
        ops += [op(method, base + tail, "", text) for (method, tail), text in zip(FIVE, (
            f"Danh sách {name}", "Tạo mới", "Chi tiết", "Cập nhật", "Xoá"))]
        ops += [op("GET", base + "/search", "", "Tìm kiếm"), op("POST", base + "/{id}/duyet", "", "Duyệt")]
    return ops


def alike_map() -> list:
    """Kinds that share a word, kinds that say their verb in the path, one kind under two roots, one that lacks operations."""
    ops = [op(method, base + tail, "", "") for base in ("/orders", "/purchase-orders", "/purchase-order-items", "/admin/users",
                                                        "/store/users", "/expenses") for method, tail in FIVE]
    ops += [op(method, path, "", "") for method, path in (
        ("GET", "/listGuests"), ("POST", "/createGuest"), ("GET", "/getGuest/{id}"), ("POST", "/updateGuest/{id}"), ("POST", "/deleteGuest/{id}"),
        ("GET", "/rooms/list"), ("POST", "/rooms/create"), ("POST", "/rooms/delete/{id}"), ("GET", "/coupons"), ("DELETE", "/coupons/{id}"))]
    return ops + [op("POST" if i % 2 else "GET", f"/orders/{{id}}/thing{i}", "", f"Do thing{i} with an order") for i in range(40)]


def whole_questions() -> list:
    """(map, [(question, operations that must be in the first ten)]) with a verb nobody knows."""
    def five(ops, base):
        return [f"{o['method']} {o['path']}" for o in ops if o["path"] in (base, base + "/{id}")]

    def ask(ops, kinds, sentences):
        return [(text % name, five(ops, base)) for base, name in kinds for text in sentences]
    own, library, bare, alike = own_map(), library_map(), bare_map(), alike_map()
    names = [(o["path"], o["tags"][0]) for o in own if o["tags"] and o["method"] == "POST" and "{" not in o["path"]]
    here = [f"{o['method']} {o['path']}" for o in alike]
    return [
        (own, ask(own, names, UNKNOWN_VI) + ask(own, [(f"/v1/{k}s", k) for k in ("booking", "guest", "room", "driver")], UNKNOWN_EN)),
        (library, ask(library, [("/lich-kham", "lịch khám"), ("/benh-nhan", "bệnh nhân"), ("/bac-si", "bác sĩ"), ("/thuoc", "thuốc")], UNKNOWN_VI)
         + ask(library, [("/books", "book"), ("/reading-lists", "reading list"), ("/loans", "loan"), ("/members", "member")], UNKNOWN_EN)),
        (bare, ask(bare, [(o["path"], o["summary"][len("Danh sách "):]) for o in bare if o["summary"].startswith("Danh")], UNKNOWN_VI)
         + [("duyệt đơn hàng hôm qua của khách hàng", five(bare, "/api/bbbs") + ["POST /api/bbbs/{id}/duyet"])]),
        (alike, ask(alike, [("/orders", "order"), ("/purchase-orders", "purchase order"), ("/expenses", "expense"), ("/coupons", "coupon")], UNKNOWN_EN)
         + [(text % name, [o for o in here if path in o.lower()]) for name, path in (("guest", "guest"), ("room", "/rooms"), ("user", "/users"))
            for text in UNKNOWN_EN])]


def missing(index, ops, asked) -> list:
    """The questions that miss some of their operations in the first ten."""
    out = []
    for text, wanted in asked:
        rows = [f"{ops[i]['method']} {ops[i]['path']}" for i in index.search(text, 10)]
        if not wanted or set(wanted) - set(rows):
            out.append((text, [o for o in wanted if o not in rows]))
    return out


def vietnamese_map() -> list:
    """so_do_viet of cau-hoi.json."""
    given = questions_file()["so_do_viet"]
    return [op(row["method"], row["path"].replace("{duong}", slug), "", row["summary"].replace("{ten}", name))
            for slug, name in given["loai"].items() for row in given["lenh"]]


def filled(text: str, vietnamese: bool) -> list:
    """A sentence or an operation of cau-hoi.json for each kind of its map."""
    if vietnamese:
        return [text.replace("{duong}", slug).replace("{ten}", name) for slug, name in questions_file()["so_do_viet"]["loai"].items()]
    return [text.replace("{ten}", k).replace("{so_nhieu}", many(k)) for k in KINDS]


def named_kinds(only: str = "bao_lam") -> None:
    """Orders with verbs the map does not know, and whole kinds. named_kinds("chi_bao") is the final report of loi-noi 28."""
    from api_map.store import Index
    given = questions_file()
    for lang, ops in (("viet", vietnamese_map()), ("anh", shop_map())):
        index = Index(ops)
        for row in given[f"{only}_{lang}"]:
            got = ranks(index, ops, list(zip(filled(row["cau"], lang == "viet"), filled(row["dung"], lang == "viet"))))
            print(f"  in ten {len(got) - got.count(0):2}/{len(got)}, first {got.count(1):2} (target {row.get('dich_trong_10', '-')})  {row['cau']}  {row['dung']}")
    for ops, asked in whole_questions():
        print(f"  unknown verbs: {len(asked)} questions, not whole: {missing(Index(ops), ops, asked)}")


# ---- memory and time of reading a file that swells (loi-noi 13) ----------

def private_bytes(peak: bool = False) -> int:
    """Private memory of this process, now or (Windows) at its highest so far."""
    if os.name != "nt":
        with open("/proc/self/statm", encoding="ascii") as handle:
            _size, resident, shared = handle.read().split()[:3]
        return (int(resident) - int(shared)) * os.sysconf("SC_PAGE_SIZE")
    names = ("PageFaultCount", "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage", "QuotaPagedPoolUsage",
             "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage", "PrivateUsage")

    class Counters(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_uint32), (names[0], ctypes.c_uint32)] + [(n, ctypes.c_size_t) for n in names[1:]]
    counters = Counters()
    counters.cb = ctypes.sizeof(counters)
    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.K32GetProcessMemoryInfo(ctypes.c_void_p(kernel.GetCurrentProcess()), ctypes.byref(counters), counters.cb)
    return counters.PeakPagefileUsage if peak else counters.PrivateUsage


def swelling_spec(shape: str = "flat", ops: int = 600, fields: int = 400) -> dict:
    """Under 1 MB of text: every POST points at one wide body. 'wrapped' hides it one level down,
    'nested' uses objects inside objects, 'own names' gives fields long names."""
    ref = {"$ref": "#/components/schemas/Rong"}
    stem = "ten_truong_rat_dai_cua_mot_dich_vu_" if shape == "own names" else "truong_"
    leaf = {"type": "string", "description": "m" * 250}
    wide = {"type": "object", "properties": {f"{stem}{i}": leaf for i in range(fields)}}
    if shape == "nested":
        for _ in range(2):
            leaf = {"type": "object", "properties": {f"{stem}{i}": leaf for i in range(8)}}
        wide = {"type": "object", "properties": {f"{stem}{i}": leaf for i in range(8)}}
    paths = {}
    for i in range(ops):
        schema = {"type": "object", "properties": {f"du_lieu_{i}": ref}} if shape == "wrapped" else ref
        paths[f"/muc{i}"] = {"post": {"summary": f"Tao muc {i}", "requestBody": {
            "content": {"application/json": {"schema": schema}}}}}
    return {"openapi": "3.0.3", "info": {"title": "Phinh"}, "servers": [{"url": "/"}], "paths": paths,
            "components": {"schemas": {"Rong": wide}}}


def quiet_maps(folder: str, answer):
    """An ApiMap on a temp folder whose network is the function `answer`."""
    import httpx
    from api_map import ApiMap, Deps
    from urllib.parse import urlsplit

    def origin(url):
        parts = urlsplit(url)
        return (parts.scheme, parts.hostname, parts.port or 443) if parts.hostname else None

    async def public(url):
        return True
    return ApiMap(Deps(
        data_dir=folder, pick=lambda vi, en: en, get_fields=lambda cid: {"base_url": "https://a.vn/"},
        connection_exists=lambda cid: True, is_custom_api=lambda cid: True, is_public_url=public, load_yaml=json.loads,
        resolve_base=lambda f: ("https://a.vn/", ("https", "a.vn", 443), ""), origin_of=origin,
        auth_parts=lambda f: ({}, {}, [], ""), extra_headers=lambda f: {}, secrets=lambda f: ["bi-mat-khong-co-that"],
        mask=lambda text, secrets: text.replace(secrets[0], "***"), valid_header=lambda n: True,
        transport=lambda: httpx.MockTransport(answer)))


def measured(text: bytes) -> tuple:
    """(answer, seconds, bytes of private memory added at the peak, the ApiMap) of one refresh that reads this file."""
    import httpx
    folder = tempfile.mkdtemp(prefix="thu_con_so_")

    async def answer(request):
        return httpx.Response(200, content=text)
    maps = quiet_maps(folder, answer)
    peak, stop = [0], threading.Event()

    def watch():
        while not stop.is_set():
            peak[0] = max(peak[0], private_bytes())
            time.sleep(0.001)
    before, peak_before = private_bytes(), private_bytes(True)
    watcher = threading.Thread(target=watch)
    watcher.start()
    start = time.perf_counter()
    result = asyncio.run(maps.reread("a"))
    took = time.perf_counter() - start
    stop.set()
    watcher.join()
    if private_bytes(True) > peak_before:             # Windows kept the exact peak of this run
        peak[0] = max(peak[0], private_bytes(True))
    return result, took, peak[0] - before, maps


def memory_child(shape: str) -> None:
    text = json.dumps(swelling_spec(shape)).encode()
    result, took, added, maps = measured(text)
    size = maps.store.file("a").stat().st_size
    body = maps.find("a", "POST /muc599")["body"]["schema"]

    def nodes(schema):
        return sum(1 + nodes(s) for s in schema.get("properties", {}).values())
    print(f"  {shape:10} text {len(text) / 1e6:.2f} MB, peak +{added / 1e6:.0f} MB, {took:.1f}s, file {size / 1e6:.2f} MB, "
          f"{result['operations']} operations, fields in the last body {nodes(body)}, truncated {result['truncated']}")
    shutil.rmtree(maps.store.dir.parent, ignore_errors=True)


def memory() -> None:
    for shape in ("flat", "wrapped", "nested", "own names"):
        subprocess.run([sys.executable, __file__, "memory_child", shape], check=True)


# ---- addresses and names of unusual length (loi-noi 25) ------------------

BASE_LENGTH = len("https://a.vn")
POSTMAN = {"name": "P", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"}


def long_files(size: int, count: int = 5000, unit: str = "a"):
    """(place, file, operations that must stay or None): every place a stranger can write a long text, made of `unit`s.
    `size` is the length of the full address, or of the name."""
    text, here = (unit * (size // len(unit) + 1))[:size], {"$ref": "#/x/a"}
    # "/pNNNN" ends every address, so that the longest one is `size` bytes in all
    room = max(size - BASE_LENGTH - len("/" + "/p0000"), 1)
    long, ok = text[:room], size <= 8000 or not unit.strip("/")

    def paths(item=None, tail=""):
        return {f"/p{i:04}{tail}": item or {"get": {}} for i in range(count)}

    def three(**more):
        return {"openapi": "3.0.0", "info": {"title": "D"}, "paths": paths(), **more}
    many = count if ok else 0
    yield "servers", three(servers=[{"url": "https://a.vn/" + long}]), many
    yield "servers, relative", three(servers=[{"url": "/" + long}]), many
    yield "server host", three(servers=[{"url": "https://" + long.replace("/", "x") + ".vn/"}]), count
    yield "server variable", three(servers=[{"url": "https://a.vn/{v}", "variables": {"v": {"default": long}}}]), many
    yield "variable used 200 times", three(servers=[{"url": "https://a.vn/" + "{v}/" * 200, "variables": {
        "v": {"default": long}}}]), None
    yield "servers of a shared path", three(paths=paths(here), x={"a": {"servers": [{"url": "https://a.vn/" + long}], "get": {}}}), many
    few = max(1, min(count, 9_000_000 // size))              # as many copies as a file of 10 MB holds
    yield "servers of each path", three(paths={p: {"get": {}, "servers": [{"url": "https://a.vn/" + long}]}
                                               for p in list(paths())[:few]}), few if ok else 0
    yield "basePath", {"swagger": "2.0", "host": "a.vn", "basePath": "/" + long, "paths": paths()}, many
    yield "Swagger host", {"swagger": "2.0", "host": long, "basePath": "/", "paths": paths()}, count
    yield "one path", three(paths={"/" + text[:size - BASE_LENGTH - 1]: {"get": {}}, **paths()}), count
    for how, url in (("raw", "{{u}}/%s/p%04d"), ("raw with a server", "https://a.vn/%s/p%04d"), ("raw server", "%s.vn/p%04d"),
                     ("raw query", "{{u}}/p%04d?%s=1")):
        items = [{"name": "R", "request": url % ((i, text) if "?" in url else (long.replace("/", "x") if "%s.vn" in url else long, i))}
                 for i in range(few)]
        yield "Postman " + how, {"info": POSTMAN, "item": items}, None
    yield "Postman path", {"info": POSTMAN, "item": [{"request": {"url": {"path": [long, "p"]}}}, {"request": "{{u}}/b"}]}, None
    named = {"name": text, "in": "query"}
    ref = {"parameters": [{"$ref": "#/x/p"}]}
    fine = count if size <= 300 else 0
    yield "shared parameter", three(paths=paths(here), x={"a": {"get": ref}, "p": named}), count
    yield "shared required parameter", three(paths=paths(here), x={"a": {"get": ref}, "p": {**named, "required": True}}), fine
    yield "shared form field", {"swagger": "2.0", "paths": paths(here), "x": {"a": {"post": {"parameters": [
        {"name": " " + text + " ", "in": "formData"}]}}}}, count
    text = text[:3_000_000]                                  # written three times: the file stays under 10 MB
    body = {"type": "object", "required": [text], "properties": {text: {"type": "string"}, "b": {"$ref": "#/x/" + text}}}
    yield "shared body field", three(paths=paths(here), x={"a": {"post": {"requestBody": {"content": {
        "application/json": {"schema": {"$ref": "#/x/s"}}}}}}, "s": body}), count


def kept(doc) -> tuple:
    """(operations kept, cut mark, their paths) of a file read for the base URL https://a.vn/."""
    from api_map.spec import SpecReader, TooLong
    try:
        result = SpecReader(doc, "/", "https://a.vn", "a.vn").read()
    except TooLong:
        return 0, True, [""]
    return len(result["operations"]), result["spec_truncated"], [op["path"] for op in result["operations"]]


def traced(action) -> tuple:
    """(what the action returns, the most memory Python objects took meanwhile)."""
    tracemalloc.start()
    try:
        return action(), tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


LONG_SIZES = {"8000": (8000, "a"), "8001": (8001, "a"), "100 KB": (100_000, "a"), "5 MB": (5_000_000, "a"), "9 MB": (9_000_000, "a"),
              "8000, short parts": (8000, "ab/"), "8000, variables": (8000, "{ab}/"), "8000, Vietnamese": (7998, "\u1ea1"),
              "8000, slashes": (8000, "/"), "100 KB, slashes": (100_000, "/"), "9 MB, slashes": (9_000_000, "/"),
              "9 MB, dots": (9_000_000, "a."), "9 MB, colons": (9_000_000, ":a"), "9 MB, braces": (9_000_000, "{{"),
              "9 MB, variables": (9_000_000, "{a}"), "9 MB, parameters": (9_000_000, "a&"), "9 MB, Vietnamese": (3_000_000, "\u1ea1"),
              "5 MB, one emoji": (5_000_000, "a"), "9 MB, one emoji": (9_000_000, "a")}


def read_child(file: str) -> None:
    """Reads a file nobody built in this process: what was built here before would hide the peak."""
    with open(file, "rb") as handle:
        result, took, added, maps = measured(handle.read())
    shutil.rmtree(maps.store.dir.parent, ignore_errors=True)
    print(json.dumps([result, took, added]))


def long_child(which: str, number: str) -> None:
    size, unit = LONG_SIZES[which]
    place, doc, wanted = next(row for i, row in enumerate(long_files(size, unit=unit)) if i == int(number))
    text = json.dumps(doc, ensure_ascii=False).encode()
    if which.endswith("one emoji"):
        text = text.replace(b"aaa", "\U0001F600aaa".encode(), 1)
    with tempfile.TemporaryDirectory(prefix="thu_con_so_") as folder:
        file = os.path.join(folder, "file.json")
        with open(file, "wb") as handle:
            handle.write(text)
        result, took, added = json.loads(subprocess.run(
            [sys.executable, __file__, "read_child", file], check=True, stdout=subprocess.PIPE).stdout)
    got = result.get("operations", 0)
    bad = took >= 3 or added >= 60e6 or len(text) <= 10 * 1024 * 1024 and wanted is not None and unit in ("a", "/") and (
        got != wanted and not (result.get("truncated") and size == 8000))
    print(f"{'BAD ' if bad else '    '}{which:18} {place:26} text {len(text) / 1e6:5.2f} MB, +{added / 1e6:3.0f} MB, {took:4.2f}s, "
          f"{got} operations, truncated {result.get('truncated')} {result.get('error', '')}", flush=True)


def long_addresses() -> None:
    """Every place, every size, each in its own process: at most 60 MB more and 3 seconds (L2-44)."""
    for which, (size, unit) in LONG_SIZES.items():
        for number, _ in enumerate(long_files(size, 1, unit)):
            subprocess.run([sys.executable, __file__, "long_child", which, str(number)], check=True)


# ---- the ending of a host name (loi-noi 27) -----------------------------

def ending_max() -> None:
    """Rule: the smallest number of letters with which no shop loses its own name to an ending such as com.vn."""
    from api_map import service as unit
    owners = [f"api.chi-nhanh-mien-nam.kholanh.{ending}" for ending in ("com.vn", "net.vn", "edu.vn", "gov.vn", "org.vn", "co.uk")]
    plain = "kho-lanh-mien-nam-viet.tiki.vn"             # 'tiki' is the owner here, and what is before it is spare
    kept = unit.ENDING_MAX
    for most in (2, 3, 4):
        unit.ENDING_MAX = most
        lost = [h for h in owners if "kholanh" not in unit.short_host(h, 27)]
        print(f"  ENDING_MAX {most}: owner's name lost in {len(lost)} of {len(owners)} hosts; {unit.short_host(owners[0], 27)}, "
              f"{unit.short_host(plain, 27)}")
    unit.ENDING_MAX = kept


def halves() -> None:
    """Rule: when both the first label and the domain of a host are long, the one that keeps least keeps most."""
    from api_map.service import short_host
    room = 26
    least = {n: min(room // n, room - room // n) for n in (1, 2, 3)}
    kept_now = short_host("a" * 63 + "." + "b" * 63 + ".vn", room + 1).split("\u2026")
    print(f"  first label gets 1/n of {room} characters, the smaller part: {least}, best n = {max(least, key=least.get)}; "
          f"the code gives {[len(part) for part in kept_now]}")


def sentences() -> None:
    """The longest error sentence about a missing description, and the longest host name it prints whole."""
    from test_api_map import DOCS, World
    for lang, pick in (("Vietnamese", lambda vi, en: vi), ("English", lambda vi, en: en)):
        world, longest, whole = World(), 0, 0
        world.deps.pick = pick
        for host in ["a" * n + ".vn" for n in range(1, 64)] + [".".join(["x" * 63] * 3 + ["y" * 50, "kholanh.vn"])]:
            world.connect(base=f"https://{host}/v1")
            said = world.refresh()["error"]
            longest, whole = max(longest, len(said)), max(whole, len(host) if host in said else 0)
        world.connect(docs_url=DOCS)
        world.serve(DOCS, "<html>")
        print(f"  {lang}: longest 'not found' {longest}, whole host names up to {whole} characters, 'a web page' {len(world.refresh()['error'])}")
        shutil.rmtree(world.dir, ignore_errors=True)


# ---- waiting for a file another program holds ---------------------------

def big_map() -> dict:
    """A map at the 8 MB ceiling made of many small fields: the slowest kind to read."""
    from api_map.spec import SpecReader
    from api_map.store import trim, MAX_FILE_BYTES
    doc = swelling_spec("nested")
    data = {"version": 1, "sources": [], "auth": {}, "operations": SpecReader(doc, "/", "https://a.vn", "a.vn").read()["operations"]}
    trim(data, MAX_FILE_BYTES)
    return data


def holder_child(path: str, rounds: str) -> None:
    """Another program: opens the map, reads and parses it, then closes it, so many times over."""
    for _ in range(int(rounds)):
        with open(path, "rb") as handle:
            start = time.perf_counter()
            json.loads(handle.read())
            print(f"{time.perf_counter() - start:.3f}", flush=True)


def busy_file() -> None:
    """Rule: the longest wait that by itself stays inside the 3 seconds imposed on a refresh (L2-42). A made-up clock
    gives the same answer on every machine; the real reader below only shows how far away real life is."""
    from api_map import store as unit
    folder = tempfile.mkdtemp(prefix="thu_con_so_")
    maps = unit.MapStore(folder)
    real, kept = unit.time, unit.BUSY_TOTAL_S

    def held(seconds: float) -> tuple:
        """(saved?, seconds waited, tries) when another program keeps the file so long."""
        now, tries = [0.0], [0]

        def sleep(wait):
            now[0] += wait

        def action():
            tries[0] += 1
            now[0] += 0.0001                             # what one failed try takes
            if now[0] < seconds:
                raise PermissionError()
        unit.time = type("Clock", (), {"perf_counter": staticmethod(lambda: now[0]), "sleep": staticmethod(sleep)})
        try:
            maps._retry(action)
            return True, now[0], tries[0]
        except PermissionError:
            return False, now[0], tries[0]
        finally:
            unit.time = real
    for total in (2.7, 2.85, 3.0, 3.15, 3.3):
        unit.BUSY_TOTAL_S = total
        saved, waited, tries = held(10 ** 6)
        print(f"  BUSY_TOTAL_S {total}: gives up after {waited:.2f}s and {tries} tries, inside 3 s: {round(waited, 2) <= 3}; "
              f"a file free after 2.95 s is saved: {held(2.95)[0]}")
    unit.BUSY_TOTAL_S = kept
    print("  waits without a step to choose:", ", ".join(
        f"held {h}s -> {held(h)[1]:.2f}s in {held(h)[2]} tries" for h in (0.02, 0.2, 0.8, 1.2)))
    maps.write("a", big_map())
    crowd = [subprocess.Popen([sys.executable, __file__, "holder_child", str(maps.file("a")), "10"], stdout=subprocess.PIPE, text=True)
             for _ in range(os.cpu_count() or 1)]
    slow = [float(row) for child in crowd for row in child.communicate()[0].split()]
    print(f"  for comparison: with every core busy, a program reads and parses an 8 MB map in {max(slow):.2f}s")
    shutil.rmtree(folder, ignore_errors=True)


# ---- how much later words count in a question ---------------------------

def word_weight() -> None:
    from api_map.store import Index
    shop, own = shop_map(), own_map()
    def fill(text, kind):
        return text.replace("{ten}", kind).replace("{so_nhieu}", many(kind))
    given, library = questions_file(), library_map()
    for power in (0, 1, 2):
        kept, Index._weight = Index._weight, staticmethod(lambda p, power=power: 1 / p ** power)
        a, b, c = Index(shop), Index(own), Index(library)
        firsts = [ranks(a, shop, q).count(1) for q in shop_questions().values()]
        mixed = ranks(b, own, OWN_QUESTIONS)
        broken = sum(ranks(a, shop, [(fill(r["cau"], k), fill(r["dung"], k)) for k in KINDS]).count(1) < r["san_dung_dau"]
                     for r in given["cua_hang"])
        broken += sum(not 0 < ranks(c, library, [(r["cau"], r["dung"])])[0] <= r["san_hang"] for r in given["so_do_hai"])
        # one early word against three later ones, both of one kind (else the kind named in full decides, loi-noi 28)
        late = [("send the refund label of the shipment of this order", "POST /orders/{id}/refund-shipment-label")]
        rows = [op("POST", "/orders/{id}/send", "", "Send an order"), op("POST", "/orders/{id}/refund-shipment-label", "", "Refund the shipment label"),
                op("GET", "/orders", "", "")]
        won = ranks(Index(rows), rows, late)[0] == 1
        print(f"  weight 1 / place ** {power}: shop map first {firsts}, own map {mixed.count(1)}/{len(mixed)}, floors of cau-hoi.json "
              f"broken {broken}, three later words beat one early word: {won}, {'passes' if won and not broken else 'FAILS'}")
        Index._weight = staticmethod(kept)


# ---- fields kept of one body --------------------------------------------

def body_nodes() -> None:
    from api_map import spec as unit
    from api_map.store import encode
    leaf = {"type": "string"}

    def tiers(width, depth):
        node = leaf
        for _ in range(depth):
            node = {"type": "object", "properties": {f"truong_{i}": node for i in range(width)}}
        return node

    def count(schema):
        return sum(1 + count(s) for s in schema.get("properties", {}).values())
    circle = {"type": "object", "properties": {f"truong_{i}": {"$ref": f"#/components/schemas/V{i}"} for i in range(20)}}
    doc = {"openapi": "3.0.0", "components": {"schemas": {f"V{i}": dict(circle) for i in range(20)}}}
    kept = unit.BODY_NODES
    for most in (1000, 1110, 1111, 1112, 1222, 1333):
        unit.BODY_NODES = most
        flat, deep, wide = (unit.SpecReader(doc, "/", "https://a.vn", "a.vn").compact(s)
                            for s in (tiers(400, 1), tiers(10, 3), circle))
        print(f"  BODY_NODES {most}: 400 plain fields -> {count(flat)}, 3 tiers of 10 fields (1110) -> {count(deep)}, "
              f"a body that runs in circles costs the AI {len(encode(wide)):,} bytes")
    unit.BODY_NODES = kept


# ---- places tried below a base URL with a path --------------------------

def under_base() -> None:
    from api_map import fetch as unit
    kept = unit.UNDER_BASE
    for most in (3, 4, 5):
        unit.UNDER_BASE = most
        urls = unit.probe_urls("https://a.vn/kho/", ("https", "a.vn", 443))[:unit.MAX_REQUESTS]
        lost_below = [p for p in unit.PROBES[:4] if f"https://a.vn/kho/{p}" not in urls]
        lost_top = [p for p in unit.PROBES if f"https://a.vn/{p}" not in urls]
        print(f"  UNDER_BASE {most}: general places missed below the base {lost_below}, places missed at the root {lost_top}")
    unit.UNDER_BASE = kept


# ---- maps kept in memory ------------------------------------------------

def cache_maps() -> None:
    from api_map.store import MapStore
    folder = tempfile.mkdtemp(prefix="thu_con_so_")
    data = big_map()
    writer = MapStore(folder)
    for name in "abc":
        writer.write(name, data)
    for most in (1, 2, 3):
        store, reads = MapStore(folder, cache_maps=most), [0]
        remember = store._remember

        def counted(*args):
            reads[0] += 1                                # called once for every file read from the disk
            remember(*args)
        store._remember = counted
        before = private_bytes()
        for name in "abc":                               # an earlier job left its map behind
            store.load(name).index
        full = private_bytes() - before
        store.load("a")
        store.load("b")
        reads[0] = 0
        for turn in range(20):                           # reads from one service, writes to the other
            store.load("ab"[turn % 2]).index.lookup("POST", "/muc7")
        print(f"  CACHE_MAPS {most}: 20 calls between two services read the file again {reads[0]} times, "
              f"{len(store._cache)} maps stay in memory (about {full / 1e6:.0f} MB)")
        del store
    shutil.rmtree(folder, ignore_errors=True)


# ---- a full operation cut to half its size, and doubled letters ---------

def detail_shares() -> None:
    from api_map import store as unit
    one = op("POST", "/a", "", "", "", [f"tham_so_{i:03}" for i in range(100)])
    one["body"] = {"content_type": "application/json", "schema": {"type": "object", "properties": {
        f"truong_{i:03}": {"type": "string"} for i in range(230)}}}
    kept = unit.DETAIL_SHARES
    for parts in (1, 2, 3):
        unit.DETAIL_SHARES = parts
        got = unit._cut_detail(one, unit._detail(one) // 2, unit._Slimmer())
        params, fields = len(got["params"]), len(got["body"]["schema"].get("properties", {}))
        print(f"  DETAIL_SHARES {parts}: of 100 parameters {params} stay, of 230 body fields {fields}; "
              f"the side that loses most keeps {min(params / 100, fields / 230):.0%}")
    unit.DETAIL_SHARES = kept


def doubled_letters() -> None:
    import re
    from api_map import text as unit
    kept = unit._DOUBLED
    for before in (1, 2, 3):
        unit._DOUBLED = re.compile("(?<=" + "[a-z]" * before + r")([^aeiou])\1$")
        meet = [f"{a}/{b}" for a, b in (("shipped", "ship"), ("cancelled", "cancel"), ("tagged", "tag")) if unit.root(a) == unit.root(b)]
        print(f"  {before} letters before a doubled one: meet {meet}, 'add' and 'ad' mixed up: {unit.root('add') == unit.root('ad')}")
    unit._DOUBLED = kept


# ---- how far beyond a cut to look for a key ------------------------------

def key_form() -> None:
    """Rule: the smallest reach with which no written form of a key that starts before the cut is missed."""
    from urllib.parse import quote
    from api_map import text as unit
    kept = unit.KEY_FORM
    keys = {"letters": "kL9mN2pQ7rS4", "Vietnamese": "khoá-bí-mật", "emoji": "\U0001F600\U0001F511\U0001F680"}
    for most in (11, 12, 13):
        unit.KEY_FORM, missed = most, []
        for name, key in keys.items():
            forms = {"plain": key, "percent": quote(key, safe=""), "every byte percent": "".join(f"%{b:02X}" for b in key.encode()),
                     "JSON escapes": "".join(f"\\u{int.from_bytes(key.encode('utf-16-be')[i:i + 2], 'big'):04x}"
                                             for i in range(0, len(key.encode("utf-16-be")), 2))}
            for how, form in forms.items():
                cutter = unit.Cutter(300, lambda text, form=form: text.replace(form, "***"), len(key))
                if form[:1] in cutter(unit.clip, "." * 299 + form + " het")[299:]:
                    missed.append(f"{name}, {how}")
        print(f"  KEY_FORM {most}: pieces of a key left behind: {missed or 'none'}")
    unit.KEY_FORM = kept


# ---- megabytes of text shared by many operations (loi-noi 20) -----------

def long_texts() -> None:
    from test_api_map import DOCS, World, shared_text_files
    names = ("summary", "description", "tag", "parameter", "parameter values", "body fields", "Swagger form", "Postman folder")
    size = 5 * 1024 * 1024
    for kind, text in (("words", "Tao phieu " * (size // 10)), ("blanks first", " " * size + "Xem phieu"),
                       ("blank lines first", "\n" * (size // 2 - 20) + "Xem phieu")):
        took = []
        for doc in shared_text_files(text, 5000, 3):
            world = World()
            world.connect(docs_url=DOCS, base="https://thu.kholanh.vn")
            world.serve(DOCS, json.dumps(doc))
            start = time.perf_counter()
            assert world.refresh()["operations"] == 5000
            took.append(time.perf_counter() - start)
            shutil.rmtree(world.dir, ignore_errors=True)
        print(f"  {kind}: " + ", ".join(f"{name} {t:.2f}s" for name, t in zip(names, took)))


# ---- maps made to be slow to search (loi-noi 29) -------------------------

ADDRESS_ROOM = 8000 - BASE_LENGTH                        # an address up to 8,000 bytes is stored whole (L2-44)


def chain(count: int, segment, start: str = "") -> list:
    """GET /s0, /s0/s1, /s0/s1/s2...: each path is the one before and one segment more, while the address fits."""
    ops, path = [], start
    for i in range(count):
        path += "/" + segment(i)
        if len(path) > ADDRESS_ROOM:
            break
        ops.append(op("GET", path, "", ""))
    return ops


def deep(count: int, tail, unit=lambda i, j: "ab") -> list:
    """`count` addresses close to 8,000 bytes: segments of `unit`, then the tail that tells them apart."""
    ops = []
    for i in range(count):
        end, path, j = tail(i), [], 0
        room = ADDRESS_ROOM - len(end)
        while True:
            piece = "/" + unit(i, j)
            room -= len(piece)
            if room < 0:
                break
            path.append(piece)
            j += 1
        ops.append(op("GET", "".join(path) + end, "", ""))
    return ops


def with_names(count: int, name) -> list:
    """Operations with 100 parameters each, as many as a map keeps."""
    return [op("GET", f"/muc{i}", "", "Xem muc", "", [name(i, j) for j in range(100)]) for i in range(count)]


def bad_maps() -> dict:
    """name -> (operations, a name they carry). Every one can be stored: 5,000 operations, 8 MB, addresses up to 8,000 bytes."""
    thousand = "-".join(f"tu{j}" for j in range(1000))
    same_end = ["/".join([""] + [f"{'abcdefghijkl'[k]}{i // 7 ** k % 50}x{i if k == 0 else 0}" for k in range(4 + i % 8)] + ["muc"])
                for i in range(5000)]
    return {
        "chain of one word, 300": lambda: (chain(300, lambda i: "ab"), "ab"),
        "chain of one word, 500": lambda: (chain(500, lambda i: "ab"), "ab"),
        "chain of one word, 600": lambda: (chain(600, lambda i: "ab"), "ab"),
        "chain of one word, full": lambda: (chain(5000, lambda i: "ab"), "ab"),
        "chain of one letter, full": lambda: (chain(5000, lambda i: "b"), "b"),
        "chain of new words, 600": lambda: (chain(600, lambda i: f"tu{i}"), "tu250"),
        "chain of new words, full": lambda: (chain(5000, lambda i: f"tu{i}"), "tu900"),
        "chain with holes": lambda: (chain(5000, lambda i: "{id}" if i % 2 else "ab"), "ab"),
        "chain with holes, new words": lambda: (chain(5000, lambda i: "{id}" if i % 2 else f"tu{i}"), "tu300"),
        "50 chains of 100": lambda: ([o for k in range(50) for o in chain(100, lambda i: "ab", f"/goc{k}")], "ab"),
        "50 chains of 100, new words": lambda: ([o for k in range(50) for o in chain(100, lambda i: f"tu{i}", f"/goc{k}")], "tu50"),
        "250 chains of 20, holes": lambda: ([o for k in range(250) for o in chain(20, lambda i: "{id}" if i % 2 else "ab", f"/goc{k}")], "ab"),
        "8 MB of paths, one word": lambda: (deep(1040, lambda i: f"/cuoi{i}"), "cuoi7"),
        "8 MB of paths, one letter": lambda: (deep(1040, lambda i: f"/cuoi{i}", lambda i, j: "b"), "b"),
        "8 MB of paths, new words": lambda: (deep(1040, lambda i: f"/cuoi{i}", lambda i, j: f"t{i:x}y{j:x}"), "t7y9"),
        "8 MB of paths, camelCase": lambda: (deep(1040, lambda i: f"/cuoi{i}", lambda i, j: "aB" * 50), "cuoi7"),
        "8 MB of paths, Vietnamese": lambda: ([op("GET", f"/{'đơn-hàng/' * 700}{i}", "", "") for i in range(780)], "đơn hàng"),
        "8 MB of paths, holes in segments": lambda: (deep(1040, lambda i: f"/cuoi{i}", lambda i, j: f"a{{x}}b{i % 9}{{y}}"), "cuoi7"),
        "one segment, 2,600 holes": lambda: (deep(1000, lambda i: f"x{i}", lambda i, j: ("{a}x" * 1950)), "x7"),
        "5,000 kinds of one name": lambda: ([op("GET", path, "", "") for path in same_end], "muc"),
        "10 spellings of 500 kinds": lambda: ([op(m, f"/a{i}/b/c/d/muc{t}", "", "Xem muc") for i in range(500) for m, t in (
            ("GET", ""), ("POST", ""), ("GET", "/{id}"), ("PUT", "/{id}"), ("DELETE", "/{id}"),
            ("GET", "/{id}/con"), ("POST", "/{id}/con"), ("GET", "/{id}/con/{so}"), ("PUT", "/{id}/con/{so}"), ("DELETE", "/{id}/con/{so}"))], "muc"),
        "a segment of 1,000 words": lambda: ([op("GET", f"/{thousand}-{i}", "", "") for i in range(1300)], thousand.replace("-", " ")),
        "a segment of 1,000 own words": lambda: ([op("GET", "/" + "-".join(f"t{i:x}y{j:x}" for j in range(1000)), "", "") for i in range(1000)],
                                                 " ".join(f"t7y{j:x}" for j in range(1000))),
        "names of every length": lambda: ([op("GET", "/" + "-".join(["ab"] * (i + 1)), "", "") for i in range(2600)], "ab ab ab"),
        "a word of 7,900 letters": lambda: ([op("GET", "/" + "kho" * 2630 + str(i), "", "") for i in range(1000)], "kho" * 2630 + "7"),
        "a word of 7,900 vowels": lambda: ([op("GET", "/" + str(i) + "a" * 7900 + "e", "", "") for i in range(1000)], "7" + "a" * 7900 + "e"),
        "a word with an ending": lambda: ([op("GET", "/" + str(i) + "a" * 7900 + "ing", "", "") for i in range(1000)], "aaaing"),
        "summaries of one word": lambda: ([op("GET", f"/muc{i}", "", ("don " * 75).strip()) for i in range(5000)], "don"),
        "summaries of one phrase": lambda: ([op("GET", f"/muc{i}", "", ("xem don hang moi cua khach " * 11).strip()) for i in range(5000)], "don hang moi"),
        "summaries of new words": lambda: ([op("GET", f"/muc{i}", "", " ".join(f"t{i:x}y{j}" for j in range(45))[:300]) for i in range(5000)], "t7y9"),
        "everything 300 long": lambda: ([op("GET", f"/m{i}/" + "/".join(f"p{i:x}{j}" for j in range(45)), "".join(f"Q{i:x}z{j}" for j in range(43)),
                                            " ".join(f"s{i:x}y{j}" for j in range(43)), " ".join(f"r{i:x}y{j}" for j in range(43))) for i in range(5000)], "s7y9"),
        "8 MB of parameter names": lambda: (with_names(5000, lambda i, j: " ".join(f"n{i:x}{j:x}{k:x}" for k in range(40))), "n739"),
        "names made of a common piece": lambda: ([op("GET", f"/muc{i}", "", "".join(f" muc{i}a{j}" for j in range(30))) for i in range(5000)], "muc"),
    }


THROUGH_READER = ("chain of one word, 500", "8 MB of paths, new words", "summaries of one phrase")      # also read from a description file


def bad_questions(ops: list, name: str) -> list:
    return [name, f"blorf {name}", " ".join([name] * 12), "show me everything from last week", f"xem tất cả {name} hôm qua",
            f"delete the {name} of the {name} with this id", ops[len(ops) // 2]["path"], "GET " + ops[-1]["path"]]


def bad_child(which: str, through: str) -> None:
    """Stores the map as a customer has it, reads it back, then times the index, every question and a lookup."""
    from api_map.store import MapStore
    ops, name = bad_maps()[which]()
    folder = tempfile.mkdtemp(prefix="thu_con_so_")
    try:
        if through == "reader":
            import httpx
            doc = {"openapi": "3.0.0", "info": {"title": "D"}, "servers": [{"url": "/"}],
                   "paths": {o["path"]: {o["method"].lower(): {"summary": o["summary"]}} for o in ops}}
            maps = quiet_maps(folder, lambda request: httpx.Response(200, content=json.dumps(doc).encode()))
            assert asyncio.run(maps.reread("a"))["ok"]
            store = maps.store
        else:
            store = MapStore(folder)
            store.write("a", {"version": 1, "operations": ops})
        store._cache.clear()
        loaded, size = store.load("a"), store.file("a").stat().st_size
        ops = loaded.ops
        before, start = private_bytes(), time.perf_counter()
        index = loaded.index
        build, held = time.perf_counter() - start, private_bytes() - before
        took, wrong = [], ""
        for text in bad_questions(ops, name):
            start = time.perf_counter()
            rows = index.search(text, 10)
            took.append(time.perf_counter() - start)
            if "/" in text and " " not in text.replace("GET ", "") and ops[rows[0] if rows else 0]["path"] != text.replace("GET ", ""):
                wrong += " typed path not first;"
        start = time.perf_counter()
        for place in (0, len(ops) // 2, len(ops) - 1):
            if index.lookup(ops[place]["method"], ops[place]["path"]) != place:
                wrong += " lookup wrong;"
        index.lookup("GET", ops[-1]["path"].replace("{", "").replace("}", "") + "x")
        look = time.perf_counter() - start
        print(json.dumps([len(ops), size, build, took, look, held, wrong]))
    finally:
        shutil.rmtree(folder, ignore_errors=True)


SLOW = {"chain of one word, 500": (1, 0.1), "50 chains of 100": (1, 0.2), "50 chains of 100, new words": (1, 0.2),
        "5,000 kinds of one name": (1, 0.1)}             # seconds for the index and for a question; imposed, others 2 and 0.2


def bad_map(which: str, through: str = "store", patience: int = 60):
    """What bad_child measured, or None when it did not end in time."""
    try:
        done = subprocess.run([sys.executable, __file__, "bad_child", which, through], check=True, stdout=subprocess.PIPE, timeout=patience)
        return json.loads(done.stdout)
    except subprocess.TimeoutExpired:
        return None


def too_slow(which: str, got) -> bool:
    """Whether a shape passed a limit of L2-45, gave a wrong answer or never ended."""
    most_build, most_search = SLOW.get(which, (2, 0.2))
    return got is None or bool(got[2] >= most_build or max(got[3]) >= most_search or got[4] >= most_search or got[6])


def index_memory() -> None:
    """What an index keeps in memory, without the map itself."""
    from api_map.store import Index
    maps = {"ordinary, 5,000 operations": lambda: ((shop_map() * 4)[:5000], "")}
    for name, build in {**maps, **{n: bad_maps()[n] for n in ("chain of one word, full", "chain of new words, full", "8 MB of paths, new words")}}.items():
        ops, _ = build()
        tracemalloc.start()
        index = Index(ops)
        held, most = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        print(f"  {name}: the index keeps {held / 1e6:.1f} MB, {most / 1e6:.1f} MB while it is built ({index.size} operations)", flush=True)


def slow_maps() -> None:
    """Every shape in its own process with a time limit; the verdict is computed, a shape that hangs is a failure."""
    failed = []
    for which, through in [(which, "store") for which in bad_maps()] + [(which, "reader") for which in THROUGH_READER]:
        got = bad_map(which, through)
        label = f"{which}{' (read from a file)' if through == 'reader' else ''}"
        if got is None:
            failed.append(label)
            print(f"  BAD {label:46} not done after 60 s", flush=True)
            continue
        count, size, build, took, look, held, wrong = got
        bad = too_slow(which, got)
        failed += [label] * bool(bad)
        print(f"  {'BAD' if bad else 'ok '} {label:46} {count:4} operations, {size / 1e6:4.2f} MB, index {build:5.2f}s +{held / 1e6:3.0f} MB, "
              f"first question {took[0]:6.3f}s, slowest {max(took):6.3f}s (no. {took.index(max(took)) + 1}), lookups {look:5.3f}s{wrong}", flush=True)
    print(f"  over the limits: {failed or 'none'}")


def steps(action, most: int = 5_000_000) -> int:
    """How many steps (bytecodes) Python takes for this: the same on every machine, however busy, and from the first run on.
    Python versions differ in the number, so compare only counts of one version. More than `most` end it."""
    count = [0]

    def step(*_):
        count[0] += 1

    def limit(*_):
        if count[0] > most:
            raise OverflowError(f"more than {most:,} steps")

    watch = getattr(sys, "monitoring", None)
    if watch:                       # 3.12 and later: there sys.settrace misses the steps of a function's first run
        tool = next(i for i in range(6) if watch.get_tool(i) is None)
        watch.use_tool_id(tool, "steps")
        events = watch.events       # raising at any instruction can crash Python; at a call or a loop's jump it cannot
        for event, call in ((events.INSTRUCTION, step), (events.PY_START, limit), (events.JUMP, limit)):
            watch.register_callback(tool, event, call)
        watch.set_events(tool, events.INSTRUCTION | events.PY_START | events.JUMP)
        try:
            action()
        finally:
            watch.set_events(tool, 0)
            for event in (events.INSTRUCTION, events.PY_START, events.JUMP):
                watch.register_callback(tool, event, None)
            watch.free_tool_id(tool)
        return count[0]

    def trace(frame, event, _arg):
        frame.f_trace_opcodes, frame.f_trace_lines = True, False
        if event == "opcode":
            step()
            limit()
        return trace
    before = sys.gettrace()
    sys.settrace(trace)
    try:
        action()
    finally:
        sys.settrace(before)
    return count[0]


class CountedName(tuple):
    """The name of a path segment that takes Python steps to hash or compare, so that `steps` sees work done inside tuples."""
    __slots__ = ()

    def __hash__(self):
        return tuple.__hash__(self)

    def __eq__(self, other):
        return tuple.__eq__(self, other)

    def __lt__(self, other):
        return tuple.__lt__(self, other)


# shape -> (first size, operations and a question that names them, how many times more text twice the size has)
GROWING = {
    "30 paths of one word": (60, lambda n: (chain(30, lambda i: "ab", "/ab" * n), "blorf the ab"), 2),
    "30 paths of new words": (60, lambda n: (chain(30, lambda i: f"z{i}", "".join(f"/t{j}" for j in range(n))), "blorf the z9"), 2),
    "30 paths of own words": (60, lambda n: ([op("GET", "".join(f"/t{i}y{j}" for j in range(n)), "", "") for i in range(30)], "blorf the t7y50"), 2),
    "30 paths, holes in a segment": (60, lambda n: ([op("GET", f"/{'{a}x' * n}/b{i}", "", "") for i in range(30)], "blorf the b7"), 2),
    "a chain, longer and more of them": (30, lambda n: (chain(n, lambda i: "ab"), "blorf the ab"), 4),
    "kinds of one name": (100, lambda n: ([op("GET", f"/k{i}/a/b/c/muc", "", "") for i in range(n)], "blorf the muc"), 2)}


def growth_child(shape: str) -> None:
    """How many times more steps an index, a question and a lookup take when the shape is twice the size."""
    from api_map import store
    real, counts = store.action_free, []
    store.action_free = lambda text: CountedName(real(text)) if real(text) else ()
    size, build, _ = GROWING[shape]
    for n in (size, 2 * size):
        (ops, question), made = build(n), []
        called = ops[-1]["path"].replace("{", "").replace("}", "")
        counts.append((steps(lambda: made.append(store.Index(ops))), steps(lambda: made[0].search(question, 10)),
                       steps(lambda: made[0].lookup("GET", called))))
    print(json.dumps([after / before for before, after in zip(*counts)]))


def growth(shape: str):
    """What growth_child found (index, question, lookup), or None when it took too many steps or too long."""
    try:
        done = subprocess.run([sys.executable, __file__, "growth_child", shape], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=60)
        return json.loads(done.stdout) if done.returncode == 0 else None
    except subprocess.TimeoutExpired:
        return None


def grows_too_fast(shape: str, got) -> bool:
    """Work that follows the text grows as many times as the text (twice), work that follows its square four times:
    the line is in the middle."""
    return got is None or max(got) > 1.5 * GROWING[shape][2]


def work_growth() -> None:
    for shape, (_, _, text) in GROWING.items():
        got = growth(shape)
        print(f"  {'BAD' if grows_too_fast(shape, got) else 'ok '} {shape}: text x{text}, " + (
            "steps of the index x{:.2f}, a question x{:.2f}, a lookup x{:.2f}".format(*got) if got else "not done"), flush=True)


def wordy_shop() -> list:
    """A full map of ordinary operations, every summary as long as a stored one may be (300 characters, L2-20). The shop
    map is in it four times: only the very last character of a summary tells the copies of an operation apart."""
    return [{**row, "summary": ("mo ta " * 60)[:290] + f" cuoi{i % 1350:04}{i // 1350}"} for i, row in enumerate((shop_map() * 4)[:5000])]


def read_max() -> None:
    """Rule: the fewest characters with which such a map is read to its last word. Then upwards until the slowest
    index passes its 2 seconds."""
    from api_map import store as unit
    ordinary = wordy_shop()
    heavy = [bad_maps()[name]() for name in ("8 MB of paths, new words", "everything 300 long", "a segment of 1,000 own words")]
    kept = unit.READ_MAX
    for most in (1_600_000, 1_700_000, 1_800_000, 1_900_000, 2_000_000, 2_100_000, 2_500_000, 3_000_000, 3_500_000, 4_000_000, 4_500_000):
        unit.READ_MAX = most
        index = unit.Index(ordinary)
        lost = sum(pos not in index.search(ordinary[pos]["summary"].split()[-1], 1) for pos in range(0, 5000, 50))
        slow = max(quickest(lambda ops=ops: unit.Index(ops)) for ops, _ in heavy)
        print(f"  READ_MAX {most:,}: last word of the summary lost in {lost} of 100 operations; slowest index {slow:.2f}s, "
              f"{'passes' if not lost and slow < 2 else 'FAILS'}", flush=True)
    unit.READ_MAX = kept


def asked_max() -> None:
    """Rule: the shortest limit with which a question that quotes all that search reads of an ordinary operation finds it.
    Then upwards until a question can take 0.2 seconds (L2-45)."""
    from api_map import store as unit
    ordinary = wordy_shop()
    index = unit.Index(ordinary)
    quotes = [(pos, " ".join([o["method"], o["path"], o["operation_id"], *o["tags"], *(p["name"] for p in o["params"]), o["summary"]]))
              for pos, o in enumerate(ordinary) if 1350 <= pos < 2700]
    quotes = sorted(quotes, key=lambda quote: -len(quote[1]))[:100]
    heavy = [(unit.Index(ops), ops[-1]) for which in ("chain of new words, full", "8 MB of paths, new words", "everything 300 long",
                                                      "summaries of new words", "8 MB of parameter names") for ops, _ in [bad_maps()[which]()]]
    strange = " ".join(a + b for a in "bcdghklmnpqrtvx" for b in "0123456789bcdghklmnpqrtvxaeiouy")      # short words, most of them unknown
    kept = unit.ASKED_MAX
    for most in (370, 390, 409, 410, 411, 430, 450, 600, 900, 1400, 2000):
        unit.ASKED_MAX = most
        lost = sum(index.search(text, 1) != [pos] for pos, text in quotes)
        slow = max(quickest(lambda text=text: big.search(text, 10)) for big, last in heavy for text in (
            " ".join(last[k] for k in ("path", "operation_id", "summary")).replace("/", " "), strange))
        print(f"  ASKED_MAX {most}: {lost} of the 100 longest quotes miss their operation; slowest question {slow:.3f}s, "
              f"{'passes' if not lost and slow < 0.2 else 'FAILS'}", flush=True)
    unit.ASKED_MAX = kept


def quickest(action, times: int = 3) -> float:
    took = []
    for _ in range(times):
        start = time.perf_counter()
        action()
        took.append(time.perf_counter() - start)
    return min(took)


def speed() -> None:
    from api_map.store import MapStore
    folder = tempfile.mkdtemp(prefix="thu_con_so_")
    store = MapStore(folder)
    store.write("a", {"version": 1, "operations": (shop_map() * 4)[:5000]})
    store._cache.clear()

    def each(times, action):
        start = time.perf_counter()
        for i in range(times):
            action(i)
        return (time.perf_counter() - start) / times * 1000
    first = each(1, lambda i: store.load("a").index)
    index = store.load("a").index
    print(f"  5,000 operations: first use {first:.0f} ms, then a sentence "
          f"{each(100, lambda i: index.search('I want to delete the order with this id', 10)):.1f} ms, a lookup "
          f"{each(1000, lambda i: index.lookup('GET', '/admin/orders/15')):.3f} ms, a status {each(100, lambda i: store.summary('a')):.2f} ms")
    shutil.rmtree(folder, ignore_errors=True)


ALL = ("search_quality", "named_kinds", "word_weight", "memory", "body_nodes", "under_base", "cache_maps", "detail_shares", "doubled_letters",
       "key_form", "busy_file", "long_texts", "long_addresses", "ending_max", "halves", "sentences", "slow_maps", "index_memory", "work_growth", "read_max", "asked_max", "speed")

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:2] == ["memory_child"]:
        memory_child(sys.argv[2])
    elif sys.argv[1:2] == ["read_child"]:
        read_child(sys.argv[2])
    elif sys.argv[1:2] == ["long_child"]:
        long_child(*sys.argv[2:])
    elif sys.argv[1:2] == ["growth_child"]:
        growth_child(sys.argv[2])
    elif sys.argv[1:2] == ["bad_child"]:
        bad_child(*sys.argv[2:])
    elif sys.argv[1:2] == ["holder_child"]:
        holder_child(*sys.argv[2:])
    elif sys.argv[1:2] == ["chi_bao"]:
        named_kinds("chi_bao")
    else:
        for chosen in sys.argv[1:] or ALL:
            print(chosen, flush=True)
            globals()[chosen]()
