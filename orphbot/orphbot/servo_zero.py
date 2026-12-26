"""Place the assembly servo at its neutral (zero) position."""

import argparse
import time


def main():
    """Drive a positional servo to its neutral pulse, then release it."""
    parser = argparse.ArgumentParser(
        description='Set a standard positional servo to its neutral zero position.'
    )
    parser.add_argument(
        '--gpio-pin', type=int, default=9,
        help='BCM GPIO number for the servo signal (default: 9; physical pin 21).',
    )
    parser.add_argument(
        '--hold-seconds', type=float, default=2.0,
        help='Time to hold the neutral pulse before releasing the servo (default: 2).',
    )
    parser.add_argument(
        '--min-pulse-width', type=float, default=0.001,
        help='Minimum servo pulse width in seconds (default: 0.001).',
    )
    parser.add_argument(
        '--max-pulse-width', type=float, default=0.002,
        help='Maximum servo pulse width in seconds (default: 0.002).',
    )
    args = parser.parse_args()

    if args.hold_seconds < 0:
        parser.error('--hold-seconds must be non-negative')
    if not 0 < args.min_pulse_width < args.max_pulse_width:
        parser.error('pulse widths must be positive and min must be less than max')

    from gpiozero import Servo
    from gpiozero.pins.lgpio import LGPIOFactory

    factory = LGPIOFactory()
    servo = Servo(
        args.gpio_pin,
        min_pulse_width=args.min_pulse_width,
        max_pulse_width=args.max_pulse_width,
        pin_factory=factory,
        initial_value=None,
    )
    try:
        # gpiozero value 0.0 is the midpoint of a standard 1–2 ms pulse range.
        servo.value = 0.0
        print(
            f'neutral zero: BCM GPIO{args.gpio_pin}, '
            f'1.5 ms pulse, holding for {args.hold_seconds:.1f} s'
        )
        time.sleep(args.hold_seconds)
    finally:
        servo.detach()
        servo.close()


if __name__ == '__main__':
    main()
