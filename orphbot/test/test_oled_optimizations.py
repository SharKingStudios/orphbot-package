import ast
import ctypes
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]


def oled_helpers():
    tree = ast.parse((ROOT / 'orphbot' / 'oled_mascot.py').read_text())
    wanted = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.ClassDef))
              and node.name in ('page_buffer', 'DirtyPageWriter')]
    namespace = {}
    exec(compile(ast.Module(body=wanted, type_ignores=[]), 'oled_helpers', 'exec'), namespace)
    return namespace


def test_native_format_matches_reference(tmp_path):
    bridge = ROOT / 'assets' / 'dozer' / 'dozer_bridge.cpp'
    lib = tmp_path / 'dozer.so'
    subprocess.run(['g++', '-std=c++11', '-O2', '-Wall', '-Wextra', '-Werror',
                    '-shared', '-fPIC', str(bridge), '-o', str(lib)], check=True)
    dll = ctypes.CDLL(str(lib))
    dll.dozer_create.argtypes = [ctypes.c_uint32]
    dll.dozer_create.restype = ctypes.c_void_p
    dll.dozer_update.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    dll.dozer_frame.argtypes = [ctypes.c_void_p]
    dll.dozer_frame.restype = ctypes.POINTER(ctypes.c_uint8)
    dll.dozer_page_frame.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint8)]
    dll.dozer_destroy.argtypes = [ctypes.c_void_p]
    anim = dll.dozer_create(0)
    try:
        for timestamp in (0, 50, 1000, 5000, 15000, 25000):
            dll.dozer_update(anim, timestamp)
            native = (ctypes.c_uint8 * 1024)()
            dll.dozer_page_frame(anim, native)
            assert bytes(native) == bytes(oled_helpers()['page_buffer'](dll.dozer_frame(anim)))
    finally:
        dll.dozer_destroy(anim)


def test_changed_page_spans_restore_the_requested_frame():
    class Bus:
        def __init__(self):
            self.screen = bytearray(1024)
            self.writes = []
        def write_i2c_block_data(self, address, control, data):
            self.writes.append((control, data))
            if control == 0:
                assert data[0] == 0x21 and data[3] == 0x22 and data[4] == data[5]
                self.pos = data[4] * 128 + data[1]
            else:
                self.screen[self.pos:self.pos + len(data)] = bytes(data)
                self.pos += len(data)
    bus = Bus()
    display = type('Display', (), {'bus': bus, 'address': 0x3c})()
    writer = oled_helpers()['DirtyPageWriter'](display)
    frame = bytearray(1024)
    frame[10] = 42
    frame[17] = 3
    frame[250] = 15
    assert writer.show(frame) < 20
    assert bus.screen == frame
    assert writer.show(frame) == 0
    frame[10] = 0
    frame[700:740] = bytes(range(40))
    writer.show(frame)
    assert bus.screen == frame
