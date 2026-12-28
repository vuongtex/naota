"""Labels put on or taken off in the Zalo app show as inbox tags. The way back is LOCKED.

Writing replaces the customer's whole label set on Zalo and has never been tried on a real account,
so it runs only with NAOTA_ZALO_LABEL_WRITE=1. While locked nothing is written and nothing waits to
be: a tag clicked in the inbox stays as the owner clicked it, whatever Zalo says later.

A Zalo label and an inbox tag of the same name are paired per account, by the label's id once found
(`sync_state` key `zalo_labels:<account>`). `zalo_label_links` remembers, per conversation and tag:

  seen    Zalo carried the label at the last read. Gone from Zalo now: the tag comes off here.
  add     the owner put the tag on here and Zalo does not have it yet.
  remove  the owner took the tag off here and Zalo still has it.
  here    the owner put the tag on while writing is locked: reading Zalo never takes it off.
  away    the owner took it off while writing is locked: reading Zalo does not put it back, until
          the label has left Zalo once.

A tag without a row was never on Zalo, so reading Zalo never takes it off: tags from before this
module, and tags with no label of that name, stay as they were.

Reading uses the `zalo_get_labels` tool. naota-zalo has no tool for WRITING, only its command line
`label update`, which replaces the account's whole label set. So a write reads the set right before,
changes nothing but the clicked chats, and hands every other field back as it came. A write that
fails keeps its rows and is tried again after a later read.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys

import conversations

CHANNEL = 'zalo_personal'
WRITE_TO_ZALO = os.environ.get('NAOTA_ZALO_LABEL_WRITE', '').strip() == '1'
GATHER_S = 1.0  # clicks this close together go to Zalo in one write
RETRY_S = 600  # rest after a failed write
# The label set travels as ONE command-line argument: Windows takes 32,767 characters for the whole
# command, Linux 128 KiB for a single argument.
MAX_ARGUMENT = 30_000 if os.name == 'nt' else 120_000

_writes: dict[str, int] = {}  # account -> writes sent, so a read that overlapped one is dropped
_tasks: dict[str, asyncio.Task] = {}
_clicked_again: set[str] = set()
_rest_until: dict[str, float] = {}


def writes(account: str) -> int:
    return _writes.get(account, 0)


def _say(account: str, text: str) -> None:
    print(f'[zalo-labels {account}] {text}', file=sys.stderr)


def _title(name) -> str:
    return ' '.join(str(name or '').split())[:60]


def _key(label: dict, title: str) -> str:
    return str(label['id']) if label.get('id') is not None else f'name:{title}'


def _load_pairs(db, account: str) -> dict:
    """{label key: {'name': name on Zalo, 'tag': inbox tag id}}"""
    row = db.execute('SELECT value FROM sync_state WHERE key=?', (f'zalo_labels:{account}',))
    found = row.fetchone()
    try:
        pairs = json.loads(found['value']) if found else {}
    except ValueError:
        pairs = {}
    return pairs if isinstance(pairs, dict) else {}


def _tag_for(entry: dict | None, title: str, tags: dict[int, str]) -> int:
    """The inbox tag of one label, created when the label is new; 0 when there is none."""
    known = entry is not None and entry['name'] == title
    if known and entry['tag'] in tags:
        return entry['tag']  # still the pair, even if the owner renamed the tag here
    wanted = conversations._tag_name(title).casefold()
    for tag_id, name in tags.items():
        if name.casefold() == wanted:
            return tag_id
    if known:
        return 0  # the owner deleted this tag here: do not bring it back
    created, _why = conversations.create_tag(title)
    if not created:
        return 0
    tags[created['id']] = created['name']
    return created['id']


def absorb(account: str, labels: list) -> None:
    """Bring the inbox tags of one account in line with a fresh reading of its Zalo labels."""
    with conversations._session() as db:
        pairs = _load_pairs(db, account)
        rows = [(lab, _title(lab.get('name'))) for lab in labels if isinstance(lab, dict)]
        rows = [(lab, title) for lab, title in rows if title]
        if not rows:
            return  # an empty answer is more likely a hiccup than an owner deleting every label
        tags = {tag['id']: tag['name'] for tag in conversations.list_tags()}
        fresh: dict[str, dict] = {}
        on_zalo: set[tuple[str, int]] = set()
        for label, title in rows:
            key = _key(label, title)
            tag_id = _tag_for(pairs.get(key), title, tags)
            if not tag_id:
                if key in pairs:
                    fresh[key] = {**pairs[key], 'name': title}
                continue
            fresh[key] = {'name': title, 'tag': tag_id}
            for chat in label.get('threads') or []:
                if isinstance(chat, dict):
                    on_zalo.add((str(chat.get('threadId') or '').strip(), tag_id))
        with conversations._write_txn(db):
            if fresh != pairs:
                conversations._set_mark(db, f'zalo_labels:{account}', fresh)
            _merge(db, account, on_zalo)
            db.commit()


def _merge(db, account: str, on_zalo: set) -> None:
    owner = (conversations._tai_khoan_id(CHANNEL, account),)
    chats = {
        row['external_chat_id']: row['id']
        for row in db.execute(
            'SELECT id, external_chat_id FROM conversations WHERE channel_account_id=?', owner
        )
    }
    wanted = {(chats[chat], tag_id) for chat, tag_id in on_zalo if chat in chats}
    states = {
        (row['conversation_id'], row['tag_id']): row['state']
        for row in db.execute(
            'SELECT l.* FROM zalo_label_links l JOIN conversations c ON c.id=l.conversation_id'
            ' WHERE c.channel_account_id=?',
            owner,
        )
    }
    if not WRITE_TO_ZALO:  # clicks left waiting from a time writing was on
        kept = {'add': 'here', 'remove': 'away'}
        for pair, state in states.items():
            if state in kept:
                states[pair] = kept[state]
                _set_state(db, pair, kept[state])
    for pair in wanted - states.keys():
        added = db.execute(
            'INSERT OR IGNORE INTO conversation_tags(conversation_id, tag_id, created_at)'
            ' VALUES(?, ?, ?)',
            (*pair, conversations._now()),
        ).rowcount
        # Already there: the owner's own tag, which stays while the inbox cannot answer Zalo.
        _set_state(db, pair, 'seen' if added or WRITE_TO_ZALO else 'here')
    for pair, state in states.items():
        if pair in wanted:
            if state == 'add':
                _set_state(db, pair, 'seen')
        elif state not in ('add', 'here'):
            if state == 'seen':
                db.execute(
                    'DELETE FROM conversation_tags WHERE conversation_id=? AND tag_id=?', pair
                )
            _set_state(db, pair, '')


def _set_state(db, pair: tuple[int, int], state: str) -> None:
    if state:
        db.execute(
            'INSERT OR REPLACE INTO zalo_label_links(conversation_id, tag_id, state)'
            ' VALUES(?, ?, ?)',
            (*pair, state),
        )
    else:
        db.execute('DELETE FROM zalo_label_links WHERE conversation_id=? AND tag_id=?', pair)


async def labels_read(account: str, labels) -> None:
    """A fresh reading arrived: update the tags, then retry writes left over. Never raises."""
    try:
        await asyncio.to_thread(absorb, account, labels if isinstance(labels, list) else [])
        if WRITE_TO_ZALO and await asyncio.to_thread(_waiting, account):
            _write_soon(account)
    except Exception as exc:  # noqa: BLE001 - a reply to a customer must not depend on tags
        _say(account, f'updating the inbox tags failed: {type(exc).__name__}: {exc}')


def inbox_open() -> None:
    """The inbox list was asked for: look at Zalo again so labels changed there show up. Never
    raises, never waits."""
    try:
        import zalo_personal_channel

        zalo_personal_channel.refresh_labels_soon()
    except Exception as exc:  # noqa: BLE001 - the list must open whatever Zalo does
        _say('', f'refresh not started: {type(exc).__name__}: {exc}')


# ---- a tag clicked in the inbox ----


def tag_clicked(conversation_id: int, tag_id: int, on: bool) -> None:
    """The owner put a tag on a chat or took it off. When the chat is a personal Zalo one and the
    tag is one of that account's labels, remember it, and pass it on to Zalo if writing is on. Call
    it on the event loop. Never raises."""
    try:
        account = _note_click(int(conversation_id), int(tag_id), on)
        if account and WRITE_TO_ZALO:
            _rest_until.pop(account, None)
            _write_soon(account)
    except Exception as exc:  # noqa: BLE001 - the tag itself is already saved
        _say('', f'click not noted: {type(exc).__name__}: {exc}')


def _note_click(chat: int, tag_id: int, on: bool) -> str:
    with conversations._session() as db:
        row = db.execute(
            'SELECT channel_account_id FROM conversations WHERE id=?', (chat,)
        ).fetchone()
        channel, _colon, account = str(row['channel_account_id'] if row else '').partition(':')
        if channel != CHANNEL:
            return ''
        if tag_id not in {pair['tag'] for pair in _load_pairs(db, account).values()}:
            return ''
        states = ('add', 'remove') if WRITE_TO_ZALO else ('here', 'away')
        _set_state(db, (chat, tag_id), states[0] if on else states[1])
        db.commit()
    return account


def _waiting(account: str, chat: str = '') -> list[dict]:
    """Clicks Zalo does not have yet: [{conversation_id, tag_id, state, chat, chat_type}]."""
    sql = (
        'SELECT l.*, c.external_chat_id AS chat, c.chat_type FROM zalo_label_links l'
        ' JOIN conversations c ON c.id=l.conversation_id JOIN inbox_tags t ON t.id=l.tag_id'
        " WHERE c.channel_account_id=? AND l.state IN ('add', 'remove')"
    )
    values = [conversations._tai_khoan_id(CHANNEL, account)]
    if chat:
        sql, values = sql + ' AND c.external_chat_id=?', [*values, chat]
    with conversations._session() as db:
        return [dict(row) for row in db.execute(sql, values)]


def with_clicks(account: str, chat: str, names: list[str]) -> list[str]:
    """`names`, the Zalo labels of a chat, corrected by clicks still on their way to Zalo."""
    try:
        clicks = _waiting(account, chat) if chat and WRITE_TO_ZALO else []
        if not clicks:
            return names
        with conversations._session() as db:
            pairs = _load_pairs(db, account).values()
        for click in clicks:
            mine = [pair['name'] for pair in pairs if pair['tag'] == click['tag_id']]
            names = [name for name in names if name not in mine]
            names += mine[:1] if click['state'] == 'add' else []
    except Exception as exc:  # noqa: BLE001 - the bot then goes by what Zalo says
        _say(account, f'reading clicks failed: {type(exc).__name__}: {exc}')
    return names


def tags_of_chat(account: str, chat: str) -> list[str]:
    """Names of the inbox tags on one personal Zalo chat, which count for "stay out of chats
    labelled ..." beside the Zalo labels. Never raises."""
    try:
        with conversations._session() as db:
            row = db.execute(
                'SELECT id FROM conversations WHERE channel_account_id=? AND external_chat_id=?',
                (conversations._tai_khoan_id(CHANNEL, account), chat),
            ).fetchone()
        found = conversations.conversation_tags([row['id']]) if row else {}
        return [tag['name'] for tags in found.values() for tag in tags]
    except Exception as exc:  # noqa: BLE001 - the bot then goes by the Zalo labels alone
        _say(account, f'reading the inbox tags failed: {type(exc).__name__}: {exc}')
        return []


# ---- writing to Zalo ----


def _write_soon(account: str) -> None:
    if not WRITE_TO_ZALO:
        return
    running = _tasks.get(account)
    if running is not None and not running.done():
        _clicked_again.add(account)
    elif conversations._now() >= _rest_until.get(account, 0):
        _tasks[account] = asyncio.get_running_loop().create_task(_write_all(account))


async def _write_all(account: str) -> None:
    while True:
        await asyncio.sleep(GATHER_S)
        _clicked_again.discard(account)
        try:
            problem = await write_once(account)
        except Exception as exc:  # noqa: BLE001 - runs alone, nobody else would hear of it
            problem = f'{type(exc).__name__}: {exc}'
        if problem:
            _rest_until[account] = conversations._now() + RETRY_S
            _say(account, f'writing labels to Zalo failed, will retry: {problem[:300]}')
        if account not in _clicked_again:
            return


def _apply(label_set: list[dict], clicks: list[dict], pairs: dict) -> bool:
    """Put the clicks into the raw label set, touching only `conversations` of the labels named.
    True when anything changed."""
    changed = False
    for click in clicks:
        member = ('g' if click['chat_type'] == 'group' else '') + click['chat']
        mine = [
            label
            for label in label_set
            if pairs.get(_key(label, _title(label.get('text'))), {}).get('tag') == click['tag_id']
        ]
        holding = [lab for lab in mine if member in map(str, lab.get('conversations') or [])]
        if click['state'] == 'add' and mine and not holding:
            mine[0]['conversations'] = [*(mine[0].get('conversations') or []), member]
            changed = True
        elif click['state'] == 'remove':
            for label in holding:
                label['conversations'] = [c for c in label['conversations'] if str(c) != member]
                changed = True
    return changed


def _too_long(text: str) -> bool:
    size = len(subprocess.list2cmdline([text])) if os.name == 'nt' else len(text.encode('utf-8'))
    return size > MAX_ARGUMENT


async def write_once(account: str) -> str:
    """Send every waiting click of one account to Zalo. Returns '' or why it did not work."""
    import zalo_cli
    import zalo_personal_channel as zalo

    clicks = await asyncio.to_thread(_waiting, account) if WRITE_TO_ZALO else []
    if not clicks:
        return ''
    session = {'home': zalo_cli.home_of(zalo.ket_noi_theo_id(account))}
    ok, current, why = await zalo_cli.run_cli(session, ['label', 'list'])
    if not ok:
        return why
    label_set = current.get('labelData') if isinstance(current, dict) else None
    if (
        not isinstance(label_set, list)
        or not all(isinstance(label, dict) for label in label_set)
        or current.get('version') is None
    ):
        return 'the label list has an unknown shape'
    with conversations._session() as db:
        pairs = _load_pairs(db, account)
    if _apply(label_set, clicks, pairs):
        body = json.dumps(
            {'labelData': label_set, 'version': current['version']},
            ensure_ascii=False,
            separators=(',', ':'),
        )
        if _too_long(body):
            return 'the label set is too long for one command'
        _writes[account] = writes(account) + 1
        ok, saved, why = await zalo_cli.run_cli(session, ['label', 'update'], [body])
        if not ok:
            return why
        label_set = saved.get('labelData') if isinstance(saved, dict) else None
        if not isinstance(label_set, list) or _apply(label_set, clicks, pairs):
            return 'Zalo answered without the change'
    _writes[account] = writes(account) + 1
    await asyncio.to_thread(_settle, clicks)
    _remember(zalo, account, label_set)
    return ''


def _settle(clicks: list[dict]) -> None:
    """Zalo has these clicks now. One clicked again meanwhile keeps its newer state."""
    with conversations._session() as db:
        for click in clicks:
            db.execute(
                "UPDATE zalo_label_links SET state=CASE state WHEN 'add' THEN 'seen' ELSE '' END"
                ' WHERE conversation_id=? AND tag_id=? AND state=?',
                (click['conversation_id'], click['tag_id'], click['state']),
            )
        db.execute("DELETE FROM zalo_label_links WHERE state=''")
        db.commit()


def _remember(zalo, account: str, label_set: list[dict]) -> None:
    """Let the bot's label cache hold what was just written, and make its next reading fresh."""
    labels = []
    for label in label_set:
        members = [str(member) for member in label.get('conversations') or []]
        threads = [{'threadId': m[1:] if m.startswith('g') else m} for m in members]
        labels.append({'id': label.get('id'), 'name': label.get('text'), 'threads': threads})
    entry = zalo._label_map({'labels': labels})
    zalo._LABELS[account] = {**entry, 'at': conversations._now(), 'ok': True, 'wrote': True}
