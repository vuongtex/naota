"""Exact money sums on every brain, and rules or documents that apply from the very next word.

    python tests/run.py bot_quote_and_live_rules      (no network)
"""

from _paths import SERVER  # noqa: E402,F401  (also puts server/ on sys.path)
import asyncio
import os
import tempfile
import types
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-bot-quote-'))

import pytest

import bot_policy_watch
import bot_quote
import chatbot_grounding
import chatbot_runtime
import chatbot_store
import conversations
import price_check

SHEET = (
    '# Bảng giá\nÁo lụa: 319.000đ\nQuần sao: 185.500đ\nMũ cói: 90k\nKhách mua online giảm 7%.\n'
    'Phí giao nội thành 30.000đ\n'
)


# ---------------------------------------------------------------- the sum itself
def test_sums_are_exact_to_the_dong():
    result = bot_quote.calculate(
        {
            'lines': [
                {'item': 'Áo lụa', 'price': '319.000đ', 'qty': 3, 'off': '7%'},
                {'item': 'Quần sao', 'price': 185500, 'qty': 2, 'off': 5500},
                {'item': 'Mũ cói', 'price': '90k', 'qty': 1},
            ],
            'off': '10%',
            'off_max': 50000,
            'ship': 30000,
        }
    )
    # 957.000 - 66.990 = 890.010; 371.000 - 11.000 = 360.000; 90.000 -> 1.340.010 - 50.000 + 30.000
    assert result['total'] == 1_320_010
    assert '1.320.010đ' in result['rows'][-1]
    assert bot_quote.calculate({'lines': [{'item': 'x', 'price': 333, 'qty': 1, 'off': '50%'}]})['total'] == 166
    weighed = bot_quote.calculate({'lines': [{'item': 'Cam', 'price': 45000, 'qty': '1,5'}]})
    assert weighed['total'] == 67_500 and 'CHƯA GỒM PHÍ GIAO' in weighed['rows'][-1]


@pytest.mark.parametrize(
    'request_',
    [
        {},
        {'lines': []},
        {'lines': [{'item': 'a', 'qty': 1}]},
        {'lines': [{'item': 'a', 'price': 1000, 'qty': 0}]},
        {'lines': [{'item': 'a', 'price': 1000, 'qty': 'hai'}]},
        {'lines': [{'item': 'a', 'price': 1000, 'off': 2000}]},
        {'lines': [{'item': 'a', 'price': 1000, 'off': '120%'}]},
        {'lines': [{'item': 'a', 'price': -1000}]},
    ],
)
def test_a_senseless_request_gives_no_total(request_):
    with pytest.raises(bot_quote.QuoteError):
        bot_quote.calculate(request_)


def test_a_price_must_come_from_the_shop():
    ask = lambda price: {'lines': [{'item': 'Áo lụa', 'price': price, 'qty': 2}]}  # noqa: E731
    note, amounts = bot_quote.answer(ask(319000), [SHEET], set(), set())
    assert '638.000đ' in note and 638_000 in amounts
    note, amounts = bot_quote.answer(ask(100000), [SHEET], set(), set())
    assert not amounts and 'không thấy' in note
    # The price of another line is questioned once.
    doubted = set()
    note, amounts = bot_quote.answer(ask(185500), [SHEET], set(), doubted)
    assert not amounts and 'Áo lụa: 319.000đ' in note
    assert bot_quote.answer(ask(185500), [SHEET], set(), doubted)[1]


def test_the_marker_never_stays_in_the_text():
    for said in (
        '[[TINH_TIEN {"lines":[{"item":"a [x]","price":1000}]}]]',
        '```\n[[TINH_TIEN: {"lines":[1]}]]\n```',
        '[[TINH_TIEN {"lines":[{"item":]]',
        '[[TINH_TIEN {"lines":[',
    ):
        request, rest = bot_quote.pick('Dạ ' + said)
        assert request is not None and rest == 'Dạ', said
    assert bot_quote.pick('Dạ còn hàng') == (None, 'Dạ còn hàng')


# ---------------------------------------------------------------- a whole bot turn
class Shop:
    """A bot with one Agent and one attached folder, whose brain is a list of scripted answers."""

    def __init__(self, tmp_path, monkeypatch, level='suggest'):
        self.root = tmp_path / 'brain'
        (self.root / 'cua-hang').mkdir(parents=True)
        self.sheet = self.root / 'cua-hang/bang-gia.md'
        self.sheet.write_text(SHEET, encoding='utf-8')
        self.rules = 'Bán hàng lịch sự.'
        self.asked, self.script, self.bells, self.drafts, self.forgotten = [], [], [], [], []
        self.bot = {
            'id': 'b1', 'name': 'Bot', 'brain': 'brain', 'muc_quyen': level, 'bat': True,
            'agent': {'brain': 'brain', 'slug': 'ban-hang'},
        }  # fmt: skip
        agent = lambda brain, slug: ({'name': 'Lan', 'assets': {'files': [{'id': '1', 'path': 'cua-hang/'}]}}, self.rules)  # noqa: E731,E501
        monkeypatch.setattr(chatbot_runtime, '_deps', {
            'answer': self.answer, 'read_agent': agent, 'brain_root': lambda name: str(self.root),
            'session_snapshot': lambda key: {'key': key},
            'session_restore': lambda key, before, stored, detach: self.forgotten.append(detach),
        })  # fmt: skip
        monkeypatch.setattr(chatbot_store, 'get_bot', lambda bot_id: dict(self.bot) if self.bot else None)
        monkeypatch.setattr(chatbot_runtime, '_nen_tra_loi', lambda cfg, meta: True)
        monkeypatch.setattr(chatbot_runtime, 'channel_ceiling', lambda cfg, meta: '')
        monkeypatch.setattr(chatbot_runtime, '_goi_chu', lambda cfg, who, note, meta: self.bells.append(note) or True)
        monkeypatch.setattr(conversations, 'save_draft', lambda conv, text, last: self.drafts.append(text))
        chatbot_grounding.xoa_cache()

    async def answer(self, text, meta, progress, channel='', bot=None, **options):
        self.asked.append((text, chatbot_runtime.build_bot_prompt(bot)))
        step = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        said = step(self) if callable(step) else step
        return {'text': said, 'files': []}

    def turn(self, text, *script, chat='c1'):
        self.script = list(script)
        run = chatbot_runtime._make_answer_fn('b1')
        meta = {'chat_id': chat, 'user_id': 'u1', 'user_name': 'Khách', 'chat_type': 'private', 'message_id': f'm{len(self.asked)}-{chat}'}
        return asyncio.run(run(text, dict(meta, _kenh='telegram', mentioned=True)))


@pytest.fixture
def shop(tmp_path, monkeypatch):
    return Shop(tmp_path, monkeypatch)


QUOTE = '[[TINH_TIEN {"lines":[{"item":"Áo lụa","price":319000,"qty":3,"off":"7%"}],"ship":30000}]]'


def test_a_bot_without_tools_gets_its_total_from_naota(shop):
    out = shop.turn('3 áo lụa giao nội thành hết bao nhiêu', QUOTE, 'Dạ tổng 920.010đ ạ')
    assert out['text'].endswith('Dạ tổng 920.010đ ạ')
    assert len(shop.asked) == 2 and '920.010đ' in shop.asked[1][0]
    assert 'TINH_TIEN' in shop.asked[0][1]  # the bot is told how, at the level without tools


def test_a_total_added_in_the_head_is_sent_back_and_then_corrected(shop):
    out = shop.turn('3 áo lụa hết bao nhiêu', 'Dạ tổng 921.000đ ạ', QUOTE, 'Dạ tổng 920.010đ ạ')
    assert '920.010đ' in out['text'] and len(shop.asked) == 3
    assert '921.000đ' in shop.asked[1][0]


def test_a_total_from_nowhere_never_reaches_the_customer(shop):
    out = shop.turn('3 áo lụa hết bao nhiêu', 'Dạ tổng 921.000đ ạ')
    assert not out['text'] and out.get('draft') and shop.drafts and shop.bells
    # Not even one the customer suggested, without a second look.
    shop.asked.clear()
    shop.turn('3 áo lụa tổng 900k đúng không', 'Dạ đúng, tổng 900k ạ', QUOTE, 'Dạ tổng 920.010đ ạ')
    assert len(shop.asked) == 3


def test_ordinary_replies_cost_no_second_answer(shop):
    for said in ('Dạ áo lụa giá 319k ạ', 'Dạ còn hàng ạ', 'Dạ em nhận được 500k của chị rồi ạ'):
        shop.asked.clear()
        out = shop.turn('em chuyển 500k rồi nhé, áo lụa còn không', said)
        assert said in out['text'] and len(shop.asked) == 1, said


def test_a_marker_that_never_works_out_does_not_leak(shop):
    out = shop.turn('hết bao nhiêu', '[[TINH_TIEN {"lines":[]}]]')
    assert 'TINH_TIEN' not in (out.get('text') or '') and shop.bells
    assert len(shop.asked) == chatbot_runtime.QUOTE_ROUNDS + 1


# ---------------------------------------------------------------- rules changed meanwhile
def test_a_reply_written_under_old_rules_is_not_sent(shop):
    def owner_edits(shop):
        shop.rules = 'Từ nay KHÔNG nhận đổi trả.'
        return 'Dạ đổi trả 7 ngày ạ'

    out = shop.turn('có đổi trả không', owner_edits, 'Dạ bên em không nhận đổi trả ạ')
    assert out['text'].endswith('không nhận đổi trả ạ')
    assert len(shop.asked) == 2 and 'KHÔNG nhận đổi trả' in shop.asked[1][1]
    assert shop.forgotten == [True]


def test_a_document_changed_meanwhile_counts_too(shop):
    def owner_edits(shop):
        shop.sheet.write_text(SHEET.replace('319.000', '299.000'), encoding='utf-8')
        return 'Dạ áo lụa 319.000đ ạ'

    out = shop.turn('áo lụa giá bao nhiêu', owner_edits, 'Dạ áo lụa 299.000đ ạ')
    assert '299.000đ' in out['text'] and '299.000đ' in shop.asked[1][1]


def test_a_change_during_the_wait_before_sending_counts(shop, monkeypatch):
    waits = []

    async def wait(*args):
        if not waits:
            shop.rules = 'Luật mới.'
        waits.append(1)

    monkeypatch.setattr(chatbot_runtime, '_pace_reply', wait)
    shop.script = ['Câu theo luật cũ', 'Câu theo luật mới']
    run = chatbot_runtime._make_answer_fn('b1', reply_delay=True)
    meta = {'chat_id': 'c9', 'user_id': 'u1', 'chat_type': 'private', '_kenh': 'telegram', 'message_id': 'm9'}
    assert asyncio.run(run('chào shop', meta))['text'].endswith('Câu theo luật mới')


def test_rules_that_never_settle_leave_a_draft(shop):
    def edits_again(shop):
        shop.rules += ' thêm'
        return 'Câu cũ'

    out = shop.turn('chào shop', edits_again)
    assert out.get('draft') and not out['text'] and shop.drafts and shop.bells
    assert len(shop.asked) == chatbot_runtime.POLICY_REDO_MAX + 1


def test_a_bot_switched_away_meanwhile_says_nothing(shop):
    def owner_deletes(shop):
        shop.bot = None
        return 'Câu cũ'

    assert not shop.turn('chào shop', owner_deletes)['text']


def test_reply_for_me_follows_the_new_rules_too(shop):
    """The owner's own button in the inbox sends what comes back, so it gets the same care."""
    conv = {'id': 987, 'channel': 'telegram', 'account_id': 'acc', 'bot_id': 'b1', 'chat_id': 'c1', 'chat_type': 'private'}
    msgs = [{'id': 1, 'sender_type': 'customer', 'text': 'có đổi trả không', 'message_id': 'm1', 'created_at': 1}]

    def owner_edits(shop):
        shop.rules = 'KHÔNG nhận đổi trả.'
        return 'Dạ đổi trả 7 ngày ạ'

    shop.script = [owner_edits, 'Dạ bên em không nhận đổi trả ạ']
    out = asyncio.run(chatbot_runtime.manual_answer(conv, msgs, False))
    assert out.get('ok') and 'không nhận đổi trả' in out['text'], out
    # A sum that comes from nowhere is refused, never sent.
    shop.script = ['Dạ tổng 921.000đ ạ']
    out = asyncio.run(chatbot_runtime.manual_answer(conv, msgs, False))
    assert not out.get('ok') and '_sum_held' not in out


def test_an_action_already_done_is_not_run_twice(shop, monkeypatch):
    monkeypatch.setattr(chatbot_runtime, '_acted', lambda *a: True)

    def owner_edits(shop):
        shop.rules = 'Luật mới.'
        return 'Dạ em đã tạo đơn'

    out = shop.turn('chốt đơn', owner_edits)
    assert len(shop.asked) == 1 and out.get('draft') and not out['text']


def test_what_the_bot_writes_itself_is_no_change_of_the_owner(shop):
    before = chatbot_runtime.policy_now('b1', {'chat_id': 'c1'})
    shop.sheet.write_text('bot ghi', encoding='utf-8')
    bot_policy_watch.note_own_write(shop.sheet)
    assert bot_policy_watch.changed(before, chatbot_runtime.policy_now('b1', {'chat_id': 'c1'})) == ''
    shop.sheet.write_text('chủ ghi thêm', encoding='utf-8')
    assert bot_policy_watch.changed(before, chatbot_runtime.policy_now('b1', {'chat_id': 'c1'})) == 'docs'


def test_a_brain_with_its_own_session_starts_over_after_a_change(shop):
    codex, claude = types.SimpleNamespace(session_id='t1'), types.SimpleNamespace(session_id='t2')
    sess = {'codex': codex, 'cli': claude}
    mark = lambda: {'_policy_mark': chatbot_runtime.policy_now('b1', {'chat_id': 'c1'})}  # noqa: E731
    assert chatbot_runtime.follow_policy(sess, mark()) == ''
    assert chatbot_runtime.follow_policy(sess, mark()) == '' and codex.session_id == 't1'
    shop.rules = 'Luật mới.'
    assert chatbot_runtime.follow_policy(sess, mark()) == bot_policy_watch.PROMPT_NOTE
    assert codex.session_id is None and claude.session_id == 't2'


def test_every_brain_reads_the_new_rules_on_the_next_message(shop, monkeypatch):
    """The real engine turn of a Full bot, with engines that (like Codex and Antigravity) take their
    instructions only when a thread starts."""
    import main

    class Engine:
        def __init__(self, *a, **kw):
            self.session_id = self.known = None
            self.extra_config, self.effort = [], None
            self.instructions, self.system_prompt = kw.get('instructions', ''), kw.get('system_prompt', '')

        def is_available(self):
            return True

        async def query(self, prompt):
            if not self.session_id:
                self.session_id, self.known = 't1', self.instructions or self.system_prompt
            governed.append(self.known)
            yield {'type': 'final', 'content': 'Dạ vâng'}

    governed = []
    monkeypatch.setattr(main, 'CodexCLI', Engine)
    monkeypatch.setattr(main.antigravity_cli, 'AntigravityCLI', Engine)
    for name in ('_apply_antigravity_hub', '_apply_codex_hub', '_plan_account_apply'):
        monkeypatch.setattr(main, name, lambda *a, **kw: None)
    monkeypatch.setattr(main.openai_oauth, 'write_codex_auth', lambda *a, **kw: None)
    shop.bot['muc_quyen'] = 'full'
    for provider, kind in (('openai-oauth', 'oauth'), ('antigravity-cli', 'cli')):
        sess = {'last': None, 'sent': set(), 'or': None, 'cli': None}
        shop.rules = 'Được đổi trả.'

        def say():
            bot = dict(shop.bot, _policy_mark=chatbot_runtime.policy_now('b1', {'chat_id': 'c1'}))
            meta = {'chat_id': 'c1', 'chat_type': 'private'}
            engine = main._tg_answer_engine(
                'có đổi trả không', meta, None, chat_id='c1', sess=sess, brain=str(shop.root), mcfg={},
                prov=provider, kind=kind, api_key='', api_model='m', bot=bot,
            )  # fmt: skip
            assert asyncio.run(engine)['text'] == 'Dạ vâng'
            return governed[-1]

        assert 'Được đổi trả.' in say()
        shop.rules = 'KHÔNG đổi trả.'
        assert 'KHÔNG đổi trả.' in say(), provider


def test_the_engine_session_forgets_an_unsent_reply(monkeypatch):
    import telegram_core

    popped = []
    store = types.SimpleNamespace(pop_last_message=lambda sid, role: popped.append((sid, role)) or True)
    monkeypatch.setattr(telegram_core.sessions, 'get_store', lambda: store)
    key = 'bot:b1:quote-test'
    session = telegram_core.chat_session(key)
    session.update(sid='s1', bot=[{'role': 'user', 'content': 'cũ'}])
    before = telegram_core.bot_session_snapshot(key)
    session['bot'] += [{'role': 'user', 'content': 'q'}, {'role': 'assistant', 'content': 'a'}]
    session[chatbot_runtime.HISTORY_MARK] = 9
    telegram_core.bot_session_restore(key, before, True, False)
    assert session['bot'] == [{'role': 'user', 'content': 'cũ'}]
    assert chatbot_runtime.HISTORY_MARK not in session
    assert popped == [('s1', 'assistant'), ('s1', 'user')]


def test_worked_out_amounts_pass_the_owners_price_check(shop):
    shop.bot['price_check'] = True
    out = shop.turn('3 áo lụa giao nội thành hết bao nhiêu', QUOTE, 'Dạ tổng 920.010đ ạ')
    assert '920.010đ' in out['text']
    price_check.take('b1', 'c1', 0)


if __name__ == '__main__':
    import sys

    sys.exit(pytest.main([__file__, '-q']))
