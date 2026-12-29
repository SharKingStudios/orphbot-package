"""Safely relay one native TCP keyboard client into ROS 2 /cmd_vel."""

import math
import socket
import subprocess
import threading
import time

from geometry_msgs.msg import Twist
from orphbot.turn_controller import TurnController, wrap_angle
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Imu
from std_msgs.msg import Float32, String


class TcpTeleopBridge(Node):
    def __init__(self):
        super().__init__('tcp_teleop_bridge')
        self.declare_parameter('bind_address', '0.0.0.0')
        self.declare_parameter('port', 8765)
        # These match motor_driver's maximum command values.  A pure W, S, A,
        # or D command therefore reaches the configured max_pwm rather than
        # needing a diagonal key combination to do so.
        self.declare_parameter('linear_speed', 0.4)
        self.declare_parameter('angular_speed', 1.5)
        self.declare_parameter('command_timeout', 0.35)
        self.declare_parameter('heading_hold_enabled', True)
        self.declare_parameter('heading_kp', 1.8)
        self.declare_parameter('heading_kd', 0.25)
        self.declare_parameter('max_heading_correction', 0.50)
        self.declare_parameter('imu_yaw_sign', 1.0)
        self.declare_parameter('imu_timeout', 0.30)
        self.declare_parameter('servo_step_degrees', 5.0)
        self.declare_parameter('servo_min_angle', -15.0)
        self.declare_parameter('servo_max_angle', 90.0)
        self.declare_parameter('auton_forward_speed', 0.24)
        self.declare_parameter('auton_turn_speed', 0.80)
        self.declare_parameter('auton_forward_duration', 0.63)
        self.declare_parameter('auton_pause_duration', 0.40)
        self.declare_parameter('auton_start_delay', 1.00)
        self.declare_parameter('auton_turn_angle', math.pi / 2.0)
        # The wheels stall below about 35% power; 0.57 / 1.5 is 38%.
        self.declare_parameter('auton_turn_kp', 1.2)
        self.declare_parameter('auton_turn_min_command', 0.57)
        self.declare_parameter('auton_turn_ramp', 0.10)
        self.declare_parameter('auton_turn_nudge_angle', 0.20)
        self.declare_parameter('auton_turn_coast_delay', 0.08)
        self.declare_parameter('auton_turn_coast_decel', 30.0)
        self.declare_parameter('auton_turn_tolerance', 0.05)
        self.declare_parameter('auton_turn_settle_rate', 0.08)
        self.declare_parameter('auton_turn_settle_time', 0.10)
        self.declare_parameter('auton_turn_timeout', 5.0)

        self.publisher = self.create_publisher(Twist, 'cmd_vel', 10)
        self.servo_publisher = self.create_publisher(Float32, 'servo_angle', 10)
        self.create_subscription(Imu, 'imu/data_raw', self._imu_callback, 10)
        # These are the public, ROS-native control interfaces used by the
        # WSL guide.  TCP remains available for the local Windows and radio
        # relays, but it is not required for normal teleoperation.
        self.create_subscription(Twist, 'teleop_cmd', self._ros_teleop_callback, 10)
        self.create_subscription(
            String, 'autonomy_command', self._autonomy_command_callback, 10
        )
        self.bind_address = str(self.get_parameter('bind_address').value)
        self.port = int(self.get_parameter('port').value)
        self.linear_speed = float(self.get_parameter('linear_speed').value)
        self.angular_speed = float(self.get_parameter('angular_speed').value)
        self.command_timeout = float(self.get_parameter('command_timeout').value)
        self.heading_hold_enabled = bool(
            self.get_parameter('heading_hold_enabled').value
        )
        self.heading_kp = float(self.get_parameter('heading_kp').value)
        self.heading_kd = float(self.get_parameter('heading_kd').value)
        self.max_heading_correction = float(
            self.get_parameter('max_heading_correction').value
        )
        self.imu_yaw_sign = float(self.get_parameter('imu_yaw_sign').value)
        self.imu_timeout = float(self.get_parameter('imu_timeout').value)
        self.servo_step_degrees = float(
            self.get_parameter('servo_step_degrees').value
        )
        self.servo_min_angle = float(self.get_parameter('servo_min_angle').value)
        self.servo_max_angle = float(self.get_parameter('servo_max_angle').value)
        self.auton_forward_speed = float(
            self.get_parameter('auton_forward_speed').value
        )
        self.auton_turn_speed = float(
            self.get_parameter('auton_turn_speed').value
        )
        self.auton_forward_duration = float(
            self.get_parameter('auton_forward_duration').value
        )
        self.auton_pause_duration = float(
            self.get_parameter('auton_pause_duration').value
        )
        self.auton_start_delay = float(
            self.get_parameter('auton_start_delay').value
        )
        self.auton_turn_angle = float(
            self.get_parameter('auton_turn_angle').value
        )
        self._turn_controller = TurnController(
            max_command=self.auton_turn_speed,
            **{
                name: float(self.get_parameter(f'auton_turn_{name}').value)
                for name in (
                    'min_command', 'kp', 'ramp', 'nudge_angle', 'coast_delay',
                    'coast_decel', 'tolerance', 'settle_rate', 'settle_time',
                )
            },
        )
        self.auton_turn_timeout = float(
            self.get_parameter('auton_turn_timeout').value
        )

        self._lock = threading.Lock()
        self._active_keys = set()
        self._analog_command = None
        self._last_command = 0.0
        self._yaw = 0.0
        self._yaw_target = 0.0
        self._gyro_z = 0.0
        self._gyro_bias = 0.0
        self._idle_since = None
        self._last_imu_time = None
        self._last_imu_received = 0.0
        self._translation_was_active = False
        self._servo_angle = 0.0
        self._auton_active = False
        self._auton_steps = []
        self._auton_step_index = 0
        self._auton_step_started = 0.0
        self._auton_turn_target = None
        # Planned heading, fixed at the start so corner errors cannot add up.
        self._auton_heading = None
        self._stop_event = threading.Event()
        self._server = None
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        self.create_timer(0.05, self._publish_if_fresh)

    def _set_active_keys(self, keys):
        with self._lock:
            self._analog_command = None
            self._active_keys = {key for key in keys if key in 'wasd,.'}
            if self._active_keys:
                self._cancel_auton_locked('manual key input')
            self._last_command = time.monotonic()

    def _stop(self):
        with self._lock:
            self._active_keys.clear()
            self._analog_command = None
            self._cancel_auton_locked('stop or client disconnect')
            self._last_command = 0.0

    def _handle_line(self, line):
        if line == 'S':
            self._stop()
        elif line.startswith('K:'):
            self._set_active_keys(line[2:].lower())
        elif line.startswith('M:'):
            try:
                forward, strafe, turn = (
                    max(-1.0, min(1.0, float(value)))
                    for value in line[2:].split(',', 2)
                )
            except ValueError:
                return
            self._set_analog_command(forward, strafe, turn)
        elif line.startswith('V:'):
            try:
                delta = float(line[2:])
            except ValueError:
                return
            self._set_servo_angle(max(
                -self.servo_step_degrees,
                min(self.servo_step_degrees, delta),
            ))
        elif line.startswith('P:'):
            try:
                angle = float(line[2:])
            except ValueError:
                return
            self._set_servo_target(angle)
        elif line == 'AUTON':
            self._start_auton()
        elif line == 'KILL':
            self._request_safe_shutdown()

    def _ros_teleop_callback(self, message):
        """Accept normalized WSL teleop axes and retain heading correction."""
        self._set_analog_command(
            float(message.linear.x),
            float(message.linear.y),
            float(message.angular.z),
        )

    def _autonomy_command_callback(self, message):
        """Start or safely cancel autonomous motion from any ROS client."""
        command = message.data.strip().upper()
        if command == 'AUTON':
            self._start_auton()
        elif command in ('S', 'STOP'):
            self._stop()

    def _start_auton(self):
        """Start a conservative four-leg square in this existing ROS node."""
        with self._lock:
            now = time.monotonic()
            if (
                not self._last_imu_received
                or now - self._last_imu_received > self.imu_timeout
            ):
                self.get_logger().error('Autonomous routine refused: MPU6050 data is stale')
                return
            pause = self.auton_pause_duration
            self._auton_steps = [('timed', self.auton_start_delay, 0.0, 0.0)]
            for _ in range(4):
                self._auton_steps.extend([
                    ('timed', self.auton_forward_duration, self.auton_forward_speed, 0.0),
                    ('timed', pause, 0.0, 0.0),
                    ('turn', self.auton_turn_angle),
                    ('timed', pause, 0.0, 0.0),
                ])
            self._auton_step_index = 0
            self._auton_step_started = now
            self._auton_turn_target = None
            self._auton_heading = None
            self._auton_active = True
            self._active_keys.clear()
            self._analog_command = None
            self._last_command = time.monotonic()
        self.get_logger().info('Square autonomous routine started')

    def _cancel_auton_locked(self, reason):
        if self._auton_active:
            self._auton_active = False
            self._auton_steps = []
            self._auton_turn_target = None
            self.get_logger().info(f'Autonomous routine cancelled: {reason}')

    def _advance_auton_step_locked(self, now):
        self._auton_step_index += 1
        self._auton_step_started = now
        self._auton_turn_target = None

    def _auton_command_locked(self, now):
        """Return the active step's forward/strafe/turn command, if any."""
        while self._auton_active:
            if self._auton_step_index >= len(self._auton_steps):
                self._cancel_auton_locked('routine complete')
                return None
            step = self._auton_steps[self._auton_step_index]
            if step[0] == 'timed':
                _, duration, forward, turn = step
                if now - self._auton_step_started < duration:
                    if forward and self._auton_heading is None:
                        self._auton_heading = self._yaw
                    return forward, 0.0, turn
                self._advance_auton_step_locked(now)
                continue

            _, turn_angle = step
            if now - self._last_imu_received > self.imu_timeout:
                self._cancel_auton_locked('MPU6050 data became stale')
                return None
            if self._auton_turn_target is None:
                self._auton_heading = self._wrap_angle(
                    self._auton_heading + turn_angle
                )
                self._auton_turn_target = self._auton_heading
                self._turn_controller.reset()
            error = self._wrap_angle(self._auton_turn_target - self._yaw)
            turn_speed, done = self._turn_controller.update(error, self._gyro_z, now)
            if done:
                self.get_logger().info(
                    f'Turn settled with {math.degrees(error):.1f} deg error, '
                    f'coast scale {self._turn_controller.coast_scale:.2f}'
                )
                self._advance_auton_step_locked(now)
                continue
            if now - self._auton_step_started >= self.auton_turn_timeout:
                self._cancel_auton_locked('gyro-targeted turn timed out')
                return None
            return 0.0, 0.0, turn_speed
        return None

    def _request_safe_shutdown(self):
        """Immediately zero motors, then stop this supervised launch cleanly."""
        self._stop()
        self.publisher.publish(Twist())
        self.get_logger().warn('Teleop requested safe OrphBot shutdown')
        threading.Thread(target=self._stop_service, daemon=True).start()

    def _stop_service(self):
        # The narrow sudo rule installed with this feature permits only this
        # exact service-stop command, never an arbitrary privileged command.
        time.sleep(0.15)
        try:
            subprocess.run(
                [
                    '/usr/bin/sudo', '-n', '/usr/bin/systemctl', 'stop',
                    'orphbot-bringup.service',
                ],
                check=True,
                timeout=20,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            self.get_logger().error(f'Safe shutdown request failed: {exc}')

    def _set_servo_angle(self, delta):
        with self._lock:
            target = self._servo_angle + delta
        self._set_servo_target(target)

    def _set_servo_target(self, angle):
        with self._lock:
            self._servo_angle = max(
                self.servo_min_angle,
                min(self.servo_max_angle, angle),
            )
            target = self._servo_angle
        self.servo_publisher.publish(Float32(data=target))

    def _set_analog_command(self, forward, strafe, turn):
        with self._lock:
            self._active_keys.clear()
            self._analog_command = (forward, strafe, turn)
            if forward or strafe or turn:
                self._cancel_auton_locked('manual analog input')
            self._last_command = time.monotonic()

    def _imu_callback(self, message):
        now = time.monotonic()
        raw_gyro_z = float(message.angular_velocity.z) * self.imu_yaw_sign
        with self._lock:
            # Learn the gyro's zero offset only while parked, so it does not
            # build up as a false heading change.
            if (
                self._idle_since is not None
                and now - self._idle_since > 1.0
                and abs(raw_gyro_z - self._gyro_bias) < 0.05
            ):
                self._gyro_bias += 0.05 * (raw_gyro_z - self._gyro_bias)
            gyro_z = raw_gyro_z - self._gyro_bias
            if self._last_imu_time is not None:
                dt = min(0.2, max(0.0, now - self._last_imu_time))
                self._yaw = self._wrap_angle(self._yaw + gyro_z * dt)
            self._last_imu_time = now
            self._last_imu_received = now
            self._gyro_z = gyro_z

    @staticmethod
    def _wrap_angle(angle):
        return wrap_angle(angle)

    def _serve(self):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
                self._server = server
                server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                server.bind((self.bind_address, self.port))
                server.listen(1)
                server.settimeout(0.5)
                self.get_logger().info(
                    f'TCP teleop bridge listening on {self.bind_address}:{self.port}'
                )
                while not self._stop_event.is_set():
                    try:
                        connection, address = server.accept()
                    except TimeoutError:
                        continue
                    self.get_logger().info(f'TCP teleop client connected: {address[0]}')
                    with connection:
                        connection.settimeout(0.2)
                        buffer = ''
                        while not self._stop_event.is_set():
                            try:
                                payload = connection.recv(64)
                            except TimeoutError:
                                continue
                            except ConnectionResetError:
                                # Treat an abruptly closed Windows controller
                                # exactly like a clean disconnect, then return
                                # to accept() so a replacement can reconnect.
                                break
                            if not payload:
                                break
                            buffer += payload.decode('ascii', errors='ignore')
                            while '\n' in buffer:
                                line, buffer = buffer.split('\n', 1)
                                self._handle_line(line.strip())
                    self._stop()
                    self.get_logger().info('TCP teleop client disconnected; stopped')
        except OSError as exc:
            if not self._stop_event.is_set():
                self.get_logger().error(f'TCP teleop bridge failed: {exc}')

    def _publish_if_fresh(self):
        with self._lock:
            now = time.monotonic()
            # Autonomy has its own watchdogs: the command client only starts
            # it, so it must not need to keep sending heartbeat messages.
            fresh = self._auton_active or (
                now - self._last_command
            ) <= self.command_timeout
            keys = self._active_keys if fresh else set()
            analog = self._analog_command if fresh else None
            if not fresh:
                self._cancel_auton_locked('command heartbeat timeout')
            auton = self._auton_command_locked(now) if fresh else None
        message = Twist()
        if auton is not None:
            forward, strafe, turn = auton
            message.linear.x = forward
            message.linear.y = strafe
            manual_turn = turn
        elif analog is not None:
            forward, strafe, turn = analog
            message.linear.x = self.linear_speed * forward
            message.linear.y = self.linear_speed * strafe
            manual_turn = self.angular_speed * turn
        else:
            message.linear.x = self.linear_speed * (('w' in keys) - ('s' in keys))
        # For this mecanum chassis +Y is left strafe.  Comma/period represent
        # the physical < and > keys; the Windows relay recognizes either
        # shifted or unshifted presses without turning Shift into a movement key.
            message.linear.y = self.linear_speed * (('a' in keys) - ('d' in keys))
            manual_turn = self.angular_speed * ((',' in keys) - ('.' in keys))
        translating = bool(message.linear.x or message.linear.y)

        with self._lock:
            imu_fresh = (
                self._last_imu_received
                and (time.monotonic() - self._last_imu_received) <= self.imu_timeout
            )
            if manual_turn:
                # While the driver asks to turn, do not fight them.  The target
                # follows the robot so releasing turn holds the new course.
                self._yaw_target = self._yaw
                self._translation_was_active = False
                correction = 0.0
            elif translating and self.heading_hold_enabled and imu_fresh:
                if not self._translation_was_active:
                    self._yaw_target = self._yaw
                if auton is not None and self._auton_heading is not None:
                    self._yaw_target = self._auton_heading
                heading_error = self._wrap_angle(self._yaw_target - self._yaw)
                correction = self.heading_kp * heading_error - self.heading_kd * self._gyro_z
                correction = max(
                    -self.max_heading_correction,
                    min(self.max_heading_correction, correction),
                )
                self._translation_was_active = True
            else:
                self._yaw_target = self._yaw
                self._translation_was_active = False
                correction = 0.0

        message.angular.z = manual_turn + correction
        with self._lock:
            if translating or message.angular.z:
                self._idle_since = None
            elif self._idle_since is None:
                self._idle_since = time.monotonic()
        self.publisher.publish(message)

    def destroy_node(self):
        self._stop()
        self._stop_event.set()
        if self._server is not None:
            try:
                self._server.close()
            except OSError:
                pass
        self._thread.join(timeout=1.0)
        return super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = TcpTeleopBridge()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
