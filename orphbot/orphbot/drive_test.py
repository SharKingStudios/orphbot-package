"""Run every drivetrain channel directly for a bounded hardware test."""

import argparse
import time


MOTOR_PINS = {
    'left_front': (6, 13),
    'left_rear': (19, 26),
    'right_front': (12, 16),
    'right_rear': (20, 21),
}


def main():
    """Drive all four motors in one direction, then always release GPIO."""
    parser = argparse.ArgumentParser(
        description='Direct bounded OrphBot drivetrain test; ROS is not started.'
    )
    parser.add_argument('--pwm', type=float, default=0.35)
    parser.add_argument('--seconds', type=float, default=5.0)
    parser.add_argument('--reverse', action='store_true')
    args = parser.parse_args()

    if args.seconds < 0:
        parser.error('--seconds must be non-negative')
    pwm = max(0.0, min(1.0, args.pwm))

    from gpiozero import PWMOutputDevice
    from gpiozero.pins.lgpio import LGPIOFactory

    factory = LGPIOFactory()
    channels = [
        (
            name,
            PWMOutputDevice(forward_pin, pin_factory=factory),
            PWMOutputDevice(reverse_pin, pin_factory=factory),
        )
        for name, (forward_pin, reverse_pin) in MOTOR_PINS.items()
    ]

    try:
        for _, forward, reverse in channels:
            forward.value = 0.0 if args.reverse else pwm
            reverse.value = pwm if args.reverse else 0.0
        direction = 'reverse' if args.reverse else 'forward'
        print(
            f'driving {", ".join(MOTOR_PINS)} {direction} at '
            f'{pwm:.2f} PWM for {args.seconds:.1f} s'
        )
        time.sleep(args.seconds)
    finally:
        for _, forward, reverse in channels:
            forward.value = 0.0
            reverse.value = 0.0
            forward.close()
            reverse.close()
        print('all drivetrain outputs stopped')


if __name__ == '__main__':
    main()
