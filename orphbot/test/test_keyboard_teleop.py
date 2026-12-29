import pytest

pytest.importorskip('rclpy')
pytest.importorskip('tkinter')

from orphbot.keyboard_teleop import KeyboardTeleop  # noqa: E402, I100


class FakeRoot:
    def after(self, _delay, _callback):
        return 1

    def after_cancel(self, _handle):
        pass


def make_teleop():
    teleop = KeyboardTeleop.__new__(KeyboardTeleop)
    teleop.active_keys = set()
    teleop.pending_releases = {}
    teleop.release_debounce_ms = 80
    teleop.commands = []
    teleop.publish_autonomy_command = teleop.commands.append
    return teleop


@pytest.mark.parametrize('with_releases', [False, True])
def test_held_key_sends_stop_only_once(with_releases):
    # The controller drops the drive command on STOP, so repeats cause jitter.
    teleop = make_teleop()
    for _ in range(30):
        teleop.set_key_down(FakeRoot(), 'w')
        if with_releases:
            teleop.set_key_up(FakeRoot(), 'w')
    assert teleop.commands == ['STOP']
    assert teleop.active_keys == {'w'}
