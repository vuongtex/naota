"""The app's one notice desk: the package `notice_desk` with NAOTA's folders, settings and words.

`notice_desk` decides which notices ring and when the phone may buzz; it knows nothing of the
app. Here it gets what it asks for, once, and every caller uses the same two objects:

    notice_glue.rules   which notices ring, and how the owner and NAOTA change that
    notice_glue.phone   the daily allowance, the digest, learning from taps

Read them through the module each time, never by `from notice_glue import rules`: `open_desk` puts
new ones in place. The chat tool (system/plugins/naota-notify) finds the desk by itself.
"""

from __future__ import annotations

import config as cfgmod
import inbox
import localefmt
import push_presence
from notice_desk import Notice, Phone, RuleBook, desk
from notice_desk.words import describe

# How the callers and the inbox name the three outcomes.
VERDICTS = {'ring': 'loud', 'filter': 'quiet', 'drop': 'drop'}
RECENT_NOTICES = 300  # how far back "mute the notice about ..." looks

# Where a change is taken back, with the bell's own names for the menu entry and the button.
UNDO_HINT = (' Muốn như cũ thì vào Cài đặt bộ lọc ở chuông, bấm Hoàn tác.',
             ' To go back, open Adjust the filter in the bell and press Take back.')

rules: RuleBook
phone: Phone


def _is_undo_hint(vietnamese: str) -> bool:
    return vietnamese.startswith(' ')  # the only sentence of the desk that follows another one


def _say(vietnamese: str, english: str) -> str:
    return localefmt.chu(*(UNDO_HINT if _is_undo_hint(vietnamese) else (vietnamese, english)))


def _say_beside_the_button(vietnamese: str, english: str) -> str:
    return '' if _is_undo_hint(vietnamese) else localefmt.chu(vietnamese, english)


def _setting(name: str):
    section, _, key = name.partition('.')
    return (cfgmod.read_settings().get(section) or {}).get(key)


def _read_elsewhere(kind: str, sid: str, rung_at: float) -> bool:
    """A chat answer was not ignored when its chat was read afterwards on some device."""
    return kind == 'answer' and push_presence.seen_after(sid, rung_at)


def open_desk(folder) -> None:
    """Put a desk on the state files in `folder` in place (tests call it again for a clean one)."""
    global rules, phone
    rules = RuleBook(folder, say=_say)
    phone = Phone(folder, settings=_setting, timezone=localefmt.tz, say=_say,
                  is_read=_read_elsewhere)
    desk.connect(rules, phone, recent=lambda: inbox.danh_sach(RECENT_NOTICES), say=_say)


def policy() -> dict:
    """What the bell's filter draws: modes, special rules, latest changes. Each change there has
    its button next to it, so its sentence does not say where to find one."""
    view = rules.view()
    for change in view['changes']:
        change['text'] = describe(change, _say_beside_the_button)
    return view


def judge(title: str, *, record: bool = True, silent: bool = False, **known) -> dict:
    """What the rules say about one notice: {group, level, sig, verdict, why}, the verdict loud,
    quiet (kept under "Filtered") or drop. `known` holds the other fields of notice_desk.Notice."""
    facts = {name: str(value or '').strip() for name, value in known.items()}
    ruling = rules.decide(Notice(str(title or ''), silent=bool(silent), **facts), record)
    return {'group': ruling.group, 'level': ruling.level, 'sig': ruling.sig,
            'verdict': VERDICTS[ruling.action], 'why': ruling.reason}


def judge_within_budget(title: str, **known) -> dict:
    """`judge`, then today's allowance: a notice the phone may not buzz for any more is filtered,
    so it leaves no red dot and does not go to Telegram either."""
    ruling = judge(title, **known)
    if ruling['verdict'] == 'loud' and phone.refusal(ruling['level']) == 'budget':
        ruling.update(verdict='quiet', why='budget')
    return ruling


open_desk(cfgmod.STATE_DIR)
