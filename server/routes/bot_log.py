"""GET /chatbots/{id}/log: the turn log, the open questions and the totals."""
import asyncio

from bot_ledger import parse_limit
from bot_words import say


def log_answer(ledger, bot_exists, bot_id, limit, pick):
    """(HTTP status, body) without any web framework."""
    if not bot_exists(bot_id):
        return 404, {"ok": False, "error": say("no_bot", pick)}
    return 200, {"ok": True, **ledger.report(bot_id, parse_limit(limit))}


def attach(router, ledger, bot_exists, pick, json_response):
    """router: anything with .get(path); json_response(body, status) builds the reply."""

    @router.get("/chatbots/{bot_id}/log")
    async def bot_log(bot_id: str, limit: str = "50"):
        status, body = await asyncio.to_thread(log_answer, ledger, bot_exists, bot_id, limit, pick)
        return json_response(body, status)

    return bot_log
