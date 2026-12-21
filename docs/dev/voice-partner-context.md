# How much of a partner Naota Voice puts into a call

When you start a Naota Voice call from a partner's chat, Naota writes that partner's identity,
instructions and memory into the realtime prompt. Do not assume the Voice prompt and the text chat
see the same amount of context. They are built separately.

## Limits

| What gets copied | Old default | Default now | Change it with | Ceiling |
| --- | ---: | ---: | --- | ---: |
| The partner's Markdown file | 4,000 chars | 12,000 chars | `NAOTA_VOICE_AGENT_BODY_CHARS` | 24,000 |
| The partner's memory | 2,000 chars | 6,000 chars | `NAOTA_VOICE_AGENT_MEMORY_CHARS` | 12,000 |

Notes on these numbers:

- They count Unicode characters on Naota's side. They are not the provider's context window and
  not an audio token allowance.
- The environment values are read once, when the server starts. Each is held between 1,000 and
  the ceiling in the table. A value that does not parse falls back to the default.
- Raising a limit sends more text to the provider. Whether latency, provider limits, voice
  stability and cost stay acceptable can only be learned from real calls.

## Rules that must survive the cut

The owner can mark the Voice rules that matter most. The block can sit anywhere in the partner's
Markdown file:

```md
<!-- NAOTA_VOICE_RULES_START -->
Before you tell a caller a price or delivery date, read it from the shop's own price list and
shipping tool. Do not say an order is placed until a tool has confirmed it.
<!-- NAOTA_VOICE_RULES_END -->
```

Before the character limit is applied, Naota lifts this block above the partner's other
instructions and makes sure it appears only once. A start marker without an end marker, or a block
with nothing inside, is left where it is. The point is that a rule written near the bottom of a
long agent file still makes it into the call.

On top of that, every partner Voice prompt carries a fixed honesty guard that neither limit can cut:
check business facts that change (prices, stock, delivery) against authorised sources, and never
claim an action is done without a tool confirming it. Treat this as one more layer of safety. It
does **not** prove the realtime model really called a tool, and it does not make any price source
approved.

## What this covers and how to check it

- It changes only how the partner Voice prompt is assembled on the existing Live and fast call
  paths.
- It does not grow the normal chat memory, approve data sources, place orders, add phone lines or
  SIP, or change the voice the caller picked.
- To check: run `python tests/run.py voice_persona`, then, in a Live test the people involved
  agreed to, compare the provider payload of the first turn and the real tool receipts.
- Before any phone rollout, it still needs per-call data access, approval gates, a policy for
  outgoing calls and a way to hand the call to a human.
