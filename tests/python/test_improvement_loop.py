"""Self-learning loop tests that run on scripted engines instead of real ones.

They pin down the order of stages, the separation of tuning from sealed cases, the rule
that an unchanged skill keeps the baseline on a tie, the fallbacks, and the paired report.
"""

from _paths import ROOT, SERVER  # noqa: F401

import unittest

from improvement_loop import (
    Case,
    EngineUnavailable,
    Loop,
    LoopStopped,
    Rollout,
    extract_skill,
    paired_report,
    sign_test,
)

BASE = 'Match the records and answer with the code.'


def cases(n_tuning=4, n_qual=6):
    """Build tuning plus sealed cases; only a skill that mentions RULE-A can solve them."""
    tuning = [
        Case(f't{n}', f'tf{n}', 'tuning', f'TUNING TASK {n} needs RULE-A', 'A')
        for n in range(n_tuning)
    ]
    qualification = [
        Case(f'q{n}', f'qf{n}', 'qualification', f'SEALED TASK {n} needs RULE-A', 'A')
        for n in range(n_qual)
    ]
    return tuning + qualification


def solve(skill, prompt):
    if 'RULE-A' in skill:
        return 'A'
    return '?'


def check(case, output):
    passed = output.strip() == case.answer
    feedback = 'correct' if passed else f'expected {case.answer}'
    return {'pass': passed, 'score': float(passed), 'feedback': feedback}


def current_skill(instructions):
    """Return the skill text the loop wrapped in <current> tags."""
    after_open = instructions.split('<current>\n', 1)[1]
    return after_open.split('\n</current>', 1)[0]


def counting_solver(log):
    def recording_solve(skill, prompt):
        log.append(prompt)
        return solve(skill, prompt)

    return recording_solve


def sealed_prompts(log):
    return [entry for entry in log if entry.startswith('SEALED')]


class Improver:
    """Adds one rule to the current skill; its first `broken` answers carry no tags at all."""

    def __init__(self, add='RULE-A', broken=0):
        self.seen = []
        self.add = add
        self.broken = broken

    def __call__(self, instructions):
        self.seen.append(instructions)
        if self.broken > 0:
            self.broken -= 1
            return 'no tags here'
        improved = f'{current_skill(instructions)}\nAlways apply {self.add}.'
        return f'<skill>{improved}</skill>'


def make_loop(solver=solve, improver=None, case_list=None, **options):
    if case_list is None:
        case_list = cases()
    if improver is None:
        improver = Improver()
    return Loop(case_list, solve=solver, improve=improver, check=check, **options)


class LoopTests(unittest.TestCase):
    def test_sequential_shape_and_choice(self):
        result = make_loop(width=2).run(BASE, k=1, qualification_repeats=2)
        self.assertEqual(list(result.tuning), ['base', 'inv1', 'dom1', 'c1'])
        # Each candidate beats the baseline by the same margin, and ties favour the composition.
        self.assertEqual(result.chosen, 'c1')
        self.assertEqual(result.report['verdict'], 'helped')
        self.assertEqual(result.report['outcomes'], {'win': 6, 'tie': 0, 'loss': 0})
        tuning_solves = 4 * 4
        sealed_solves = 6 * 2 * 2
        self.assertEqual(result.calls, {'solve': tuning_solves + sealed_solves, 'improve': 3})

    def test_improver_never_sees_qualification(self):
        spy = Improver()
        make_loop(improver=spy).run(BASE, k=2)
        self.assertTrue(spy.seen)
        self.assertFalse(any('SEALED TASK' in prompt for prompt in spy.seen))
        self.assertTrue(any('TUNING TASK' in prompt for prompt in spy.seen))

    def test_baseline_preserved_when_nothing_beats_it(self):
        # Adding RULE-B alters the text but leaves every failing case still failing.
        result = make_loop(improver=Improver(add='RULE-B')).run(BASE, k=1)
        self.assertEqual((result.chosen, result.report['verdict']), ('base', 'keep_base'))
        # No candidate is worth qualifying, so the sealed cases stay untouched.
        self.assertEqual(result.qualification, [])

    def test_broken_improver_output_retries_then_falls_back(self):
        result = make_loop(improver=Improver(broken=10)).run(BASE, k=1)
        self.assertTrue(all(note.startswith('fell_back') for note in result.notes.values()))
        self.assertEqual(result.versions['c1'], BASE)
        # Three stages times one attempt plus one retry each.
        self.assertEqual(result.calls['improve'], 6)

    def test_engine_errors_drop_the_pair_and_too_many_fail_the_run(self):
        def first_sealed_case_times_out(skill, prompt):
            if 'SEALED TASK 0' in prompt:
                raise TimeoutError('slow')
            return solve(skill, prompt)

        report = make_loop(first_sealed_case_times_out).run(BASE, k=1).report
        compared = sum(report['outcomes'].values())
        self.assertEqual((report['dropped_pairs'], compared), (2, 5))
        # Both arms failed in both repeats: that is four engine errors, not four wrong answers.
        self.assertEqual(report['engine_errors'], 4)

        already_failed = []

        def single_tuning_timeout(skill, prompt):
            if 'TUNING TASK 0' in prompt and not already_failed:
                already_failed.append(prompt)
                raise TimeoutError('slow')
            return solve(skill, prompt)

        # One timeout while scoring tuning is treated as unknown: neither a miss nor fatal.
        result = make_loop(single_tuning_timeout).run(BASE, k=1)
        self.assertEqual(result.tuning['base'], 0.0)
        self.assertEqual(result.chosen, 'c1')

        def not_signed_in(skill, prompt):
            raise ConnectionError('not signed in')

        with self.assertRaises(EngineUnavailable):
            make_loop(not_signed_in).run(BASE, k=1)

    def test_early_halt_ends_the_sealed_comparison_once_it_is_clear(self):
        log = []
        solver = counting_solver(log)
        ten_sealed = cases(n_qual=10)

        clear_win = make_loop(solver, case_list=ten_sealed).run(BASE, k=1, early_stop=True)
        summary = (
            clear_win.report['verdict'],
            clear_win.report['repeats'],
            len(sealed_prompts(log)),
        )
        self.assertEqual(summary, ('helped', 1, 20))
        self.assertEqual(clear_win.notes['qualification'], 'early_stop_after_1')

        # When tuning shows no gain the candidate never gets to the sealed cases.
        log.clear()
        no_gain = make_loop(solver, Improver(add='RULE-B'), cases(n_qual=10))
        self.assertEqual(no_gain.run(BASE, k=1, early_stop=True).report['verdict'], 'keep_base')

        # Six wins are not decisive yet, so the loop goes on to a second repeat.
        log.clear()
        six_sealed = make_loop(solver, case_list=cases(n_qual=6)).run(BASE, k=1, early_stop=True)
        self.assertEqual((six_sealed.report['repeats'], len(sealed_prompts(log))), (2, 24))

    def test_account_owner_abort_stops_the_run(self):
        log = []

        def owner_pressed_stop():
            return len(log) >= 2

        loop = make_loop(counting_solver(log), width=1, stop=owner_pressed_stop)
        with self.assertRaises(LoopStopped):
            loop.run(BASE, k=1)
        self.assertEqual(len(log), 2)

    def test_a_proposal_equal_to_the_baseline_is_never_chosen(self):
        # Pure luck: the identical text scores higher the second time around.
        verdicts = iter([0.0] * 4 + [1.0] * 100)

        def lucky(skill, prompt):
            return 'A' if next(verdicts) else '?'

        def pad_with_spaces(instructions):
            return f'<skill>{current_skill(instructions)}  </skill>'

        result = make_loop(lucky, pad_with_spaces, width=1).run(BASE, k=1)
        self.assertEqual((result.chosen, result.report['verdict']), ('base', 'keep_base'))

    def test_case_rules(self):
        shared_family = Case('q-dup', 'tf0', 'qualification', 'x', 'A')
        rejected = {
            'family_in_both_splits': cases() + [shared_family],
            'both_splits_required': cases(n_qual=0),
            'invalid_cases': cases() + [cases()[0]],
        }
        for reason, case_list in rejected.items():
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                make_loop(case_list=case_list)

    def test_a_regression_on_a_case_the_baseline_received_right_refuses_helped(self):
        def scored(version, case_id, repeat, passed):
            return Rollout(version, case_id, repeat, '', passed, float(passed), '', 0.0)

        def arm(version, passes):
            return [
                scored(version, f'q{n}', repeat, passes(n)) for n in range(12) for repeat in (1, 2)
            ]

        baseline_arm = arm('base', lambda n: n < 2)
        candidate_arm = arm('c1', lambda n: n >= 1)
        report = paired_report(baseline_arm, candidate_arm)
        expected = ({'win': 10, 'tie': 1, 'loss': 1}, ['q0'])
        self.assertEqual((report['outcomes'], report['regressions']), expected)
        self.assertLess(report['p_value'], 0.05)
        # Winning overall does not make up for breaking q0, a case the baseline solved.
        self.assertEqual(report['verdict'], 'regression')

    def test_sign_test_and_skill_extraction(self):
        self.assertAlmostEqual(sign_test(6, 0), 0.03125)
        self.assertEqual(sign_test(0, 0), 1.0)
        self.assertGreater(sign_test(4, 2), 0.05)
        wrapped = 'x <skill>  a long enough skill text </skill> y'
        self.assertEqual(extract_skill(wrapped), 'a long enough skill text')
        for text in ('none', '<skill>short</skill>'):
            with self.assertRaises(ValueError):
                extract_skill(text)


if __name__ == '__main__':
    unittest.main()
