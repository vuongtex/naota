"""Usage page header, monthly budget and the plain-text token report.

`/usage/summary` gives the raw numbers per dimension. The routes here answer the questions people
open the page with: what did this period really cost in cash, is the plan worth its price, how
close is the five-hour cap, and how much did saving mode avoid. The same numbers feed the budget
check of the background loop and the weekly report sent to Telegram or Zalo.

Everything taken from main.py arrives through `UsagePageDeps` (see routes/__init__.py)."""

import asyncio
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from fastapi import APIRouter, Form
from fastapi.responses import JSONResponse

import config as cfgmod
import localefmt
import usage_index
import usage_parsers as up_parsers
import usage_saving


@dataclass
class UsagePageDeps:
    """Hooks from main.py, each looked up there at call time so a test swapping one still counts.

    refresh             incremental refresh of the usage index (`_usage_refresh_once`)
    estimate_savings    per-preset prompt measurement of one brain (`_uoc_tinh_tiet_kiem`)
    openrouter_credits  OpenRouter balance for the model settings, or None
    current_preset      saving preset id from the context_runtime settings
    presets             the preset table (`RUNTIME_PRESETS`)
    input_price         (USD per million input tokens, where the price came from) for a model
    main_model_name     name of the owner's main model from the model settings
    engine_view         engine block of the page for the context_runtime settings
    channel_gap         (a phone channel works, what is missing) (`_kenh_con_thieu`)
    notify_owner        `_notify_owner`, the one way Naota speaks to its owner
    """

    refresh: Callable[[], Awaitable[dict]]
    estimate_savings: Callable[[str], Awaitable[dict]]
    openrouter_credits: Callable[[dict], Awaitable[dict | None]]
    current_preset: Callable[[dict], str]
    presets: Callable[[], dict]
    input_price: Callable[[str, dict], tuple]
    main_model_name: Callable[[dict], str]
    engine_view: Callable[[dict], dict]
    channel_gap: Callable[[], tuple]
    notify_owner: Callable[..., Awaitable]


router = APIRouter()
_wired: dict = {}


def _deps() -> UsagePageDeps:
    return _wired['deps']


def register(app, deps: UsagePageDeps) -> None:
    """Mount the three routes at the spot main.py used to define them (routes/__init__.py, rule 2)."""
    _wired['deps'] = deps
    app.include_router(router)


# Measuring what a saving preset costs per turn builds the real prompt and walks the tool
# catalogue (some 20 ms). Fine once per page view, wasteful for the loop asking every 10 minutes,
# so each brain keeps its answer for TURN_COST_TTL seconds: brain -> (measured at, costs).
turn_cost_cache: dict = {}
TURN_COST_TTL = 600.0

# Last time the background loop ran the budget check, as [seconds since the epoch]. A list so the
# loop in main.py can update it in place.
last_budget_check = [0.0]


async def preset_turn_costs(brain: str = 'brain') -> dict:
    """Fixed tokens one turn costs under each saving preset; {} until something was measured."""
    key = str(brain or 'brain')
    kept = turn_cost_cache.get(key)
    if kept and time.time() - kept[0] < TURN_COST_TTL:
        return kept[1]
    try:
        estimate = await _deps().estimate_savings(key) or {}
    except Exception:  # noqa: BLE001 - the estimate only decorates the page, keep what we had
        return kept[1] if kept else {}
    per_turn = {
        preset: int((info or {}).get('token_moi_request') or 0)
        for preset, info in (estimate.get('muc') or {}).items()
    }
    # A separate running-tally price per turn, when the estimate has one, is the better number.
    per_turn.update(
        (preset, int(value or 0)) for preset, value in (estimate.get('phi_tinh_cong_don') or {}).items()
    )
    turn_cost_cache[key] = (time.time(), per_turn)
    return per_turn


def cache_savings_usd(by_model: list, prices: dict) -> float:
    """Dollars prompt caching kept in the owner's pocket over the rows of `by_model`.

    A cached read is still billed, only well under a fresh input token, and the gap is real
    money. It is priced model by model from the price table: the cheapest and the dearest models
    are some twenty times apart, so one blended rate would be fiction. "Cache hit 80%" means
    little to the person paying; this figure is in their unit.
    """
    total = 0.0
    for row in by_model or []:
        cached_tokens = int(row.get('cache_read') or 0)
        price_key = up_parsers._khoa_gia(str(row.get('key') or ''), prices) if cached_tokens > 0 else ''
        if price_key:
            rate = prices[price_key]
            per_million = float(rate.get('in') or 0) - float(rate.get('cache_read') or 0)
            total += cached_tokens * max(0.0, per_million) / 1_000_000.0
    return round(total, 4)


def plan_verdict(times: float) -> str:
    """End of the plan sentence: praise a real win, and say it when the plan costs more.

    A page that only ever flatters stops being believed."""
    if times >= 1.2:
        return localefmt.chu(f', tức gói đang lời {times:g} lần.',
                             f', so the plan is paying off {times:g} times over.')
    if times >= 0.8:
        return localefmt.chu(', tức gói đang hoà vốn so với giá API.',
                             ', so the plan is breaking even against API prices.')
    if times > 0:
        return localefmt.chu(', tức với nhịp dùng này thì gói đang đắt hơn trả theo API.',
                             ', so at this pace the plan costs more than paying per API call.')
    return '.'


def _short_count(value, steps) -> str:
    """`value` written with the first (size, pattern) step it reaches, else as a plain number."""
    count = int(value or 0)
    for size, pattern in steps:
        if count >= size:
            return pattern.format(count / size)
    return str(count)


_STEPS_VI = ((1_000_000_000, '{:.1f} tỉ'), (1_000_000, '{:.1f} triệu'), (1_000, '{:.0f} nghìn'))
_STEPS_EN = ((1_000_000_000, '{:.1f}B'), (1_000_000, '{:.1f}M'), (1_000, '{:.0f}K'))


def tokens_vi(value) -> str:
    """A token count the Vietnamese way: "1.2 triệu", "35 nghìn"."""
    return _short_count(value, _STEPS_VI)


def tokens_en(value) -> str:
    """The same count for an English screen: "1.2M", "35K"."""
    return _short_count(value, _STEPS_EN)


def headline(view: dict) -> str:
    """The whole page in plain sentences: who paid what, for what.

    A row of six equal number tiles leaves the reader to work out the meaning, and the largest
    of them (the API-priced equivalent) is not money that left the wallet, so a glance reads it
    as a bill. Sentences cannot be misread that way.
    """
    money = view.get('tien') or {}
    plan = money.get('goi') or {}
    spent = float((money.get('that') or {}).get('usd') or 0)
    worth = float((money.get('quy_doi') or {}).get('usd') or 0)
    when = view.get('ten_ky') or localefmt.chu('Kỳ này', 'This period')
    said = []
    if plan.get('so_duoc'):
        fee = plan['gia_thang_usd']
        said.append(localefmt.chu(
            f'{when} bạn trả ${fee:g} tiền gói, lượng việc đã chạy nếu tính theo giá API đáng '
            f'${worth:,.0f}',
            f'{when} you paid ${fee:g} for the plan, and the work done would be worth '
            f'${worth:,.0f} at API prices',
        ) + plan_verdict(plan.get('roi_lan') or 0))
    elif worth > 0:
        said.append(localefmt.chu(
            f'{when} lượng việc đã chạy quy theo giá API là khoảng ${worth:,.2f}.',
            f'{when} the work done comes to about ${worth:,.2f} at API prices.'))
    if spent > 0:
        said.append(localefmt.chu(f'Tiền mặt thật đã tiêu: ${spent:,.2f}.',
                                  f'Real cash spent: ${spent:,.2f}.'))
    else:
        said.append(localefmt.chu('Chưa có nhánh nào tính tiền theo token, nên tiền mặt thật là $0.',
                                  'Nothing is billed per token yet, so real cash spent is $0.'))
    avoided = (view.get('tiet_kiem') or {}).get('token')
    if avoided:
        said.append(localefmt.chu(f'Chế độ tiết kiệm đã tránh được {tokens_vi(avoided)} token.',
                                  f'Saving mode avoided {tokens_en(avoided)} tokens.'))
    return ' '.join(said)


# Period chip id -> (Vietnamese, English) label.
PERIOD_LABELS = {
    'today': ('Hôm nay', 'Today'),
    'yesterday': ('Hôm qua', 'Yesterday'),
    'this_week': ('Tuần này', 'This week'),
    'last_week': ('Tuần trước', 'Last week'),
    'this_month': ('Tháng này', 'This month'),
    'last_month': ('Tháng trước', 'Last month'),
    'last_3_months': ('3 tháng qua', 'Past 3 months'),
    'this_year': ('Năm nay', 'This year'),
}


def period_label_vi(period: str) -> str:
    return PERIOD_LABELS.get(period, ('Kỳ này', ''))[0]


def period_label_en(period: str) -> str:
    return PERIOD_LABELS.get(period, ('', 'This period'))[1]


def cash_and_equivalent(summary: dict) -> tuple:
    """(cash, equivalent) of a usage summary.

    Cash is the API-key row: there every token leaves the wallet. The equivalent prices what ran
    on flat subscriptions at API rates, which only says whether a plan earns its fee. Rows are
    keyed by provider and a repeated key keeps its last row."""
    by_key = {row['key']: row for row in summary.get('by_provider') or []}
    api_row = by_key.pop('api', None) or {}
    return float(api_row.get('cost') or 0), sum(float(row.get('cost') or 0) for row in by_key.values())


def _five_hour_window(window: dict, peak: dict, declared_cap: int) -> dict:
    """The sliding-window tile: current window, the owner's own peak and what it is measured against.

    Plan vendors meter by windows of a few hours, so "how much today" cannot warn of a block.
    With no declared cap the yardstick is the owner's peak: the highest level they reached without
    being stopped is a true lower bound of their limit, unlike any default we could invent."""
    peak_tokens = int(peak.get('tokens') or 0)
    yardstick = declared_cap or peak_tokens
    used = int(window.get('tokens') or 0)
    return {
        **window,
        'dinh': peak_tokens,
        'dinh_luc': peak.get('hour') or '',
        'tran_khai': declared_cap,
        'moc_so_sanh': yardstick,
        'ty_le': round(used / yardstick, 4) if yardstick > 0 else 0,
    }


@router.get('/usage/tong-quan', name='usage_tong_quan')
async def usage_overview(period: str = 'this_month', brain: str = 'brain', refresh: int = 0):
    """Top block of the Usage page: real cash against API-priced value, plan ceiling, savings,
    forecast.

    Deliberately apart from `/usage/summary`, which returns raw numbers per dimension for
    someone who already knows what to inspect. This one answers what people open the page to
    ask (what did this month really cost, is the plan worth it, am I near the cap) without
    making every period chip pay for a prompt measurement and two sliding-window queries.
    """
    deps = _deps()
    if refresh:
        await deps.refresh()
    try:
        summary = await asyncio.to_thread(usage_index.summary, period=period)
    except ValueError as bad_period:
        return JSONResponse({'error': str(bad_period)}, status_code=400)

    kpi = summary.get('kpi') or {}
    settings = cfgmod.read_settings()
    model_cfg = settings.get('model', {}) or {}
    runtime_cfg = settings.get('context_runtime') or {}
    first_day, last_day = (summary.get('range') or ['', ''])[:2]

    # Cash and equivalent never mix: this is the easiest place on the page to mislead. A key
    # turns tokens into cash; a subscription is paid already and its equivalent only judges it.
    cash, worth = cash_and_equivalent(summary)
    cash, worth = round(cash, 4), round(worth, 2)
    # The plan fee is monthly, so it is weighed against monthly periods only. One day of work
    # against a whole month's fee would headline "the plan loses 10x"; elsewhere we stay silent.
    fee = float(model_cfg.get('gia_goi_thang_usd') or 0)
    comparable = fee > 0 and period in ('this_month', 'last_month')
    plan = {'gia_thang_usd': fee, 'so_duoc': bool(comparable),
            'roi_lan': round(worth / fee, 1) if comparable else 0}

    try:
        balance = await deps.openrouter_credits(model_cfg)
    except Exception:  # noqa: BLE001 - no balance shown beats no page
        balance = None
    try:
        window = await asyncio.to_thread(usage_index.cua_so, 5.0)
        peak = await asyncio.to_thread(usage_index.dinh_cua_so, 5.0)
    except Exception:  # noqa: BLE001 - the window tile then reads empty
        window, peak = {}, {}
    window_tile = _five_hour_window(window, peak, int(model_cfg.get('tran_5h') or 0))

    # Savings: a reverse counterfactual, valid for any period (usage_saving).
    turn_costs = await preset_turn_costs(brain)
    preset = deps.current_preset(runtime_cfg)
    price_1m, price_from = deps.input_price(deps.main_model_name(model_cfg), model_cfg)
    turns = await asyncio.to_thread(usage_index.luot_theo_ngay, period)
    savings = usage_saving.tiet_kiem(turns, turn_costs, preset, gia_1m_usd=price_1m)
    savings['nguon_gia'] = price_from
    savings['nhan_muc'] = (deps.presets().get(preset) or {}).get('nhan') or preset

    # The cash cap is monthly, so the budget tile always reads this month whatever chip is on;
    # following the chip would print "$30 left" on Today after the month was spent.
    month_spent = await month_cash_spent()
    forecast = usage_saving.du_bao(kpi.get('tokens') or 0, cash, first_day, last_day, period)
    month_forecast = float(forecast.get('cost') or 0) if period == 'this_month' and forecast.get('co') else 0.0
    budget = usage_saving.ngan_sach(month_spent, float(model_cfg.get('ngan_sach_thang_usd') or 0),
                                    month_forecast)
    budget['tu_phanh'] = bool(model_cfg.get('tu_phanh'))
    budget['dang_phanh'] = usage_saving.dang_phanh()

    cache_usd = cache_savings_usd(summary.get('by_model') or [], up_parsers.load_prices())
    view = {
        'period': period,
        'range': summary.get('range'),
        'ten_ky': localefmt.chu(period_label_vi(period), period_label_en(period)),
        'engine': deps.engine_view(runtime_cfg),
        'tien': {'that': {'usd': cash, 'usd_thang': month_spent, 'openrouter': balance},
                 'quy_doi': {'usd': worth}, 'goi': plan},
        'ngan_sach': budget,
        'tiet_kiem': savings,
        'cua_so': window_tile,
        'cache': {'ty_le': kpi.get('cache_hit') or 0, 'token': kpi.get('cache_read') or 0,
                  'usd': cache_usd},
        'du_bao': forecast,
        'luot': {'so_luot': kpi.get('turns') or 0, 'moi_luot': kpi.get('avg_per_turn') or 0},
        'nhip_engine': await asyncio.to_thread(usage_index.nhip_engine, period),
        'bao_cao_tuan': model_cfg.get('bao_cao_tuan') or '',
        'moc': usage_saving.doc_moc(first_day, last_day),
    }
    view['cau'] = headline(view)
    return view


def form_text(value) -> str:
    """A submitted form field as stripped text.

    Calling a route function directly (tests, server code) leaves its defaults as Form(...)
    objects; those read as blank instead of having their repr stored."""
    return value.strip() if isinstance(value, str) else ''


def form_number(value, current, cast=float):
    """A non-negative number typed into a form field; blank or unreadable keeps `current`."""
    typed = form_text(value).replace(',', '')
    if not typed:
        return current
    try:
        number = cast(float(typed))
    except (TypeError, ValueError):
        return current
    return max(cast(0), number)


_WORDS_FOR_ON = ('1', 'true', 'on', 'yes', 'co', 'có')
_WORDS_FOR_NO_REPORT = ('0', 'off', 'tat', 'tắt', 'khong', 'không')


def _delivery_warnings(model_cfg: dict, new_cap: float, channel_gap) -> list:
    """What the owner should know after saving: alerts that cannot reach a phone, a brake left off.

    The weekly report and the budget alert are both delivered later on a timer. With no outside
    channel they would land nowhere and Naota would look forgetful, so saving goes ahead (the
    channel may come next) but says so."""
    notes = []
    reachable, missing = channel_gap()
    if not reachable and (model_cfg.get('bao_cao_tuan') or new_cap > 0):
        what = missing or ''
        notes.append(localefmt.chu(
            'Chưa đấu Telegram hoặc Zalo (' + (what or 'chưa bật kênh nào') + ') nên báo cáo và '
            'cảnh báo ngân sách chỉ nằm trong hòm thư trên dashboard, không tới được điện thoại.',
            'Telegram or Zalo is not connected (' + (what or 'no channel is on') + '), so reports '
            'and budget alerts stay in the dashboard inbox and cannot reach your phone.',
        ))
    if new_cap > 0 and not model_cfg.get('tu_phanh'):
        notes.append(localefmt.chu(
            'Tự phanh đang tắt, nên chạm trần Naota chỉ nhắc chứ không dừng tiêu tiền.',
            'Auto-brake is off, so when the cap is hit Naota only reminds you and does not stop '
            'spending.',
        ))
    return notes


async def apply_budget_form(plan_price='', monthly_cap='', five_hour_cap='', auto_brake='',
                            weekly_report='') -> dict:
    """Store the numbers Naota cannot find out alone and answer with what is now saved.

    Plan fee, monthly cash cap, five-hour cap, the auto-brake switch and where the weekly report
    goes. The page sends only the field just edited, so a blank field keeps its value and only an
    explicit "0" clears one; reading a missing field as zero would wipe the other four.
    """
    cfg = cfgmod.read_settings()
    model_cfg = cfg.setdefault('model', {})
    old_cap = float(model_cfg.get('ngan_sach_thang_usd') or 0)
    model_cfg['gia_goi_thang_usd'] = form_number(plan_price, float(model_cfg.get('gia_goi_thang_usd') or 0))
    model_cfg['ngan_sach_thang_usd'] = form_number(monthly_cap, old_cap)
    model_cfg['tran_5h'] = form_number(five_hour_cap, int(model_cfg.get('tran_5h') or 0), int)
    brake = form_text(auto_brake)
    if brake:
        model_cfg['tu_phanh'] = brake.lower() in _WORDS_FOR_ON
    report_to = form_text(weekly_report)
    if report_to:
        model_cfg['bao_cao_tuan'] = '' if report_to.lower() in _WORDS_FOR_NO_REPORT else report_to
    cfgmod.write_settings(cfg)

    new_cap = model_cfg['ngan_sach_thang_usd']
    if new_cap != old_cap:
        usage_saving.ghi_moc('ngan_sach', f'${new_cap:g}', f'${old_cap:g}', 'Đổi trần tiền tháng')
    notes = _delivery_warnings(model_cfg, new_cap, _deps().channel_gap)
    # Settle the brake right now rather than at the loop's next beat, quietly: a reminder the
    # moment after saving reads like a telling-off.
    await check_budget(remind=False)
    return {
        'ok': True,
        'gia_goi_thang_usd': model_cfg['gia_goi_thang_usd'],
        'ngan_sach_thang_usd': new_cap,
        'tran_5h': model_cfg['tran_5h'],
        'tu_phanh': bool(model_cfg.get('tu_phanh')),
        'bao_cao_tuan': model_cfg.get('bao_cao_tuan') or '',
        'canh_bao': notes,
        'dang_phanh': usage_saving.dang_phanh(),
    }


@router.post('/usage/ngan-sach', name='usage_ngan_sach')
async def save_budget(plan_price: str = Form('', alias='gia_goi_thang_usd'),
                      monthly_cap: str = Form('', alias='ngan_sach_thang_usd'),
                      five_hour_cap: str = Form('', alias='tran_5h'),
                      auto_brake: str = Form('', alias='tu_phanh'),
                      weekly_report: str = Form('', alias='bao_cao_tuan')):
    """Save the numbers Naota cannot learn by itself: plan price, monthly cash cap, five-hour
    cap, auto-brake, and where the weekly report goes.

    A blank field keeps its value and only an explicit "0" clears it: the page sends just the
    field that was edited, so reading a missing field as zero would wipe the others.
    """
    # The field names the page posts are the aliases above; the docstring is the API description.
    return await apply_budget_form(plan_price, monthly_cap, five_hour_cap, auto_brake, weekly_report)


@router.get('/usage/bao-cao', name='usage_bao_cao')
async def token_report(period: str = 'this_week'):
    """Plain-text token report that reads well on Telegram or Zalo (used by the weekly push)."""
    return {'text': await token_report_text(period)}


async def month_cash_spent() -> float:
    """This month's cash on the API-key path; 0 when it cannot be read, never an error."""
    try:
        summary = await asyncio.to_thread(usage_index.summary, period='this_month')
    except Exception:  # noqa: BLE001 - a budget check must not stop on a usage hiccup
        return 0.0
    for row in summary.get('by_provider') or []:
        if row.get('key') == 'api':
            return round(float(row.get('cost') or 0), 4)
    return 0.0


def _budget_message(state: dict, spent: float, cap: float, braking: bool) -> str:
    """The reminder text for a budget level: nearly used up, or gone."""
    if state['muc_do'] != 'het':
        return (f"Ngân sách API tháng này đã dùng {state['ty_le'] * 100:.0f}%: "
                f"${spent:.2f} trên trần ${cap:.2f}. Còn ${state['con']:.2f}.")
    if braking:
        after = 'Naota đã tự chuyển việc nền sang đường không tốn tiền.'
    else:
        after = 'Tự phanh đang tắt nên việc nền vẫn tiêu tiền như thường.'
    return f'Ngân sách API tháng này đã hết: tiêu ${spent:.2f} trên trần ${cap:.2f}.\n' + after


async def check_budget(remind: bool = True) -> dict:
    """Weigh this month's cash against the owner's cap, set or lift the brake, remind once.

    The background loop calls it every 10 minutes and the budget form right after a save, the
    latter with remind=False. A level is announced once a month, its mark kept in the milestone
    log: an alert repeated every 10 minutes teaches people to mute it, and then the overrun that
    matters goes unseen.
    """
    model_cfg = cfgmod.read_settings().get('model', {}) or {}
    cap = float(model_cfg.get('ngan_sach_thang_usd') or 0)
    if cap <= 0:
        usage_saving.dat_phanh(False, '')
        return {'co': False}
    spent = await month_cash_spent()
    state = usage_saving.ngan_sach(spent, cap)
    level = state.get('muc_do')
    braking = bool(model_cfg.get('tu_phanh')) and level == 'het'
    usage_saving.dat_phanh(braking, f'đã tiêu ${spent:.2f} trên trần ${cap:.2f} tháng này' if braking else '')
    mark = f'{level}'
    if not remind or level not in ('sap_het', 'het') or usage_saving.da_nhac_chua(mark):
        return state
    usage_saving.ghi_moc('ngan_sach', mark, '', f'Nhắc ngân sách: {mark}')
    try:
        # kind="system": Naota speaking on its own, answering nobody. inbox.py has a label for
        # exactly this case, and the label tells the reader where the card came from.
        await _deps().notify_owner(
            "", _budget_message(state, spent, cap, braking), kind="system", source="cost",
            level='urgent' if level == 'het' else 'important',
        )
    except Exception:  # noqa: BLE001 - one failed alert must not break the loop that sends it
        pass
    return state


async def weekly_report_if_due() -> bool:
    """Monday from 8 o'clock, send last week's token report to whoever asked for one (off by default).

    Pushed, not left for a page visit: "last week cost twice as much because of one loop" is
    exactly what nobody goes looking for. The sent mark is kept per ISO week in the milestone
    log, so restarting on a Monday morning does not send it again.
    """
    model_cfg = cfgmod.read_settings().get('model', {}) or {}
    target = str(model_cfg.get('bao_cao_tuan') or '').strip()
    now = localefmt.now()
    if not target or now.weekday() != 0 or now.hour < 8:
        return False
    year, week = now.isocalendar()[:2]
    mark = f'tuan-{year}-{week}'
    if usage_saving.da_nhac_chua(mark, now):
        return False
    usage_saving.ghi_moc('ngan_sach', mark, '', 'Đã gửi báo cáo token tuần')
    try:
        # A report about the whole account, tied to no brain: kind system, so the bell and the
        # owner's Telegram.
        await _deps().notify_owner('' if target == 'auto' else target,
                                   await token_report_text('last_week'),
                                   kind='system', source='cost', level='info')
    except Exception as failure:  # noqa: BLE001 - the background loop must outlive a failed send
        print(f'[bao cao tuan] {type(failure).__name__}: {failure}', file=sys.stderr)
    return True


def _top_consumer_lines(summary: dict) -> list:
    """The biggest model and the biggest place, then the share of background work."""
    out = []
    for label, rows in (('Model ngốn nhất', summary.get('by_model')),
                        ('Nơi ngốn nhất', summary.get('by_project'))):
        if rows:
            out.append(f"{label}: {rows[0]['key']} ({tokens_vi(rows[0]['tokens'])}).")
    total = (summary.get('kpi') or {}).get('tokens')
    background = next((row['tokens'] for row in summary.get('by_activity') or []
                       if row['key'] == 'background'), 0)
    if background and total:
        out.append(f'Việc chạy nền chiếm {background / total * 100:.0f}% token.')
    return out


async def token_report_text(period: str = 'this_week') -> str:
    """The token report as spoken lines for channels that show text only (Telegram, Zalo).

    No tables and hardly any markup: the other side is one column of text. Only what someone can
    act on: real cash, the biggest consumers, anything out of the ordinary.
    """
    try:
        summary = await asyncio.to_thread(usage_index.summary, period=period)
    except Exception as failure:  # noqa: BLE001
        return f'Chưa dựng được báo cáo token: {type(failure).__name__}.'
    kpi = summary.get('kpi') or {}
    model_cfg = cfgmod.read_settings().get('model', {}) or {}
    cash, worth = cash_and_equivalent(summary)

    lines = [f'BÁO CÁO TOKEN - {period_label_vi(period).lower()}',
             f"Tổng {tokens_vi(kpi.get('tokens'))} token qua {kpi.get('turns') or 0} lượt."]
    change = kpi.get('delta_pct')
    if change is not None:
        lines.append(f"So kỳ trước {'tăng' if change >= 0 else 'giảm'} {abs(change):.0f}%.")
    money_line = f'Tiền mặt thật: ${cash:,.2f}.'
    if worth > 0:
        money_line += f' Quy theo giá API thì phần gói thuê bao đáng ${worth:,.0f}.'
    lines.append(money_line)
    cap = float(model_cfg.get('ngan_sach_thang_usd') or 0)
    if cap > 0:
        lines.append(f'Ngân sách tháng: đã dùng ${await month_cash_spent():,.2f} trên ${cap:,.2f}.')

    turn_costs = await preset_turn_costs('brain')
    preset = _deps().current_preset(cfgmod.read_settings().get('context_runtime') or {})
    turns = await asyncio.to_thread(usage_index.luot_theo_ngay, period)
    saved = usage_saving.tiet_kiem(turns, turn_costs, preset)
    if saved.get('token'):
        lines.append(f"Chế độ tiết kiệm tránh được {tokens_vi(saved['token'])} token "
                     f"({saved.get('phan_tram') or 0}% mỗi lượt).")
    lines += _top_consumer_lines(summary)

    try:
        hints = await asyncio.to_thread(usage_index.insights, period=period)
    except Exception:  # noqa: BLE001 - the report goes out without its two hints
        hints = []
    lines += [f"- {hint.get('title')}: {hint.get('detail')}" for hint in (hints or [])[:2]]
    return '\n'.join(lines)
