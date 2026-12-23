"""Joins schedule_overview.py to the app: the loop files, the reminder files, the bots and the
settings of this machine.

schedule_overview.py answers the Tasks page (every brain with its loops and reminders, whether
this machine runs schedules, whether results can reach a phone) and names the brains background
work visits. It knows nothing of Naota; what it needs is handed over here. The objects main.py
owns arrive through `configure`, each as a getter read at call time.

Three things the service cannot know by itself:

- Reminders live in one file per brain, so "every live reminder" is read brain by brain, over
  the brains the service already names for background work.
- Releases up to 1.175.0 kept the list of outside brains with the loop scheduler. That list is
  still read on every pass and handed to the service, and new outside brains are still written
  there as well, so both lists stay true whichever release runs next.
- The service reads on threads of its own, where the language of the asking device is unknown.
  The routes note that language on the way in and the reads below put it back.
"""

import contextlib
import os
from pathlib import Path

from fastapi import Depends

import brain_label
import config as cfgmod
import lang_registry
import localefmt
import owner_channels
from schedule_overview import Channel, ScheduleOverview, Wiring, make_router
from telegram_bot import parse_chat_ids

_deps = None
_device_language = ['']  # interface language of the latest request to the routes below
_adopted = set()  # names on the loop scheduler's list the service already holds

# Route order and names are pinned by tests/python/route_table.json.
_ROUTES = (
    ('/schedules/this-machine', 'GET', 'schedules_this_machine_get'),
    ('/schedules/this-machine', 'POST', 'schedules_this_machine_set'),
    ('/viec/all', 'GET', 'viec_all'),
)


def configure(deps) -> None:
    """Take main's objects: brains_dir, default_brain_dir, brain_root, loop_feature,
    reminders_feature, telegram_bot and zalo_bot, the same getters scheduler_glue receives."""
    global _deps
    _deps = deps


def _wording(options: dict) -> str:
    """Out of {language: wording}, the one the asking device reads; the registry knows the order."""
    return lang_registry.chon_ban_dich(localefmt.ngon_ngu_giao_dien(), options)


def _note_device_language() -> None:
    _device_language[0] = localefmt.ngon_ngu_giao_dien()


def _for_the_device(read):
    """`read`, with on-screen words in the language of the device that asked last."""

    def in_that_language(*args):
        if not _device_language[0]:
            return read(*args)
        marker = localefmt.dat_ngon_ngu_yeu_cau(_device_language[0])
        try:
            return read(*args)
        finally:
            localefmt.bo_ngon_ngu_yeu_cau(marker)

    return in_that_language


def _adopt_brains_of_the_loop_scheduler() -> None:
    """Hand each brain on the loop scheduler's list to the service, once. Handing one over looks
    at its drive, and a brain on a drive that stopped answering must not hold every sweep."""
    feature = _deps.loop_feature()
    with contextlib.suppress(Exception):
        for name in list(feature.scheduler_brains() or []):
            if name in _adopted:
                continue
            with contextlib.suppress(Exception):
                service.remember(_deps.brain_root(name))
                _adopted.add(name)


def _loop_rows(folder: Path) -> list:
    feature, where = _deps.loop_feature(), str(folder)
    states = feature.read_state(where)
    return [feature.loop_view(where, loop, states) for loop in feature.list_loops(where)]


def _reminder_rows() -> list:
    """(brain folder, row) for every live reminder. A brain that cannot be read gives none."""
    _deps.loop_feature().ensure_migrated()
    _adopt_brains_of_the_loop_scheduler()
    store, rows = _deps.reminders_feature(), []
    for folder in service.brains_to_scan():
        with contextlib.suppress(Exception):
            rows += [(str(folder), row) for row in store.live_views(str(folder))]
    return rows


def _running_slug() -> str:
    running = _deps.loop_feature()._running  # (brain, slug) while a round runs
    return running[1] if running else ''


def _bot_error(bot) -> str:
    status = getattr(bot, 'status', '')
    if status == 'conflict':
        return 'conflict'
    if status != 'error':
        return ''
    said = str(getattr(bot, 'last_error', '') or '').strip()
    # Telegram answers a withdrawn token with the one word "Unauthorized".
    return 'revoked' if said.lower() == 'unauthorized' else said or 'error'


def _channels() -> list:
    """Every way a result can reach a phone. Unreadable settings raise: the service then stays quiet."""
    settings, found = cfgmod.read_settings(), []
    for key, name, bot in (('telegram', 'Telegram', _deps.telegram_bot()),
                           ('zalo_bot', 'Zalo', _deps.zalo_bot())):
        section = settings.get(key) or {}
        found.append(Channel(name, bool(section.get('enabled')), bool(section.get('token')),
                             bool(parse_chat_ids(section.get('chat_id'))), _bot_error(bot)))
    for channel in owner_channels.ALL:
        section = channel.cfg()
        found.append(Channel(channel.label, bool(section.get('enabled')), bool(channel.configured(section)),
                             bool(channel.allowed(section)), _bot_error(channel.bot)))
    return found


service = ScheduleOverview(Wiring(
    brains_root=lambda: Path(_deps.brains_dir()),
    default_brain=lambda: Path(_deps.default_brain_dir()),
    display_name=brain_label.display,
    resolve_key=Path,  # reminders are keyed by the folder they were read from
    loops=_for_the_device(_loop_rows),
    reminders=_for_the_device(_reminder_rows),
    running_loop=_running_slug,
    note_brain=lambda folder: _deps.loop_feature().register_brain(str(folder)),
    read_settings=lambda: cfgmod.read_settings(),
    save_settings=lambda changes: cfgmod.update_settings(changes),
    channels=_channels,
    inbox=lambda: _deps.reminders_feature().notify_status(),
    pick=_for_the_device(_wording),
))


def mount(router) -> None:
    """Add the three routes to `router`, under the names and in the order the app has always had."""
    built = {(route.path, method): route.endpoint
             for route in make_router(service).routes for method in route.methods}
    for path, method, name in _ROUTES:
        router.add_api_route(path, built[path, method], methods=[method], name=name,
                             dependencies=[Depends(_note_device_language)])


def background_brains() -> list:
    """Folders every background sweep visits (Kanban, reminders, the owner's own tasks)."""
    _adopt_brains_of_the_loop_scheduler()
    return [str(folder) for folder in service.brains_to_scan()]


def register_outside_brain(brain) -> None:
    """Called where work is created: a brain kept outside the shared folder must still be swept
    after a restart. Folders in the shared folder are found by listing and need no record."""
    with contextlib.suppress(Exception):
        folder = os.path.abspath(_deps.brain_root(brain))
        shared = os.path.realpath(os.path.dirname(folder)) == os.path.realpath(_deps.brains_dir())
        if not shared:
            _deps.loop_feature().register_brain(folder)
        service.remember(folder)


def missing_phone_channel() -> tuple:
    """(a phone channel works, what each one lacks), for pages that only show it. The service
    answers by the rule of the Tasks page and reads no brain for it."""
    _note_device_language()
    state = service.outside_channel()
    return state['kenh_ngoai'], state['thieu_kenh_ngoai']
