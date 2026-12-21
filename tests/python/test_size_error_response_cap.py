"""
An error saying the REPLY was too large is not a photo that is too heavy.

Since 1.151.0 a photo turn rejected for its SIZE is retried once with smaller photos. A gateway or
proxy that caps the reply answers "response payload too large" or "response body exceeds 50331648
bytes": the request was fine, so smaller photos cannot help, and the retry only spent one more call
on the same error.

Pinned here:
  1. Response-side size wordings are not size errors.
  2. An explicit request-side cap in the same error still is.
  3. "tool response", "function response" and "request/response" stay request-side.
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


for err in (
    'Response payload too large',
    'OpenRouter 502: Response payload too large',
    'OpenAI 400: Response: body size exceeds 50331648 bytes',
    'Gemini 500: response content-length exceeds 50331648 bytes',
    'Response  decoded body exceeds 50331648 bytes',
    'proxy error: response size exceeds 10 MB',
    'Upstream 413: Response body too large',
):
    check(f'reply cap is not a size error: {err[:60]}', not vision_input.is_size_error(err))

for err in (
    'Response payload too large; request body too large',
    'response body exceeds 50 MB and the request entity too large',
    'tool response body too large: 30 MB',
    'function response payload too large',
    'request/response size exceeds 20 MB',
):
    check(f'request cap still a size error: {err[:60]}', vision_input.is_size_error(err))

for err in (
    '413 Request Entity Too Large',
    'Anthropic 413: request_too_large',
    'OpenAI 400: image_too_large',
    'Gemini 400: Request payload size exceeds the limit: 20971520 bytes.',
    'Anthropic 400: image exceeds 5 MB maximum: 6291456 bytes > 5242880 bytes',
):
    check(f'still a size error: {err[:60]}', vision_input.is_size_error(err))
for err in (
    'Groq 413: Request too large for model in organization on tokens per minute (TPM)',
    "OpenAI 400: This model's maximum context length is 128000 tokens",
    'Anthropic 529: Overloaded',
    '',
    None,
):
    check(f'still not a size error: {str(err)[:60]}', not vision_input.is_size_error(err))

if fails:
    print(f'\n{len(fails)} FAILED')
    sys.exit(1)
print('\nAll passed')
