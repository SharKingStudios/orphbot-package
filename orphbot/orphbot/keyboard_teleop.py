import time
import tkinter as tk

from geometry_msgs.msg import Twist
import rclpy
from rclpy.node import Node
from std_msgs.msg import String


HELP = (
    'Focus this window. W/S forward-reverse, A/D strafe, Left/Right turn. '
    'P square, X stop, Q quit.'
)
MOTION_KEYS = {'w', 's', 'a', 'd', 'left', 'right'}


class KeyboardTeleop(Node):
    def __init__(self):
        super().__init__('keyboard_teleop')
        self.declare_parameter('publish_rate', 10.0)
        self.declare_parameter('release_debounce_ms', 80)
        self.declare_parameter('stop_burst', 3)

        # Send normalized driver intent, not /cmd_vel. The Pi's controller
        # applies heading hold and is the only source that drives the motors.
        self.publisher = self.create_publisher(Twist, 'teleop_cmd', 10)
        self.autonomy_publisher = self.create_publisher(
            String, 'autonomy_command', 10
        )
        publish_rate = max(1.0, float(self.get_parameter('publish_rate').value))
        self.publish_period = 1.0 / publish_rate
        self.release_debounce_ms = max(
            0,
            int(self.get_parameter('release_debounce_ms').value),
        )
        self.stop_burst = max(1, int(self.get_parameter('stop_burst').value))

        self.active_keys = set()
        self.pending_releases = {}
        self.last_motion = (0.0, 0.0, 0.0)
        self.last_publish_time = 0.0
        self.stop_publishes_remaining = 0

    def publish_motion(self, forward, strafe, turn):
        msg = Twist()
        # Values are normalized; tcp_teleop_bridge maps them to the configured
        # maximum safe drive speeds and adds MPU6050 heading correction.
        msg.linear.x = forward
        msg.linear.y = strafe
        msg.angular.z = turn
        self.publisher.publish(msg)
        self.last_publish_time = time.monotonic()

    def desired_motion(self):
        forward = 0.0
        strafe = 0.0
        turn = 0.0
        if 'w' in self.active_keys:
            forward += 1.0
        if 's' in self.active_keys:
            forward -= 1.0
        if 'a' in self.active_keys:
            strafe += 1.0
        if 'd' in self.active_keys:
            strafe -= 1.0
        if 'left' in self.active_keys:
            turn += 1.0
        if 'right' in self.active_keys:
            turn -= 1.0
        return forward, strafe, turn

    def publish_autonomy_command(self, command):
        self.autonomy_publisher.publish(String(data=command))

    def set_key_down(self, root, key):
        key = key.lower()
        pending = self.pending_releases.pop(key, None)
        if pending is not None:
            root.after_cancel(pending)
        if key in MOTION_KEYS:
            # Keyboard auto-repeat calls this many times per second. STOP also
            # clears the drive command on the robot, so send it only once.
            if key not in self.active_keys:
                self.publish_autonomy_command('STOP')
            self.active_keys.add(key)
            self.stop_publishes_remaining = 0
        elif key in ('space', 'x'):
            self.stop_now(root)
        elif key == 'p':
            self.stop_now(root)
            self.publish_autonomy_command('AUTON')
        elif key == 'q':
            self.stop_now(root)
            root.destroy()

    def set_key_up(self, root, key):
        key = key.lower()
        if key not in MOTION_KEYS:
            return
        pending = self.pending_releases.pop(key, None)
        if pending is not None:
            root.after_cancel(pending)
        handle = root.after(
            self.release_debounce_ms,
            lambda: self.finish_key_release(key),
        )
        self.pending_releases[key] = handle

    def finish_key_release(self, key):
        self.pending_releases.pop(key, None)
        self.active_keys.discard(key)
        if not self.active_keys:
            self.stop_now()

    def stop_now(self, root=None):
        self.active_keys.clear()
        if root is not None:
            for handle in self.pending_releases.values():
                root.after_cancel(handle)
        self.pending_releases.clear()
        self.last_motion = (0.0, 0.0, 0.0)
        self.stop_publishes_remaining = self.stop_burst
        self.publish_autonomy_command('STOP')
        self.publish_motion(0.0, 0.0, 0.0)
        self.stop_publishes_remaining -= 1

    def tick(self):
        now = time.monotonic()
        motion = self.desired_motion()
        moving = bool(self.active_keys)
        changed = motion != self.last_motion

        if moving and (changed or now - self.last_publish_time >= self.publish_period):
            self.publish_motion(*motion)
            self.last_motion = motion
            return

        should_publish_stop = (
            self.stop_publishes_remaining > 0
            and now - self.last_publish_time >= self.publish_period
        )
        if should_publish_stop:
            self.publish_motion(0.0, 0.0, 0.0)
            self.stop_publishes_remaining -= 1


def make_window(node):
    root = tk.Tk()
    root.title('OrphBot Teleop')
    root.geometry('420x180')
    root.resizable(False, False)

    label = tk.Label(root, text=HELP, padx=16, pady=16)
    label.pack(fill='both', expand=True)

    def key_name(event):
        if event.keysym == 'space':
            return 'space'
        return event.char.lower() if event.char else event.keysym.lower()

    root.bind('<KeyPress>', lambda event: node.set_key_down(root, key_name(event)))
    root.bind('<KeyRelease>', lambda event: node.set_key_up(root, key_name(event)))
    root.protocol('WM_DELETE_WINDOW', lambda: (node.stop_now(root), root.destroy()))
    root.focus_force()
    return root


def main(args=None):
    rclpy.init(args=args)
    node = KeyboardTeleop()
    root = None
    try:
        root = make_window(node)

        def spin_and_tick():
            if not rclpy.ok():
                root.destroy()
                return
            rclpy.spin_once(node, timeout_sec=0.0)
            node.tick()
            root.after(20, spin_and_tick)

        root.after(20, spin_and_tick)
        root.mainloop()
    except tk.TclError as exc:
        raise RuntimeError(
            'keyboard_teleop needs a GUI display for real key press/release events. '
            'On WSL, install python3-tk and use WSLg or another X server.'
        ) from exc
    except KeyboardInterrupt:
        node.stop_now()
    finally:
        node.stop_now()
        try:
            node.destroy_node()
        except KeyboardInterrupt:
            pass
        try:
            if rclpy.ok():
                rclpy.shutdown()
        except Exception:
            pass


if __name__ == '__main__':
    main()
