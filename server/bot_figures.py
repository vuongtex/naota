"""One shared memory of the numbers tools gave during bot turns (see bot_money.ToolFigures).

A file of its own because the tool hub needs it and must not load the rest of the bot."""

import functools

import bot_money
import turn_context

FIGURES = bot_money.ToolFigures()


def owner_of_turn():
    """(bot id, chat id) of the bot turn that is calling a tool now, None outside one."""
    turn = turn_context.current() or {}
    bot_id = str(turn.get('bot_id') or '')
    return (bot_id, str(turn.get('chat_id') or '')) if bot_id else None


def wrap(call):
    """The same tool call, whose numbers are remembered for the price check. The result is unchanged."""

    @functools.wraps(call)
    async def noted(args):
        result = await call(args)
        FIGURES.note(owner_of_turn(), result)
        return result

    return noted
