"""Check a provider's signature over the exact bytes received, and read what the event is."""
import base64
import binascii
import hashlib
import hmac
import re

from webhook_json import MISSING, BodyError, dumps, kind_of, loads, parse_body

TOLERANCE_S = 300  # imposed: what Stripe recommends
PROVIDERS = ("none", "hmac_sha256", "stripe", "github", "shopify", "systeme_io")
ADAPTER_STATUS = {"systeme_io": "unverified"}  # every other reader follows a published spec


class BadSignature(Exception):
    pass


def adapter_status(provider):
    return ADAPTER_STATUS.get(provider, "spec")


def _seconds(text):
    if not re.fullmatch(r"\d{1,12}(\.\d{1,6})?", text or "", re.A):
        raise BadSignature
    return float(text)


def _decode(text, encoding):
    try:
        return bytes.fromhex(text) if encoding == "hex" else base64.b64decode(text, validate=True)
    except (ValueError, binascii.Error):
        raise BadSignature from None


def _without(text, prefix):
    """Senders write `sha256=` in either case; a hex signature may be in either case too, base64 may not."""
    if text[:len(prefix)].lower() != prefix.lower():
        raise BadSignature
    return text[len(prefix):]


def _php_forms(body):
    """Systeme.io signs what PHP's json_encode wrote, which may differ from the bytes sent."""
    yield "raw", body
    try:
        doc = loads(body.decode("utf-8"), raw_numbers=True)
    except (BodyError, UnicodeDecodeError):
        return
    yield "php_default", dumps(doc, ascii_only=True, slash=True).encode()
    yield "php_unescaped", dumps(doc, line_escapes=True).encode()


def _claims(verify, headers, body, now):
    """(signatures offered, [(form name, signed bytes)])."""
    provider = verify["provider"]
    if provider == "stripe":
        pairs = [p.strip().partition("=") for p in headers.get("stripe-signature", "").split(",")]
        at = next((v for k, _, v in pairs if k.lower() == "t"), "")
        if abs(now - _seconds(at)) > TOLERANCE_S:
            raise BadSignature
        return [_decode(v, "hex") for k, _, v in pairs if k.lower() == "v1" and re.fullmatch("[0-9a-fA-F]{64}", v)], \
            [("", at.encode() + b"." + body)]
    if provider == "github":
        return [_decode(_without(headers.get("x-hub-signature-256", ""), "sha256="), "hex")], [("", body)]
    if provider == "shopify":
        return [_decode(headers.get("x-shopify-hmac-sha256", ""), "base64")], [("", body)]
    if provider == "systeme_io":
        return [_decode(headers.get("x-webhook-signature", "").strip(), "hex")], _php_forms(body)
    text, prefix = headers.get(verify["header"].lower(), "").strip(), verify.get("prefix") or ""
    text = _without(text, prefix)
    signed = body
    if verify.get("timestamp_header"):
        at = headers.get(verify["timestamp_header"].lower(), "").strip()
        if abs(now - _seconds(at)) > verify.get("tolerance_s", TOLERANCE_S):
            raise BadSignature
        signed = at.encode() + b"." + body
    return [_decode(text, verify.get("encoding", "hex"))], [("", signed)]


def signature_header(verify):
    return {"stripe": "stripe-signature", "github": "x-hub-signature-256", "shopify": "x-shopify-hmac-sha256",
            "systeme_io": "x-webhook-signature"}.get(verify["provider"]) or str(verify.get("header", "")).lower()


def check(verify, secrets, headers, body, now):
    """`secrets` is [(key_version, secret)]. Returns (key_version, form) or raises BadSignature."""
    offered, forms = _claims(verify, headers, body, now)
    matched = None
    for form, signed in forms:
        for version, secret in secrets:
            want = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).digest()
            for given in offered:
                if hmac.compare_digest(want, given) and matched is None:
                    matched = (version, form)
        if matched:
            return matched
    raise BadSignature


def _text(value, limit=300):
    kind = kind_of(value)
    return value[:limit] if kind == "string" else str(value)[:limit] if kind == "number" else ""


def _contact(doc):
    """The buyer's cells as they were sent, or None. A cell nobody sent stays away: rules ask whether it is there."""
    places = [("data", "contact"), ("contact",), ("data", "customer"), ("customer",), ("data",)]
    for place in places:
        block = doc
        for name in place:
            block = block.get(name) if isinstance(block, dict) else None
        if not isinstance(block, dict) or not ("email" in block or "fields" in block):
            continue
        out, fields = {"email": _text(block.get("email"))}, block.get("fields")
        for cell in fields if isinstance(fields, list) else []:
            known = isinstance(cell, dict) and cell.get("slug") in ("first_name", "surname", "last_name", "phone_number")
            if known and cell.get("value") is not None:
                out[cell["slug"]] = _text(cell["value"])
        for name in ("first_name", "last_name", "phone", "phone_number"):
            if block.get(name) is not None:
                out[name] = _text(block[name])
        return out
    return None


def event_block(provider, headers, body, content_type="application/json", form=""):
    """What a verified event says about itself. Rebuilt from kept data, never stored: it holds contacts."""
    if provider not in PROVIDERS or provider == "none":
        return None
    try:
        doc = parse_body(body, content_type or "application/json")
    except BodyError:
        doc = {}
    doc = doc if isinstance(doc, dict) else {}
    out = {"provider": provider, "type": "", "id": "", "occurred_at": ""}
    if provider == "stripe":
        out.update(type=_text(doc.get("type", MISSING)), id=_text(doc.get("id", MISSING)),
                   occurred_at=_text(doc.get("created", MISSING)))
    elif provider == "github":
        kind, action = headers.get("x-github-event", ""), _text(doc.get("action", MISSING))
        out.update(type=f"{kind}.{action}" if kind and action else kind, id=headers.get("x-github-delivery", ""))
    elif provider == "shopify":
        out.update(type=headers.get("x-shopify-topic", ""), occurred_at=headers.get("x-shopify-triggered-at", ""),
                   id=headers.get("x-shopify-event-id") or headers.get("x-shopify-webhook-id", ""))
    elif provider == "systeme_io":
        kind = headers.get("x-webhook-event") or _text(doc.get("type", MISSING)) or _text(doc.get("event", MISSING))
        contact = _contact(doc)
        out.update(type=kind.strip().lower().replace("_", "."), id=headers.get("x-webhook-message-id", ""),
                   occurred_at=_text(doc.get("created_at", MISSING)) or _text(doc.get("createdAt", MISSING)), signed_form=form,
                   **({} if contact is None else {"contact": contact}))
    return out
