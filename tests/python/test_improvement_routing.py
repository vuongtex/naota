"""Milestone 4 routing checks.

Two pieces are covered: the patcher that rewrites nothing but the `description:` line of a skill,
and the evaluator that answers "which skill would the main chat load for this request" by asking
skill_finder the very same question.
"""

import unittest

import _paths  # noqa: F401  (puts server/ on sys.path)
import improvement_routing as routing

SKILL = (
    b'---\nname: Bao cao doi soat\ndescription: Lap bao cao tong hop\ngroup: Finance\n---\n'
    b'# Body\nReconcile rows.\n'
)
NEW_DESCRIPTION = 'Doi soat bang so lieu'
EMAIL_QUERY = 'viet email cho khach hang'
BASE_DESCRIPTIONS = {
    'bao-cao': 'Lap bao cao tong hop',
    'viet-email': 'Soan thu gui khach hang',
    'lich-hop': 'Xep lich hop voi doi tac',
}


def skill_manifests(**overrides):
    """Three skills in group Chung; keyword arguments replace a slug's description."""
    descriptions = {**BASE_DESCRIPTIONS, **overrides}
    return [
        {'slug': slug, 'name': slug, 'description': description, 'group': 'Chung'}
        for slug, description in descriptions.items()
    ]


def make_case(query, expected, kind):
    return {'query': query, 'expected': expected, 'kind': kind}


class PatchDescriptionTests(unittest.TestCase):
    def test_only_the_description_value_changes(self):
        result = routing.patch_description(SKILL, 'Doi soat ma hang va so tien giua hai bang')
        self.assertTrue(
            result.startswith(b'---\nname: Bao cao doi soat\ndescription: "Doi soat ma hang')
        )
        self.assertTrue(result.endswith(b'group: Finance\n---\n# Body\nReconcile rows.\n'))

    def test_crlf_files_keep_their_line_endings(self):
        crlf_skill = SKILL.replace(b'\n', b'\r\n')
        result = routing.patch_description(crlf_skill, NEW_DESCRIPTION)
        # Strip every CRLF pair: a lone LF surviving that means a line ending was rewritten.
        self.assertNotIn(b'\n', result.replace(b'\r\n', b''))
        self.assertTrue(result.endswith(b'# Body\r\nReconcile rows.\r\n'))

    def test_refuses_what_it_cannot_edit_safely(self):
        files_it_must_not_touch = {
            'missing': b'---\nname: x\n---\nBody\n',
            'block': b'---\nname: x\ndescription: |\n  long text\n---\nBody\n',
            'continued': b'---\nname: x\ndescription: first\n  second line\n---\nBody\n',
            'twice': b'---\ndescription: a\ndescription: b\n---\nBody\n',
            'no-frontmatter': b'Body only\n',
        }
        for label, content in files_it_must_not_touch.items():
            with self.subTest(name=label):
                with self.assertRaises(ValueError):
                    routing.patch_description(content, NEW_DESCRIPTION)
        # Blank, 1,025 characters (the cap is 1,024), and a trigger phrase posing as a description.
        rejected_values = ('', 'x' * 1025, 'Kích hoạt khi người dùng muốn báo cáo')
        for value in rejected_values:
            with self.subTest(bad=value[:20]):
                with self.assertRaises(ValueError):
                    routing.patch_description(SKILL, value)


class RoutingEvaluatorTests(unittest.TestCase):
    def test_route_matches_lazy_router_decisions(self):
        self.assertEqual(routing.route(EMAIL_QUERY, skill_manifests())['slug'], 'viet-email')
        weather = routing.route('thoi tiet hom nay the nao', skill_manifests())
        self.assertEqual(weather['action'], 'none')

    def test_route_is_the_main_chat_decision_of_skill_finder(self):
        import skill_finder

        finder_index = skill_finder.index_from_manifests(skill_manifests())
        for query in (EMAIL_QUERY, 'doi soat cong no khach hang', 'thoi tiet hom nay'):
            main_chat = skill_finder.decision(skill_finder.choose(finder_index, query))
            self.assertEqual(routing.route(query, skill_manifests()), main_chat)
        # The evaluator reads descriptions only, so adding a body must not move the decision.
        plain = routing.route(EMAIL_QUERY, skill_manifests())
        with_body = routing.route(EMAIL_QUERY, [{**m, 'body': 'x'} for m in skill_manifests()])
        self.assertEqual(with_body, plain)
        self.assertEqual(plain['action'], 'load')

    def test_labels_cover_every_outcome(self):
        load_a = {'action': 'load', 'slug': 'a'}
        no_skill = {'action': 'none', 'slug': ''}
        fallback = {'action': 'fallback', 'slug': ''}
        suggest_b = {'action': 'suggest', 'slug': 'b', 'suggested': ['b', 'a']}
        load_b_with_list = {'action': 'load', 'slug': 'b', 'suggested': ['b', 'a']}
        # (decision, expected slug, label the evaluator must give)
        cases = [
            (load_a, 'a', 'correct'),
            (load_a, 'b', 'wrong_skill'),
            (load_a, '', 'unnecessary'),
            (no_skill, 'a', 'missed'),
            (no_skill, '', 'correct'),
            (fallback, 'a', 'deferred'),
            (suggest_b, 'b', 'correct'),
            (suggest_b, 'a', 'deferred'),
            (suggest_b, 'c', 'wrong_skill'),
            (suggest_b, '', 'unnecessary'),
            (load_b_with_list, 'a', 'wrong_skill'),
        ]
        for decision, expected_slug, label in cases:
            self.assertEqual(routing.label({'expected': expected_slug}, decision), label)

    def test_better_description_wins_positive_cases_without_regressions(self):
        cases = [
            make_case('doi soat ma hang giua hai bang', 'bao-cao', 'positive'),
            make_case('doi soat so tien thanh toan', 'bao-cao', 'positive'),
            make_case('doi soat don hang ton kho', 'bao-cao', 'positive'),
            make_case('doi soat cong no khach hang', 'bao-cao', 'positive'),
            make_case('doi soat hoa don nha cung cap', 'bao-cao', 'positive'),
            make_case('thoi tiet hom nay', '', 'negative'),
            make_case('soan thu cam on khach hang', 'viet-email', 'competing'),
        ]
        candidate = 'Doi soat ma hang, so tien, don hang, cong no, hoa don'
        report = routing.evaluate(cases, skill_manifests(), 'bao-cao', candidate)
        self.assertEqual(report['outcomes']['win'], 5)
        self.assertEqual(report['required_loss_count'], 0)
        self.assertEqual(report['mechanical_verdict'], 'eligible')
        self.assertEqual(report['native_cli_routing'], 'not_measured')
        self.assertEqual(report['business_eligibility'], 'unverified')

    def test_description_that_steals_another_skill_is_rejected(self):
        email_case = make_case('gui thu cam on khach hang', 'viet-email', 'competing')
        today = routing.route(email_case['query'], skill_manifests())
        self.assertEqual(today['slug'], 'viet-email')
        greedy = 'Gui thu cam on khach hang moi tuan'
        report = routing.evaluate([email_case], skill_manifests(), 'bao-cao', greedy)
        self.assertGreater(report['required_loss_count'], 0)
        self.assertEqual(report['mechanical_verdict'], 'rejected')

    def test_case_validation_is_closed(self):
        negative = make_case('q one', '', 'negative')
        skills = {'bao-cao'}
        invalid_sets = (
            [],
            [make_case('q', 'bao-cao', 'negative')],
            [make_case('q', '', 'positive')],
            [make_case('q', 'unknown-skill', 'competing')],
            [negative, dict(negative)],
            [dict(negative, extra=1)],
        )
        for case_set in invalid_sets:
            with self.subTest(bad=case_set):
                with self.assertRaises(ValueError):
                    routing.validate_cases(case_set, skills)
        with self.assertRaises(PermissionError):
            routing.evaluate([negative], skill_manifests(), 'missing-skill', 'Doi soat')
        # Positives alone leave nothing to catch a regression, so the set is refused.
        only_positive = [make_case('q two', 'bao-cao', 'positive')]
        with self.assertRaisesRegex(ValueError, 'regression'):
            routing.validate_cases(only_positive, skills)


if __name__ == '__main__':
    unittest.main()
