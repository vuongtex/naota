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

import bot_always_answers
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
        monkeypatch.setattr(bot_always_answers, '_told', {})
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


HOLDING = bot_always_answers.default_text()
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
    assert out['text'].endswith(HOLDING) and '921' not in out['text']
    assert '921.000đ' in shop.drafts[-1] and '921.000đ' in shop.bells[-1] and len(shop.bells) == 1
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
    assert out['text'].endswith(HOLDING) and len(shop.bells) == 1 and 'hết bao nhiêu' in shop.bells[0]
    assert len(shop.asked) == chatbot_runtime.QUOTE_ROUNDS + 1


# ---------------------------------------------------------------- replies that must go out untouched
RULES = """Bán hàng lịch sự. Freeship đơn từ 500k. Đặt cọc 30% giữ hàng, đơn lớn cọc 50%.
Chuyển khoản STK 0123456789 Vietcombank. Hotline 0912345678, tổng đài 1900 1234.
Gói quà 15.000đ một hộp. Mua 2 áo thun giảm 20.000đ. Voucher khách mới 50k."""
PRICES = """# Bảng giá
Áo lụa: 319.000đ
Áo thun: 150k
Quần sao: 185.500đ
Mũ cói: 90 nghìn
Bộ vest: 1tr2
Đầm dạ hội: 1.250.000đ
Combo 3 áo thun: 400k
Khăn lụa từ 150k đến 300k tùy mẫu
Khách mua online giảm 7%, thành viên giảm 10%.
Phí giao nội thành 30.000đ, ngoại thành 45k
"""
FINE = [
    ('shop ở đâu', 'Dạ chị gọi 0912345678 hoặc 0912.345.678 giúp em ạ'),
    ('cho xin stk', 'Dạ STK 0123456789 Vietcombank, chủ TK Nguyễn Văn A ạ'),
    ('có tổng đài không', 'Dạ tổng đài 1900 1234 trực 8h-21h30 mỗi ngày ạ'),
    ('mấy giờ mở cửa', 'Dạ shop mở 8h đến 21h, ngày 30/12/2026 nghỉ ạ'),
    ('còn hàng không', 'Dạ áo lụa còn 5 cái size M, 3 cái size L ạ'),
    ('áo lụa size gì', 'Dạ 50-55kg chị mặc size M, dài 65cm, rộng 48 cm ạ'),
    ('áo lụa giá sao', 'Dạ áo lụa 319.000đ ạ'),
    ('áo lụa giá sao', 'Dạ áo lụa 319k ạ'),
    ('áo lụa giá sao', 'Dạ áo lụa giá 319 nghìn đồng một cái ạ'),
    ('áo thun giá sao', 'Dạ áo thun 150.000 ạ, còn đủ màu'),
    ('vest giá sao', 'Dạ bộ vest 1tr2 ạ'),
    ('vest giá sao', 'Dạ bộ vest 1.200.000đ hoặc 1,2 triệu ạ'),
    ('khăn giá sao', 'Dạ khăn lụa từ 150k ạ'),
    ('khăn giá sao', 'Dạ khăn lụa 150-300k tùy mẫu ạ'),
    ('khăn giá sao', 'Dạ khoảng 150k đến 300k ạ'),
    ('có freeship không', 'Dạ đơn từ 500k bên em freeship ạ'),
    ('ship nhiêu', 'Dạ ship nội thành 30k, ngoại thành 45k ạ'),
    ('3 áo lụa hết bao nhiêu', 'Dạ 3 áo lụa hết 957.000đ ạ'),
    ('3 áo lụa hết bao nhiêu', 'Dạ tổng 957k ạ'),
    ('lấy hai áo lụa', 'Dạ 2 áo lụa là 638.000đ, mình cho em xin địa chỉ nha'),
    ('3 áo lụa giao nội thành', 'Dạ 3 áo lụa x 319k = 957k, ship 30k, tổng 987k ạ'),
    ('3 áo lụa giao nội thành', 'Dạ 3 áo lụa 319k, ship 30k. Tổng cộng 987.000đ ạ'),
    ('1 áo lụa 1 quần sao', 'Dạ áo lụa 319.000đ, quần sao 185.500đ, tổng 504.500đ chưa gồm ship ạ'),
    ('2 áo lụa 1 quần sao', '- 2 áo lụa: 638.000đ\n- 1 quần sao: 185.500đ\n- Ship: 30.000đ\nTổng: 853.500đ'),
    ('2 áo lụa 1 quần sao', 'Dạ tổng 853.500đ gồm 2 áo lụa 638.000đ, 1 quần sao 185.500đ và ship 30.000đ ạ'),
    ('áo lụa mua online', 'Dạ áo lụa 319.000đ giảm 7% còn 296.670đ ạ'),
    ('em là thành viên', 'Dạ áo lụa 319.000đ, giảm 10% là 31.900đ, còn 287.100đ ạ'),
    ('cọc bao nhiêu', 'Dạ vest 1tr2, cọc 30% là 360.000đ ạ'),
    ('vest cọc sao', 'Dạ tổng 1.200.000đ, cọc 50% là 600.000đ, còn lại 600.000đ trả khi nhận ạ'),
    ('khách mới lấy áo lụa', 'Dạ áo lụa 319k, trừ voucher 50k còn 269k ạ'),
    ('lấy 3 áo thun', 'Dạ combo 3 áo thun 400k, ship 30k, tổng 430k ạ'),
    ('2 áo thun', 'Dạ 2 áo thun 300k, giảm 20k còn 280k ạ'),
    ('em ck 500k rồi', 'Dạ em nhận được 500k của mình rồi ạ'),
    ('em ck 500k rồi, vest', 'Dạ vest 1tr2, em nhận 500k rồi, còn lại 700k ạ'),
    ('tầm 200k có gì', 'Dạ tầm 200k có quần sao 185.500đ, áo thun 150k ạ'),
    ('nay có giảm không', 'Dạ áo lụa nay còn 275k ạ'),
    ('lấy 3 cái áo đó', 'Dạ 3 cái là 825k ạ'),
    ('gói quà không', 'Dạ gói quà 15k một hộp ạ'),
    ('shop uy tín không', 'Dạ kênh bên em 100k follow, tổng 1.500 sản phẩm đã bán ạ'),
    ('bảo hành sao', 'Dạ bảo hành 12 tháng, đổi trả trong 7 ngày ạ'),
    ('đơn của em', 'Dạ đơn DH123456 của mình 1.735.000đ, ngày mai giao ạ'),
    ('đơn của em', 'Dạ đơn 1tr735, phí COD 0đ, tổng thu 1.735.000đ ạ'),
    ('đầm bao nhiêu', 'Dạ đầm dạ hội 1.250.000đ. Đơn trên 500k freeship nên tổng 1.250.000đ ạ'),
    ('mũ cói 2 cái', 'Dạ mũ cói 90k/cái, 2 cái 180k ạ'),
    ('cọc trước được không', 'Dạ được ạ, mình cọc 30% giúp em nha'),
    ('áo lụa với mũ', 'Dạ áo lụa 319k và mũ cói 90k, ship 30k, tổng cộng 439k ạ'),
]
WRONG = [
    ('3 áo lụa hết bao nhiêu', 'Dạ 3 áo lụa tổng 967.000đ ạ'),
    ('3 áo lụa giao nội thành', 'Dạ 3 áo lụa 319k, ship 30k, tổng 349k ạ'),
    ('2 áo lụa 1 quần sao', '- 2 áo lụa: 638.000đ\n- 1 quần sao: 185.500đ\n- Ship: 30.000đ\nTổng: 823.500đ'),
    ('áo lụa mua online', 'Dạ áo lụa 319.000đ giảm 7% còn tổng 296.000đ ạ'),
    ('áo lụa giảm không', 'Dạ áo lụa 319.000đ giảm 20% còn 255.200đ ạ'),
    ('áo lụa giá sao', 'Dạ áo lụa 299k ạ'),
    ('1 áo lụa 1 quần sao', 'Dạ áo lụa 319.000đ, quần sao 185.500đ, ship 30k, tổng 215.500đ ạ'),
]


@pytest.fixture
def busy_shop(shop, monkeypatch):
    """A shop with a real-looking price list, an order read by a tool and a price its owner typed in the chat."""
    shop.rules = RULES
    shop.sheet.write_text(PRICES, encoding='utf-8')
    rows = [
        {'text': 'có áo lụa không', 'sender_type': 'customer'},
        {'text': 'Áo lụa hôm nay chị để 275k nha', 'sender_type': 'human'},
    ]
    monkeypatch.setattr(conversations, 'conversation_id_of', lambda *a: 5)
    monkeypatch.setattr(conversations, 'tin_nhan', lambda *a, **kw: rows)
    monkeypatch.setattr(price_check, 'seen_in_turn', lambda *a: {1735000})
    chatbot_grounding.xoa_cache()
    return shop


@pytest.mark.parametrize('asked, said', FINE)
def test_a_right_reply_goes_out_at_once(busy_shop, asked, said):
    out = busy_shop.turn(asked, said)
    assert len(busy_shop.asked) == 1 and out['text'].endswith(said), busy_shop.asked[-1][0][:300]


@pytest.mark.parametrize('asked, said', WRONG)
def test_a_wrong_amount_is_still_sent_back(busy_shop, asked, said):
    busy_shop.turn(asked, said, 'Dạ mình chờ em xíu ạ')
    assert len(busy_shop.asked) == 2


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
    assert out['text'].endswith(HOLDING) and 'Câu cũ' in shop.drafts[-1] and len(shop.bells) == 1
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
    # A sum that comes from nowhere: a draft for the owner, "we are checking" for the customer.
    shop.script = ['Dạ tổng 921.000đ ạ']
    out = asyncio.run(chatbot_runtime.manual_answer(conv, msgs, False))
    assert out['ok'] and out['text'].endswith(HOLDING) and '921.000đ' in shop.drafts[-1] and shop.bells


def test_the_holding_line_keeps_its_own_limits(shop, monkeypatch):
    bad = 'Dạ tổng 921.000đ ạ'
    assert shop.turn('3 áo lụa hết bao nhiêu', bad)['text'].endswith(HOLDING)
    assert not shop.turn('3 áo lụa hết bao nhiêu', bad)['text']  # told a moment ago
    shop.bot['holding_text'] = 'Chờ shop xíu nha'
    assert shop.turn('3 áo lụa hết bao nhiêu', bad, chat='c2')['text'].endswith('Chờ shop xíu nha')
    assert not bot_always_answers.holding_line({}, 'zalo_personal', 'c3')
    monkeypatch.setattr(chatbot_runtime.chatbot_tu_dong, 'private_escalation', lambda *a: True)
    out = shop.turn('3 áo lụa hết bao nhiêu', bad, chat='c4')
    assert not out['text'] and out['draft']  # the owner asked for silence
    monkeypatch.undo()


def test_a_chat_in_draft_mode_stays_quiet(shop, monkeypatch):
    monkeypatch.setattr(conversations, 'che_do', lambda *a: 'draft')
    out = shop.turn('3 áo lụa hết bao nhiêu', 'Dạ tổng 921.000đ ạ')
    assert out['draft'] and not out['text'] and shop.drafts


def test_the_staff_answer_kept_back_still_answers_the_customer(shop, monkeypatch):
    sent = []

    async def send(channel, account, chat, kind, text, mention=None):
        sent.append(text)
        return True, ''

    monkeypatch.setattr(chatbot_runtime, 'send_to_chat', send)
    monkeypatch.setattr(chatbot_runtime.chatbot_store, 'ap_ngoai_le', lambda cfg, meta: cfg)
    ask = dict(id=0, bot_id='b1', channel='telegram', customer_chat_id='c1', question='Còn áo lụa?', answer='Còn')
    shop.script = ['Dạ còn ạ, tổng 921.000đ']
    out = asyncio.run(chatbot_runtime._relay_staff_answer(ask))
    assert out['draft'] and len(sent) == 1 and sent[0].endswith(HOLDING)
    assert '921.000đ' in shop.drafts[-1] and shop.bells


def test_try_bot_shows_the_holding_line(shop):
    shop.script = ['Dạ tổng 921.000đ ạ']
    out = asyncio.run(chatbot_runtime.try_message('b1', '3 áo lụa hết bao nhiêu'))
    assert out['text'].endswith(HOLDING), out


def test_an_action_already_done_is_not_run_twice(shop, monkeypatch):
    monkeypatch.setattr(chatbot_runtime, '_acted', lambda *a: True)

    def owner_edits(shop):
        shop.rules = 'Luật mới.'
        return 'Dạ em đã tạo đơn'

    out = shop.turn('chốt đơn', owner_edits)
    assert len(shop.asked) == 1 and out['text'].endswith(HOLDING) and 'tạo đơn' in shop.drafts[-1]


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
