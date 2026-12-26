# OrphBot ROS 2 Package

OrphBot is a small Raspberry Pi Zero 2 W mecanum-drive robot for the Hack Club Waypoint guide. This package provides the real robot bringup nodes, keyboard teleop, Xbox-controller teleop, command-based odometry, an MPU6050 IMU node, an OLED mascot display node, an optional servo node, a gyro-corrected autonomous square, and RViz assets.

The robot can drive from `/cmd_vel`, publish `/odom`, `/path`, TF from `odom` to `base_link`, publish raw IMU data on `/imu/data_raw`, and show an animated mascot on the onboard OLED.

## Hardware

- Raspberry Pi Zero 2 W with Ubuntu 24.04 64-bit
- Two DRV8833 motor driver modules
- Four DC motors with mecanum wheels
- MPU6050 IMU breakout on I2C bus 1
- 0.96 inch 128x64 I2C OLED on the same SDA/SCL bus
- Six SK6812 Mini-E LEDs wired to `LED_DATA`/GPIO18 for future effects
- 9 V battery for motors only
- 5 V buck converter for the Pi only
- Common ground between Pi, motor drivers, battery, buck converter, OLED, and IMU

## Wiring Summary

Use BCM GPIO numbers in software. These pins come from the Orphbot KiCad PCB netlist.

Left DRV8833 (`D1_*`):

| DRV8833 pin | Net | Pi GPIO | Physical pin |
| --- | --- | --- | --- |
| IN1 | `D1_IN1` | GPIO6 | 31 |
| IN2 | `D1_IN2` | GPIO13 | 33 |
| IN3 | `D1_IN3` | GPIO19 | 35 |
| IN4 | `D1_IN4` | GPIO26 | 37 |
| EEP/ULT | unconnected | - | - |

Right DRV8833 (`D2_*`):

| DRV8833 pin | Net | Pi GPIO | Physical pin |
| --- | --- | --- | --- |
| IN1 | `D2_IN1` | GPIO12 | 32 |
| IN2 | `D2_IN2` | GPIO16 | 36 |
| IN3 | `D2_IN3` | GPIO20 | 38 |
| IN4 | `D2_IN4` | GPIO21 | 40 |
| EEP/ULT | unconnected | - | - |

I2C devices:

| Device | Signal | Pi pin |
| --- | --- | --- |
| MPU6050 + OLED | SDA | GPIO2/SDA, physical pin 3 |
| MPU6050 + OLED | SCL | GPIO3/SCL, physical pin 5 |
| MPU6050 + OLED | VCC | 3V3 |
| MPU6050 + OLED | GND | GND |

Accessories:

| Net | Pi GPIO | Physical pin | Use |
| --- | --- | --- | --- |
| `LED_DATA` | GPIO18 | 12 | SK6812 data |
| `GPIO4` | GPIO4 | 7 | spare header |
| `GPIO5` | GPIO5 | 29 | spare header |
| `GPIO9` | GPIO9 | 21 | optional servo signal |

## Flash And SSH

1. Flash Ubuntu Server 24.04 64-bit for Raspberry Pi.
2. On the boot partition, create an empty file named `ssh`.
3. Boot the Pi and find it as `orphbot.local`.
4. SSH in:

```bash
ssh ubuntu@orphbot.local
```

## Install ROS 2 Jazzy

On the robot, install a minimal ROS setup plus robot hardware tools:

```bash
sudo apt update
sudo apt install -y locales software-properties-common curl git
sudo locale-gen en_US en_US.UTF-8
sudo update-locale LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8
export LANG=en_US.UTF-8
sudo add-apt-repository universe
sudo apt update
export ROS_APT_SOURCE_VERSION=$(curl -s https://api.github.com/repos/ros-infrastructure/ros-apt-source/releases/latest | grep -F "tag_name" | awk -F'"' '{print $4}')
curl -L -o /tmp/ros2-apt-source.deb "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ROS_APT_SOURCE_VERSION}/ros2-apt-source_${ROS_APT_SOURCE_VERSION}.$(. /etc/os-release && echo ${UBUNTU_CODENAME:-${VERSION_CODENAME}})_all.deb"
sudo dpkg -i /tmp/ros2-apt-source.deb
sudo apt update
sudo apt install -y ros-jazzy-ros-base ros-jazzy-rmw-cyclonedds-cpp python3-colcon-common-extensions python3-rosdep python3-gpiozero python3-lgpio python3-smbus2 i2c-tools build-essential git
```

On the laptop, install the desktop tools so RViz is available:

```bash
sudo apt update
sudo apt install -y locales software-properties-common curl git
sudo locale-gen en_US en_US.UTF-8
sudo update-locale LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8
export LANG=en_US.UTF-8
sudo add-apt-repository universe
sudo apt update
export ROS_APT_SOURCE_VERSION=$(curl -s https://api.github.com/repos/ros-infrastructure/ros-apt-source/releases/latest | grep -F "tag_name" | awk -F'"' '{print $4}')
curl -L -o /tmp/ros2-apt-source.deb "https://github.com/ros-infrastructure/ros-apt-source/releases/download/${ROS_APT_SOURCE_VERSION}/ros2-apt-source_${ROS_APT_SOURCE_VERSION}.$(. /etc/os-release && echo ${UBUNTU_CODENAME:-${VERSION_CODENAME}})_all.deb"
sudo dpkg -i /tmp/ros2-apt-source.deb
sudo apt update
sudo apt install -y ros-jazzy-desktop ros-jazzy-rmw-cyclonedds-cpp ros-jazzy-joy ros-jazzy-teleop-twist-joy python3-colcon-common-extensions python3-rosdep python3-tk git
```

Initialize `rosdep` once per machine if it has not been initialized:

```bash
sudo rosdep init
rosdep update
```

## ROS Networking

Set the same ROS networking variables on both laptop and robot:

```bash
# Use the env scripts after cloning/building:
# Robot: source ~/orphbot_ws/src/orphbot-package/orphbot/config/robot_env.sh
# WSL laptop: source ~/orphbot_ws/src/orphbot-package/orphbot/config/wsl_env.sh
```

For convenience, add those lines to `~/.bashrc` on both machines. The robot should have this block near the end of `~/.bashrc`:

```bash
# OrphBot ROS 2 networking
# Use the env scripts after cloning/building:
# Robot: source ~/orphbot_ws/src/orphbot-package/orphbot/config/robot_env.sh
# WSL laptop: source ~/orphbot_ws/src/orphbot-package/orphbot/config/wsl_env.sh
```


## Windows WSL Networking

For Windows laptops, run Ubuntu 24.04 in WSL 2. Native Linux users can skip this section.

Create `%UserProfile%\.wslconfig` on Windows:

```ini
[wsl2]
networkingMode=mirrored
```

Restart WSL from PowerShell:

```powershell
wsl --shutdown
```

If WSL can SSH to the robot but `ros2 topic list` does not show robot topics, add this in an Administrator PowerShell window, replacing `10.0.0.99` with the robot IP if needed:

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

## Clone And Build

On each machine:

```bash
mkdir -p ~/orphbot_ws/src
cd ~/orphbot_ws/src
git clone https://github.com/SharKingStudios/orphbot-package.git
cd ~/orphbot_ws
source /opt/ros/jazzy/setup.bash
rosdep install --from-paths src -y --ignore-src
colcon build --symlink-install
source install/setup.bash
```

Update later with:

```bash
cd ~/orphbot_ws/src/orphbot-package
git pull
cd ~/orphbot_ws
colcon build --symlink-install
source install/setup.bash
```

## Run Bringup On The Robot

Put the robot on a stand with the wheels off the ground for first tests. The motor driver talks to the Raspberry Pi GPIO pins, so run bringup on the robot.

```bash
source /opt/ros/jazzy/setup.bash
source ~/orphbot_ws/install/setup.bash
source ~/orphbot_ws/src/orphbot-package/orphbot/config/robot_env.sh
ros2 launch orphbot bringup.launch.py max_pwm:=0.35
```

The bringup starts the motor driver, robot description, odometry, MPU6050 node, OLED mascot, drive controller (`tcp_teleop_bridge`), and a static `map` to `odom` transform for RViz. The drive controller continuously publishes `/cmd_vel`, so send drive input to `/teleop_cmd` instead. It also accepts unauthenticated drive commands on TCP port 8765, so run it only on a trusted network. The servo is off by default; `use_servo:=true` enables it and requires a running `pigpiod`. If the OLED is disconnected, use `use_oled:=false` while debugging. If the IMU is not detected, fix I2C before treating the robot as complete.

For a first controlled motor check from another terminal on the robot, keep the robot on the stand and publish a short slow command:

```bash
source /opt/ros/jazzy/setup.bash
source ~/orphbot_ws/install/setup.bash
source ~/orphbot_ws/src/orphbot-package/orphbot/config/robot_env.sh
ros2 topic pub /teleop_cmd geometry_msgs/msg/Twist "{linear: {x: 0.4}, angular: {z: 0.0}}" -r 10 -t 20 -w 0 --keep-alive 0.1
ros2 topic pub /teleop_cmd geometry_msgs/msg/Twist "{linear: {x: 0.0}, angular: {z: 0.0}}" --once -w 0 --keep-alive 0.1
```

`/teleop_cmd` values are normalized from -1 to 1, not m/s.

## Motor Direction Test

Yellow TT motors may need more than very low PWM to visibly move. With the robot on a stand and bringup stopped, test one motor at a time:

```bash
source /opt/ros/jazzy/setup.bash
source ~/orphbot_ws/install/setup.bash
source ~/orphbot_ws/src/orphbot-package/orphbot/config/robot_env.sh
ros2 run orphbot motor_test left_front --pwm 0.55 --seconds 1.5
```

Repeat with `left_rear`, `right_front`, and `right_rear`. If one motor only spins one direction, check that motor's two DRV8833 input wires, GPIO pins, solder joints, and driver channel.

## Drive From The Laptop

Start robot bringup on the Pi first, then use one of these laptop options with the same ROS environment variables.

Keyboard option:

```bash
source /opt/ros/jazzy/setup.bash
source ~/orphbot_ws/install/setup.bash
source ~/orphbot_ws/src/orphbot-package/orphbot/config/wsl_env.sh
ros2 run orphbot keyboard_teleop
```

Keys: hold `W`/`S` to drive forward/backward, `A`/`D` to strafe left/right, and Left/Right arrows to turn. `P` starts the autonomous square, Space or `X` stops, and `Q` quits. The keyboard teleop opens a small GUI window so it can use real key press and key release events.

Xbox controller option (publishes `/cmd_vel` directly, so it currently conflicts with the drive controller in bringup; do not run both):

```bash
source /opt/ros/jazzy/setup.bash
source ~/orphbot_ws/install/setup.bash
source ~/orphbot_ws/src/orphbot-package/orphbot/config/wsl_env.sh
ls /dev/input/js*
ros2 launch orphbot xbox_teleop.launch.py joy_dev:=/dev/input/js0
```

The Xbox launch uses the standard ROS 2 `joy` driver and `teleop_twist_joy`. Hold the left trigger to enable motion, use the left stick to drive, and hold the right trigger for turbo speed.

## Run RViz From The Laptop

```bash
source /opt/ros/jazzy/setup.bash
source ~/orphbot_ws/install/setup.bash
source ~/orphbot_ws/src/orphbot-package/orphbot/config/wsl_env.sh
ros2 launch orphbot rviz.launch.py
```

The default RViz view shows the grid, STL robot model, origin axes at `map`, robot axes at `base_link`, and the `/path` trail. The `map` frame is an identity visualization frame equal to `odom`; there is no SLAM map.

## Robot Model Mesh

The URDF requires `orphbot/meshes/orphbot_body.stl` for the robot body. STEP files belong in `orphbot/cad/` as source CAD, but RViz does not directly render STEP through URDF. Export or convert the STEP body to STL, rebuild with `colcon build --symlink-install`, and RViz will use that STL.

## Run Simple Auton

Tell everyone nearby before running autonomy. Keep the robot on a stand for the first run.

With bringup running on the robot, press `P` in the `keyboard_teleop` window. The robot drives a four-leg square with timed sides and gyro-targeted 90 degree turns. Space, `X`, or any drive key cancels it.

Do not use the older `auton.launch.py`; its `/cmd_vel` commands conflict with the drive controller.

## MPU6050 Checks

The MPU6050 is required for the final robot. Start by confirming the bus and address:

```bash
ls -l /dev/i2c*
groups
grep -n "i2c" /boot/firmware/config.txt
i2cdetect -y 1
sudo i2cdetect -y 1
```

`/boot/firmware/config.txt` should include:

```text
dtparam=i2c_arm=on
dtparam=i2c_arm_baudrate=100000
```

If the baud rate is different, set it and reboot:

```bash
sudo sed -i 's/^dtparam=i2c_arm_baudrate=.*/dtparam=i2c_arm_baudrate=100000/' /boot/firmware/config.txt
sudo reboot
```

If AD0 is connected to GND, expect `0x68`. If AD0 is connected to 3V3, expect `0x69`.

If bus 1 shows all `--`, scan every I2C bus:

```bash
for b in /dev/i2c-*; do n=${b#/dev/i2c-}; echo "Bus $n"; sudo i2cdetect -y "$n"; done
```

If no bus shows `68` or `69`, recheck power at the IMU VCC/GND pins, common ground, SDA/SCL not swapped, AD0, header solder joints, and whether the breakout is safe for Pi 3.3 V I2C logic. Do not connect VCC to 5 V unless the exact breakout is known to be 5 V compatible and not pulling SDA/SCL up to 5 V.

## Troubleshooting

If topics do not appear across Wi-Fi, confirm both machines use the same values:

```bash
echo $RMW_IMPLEMENTATION
echo $ROS_DOMAIN_ID
echo $ROS_LOCALHOST_ONLY
ros2 topic list
```

If SSH was not enabled during imaging, shut down the Pi, mount the boot partition, and create the empty `ssh` file again.

Optional tools like `htop`, router client lists, and advanced Cyclone DDS XML configs are useful for debugging, but they are not part of the main path.

For the exact internal procedure, see `docs/runbook.md`.
