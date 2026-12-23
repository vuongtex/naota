"""Which engine lane a dashboard turn takes: `_turn_run_engine` itself, with every lane replaced."""

import asyncio
import types


def lane_of(provider, kind='cli'):
    """Name of the lane `provider` runs on, for example '_turn_lane_grok'."""
    import main  # noqa: F401 - gives web_chat its host
    from routes import web_chat

    taken = []

    def stand_in(name):
        async def lane(_turn):
            taken.append(name)

        return lane

    async def nothing(*_args, **_named):
        return None

    lanes = [name for name in vars(web_chat) if name.startswith('_turn_lane_')]
    kept = {name: getattr(web_chat, name) for name in lanes}
    kept['_turn_subscription_fast_plan'] = web_chat._turn_subscription_fast_plan
    real_action = web_chat.host._schedule_cancel_action
    socket = types.SimpleNamespace(send_text=nothing)
    turn = web_chat._ChatTurn(socket, None, 'lane-test', '', 'xin chào', 'chat', None)
    turn.row, turn.prov, turn.kind, turn.api_key = {'id': 'lane-test'}, provider, kind, ''
    try:
        for name in lanes:
            setattr(web_chat, name, stand_in(name))
        web_chat._turn_subscription_fast_plan = nothing
        web_chat.host._schedule_cancel_action = nothing
        asyncio.run(web_chat._turn_run_engine(turn))
    finally:
        for name, value in kept.items():
            setattr(web_chat, name, value)
        web_chat.host._schedule_cancel_action = real_action
    return ', '.join(taken)
