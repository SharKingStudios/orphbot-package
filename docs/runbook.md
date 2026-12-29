# OrphBot Movement, Autonomy, and RViz Bringup

This guide covers the core path: mecanum drive, MPU6050 heading feedback,
gyro-corrected autonomous motion, WSL keyboard teleop, and RViz. It excludes
personal controllers and optional accessories.

## 1. Network topology

Use a normal home router or access point, not the Windows Mobile Hotspot.

- The Pi Zero 2 W must join the router's 2.4 GHz SSID.
- The Windows laptop must join the same LAN. It may use 5 GHz when the router
  bridges its 2.4 and 5 GHz networks.
- Reserve the Pi's DHCP address in the router if possible, or identify it by
  its Wi-Fi MAC address after every fresh install.

Windows Mobile Hotspot is suitable for SSH and the TCP fallback, but it is not
the ROS 2 guide path. Windows creates that hotspot as a separate virtual
adapter which WSL mirrored networking does not expose, so Pi-to-WSL DDS traffic
is not routable there.


## 2. Prepare Windows, WSL, and RViz

Install Ubuntu 24.04 WSL2 if it is not already present:

~~~powershell
wsl --install -d Ubuntu-24.04
wsl --update
~~~

Create %UserProfile%\.wslconfig:

~~~ini
[wsl2]
networkingMode=mirrored
~~~

Restart WSL after saving the file:

~~~powershell
wsl --shutdown
~~~

Mirrored mode lets WSL receive ordinary LAN traffic, including ROS 2 DDS. WSL
shares the laptop Wi-Fi address in this mode; it does not need a second DHCP
address.

Open Administrator PowerShell and allow inbound DDS from the home subnet.
Replace the example subnet with the router's real subnet.

~~~powershell
New-NetFirewallHyperVRule -Name 'OrphBot-ROS2-DDS' -DisplayName 'OrphBot ROS 2 DDS from home LAN' -Direction Inbound -VMCreatorId '{40E0AC32-46A5-438A-A0B2-2B479E8F2E90}' -Protocol UDP -LocalPorts 11650-11899 -RemoteAddresses 192.168.1.0/255.255.255.0 -Action Allow -Enabled True
~~~

Inside Ubuntu WSL, install ROS desktop, RViz, and Tk:

~~~bash
sudo apt update
sudo apt install -y locales software-properties-common curl git
sudo locale-gen en_US en_US.UTF-8
sudo update-locale LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8
sudo add-apt-repository universe
sudo apt update
export ROS_APT_SOURCE_VERSION=$(curl -s https://api.github.com/repos/ros-infrastructure/ros-apt-source/releases/latest | grep -F 'tag_name' | awk -F'"' '{print $4}')
curl -L -o /tmp/ros2-apt-source.deb "https://github.com/ros-infrastructure/ros-apt-source/releases/download/$ROS_APT_SOURCE_VERSION/ros2-apt-source_$ROS_APT_SOURCE_VERSION.$(. /etc/os-release; echo $VERSION_CODENAME)_all.deb"
sudo dpkg -i /tmp/ros2-apt-source.deb
sudo apt update
sudo apt install -y ros-jazzy-desktop ros-jazzy-rmw-cyclonedds-cpp python3-colcon-common-extensions python3-rosdep python3-tk
sudo rosdep init || true
rosdep update
~~~

RViz launched from WSL uses WSLg and appears as a normal Windows window.

## 3. Flash and connect the Pi

1. Flash Ubuntu Server 24.04 64-bit with Raspberry Pi Imager.
2. Set hostname orphbot, enable SSH, and enter the home 2.4 GHz Wi-Fi
   credentials.
3. Boot the Pi and find its current DHCP address in the router.
4. Connect as ubuntu and verify:

~~~bash
ssh ubuntu@<PI_IP>
hostname
cat /proc/device-tree/model
uname -m
~~~

Expected: hostname orphbot, Raspberry Pi Zero 2 W, and aarch64.

## 4. Install robot dependencies

Run on the Pi:

~~~bash
sudo apt update
sudo apt install -y locales software-properties-common curl git build-essential
sudo locale-gen en_US en_US.UTF-8
sudo update-locale LC_ALL=en_US.UTF-8 LANG=en_US.UTF-8
sudo add-apt-repository universe
sudo apt update
export ROS_APT_SOURCE_VERSION=$(curl -s https://api.github.com/repos/ros-infrastructure/ros-apt-source/releases/latest | grep -F 'tag_name' | awk -F'"' '{print $4}')
curl -L -o /tmp/ros2-apt-source.deb "https://github.com/ros-infrastructure/ros-apt-source/releases/download/$ROS_APT_SOURCE_VERSION/ros2-apt-source_$ROS_APT_SOURCE_VERSION.$(. /etc/os-release; echo $VERSION_CODENAME)_all.deb"
sudo dpkg -i /tmp/ros2-apt-source.deb
sudo apt update
sudo apt install -y ros-jazzy-ros-base ros-jazzy-rmw-cyclonedds-cpp python3-colcon-common-extensions python3-rosdep python3-smbus2 i2c-tools
sudo usermod -aG gpio,i2c,spi,dialout ubuntu
sudo rosdep init || true
rosdep update
sudo reboot
~~~

Add swap; the Pi Zero 2 W needs it while starting the launch:

~~~bash
sudo fallocate -l 512M /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
~~~

## 5. Enable and verify the MPU6050

The MPU6050 is on I2C bus 1 at address 0x68. Add these lines to
/boot/firmware/config.txt, reboot, then verify:

~~~text
dtparam=i2c_arm=on
dtparam=i2c_arm_baudrate=100000
~~~

Use an editor or append those two lines, then reboot:

~~~bash
sudo nano /boot/firmware/config.txt
sudo reboot
~~~

~~~bash
i2cdetect -y 1
python3 -c 'from smbus2 import SMBus; b=SMBus(1); print(hex(b.read_byte_data(0x68, 0x75))); b.close()'
~~~

Expected: I2C address 68 and 0x68 from WHO_AM_I.

## 6. Build the same workspace on Pi and WSL

Clone the same released repository revision on both machines:

~~~bash
mkdir -p ~/orphbot_ws/src
cd ~/orphbot_ws/src
git clone https://github.com/SharKingStudios/orphbot-package.git
cd ~/orphbot_ws
source /opt/ros/jazzy/setup.bash
rosdep install --from-paths src -y --ignore-src
colcon build --packages-select orphbot --symlink-install
~~~

Before publishing the guide, commit and push the current workspace; an
arbitrary older public clone is not a substitute for the tested revision.

On WSL, source this after ROS and the workspace:

~~~bash
source ~/orphbot_ws/src/orphbot-package/orphbot/config/wsl_env.sh
~~~

For a manual Pi launch, source this after ROS and the workspace so both sides
use ROS domain 17:

~~~bash
source ~/orphbot_ws/src/orphbot-package/orphbot/config/robot_env.sh
~~~

## 7. Start one robot bringup launch

Keep the wheels off the floor for the first run. On the Pi, start exactly one
ROS launch:

~~~bash
source /opt/ros/jazzy/setup.bash
source ~/orphbot_ws/install/setup.bash
source ~/orphbot_ws/src/orphbot-package/orphbot/config/robot_env.sh
ros2 launch orphbot bringup.launch.py use_oled:=false use_servo:=false max_pwm:=1.0
~~~

Do not start a second Pi launch for teleop or autonomy. The robot drive
controller owns cmd_vel, applies MPU6050 heading correction, and accepts ROS
input through teleop_cmd and autonomy_command.

Verify on the Pi:

~~~bash
ros2 topic list
vcgencmd get_throttled
~~~

Expected topics include cmd_vel, imu/data_raw, odom, path, robot_description,
teleop_cmd, autonomy_command, and tf. The throttling result should be 0x0.

## 8. Verify WSL discovery, teleoperate, and run RViz

On WSL:

~~~bash
ssh ubuntu@<PI_IP> hostname
source /opt/ros/jazzy/setup.bash
source ~/orphbot_ws/install/setup.bash
source ~/orphbot_ws/src/orphbot-package/orphbot/config/wsl_env.sh
ros2 daemon stop
ros2 topic list --no-daemon --spin-time 10
~~~

If only rosout and parameter_events appear, check that both devices are on the
same home LAN, WSL was restarted after enabling mirrored networking, both use
ROS_DOMAIN_ID=17, and the Hyper-V UDP rule names the correct subnet.

DDS multicast discovery can fail in some WSL and LAN configurations even when
SSH and ping work; this does not by itself identify whether Windows, WSL, the
access point, or a firewall is responsible. If the topic list remains empty,
give the computer the robot's current LAN address explicitly, stop the old
daemon, and retry:

~~~bash
export ROS_STATIC_PEERS=<PI_IP>
ros2 daemon stop
ros2 topic list --no-daemon --spin-time 10
ros2 topic echo /imu/data_raw sensor_msgs/msg/Imu --no-daemon --once --timeout 15
ros2 param get /motor_driver max_pwm --no-daemon --timeout 15
~~~

The message proves robot-to-computer delivery; the parameter response also
exercises the request and reply path without commanding the motors. Use the
same `ROS_STATIC_PEERS` setting in each RViz or teleop terminal. If the Pi's
DHCP address changes, update the value. A stale ROS daemon can hold old network
settings, so restart it after changing discovery settings.

Start the WSLg keyboard window:

~~~bash
ros2 run orphbot keyboard_teleop
~~~

~~~text
W / S          forward / reverse
A / D          strafe left / right
Left / Right   rotate left / right
P              start the four-leg square
X or Space     stop motion and cancel autonomy
Q              stop and close teleop
~~~

Start RViz in a second WSL terminal with the same source commands:

~~~bash
ros2 launch orphbot rviz.launch.py
~~~

RViz should use fixed frame map and show the grid, robot model, and
command-based path. Map is only an identity visualization frame equal to odom;
it is not a SLAM map.

## 9. Autonomous square calibration

P waits one second, drives four duration-based legs, and makes each corner a
gyro-targeted +90 degree turn. There are no wheel encoders, so only side length
is time based. The routine stops if MPU data goes stale, a turn times out, a
manual drive key is pressed, or WSL sends stop.

Tune tcp_teleop_bridge in orphbot/config/orphbot.yaml after an observed floor
run:

~~~text
auton_forward_duration   # side length
auton_forward_speed      # keep well above the stall point so sides stay even
auton_turn_min_command   # weakest push that turns the wheels (1.5 = full power)
auton_turn_kp            # main push per radian left, up to auton_turn_speed
auton_turn_coast_delay   # motor and gyro delay after power is cut (seconds)
auton_turn_coast_decel   # how quickly friction stops a turn (rad/s^2)
auton_turn_nudge_angle   # errors below this get single short nudges (radians)
auton_turn_ramp          # extra push added while the wheels stay stuck
auton_turn_tolerance     # accepted heading error (radians)
auton_turn_settle_rate   # turn rate that counts as stopped (rad/s)
auton_turn_settle_time   # time stopped before checking the heading
auton_turn_timeout       # fail-safe limit
~~~

A turn ends only when the robot is within tolerance and has stopped, and it is
corrected if it coasts past. Each turn is one push, cut when the angle left
equals the predicted coast, then short corrections. The coast prediction learns
from every large turn and is logged as coast scale. Headings are measured from the start of the
routine, so an error in one leg or corner is removed by the next. Raising the
tolerance does not fix overshoot; adjust the coast settings instead.

Do not convert gyro-targeted turns into fixed-duration turns. Change one
parameter at a time, rebuild on the Pi, and retest with room to stop safely.

## 10. Current validation boundary

Validated on the current home LAN: WSL mirrored networking, ROS graph and live
IMU/odometry delivery, and a read-only parameter request and reply using a
static robot peer. RViz opens via WSLg. Pi bringup and earlier motor output and
mecanum mixing tests have also been performed.

Confirmed on the development robot's floor on December 28, 2026: forward,
backward, strafe and turn directions; the gyro-targeted square, with each corner
ending within about 3 degrees by the robot's own gyro; and the TCP drive command
returning to zero after a silent or dropped connection.

Still requiring physical confirmation: how closely the square closes on its
start point. Side length is timed, not measured, so it varies with friction.
