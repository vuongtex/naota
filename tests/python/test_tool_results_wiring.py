"""Connection results on their way through the real hub: who reads what, and naota_query after them.

    python tests/run.py tool_results_wiring

The parts have tests of their own (test_result_shaping, test_naota_query). Here a pretend bakery supplier
is connected to the hub, and a turn is played the way the API engines play it.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import datetime
import json
import os
import sqlite3
import tempfile
import time
from pathlib import Path
from unittest import mock

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-results-wiring-'))
STATE = Path(os.environ['NAOTA_STATE_DIR'])


# What 1.177.0 left on the owner's disk (sizes copied from its own log, the store from its schema).
def old_state():
    now = datetime.datetime.now().replace(microsecond=0).isoformat()
    shop, turn = ('shop1', 'Shop'), ('naota-turn', 'naota')
    lines = [
        (*shop, 'list_orders', 34016, 5950, 'preview'), (*shop, 'list_days', 13396, 6990, 'compact'),
        (*shop, 'get_one', 1512, 1508, 'compact'), (*shop, 'get_log', 39000, 5991, 'text_preview'),
        (*shop, 'broken', 2007, 2007, 'error'), (*shop, 'list_orders', 28300, 0, 'raw'),
        ('naota-query', 'naota_query', 'shop__list_orders', 0, 210, 'query'),
        (*turn, 'list_orders', 9000, 120, 'repeat'), (*turn, 'naota_wiki', 5000, 3100, 'compact'),
    ]
    keys = ('conn_id', 'label', 'tool', 'raw_chars', 'sent_chars', 'shape')
    text = ''.join(json.dumps({'ts': now, **dict(zip(keys, line))}) + '\n' for line in lines)
    (STATE / 'tool_result_sizes.jsonl').write_text(text, encoding='utf-8')
    db = sqlite3.connect(STATE / 'tool_results.sqlite3')
    db.execute('PRAGMA journal_mode=WAL')
    db.execute('CREATE TABLE results (ref TEXT PRIMARY KEY, scope TEXT, tool TEXT, conn_id TEXT, kind TEXT, created REAL,'
               ' expires REAL, chars INTEGER, stored_bytes INTEGER, sha256 TEXT, meta TEXT, body TEXT)')
    db.execute("INSERT INTO results VALUES ('tr_7c121cdf7b1372fb2fe3c4ba','b','t','c','json',?,?,9,9,'x','{}','enc:x')",
               (time.time(), time.time() + 80000))
    db.commit()
    db.close()


old_state()

import code_mode, config, engine, job_recipes, mcp_catalog, mcp_client, mcp_hub, mcp_store  # noqa: E401,E402
import plugins_host, result_shaping, tool_results, turn_context  # noqa: E401,E402

red = []


def check(name, good, seen=''):
    print(('ok   ' if good else 'FAIL ') + name + ('' if good else '  ' + str(seen)[:500]))
    if not good:
        red.append(name)


stats = tool_results.size_stats(7)
check('the size log of 1.177.0 adds up to what 1.177.0 showed',
      [stats[key] for key in ('calls', 'raw_chars', 'sent_chars', 'stored', 'over_cap', 'saved_pct', 'saved_tokens_est')]
      == [9, 132231, 25876, 2, 5, 80.4, 35451], stats)
check('and names the same heaviest source', stats['by_tool'][0]
      == {'source': 'Shop', 'tool': 'list_orders', 'calls': 2, 'raw_chars': 62316, 'sent_chars': 5950}, stats['by_tool'][0])


# --- A supplier with 37 deliveries on four pages ----------------------------------------------

def delivery(number, pad=60):
    return {
        'ma': number, 'ngay': '2026-11-%02d' % (1 + number % 30), 'tien': number * 1500,
        'nguoi_giao': {'ten': 'Anh %d' % (number % 5), 'xe': None}, 'ghi_chu': None, 'anh': [],
        'hang': [{'ten': name, 'sl': number % 4 + 1} for name in ('Bột', 'Bơ')[: 1 + number % 2]],
        'dia_chi': 'số %d ' % number + 'đường Hoa ' * (pad // 10),
    }


ALL = [delivery(number, 900) for number in range(37)]
LOG = ''.join('%04d nướng mẻ %s\n' % (at, 'cháy' if at == 2700 else 'tốt') for at in range(4000))
asked = []


async def supplier(tool, args):
    asked.append((tool, dict(args)))
    if tool == 'list_deliveries':
        page = int(args.get('page') or 1)
        body = {'ok': True, 'data': ALL[page * 10 - 10 : page * 10], 'page': page, 'total_pages': 4, 'total': 37}
        return 'HTTP 200 OK\n---\n' + json.dumps(body, indent=2, ensure_ascii=False)
    if tool == 'get_log':
        return LOG
    if tool == 'get_days':
        rows = [{'ngay': at, 'tien': at * 10, 'don': at} for at in range(150)]
        return json.dumps({'data': rows, 'ghi': None}, indent=4)
    return {'get_down': 'ERROR: lò hỏng'}.get(tool, '{"ok": true}')


TOOLS = ('list_deliveries', 'get_log', 'get_days', 'get_down', 'sync_now', 'create_delivery')
CONN = {'id': 'bakery1', 'connector_id': 'test-bakery', 'label': 'Bakery', 'slug': 'bakery', 'namespace': 'bakery',
        'perm': 'full', 'deny_tools': []}
CATALOG = {'id': 'test-bakery', 'name': 'Bakery', 'tool_meta': {'read': ['list_*', 'get_*'], 'write': ['create_*']}}


class Pool:
    async def call_tool(self, _spec, tool, args):
        return await supplier(tool, args or {})


async def discovered(_conns, bo_qua=None):
    spec = {'transport': 'http', 'url': 'https://bakery.test/mcp', 'headers': {}}
    listed = [{'fn': 'bakery__' + name, 'server': 'bakery', 'name': name, 'description': name, 'conn_id': CONN['id'],
               'connector_id': CONN['connector_id'], 'namespace': 'bakery', 'label': 'Bakery',
               'schema': {'type': 'object', 'properties': {'page': {'type': 'integer'}, 'loai': {'type': 'string'}}}}
              for name in TOOLS]
    return listed, {'bakery__' + name: {'spec': spec, 'tool': name, 'conn': dict(CONN)} for name in TOOLS}


settings = {'mcp': {'lazy_tools': 'off'}}
catalog_get = mcp_catalog.get
mcp_catalog.get = lambda name: CATALOG if name == CATALOG['id'] else catalog_get(name)
mcp_store.resolved = lambda enabled_only=True: [dict(CONN, transport='http', url='https://bakery.test/mcp', headers={}, env={})]
mcp_client.discover_resolved, mcp_client.pool = discovered, Pool()
mcp_hub._builtin_tools = lambda *_a, **_k: ([], {})
config.read_settings = lambda: json.loads(json.dumps(settings))
BRAIN, OTHER = tempfile.mkdtemp(prefix='brain-one-'), tempfile.mkdtemp(prefix='brain-two-')


def hub(brain=BRAIN, mode='full', **mcp):
    settings['mcp'] = {'lazy_tools': 'off', **mcp}
    mcp_hub._cache.clear()
    return asyncio.run(mcp_hub.discover_all(mode, vault_root=brain, include_plugins=False, force_refresh=True))


listed, route = hub()


def model(name, args=None, table=None):
    return asyncio.run(engine._call_tool_for_model(table or route, name, args or {}))


def query(table=None, **args):
    answer = model('naota_query', args, table)
    return answer if answer.startswith(('ERROR', '[')) else json.loads(answer)


# --- Who reads what ------------------------------------------------------------------------------

specs = {spec['fn']: spec for spec in listed}
check('a connected source brings naota_query, small enough to be listed on every turn',
      len(json.dumps(specs['naota_query'], ensure_ascii=False)) < 1550, len(json.dumps(specs['naota_query'])))
check('naota_query is a core tool that only reads', route['naota_query']['hat_nhan'] and route['naota_query']['effect'] == 'read')
plain = asyncio.run(mcp_client.call_route(route, 'bakery__list_deliveries', {}))
check('software gets the exact words of the source', plain == asyncio.run(supplier('list_deliveries', {})))
seen = model('bakery__list_deliveries')
part = json.loads(seen)
ref = part['naota_stored_result']['ref']
check('a model gets a part that the engines need not cut', len(seen) <= 8000
      and engine._clip_tool_result(seen, ten='bakery__list_deliveries') == seen and '37' in seen and 'HTTP 200' in seen, len(seen))
kept = tool_results.SHAPER.store.get(ref, BRAIN)
check('the kept copy is the exact words too', kept and kept.text == plain)
days = json.loads(model('bakery__get_days'))
check('small regular rows all arrive', len(days.get('rows') or days.get('data')) == 150, str(days)[:300])
check('errors and small answers pass untouched', model('bakery__get_down') == 'ERROR: lò hỏng'
      and model('bakery__create_delivery') == '{"ok": true}')
check('the store of 1.177.0 was replaced without trouble', (STATE / 'tool_results.sqlite3').stat().st_size > 0
      and tool_results.SHAPER.store.get('tr_7c121cdf7b1372fb2fe3c4ba', 'b') is None)

hooked = []


def with_hooks(name, call, _mode, _brain):
    async def through(args):
        answer = await call(args)
        hooked.append((name, answer))
        return answer
    return through


with mock.patch.object(plugins_host, 'has_tool_hooks', lambda vault_root=None: True), \
        mock.patch.object(plugins_host, 'wrap_with_hooks', with_hooks):
    seen = model('bakery__list_deliveries', table=hub()[1])
check('a plugin hook sees the source, the model its part', ('bakery__list_deliveries', plain) in hooked and len(seen) < len(plain))

settings['mcp'] = {'lazy_tools': 'off', 'result_shaping': False}
time.sleep(1.1)
check('switched off: the model gets the exact words', model('bakery__list_deliveries') == plain)
check('and the units beside this one see the same switch', tool_results.saving_on() is False)
settings['mcp'] = {'lazy_tools': 'off'}
time.sleep(1.1)

# --- naota_query -------------------------------------------------------------------------------------

out = query(ref=ref, sql='select count(*), sum(tien) from records')
check('SQL over a kept result', out['rows'] == [[10, sum(range(10)) * 1500]], out)
check('fields of a kept result', query(ref=ref, fields=['ma', 'nguoi_giao.ten'], limit=2)['records']
      == [{'ma': 0, 'nguoi_giao.ten': 'Anh 0'}, {'ma': 1, 'nguoi_giao.ten': 'Anh 1'}])
elsewhere = query(hub(OTHER)[1], ref=ref)
check('another brain cannot open the reference, a made-up one looks the same',
      elsewhere.startswith('ERROR') and elsewhere == query(ref='tr_' + '0' * 24), elsewhere)

asked.clear()
out = query(tool='bakery__list_deliveries', args={'loai': 'sang'}, pages=9,
            sql='select sum(tien), count(distinct ma) from records')
check('all pages become one complete dataset', out['rows'] == [[sum(row['tien'] for row in ALL), 37]]
      and out['naota_query']['source']['complete'] is True, out)
check('no page too many, other arguments on every page',
      [args.get('page') for _, args in asked] == [None, 2, 3, 4] and all(args['loai'] == 'sang' for _, args in asked), asked)
asked.clear()
out = query(ref=out['naota_query']['ref'], sql='select ten, sum(sl) from records_hang group by 1 order by 1')
want = {}
for row in ALL:
    for item in row['hang']:
        want[item['ten']] = want.get(item['ten'], 0) + item['sl']
check('the dataset answers again without the source', not asked and dict(out['rows']) == want, out)
out = query(tool='bakery__list_deliveries', pages=2, fields=['ma'])
check('too few pages: said to be incomplete', out['naota_query']['source']['complete'] is False
      and out['naota_query']['source']['reported_total'] == 37 and out['naota_query']['total_records'] == 20, out['naota_query'])
asked.clear()
refusals = [query(tool='bakery__' + name, pages=3) for name in ('sync_now', 'create_delivery')]
check('nothing but a proven read is repeated', all(text.startswith('ERROR') for text in refusals) and not asked, refusals)
check('the error of the source is passed on', query(tool='bakery__get_down') == 'ERROR: lò hỏng')
check('a long text is searched', 'nướng mẻ cháy' in query(tool='bakery__get_log', search='cháy'))
check('a read-only run may still ask', query(hub(mode='suggest')[1], tool='bakery__list_deliveries',
                                              sql='select count(*) from records')['rows'] == [[10]])

check('reads are told by the catalog, by an argument, or by the name', [
    tool_results.is_plain_read({'conn': conn, 'tool': tool}, args) for conn, tool, args in (
        (CONN, 'list_deliveries', {}), (CONN, 'sync_now', {}), (CONN, 'create_delivery', {}),
        ({'id': 'x', 'connector_id': 'nobody'}, 'get_weather', {}), ({'id': 'x', 'connector_id': 'nobody'}, 'widget', {}),
        ({'id': 'x', 'connector_id': 'nobody'}, 'get_and_delete', {}), ({}, 'get_weather', {}))]
      == [True, False, False, True, False, False, False])

# --- A recurring job remembers its reads ----------------------------------------------------------------

steps = []
bound = turn_context.bind(dict(turn_context.make('dashboard'), job='bao-cao'))
try:
    with mock.patch.object(job_recipes, 'note_call', lambda job, tool, args, ok, ref: steps.append((job, tool, ok, bool(ref)))):
        model('bakery__list_deliveries')
        model('bakery__create_delivery')
        query(ref=ref, sql='select 1 from records')
        query(ref=ref, sql='drop table records')
finally:
    turn_context.reset(bound)
check('its reads are noted with their reference, a write and a refused query are not',
      steps == [('bao-cao', 'bakery__list_deliveries', True, True), ('bao-cao', 'naota_query', True, True)], steps)

# --- Behind the tool search -----------------------------------------------------------------------------

listed, lazy = hub(lazy_tools='on', lazy_top_k=8)
names = {spec['fn'] for spec in listed}
check('naota_query stays in sight behind the tool search', 'naota_query' in names and 'bakery__get_log' not in names, names)
run = mcp_hub._LAZY_RUN
check('a tool run through the search is shaped', 'naota_stored_result' in model(run, {'name': 'bakery__list_deliveries', 'args': {}}, lazy))
view = {'pointer': '/data', 'fields': ['ma'], 'limit': 9}
cut = json.loads(model(run, {'name': 'bakery__list_deliveries', 'args': {}, 'result_view': view}, lazy))
check('a view is cut from the whole result, a status line in front of it or not', [row['ma'] for row in cut['data']] == list(range(9)), cut)
check('naota_query reaches the hidden tools', query(lazy, tool='bakery__list_deliveries', pages=4,
                                                     sql='select count(*) from records')['rows'] == [[37]])

# --- Long reports, long turns -----------------------------------------------------------------------------

report = code_mode._fit_answer(LOG, BRAIN)
check('a long report of a script is kept and shown in short', len(report) <= code_mode.ANSWER_CHARS
      and 'naota_stored_result ref=tr_' in report[:600] and '3999' in report, report[:200])
turn = [{'role': 'tool', 'tool_call_id': str(at), 'content': model('bakery__list_deliveries')} for at in range(12)]
own = json.loads(turn[0]['content'])['naota_stored_result']['ref']
check('a long turn trims old results but keeps the way back', engine._gon_ket_qua_cu(turn, 30_000) > 0
      and own in turn[0]['content'] and 'naota_query(ref=' in turn[0]['content'], turn[0]['content'][:200])

# --- The meter ---------------------------------------------------------------------------------------------

log = [json.loads(line) for line in (STATE / 'tool_result_sizes.jsonl').read_text(encoding='utf-8').splitlines()]
mine = [row for row in log if row['conn_id'] == 'bakery1']
check('pages read by naota_query itself count as not sent', any(row['shape'] == 'raw' and not row['sent_chars'] for row in mine))
check('no customer word in the log', 'Hoa' not in json.dumps(log, ensure_ascii=False))
stats = tool_results.size_stats(1)
check('the Usage page names the tool that saves most', stats['by_tool'][0]['source'] == 'Bakery'
      and stats['by_tool'][0]['tool'] == 'list_deliveries' and stats['saved_pct'] > 50 and stats['shaping_on'], stats)

# --- Size and speed -----------------------------------------------------------------------------------------

late = []


async def crowd():
    big = json.dumps({'data': [delivery(at, 900) for at in range(140)]}, indent=2)

    async def ticks():
        while True:
            before = time.perf_counter()
            await asyncio.sleep(0.005)
            late.append(time.perf_counter() - before)
    watch = asyncio.create_task(ticks())
    with result_shaping.read_by(result_shaping.AI):
        got = await asyncio.gather(*(tool_results.SHAPER.deliver(big, 'big', 'c', 'C', BRAIN) for _ in range(24)))
    watch.cancel()
    return len({one.ref for one in got} - {''})


started = time.time()
check('24 big results at once each keep a copy, and the pages of the app stay awake',
      asyncio.run(crowd()) == 24 and max(late) < 0.25 and time.time() - started < 30, (max(late), time.time() - started))

# --- The tool search itself ------------------------------------------------------------------------------------


def shelf(count, words):
    return [{'fn': 'store%d__item_%d' % (at % 30, at), 'name': 'item_%d' % at, 'namespace': 'store%d' % (at % 30),
             'label': 'Store %d' % (at % 30), 'description': 'Read item %d. ' % at + words,
             'schema': {'type': 'object', 'properties': {'p%d' % n: {'type': 'string', 'description': 'q' * 50} for n in range(10)}}}
            for at in range(count)]


wordy = {'fn': 'naota_use_skill', 'name': 'naota_use_skill', 'namespace': 'naota', 'label': 'naota', 'schema': {},
         'description': 'Load a skill: read items, store reports. ' + 'more words ' * 300}
seek = mcp_hub._lazy_tools_and_route([], {}, [wordy, *shelf(14, 'about stock ' * 150)], {}, 8)[1][mcp_hub._LAZY_SEARCH]['call']
text = asyncio.run(seek({'query': 'store item read'}))
found = json.loads(text)
check('the search puts tools made for the job before a wordy one', all('item' in tool['name'] for tool in found['tools'])
      and len(text) <= mcp_hub._SEARCH_BUDGET_CHARS * 1.5, len(text))
check('what did not fit is named, without its arguments', found['more_tools'] and all('schema' not in tool for tool in found['more_tools']))
last = found['more_tools'][-1]['name']
check('and its exact name brings them', json.loads(asyncio.run(seek({'query': last})))['tools'][0]['name'] == last)
seek = mcp_hub._lazy_tools_and_route([], {}, shelf(600, 'stock ' * 60), {}, 8)[1][mcp_hub._LAZY_SEARCH]['call']
started = time.time()
text = asyncio.run(seek({'query': 'store item_17'}))
check('600 tools are searched at once, the answer no longer', time.time() - started < 1.5
      and len(text) <= mcp_hub._SEARCH_BUDGET_CHARS * 1.5, (time.time() - started, len(text)))

if red:
    raise SystemExit('%d FAIL: %s' % (len(red), '; '.join(red)))
print('All green')
