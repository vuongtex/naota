"""One request to the ChatGPT plan's gateway: its address, headers, error families and event stream.

Knows nothing of accounts to try or files to keep; the image viewer unit uses the same pieces.
"""
import json
import re
import uuid

URL = "https://chatgpt.com/backend-api/codex/responses"
FIRST_MODEL = "gpt-5.5"
CONNECT_S, SILENCE_S = 20, 300
SAID_CHARS = 364  # with our own words around it the refusal stays within 500
_CHUNK = 64 * 1024  # what asyncio itself buffers before it pauses a sender
_NOT_READY = ("in_progress", "generating", "partial", "failed", "incomplete")
_COMPLETED = "response.completed"
_FAILURES = ("response.failed", "response.incomplete", "response.error", "error")
_REFUSED = re.compile(
    r"not (?:\w+ )?(?:supported|available|found|allowed|permitted|enabled|exist|accessible)|unsupported|unavailable"
    r"|does(?: not|n't) (?:exist|support|have access)|(?:do|does)(?: not|n't) have access|no access|unknown model|invalid model"
    r"|model_not_found|requires a newer", re.IGNORECASE)
_CONTENT = re.compile(r"safety|moderation|content|usage polic|public figure|minors?\b|child|copyright|trademark|likeness|violat", re.IGNORECASE)
_SECRET = re.compile(r"(?:Bearer\s+\S+|\b(?:sk|sess|rt|at)[-_][\w-]*\d[\w-]*|\beyJ[\w.-]+)", re.IGNORECASE)


class VendorError(Exception):
    """What the vendor answered. str() is its raw text, for the lock-out check; never show or log it."""

    def __init__(self, text, status=0):
        super().__init__(f"HTTP {status} {text}" if status else text)
        self.text, self.status = text, status

    @property
    def is_quota(self):
        return self.status == 429 or "usage_limit_reached" in self.text or "quota_exceeded" in self.text

    @property
    def gist(self):
        """Only the words about the error: a failed event also echoes the whole request around them."""
        try:
            return " ".join(_words(json.loads(self.text)))
        except ValueError:
            return "" if "<html" in self.text.lower() or self.text.lstrip()[:1] in ("{", "[") else self.text

    @property
    def said(self):
        """The vendor's own sentence, readable: no JSON, no page of HTML, no key."""
        try:
            sentence = next(iter(_words(json.loads(self.text))), "")
        except ValueError:
            sentence = self.gist
        return _SECRET.sub("***", " ".join(sentence.split()))[:SAID_CHARS]


def _words(node):
    """Every text about the error inside a JSON answer, the readable sentence first."""
    if isinstance(node, str):
        return [node] if node else []
    if not isinstance(node, dict):
        return []
    return [word for name in ("message", "detail", "error", "response", "incomplete_details", "reason", "code", "param")
            for word in _words(node.get(name))]


def is_model_refusal(error, image_model=""):
    """Is this "your plan may not use that model", as opposed to any other refusal?"""
    if error.status not in (0, 400, 403, 404) or error.is_quota or _CONTENT.search(error.gist):
        return False
    text = error.gist
    if image_model and image_model in text and "image_generation" not in text:
        return False  # the drawing model itself is refused: another host would not help
    return bool(_REFUSED.search(text) and re.search(r"model|image_generation", text, re.IGNORECASE))


def host_models(known):
    """Models worth trying as host, best first: the one owners' plans already run on, coding models last.

    Another model may use more of the owner's quota, so FIRST_MODEL leads whenever the account lists it.
    """
    names = [n for n in dict.fromkeys(known or []) if isinstance(n, str) and n and n != "chatgpt-web"]
    return sorted(names, key=lambda n: (n != FIRST_MODEL, n.endswith("-codex"))) or [FIRST_MODEL]


def headers(session):
    return {"Authorization": f"Bearer {session['access_token']}", "chatgpt-account-id": session.get("account_id") or "",
            "OpenAI-Beta": "responses=experimental", "originator": "codex_cli_rs", "session_id": str(uuid.uuid4()),
            "Accept": "text/event-stream", "User-Agent": "naota/0.3 (codex)"}


def new_client():
    import httpx
    return httpx.AsyncClient(timeout=httpx.Timeout(CONNECT_S, read=SILENCE_S, write=SILENCE_S))


async def stream_events(client, session, body):
    """Yield the JSON events of one call. body: bytes, sent in slices so nobody else waits."""
    async def slices():
        for at in range(0, len(body), _CHUNK):
            yield body[at:at + _CHUNK]
    sent = {**headers(session), "Content-Type": "application/json", "Content-Length": str(len(body))}
    async with client.stream("POST", URL, headers=sent, content=slices()) as answer:
        if answer.status_code != 200:
            raise VendorError((await answer.aread()).decode("utf-8", "replace"), answer.status_code)
        pending = bytearray()
        async for piece in answer.aiter_bytes():
            start = len(pending)
            pending += piece
            while (cut := pending.find(b"\n", start)) >= 0:
                event = _event(bytes(pending[:cut]))
                del pending[:cut + 1]
                start = 0
                if event:
                    yield event
        event = _event(bytes(pending))
        if event:
            yield event


def _event(line):
    line = line.strip()
    if not line.startswith(b"data:"):
        return None
    if line[5:].strip() == b"[DONE]":  # the end as well, and the line may stay open long after it
        return {"type": _COMPLETED}
    try:
        event = json.loads(line[5:])
    except ValueError:
        return None
    return event if isinstance(event, dict) else None


def failure_in(event):
    if event.get("type") in _FAILURES:
        return VendorError(json.dumps(event, ensure_ascii=False))
    return None


def is_done(event):
    return event.get("type") == _COMPLETED


def finished_image(event):
    """The base64 of the last whole image in an event, however deep it sits; '' when there is none."""
    if "partial_image" in str(event.get("type")):
        return ""
    found, stack = "", [event]
    while stack:
        node = stack.pop()
        if isinstance(node, list):
            stack.extend(reversed(node))
        elif isinstance(node, dict):
            result = node.get("result")
            if (node.get("type") == "image_generation_call" and isinstance(result, str) and result
                    and node.get("status") not in _NOT_READY):
                found = result
            stack.extend(reversed([v for v in node.values() if isinstance(v, (dict, list))]))
    return found
