# -*- coding: utf-8 -*-
"""解析逻辑单元测试，不需要真实 PLC。

运行：python test_decode.py
"""

import struct
import unittest

import plc_points
from plc_points import Point


class TestDecode(unittest.TestCase):

    def test_bool_bits(self):
        # DB10 第0字节 = 0b10100101 -> bit0=1 bit1=0 bit2=1 bit5=1 bit7=1
        data = bytes([0b10100101])
        cases = {0: 1, 1: 0, 2: 1, 3: 0, 4: 0, 5: 1, 6: 0, 7: 1}
        for bit, expected in cases.items():
            p = Point("t", 10, "Bool", 0, bit)
            self.assertEqual(plc_points.decode_point(p, data), expected,
                             "bit %d" % bit)

    def test_word_unsigned(self):
        data = struct.pack(">H", 1234)
        p = Point("载重", 10, "Word", 0, "")
        self.assertEqual(plc_points.decode_point(p, data), 1234)

    def test_word_max(self):
        data = struct.pack(">H", 65535)
        p = Point("载重", 10, "Word", 0, "")
        self.assertEqual(plc_points.decode_point(p, data), 65535)

    def test_int_signed(self):
        data = struct.pack(">h", -100)
        p = Point("有符号", 10, "Int", 0, "")
        self.assertEqual(plc_points.decode_point(p, data), -100)

    def test_out_of_range(self):
        p = Point("越界", 10, "Word", 100, "")
        self.assertIsNone(plc_points.decode_point(p, bytes(4)))

    def test_word_at_offset(self):
        # DBW16，前16字节为0，16-17字节为 500
        data = bytearray(22)
        struct.pack_into(">H", data, 16, 500)
        p = Point("1号梯当前载重量", 10, "Word", 16, "")
        self.assertEqual(plc_points.decode_point(p, bytes(data)), 500)

    def test_load_real_points(self):
        pts = plc_points.load_points("points.csv")
        self.assertEqual(len(pts), 81)
        lengths = plc_points.required_lengths(pts)
        self.assertEqual(lengths[10], 22)
        self.assertEqual(lengths[11], 17)

    def test_decode_all_with_known_frame(self):
        pts = plc_points.load_points("points.csv")
        db10 = bytearray(22)
        db11 = bytearray(17)
        # 置位：1层上行外呼 DB10.DBX0.0
        db10[0] |= 1 << 0
        # 1号梯载重量 DB10.DBW16 = 800
        struct.pack_into(">H", db10, 16, 800)
        # 1号梯电机启动 DB11.DBX6.0
        db11[6] |= 1 << 0
        vals = plc_points.decode_all(pts, {10: bytes(db10), 11: bytes(db11)})
        self.assertEqual(vals["1层上行外呼按钮"], 1)
        self.assertEqual(vals["1号梯当前载重量"], 800)
        self.assertEqual(vals["1号梯电机启动信号"], 1)
        self.assertEqual(vals["2层上行外呼按钮"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
