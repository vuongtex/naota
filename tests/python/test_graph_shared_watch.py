"""Every graph socket opened on the same folder shares a single OS file watcher.

    python tests/run.py graph_shared_watch      (no network)

Why: /health/loop kept pointing at graph.py _fs_watcher, four times in a row, for up to 2.74 s.
watchfiles creates its RustNotify with the GIL held, so even creating it on a helper thread stalled
the event loop, and each graph tab and each reconnect created another one. Now the first socket
creates the watcher, the next ones join it, and it stays alive for a while after the last one leaves.

Covered here: two sockets share one watcher and both see the change; a socket that comes back after
everyone left joins the watcher that is still lingering; once the linger is over the watcher stops
and the next socket creates a fresh one; a folder nested in another folder gets watched only once.
"""

import _paths
import json
import os
import queue
import sys
import tempfile
import threading
import time

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-sharedwatch-')
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

failed_labels = []


def expect(label, passed, detail=''):
    note = f'  [{detail}]' if detail and not passed else ''
    print(('ok   ' if passed else 'FAIL ') + label + note)
    if not passed:
        failed_labels.append(label)


# main reads NAOTA_STATE_DIR while it imports, so these come after the variable is set.
import main  # noqa: E402
import watchfiles  # noqa: E402
from routes import graph as graph_routes  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

SETTLE_S = 0.3
LOCAL_HOST = {'host': '127.0.0.1'}


def check_root_dedup():
    outer = tempfile.mkdtemp(prefix='naota-sharedwatch-roots-')
    nested = os.path.join(outer, 'inner')
    # Starts with the same characters as `outer` but is a separate folder, so it has to be kept.
    lookalike = outer + ' b'
    os.makedirs(nested)
    os.makedirs(lookalike)
    candidates = [
        nested,
        outer,
        lookalike,
        os.path.join(outer, 'missing'),
        '',
        None,
        outer + os.sep,
    ]
    roots = graph_routes._watch_roots(candidates)
    expect(
        'a nested root is dropped, a same-prefix sibling stays, and missing roots are ignored',
        roots == [os.path.normpath(outer), os.path.normpath(lookalike)],
        roots,
    )


class FakeWatch:
    """Replaces watchfiles.watch: records each build, yields the paths it is fed, stops on request."""

    def __init__(self):
        self.builds = []
        self.feed = queue.Queue()
        self.finished = threading.Event()

    def _next_path(self):
        try:
            return self.feed.get(timeout=0.05)
        except queue.Empty:
            return None

    def __call__(self, *paths, stop_event=None, watch_filter=None, **kw):
        self.builds.append(paths)
        try:
            while not stop_event.is_set():
                path = self._next_path()
                if path is not None:
                    yield {(watchfiles.Change.added, path)}
        finally:
            self.finished.set()


def receive_json(socket, timeout=10):
    """receive_text blocks forever when nothing arrives, so read on a thread and wait with a limit."""
    inbox = queue.Queue(maxsize=1)
    threading.Thread(target=lambda: inbox.put(socket.receive_text()), daemon=True).start()
    return json.loads(inbox.get(timeout=timeout))


def node_id(message):
    return message.get('node', {}).get('id')


def wait_for(event, attempts=60, interval=0.05):
    for _ in range(attempts):
        if event.is_set():
            return
        time.sleep(interval)


def set_linger(seconds):
    graph_routes._WATCH_LINGER_S = seconds


def run_checks():
    check_root_dedup()

    vault = tempfile.mkdtemp(prefix='naota-sharedwatch-vault-')
    table_key = os.path.normpath(vault)
    fake = FakeWatch()
    watchfiles.watch = fake
    main.cfgmod.gate_active = lambda: False
    http = TestClient(main.app)

    def connect():
        return http.websocket_connect(f'/ws/graph?path={vault}', headers=LOCAL_HOST)

    def add_note(name):
        """Write a note into the vault, then let the fake watcher report it."""
        path = os.path.join(vault, name)
        with open(path, 'w', encoding='utf-8') as handle:
            handle.write('note ' + name)
        fake.feed.put(path)

    def build_count():
        return len(fake.builds)

    def shared_keys():
        return graph_routes._shared_watches

    with connect() as first, connect() as second:
        time.sleep(SETTLE_S)
        count = build_count()
        expect('one folder with two graph sockets builds a SINGLE watcher', count == 1, count)
        add_note('first.md')
        seen_first, seen_second = receive_json(first), receive_json(second)
        expect(
            'the change reaches both sockets',
            node_id(seen_first) == 'first' and node_id(seen_second) == 'first',
            (seen_first, seen_second),
        )
    time.sleep(SETTLE_S)
    expect(
        'after the last socket closes the watcher lingers on',
        not fake.finished.is_set() and table_key in shared_keys(),
    )

    with connect() as returning:
        time.sleep(SETTLE_S)
        count = build_count()
        expect(
            'a returning socket attaches to the lingering watcher without a rebuild',
            count == 1,
            count,
        )
        add_note('second.md')
        message = receive_json(returning)
        expect('the returning socket receives changes', node_id(message) == 'second', message)
        set_linger(0)
    wait_for(fake.finished)
    expect('when the linger time is up the watcher stops', fake.finished.is_set())
    time.sleep(0.2)
    expect(
        'a watcher that stopped is removed from the shared table',
        table_key not in shared_keys(),
        list(shared_keys()),
    )

    set_linger(900)
    with connect() as fresh:
        time.sleep(SETTLE_S)
        count = build_count()
        expect('once stopped, the following socket builds a new watcher', count == 2, count)
        add_note('third.md')
        message = receive_json(fresh)
        expect('the new watcher passes changes on', node_id(message) == 'third', message)

    graph_source = (_paths.ROOT / 'server' / 'routes' / 'graph.py').read_text(encoding='utf-8')
    expect(
        'ws_graph stopped building one watcher per socket',
        '_watch_join(roots, loop, queue)' in graph_source
        and 'watch(*live' not in graph_source
        and 'async def _fs_watcher' not in graph_source,
    )


run_checks()
print()
summary = 'OK - test_graph_shared_watch: all pass'
if failed_labels:
    summary = f'FAIL {len(failed_labels)}: ' + ', '.join(failed_labels)
print(summary)
for stream in (sys.stdout, sys.stderr):
    stream.flush()
# os._exit skips atexit handlers, so the private temp folders are removed by hand first.
_paths.don_thu_muc_tam()
os._exit(1 if failed_labels else 0)
