"""Publish a bounded drivetrain test through ROS 2."""

import argparse
import time

from geometry_msgs.msg import Twist
import rclpy
from rclpy.node import Node


def command(linear_x):
    """Create a straight-line velocity command."""
    msg = Twist()
    msg.linear.x = linear_x
    return msg


def main():
    """Publish at a fixed rate, then send a short explicit stop burst."""
    parser = argparse.ArgumentParser(
        description='Bounded ROS 2 /cmd_vel test with explicit motor stop.'
    )
    parser.add_argument('--linear-x', type=float, default=0.12)
    parser.add_argument('--seconds', type=float, default=5.0)
    parser.add_argument('--rate', type=float, default=10.0)
    parser.add_argument('--wait-for-subscriber', type=float, default=30.0)
    args = parser.parse_args()

    if args.seconds < 0 or args.rate <= 0 or args.wait_for_subscriber < 0:
        parser.error('seconds/wait must be non-negative and rate must be positive')

    rclpy.init()
    node = Node('orphbot_ros_drive_test')
    publisher = node.create_publisher(Twist, 'cmd_vel', 10)
    zero = command(0.0)

    try:
        ready_by = time.monotonic() + args.wait_for_subscriber
        while publisher.get_subscription_count() < 1:
            if time.monotonic() >= ready_by:
                raise RuntimeError('no /cmd_vel subscriber discovered before timeout')
            rclpy.spin_once(node, timeout_sec=0.1)

        period = 1.0 / args.rate
        end_at = time.monotonic() + args.seconds
        count = 0
        while time.monotonic() < end_at:
            publisher.publish(command(args.linear_x))
            count += 1
            rclpy.spin_once(node, timeout_sec=0.0)
            time.sleep(period)
        print(
            f'published {count} /cmd_vel messages: linear.x={args.linear_x:.3f}',
            flush=True,
        )
    finally:
        for _ in range(3):
            publisher.publish(zero)
            time.sleep(0.05)
        print('published explicit stop burst', flush=True)
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
