# -*- coding: utf-8 -*-
"""点位表加载与字节解析。

地址格式来自西门子 S7 的 DB 块，例如：
    DB10.DBX0.0   -> DB10 第0字节 第0位 (Bool)
    DB10.DBW16    -> DB10 第16字节起 2字节 (Word, 无符号16位, 大端)

本模块只做纯数据处理（不依赖 snap7），方便单元测试。
"""

import csv
import os
import struct


class Point:
    """单个采集点位。"""

    __slots__ = ("name", "db", "type", "byte", "bit", "group")

    def __init__(self, name, db, dtype, byte, bit, group=""):
        self.name = name
        self.db = int(db)
        self.type = dtype.strip().lower()  # bool / word / int
        self.byte = int(byte)
        self.bit = int(bit) if str(bit).strip() != "" else None
        self.group = group

    def __repr__(self):
        loc = "DB%d.DBX%d.%d" % (self.db, self.byte, self.bit) if self.type == "bool" \
            else "DB%d.DBW%d" % (self.db, self.byte)
        return "Point(%s @ %s)" % (self.name, loc)


def load_points(path):
    """从 CSV 读取点位表，返回 Point 列表。

    CSV 列：name, db, type, byte, bit, group
    """
    points = []
    with open(path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader, start=2):
            name = (row.get("name") or "").strip()
            if not name:
                continue
            try:
                points.append(Point(
                    name=name,
                    db=row["db"],
                    dtype=row["type"],
                    byte=row["byte"],
                    bit=row.get("bit", ""),
                    group=(row.get("group") or "").strip(),
                ))
            except (KeyError, ValueError) as e:
                raise ValueError("点位表第%d行格式错误: %s (%s)" % (i, row, e))
    if not points:
        raise ValueError("点位表为空: %s" % path)
    return points


def required_lengths(points):
    """计算每个 DB 块至少需要读取的字节数，返回 {db: length}。"""
    lengths = {}
    for p in points:
        end = p.byte + (2 if p.type in ("word", "int") else 1)
        lengths[p.db] = max(lengths.get(p.db, 0), end)
    return lengths


def decode_point(point, db_bytes):
    """从某个 DB 块的原始字节中解析出一个点位的值。

    Bool -> 0/1 (int)
    Word -> 无符号16位整数 (大端)
    Int  -> 有符号16位整数 (大端)
    超出读取范围时返回 None。
    """
    b = point.byte
    if point.type == "bool":
        if b >= len(db_bytes) or point.bit is None:
            return None
        return (db_bytes[b] >> point.bit) & 0x01
    if point.type == "word":
        if b + 2 > len(db_bytes):
            return None
        return struct.unpack_from(">H", db_bytes, b)[0]
    if point.type == "int":
        if b + 2 > len(db_bytes):
            return None
        return struct.unpack_from(">h", db_bytes, b)[0]
    raise ValueError("不支持的数据类型: %s" % point.type)


def decode_all(points, db_data):
    """解析全部点位。

    db_data: {db_number: bytes}
    返回 dict {point_name: value}
    """
    result = {}
    for p in points:
        raw = db_data.get(p.db)
        result[p.name] = None if raw is None else decode_point(p, raw)
    return result


def default_points_path(base_dir):
    return os.path.join(base_dir, "points.csv")
