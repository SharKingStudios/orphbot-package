"""Bounded, DMA-timed servo controller for BCM GPIO9."""

import time

from std_msgs.msg import Float32
import rclpy
from rclpy.node import Node


class ServoController(Node):
    """Map logical degrees around the 1.5 ms neutral point to servo PWM."""

    def __init__(self):
        super().__init__('servo_controller')
        self.declare_parameter('gpio_pin', 9)
        self.declare_parameter('min_angle', -15.0)
        self.declare_parameter('max_angle', 90.0)
        self.declare_parameter('neutral_angle', 0.0)
        self.declare_parameter('direction', -1.0)
        self.declare_parameter('min_pulse_width', 0.001)
        self.declare_parameter('max_pulse_width', 0.002)
        self.declare_parameter('frame_width', 0.020)
        self.declare_parameter('settle_seconds', 0.60)

        self.min_angle = float(self.get_parameter('min_angle').value)
        self.max_angle = float(self.get_parameter('max_angle').value)
        neutral = float(self.get_parameter('neutral_angle').value)
        self.direction = -1.0 if float(self.get_parameter('direction').value) < 0 else 1.0
        self.settle_seconds = max(
            0.0, float(self.get_parameter('settle_seconds').value)
        )
        self._attached = False
        self._last_command_time = 0.0
        pin = int(self.get_parameter('gpio_pin').value)
        try:
            import pigpio

            self.pigpio = pigpio
            self.pi = pigpio.pi()
            if not self.pi.connected:
                raise RuntimeError('pigpiod is not running')
        except Exception as exc:
            raise RuntimeError(
                f'Servo GPIO setup failed on BCM GPIO {pin}: {exc}. '
                'Install python3-pigpio and start pigpiod.'
            ) from exc

        self.pin = pin
        self.min_pulse_us = float(self.get_parameter('min_pulse_width').value) * 1_000_000
        self.max_pulse_us = float(self.get_parameter('max_pulse_width').value) * 1_000_000

        self.create_subscription(Float32, 'servo_angle', self._set_angle, 10)
        self._apply_angle(neutral)
        self.create_timer(0.05, self._detach_when_settled)
        self.get_logger().info(
            f'Servo ready on BCM GPIO {pin}; logical range '
            f'{self.min_angle:.1f} to {self.max_angle:.1f} degrees'
        )

    def _set_angle(self, message):
        self._apply_angle(float(message.data))

    def _apply_angle(self, logical_angle):
        logical_angle = max(self.min_angle, min(self.max_angle, logical_angle))
        # Logical 0 is the established 1.5 ms / raw 90 degree neutral.
        raw_degrees = 90.0 + self.direction * logical_angle
        fraction = max(0.0, min(1.0, raw_degrees / 180.0))
        pulse_us = self.min_pulse_us + fraction * (self.max_pulse_us - self.min_pulse_us)
        # pigpiod schedules this with DMA, avoiding the Pi process scheduler
        # jitter reported by gpiozero's PWMSoftwareFallback on GPIO9.
        self.pi.set_servo_pulsewidth(self.pin, int(round(pulse_us)))
        self._attached = True
        self._last_command_time = time.monotonic()

    def _detach_when_settled(self):
        """Stop pulse output without changing position after it has settled."""
        if self._attached and (
            time.monotonic() - self._last_command_time >= self.settle_seconds
        ):
            self.pi.set_servo_pulsewidth(self.pin, 0)
            self._attached = False

    def destroy_node(self):
        # detach() stops PWM at the present position; it does not ask the servo
        # to travel to neutral or either limit during shutdown.
        if hasattr(self, 'pi'):
            self.pi.set_servo_pulsewidth(self.pin, 0)
            self.pi.stop()
        return super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = None
    try:
        node = ServoController()
        rclpy.spin(node)
    except (KeyboardInterrupt, RuntimeError):
        pass
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
