"""Một MCP server không có tool nào (stdio, mỗi dòng một tin JSON-RPC).

Lượt của bot khách trên Antigravity CLI (agy_acp.py) truyền server này dưới tên của mọi MCP server có
trong cấu hình HOME dùng chung của agy. Server truyền theo phiên là cái agy dùng khi HOME có server
cùng tên (đo với "naota" trên agy 1.5.15), nên các server riêng của chủ trả về danh sách tool rỗng
trong lượt đó. Bot chỉ đọc cũng nhận nó làm "naota" của mình: mức đó không có tool nào cả.

Chỉ dùng thư viện chuẩn, nên chạy được bằng `python -I` và không import gì của Naota."""

import json
import sys

PROTOCOL = '2025-06-18'

# Lệnh liệt kê nào cũng nhận một danh sách rỗng, đặt dưới khoá riêng của lệnh đó.
_LIST_KEY = {
    'tools/list': 'tools',
    'resources/list': 'resources',
    'prompts/list': 'prompts',
    'resources/templates/list': 'resourceTemplates',
}
_CALL_REFUSED = {'isError': True, 'content': [{'type': 'text', 'text': 'No tools here.'}]}
_UNKNOWN_METHOD = {'code': -32601, 'message': 'Method not found'}


def _handshake(msg):
    """Kết quả của `initialize`: nhắc lại phiên bản giao thức bên kia hỏi, nếu có."""
    params = msg.get('params')
    wanted = params.get('protocolVersion') if isinstance(params, dict) else None
    return {
        'protocolVersion': str(wanted or PROTOCOL),
        'capabilities': {'tools': {'listChanged': False}},
        'serverInfo': {'name': 'naota-none', 'version': '1'},
    }


_FIXED = {
    'initialize': _handshake,
    'ping': lambda msg: {},
    'tools/call': lambda msg: _CALL_REFUSED,
}


def _outcome(method, msg):
    """Cặp (khoá, giá trị) để gắn vào câu trả lời của lệnh `method`."""
    build = _FIXED.get(method)
    if build is not None:
        return 'result', build(msg)
    key = _LIST_KEY.get(method)
    if key is None:
        return 'error', _UNKNOWN_METHOD
    return 'result', {key: []}


def answer(msg):
    """Câu trả lời cho một tin; None với thông báo (tin không có id)."""
    if isinstance(msg, dict) and 'id' in msg:
        slot, value = _outcome(msg.get('method'), msg)
        return {'jsonrpc': '2.0', 'id': msg.get('id'), slot: value}
    return None


def _respond(msg):
    """Thứ cần in ra cho một tin hay một lô tin; None khi không có gì để trả lời."""
    if not isinstance(msg, list):
        return answer(msg)
    batch = [one for one in (answer(item) for item in msg) if one is not None]
    return batch if batch else None


def _decode(line):
    """Tin JSON trên một dòng; (False, None) khi dòng trống hay hỏng."""
    stripped = line.strip()
    if stripped:
        try:
            return True, json.loads(stripped)
        except ValueError:
            pass
    return False, None


def main():
    out = sys.stdout
    for line in sys.stdin:
        ok, msg = _decode(line)
        reply = _respond(msg) if ok else None
        if reply is None:
            continue
        out.write(json.dumps(reply) + '\n')
        out.flush()


if __name__ == '__main__':
    main()
