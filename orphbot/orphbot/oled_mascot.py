"""Play Dozer's supplied screensaver on the SSD1306."""
import ctypes
import fcntl
import hashlib
import os
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import time

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Imu

from .oled_fluid import SSD1306


def network_connected():
    """A real interface with an IPv4 address counts; Internet is not required."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        for _, name in socket.if_nameindex():
            if name == 'lo' or not Path('/sys/class/net', name, 'device').exists():
                continue
            request = struct.pack('256s', name.encode()[:15])
            try:
                flags = struct.unpack('H', fcntl.ioctl(sock, 0x8913, request)[16:18])[0]
                address = fcntl.ioctl(sock, 0x8915, request)[20:24]
                if flags & 1 and flags & 0x40 and address != b'\x00\x00\x00\x00':
                    return True
            except OSError:
                continue
    return False


def load_engine():
    source_assets = Path(__file__).resolve().parents[1] / 'assets' / 'dozer'
    if not (source_assets / 'dozer_bridge.cpp').exists():
        from ament_index_python.packages import get_package_share_directory
        source_assets = Path(get_package_share_directory('orphbot')) / 'dozer'
    inputs = [source_assets / name for name in ('dozer_bridge.cpp', 'dozer_animator.h', 'dozer_oled.h')]
    digest = hashlib.sha256(b''.join(path.read_bytes() for path in inputs)).hexdigest()[:16]
    library = Path(tempfile.gettempdir()) / f'orphbot-dozer-{os.getuid()}-{digest}.so'
    if not library.exists():
        with tempfile.TemporaryDirectory(prefix='orphbot-dozer-') as build_dir:
            built = Path(build_dir) / 'dozer.so'
            subprocess.run(['g++', '-std=c++11', '-O2', '-shared', '-fPIC',
                            str(inputs[0]), '-o', str(built)], check=True, timeout=120)
            os.replace(built, library)
    dll = ctypes.CDLL(str(library))
    dll.dozer_create.argtypes = [ctypes.c_uint32]
    dll.dozer_create.restype = ctypes.c_void_p
    dll.dozer_destroy.argtypes = [ctypes.c_void_p]
    dll.dozer_sleep.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32]
    dll.dozer_update.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    dll.dozer_frame.argtypes = [ctypes.c_void_p]
    dll.dozer_frame.restype = ctypes.POINTER(ctypes.c_uint8)
    dll.dozer_page_frame.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
    return dll


def page_buffer(row_bytes):
    """Convert the animator's MSB-first rows into SSD1306 page bytes."""
    result = bytearray(1024)
    for y in range(64):
        row = y * 16
        for x in range(128):
            if row_bytes[row + x // 8] & (0x80 >> (x % 8)):
                result[(y // 8) * 128 + x] |= 1 << (y % 8)
    return result


class DirtyPageWriter:
    """Write changed SSD1306 page spans, allowing the IMU between chunks."""
    def __init__(self, display):
        self.display = display
        # SSD1306 initialization cleared the physical screen.
        self.previous = bytearray(1024)

    def show(self, frame):
        transferred = 0
        try:
            for page in range(8):
                base = page * 128
                changed = [x for x in range(128) if frame[base + x] != self.previous[base + x]]
                if not changed:
                    continue
                spans = []
                start = end = changed[0]
                for x in changed[1:]:
                    # A small unchanged gap costs less than another address setup.
                    if x - end <= 8:
                        end = x
                    else:
                        spans.append((start, end))
                        start = end = x
                spans.append((start, end))
                for start, end in spans:
                    self.display.bus.write_i2c_block_data(
                        self.display.address, 0x00,
                        [0x21, start, end, 0x22, page, page],
                    )
                    for pos in range(start, end + 1, 32):
                        data = list(frame[base + pos:base + min(end + 1, pos + 32)])
                        self.display.bus.write_i2c_block_data(self.display.address, 0x40, data)
                        transferred += len(data)
                    self.previous[base + start:base + end + 1] = frame[base + start:base + end + 1]
        except OSError:
            # A partial transfer may have left any bytes out of sync.
            self.previous = bytearray(value ^ 0xff for value in frame)
            raise
        return transferred


class OLEDMascot(Node):
    def __init__(self):
        super().__init__('oled_fluid')
        for key, value in (('bus', 1), ('address', 0x3c), ('display_rate', 20.0)):
            self.declare_parameter(key, value)
        self.engine = load_engine()
        self.anim = self.engine.dozer_create(self.now_ms())
        # The early boot screen yields this lock between frames. Holding it for
        # the mascot's lifetime prevents either process writing over the other.
        lock_path = Path('/run/orphbot-oled/display.lock')
        self.display_lock = None
        if lock_path.parent.is_dir():
            self.display_lock = open(lock_path, 'a+b')
            fcntl.flock(self.display_lock, fcntl.LOCK_EX)
        from smbus2 import SMBus
        self.display = SSD1306(SMBus(self.get_parameter('bus').value),
                               self.get_parameter('address').value, 128, 64)
        self.writer = DirtyPageWriter(self.display)
        self.frame = (ctypes.c_uint8 * 1024)()
        self.stats_since = time.monotonic()
        self.stats_frames = self.stats_bytes = self.stats_imu = 0
        self.stats_io_seconds = 0.0
        self.create_subscription(Imu, 'imu/data_raw', self.imu_sample, 10)
        self.connected = None
        self.check_network()
        self.create_timer(3.0, self.check_network)
        self.create_timer(1.0 / min(20.0, max(1.0, self.get_parameter('display_rate').value)), self.tick)
        self.create_timer(30.0, self.report_stats)
        self.get_logger().info('Dozer OLED screensaver ready')

    @staticmethod
    def now_ms():
        return int(time.monotonic() * 1000) & 0xffffffff

    def check_network(self):
        connected = network_connected()
        if connected != self.connected:
            self.connected = connected
            self.engine.dozer_sleep(self.anim, not connected, self.now_ms())
            self.get_logger().info('Dozer awake: network connected' if connected else 'Dozer sleeping: no network')

    def tick(self):
        if self.engine.dozer_update(self.anim, self.now_ms()):
            self.engine.dozer_page_frame(self.anim, self.frame)
            try:
                started = time.monotonic()
                self.stats_bytes += self.writer.show(self.frame)
                self.stats_io_seconds += time.monotonic() - started
                self.stats_frames += 1
            except OSError as exc:
                self.get_logger().error(f'OLED write failed: {exc}')

    def imu_sample(self, _msg):
        self.stats_imu += 1

    def report_stats(self):
        now = time.monotonic()
        elapsed = max(.001, now - self.stats_since)
        self.get_logger().info(
            f'Dozer performance: {self.stats_frames / elapsed:.1f} FPS; '
            f'{self.stats_bytes / max(1, self.stats_frames):.0f} data bytes/frame; '
            f'OLED writes {1000 * self.stats_io_seconds / max(1, self.stats_frames):.1f} ms/frame; '
            f'IMU received {self.stats_imu / elapsed:.1f} Hz')
        self.stats_since = now
        self.stats_frames = self.stats_bytes = self.stats_imu = 0
        self.stats_io_seconds = 0.0

    def destroy_node(self):
        try:
            self.display.close()
        finally:
            self.engine.dozer_destroy(self.anim)
            if self.display_lock is not None:
                self.display_lock.close()
            super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = None
    try:
        node = OLEDMascot()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
