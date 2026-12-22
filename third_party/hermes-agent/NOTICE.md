# Hermes Agent

Some NAOTA code is adapted from Hermes Agent by Nous Research (https://github.com/NousResearch/hermes-agent),
used under the MIT License. The full license text is in `LICENSE` next to this file.

Files in NAOTA with code adapted from Hermes Agent (and the Hermes source each one follows):

- `server/tool_args_repair.py`: `agent/message_sanitization.py` (repair of malformed tool-call argument JSON)
- `server/secret_redact.py` (`redact_secret_fields`): `agent/redact.py` (credentials masked by field name: KEY=value, JSON/repr fields, numeric credentials)
- `server/safe_redirect.py`: `hermes_cli/urllib_security.py` (a key-bearing urllib request drops its credentials on a cross-origin redirect)
- `server/secret_redact.py` (`_ASSIGN_RE`, `_QUERY_SECRET_RE`): `hermes_cli/debug_redaction.py`, `agent/redact.py` (any-case secret-named key=value with a quoted value running to its own closing quote; credential query parameters)
- `server/ip_safety.py`: `utils/url_safety.py` (`_embedded_ipv4`, `_rfc6052_ipv4`, `_floor_ipv4_readings`: IPv6 addresses that carry an IPv4 are judged by that IPv4)
- `server/secret_redact.py` (`_redact_url_userinfo`): `agent/redact.py`, `agent/redact_db_url.py` (`_URL_USERINFO_PAIR_RE`, `_URL_BARE_TOKEN_RE`, `_is_userinfo_placeholder`: passwords and bare tokens in URL userinfo; `rediss`/`amqps` in DSNs)
- `server/vision_input.py` (`is_size_error`, `parse_payload_limit_bytes`, `shrink_target`, `shrink_images`): `agent/conversation_compression_image_shrink.py` (`parse_payload_limit_bytes`, `_water_fill_per_image_budget`, `compute_payload_image_target_bytes`: an image request rejected for its size is retried once with smaller images instead of dropping them)
- `server/vision_input.py` (`_TOKEN_CAP`, `_BYTE_QUANTITY`, `_BODY_TOO_LARGE`, `_THROTTLE` in `is_size_error`): `agent/error_classifier.py` (`_TOKEN_COUNT`, `_BYTE_QUANTITY`, the 413 handler: a 413 over a token or rate limit is not a byte cap, so no image shrink)
- `server/vision_input.py` (`_RESPONSE_SUBJECT` in `is_size_error`): `agent/error_classifier.py` (`_RESPONSE_SIZE`: a size error about the RESPONSE never shrinks the request photos)
- `.claude/skills/naota-builder/SKILL.md` and `server/learn.py` (the standard for writing a skill): `agent/learn_prompt.py`
- `server/engine.py` (`_jittered_backoff`): `agent/retry_utils.py`
- `server/engine.py` (the `<think>` stream filter): `agent/think_scrubber.py`
- `server/engine.py` (`_cache_tagged`, `_apply_anthropic_cache`): `agent/prompt_caching.py`
- `server/sessions.py` (SQLite write transaction with retry, FTS5 probe): the SQLite session store
- `server/telegram_bot.py` (Markdown to MarkdownV2): `plugins/platforms/telegram/telegram_markdown.py`
- `server/image_gen.py` (request and result handling for the ChatGPT plan): an earlier `image_gen/openai-codex` plugin
- `server/task_store.py` (job states, block reasons, table and index names): the Hermes Kanban store
