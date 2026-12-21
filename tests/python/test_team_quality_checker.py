"""A command check that cannot run in isolation never earns a Quality job an automatic pass."""

import _paths  # noqa: F401  (puts server/ on sys.path before the team modules load)
import tempfile
import unittest
from pathlib import Path

import team_acceptance
import team_runner

CHECKER_COMMAND = {'kind': 'command_ok', 'command': 'python checker.py'}
TEAM = {'team_id': 'quality'}


def always_green(*args):
    return {'ran': True, 'exit': 0}


class FixedQualityPolicy:
    """Answers every policy lookup with the same on/off switch."""

    def __init__(self, enabled):
        self.enabled = enabled

    def policy(self, team_id):
        return {'enabled': self.enabled}


def stub_runner(brain, quality_enabled):
    """A TeamRunner made without __init__, holding only what _pin_checkers reads."""
    stub = object.__new__(team_runner.TeamRunner)
    stub.brain_root = lambda team: brain
    stub.quality = FixedQualityPolicy(quality_enabled)
    return stub


class QualityCheckerIsolation(unittest.TestCase):
    def setUp(self):
        self.brain = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def test_checker_outside_isolation_is_stopped_before_running(self):
        # The checker imports a module the worker may edit, so a green run would prove nothing.
        (self.brain / 'checker.py').write_text('import mutable_fixture', encoding='utf-8')
        stub = stub_runner(self.brain, quality_enabled=True)
        criterion = stub._pin_checkers(TEAM, [CHECKER_COMMAND])[0]

        calls = []

        def recording_run(*args):
            calls.append(args)
            return always_green()

        verdict, evidence = team_acceptance.check_one(criterion, self.brain, recording_run)
        self.assertEqual('unknown', verdict, 'an unisolated checker gets no verdict')
        self.assertEqual(
            'checker_isolation_unavailable', evidence.get('reason'), 'the evidence says why'
        )
        self.assertFalse(calls, 'mutable imports/fixtures cannot produce a trusted pass')

        # Turning Quality off later must not strip the flag from a criterion pinned before.
        stub.quality = FixedQualityPolicy(False)
        repinned = stub._pin_checkers(TEAM, [criterion])[0]
        self.assertTrue(repinned['requires_isolated_checker'])

    def test_ordinary_command_passes_when_quality_is_off(self):
        echo_check = {'kind': 'command_ok', 'command': 'echo ok'}
        verdict, _ = team_acceptance.check_one(echo_check, self.brain, always_green)
        self.assertEqual('pass', verdict, 'a plain command still runs and passes')


if __name__ == '__main__':
    unittest.main()
