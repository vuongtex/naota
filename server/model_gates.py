"""What Naota Gate (chat_bridge.py) may read and set on a chat, on behalf of an outside AI.

ChatGPT or Claude, connected by the owner, can note a turn that happened in their own window, see
which models the chat's model bar offers, read or pin the model and the effort of one chat, ring
the bell when a job they handed over is done, and learn the public address for the Naota Sync
install command. main.py hands each function to `chat_bridge.gan`; the parts of main they use
come through `GateDeps`, looked up at call time."""

import asyncio
from typing import Callable, NamedTuple

import config as cfgmod
import engine
import model_routing
import naota_core


class GateDeps(NamedTuple):
    """Lambdas from main.py, so a test that patches a name on main is the one called."""

    get_store: Callable
    persist_turn: Callable
    providers_view: Callable
    effective_main: Callable
    route_name: Callable
    route_view: Callable
    core_pin: Callable
    post_to_inbox: Callable
    brain_key: Callable
    pin_chat_model: Callable
    web_chat_prefix: Callable[[], str]


_wired: list = []


def configure(deps: GateDeps) -> None:
    _wired.append(deps)


def _main() -> GateDeps:
    return _wired[-1]


async def save_turn(sid, brain, owner_text, answer):
    """A Gate note: the outside AI passes on what the owner told it plus the answer it gave there.
    The owner's words go in first; the answer then takes the usual save path of a chat turn
    (`_persist_turn`: history, conversation log, learning). No engine runs."""
    host = _main()
    store = host.get_store()
    store.append_message(sid, "user", owner_text)
    return await host.persist_turn(store, sid, brain, owner_text, answer)


def _model_names(card: dict) -> list:
    # a card lists its models as plain names or as {"id"/"name": ...}; blanks are left out
    names = []
    for entry in card.get('models') or []:
        if not isinstance(entry, str):
            spec = entry or {}
            entry = str(spec.get('id') or spec.get('name') or '')
        if entry:
            names.append(entry)
    return names


def models() -> dict:
    """The choice an outside AI has, as the chat's model bar shows it (connected cards only, each
    with its catalogue), plus the main model an unpinned chat runs on."""
    host = _main()
    settings = cfgmod.read_settings()
    offered = [{'provider': card['id'], 'name': card.get('label') or card['id'],
                'models': _model_names(card)}
               for card in host.providers_view(settings) if card.get('configured')]
    picked = host.effective_main(settings)
    provider = picked.get('provider') or ''
    main_model = {'provider': provider, 'model': picked.get('model') or '',
                  'name': host.route_name(provider)}
    return {'providers': offered, 'main': main_model}


def chat_model(sid: str) -> dict:
    """The model and effort the next turn of one chat will use. Effort is settled as a real turn
    settles it: the chat's own pin, then the assistant's level in its chat or Naota Core's level in
    a Core chat, then the card's setting."""
    host = _main()
    chat = host.get_store().get_session(sid) or {}
    model_cfg = cfgmod.read_settings().get('model', {})
    view = host.route_view(model_cfg, chat)
    if naota_core.is_core_channel(chat.get('channel')):
        pinned = bool(host.core_pin(model_cfg))
    else:
        pinned = bool(str(chat.get('pinned_provider') or '').strip())
    runs_on = None
    if view.get('fallback'):
        runs_on = {'provider': view['provider'], 'model': view['model'], 'name': view['name']}
    return {
        'provider': view['selected_provider'], 'model': view['selected_model'],
        'name': view['selected_name'], 'pinned': pinned,
        'effort': view.get('reasoning') or model_routing.DEFAULT_LEVEL,
        'effort_pinned': bool(str(chat.get('pinned_reasoning') or '').strip()),
        'runs_on': runs_on, 'note': view.get('content') or '',
    }


async def pin_effort(sid: str, level: str) -> dict:
    """The chat's Effort chip, from outside. An empty level gives the chat back to its settings.
    Only this chat changes, never an assistant's own level or the card settings."""
    wanted = (level or '').strip()
    if wanted and wanted not in engine.REASONING_LEVELS:
        return {'ok': False, 'error': 'invalid effort'}
    saved = await asyncio.to_thread(_main().get_store().set_pinned_reasoning, sid, wanted)
    if not saved:
        return {'ok': False, 'error': 'conversation not found'}
    return {'ok': True, 'pinned_reasoning': wanted or None}


async def notify(sid: str, brain: str, body: str, label: str, dedup: str) -> bool:
    """A finished job's answer goes to the bell, which also rings the phone, as a long turn does."""
    host = _main()
    posted = await host.post_to_inbox(
        f'{host.web_chat_prefix()}{sid}', body, kind='answer', label=label, source='job',
        brain=host.brain_key(brain or 'brain'), dedup=dedup, push_if_away=True)
    return bool(posted) and not posted.get('dropped')


async def pin_model(sid: str, provider: str, model: str):
    """Pin a chat's model the way its model bar does. An outside AI never lifts a plan pause, so
    lift_lock stays off."""
    _pin_chat_model = _main().pin_chat_model
    return await _pin_chat_model(sid, provider, model, lift_lock=False)


def base_url() -> str:
    """The public https address used in the Naota Sync install command, '' when unknown (the tool
    then asks the outside AI, which knows where it connected). routes/domain.py decides: the
    domain from Settings, then DOMAIN_NAME, then the address the login page found."""
    from routes import domain as domain_routes

    return domain_routes.public_base_url() or ''
