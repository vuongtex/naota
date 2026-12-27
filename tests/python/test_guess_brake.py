"""Password guessing spread over many networks (server/guess_brake.py).

    python tests/run.py guess_brake      (offline)
"""
import _paths  # noqa: F401  - puts server/ on sys.path
import sys

import guess_brake as gb

if __name__ == '__main__':
    import pytest

    sys.exit(pytest.main([__file__, '-q', '-x']))


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


def crowded(clock, tries=gb.CROWD):
    brake = gb.CrowdBrake(clock)
    for _ in range(tries):
        brake.wrong()
    return brake


def test_a_few_wrong_tries_slow_nobody():
    assert crowded(Clock(), gb.CROWD - 1).turn() == 0.0


def test_strangers_take_turns_once_there_is_a_crowd():
    clock = Clock()
    brake = crowded(clock)
    waits = [brake.turn() for _ in range(8)]
    assert waits == [0.0, 2.0, 4.0, 6.0, 8.0, 10.0, None, None]
    clock.now += gb.GAP
    assert brake.turn() == gb.PATIENCE      # one place came free
    assert brake.turn() is None


def test_the_crowd_is_forgotten():
    clock = Clock()
    brake = crowded(clock)
    clock.now += gb.SPAN + 1
    assert [brake.turn() for _ in range(5)] == [0.0] * 5


def test_the_network_of_a_signed_in_device_is_known():
    devices = [{'ip': '203.0.113.9', 'last_ip': '2001:db8:1:2::5'}, {'ip': None, 'last_ip': ''}]
    for known in ('203.0.113.77', '2001:db8:1:2:9::1', '::ffff:203.0.113.4'):
        assert gb.is_known(known, devices), known
    for stranger in ('203.0.114.9', '2001:db8:1:3::5', '?', ''):
        assert not gb.is_known(stranger, devices), stranger


def test_one_ipv6_home_is_one_visitor():
    assert gb.key_of('2001:db8:1:2::1') == gb.key_of('2001:db8:1:2:ffff::9') != gb.key_of('2001:db8:1:3::1')
    assert gb.key_of('203.0.113.9') == '203.0.113.9' != gb.key_of('203.0.113.8')
    assert gb.key_of('') == '?' and gb.key_of('?') == '?'
