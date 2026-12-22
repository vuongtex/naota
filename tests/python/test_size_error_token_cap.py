"""
A "too large" error that is about tokens or a rate limit is not a photo that is too heavy.

Since 1.151.0 a turn with a photo that the provider rejects for its SIZE is retried once with smaller photos. A 413 names
a size but not which one: Groq answers a request over its tokens-per-minute budget with "413 Request too large ... (TPM)",
and a context overflow can say "exceeds the available context size". A smaller photo fixes neither, so the retry only
spent one more request and hit the same per-minute wall before the customer bot fell back.

Pinned here:
  1. Token-cap, context and throttle wordings are not size errors.
  2. A byte quantity or a body-too-large phrase keeps it a size error even with token or throttle words alongside.
  3. The wordings 1.151.0 already took as size errors still are, and the non-size ones still are not.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import sys
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-sizecap-'))
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import vision_input  # noqa: E402

fails = []


def check(name, cond, them=''):
    print(
        ('ok   ' if cond else 'FAIL ')
        + name
        + (('  [' + str(them) + ']') if them and not cond else '')
    )
    if not cond:
        fails.append(name)


# 1. Tokens, context or pace: a smaller photo does not help
for err in (
    'Groq 413: Request too large for model `llama-9` on tokens per minute (TPM): Limit 12000, Requested 17350',
    'Relay 413: this request is too big, count your tokens',
    'Relay 413: the payload exceeds its allowance of 16384 tokens',
    'Relay 400: your input exceeds what the context window holds',
    'Relay 413: request too heavy for your rate plan, come back in 45 s',
    'Relay 413: message too large, 70 requests per hour are included',
    'Bedrock 400: Input is too long for requested model.',
    'HTTP 413: Too many requests',
    'context_length_exceeded',
):
    check(f'token or rate cap is not a size error: {err[:60]}', not vision_input.is_size_error(err))

# 2. A byte limit, or the body itself too large: a size error whatever else is said
for err in (
    'Relay 413: bodies may weigh 12 MB at most, roughly 600,000 tokens',
    'Edge 413: Request Entity Too Large (rate limit: 40 calls an hour)',
    'photo too big; tokens left today: 88000',
    'NIM 400: keep the payload under 9437184 bytes, tokens are counted apart',
    'upload of 14 MB exceeds 12 MB, context unaffected',
    'Anthropic 413: Request exceeds the maximum size',
):
    check(f'byte cap stays a size error: {err[:60]}', vision_input.is_size_error(err))

# 3. Plain cases on both sides
for err in (
    'Anthropic 413: request_too_large',
    'OpenAI 400: image_too_large',
    'image dimensions exceed max allowed size for many-image requests: 2000 pixels',
    'Relay 413',
    'PayloadTooLargeError: request entity too large',
):
    check(f'size error: {err[:60]}', vision_input.is_size_error(err))
for err in (
    'Relay 400: this model reads text only, remove the picture',
    'OpenAI 400: Invalid content type. image_url is only supported by certain models.',
    'Request rejected: maximum of 20 images exceeded',
    'Anthropic 529: Overloaded',
    'Relay 400: 131072 tokens is all this model can take',
    '',
    None,
):
    check(f'not a size error: {str(err)[:60]}', not vision_input.is_size_error(err))

if fails:
    print(f'\n{len(fails)} FAILED')
    sys.exit(1)
print('\nAll passed')
