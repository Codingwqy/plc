# -*- coding: utf-8 -*-
"""snap7 PLC 客户端封装：连接 / 读取 DB 块 / 自动重连。

snap7 为延迟导入，方便在没有安装该库的环境下做单元测试。
"""


class PLCError(Exception):
    pass


class S7Client:
    def __init__(self, ip, rack=0, slot=1, port=102):
        self.ip = ip
        self.rack = int(rack)
        self.slot = int(slot)
        self.port = int(port)
        self._client = None

    def _new_client(self):
        try:
            import snap7
        except ImportError as e:
            raise PLCError(
                "未安装 snap7 库。请先执行: pip install python-snap7\n原始错误: %s" % e
            )
        # 兼容不同版本：1.x 用 snap7.client.Client，2.x/3.x 也提供 snap7.Client
        if hasattr(snap7, "client") and hasattr(snap7.client, "Client"):
            return snap7.client.Client()
        if hasattr(snap7, "Client"):
            return snap7.Client()
        raise PLCError("snap7 版本不兼容，找不到 Client 类")

    def connect(self):
        if self._client is None:
            self._client = self._new_client()
        try:
            # 部分版本 connect 支持 tcpport 参数；不支持时回退到默认 102
            try:
                self._client.connect(self.ip, self.rack, self.slot, self.port)
            except TypeError:
                self._client.connect(self.ip, self.rack, self.slot)
        except Exception as e:
            raise PLCError("连接 PLC 失败 (%s:%d rack=%d slot=%d): %s"
                           % (self.ip, self.port, self.rack, self.slot, e))
        if not self.connected():
            raise PLCError("连接 PLC 失败: %s 无响应" % self.ip)

    def connected(self):
        try:
            return bool(self._client) and self._client.get_connected()
        except Exception:
            return False

    def read_db(self, db_number, size):
        """读取 DB 块前 size 个字节，返回 bytes。"""
        if not self.connected():
            raise PLCError("未连接，无法读取 DB%d" % db_number)
        try:
            data = self._client.db_read(db_number, 0, size)
        except Exception as e:
            raise PLCError("读取 DB%d 失败: %s" % (db_number, e))
        return bytes(data)

    def read_dbs(self, lengths):
        """批量读取多个 DB 块。lengths={db: size}，返回 {db: bytes}。"""
        out = {}
        for db, size in lengths.items():
            out[db] = self.read_db(db, size)
        return out

    def disconnect(self):
        if self._client is not None:
            try:
                self._client.disconnect()
            except Exception:
                pass

    def destroy(self):
        self.disconnect()
        if self._client is not None:
            try:
                self._client.destroy()
            except Exception:
                pass
            self._client = None
