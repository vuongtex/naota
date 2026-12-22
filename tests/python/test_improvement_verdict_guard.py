"""What the grading guard refuses in a reusable procedure, and what it must let the owner save."""

import _paths  # noqa: F401

import csv
import io
import json
import unittest

import improvement_loop as L
from improvement_verdict_guard import VERDICT_MARKERS, refuse_grader_verdicts
from test_improvement_comparison_results import dataset

GRADE = {'pass': False, 'score': 0.4, 'feedback': 'missing the fee, ' + 'x' * 1400}
TALLY = {'outcomes': {'win': 6, 'tie': 0, 'loss': 1}, 'verdict': 'helped'}
REVIEW = {'verdict': 'fail', 'findings': [], 'summary': 'The total is wrong.'}
FINDING = {'kind': 'fact', 'verdict': 'fail', 'rationale': 'no source', 'source_refs': ['a']}
CRITERION = {'id': 'shape', 'category': 'business', 'critical': True, 'verdict': 'pass'}


def row(version, passed):
    return L.Rollout(version, 't1', 1, 'answer', passed, float(passed), 'expected A', 0.0)


class VerdictGuardTests(unittest.TestCase):
    def refused(self, text, name='procedure.md'):
        with self.assertRaises(ValueError) as caught:
            refuse_grader_verdicts({name: text})
        return str(caught.exception)

    def test_every_marker_alone_is_refused_however_it_was_copied(self):
        for marker in VERDICT_MARKERS:
            copied = [marker.replace('_', mark) for mark in ('_', ' _ ', '\\_')]
            spellings = (*copied, marker.upper())
            for text in (*spellings, f'case,{marker},note', f'| case | {marker} |'):
                with self.subTest(text=text):
                    self.assertIn(marker, self.refused(text))

    def test_reports_the_graders_really_write_are_refused(self):
        """The marker list has to follow the code: rename a report field and this turns red."""
        from improvement_comparison_results import aggregate

        paired = L.paired_report([row('base', False)], [row('v1', True)])
        compared = aggregate(*dataset())
        for report in (paired, compared, compared['pilot'], compared['statistics']):
            for text in (json.dumps(report), json.dumps(report, indent=2), str(report)):
                self.refused(text)
        known = set(VERDICT_MARKERS)
        self.assertLessEqual(
            {name for name in paired if name.startswith(('base_', 'candidate_', 'dropped_'))}, known
        )
        self.assertLessEqual({'mechanical_verdict', 'required_loss_count'}, known & set(compared))

        case = L.Case('t1', 'f1', 'tuning', 'TASK', 'A')
        for passed in (True, False):
            evidence = L._tuning_evidence({'t1': case}, [row('v1', passed)], 'v1')
            self.assertIn('Case t1', self.refused('How to do it.\n\n' + evidence))
            self.refused(str({'lesson': 'x\n' + evidence}))

    def test_everyday_names_are_refused_when_they_form_a_grading_record(self):
        for record in (GRADE, TALLY, REVIEW, FINDING, CRITERION):
            for text in (
                json.dumps(record),
                json.dumps(record, indent=2, sort_keys=True),
                str(record),
                json.dumps({'note': json.dumps(record)}),
                json.dumps(record).upper().replace(':', ' :'),
            ):
                with self.subTest(text=text[:60]):
                    self.refused('Bước 1: đọc đơn.\n' + text)

    def test_yaml_and_tables_with_results_are_refused(self):
        table = io.StringIO()
        csv.writer(table).writerows(
            [['case', 'pass', 'score', 'feedback'], ['t1', 'false', '0.4', 'a, b']]
        )
        for text in (
            '- pass: false\n  score: 0.4\n  feedback: thiếu phí ship',
            'outcomes:\n  win: 3\n  tie: 1\n  loss: 0\np_value: 0.25',
            '- id: shape\n  category: business\n  critical: true\n  verdict: pass',
            '{pass: true, score: 1, feedback: ok}',
            table.getvalue(),
            '| Case | Pass | Score | Feedback |\n|---|:-:|---|---|\n| t1 | FAIL | 0.40 | thiếu phí |',
        ):
            with self.subTest(text=text):
                self.refused(text)

    def test_ordinary_business_words_are_saved(self):
        for text in (
            '',
            'Đạt 95% khách quay lại, điểm khách chấm 4,5.',
            'Pass hàng cho đại lý, shop thắng 3 thua 1, score của lead trên 80 thì gọi.',
            'verdict',
            'feedback của khách',
            'Score: trên 80 thì gọi.\nPass: chuyển cho sale.\nFeedback: hỏi khách sau 3 ngày.',
            'Verdict: nên nhập hàng hay không\nFindings: 3 ý chính\nSummary: một câu',
            'Lập bảng:\n| ten_khach | score |\n|---|---|\n| Lan | 80 |',
            '| lead | score | feedback |\n|---|---|---|\n| Lan | 80 | hay |',
            'Trả JSON {"pass": true|false, "score": 0.5, "feedback": "..."}',
            'Trường hợp 1 (pass): giao ngay. Case 2 (score 80) gọi lại.',
            'database_passport, base passing, win: 3',
            'helped, hurt, no_observed_effect, confounded, untested',
            str({'cue': 'a', 'lesson': 'b', 'evidence': 'c', 'confidence': 0.8}),
            json.dumps(
                {
                    'attribution': 'confounded',
                    'candidate_outcome': 'eligible',
                    'evidence_class': 'technical',
                    'business_proof': 'inconclusive',
                    'transfer': 'untested',
                    'business_eligibility': 'unverified',
                    'execution_status': 'rejected',
                }
            ),
        ):
            with self.subTest(text=text):
                self.assertIsNone(refuse_grader_verdicts({'procedure.md': text}))

    def test_fields_of_far_apart_records_are_not_joined(self):
        apart = '"pass": true\n' + 'chữ thường ' * 400 + '\n"score": 1\n"feedback": "ok"'
        self.assertIsNone(refuse_grader_verdicts({'procedure.md': apart}))

    def test_message_names_the_same_file_whatever_the_order(self):
        texts = {'b.md': 'base_mean', 'a.md': json.dumps(GRADE), 'c.md': 'sạch'}
        message = self.refused_files(texts)
        self.assertEqual(message, self.refused_files(dict(reversed(list(texts.items())))))
        self.assertTrue(message.startswith('a.md '), message)
        self.assertIn('pass, score, feedback', message)
        self.assertLess(len(message), 300)

    def refused_files(self, files):
        with self.assertRaises(ValueError) as caught:
            refuse_grader_verdicts(files)
        return str(caught.exception)


if __name__ == '__main__':
    unittest.main()
