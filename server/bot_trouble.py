"""What stopped a bot, read from the engine's own error, so the owner's bell names the thing to change."""

import re

import signin_loss

_QUOTA = re.compile(
    r"\b(?:429|402)\b|rate.?limit|usage limit|too many requests|insufficient.?(?:quota|balance|credit)|quota"
    r"|resource.?exhausted|hết lượt|hết hạn mức|hết tiền", re.I)
_MODEL = re.compile(
    r"model.?not.?found|(?:unknown|invalid|unsupported) model"
    r"|\bmodel\b[^.\n]{0,80}(?:not found|does not exist|not supported|no access|not available|không còn|không hỗ trợ)", re.I)
SCAN = 2000


def kind(error):
    """"login", "quota", "model", or "" when the error does not say."""
    text = str(error or "")[:SCAN]
    if signin_loss.is_signin_error(text):
        return "login"
    return "quota" if _QUOTA.search(text) else "model" if _MODEL.search(text) else ""
