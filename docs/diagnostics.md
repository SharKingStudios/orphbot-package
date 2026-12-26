# Current Verified Status

As of July 29, 2026:

- The robot is a Raspberry Pi Zero 2 W Rev 1.0.
- It is running Ubuntu 24.04.4 LTS, `aarch64`, `64`-bit.
- SSH works from the laptop to `ubuntu@orphbot.local` and `ubuntu@10.0.0.99`.
- `/boot/firmware/config.txt` now has `dtparam=i2c_arm=on` and `dtparam=i2c_arm_baudrate=100000`.
- `/dev/i2c-1` exists and `i2cdetect -y 1` shows the MPU6050 at `0x68`.
- Direct `WHO_AM_I` register read returns `0x68`.
- `mpu6050_node` publishes real `/imu/data_raw` data.
- Robot-side `colcon build --symlink-install` succeeds.
- Full robot bringup starts `robot_description_publisher`, `motor_driver`, `mpu6050_node`, and `odom_publisher` successfully.
- Low-speed forward `/cmd_vel` commands and explicit stop commands were published successfully from both robot shell and WSL. Physical wheel direction still needs operator confirmation.

See `docs/runbook.md` for the concise current procedure from fresh install to teleop/RViz.

# OrphBot Diagnostics

This log captures the working state before and during package bringup. Commands were run from WSL Ubuntu 24.04 unless noted.

## Baseline Repo State

Local repo path:

```bash
/home/logan/orphbot_ws/src/orphbot-package
```

Remote:

```bash
origin git@github.com:sharkingstudios/orphbot-package.git
```

Git state at start:

```bash
## main...origin/main
cde73a9 (HEAD -> main, origin/main, origin/HEAD) Create initial ROS 2 orphbot package
44cedee Initial commit
```

Initial files were a minimal ROS 2 Python package skeleton:

```text
README.md
orphbot/package.xml
orphbot/setup.py
orphbot/setup.cfg
orphbot/orphbot/__init__.py
orphbot/resource/orphbot
orphbot/test/test_copyright.py
orphbot/test/test_flake8.py
orphbot/test/test_pep257.py
```

Initial `package.xml` already listed the core ROS dependencies:

```text
rclpy
geometry_msgs
sensor_msgs
nav_msgs
tf2_ros
robot_description_publisher
xacro
```

Initial `setup.py` had no console scripts and did not install launch, URDF, RViz, config, or docs files.

## Local Build Check

Requested command:

```bash
cd ~/orphbot_ws
source /opt/ros/jazzy/setup.bash
rosdep install --from-paths src -y --ignore-src
colcon build --symlink-install
source install/setup.bash
ros2 pkg list | grep orphbot
```

Result:

```text
bash: line 1: rosdep: command not found
```

Follow-up build without `rosdep`:

```bash
cd ~/orphbot_ws
source /opt/ros/jazzy/setup.bash
colcon build --symlink-install
source install/setup.bash
ros2 pkg list | grep orphbot
```

Result:

```text
Starting >>> orphbot
Finished <<< orphbot [0.83s]

Summary: 1 package finished [0.95s]
orphbot
```

The initial skeleton package built locally.

## Robot SSH State

Target:

```bash
ssh ubuntu@orphbot.local
```

Name resolution from WSL:

```text
10.0.0.99 orphbot.local
```

First SSH attempt failed because WSL could not prompt for the new host key:

```text
Host key verification failed.
```

Verbose SSH showed the robot presented this host key:

```text
ssh-ed25519 SHA256:LDn2Qq7cOy/+9IyRNFEQOUp/YoD5/RbtJyiN4rFo1qY
```

After using `StrictHostKeyChecking=accept-new`, the host key was added, but login still failed:

```text
Warning: Permanently added 'orphbot.local' (ED25519) to the list of known hosts.
ubuntu@orphbot.local: Permission denied (publickey,password).
```

Historical note: SSH initially reached the robot but authentication was not available. This was later fixed by adding the laptop public key to the robot authorized keys file.

## Historical Planned IMU Checks

These were the planned checks before SSH authentication was fixed. They have now been run; see the current status and robot bringup sections below.

```bash
hostname
uname -a
cat /etc/os-release
echo "RMW=$RMW_IMPLEMENTATION"
echo "DOMAIN=$ROS_DOMAIN_ID"
echo "LOCALHOST=$ROS_LOCALHOST_ONLY"
ls -l /dev/i2c* || true
groups
grep -n "i2c" /boot/firmware/config.txt || true
i2cdetect -y 1 || true
sudo i2cdetect -y 1 || true
for b in /dev/i2c-*; do n=${b#/dev/i2c-}; echo "Bus $n"; sudo i2cdetect -y "$n"; done
```

Expected MPU6050 addresses:

```text
AD0 -> GND: 0x68
AD0 -> 3V3: 0x69
```

If `/dev/i2c-1` exists and scans show all `--`, the Pi I2C bus is enabled but the MPU6050 is not responding. Recheck power, ground, SDA/SCL orientation, AD0, solder joints/header continuity, and module voltage compatibility.


## Implementation Summary

Implemented package files:

```text
orphbot/orphbot/motor_driver.py
orphbot/orphbot/keyboard_teleop.py
orphbot/orphbot/simple_auton.py
orphbot/orphbot/odom_publisher.py
orphbot/orphbot/mpu6050_node.py
orphbot/launch/bringup.launch.py
orphbot/launch/auton.launch.py
orphbot/launch/rviz.launch.py
orphbot/urdf/robot.urdf.xacro
orphbot/rviz/orphbot.rviz
orphbot/config/orphbot.yaml
README.md
```

Notes:

- No joint state publisher was added. The wheel links use fixed joints in URDF so `robot_description_publisher` does not need `/joint_states`.
- Odometry is command-based dead reckoning from `/cmd_vel`. It publishes `/odom`, `/path`, and TF from `odom` to `base_link`.
- The IMU node is part of bringup by default and reports clear errors if I2C or the MPU6050 is unavailable.
- The motor driver uses Raspberry Pi GPIO directly and is intended to run on the robot.

## Local Validation After Implementation

Python syntax check:

```bash
cd ~/orphbot_ws/src/orphbot-package
python3 -m py_compile orphbot/orphbot/*.py orphbot/launch/*.launch.py
```

Result: passed.

URDF/xacro check:

```bash
cd ~/orphbot_ws/src/orphbot-package
source /opt/ros/jazzy/setup.bash
xacro orphbot/urdf/robot.urdf.xacro >/tmp/orphbot_robot.urdf
```

Result: passed.

Workspace build:

```bash
cd ~/orphbot_ws
source /opt/ros/jazzy/setup.bash
colcon build --symlink-install
```

Result:

```text
Starting >>> orphbot
Finished <<< orphbot [0.56s]

Summary: 1 package finished [0.61s]
```

Motor runtime test:

The motor driver now uses real Raspberry Pi GPIO only. Do not run it on the laptop. First runtime validation must happen on the robot with the wheels off the ground and `max_pwm:=0.35`.

Local IMU startup check:

```bash
ros2 run orphbot mpu6050_node
```

Result on WSL laptop:

```text
No SMBus module found. Install python3-smbus or python3-smbus2 on the Pi.
```

This is expected off the Raspberry Pi and confirms the node fails with a clear message.

## Historical Robot SSH Blocker

Direct PowerShell SSH check:

```powershell
ssh -o BatchMode=yes -o ConnectTimeout=8 ubuntu@orphbot.local hostname
```

Result:

```text
ubuntu@orphbot.local: Permission denied (publickey,password).
```

WSL SSH check after accepting the host key showed the same authentication failure. At this historical point these checks were unverified:

- OS and kernel on the Pi.
- ROS environment variables on the Pi.
- Whether the repo is present and current on the Pi.
- Whether `/dev/i2c-1` exists.
- Whether `/boot/firmware/config.txt` contains the required I2C settings.
- Whether user `ubuntu` is in the `i2c` group.
- Whether `i2cdetect -y 1` differs with `sudo`.
- Whether the MPU6050 appears on bus 0, bus 1, or any other bus.

## Current IMU Diagnosis

Previous information says `i2cdetect -y 1` returned a valid grid containing only `--`. That means the I2C controller existed and scanned, but no device acknowledged on bus 1.

Most likely causes to resolve for the guide:

1. MPU6050 board is not powered at its actual VCC/GND pins.
2. SDA and SCL are swapped or not making contact.
3. AD0 is floating or tied differently than expected. GND should produce `0x68`; 3V3 should produce `0x69`.
4. Header solder joints or jumper continuity are bad.
5. Breakout board voltage behavior is incompatible with Pi 3.3 V I2C logic.
6. The MPU6050 module is damaged.

Do not recommend 5 V power unless the exact breakout is confirmed 5 V compatible and does not pull SDA/SCL up to 5 V.


## Final Local Test Pass

After style cleanup and dependency cleanup:

```bash
cd ~/orphbot_ws
source /opt/ros/jazzy/setup.bash
colcon build --symlink-install
colcon test --packages-select orphbot --event-handlers console_direct+
```

Result:

```text
Summary: 1 package finished [0.64s]
2 passed, 1 skipped in 0.16s
```

`test_copyright.py` was skipped by the generated ROS 2 package test setup. `test_flake8.py` and `test_pep257.py` passed.


## Robot Bringup Session - July 29, 2026

SSH authentication was fixed by adding the laptop public key to `~/.ssh/authorized_keys` on the robot. Direct PowerShell SSH then worked:

```powershell
ssh ubuntu@orphbot.local hostname
```

Result:

```text
orphbot
```

Robot OS:

```text
hostname: orphbot
Ubuntu 24.04.4 LTS
kernel: 6.8.0-1057-raspi
aarch64 Raspberry Pi
```

ROS environment variables were not set by default in the SSH shell:

```text
RMW=
DOMAIN=
LOCALHOST=
```

For guide runs, set:

```bash
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export ROS_DOMAIN_ID=17
export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
unset ROS_LOCALHOST_ONLY
```

Robot I2C state:

```text
/dev/i2c-1 exists
/dev/i2c-2 exists
ubuntu is in the i2c group
/boot/firmware/config.txt contains dtparam=i2c_arm=on
/boot/firmware/config.txt currently contains dtparam=i2c_arm_baudrate=50000
```

`i2cdetect -y 1` now shows the MPU6050 at `0x68`:

```text
60: -- -- -- -- -- -- -- -- 68 -- -- -- -- -- -- --
```

Direct SMBus check:

```bash
python3 -c 'from smbus2 import SMBus; b=SMBus(1); print(hex(b.read_byte_data(0x68,0x75)))'
```

Actual result from the register read was:

```text
0x68
```

The Python libraries needed by the hardware nodes are available on the robot:

```text
gpiozero=ok
lgpio=ok
smbus2=ok
```

`python3-smbus` is not installed, but `smbus2` is installed and the node supports it. The guide now installs `python3-smbus2`.

Robot repo update and build:

```bash
cd ~/orphbot_ws/src/orphbot-package
git pull
cd ~/orphbot_ws
source /opt/ros/jazzy/setup.bash
colcon build --symlink-install
```

Result:

```text
Updating cde73a9..3115046
Fast-forward
Starting >>> orphbot
Finished <<< orphbot [16.3s]
Summary: 1 package finished [18.4s]
```

Installed robot executables:

```text
orphbot keyboard_teleop
orphbot motor_driver
orphbot mpu6050_node
orphbot odom_publisher
orphbot simple_auton
```

ROS IMU node verification:

```bash
ros2 run orphbot mpu6050_node
ros2 topic echo /imu/data_raw --once
```

Result: `/imu/data_raw` published a real IMU sample. Example values:

```text
frame_id: imu_link
angular_velocity.x: 0.13509647797879773
angular_velocity.y: 0.0019984686091538122
angular_velocity.z: -0.004529862180748642
linear_acceleration.x: -0.26336218261718747
linear_acceleration.y: -0.24181436767578124
linear_acceleration.z: 9.215282189941405
```

Current IMU conclusion: the MPU6050 is detected and publishing through ROS. For the final guide setup, change the I2C baud rate to `100000` and reboot:

```bash
sudo sed -i 's/^dtparam=i2c_arm_baudrate=.*/dtparam=i2c_arm_baudrate=100000/' /boot/firmware/config.txt
sudo reboot
```

## Real Motor Bringup Still Needed

The robot build is complete and the IMU works. The remaining robot-side validation is to run bringup with the robot on a stand, then publish one conservative `/cmd_vel` command and verify all wheels spin in the intended directions. Do not publish drive commands until the operator has confirmed the robot is safe on the stand.


## Post-Reboot I2C Fix Verification

The robot password was provided for sudo. The I2C baud rate was changed from `50000` to `100000`:

```bash
sudo sed -i 's/^dtparam=i2c_arm_baudrate=.*/dtparam=i2c_arm_baudrate=100000/' /boot/firmware/config.txt
sudo reboot
```

After reboot:

```text
/boot/firmware/config.txt:
11:dtparam=i2c_arm=on
12:dtparam=i2c_arm_baudrate=100000

i2cdetect -y 1:
60: -- -- -- -- -- -- -- -- 68 -- -- -- -- -- -- --

WHO_AM_I register:
0x68
```

Post-reboot ROS IMU check published `/imu/data_raw` successfully. Example values:

```text
frame_id: imu_link
angular_velocity.x: 0.13669525286612078
angular_velocity.y: 0.001732006127933304
angular_velocity.z: -0.005462480865020421
linear_acceleration.x: -0.08858546142578125
linear_acceleration.y: -0.239420166015625
linear_acceleration.z: 9.291896643066405
```

## Full Robot Bringup Verification

Robot bringup was run on the Pi with real GPIO and the robot on a stand:

```bash
source /opt/ros/jazzy/setup.bash
source ~/orphbot_ws/install/setup.bash
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
export ROS_DOMAIN_ID=17
export ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
unset ROS_LOCALHOST_ONLY
ros2 launch orphbot bringup.launch.py max_pwm:=0.35
```

All bringup nodes reached ready state:

```text
robot_description_publisher: Publishing STL robot description for RViz
motor_driver: Motor driver ready, max_pwm=0.35
mpu6050_node: MPU6050 publishing from bus 1, address 0x68
odom_publisher: Command-based odometry publisher ready
```

A controlled forward command was published and followed by an explicit stop:

```bash
ros2 topic pub /cmd_vel geometry_msgs/msg/Twist "{linear: {x: 0.12}, angular: {z: 0.0}}" -r 10 -t 20 -w 0 --keep-alive 0.1
ros2 topic pub /cmd_vel geometry_msgs/msg/Twist "{linear: {x: 0.0}, angular: {z: 0.0}}" --once -w 0 --keep-alive 0.1
```

The publisher sent 20 forward messages and one stop message. Awaiting operator observation for wheel direction. If a side spins backward during the forward command, flip that side with `invert_left` or `invert_right` in `orphbot/config/orphbot.yaml`, rebuild, and retest.

Several `robot_description_publisher` processes were orphaned by earlier interrupted automated tests and were stopped by exact PID. A clean `ps` check afterward showed no leftover bringup processes.


## WSL Teleop Networking Diagnosis

User reported that laptop teleop from WSL did nothing. Diagnosis:

- Robot bringup was running and healthy.
- WSL had mirrored networking enabled in `%UserProfile%\.wslconfig`.
- WSL could resolve `orphbot.local` to `10.0.0.99` and had LAN addresses on `10.0.0.0/24`.
- A fresh WSL shell did not have ROS environment variables set.
- With ROS env set inline, WSL still only saw local topics (`/parameter_events`, `/rosout`) and not robot topics.
- Windows Hyper-V firewall for WSL showed `DefaultInboundAction: Block`.

Likely cause: inbound UDP DDS discovery/data packets from the robot were blocked before reaching WSL. This explains why teleop launched but robot motion did not happen.

Attempted fix from non-admin PowerShell failed with `Access is denied`, so the rule must be created from Administrator PowerShell:

```powershell
New-NetFirewallHyperVRule `
  -Name "OrphBot-ROS2-DDS-from-10.0.0.99" `
  -DisplayName "OrphBot ROS 2 DDS from robot" `
  -Direction Inbound `
  -VMCreatorId "{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}" `
  -Protocol UDP `
  -RemoteAddresses 10.0.0.99 `
  -Action Allow `
  -Enabled True
```

After creating the rule, retest from WSL while robot bringup is running:

```bash
source ~/.bashrc
source /opt/ros/jazzy/setup.bash
source ~/orphbot_ws/install/setup.bash
ros2 daemon stop
ros2 topic list --no-daemon --spin-time 5
```

Expected result: WSL sees `/cmd_vel`, `/odom`, `/path`, `/imu/data_raw`, `/robot_description`, `/tf`, and `/tf_static`. This worked only after pinning Cyclone DDS to WSL `eth0` with `orphbot/config/cyclonedds_wsl.xml`; without that file WSL only saw local topics.


## WSL Discovery Follow-Up

After the scoped Hyper-V firewall rule was added, WSL discovery still needed Cyclone DDS to be pinned to the LAN-facing WSL interface. WSL route check:

```text
10.0.0.99 dev eth0 src 10.0.0.49
```

The working WSL Cyclone config is now tracked at `orphbot/config/cyclonedds_wsl.xml`:

```xml
<CycloneDDS xmlns='https://cdds.io/config'>
  <Domain Id='any'>
    <General>
      <Interfaces>
        <NetworkInterface name='eth0' multicast='true' />
      </Interfaces>
      <AllowMulticast>true</AllowMulticast>
    </General>
  </Domain>
</CycloneDDS>
```

Do not include `allow_multicast` as a `NetworkInterface` attribute. The installed Cyclone DDS rejected that attribute.

With this config sourced through `orphbot/config/wsl_env.sh`, WSL discovered the full robot graph:

```text
/cmd_vel [geometry_msgs/msg/Twist]
/imu/data_raw [sensor_msgs/msg/Imu]
/joint_states [sensor_msgs/msg/JointState]
/odom [nav_msgs/msg/Odometry]
/path [nav_msgs/msg/Path]
/robot_description [std_msgs/msg/String]
/tf [tf2_msgs/msg/TFMessage]
/tf_static [tf2_msgs/msg/TFMessage]
```

Later, while old robot bringup was still running and SSH was wedged at banner exchange, WSL again only saw local topics. Reboot the robot and retest from a clean bringup if that happens.


## Final WSL Teleop Networking Verification

After rebooting the robot, pulling commit `346329b`, rebuilding on the robot, and starting bringup with `robot_env.sh`, WSL discovery worked using `wsl_env.sh`.

Robot bringup env:

```text
ROS_DOMAIN_ID=17
ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
```

WSL env:

```text
ROS_DOMAIN_ID=17
ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET
CYCLONEDDS_URI=file:///home/logan/orphbot_ws/src/orphbot-package/orphbot/config/cyclonedds_wsl.xml
RMW_IMPLEMENTATION=rmw_cyclonedds_cpp
```

WSL discovered the full graph:

```text
/cmd_vel [geometry_msgs/msg/Twist]
/imu/data_raw [sensor_msgs/msg/Imu]
/joint_states [sensor_msgs/msg/JointState]
/odom [nav_msgs/msg/Odometry]
/path [nav_msgs/msg/Path]
/robot_description [std_msgs/msg/String]
/tf [tf2_msgs/msg/TFMessage]
/tf_static [tf2_msgs/msg/TFMessage]
```

WSL then published a low-speed forward command and stop:

```bash
ros2 topic pub /cmd_vel geometry_msgs/msg/Twist '{linear: {x: 0.12}, angular: {z: 0.0}}' -r 10 -t 20 -w 1 --max-wait-time-secs 8 --keep-alive 0.5
ros2 topic pub /cmd_vel geometry_msgs/msg/Twist '{linear: {x: 0.0}, angular: {z: 0.0}}' --once -w 1 --max-wait-time-secs 8 --keep-alive 0.5
```

The WSL publisher matched a subscriber and printed all 20 forward messages plus the stop message. Robot bringup was stopped afterward and no bringup processes were left running. Awaiting operator observation for wheel direction.


## RViz Map Frame And One-Direction Motor Follow-Up

User reported RViz sees nothing because `map` does not exist. Fix applied locally:

- `bringup.launch.py` now starts `tf2_ros/static_transform_publisher` for an identity `map -> odom` transform.
- Default odometry and IMU publish rates were reduced to 10 Hz and 20 Hz respectively because the Pi Zero 2 W was CPU-bound at 30 Hz odom and 50 Hz IMU.
- `orphbot.rviz` now uses fixed frame `map`.
- This `map` is only a visualization/world frame equal to `odom`; it is not a SLAM map.

User also reported one motor only spins one direction and yellow TT motors need higher velocity. Diagnosis:

- A TT DC motor should reverse when polarity reverses.
- One-direction behavior points to one DRV8833 input leg, one GPIO wire, one solder joint, or one driver channel not working.
- Added `ros2 run orphbot motor_test <motor> --pwm 0.55 --seconds 1.5` to test one motor forward and reverse with bringup stopped so the diagnostic owns the GPIO pins.
- Use the test to determine whether the failure follows the motor/wiring or stays with the DRV8833 channel.


## Verification After Map Frame And Motor Diagnostic Changes

Commits deployed to the robot:

```text
15b4a0b Add RViz map frame and motor diagnostic
665cb9f Tune ROS publish rates for Pi Zero 2 W
```

Robot update/build command used:

```bash
cd ~/orphbot_ws/src/orphbot-package
git pull --ff-only
cd ~/orphbot_ws
source /opt/ros/jazzy/setup.bash
colcon build --symlink-install
```

Robot bringup was restarted with:

```bash
source /opt/ros/jazzy/setup.bash
source ~/orphbot_ws/install/setup.bash
source ~/orphbot_ws/src/orphbot-package/orphbot/config/robot_env.sh
ros2 launch orphbot bringup.launch.py max_pwm:=0.35
```

Launch log confirmed:

```text
map_to_odom_publisher: from 'map' to 'odom'
robot_description_publisher: Publishing STL robot description for RViz
motor_driver: Motor driver ready, max_pwm=0.35
mpu6050_node: MPU6050 publishing from bus 1, address 0x68
odom_publisher: Command-based odometry publisher ready
```

WSL verification command:

```bash
cd ~/orphbot_ws
source /opt/ros/jazzy/setup.bash
source install/setup.bash
source ~/orphbot_ws/src/orphbot-package/orphbot/config/wsl_env.sh
ros2 topic list --no-daemon --spin-time 10 -t
ros2 run tf2_ros tf2_echo map odom
ros2 run tf2_ros tf2_echo map base_link
```

WSL saw `/cmd_vel`, `/imu/data_raw`, `/odom`, `/path`, `/robot_description`, `/tf`, and `/tf_static`. `tf2_echo` resolved `map -> odom` and `map -> base_link`, so RViz should no longer fail because `map` does not exist. The first line from `tf2_echo` can still say it is waiting before DDS discovery finishes; the transform output after that is the important part.

The real motor diagnostic was run on the robot with bringup stopped:

```bash
ros2 run orphbot motor_test left_front --pwm 0.55 --seconds 1.5 --pause 0.8
ros2 run orphbot motor_test left_rear --pwm 0.55 --seconds 1.5 --pause 0.8
ros2 run orphbot motor_test right_front --pwm 0.55 --seconds 1.5 --pause 0.8
ros2 run orphbot motor_test right_rear --pwm 0.55 --seconds 1.5 --pause 0.8
```

Software-side result: all four commands completed both phases and stopped without GPIO or ROS errors. Hardware-side result still needs the operator observation: record which named motor failed, and whether it failed during phase 1, phase 2, or both.


## Teleop, Odom, RViz, CAD, And License Follow-Up

Changes made after live robot testing:

- Laptop `keyboard_teleop` is now hold-to-drive. It republishes the active command at 10 Hz while W/S/A/D key repeats are arriving, drains buffered terminal input each loop, and sends a three-message stop burst when the key stream times out or the operator presses `X`/Space/`Q`.
- `odom_publisher` now has its own `cmd_timeout` parameter, default `0.55` seconds. If command input stops, odometry publishes zero twist and stops integrating pose. This mirrors the motor watchdog so RViz path movement does not continue after the robot has stopped.
- Path publishing is less noisy: the pose list only grows after meaningful translation or yaw change, but `/path` is still published at the odom rate for RViz.
- RViz was reduced to RobotModel, Origin axes, and Path only.
- URDF launch now uses `orphbot/meshes/orphbot_body.stl` automatically when present, with STEP CAD sources kept under `orphbot/cad/`. STEP still needs to be exported or converted to STL because RViz/URDF does not directly render STEP.
- Added a root MIT `LICENSE` file.


## Verification After Teleop/Odom/RViz Update

Commit deployed to the robot:

```text
99748a1 Improve teleop odom and RViz workflow
```

Robot was fast-forwarded, rebuilt with `colcon build --symlink-install`, and bringup restarted. Launch log confirmed `map_to_odom_publisher`, `robot_description_publisher`, `odom_publisher`, `mpu6050_node`, and `motor_driver` all started.

WSL still discovered `/cmd_vel`, `/imu/data_raw`, `/odom`, `/path`, `/robot_description`, `/tf`, and `/tf_static`; `tf2_echo map odom` resolved after DDS discovery.

Odom timeout was verified by publishing three real `/cmd_vel` forward messages at `linear.x=0.16`, then not publishing an immediate stop. A robot-side `/odom` sample after the timeout reported:

```text
linear.x=0.0000
angular.z=0.0000
```

An explicit zero `/cmd_vel` was published afterward as cleanup. This verifies odometry no longer keeps integrating forever after the robot motor watchdog has stopped the drivetrain.


## STL-Only Robot Model And GUI Teleop Follow-Up

User added `orphbot/meshes/orphbot_body.stl`. The STL is binary, about 75 MB, and its bounds are approximately `208 x 264 x 48`, so the URDF uses scale `0.001 0.001 0.001` to convert millimeters to meters.

Changes made:

- Removed the URDF box fallback, `base_footprint`, wheel links, and `imu_link`; the robot model now publishes one visual-only link, `base_link`, from the STL only.
- Kept `odom_publisher` as the source of `odom -> base_link`; removing `base_footprint` avoids the RViz warning about no transform from `base_footprint` to `map`.
- Restored the RViz grid and added separate `Origin` axes at `map` plus `Robot Axes` at `base_link` so the robot axes can be shown/hidden independently.
- Replaced terminal teleop with Tk GUI teleop because terminal stdin receives text/key-repeat characters, not real key-up events. The GUI uses `KeyPress`/`KeyRelease` events with a small release debounce for WSL/X key-repeat behavior.
- Added `python3-tk` as a laptop dependency for the teleop window.


## Robot Description Publisher Follow-Up

`robot_state_publisher` was removed from bringup because the STL-only URDF has no joints and does not need fixed-link TF publication. A small `robot_description_publisher` node now publishes `/robot_description` with transient-local QoS for RViz. The TF tree is only `map -> odom -> base_link`, where `map -> odom` comes from the static transform publisher and `odom -> base_link` comes from `odom_publisher`.

This also removes the unnecessary `/joint_states` subscription/topic created by `robot_state_publisher`.


## Verification After Robot Description Publisher Update

Commits deployed to the robot:

```text
2912cf5 Use STL robot model and GUI teleop events
628f146 Make robot URDF visual STL only
b85347b Publish robot description without joint states
```

Robot was fast-forwarded, rebuilt, and bringup restarted. Launch log confirmed:

```text
map_to_odom_publisher: from 'map' to 'odom'
robot_description_publisher: Publishing STL robot description for RViz
motor_driver: Motor driver ready, max_pwm=0.35
mpu6050_node: MPU6050 publishing from bus 1, address 0x68
odom_publisher: Command-based odometry publisher ready
```

The previous KDL root-link inertia warning is gone because the URDF is now visual-only. WSL topic discovery now shows no `/joint_states` topic. `/robot_description` has one transient-local publisher and RViz has a matching transient-local subscription.

A transient-local WSL subscriber sampled `/robot_description` and verified:

```text
has_stl True
has_base_footprint False
has_wheel False
has_imu_link False
```

WSL also resolved `map -> base_link` with `tf2_echo`. Tk is installed in WSL (`Tk 8.6`) for the GUI teleop window.


## Development Robot Notes

Setup and networking details specific to the development robot and its laptop.

- The development Pi was reached at `orphbot.local` or its DHCP address (`10.0.0.99` on home LAN, `192.168.137.x` on the laptop hotspot). Find the hotspot lease by MAC address rather than assuming an address.
- SSH was enabled on the first boot by an empty `ssh` file on the boot partition, and the boot-partition cloud-init seed was edited to join the hotspot. This worked for the development robot but is not required; Raspberry Pi Imager's SSH and Wi-Fi options cover the same setup.
- The development robot's login password was the Ubuntu default during setup and was changed afterward. Do not record it in the repo.
- Earlier IMU history: the bus showed no device, then the MPU6050 appeared at `0x68` after the Pi I2C baud rate was set to `100000`. A Pi config with `50000` had also been in place at one point.
- One-direction motor history: the development robot's `left_front` pins were `[5, 6]` before the PCB alignment commit `56a85e4`, which changed the pair to `[6, 13]`. After alignment, a one-direction motor was diagnosed with `motor_test` at `0.55` PWM, starting around that value because the yellow TT motors needed more PWM than the earlier `0.35` default.
- WSL firewall rule for the development robot used `10.0.0.99` in the rule name and `-RemoteAddresses`. The runbook uses `<robot-ip>` placeholders.
- WSL Cyclone DDS pin: `orphbot/config/cyclonedds_wsl.xml` names `eth0`, which matched the development laptop's WSL LAN interface (`ip route get 10.0.0.99` showed `dev eth0`).

## MPU6050 Status - December 8, 2026

Hardware status after the robot was power-cycled and reconnected to the laptop hotspot:

- The Pi was reachable by SSH, running Ubuntu 24.04 on a Pi Zero 2 W, with `/dev/i2c-1` present and the `ubuntu` user in the `i2c` group.
- `/boot/firmware/config.txt` still had the reversible 10 kHz test active: `dtparam=i2c_arm_baudrate=10000` and `dtoverlay=i2c1,pins_2_3`. The earlier `.before-10khz-i2c-test` backup holds the `100000` setting.
- `i2cdetect -y 1` showed no acknowledged addresses, and `i2cget -y 1 0x68 0x75` returned `Read failed`. A later scan showed the same result, so the 10 kHz test was negative.
- The passive Arduino Mega observer on pins 20 (SDA) and 21 (SCL) was captured on COM3 during scans. SCL went low thousands of times per 100 ms window, but SDA_low stayed at `0` in every window, and SDA read high when idle.

Interpretation:

- The Pi is clocking SCL on the bus, so the I2C controller and pin mux are active.
- SDA never goes low at the observer. A Pi master must drive SDA low for address bits, and the MPU6050 must pull SDA low to acknowledge. Neither happened.
- This points to the SDA path, sensor power, or sensor connection, not the Pi's I2C software. Checks, in order: Pi pin 3 is seated in the header and reaches the MPU6050 SDA pin with continuity; the observer's SDA lead is on the same net as Pi pin 3; the MPU6050 VCC measures 3.3 V with GND continuity; AD0 is tied to GND.
- The PCB alignment commit `56a85e4` also added an OLED on the same bus at `0x3C`, and the OLED is not connected. That should not stop an MPU6050 ACK, but leave it out of the bus while testing.

Next steps:

- Restore the 100 kHz baud rate after the hardware check: copy `/boot/firmware/config.txt.before-10khz-i2c-test` back to `/boot/firmware/config.txt`, or set `dtparam=i2c_arm_baudrate=100000`, then reboot.
- Re-run `i2cdetect -y 1` and the `WHO_AM_I` read after the physical check.

## Home LAN and Waypoint guide check — December 24, 2026

- The development Pi joined the normal home LAN, and WSL2 mirrored networking
  reached it without a hotspot relay. The Pi's former hotspot-only Cyclone DDS
  configuration prevented its local IMU subscriber from receiving samples;
  the Pi-only `lan.conf` systemd drop-in now uses domain 17 and normal subnet
  discovery. The OLED's IMU counter began reporting received samples after the
  change. The original service file remains in place.
- A scoped Hyper-V UDP rule for domain 17 and the home subnet was installed
  for the WSL test. The multicast-only discovery did not find the robot in this
  WSL/LAN setup; setting `ROS_STATIC_PEERS` to its current LAN address worked.
  The precise cause was not isolated to the network, Windows, WSL, or firewall.
  A stale ROS daemon also masked valid data until commands used `--no-daemon`.
- WSL received live IMU and odometry messages, and a read-only
  `/motor_driver` parameter request succeeded in both directions. RViz opened
  and the user confirmed the model appeared. The STL's chassis footprint is
  centered near (75, -75) mm in mesh coordinates; the URDF offset now centers
  `base_link` on the chassis, excluding the forks, and the user confirmed it.
- The published IRL guide recommends standard keyboard teleop publishing
  directly to `/cmd_vel`. This development robot's personal TCP controller
  continuously publishes that same topic, including zeros when idle. Starting
  standard teleop alongside it risks competing commands. Do not treat standard
  teleop or the guide's autonomy sequence as validated on this robot until
  command ownership is addressed and a supervised motor/watchdog test is done.
  Do not launch a second Pi bringup alongside the running service.

### Follow-up measurement

- With mirrored WSL and the Pi on the same home subnet, unicast static-peer
  discovery again worked, while a daemon-free multicast discovery query did
  not. A separate test packet sent from the Pi to the DDS discovery multicast
  group was not observed by a WSL listener. This does not identify whether the
  AP, Windows, WSL, or a firewall filtered it, and does not prove poor signal.
  Ten WSL-to-Pi pings all returned, averaging approximately 5.9 ms. Keep the
  static-peer step as a conditional troubleshooting option, not a universal
  setup requirement. The previous WSL NAT configuration was for a separate
  hotspot experiment and is not part of the home-LAN guide.
- The Pi-specific early OLED helper now runs with restricted root access so it
  can open the root-owned I2C device before udev changes its group. Its runtime
  directory and lock are shared with the `i2c` group so Dozer can take over.
  A power-cycle test recorded the first OLED frame at 15.71 seconds since
  Linux boot and confirmed the helper exited successfully and Dozer started.
  This measurement does not include firmware time before Linux starts.
- A supervised stand test sent normalized forward intent through the runbook's
  `/teleop_cmd` path for two seconds at 35%, then at 60%. `/cmd_vel` showed
  forward followed by zero 0.34 s and 0.28 s respectively after the test
  publisher stopped. The user observed only the front-left wheel moving and
  stopping at both speeds after a hardware change. The other three wheels and
  a successful physical square remain unvalidated; do not infer that ROS
  command delivery alone proves the motors are functioning. The user confirmed
  that W and key release in the WSL `keyboard_teleop` window moved and stopped
  the front-left wheel. The user also pressed P: the autonomous routine started
  but cancelled on a gyro-targeted turn timeout; `/cmd_vel` was subsequently
  verified zero.
