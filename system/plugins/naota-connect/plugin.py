"""Bundled plugin: tool `naota_add_mcp`, which wires one more MCP server into Naota's Connections.

Why it exists
=============
Before this tool, "thêm MCP này cho anh" had no CORRECT path. The connection store could only be
written through `/connect/add`, which sits behind the sign-in, so only the web page could call
it. Naota was left with two ways out, each broken in its own way:

1. Run `claude mcp add ...` in Bash. The server then lands in Claude Code's PRIVATE config, so
   (a) only the Claude engine sees it and the six other brains do not, and (b) the Connections
   page does not list it under "Đã kết nối" but in the collapsed "Kết nối sẵn của Claude Code và
   Codex" section, which is CLOSED by default and only loads when opened. The owner looked at
   the Connections page, saw nothing new and concluded Naota had lied. That was the bug report.
2. Just say "anh vào trang Kết nối tự thêm nhé". True, and useless, since Naota can do it.

This tool writes straight into `mcp_store`, the SAME store the Connections page reads
(`/connect/catalog`). The new source shows under "Đã kết nối" right away, is shared by EVERY brain
through the hub, and carries the same permissions and logs as an account wired by hand.

Safety (MANDATORY; no argument can switch any of it off)
========================================================
- `op=add` needs Full access, `op=find` only safe; customer chatbots never see the tool
  (OWNER_ONLY_TOOLS in mcp_hub.py). Security fix 2026-11-05: op=add used to need only safe, so an
  "auto" chatbot steered by a stranger, or an auto background job, could plug a foreign MCP
  server into the store SHARED by every brain and make the Naota server call any address,
  internal network included.
- The default permission is `readonly`. CLAUDE.md says "Naota KHÔNG tự nâng quyền - user tự nâng
  ở trang Kết nối". The model passes a higher `perm` only when the owner clearly asked, and the
  reply must say which level was set.
- Transport `stdio` RUNS A COMMAND on the Naota server. It is added switched OFF and never test
  dialled, because dialling is already running that command; the owner reads the command and
  switches it on from the Connections page. No argument turns it on directly: API engines have
  no Bash, and letting them spawn a self-starting stdio would be a back door as wide as Bash.
- A service that the Connections catalog already offers (Gmail, Calendar, POS...) never gets a
  parallel "custom" copy. Those need an OAuth sign-in or a key in their own form, so the tool
  points to the right card: an empty-token connection left on the page looks exactly like a real
  account and never works (the Meta Ads "deleted but keeps coming back" case that had to be
  fixed by hand in `/connect/oauth/start`).
"""

from __future__ import annotations

import json
import re
import shlex

import mcp_catalog
import mcp_store

# How many entries op=find lists. A tool result goes straight into the chat turn and API engines
# also cut it at 8000 characters (engine._clip_tool_result); even a 30-connector catalog must not
# crowd out the user's question.
_FIND_MAX = 12

_TEN_HOP_LE = re.compile(r"^[^\x00-\x1f]{1,60}$")
_TRANSPORTS = ("http", "sse", "stdio")


def _chuoi(v) -> str:
    return str(v or "").strip()


def _clean_pairs(items) -> dict:
    return {_chuoi(k): _chuoi(v) for k, v in items if _chuoi(k) and _chuoi(v)}


def _cap_key_value(raw, dau_phan_cach) -> dict:
    """Read the headers/env a model typed. Three shapes are accepted, since each model has its
    habit: a real dict, a JSON string, or lines of "Key: value" / "KEY=value". Anything else is
    skipped instead of raising."""
    if isinstance(raw, dict):
        return _clean_pairs(raw.items())
    text = _chuoi(raw)
    if not text:
        return {}
    if text.startswith("{"):
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = None
        if isinstance(parsed, dict):
            return _clean_pairs(parsed.items())
    pairs = {}
    for line in text.replace("\\n", "\n").split("\n"):
        line = line.strip().lstrip("-").strip()
        if line and dau_phan_cach in line:
            key, value = line.split(dau_phan_cach, 1)
            if _chuoi(key) and _chuoi(value):
                pairs[_chuoi(key)] = _chuoi(value)
    return pairs


def _tham_so(raw) -> list:
    """Arguments of a stdio command: a ready list, or a command-line string ("-y abc --port 3000")."""
    if isinstance(raw, (list, tuple)):
        return [_chuoi(x) for x in raw if _chuoi(x)]
    text = _chuoi(raw)
    if not text:
        return []
    try:
        pieces = shlex.split(text)
    except ValueError:
        pieces = text.split()
    return [piece for piece in pieces if piece]


def _chuan_url(u: str) -> str:
    return _chuoi(u).rstrip("/").lower()


def _trung(url: str, command: str, args: list):
    """An EXISTING connection pointing at the same place, or None, so a request made twice does
    not produce a copy."""
    wanted_url = _chuan_url(url)
    wanted_cmd = _chuoi(command)
    for conn in mcp_store.list_connections():
        if wanted_url and _chuan_url(conn.get("url")) == wanted_url:
            return conn
        same_cmd = wanted_cmd and _chuoi(conn.get("command")) == wanted_cmd
        if same_cmd and list(conn.get("args") or []) == list(args):
            return conn
    return None


def _haystack(card) -> str:
    keys = ("id", "name", "group", "category", "description")
    return " ".join(card.get(key, "") for key in keys).lower()


def _tu_kho(tu_khoa: str) -> list:
    """Catalog connectors matching the keyword (in name, id, description or group)."""
    query = _chuoi(tu_khoa).lower()
    if not query:
        return []
    words = [w for w in re.split(r"[^\w]+", query, flags=re.UNICODE) if len(w) >= 2]
    matches = []
    for card in mcp_catalog.public_catalog():
        hay = _haystack(card)
        if query in hay or (words and all(w in hay for w in words)):
            matches.append(card)
    return matches


def _mo_ta_card(c: dict) -> str:
    where = f"card '{c.get('group') or c.get('name')}' trong Kho kết nối"
    if c.get("category"):
        where += f", nhóm {c.get('category')}"
    lines = [f"- {c.get('name')} ({where})"]
    if c.get("auth_type") == "oauth":
        lines.append(
            "  Cần ĐĂNG NHẬP (OAuth) nên phải bấm ở trang Kết nối, Naota không đăng nhập hộ được."
        )
    else:
        fields = ", ".join(f.get("label") or f.get("key") for f in (c.get("fields") or []))
        lines.append("  Cần điền: " + (fields or "không rõ, xem tại trang Kết nối") + ".")
    return "\n".join(lines)


def _xem_o_dau(cid: str) -> str:
    return (
        f"Xem và chỉnh ở trang Kết nối, khu 'Đã kết nối' (mã {cid}): đổi tên, nâng mức quyền, "
        "bật/tắt, xoá."
    )


def _tim(args, ctx) -> str:
    given = args or {}
    query = _chuoi(given.get("name")) or _chuoi(given.get("url"))
    cards = _tu_kho(query)
    wired = mcp_store.list_connections()
    lines = []
    if cards:
        lines.append(f"Kho kết nối có sẵn {len(cards)} dịch vụ khớp '{query}':")
        lines.extend(_mo_ta_card(c) for c in cards[:_FIND_MAX])
        extra = len(cards) - _FIND_MAX
        if extra > 0:
            lines.append(f"…(+{extra} dịch vụ nữa, xem đủ ở trang Kết nối)")
        lines.append(
            "Dịch vụ trong kho thì đấu bằng card của nó chứ ĐỪNG thêm kiểu tự khai URL - "
            "card mới có sẵn mẫu đăng nhập và phân loại tool đọc/ghi."
        )
    else:
        lines.append(
            f"Kho kết nối không có dịch vụ nào khớp '{query}'. Nếu người dùng đưa được địa chỉ "
            "MCP (URL) hoặc lệnh chạy thì gọi lại tool này với op=add để tự khai."
        )
    if wired:
        names = ", ".join(
            f"{c.get('label')}{'' if c.get('enabled') else ' (đang tắt)'}"
            for c in wired[:_FIND_MAX]
        )
        lines.extend(["", "Đang đấu sẵn: " + names])
    return "\n".join(lines)


def _turn_chat() -> str:
    """`web:<session id>` of the dashboard chat running this tool, from what the host set (never
    from the model)."""
    try:
        import turn_context

        turn = turn_context.current() or {}
    except Exception:
        return ""
    sid = str(turn.get("session_id") or "").strip()
    if turn.get("kenh") == "dashboard" and sid:
        return "web:" + sid
    return ""


async def _sign_in_link(cid, name, url, perm, error, ctx, has_key=False) -> str:
    """For a 401 from a server that speaks MCP OAuth: start the sign-in and return its link. For a
    401 without OAuth: say it wants an API key. '' when neither applies, so the caller keeps its
    generic message.

    The decision comes from the same probe as the "Add MCP" form (mcp_probe), so chat and form
    agree. The connection stays OFF; the callback switches it on and tells this chat once the
    token arrives. Without a public address the provider cannot send the browser back here, so
    the reply falls back to the Sign in button on the card."""
    try:
        import oauth_mcp

        if has_key or not oauth_mcp.looks_unauthorized(error):
            return ""
        import mcp_probe

        verdict = await mcp_probe.probe_mcp(url)
        if verdict.get("kind") == "key":
            return (
                f"Đã thêm '{name}' vào trang Kết nối, ĐỂ TẮT: máy chủ đòi API key và không có "
                "đăng nhập OAuth. Hỏi người dùng key (lấy ở trang quản trị của nhà cung cấp), rồi "
                "gọi lại op=add với headers 'Authorization: Bearer <key>' (bỏ bản đang tắt này ở "
                "trang Kết nối, hoặc sửa nó và dán key). " + _xem_o_dau(cid)
            )
        if verdict.get("kind") != "oauth":
            return ""
        import routes.domain as domain

        base = domain.public_base_url()
    except Exception:
        return ""
    if not base:
        return (
            f"Đã thêm '{name}' vào trang Kết nối, ĐỂ TẮT: máy chủ đòi đăng nhập (401). Naota chưa "
            "biết địa chỉ public của mình nên không tạo được link ở đây. Nói người dùng mở trang "
            "Kết nối, bấm nút Đăng nhập trên thẻ của nó. " + _xem_o_dau(cid)
        )
    after = {
        "enable": True,
        "chat": _turn_chat(),
        "brain": str(getattr(ctx, "vault_root", "") or ""),
    }
    started = await oauth_mcp.begin_custom_sign_in(
        cid, base.rstrip("/") + "/connect/oauth/callback", after=after
    )
    if not started.get("ok") or not started.get("url"):
        return ""
    if started.get("paste"):
        # #2289: this server only sends the browser back to 127.0.0.1, which does not load from
        # anywhere but this machine. The card opens a box for the address of that page; a link
        # in chat would end on that page with nowhere to paste it.
        return (
            f"Added '{name}' to the Connections page, OFF until signed in: this server uses OAuth "
            "but only returns to the machine's own address (127.0.0.1), so a link here would end "
            "on a page that does not load. Tell the user to open the Connections page and press "
            "Sign in on its card; after signing in, they paste the address of the page that did "
            "not load into the box Naota opens. " + _xem_o_dau(cid)
        )
    return (
        f"Đã thêm '{name}' vào trang Kết nối, đang TẮT chờ đăng nhập: máy chủ này dùng OAuth. Đưa "
        "NGUYÊN link này cho người dùng bấm để đăng nhập (dùng một lần, hết hạn sau 10 phút):\n"
        f"{started['url']}\n"
        f"Đăng nhập xong kết nối TỰ BẬT ở mức quyền {perm} và Naota tự báo lại vào chat này, "
        "không cần làm gì thêm. Link hết hạn thì bấm nút Đăng nhập trên thẻ ở trang Kết nối. "
        + _xem_o_dau(cid)
    )


def _no_target(ten) -> str:
    """Reply when neither url nor command was given: point at a catalog card, or ask."""
    cards = _tu_kho(ten)
    if cards:
        listed = "\n".join(_mo_ta_card(c) for c in cards[:_FIND_MAX])
        return (
            "Chưa đấu gì cả. Dịch vụ này ĐÃ CÓ SẴN trong Kho kết nối, đấu bằng card của nó "
            "chứ không tự khai:\n" + listed + "\nNói người dùng mở trang Kết nối, tìm card đó rồi "
            "bấm Kết nối. Naota không tự đăng nhập hộ được."
        )
    return (
        "ERROR: thiếu url (MCP chạy qua mạng) hoặc command (MCP chạy bằng lệnh trên máy). "
        "Hỏi người dùng địa chỉ MCP, hoặc gọi op=find để tra xem Kho kết nối có sẵn dịch vụ "
        "này chưa."
    )


def _already(conn) -> str:
    state = "đang bật" if conn.get("enabled") else "ĐANG TẮT, bật lại ở trang Kết nối"
    return (
        f"Đã có sẵn rồi, KHÔNG thêm trùng: '{conn.get('label')}' ({state}), "
        f"mức quyền {conn.get('perm')}. " + _xem_o_dau(conn.get("id"))
    )


def _pick_transport(raw, command) -> str:
    transport = _chuoi(raw).lower()
    if transport in _TRANSPORTS:
        return transport
    return "stdio" if command else "http"


async def _after_failed_dial(cid, ten, url, perm, val, args, ctx, mcp_hub) -> str:
    mcp_store.update_connection(cid, {"enabled": False})
    mcp_hub.invalidate_cache()
    has_key = bool(args.get("headers"))
    sign_in = await _sign_in_link(cid, ten, url, perm, val.get("error"), ctx, has_key=has_key)
    if sign_in:
        try:
            # Turn the card red with the reason now, so its Sign in button shows without
            # waiting for the next sweep.
            import connect_health

            await connect_health.check_by_id(cid)
        except Exception:
            pass
        return sign_in
    # Unlike `/connect/add`, do NOT delete it. Someone who asked in chat needs to SEE it sitting
    # there and know why it is not running, not an error line and an empty Connections page.
    return (
        "Đã thêm '" + ten + "' vào trang Kết nối nhưng ĐỂ TẮT vì thử kết nối không được: "
        f"{val.get('error') or 'không rõ lý do'}\n"
        "Nói đúng lỗi này cho người dùng, gợi ý kiểm tra lại URL hoặc key rồi sửa và bật lại. "
        + _xem_o_dau(cid)
    )


async def _them(args, ctx) -> str:
    args = args or {}
    ten = _chuoi(args.get("name"))
    url = _chuoi(args.get("url"))
    command = _chuoi(args.get("command"))
    tham_so = _tham_so(args.get("args"))

    # Models most often type the whole thing ("npx -y abc"); split it instead of making the
    # owner retype it the way the machine wants.
    if command and not tham_so and " " in command:
        command, *tham_so = _tham_so(command)

    if not _TEN_HOP_LE.match(ten):
        return (
            "ERROR: thiếu name - đặt tên hiển thị cho nguồn này (vd 'Context7', 'POS shop 2'). "
            "Tên này là thứ người dùng thấy ở trang Kết nối."
        )
    if not url and not command:
        return _no_target(ten)

    existing = _trung(url, command, tham_so)
    if existing:
        return _already(existing)

    transport = _pick_transport(args.get("transport"), command)
    if transport == "stdio" and not command:
        return "ERROR: transport=stdio thì phải có command (lệnh chạy MCP server)."
    if transport in ("http", "sse") and not url:
        return f"ERROR: transport={transport} thì phải có url."

    perm = _chuoi(args.get("perm")).lower()
    if perm not in mcp_catalog.PERM_RANK:
        perm = "readonly"

    spec = {
        "label": ten,
        "transport": transport,
        "url": url,
        "command": command,
        "args": tham_so,
        "headers": _cap_key_value(args.get("headers"), ":"),
        "env": _cap_key_value(args.get("env"), "="),
        "perm": perm,
    }
    cid, problem = mcp_store.add_connection("custom", spec)
    if problem:
        return f"ERROR: không thêm được - {problem}"

    import mcp_hub  # late import: mcp_hub loads plugins_host, a top-level import would be circular

    if transport == "stdio":
        # stdio runs a command on the server: keep it OFF and do NOT test dial it (that would run it).
        mcp_store.update_connection(cid, {"enabled": False})
        mcp_hub.invalidate_cache()
        shown = " ".join([command] + tham_so)
        return (
            f"Đã thêm '{ten}' vào trang Kết nối nhưng ĐỂ TẮT, vì nguồn này chạy bằng lệnh trên "
            f"máy chủ Naota: `{shown}`. Người dùng tự đọc lệnh, thấy ổn thì bật ở trang Kết nối "
            f"(Naota không tự bật loại này). Mức quyền đang đặt: {perm}. " + _xem_o_dau(cid)
        )

    val = await mcp_hub.validate_connection(cid)
    if not val.get("ok"):
        return await _after_failed_dial(cid, ten, url, perm, val, args, ctx, mcp_hub)

    if val.get("label") and not ten:
        mcp_store.update_connection(cid, {"label": val["label"]})
    mcp_hub.invalidate_cache()
    try:
        mcp_hub.codex_profile("full")  # so the ChatGPT/Codex engine sees the new source next turn
    except Exception:
        pass
    return (
        f"Đã đấu xong '{ten}' và nó đang chạy: thấy {val.get('tools', 0)} tool, mức quyền "
        f"{perm} (mặc định an toàn, muốn cho ghi thì người dùng tự nâng ở trang Kết nối). "
        "Mọi bộ não đều dùng được nguồn này qua hub. " + _xem_o_dau(cid)
    )


async def _chay(args, ctx) -> str:
    op = _chuoi((args or {}).get("op")).lower()
    if op == "add":
        return await _them(args, ctx)
    if op == "find":
        return _tim(args, ctx)
    return (
        "ERROR: op phải là 'add' (đấu nguồn mới) hoặc 'find' (tra Kho kết nối xem đã có sẵn chưa)."
    )


_ABOUT = (
    "Đấu thêm một MCP server vào kho Kết nối của Naota, để nó HIỆN trên trang Kết nối và MỌI bộ "
    "não dùng chung được. Gọi tool này mỗi khi người dùng bảo thêm, đấu hay nối một MCP hoặc một "
    "nguồn dữ liệu; TUYỆT ĐỐI không dùng `claude mcp add` hay `codex mcp add` (những lệnh đó ghi "
    "vào config riêng của một CLI, người dùng không thấy trên trang Kết nối). "
    "op=find: tra xem Kho kết nối đã có sẵn dịch vụ đó chưa (gọi trước khi tự khai URL). "
    "op=add: cần name, kèm url (MCP qua mạng) hoặc command (MCP chạy bằng lệnh). headers dùng "
    "cho key dạng 'Authorization: Bearer xxx'. Mức quyền mặc định là chỉ đọc; chỉ truyền perm "
    "cao hơn khi người dùng nói rõ. Nguồn chạy bằng lệnh luôn được thêm ở trạng thái TẮT để "
    "người dùng tự duyệt. Báo lại cho người dùng là nó nằm ở trang Kết nối."
)


def register(ctx):
    ctx.register_tool(
        "naota_add_mcp",
        _ABOUT,
        _chay,
        schema={
            "type": "object",
            "properties": {
                "op": {"type": "string", "enum": ["add", "find"]},
                "name": {
                    "type": "string",
                    "description": "Tên hiển thị ở trang Kết nối (op=add), hoặc từ khoá của dịch "
                    "vụ (op=find)",
                },
                "url": {
                    "type": "string",
                    "description": "Địa chỉ MCP, ví dụ https://mcp.abc.com/mcp",
                },
                "command": {"type": "string", "description": "Lệnh chạy MCP trên máy, ví dụ npx"},
                "args": {
                    "type": "string",
                    "description": "Tham số cho lệnh, ví dụ '-y @abc/mcp-server'",
                },
                "transport": {"type": "string", "enum": list(_TRANSPORTS)},
                "headers": {
                    "type": "string",
                    "description": "Header xác thực, mỗi dòng một cặp 'Khoá: giá trị'",
                },
                "env": {
                    "type": "string",
                    "description": "Biến môi trường cho lệnh, mỗi dòng một cặp 'KHOA=giá trị'",
                },
                "perm": {
                    "type": "string",
                    "enum": ["readonly", "safe", "full"],
                    "description": "Mặc định readonly. Chỉ nâng khi người dùng yêu cầu rõ.",
                },
            },
            "required": ["op"],
        },
        min_mode="safe",
        op_modes={"add": "full", "find": "safe"},
        emoji="🔌",
    )
