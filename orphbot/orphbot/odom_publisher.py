import math
import time

from geometry_msgs.msg import PoseStamped, TransformStamped, Twist
from nav_msgs.msg import Odometry, Path
from orphbot.gyro_heading import GyroHeading
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Imu
from tf2_ros import TransformBroadcaster


def yaw_to_quaternion(yaw):
    half = yaw * 0.5
    return 0.0, 0.0, math.sin(half), math.cos(half)


class OdomPublisher(Node):
    def __init__(self):
        super().__init__('odom_publisher')
        self.declare_parameter('odom_frame', 'odom')
        self.declare_parameter('base_frame', 'base_link')
        self.declare_parameter('publish_rate', 10.0)
        self.declare_parameter('linear_scale', 1.0)
        self.declare_parameter('angular_scale', 1.0)
        self.declare_parameter('path_max_poses', 500)
        self.declare_parameter('cmd_timeout', 0.55)
        self.declare_parameter('path_min_distance', 0.01)
        self.declare_parameter('path_min_yaw', 0.05)
        self.declare_parameter('path_publish_rate', 2.0)
        self.declare_parameter('use_imu_yaw', True)
        self.declare_parameter('imu_yaw_sign', 1.0)
        self.declare_parameter('imu_timeout', 0.3)

        self.odom_frame = self.get_parameter('odom_frame').value
        self.base_frame = self.get_parameter('base_frame').value
        rate = max(1.0, float(self.get_parameter('publish_rate').value))
        self.linear_scale = float(self.get_parameter('linear_scale').value)
        self.angular_scale = float(self.get_parameter('angular_scale').value)
        self.path_max_poses = int(self.get_parameter('path_max_poses').value)
        self.cmd_timeout = max(0.05, float(self.get_parameter('cmd_timeout').value))
        self.path_min_distance = max(0.0, float(self.get_parameter('path_min_distance').value))
        self.path_min_yaw = max(0.0, float(self.get_parameter('path_min_yaw').value))

        self.x = 0.0
        self.y = 0.0
        path_rate = max(0.1, float(self.get_parameter('path_publish_rate').value))
        self.path_period = 1.0 / path_rate
        self.last_path_publish = None
        self.heading = GyroHeading(
            yaw_sign=float(self.get_parameter('imu_yaw_sign').value),
            timeout=float(self.get_parameter('imu_timeout').value),
        )
        self.yaw = 0.0
        self.linear = 0.0
        self.strafe = 0.0
        self.angular = 0.0
        self.last_time = self.get_clock().now()
        self.last_cmd_time = None
        self.last_path_x = None
        self.last_path_y = None
        self.last_path_yaw = None
        self.path = Path()
        self.path.header.frame_id = self.odom_frame

        self.odom_pub = self.create_publisher(Odometry, 'odom', 10)
        self.path_pub = self.create_publisher(Path, 'path', 10)
        self.tf_broadcaster = TransformBroadcaster(self)
        self.create_subscription(Twist, 'cmd_vel', self.cmd_vel_callback, 10)
        if self.get_parameter('use_imu_yaw').value:
            self.create_subscription(Imu, 'imu/data_raw', self.imu_callback, 10)
        self.create_timer(1.0 / rate, self.tick)
        self.get_logger().info('Command-based odometry publisher ready')

    def cmd_vel_callback(self, msg):
        self.linear = msg.linear.x * self.linear_scale
        self.strafe = msg.linear.y * self.linear_scale
        self.angular = msg.angular.z * self.angular_scale
        self.last_cmd_time = self.get_clock().now()
        self.update_moving()

    def update_moving(self):
        moving = bool(self.linear or self.strafe or self.angular)
        self.heading.set_moving(moving, time.monotonic())

    def imu_callback(self, msg):
        self.heading.update(msg.angular_velocity.z, time.monotonic())

    def tick(self):
        now = self.get_clock().now()
        dt = (now - self.last_time).nanoseconds / 1e9
        self.last_time = now
        if dt < 0.0 or dt > 1.0:
            dt = 0.0

        if self.last_cmd_time is not None:
            cmd_age = (now - self.last_cmd_time).nanoseconds / 1e9
            if cmd_age > self.cmd_timeout:
                self.linear = 0.0
                self.strafe = 0.0
                self.angular = 0.0
                self.last_cmd_time = None
                self.update_moving()

        # Prefer the measured heading; the real turn speed does not match the
        # commanded one. Fall back to commands if the IMU goes quiet.
        if self.heading.fresh(time.monotonic()):
            angular = self.heading.rate
        else:
            angular = self.angular
            self.heading.turn(angular * dt)
        self.yaw = self.heading.yaw
        # +linear.y is a left strafe.
        cos_yaw, sin_yaw = math.cos(self.yaw), math.sin(self.yaw)
        self.x += (self.linear * cos_yaw - self.strafe * sin_yaw) * dt
        self.y += (self.linear * sin_yaw + self.strafe * cos_yaw) * dt

        qx, qy, qz, qw = yaw_to_quaternion(self.yaw)
        stamp = now.to_msg()

        transform = TransformStamped()
        transform.header.stamp = stamp
        transform.header.frame_id = self.odom_frame
        transform.child_frame_id = self.base_frame
        transform.transform.translation.x = self.x
        transform.transform.translation.y = self.y
        transform.transform.translation.z = 0.0
        transform.transform.rotation.x = qx
        transform.transform.rotation.y = qy
        transform.transform.rotation.z = qz
        transform.transform.rotation.w = qw
        self.tf_broadcaster.sendTransform(transform)

        odom = Odometry()
        odom.header.stamp = stamp
        odom.header.frame_id = self.odom_frame
        odom.child_frame_id = self.base_frame
        odom.pose.pose.position.x = self.x
        odom.pose.pose.position.y = self.y
        odom.pose.pose.orientation.x = qx
        odom.pose.pose.orientation.y = qy
        odom.pose.pose.orientation.z = qz
        odom.pose.pose.orientation.w = qw
        odom.twist.twist.linear.x = self.linear
        odom.twist.twist.linear.y = self.strafe
        odom.twist.twist.angular.z = angular
        odom.pose.covariance[0] = 0.08
        odom.pose.covariance[7] = 0.08
        odom.pose.covariance[35] = 0.25
        odom.twist.covariance[0] = 0.12
        odom.twist.covariance[7] = 0.12
        odom.twist.covariance[35] = 0.35
        self.odom_pub.publish(odom)

        self.maybe_append_path_pose(odom, stamp)
        mono = time.monotonic()
        if (
            self.last_path_publish is None
            or mono - self.last_path_publish >= self.path_period
        ):
            self.last_path_publish = mono
            self.path_pub.publish(self.path)

    def maybe_append_path_pose(self, odom, stamp):
        should_append = self.last_path_x is None
        if not should_append:
            dx = self.x - self.last_path_x
            dy = self.y - self.last_path_y
            dyaw = math.atan2(
                math.sin(self.yaw - self.last_path_yaw),
                math.cos(self.yaw - self.last_path_yaw),
            )
            should_append = (
                math.hypot(dx, dy) >= self.path_min_distance
                or abs(dyaw) >= self.path_min_yaw
            )

        if not should_append:
            self.path.header.stamp = stamp
            return

        pose = PoseStamped()
        pose.header = odom.header
        pose.pose = odom.pose.pose
        self.path.header.stamp = stamp
        self.path.poses.append(pose)
        self.last_path_x = self.x
        self.last_path_y = self.y
        self.last_path_yaw = self.yaw
        if len(self.path.poses) > self.path_max_poses:
            self.path.poses = self.path.poses[-self.path_max_poses:]


def main(args=None):
    rclpy.init(args=args)
    node = OdomPublisher()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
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
