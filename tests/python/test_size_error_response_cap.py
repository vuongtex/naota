"""
An error saying the REPLY was too large is not a photo that is too heavy.

Since 1.151.0 a photo turn rejected for its SIZE is retried once with smaller photos. A gateway or
proxy that caps the reply complains about the size of the "reply" or "response": the request was
fine, so smaller photos cannot help, and the retry only spent one more call
on the same error.

Pinned here:
  1. Response-side size wordings are not size errors.
  2. An explicit request-side cap in the same error still is.
  3. What a tool or function returned, and a limit shared by both directions, stay request-side.
  4. The request-side wordings 1.151.0 and 1.156.0 took as size errors still are.
"""

from _paths import ROOT, SERVER  # noqa: F401
import os
import sys
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-respcap-'))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:  # noqa: BLE001, S110
    pass

import vision_input

fails = []


def check(label, ok):
    print(('PASS ' if ok else 'FAIL ') + label)
    if not ok:
        fails.append(label)


REPLY_TOO_LARGE = (
    'Relay 502: the response is too large to pass on',
    'gateway gave up: reply exceeds 40 MB',
    'Upstream 413: reply too heavy',
    'Relay 400: reply: body weighs 61 MB, exceeds the 40 MB cap',
    'Relay 502: content-length of the upstream response exceeds 40 MB',
    'Reply   body, once unzipped, exceeds 40 MB',
    'RESPONSE BODY LARGER THAN 40 MB',
    'exceeded the maximum reply size of 40 MB',
    'model output exceeds 6 MB, rate limits are fine',
)
REQUEST_BLAMED_TOO = (
    'The reply is too big. The body you sent is too big as well',
    'reply exceeds 40 MB while your upload is too heavy',
    'Bad response from the store, photo too large',
    'the body of a tool response is too big (18 MB)',
    'function output is too heavy',
    'the tool replies exceed 9 MB',
    'limit for request or response: 15 MB exceeded',
    'Got response 413: payload too large',
)
REQUEST_TOO_LARGE = (
    '<h1>413 Request Entity Too Large</h1><hr>nginx',
    'client intended to send too large body: 7340032 bytes',
    'Anthropic 413: request_too_large',
    'Anthropic 400: image exceeds 5 MB maximum: 8123456 bytes > 5242880 bytes',
    'Gemini 400: Request payload size exceeds the limit: 20971520 bytes.',
    'S3 400: EntityTooLarge',
)
OTHER_REFUSALS = (
    'API 500: could not write the response',
    'the response took too long',
    'response_format is not supported by this model',
    'Anthropic 529: Overloaded',
    'Groq 413: Request too large, this month 90000 tokens are used up',
    '',
    None,
)
for err in REPLY_TOO_LARGE:
    check(f'reply cap is not a size error: {err[:60]}', not vision_input.is_size_error(err))
for err in REQUEST_BLAMED_TOO:
    check(f'request blamed as well: {err[:60]}', vision_input.is_size_error(err))
for err in REQUEST_TOO_LARGE:
    check(f'request too large: {err[:60]}', vision_input.is_size_error(err))
for err in OTHER_REFUSALS:
    check(f'not a size error: {str(err)[:60]}', not vision_input.is_size_error(err))

if fails:
    print(f'\n{len(fails)} FAILED')
    sys.exit(1)
print('\nAll passed')
