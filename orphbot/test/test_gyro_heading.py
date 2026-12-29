import math

from orphbot.gyro_heading import GyroHeading
import pytest


def feed(heading, rate, start, seconds, period=0.05):
    steps = round(seconds / period)
    for step in range(steps + 1):
        heading.update(rate, start + step * period)
    return start + steps * period


def test_measured_turn_sets_heading():
    heading = GyroHeading()
    feed(heading, math.pi / 2, 0.0, 1.0)
    assert heading.yaw == pytest.approx(math.pi / 2)


def test_parked_offset_is_learned_and_removed():
    heading = GyroHeading()
    heading.set_moving(False, 0.0)
    now = feed(heading, 0.02, 0.0, 20.0)
    assert heading.bias == pytest.approx(0.02, abs=0.001)
    before = heading.yaw
    feed(heading, 0.02, now + 0.05, 10.0)
    assert heading.yaw == pytest.approx(before, abs=0.005)


def test_offset_is_not_learned_while_moving():
    heading = GyroHeading()
    heading.set_moving(True, 0.0)
    feed(heading, 0.04, 0.0, 5.0)
    assert heading.bias == 0.0


def test_gap_in_samples_is_not_integrated():
    heading = GyroHeading()
    heading.update(1.0, 0.0)
    assert not heading.fresh(2.0)
    heading.update(1.0, 2.0)
    assert heading.yaw == 0.0
    assert heading.fresh(2.1)
