from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    package_share = get_package_share_directory('orphbot')
    urdf_path = f'{package_share}/urdf/robot.urdf.xacro'
    config_path = f'{package_share}/config/orphbot.yaml'
    max_pwm = LaunchConfiguration('max_pwm')
    use_imu = LaunchConfiguration('use_imu')
    use_oled = LaunchConfiguration('use_oled')
    use_servo = LaunchConfiguration('use_servo')
    robot_description = ParameterValue(
        Command(['xacro ', urdf_path]),
        value_type=str,
    )

    return LaunchDescription([
        DeclareLaunchArgument('max_pwm', default_value='0.35'),
        DeclareLaunchArgument('use_imu', default_value='true'),
        DeclareLaunchArgument('use_oled', default_value='true'),
        DeclareLaunchArgument('use_servo', default_value='false'),
        Node(
            package='tf2_ros',
            executable='static_transform_publisher',
            name='map_to_odom_publisher',
            arguments=[
                '--x', '0', '--y', '0', '--z', '0',
                '--roll', '0', '--pitch', '0', '--yaw', '0',
                '--frame-id', 'map', '--child-frame-id', 'odom',
            ],
        ),
        Node(
            package='orphbot',
            executable='robot_description_publisher',
            name='robot_description_publisher',
            output='screen',
            parameters=[{'robot_description': robot_description}],
        ),
        Node(
            package='orphbot',
            executable='odom_publisher',
            name='odom_publisher',
            output='screen',
            parameters=[config_path],
        ),
        Node(
            package='orphbot',
            executable='mpu6050_node',
            name='mpu6050_node',
            output='screen',
            condition=IfCondition(use_imu),
            parameters=[config_path],
        ),
        Node(
            package='orphbot',
            executable='oled_fluid',
            name='oled_fluid',
            output='screen',
            condition=IfCondition(use_oled),
            parameters=[config_path],
        ),
        Node(
            package='orphbot',
            executable='motor_driver',
            name='motor_driver',
            output='screen',
            parameters=[
                config_path,
                {'max_pwm': ParameterValue(max_pwm, value_type=float)},
            ],
        ),
        Node(
            package='orphbot',
            executable='tcp_teleop_bridge',
            name='tcp_teleop_bridge',
            output='screen',
            parameters=[config_path],
        ),
        Node(
            package='orphbot',
            executable='servo_controller',
            name='servo_controller',
            output='screen',
            condition=IfCondition(use_servo),
            parameters=[config_path],
        ),
    ])
