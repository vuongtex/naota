"""Done, restore and delete on finished jobs, through the running app and its real stores.

    python tests/python/test_finished_marks_wiring.py

The store under test starts as a file written by release 1.176.0. No model is called.
"""

from _paths import SERVER  # noqa: F401
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

STATE = Path(tempfile.mkdtemp(prefix='naota-marks-state-'))
BRAIN = Path(tempfile.mkdtemp(prefix='naota-marks-brain-')).resolve()
os.environ['NAOTA_STATE_DIR'] = str(STATE)
(BRAIN / 'agents').mkdir()
for slug in ('mai', 'nam'):
    text = f'---\nname: {slug.title()}\nrole: Helper\n---\nYou are {slug}.\n'
    (BRAIN / 'agents' / f'{slug}.md').write_text(text, encoding='utf-8')

# What 1.176.0 left on a customer's machine: its table as created, and three marks.
OLD_TABLE = (
    'CREATE TABLE job_marks(brain TEXT NOT NULL, job_id TEXT NOT NULL, state TEXT NOT NULL, '
    'at REAL NOT NULL, PRIMARY KEY(brain, job_id))'
)
OLD_MARKS = [
    (str(BRAIN), 'kanban:old-kept', 'archived', 1798007743.762184),
    (str(BRAIN), 'run:8', 'deleted', 1798007743.787057),
    ('another brain', 'team:z', 'archived', 1798007743.7897747),
]
MARKS_FILE = STATE / 'job_marks.sqlite3'
with closing(sqlite3.connect(MARKS_FILE)) as old, old:
    old.execute(OLD_TABLE)
    old.executemany('INSERT INTO job_marks VALUES (?, ?, ?, ?)', OLD_MARKS)

import finished_marks  # noqa: E402
import job_marks  # noqa: E402
import main  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

main._TEAM_API.room.replies.launch = lambda *args, **kwargs: None  # no reply actually runs
http = TestClient(main.app, base_url='http://127.0.0.1:8080')
IN_BRAIN = {'brain': str(BRAIN)}


def send(ids, state, **extra):
    return http.post('/jobs/marks', json={**IN_BRAIN, 'ids': ids, 'state': state, **extra})


def ids(jobs):
    return [job['id'] for job in jobs]


class FinishedMarksInTheApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        made = http.post(
            '/teams',
            params=IN_BRAIN,
            json={'name': 'Shop', 'members': ['mai', 'nam'], 'leader_slug': 'mai'},
        ).json()['team']
        cls.team = made['team_id']
        cls.nam = next(m['agent_key'] for m in made['members'] if m['slug'] == 'nam')

    def finished_job(self, nonce):
        body = {'text': nonce, 'mentions': [self.nam], 'as_job': True, 'client_msg_id': nonce}
        sent = http.post(f'/teams/{self.team}/messages', params=IN_BRAIN, json=body)
        task_id = sent.json()['task_id']
        board = main.tasks_feature.store
        self.assertEqual(board.claim_team_next(self.team, 'w')['id'], task_id)
        board.team_finish(task_id, 'The report')
        return f'team:{task_id}'

    def team_tab(self):
        return http.get(f'/teams/{self.team}/queue', params=IN_BRAIN).json()

    def own_tab(self):
        return http.get('/agents/nam/jobs', params=IN_BRAIN).json()

    def badge(self):
        counts = http.get('/agents/jobs/counts', params=IN_BRAIN).json()['counts']
        return counts.get('nam', {}).get('done', 0)

    def test_marks_of_the_previous_release_are_read(self):
        marks = finished_marks.of_brain(str(BRAIN))
        self.assertEqual(marks['kanban:old-kept'], {'state': 'archived', 'at': 1798007743.762184})
        self.assertEqual(marks['run:8']['state'], 'deleted')
        self.assertNotIn('team:z', marks)

    def test_one_mark_shows_the_same_on_both_tabs_and_the_badge(self):
        job, before = self.finished_job('first'), self.badge()
        self.assertIn(job, ids(self.own_tab()['jobs']))
        self.assertEqual(send([job], 'archived').json(), {'ok': True, 'changed': 1})
        for tab, shown in ((self.team_tab(), 'finished'), (self.own_tab(), 'jobs')):
            self.assertNotIn(job, ids(tab[shown]))
            self.assertIn(job, ids(tab['archived']))
            self.assertGreater(tab['archived'][0]['archived_at'], 1.7e9)
        self.assertEqual(self.badge(), before - 1)
        send([job], '')
        self.assertIn(job, ids(self.team_tab()['finished']))
        self.assertEqual(self.badge(), before)
        send([job], 'deleted')
        for tab, shown in ((self.team_tab(), 'finished'), (self.own_tab(), 'jobs')):
            self.assertNotIn(job, ids(tab[shown]) + ids(tab['archived']))
        self.assertIsNotNone(main.tasks_feature.store.get_task(job.partition(':')[2]))

    def test_two_spellings_of_the_brain_share_their_marks(self):
        send(['kanban:spelled'], 'archived', brain=str(BRAIN) + os.sep)
        self.assertIn('kanban:spelled', finished_marks.of_brain(str(BRAIN)))
        with closing(sqlite3.connect(MARKS_FILE)) as conn:
            stored = conn.execute("SELECT brain FROM job_marks WHERE job_id = 'kanban:spelled'")
            self.assertEqual(stored.fetchall(), [(main._brain_key(str(BRAIN)),)])

    def test_clearing_a_full_team_archive_takes_one_press(self):
        many = [f'team:bulk{n}' for n in range(500)]
        self.assertEqual(send(many, 'deleted').json(), {'ok': True, 'changed': 500})

    def test_bad_requests_are_refused_with_a_reason(self):
        for body in ({'ids': []}, {'ids': 'x'}, {}, {'ids': ['x'], 'state': 'gone'}, ['x'], 'x'):
            reply = http.post('/jobs/marks', json=body)
            self.assertEqual((reply.status_code, reply.json()['ok']), (400, False), body)
            self.assertTrue(reply.json()['error'])
        self.assertEqual(http.post('/jobs/marks', content=b'{oops').status_code, 400)

    def test_zz_a_broken_store_hides_no_job(self):
        job = self.finished_job('broken')
        intact = MARKS_FILE.read_bytes()
        try:
            MARKS_FILE.write_bytes(b'not a database' * 200)
            self.assertIn(job, ids(self.team_tab()['finished']))
            self.assertIn(job, ids(self.own_tab()['jobs']))
            self.assertGreaterEqual(self.badge(), 1)
            refused = send([job], 'archived')
            self.assertEqual((refused.status_code, refused.json()['ok']), (500, False))
        finally:
            MARKS_FILE.write_bytes(intact)

    def test_nothing_is_marked_before_a_store_is_opened(self):
        opened, finished_marks._shelf[:] = list(finished_marks._shelf), []
        try:
            self.assertEqual(finished_marks.of_brain('brain'), {})
        finally:
            finished_marks._shelf[:] = opened
        self.assertIsInstance(finished_marks._shelf[0], job_marks.JobMarks)


if __name__ == '__main__':
    unittest.main()
