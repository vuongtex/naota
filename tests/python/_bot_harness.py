"""One handle on the customer bot for tests, over the parts bot_glue.py joins.

Tests import this instead of reaching into bot_turn, bot_gate, bot_runner... Names that are not
here come from chatbot_runtime (pictures, voice, judge, documents, inbox replies, "Try bot").
Import `_paths` first.
"""

import asyncio
import datetime
import sys
from types import SimpleNamespace

import bot_bells
import bot_glue
import bot_marks
import bot_money
import bot_words
import chatbot_runtime as _rest
import chatbot_store
import localefmt
from bot_profile import (
    Place,
    agent_slug,
    chat_in,
    for_chat,
    group_allowed,
    level_of,
    scope_of,
)

IM_LANG, BAO_CHU = bot_marks.SILENT, bot_marks.OWNER
BAO_CHU_NOTE_MAX = bot_marks.NOTE_LIMIT
NGU_CANH_TIN, NGU_CANH_CHU, NGU_CANH_TONG = 30, 2000, 12000
CUSTOMER_PROFILE_MAX, AD_CONTEXT_MAX = 4000, 700
_deps = bot_glue.deps
_tasks = bot_glue._tasks


def __getattr__(name):
    return getattr(_rest, name)


# Names tests swap on chatbot_runtime itself: a plain assignment on this module must reach it.
class _Module(type(sys)):
    def __setattr__(self, name, value):
        if name not in self.__dict__ and hasattr(_rest, name):
            setattr(_rest, name, value)
        else:
            super().__setattr__(name, value)


sys.modules[__name__].__class__ = _Module


def wire(session_probe=None, **more):
    bot_glue.wire(**more)


def wire_customer_rules(fn):
    bot_glue.deps['customer_rules'] = fn


# ---------------------------------------------------------------- turns
def _make_answer_fn(bot_id, reply_delay=False):
    async def answer(text, meta=None, progress=None):
        return await bot_glue.answer_live(bot_id, text, meta, progress)

    return answer


def _place(cfg, meta):
    return bot_glue.where(cfg, meta)


def build_bot_prompt(bot):
    """The prompt of a turn the engine was handed, or one composed from a record and "_" ingredients."""
    bot = dict(bot or {})
    if bot.get('_request'):
        return bot['_request']['system']
    group = bot.get('_ngu_canh_nhom') or ''
    uncalled = bool(bot.get('_tu_dong'))
    channel = bot.get('_kenh_luot') or bot.get('channel') or 'telegram'
    place = Place(channel, '', '', private=not (group or uncalled), bot_id=str(bot.get('id') or ''))
    rules = [str(r) for r in bot.get('_chat_rules') or []]
    if isinstance(bot.get('_ngoai_le'), dict) and chatbot_store.ngoai_le_nang(bot):
        bot['_raised'] = {'name': bot['_ngoai_le'].get('ten'), 'level': level_of(bot)}
    plugin = bot.get('_ngu_canh_plugin') or ''
    staff = bot.get('_staff_answer') or {}
    here = {'bot': bot, 'channel': channel, 'chat': ''}
    token = bot_glue._turn.set(here)
    old = bot_glue.prompts.parts.chat_rules
    bot_glue.prompts.parts.chat_rules = lambda *key: rules
    try:
        return bot_glue.prompts.compose(
            bot, place, called=not uncalled, hard_ok=bool(bot.get('_bao_chu')), split=bot.get('_split'),
            docs=bot.get('_tai_lieu'), profile=bot.get('_customer_profile') or '',
            ad={'text': bot['_ad_context']} if bot.get('_ad_context') else None,
            address=bot.get('_avatar_hint') or '', labels=bot.get('_zalo_labels') or (),
            plugin=plugin.split('\n') if plugin else (), group=group, order=bot.get('_lenh_chu') or '',
            staff_answer=staff.get('answer') or '', asked=staff.get('question') or '',
        )
    finally:
        bot_glue.prompts.parts.chat_rules = old
        bot_glue._turn.reset(token)


def customer_label():
    return bot_glue.prompts.customer_label()


def engine_notice(text):
    return bot_glue.engine_notice(text)


def leak_notice(text, cfg=None):
    found = bot_marks.leaked_folder(text, bot_glue._server_folders(cfg or {}))
    return bot_words.say('leak', localefmt.chu, folder=found) if found else ''


def is_silent_answer(text):
    return bool(bot_marks.take_silence(text)[1])


def escalation_note(text):
    _rest_text, kind, note = bot_marks.take_silence(text)
    return note if kind == 'owner' else None


def _co_bi(text):
    return bot_marks.sounds_stuck(text)


def unseen_prices(cfg, meta, asked, reply, numbers=None, conversation=None):
    import conversations

    said = [str(m.get('text') or '') for m in conversations.tin_nhan(conversation, 30)] if conversation else []
    return bot_money.unseen_prices(cfg, reply, [build_bot_prompt(cfg)], [asked, *said], numbers or ())


def attached_data_block(data):
    return bot_glue.prompts.attached(data)


async def plugin_context(cfg, meta, channel, account, trial=False):
    turn = SimpleNamespace(bot=cfg, place=_place(cfg, {**(meta or {}), '_kenh': channel, 'account_id': account}),
                           meta=dict(meta or {}), trial=trial)
    lines = await bot_glue.engine._plugin(turn)
    return '\n'.join(str(line) for line in lines)


# ---------------------------------------------------------------- inbox
def _tai_khoan_cua(cfg, meta):
    return bot_glue.account_and_channel(cfg, meta)


def record_customer_message(cfg, meta, text):
    bot_glue.write_customer(cfg, meta, text)


def record_bot_message(cfg, meta, text, error='', files=None, zalo_sending=False, sends=None):
    return bot_glue.at_once(bot_glue.engine.write_bot(
        cfg or {}, _place(cfg, meta), text, files or (), error, sends or (), zalo_sending))


async def record_staff_message(bot_id, info):
    return await bot_glue.staff.record(bot_id, info)


def _ids(meta):
    return [str(x) for x in [(meta or {}).get('message_id')] if x]


def private_history(cfg, meta, limit, question=''):
    if (meta or {}).get('chat_type', 'private') != 'private' or not (meta or {}).get('chat_id') or limit <= 0:
        return []
    return bot_glue.memory.prepare({}, _place(cfg, meta).key, question or '?', _ids(meta)).history


def sync_private_history(sess, cfg, meta, question, limit):
    if (meta or {}).get('chat_type', 'private') != 'private' or not (meta or {}).get('chat_id'):
        return question
    return bot_glue.memory.prepare(sess, _place(cfg, meta).key, question, _ids(meta)).question


def full_turn_catch_up(sess, cfg, meta, question, limit, label=''):
    if (meta or {}).get('chat_type', 'private') != 'private':
        return f'{label}\n{question}' if label else question
    return bot_glue.memory.catch_up(sess, _place(cfg, meta).key, question, _ids(meta), label)


def ngu_canh_nhom(meta, channel, account):
    if (meta or {}).get('chat_type') != 'group' or not meta.get('chat_id'):
        return ''
    return bot_glue.memory.group_context((channel, account, str(meta['chat_id'])), _ids(meta))


def customer_profile(cfg, meta):
    return bot_glue.prompts.private_facts(_place(cfg, meta), meta or {})[0]


def ad_context(cfg, meta):
    """The ad section as the AI reads it, "" when this chat did not come from an ad."""
    ad = bot_glue.prompts.private_facts(_place(cfg, meta), meta or {})[1]
    return bot_glue.prompts._ad(ad) or ''


async def avatar_hint(cfg, meta):
    return await bot_glue.prompts.address_hint(cfg, _place(cfg, meta), meta or {})


def chat_rules(cfg, meta):
    return bot_glue.prompts.taught(cfg, _place(cfg, meta))[1] if hasattr(bot_glue.prompts, 'taught') else [
        bot_glue._clean(r) for r in bot_glue.prompts.parts.chat_rules(*_place(cfg, meta).key)]


# ---------------------------------------------------------------- who speaks here
def with_partner(cfg, slug):
    choice = {'agent': {'slug': slug, 'bot_id': cfg.get('id')}}
    made = bot_glue._record(for_chat(cfg, {}, choice, None, bot_glue._agent_exists))
    return made if made.get('_colleague') else cfg


def apply_chat_partner(cfg, meta=None, conv=None):
    if conv is not None:
        return bot_glue.of_conversation(cfg, conv)
    return bot_glue.applied(cfg, meta)


def apply_chat_reply_when(cfg, meta=None, conv=None):
    return bot_glue.of_conversation(cfg, conv) if conv is not None else bot_glue.speaking(cfg, meta)


def chat_partner_slug(cfg, conv=None, meta=None):
    if conv is not None:
        return bot_glue.colleague_slug(cfg, conv)
    return agent_slug(bot_glue.applied(cfg, meta).get('_colleague') or {})


def channel_ceiling(cfg, meta=None):
    from bot_profile import is_above

    ceiling = bot_glue.engine.parts.ceiling(_place(cfg, meta).channel)
    return ceiling if ceiling and is_above(level_of(cfg), ceiling) else ''


# ---------------------------------------------------------------- the door
def _when(moment):
    return moment.timestamp() if isinstance(moment, datetime.datetime) and moment.tzinfo else moment


def _ly_do_im(cfg, meta, luc=None):
    return bot_glue.gate.why_silent(bot_glue.gate.applied(cfg, meta or {}), meta or {}, '', luc)


def _ly_do_im_co_ban(cfg, meta):
    return _ly_do_im({**cfg, 'gio_truc': {}, 'skip_labels': []}, meta)


def _nen_tra_loi(cfg, meta):
    return not _ly_do_im(cfg, meta)


def _nhom_duoc_phep(cfg, chat_id):
    return group_allowed(cfg, chat_id)


def _audience_cua(cfg):
    return scope_of(cfg)


def _khop_nhom(listed, chat_id):
    return chat_in(chat_id, listed)


def _make_precheck_fn(bot_id):
    return lambda text, meta=None: bot_glue.gate.check(bot_id, text, meta)


def _make_event_fn(bot_id):
    async def event(kind, info):
        await bot_glue.gate.event(bot_id, kind, info)

    return event


def _make_command_fn(cfg):
    async def command(cmd, arg, chat, meta=None):
        return await bot_glue.gate.command(cfg['id'], cmd, arg, chat, meta)

    return command


def nhom_cho(bot_id):
    return bot_glue.gate.waiting.rows(bot_id)


def bo_nhom_cho(bot_id, chat_id=None):
    bot_glue.gate.waiting.remove(bot_id, chat_id or None)


def _ghi_nhom_cho(bot_id, meta, cau='', dem=True):
    group = (meta or {}).get('chat_type') != 'private'
    name = meta.get('chat_title') if group else meta.get('user_name') or meta.get('username')
    if dem:
        bot_glue.gate.waiting.called(bot_id, meta['chat_id'], 'group' if group else 'private', name, cau)
    else:
        bot_glue.gate.waiting.seen(bot_id, meta['chat_id'], name)


# ---------------------------------------------------------------- bells
def bell_gap_seconds(cfg):
    return bot_bells.gap_minutes(cfg) * 60


# ---------------------------------------------------------------- lifecycle
def start_bot(bot_id):
    return bot_glue.runner.start(bot_id)


def stop_bot(bot_id):
    return bot_glue.runner.stop(bot_id)


def stop_all():
    bot_glue.runner.stop_all()


def status(bot_id):
    return bot_glue.runner.status(bot_id)


def sync_all():
    return bot_glue.runner.sync()


def quen_bot(bot_id):
    bot_glue.runner.forget(bot_id)


def release_admin_token(channel):
    return bot_glue.release_admin_token(channel)


def links_of(bot_id):
    """{account id: running connector} of a bot."""
    run = bot_glue.runner._bots.get(bot_id)
    return {line.account_id: line.link for line in run.lines if line.link and not line.closed} if run else {}


def link_of(bot_id):
    return next(iter(links_of(bot_id).values()), None)


def fresh():
    """Forget what earlier cases left in memory."""
    bot_glue.runner.stop_all()
    bot_glue.bells._down.clear()
    bot_glue.bells._held.clear()
    bot_glue.engine._stuck.clear()
    bot_glue.gate.waiting._bots.clear()
    bot_glue.gate.waiting._told.clear()
    bot_glue._spare_sessions.clear()


async def settled(turns=20):
    """Let bells and other side jobs finish."""
    for _ in range(turns):
        await asyncio.sleep(0)
    if bot_glue._tasks:
        await asyncio.wait(set(bot_glue._tasks), timeout=2)


# ---------------------------------------------------------------- the turn log and the marks
class _Log:
    @property
    def THU_MUC(self):
        return bot_glue.ledger.folder

    @THU_MUC.setter
    def THU_MUC(self, folder):
        bot_glue.ledger.folder = folder

    @staticmethod
    def ghi(bot_id, entry):
        return bot_glue.ledger.record(bot_id, **{k: v for k, v in entry.items()})

    @staticmethod
    def doc(bot_id, limit=50):
        return bot_glue.ledger.report(bot_id, limit)['turns']

    @staticmethod
    def lo_hong(bot_id):
        return bot_glue.ledger.report(bot_id)['gaps']

    @staticmethod
    def tom_tat(bot_id):
        return bot_glue.ledger.report(bot_id)['tom_tat']

    @staticmethod
    def loi_gan_nhat(bot_id):
        return bot_glue.ledger.last_error(bot_id)

    @staticmethod
    def canh_bao_gan_nhat(bot_id):
        return bot_glue.ledger.last_warning(bot_id)

    @staticmethod
    def forget_chat(bot_id, chat_id):
        return bot_glue.ledger.forget_chat(bot_id, chat_id)

    @staticmethod
    def xoa(bot_id):
        bot_glue.ledger.drop(bot_id)

    @staticmethod
    def _path(bot_id):
        return bot_glue.ledger.path(bot_id)

    @staticmethod
    def _nap(bot_id):
        return bot_glue.ledger.rows(bot_id)


chatbot_log = _Log()


class _NeedHuman:
    NOTE_MAX = bot_marks.NEED_LIMIT
    pick = staticmethod(bot_marks.take_need_human)

    @property
    def PROMPT_HINT(self):
        return bot_glue.prompts.need_human_words()


bot_need_human = _NeedHuman()


# ---------------------------------------------------------------- shortcuts
LENH_KHACH = bot_glue.gate.menu()
BAO_CHU_BELL_GAP_S = bot_bells.GAP_DEFAULT * 60
_tra_tai_lieu = _rest.search_docs
_tra_cho_phan_xu = _rest.search_for_judge


def chat_reply_when(cfg, meta=None, conv=None):
    """The group's own choice, "" when it follows the bot."""
    made = apply_chat_reply_when(cfg, meta, conv)
    return made['reply_when'] if made['reply_when'] != cfg.get('reply_when') else ''


def ready(bot, text, meta=None, session=None, images=()):
    """The record main._tg_answer gets for one bot turn: prompt and question as bot_turn hands them over."""
    turn = {'chat_type': 'private', **(meta or {})}
    place = _place(bot, turn)
    question = f'{customer_label()}\n{text}'
    request = {
        'bot': bot, 'place': place, 'meta': turn, 'system': build_bot_prompt(bot), 'history': [],
        'question': question, 'remember': text, 'images': list(images or bot.get('_anh') or []),
        'level': level_of(bot),
    }
    if session is None:
        session = bot_glue._session(bot_glue.session_key(place.bot_id, place.chat))
    return {**bot, '_request': {**request, 'memory': session}, '_session': session}
