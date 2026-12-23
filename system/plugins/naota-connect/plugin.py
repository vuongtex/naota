"""Bundled plugin `naota-connect`: tool `naota_add_mcp`, adding an MCP server to Connections from chat.

The gap it closes
-----------------
"Thêm MCP này cho anh" used to have no right answer. The connection store was writable only
through `/connect/add`, which needs the web sign-in, so Naota was left with two bad options:

* Run `claude mcp add ...` in a shell. That writes Claude Code's own config: only the Claude
  engine sees the server, the other brains do not, and the Connections page shows it in the
  folded "Kết nối sẵn của Claude Code và Codex" section (closed and lazily loaded) instead of
  under "Đã kết nối". The owner opened the page, saw nothing new, and decided Naota had lied.
* Tell the owner "anh vào trang Kết nối tự thêm nhé". Accurate, and no help at all.

Here the entry goes straight into `mcp_store`, the store `/connect/catalog` lists. It appears
under "Đã kết nối" at once, every brain reaches it through the hub, and it gets the permission
checks and logs of a connection added by hand.

Guard rails (fixed in code; no argument turns any of them off)
--------------------------------------------------------------
* `op=add` needs Full access and `op=find` needs safe; customer bots never see the tool
  (OWNER_ONLY_TOOLS in mcp_hub.py). Until the 2026-11-05 security fix op=add needed only safe,
  which let an "auto" chatbot steered by a stranger, or an auto background job, plug any server
  into the store all brains share and make Naota dial arbitrary addresses, internal ones too.
* New entries start at `readonly`, because Naota never raises its own permissions (the owner
  does that on the Connections page). A higher `perm` is passed only when the owner plainly
  asked, and the reply names the level that was set.
* A `stdio` entry RUNS A COMMAND on the server. It is stored switched OFF and never test dialled,
  since dialling would already run the command; the owner reads it and switches it on from the
  page. Nothing here can start it, or API engines (which have no shell) would get a shell through
  the back door.
* A service the catalog already offers (Gmail, Calendar, POS...) is never duplicated as a custom
  entry. Those need OAuth or a key in their own form, so the tool points at the right card: a
  token-less copy looks exactly like a working account and never works (the Meta Ads entry that
  kept coming back after deletion, fixed by hand in `/connect/oauth/start`).
"""

from __future__ import annotations

import mcp_catalog
import mcp_store

import json
import re
import shlex

TOOL_NAME = "naota_add_mcp"

# op=find lists at most this many entries. The result lands in the chat turn, and API engines cut
# a tool result at 8000 characters (engine._clip_tool_result); a big catalog must still leave
# room for the user's question.
_FIND_MAX = 12

_LABEL_OK = re.compile(r"^[^\x00-\x1f]{1,60}$")
_TRANSPORTS = ("http", "sse", "stdio")
_NETWORK = ("http", "sse")


def _clean(value) -> str:
    return str(value or "").strip()


def _pairs(items) -> dict:
    return {_clean(k): _clean(v) for k, v in items if _clean(k) and _clean(v)}


def _json_object(text: str):
    try:
        decoded = json.loads(text)
    except ValueError:
        return None
    return decoded if isinstance(decoded, dict) else None


def _cap_key_value(raw, dau_phan_cach) -> dict:
    """Headers or env as the model wrote them, as a clean dict.

    Models differ in habit, so three shapes are read: a real dict, a JSON object in a string, and
    lines of "Key: value" or "KEY=value" (`dau_phan_cach` is the separator). Lines that fit none
    of them are dropped quietly.
    """
    if isinstance(raw, dict):
        return _pairs(raw.items())
    text = _clean(raw)
    if not text:
        return {}
    if text.startswith("{"):
        decoded = _json_object(text)
        if decoded is not None:
            return _pairs(decoded.items())
    found = {}
    for line in text.replace("\\n", "\n").split("\n"):
        key, sep, value = line.strip().lstrip("-").strip().partition(dau_phan_cach)
        if sep and _clean(key) and _clean(value):
            found[_clean(key)] = _clean(value)
    return found


def _tham_so(raw) -> list:
    """Arguments of a stdio command, from a list or from one command-line string."""
    if isinstance(raw, (list, tuple)):
        return [_clean(item) for item in raw if _clean(item)]
    text = _clean(raw)
    if not text:
        return []
    try:
        words = shlex.split(text)
    except ValueError:  # an unbalanced quote: fall back to plain spaces
        words = text.split()
    return [word for word in words if word]


def _url_key(url) -> str:
    return _clean(url).rstrip("/").lower()


def _existing(url: str, command: str, args: list):
    """The stored connection that already points at this url or command line, if any."""
    want_url = _url_key(url)
    want_cmd = _clean(command)
    for conn in mcp_store.list_connections():
        if want_url and _url_key(conn.get("url")) == want_url:
            return conn
        if want_cmd and _clean(conn.get("command")) == want_cmd:
            if list(conn.get("args") or []) == list(args):
                return conn
    return None


def _catalog_hits(keyword: str) -> list:
    """Catalog cards whose id, name, group, category or description match the keyword."""
    query = _clean(keyword).lower()
    if not query:
        return []
    words = [w for w in re.split(r"[^\w]+", query, flags=re.UNICODE) if len(w) >= 2]
    hits = []
    for card in mcp_catalog.public_catalog():
        blob = " ".join(
            card.get(field, "") for field in ("id", "name", "group", "category", "description")
        ).lower()
        if query in blob or (words and all(w in blob for w in words)):
            hits.append(card)
    return hits


def _card_text(card: dict) -> str:
    place = f"card '{card.get('group') or card.get('name')}' trong Chợ kết nối"
    if card.get("category"):
        place += f", nhóm {card.get('category')}"
    if card.get("auth_type") == "oauth":
        need = "  Cần ĐĂNG NHẬP (OAuth) nên phải bấm ở trang Kết nối dữ liệu, Naota không đăng nhập hộ được."
    else:
        labels = [f.get("label") or f.get("key") for f in (card.get("fields") or [])]
        need = "  Cần điền: " + (", ".join(labels) or "không rõ, xem tại trang Kết nối dữ liệu") + "."
    return f"- {card.get('name')} ({place})\n{need}"


def _where(cid) -> str:
    return (
        f"Xem và chỉnh ở trang Kết nối dữ liệu, khu 'Đã nối' (mã {cid}): đổi tên, nâng mức quyền, "
        "bật/tắt, xoá."
    )


# ---- op=find -------------------------------------------------------------------------------


def _find(request: dict) -> str:
    query = _clean(request.get("name")) or _clean(request.get("url"))
    cards = _catalog_hits(query)
    out = []
    if not cards:
        out.append(
            f"Chợ kết nối không có dịch vụ nào khớp '{query}'. Nếu người dùng đưa được địa chỉ "
            "MCP (URL) hoặc lệnh chạy thì gọi lại tool này với op=add để tự khai."
        )
    else:
        out.append(f"Chợ kết nối có sẵn {len(cards)} dịch vụ khớp '{query}':")
        out += [_card_text(card) for card in cards[:_FIND_MAX]]
        if len(cards) > _FIND_MAX:
            out.append(f"…(+{len(cards) - _FIND_MAX} dịch vụ nữa, xem đủ ở trang Kết nối dữ liệu)")
        out.append(
            "Dịch vụ trong kho thì đấu bằng card của nó chứ ĐỪNG thêm kiểu tự khai URL - "
            "card mới có sẵn mẫu đăng nhập và phân loại tool đọc/ghi."
        )
    wired = mcp_store.list_connections()
    if wired:
        shown = [
            str(conn.get("label")) + ("" if conn.get("enabled") else " (đang tắt)")
            for conn in wired[:_FIND_MAX]
        ]
        out += ["", "Đang đấu sẵn: " + ", ".join(shown)]
    return "\n".join(out)


# ---- op=add: sign-in after a 401 -----------------------------------------------------------


def _this_chat() -> str:
    """`web:<session id>` of the dashboard chat running the tool, taken from what the host set for
    this turn and never from the model."""
    try:
        import turn_context

        turn = turn_context.current() or {}
    except Exception:
        return ""
    session = str(turn.get("session_id") or "").strip()
    return "web:" + session if session and turn.get("kenh") == "dashboard" else ""


async def _sign_in_reply(cid, label, url, perm, error, ctx, has_key=False) -> str:
    """What to say when the test dial got a 401.

    A server that speaks MCP OAuth gets a sign-in started and its link returned; one without
    OAuth is reported as wanting an API key. '' means neither applies and the caller keeps its
    general message. The verdict comes from mcp_probe, the same probe the "Add MCP" form uses, so
    chat and form agree. The connection stays OFF until the OAuth callback stores a token, turns
    it on and tells this chat. With no public address the provider cannot send the browser back,
    so the reply sends the owner to the Sign in button on the card instead.
    """
    try:
        import oauth_mcp

        if has_key or not oauth_mcp.looks_unauthorized(error):
            return ""
        import mcp_probe

        kind = (await mcp_probe.probe_mcp(url)).get("kind")
        if kind == "key":
            return (
                f"Đã thêm '{label}' vào trang Kết nối dữ liệu, ĐỂ TẮT: máy chủ đòi API key và không có "
                "đăng nhập OAuth. Hỏi người dùng key (lấy ở trang quản trị của nhà cung cấp), rồi "
                "gọi lại op=add với headers 'Authorization: Bearer <key>' (bỏ bản đang tắt này ở "
                "trang Kết nối dữ liệu, hoặc sửa nó và dán key). " + _where(cid)
            )
        if kind != "oauth":
            return ""
        from routes.domain import public_base_url

        base = public_base_url()
    except Exception:
        return ""
    if not base:
        return (
            f"Đã thêm '{label}' vào trang Kết nối dữ liệu, ĐỂ TẮT: máy chủ đòi đăng nhập (401). Naota chưa "
            "biết địa chỉ public của mình nên không tạo được link ở đây. Nói người dùng mở trang "
            "Kết nối dữ liệu, bấm nút Đăng nhập trên thẻ của nó. " + _where(cid)
        )
    follow_up = {
        "enable": True,
        "chat": _this_chat(),
        "brain": str(getattr(ctx, "vault_root", "") or ""),
    }
    callback = base.rstrip("/") + "/connect/oauth/callback"
    started = await oauth_mcp.begin_custom_sign_in(cid, callback, after=follow_up)
    link = started.get("url") if started.get("ok") else ""
    if not link:
        return ""
    if started.get("paste"):
        # The provider only returns to 127.0.0.1, which loads on this machine alone. A
        # link in chat would end on a dead page with nowhere to paste it, so the card handles it:
        # it opens a box for the address of that page.
        return (
            f"Added '{label}' to the Connections page, OFF until signed in: this server uses OAuth "
            "but only returns to the machine's own address (127.0.0.1), so a link here would end "
            "on a page that does not load. Tell the user to open the Connections page and press "
            "Log in on its card; after signing in, they paste the address of the page that did "
            "not load into the box Naota opens. " + _where(cid)
        )
    return (
        f"Đã thêm '{label}' vào trang Kết nối dữ liệu, đang TẮT chờ đăng nhập: máy chủ này dùng OAuth. Đưa "
        "NGUYÊN link này cho người dùng bấm để đăng nhập (dùng một lần, hết hạn sau 10 phút):\n"
        f"{link}\n"
        f"Đăng nhập xong kết nối TỰ BẬT ở mức quyền {perm} và Naota tự báo lại vào chat này, "
        "không cần làm gì thêm. Link hết hạn thì bấm nút Đăng nhập trên thẻ ở trang Kết nối dữ liệu. "
        + _where(cid)
    )


# ---- op=add --------------------------------------------------------------------------------


def _nothing_to_dial(label) -> str:
    """No url and no command: send the owner to a catalog card if there is one, else ask."""
    cards = _catalog_hits(label)
    if not cards:
        return (
            "ERROR: thiếu url (MCP chạy qua mạng) hoặc command (MCP chạy bằng lệnh trên máy). "
            "Hỏi người dùng địa chỉ MCP, hoặc gọi op=find để tra xem Chợ kết nối có sẵn dịch vụ "
            "này chưa."
        )
    listed = "\n".join(_card_text(card) for card in cards[:_FIND_MAX])
    return (
        "Chưa đấu gì cả. Dịch vụ này ĐÃ CÓ SẴN trong Chợ kết nối, đấu bằng card của nó "
        "chứ không tự khai:\n" + listed + "\nNói người dùng mở trang Kết nối dữ liệu, tìm card đó rồi "
        "bấm Nối vào. Naota không tự đăng nhập hộ được."
    )


def _duplicate(conn) -> str:
    state = "đang bật" if conn.get("enabled") else "ĐANG TẮT, bật lại ở trang Kết nối dữ liệu"
    return (
        f"Đã có sẵn rồi, KHÔNG thêm trùng: '{conn.get('label')}' ({state}), "
        f"mức quyền {conn.get('perm')}. " + _where(conn.get("id"))
    )


def _transport(raw, command) -> str:
    chosen = _clean(raw).lower()
    if chosen in _TRANSPORTS:
        return chosen
    return "stdio" if command else "http"


def _switch_off(cid, hub) -> None:
    mcp_store.update_connection(cid, {"enabled": False})
    hub.invalidate_cache()


async def _dial_failed(cid, label, url, perm, result, request, ctx, hub) -> str:
    _switch_off(cid, hub)
    error = result.get("error")
    sign_in = await _sign_in_reply(
        cid, label, url, perm, error, ctx, has_key=bool(request.get("headers"))
    )
    if sign_in:
        try:
            # Mark the card red with its reason right away, so the Sign in button shows without
            # waiting for the next health sweep.
            from connect_health import check_by_id

            await check_by_id(cid)
        except Exception:
            pass
        return sign_in
    # Unlike `/connect/add`, the entry is KEPT. Someone who asked in chat must be able to see it
    # on the page and learn why it is not running, not get an error and an empty page.
    return (
        f"Đã thêm '{label}' vào trang Kết nối dữ liệu nhưng ĐỂ TẮT vì thử kết nối không được: "
        f"{error or 'không rõ lý do'}\n"
        "Nói đúng lỗi này cho người dùng, gợi ý kiểm tra lại URL hoặc key rồi sửa và bật lại. "
        + _where(cid)
    )


async def _add(request: dict, ctx) -> str:
    label = _clean(request.get("name"))
    url = _clean(request.get("url"))
    command = _clean(request.get("command"))
    argv = _tham_so(request.get("args"))
    # Models usually type the whole line ("npx -y abc"); split it rather than make the owner
    # retype it the way the machine wants.
    if command and not argv and " " in command:
        command, *argv = _tham_so(command)

    if not _LABEL_OK.match(label):
        return (
            "ERROR: thiếu name - đặt tên hiển thị cho nguồn này (vd 'Context7', 'POS shop 2'). "
            "Tên này là thứ người dùng thấy ở trang Kết nối dữ liệu."
        )
    if not (url or command):
        return _nothing_to_dial(label)
    twin = _existing(url, command, argv)
    if twin:
        return _duplicate(twin)

    transport = _transport(request.get("transport"), command)
    if transport == "stdio" and not command:
        return "ERROR: transport=stdio thì phải có command (lệnh chạy MCP server)."
    if transport in _NETWORK and not url:
        return f"ERROR: transport={transport} thì phải có url."
    perm = _clean(request.get("perm")).lower()
    if perm not in mcp_catalog.PERM_RANK:
        perm = "readonly"

    cid, problem = mcp_store.add_connection(
        "custom",
        {
            "label": label,
            "transport": transport,
            "url": url,
            "command": command,
            "args": argv,
            "headers": _cap_key_value(request.get("headers"), ":"),
            "env": _cap_key_value(request.get("env"), "="),
            "perm": perm,
        },
    )
    if problem:
        return f"ERROR: không thêm được - {problem}"

    import mcp_hub  # imported here: mcp_hub loads plugins_host, so a module-level import loops

    if transport == "stdio":
        # A command on the server: stored OFF and never dialled, because dialling runs it.
        _switch_off(cid, mcp_hub)
        command_line = " ".join([command, *argv])
        return (
            f"Đã thêm '{label}' vào trang Kết nối dữ liệu nhưng ĐỂ TẮT, vì nguồn này chạy bằng lệnh trên "
            f"máy chủ Naota: `{command_line}`. Người dùng tự đọc lệnh, thấy ổn thì bật ở trang Kết nối dữ liệu "
            f"(Naota không tự bật loại này). Mức quyền đang đặt: {perm}. " + _where(cid)
        )

    result = await mcp_hub.validate_connection(cid)
    if not result.get("ok"):
        return await _dial_failed(cid, label, url, perm, result, request, ctx, mcp_hub)
    mcp_hub.invalidate_cache()
    try:
        mcp_hub.codex_profile("full")  # the ChatGPT/Codex engine picks the source up next turn
    except Exception:
        pass
    return (
        f"Đã đấu xong '{label}' và nó đang chạy: thấy {result.get('tools', 0)} tool, mức quyền "
        f"{perm} (mặc định an toàn, muốn cho ghi thì người dùng tự nâng ở trang Kết nối dữ liệu). "
        "Mọi bộ não đều dùng được nguồn này qua hub. " + _where(cid)
    )


async def _chay(args, ctx) -> str:
    request = args or {}
    op = _clean(request.get("op")).lower()
    if op == "find":
        return _find(request)
    if op == "add":
        return await _add(request, ctx)
    return (
        "ERROR: op phải là 'add' (đấu nguồn mới) hoặc 'find' (tra Chợ kết nối xem đã có sẵn chưa)."
    )


DESCRIPTION = (
    "Đấu thêm một MCP server vào kho Kết nối của Naota, để nó HIỆN trên trang Kết nối dữ liệu và MỌI bộ "
    "não dùng chung được. Gọi tool này mỗi khi người dùng bảo thêm, đấu hay nối một MCP hoặc một "
    "nguồn dữ liệu; TUYỆT ĐỐI không dùng `claude mcp add` hay `codex mcp add` (những lệnh đó ghi "
    "vào config riêng của một CLI, người dùng không thấy trên trang Kết nối dữ liệu). "
    "op=find: tra xem Chợ kết nối đã có sẵn dịch vụ đó chưa (gọi trước khi tự khai URL). "
    "op=add: cần name, kèm url (MCP qua mạng) hoặc command (MCP chạy bằng lệnh). headers dùng "
    "cho key dạng 'Authorization: Bearer xxx'. Mức quyền mặc định là chỉ đọc; chỉ truyền perm "
    "cao hơn khi người dùng nói rõ. Nguồn chạy bằng lệnh luôn được thêm ở trạng thái TẮT để "
    "người dùng tự duyệt. Báo lại cho người dùng là nó nằm ở trang Kết nối dữ liệu."
)


def _text(hint: str) -> dict:
    return {"type": "string", "description": hint}


def _arguments() -> dict:
    fields = {
        "op": {"type": "string", "enum": ["add", "find"]},
        "name": _text(
            "Tên hiển thị ở trang Kết nối dữ liệu (op=add), hoặc từ khoá của dịch vụ (op=find)"
        ),
        "url": _text("Địa chỉ MCP, ví dụ https://mcp.abc.com/mcp"),
        "command": _text("Lệnh chạy MCP trên máy, ví dụ npx"),
        "args": _text("Tham số cho lệnh, ví dụ '-y @abc/mcp-server'"),
        "transport": {"type": "string", "enum": list(_TRANSPORTS)},
        "headers": _text("Header xác thực, mỗi dòng một cặp 'Khoá: giá trị'"),
        "env": _text("Biến môi trường cho lệnh, mỗi dòng một cặp 'KHOA=giá trị'"),
        "perm": {
            "type": "string",
            "enum": ["readonly", "safe", "full"],
            "description": "Mặc định readonly. Chỉ nâng khi người dùng yêu cầu rõ.",
        },
    }
    return {"type": "object", "properties": fields, "required": ["op"]}


def register(ctx):
    ctx.register_tool(
        TOOL_NAME,
        DESCRIPTION,
        _chay,
        schema=_arguments(),
        min_mode="safe",
        op_modes={"add": "full", "find": "safe"},
        emoji="🔌",
    )
