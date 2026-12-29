"""Check the gyro turn controller against simulated floors."""

import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from orphbot.turn_controller import TurnController  # noqa: E402
import pytest  # noqa: E402

SETTINGS = {
    'max_command': 0.8, 'min_command': 0.57, 'kp': 1.2, 'ramp': 0.10,
    'nudge_angle': 0.20, 'coast_delay': 0.08, 'coast_decel': 30.0,
    'tolerance': 0.05, 'settle_rate': 0.08, 'settle_time': 0.10,
}
# Motor gain, breakaway power, moving friction, time constant and delay.
# These models reproduce turns recorded on the real robot.
FLOORS = [
    (8.0, 0.28, 0.112, 0.05, 0.11),
    (8.0, 0.31, 0.124, 0.05, 0.08),
    (9.0, 0.31, 0.155, 0.08, 0.08),
    (9.0, 0.28, 0.168, 0.05, 0.11),
]


@pytest.mark.parametrize('floor', FLOORS)
@pytest.mark.parametrize('target', [math.pi / 2, -math.pi / 2])
def test_turn_is_direct_and_stops_on_target(floor, target):
    """The turn must not stall midway and must end stopped on target."""
    gain, breakaway, friction, lag, delay = floor
    controller = TurnController(**SETTINGS)
    step = 0.005
    rate = yaw = command = 0.0
    pushes = 0
    delayed = [0.0] * round(delay / step)
    for index in range(1000):
        if index % 10 == 0:
            previous = command
            command, done = controller.update(target - yaw, rate, index * step)
            pushes += bool(command) and not previous
            if done:
                assert abs(math.degrees(target - yaw)) < 4.0
                assert abs(rate) < 0.1
                assert pushes <= 4
                return
        delayed.append(command / 1.5)
        duty = delayed.pop(0)
        if abs(rate) < 1e-3 and abs(duty) < breakaway:
            rate = 0.0
        else:
            direction = math.copysign(1.0, rate if abs(rate) > 1e-3 else duty)
            drive = gain * (duty - direction * friction)
            updated = rate + (drive - rate) / lag * step
            stopping = updated * rate < 0.0 and abs(duty) < breakaway
            rate = 0.0 if stopping else updated
        yaw += rate * step
    pytest.fail('turn did not settle within 5 seconds')


def test_stuck_wheels_get_a_stronger_push():
    """A push that does not move the robot must keep getting stronger."""
    controller = TurnController(**SETTINGS)
    first, _ = controller.update(0.3, 0.0, 0.0)
    assert first >= SETTINGS['min_command']
    for index in range(1, 30):
        command, done = controller.update(0.3, -0.005, index * 0.05)
        assert not done
    assert command > first
