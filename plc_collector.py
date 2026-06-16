# -*- coding: utf-8 -*-
"""电梯能耗数据采集工具  主程序。

流程：读取配置 -> 加载点位表 -> 连接 PLC -> 定时读取 DB 块 ->
解析点位 -> 写入 CSV -> 控制台显示。断线自动重连。

打包：见 build_exe.bat。运行时配置来自同目录的 config.yaml。
"""

import csv
import datetime as dt
import logging
import os
import sys
import time

import plc_points
from plc_client import S7Client, PLCError


def app_dir():
    """exe 或脚本所在目录（PyInstaller 打包后为 exe 所在目录）。"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def load_config(base_dir):
    import yaml
    path = os.path.join(base_dir, "config.yaml")
    if not os.path.exists(path):
        raise SystemExit("找不到配置文件: %s" % path)
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def setup_logging(log_dir):
    os.makedirs(log_dir, exist_ok=True)
    logfile = os.path.join(log_dir, "collector_%s.log" % dt.date.today().isoformat())
    logger = logging.getLogger("collector")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fmt = logging.Formatter("%(asctime)s [%(levelname)s] %(message)s")
    fh = logging.FileHandler(logfile, encoding="utf-8")
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    return logger


class CsvWriter:
    """按天分文件写入宽表 CSV，列 = 时间 + 全部点位名。"""

    def __init__(self, data_dir, point_names):
        self.data_dir = data_dir
        self.header = ["时间"] + list(point_names)
        os.makedirs(data_dir, exist_ok=True)
        self._date = None
        self._fh = None
        self._writer = None

    def _path_for(self, day):
        return os.path.join(self.data_dir, "plc_data_%s.csv" % day.isoformat())

    def _ensure_file(self, now):
        day = now.date()
        if day == self._date and self._fh is not None:
            return
        self.close()
        path = self._path_for(day)
        new_file = not os.path.exists(path)
        self._fh = open(path, "a", encoding="utf-8-sig", newline="")
        self._writer = csv.writer(self._fh)
        if new_file:
            self._writer.writerow(self.header)
        self._date = day

    def write(self, now, values):
        self._ensure_file(now)
        row = [now.strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]]
        for name in self.header[1:]:
            v = values.get(name)
            row.append("" if v is None else v)
        self._writer.writerow(row)
        self._fh.flush()

    def close(self):
        if self._fh is not None:
            try:
                self._fh.close()
            except Exception:
                pass
            self._fh = None
            self._writer = None


def print_console(mode, now, values, points):
    if mode == "none":
        return
    ts = now.strftime("%H:%M:%S")
    if mode == "summary":
        # 概要：统计为 1 的开关量数量 + 三台梯载重量
        on = sum(1 for p in points if p.type == "bool" and values.get(p.name) == 1)
        loads = []
        for p in points:
            if p.type == "word" and "载重量" in p.name:
                loads.append("%s=%s" % (p.name.replace("当前载重量", ""), values.get(p.name)))
        load_str = " ".join(loads)
        print("[%s] 有效信号 %d 个 | %s" % (ts, on, load_str))
    else:  # full
        parts = ["%s=%s" % (p.name, values.get(p.name)) for p in points]
        print("[%s] %s" % (ts, " ".join(parts)))


def run():
    base = app_dir()
    cfg = load_config(base)
    plc_cfg = cfg.get("plc", {})
    col_cfg = cfg.get("collect", {})
    out_cfg = cfg.get("output", {})

    data_dir = os.path.join(base, out_cfg.get("data_dir", "data"))
    log_dir = os.path.join(base, out_cfg.get("log_dir", "logs"))
    logger = setup_logging(log_dir)

    points_file = os.path.join(base, col_cfg.get("points_file", "points.csv"))
    points = plc_points.load_points(points_file)
    lengths = plc_points.required_lengths(points)

    interval = float(col_cfg.get("interval_seconds", 1))
    reconnect_wait = float(col_cfg.get("reconnect_seconds", 5))
    console_mode = out_cfg.get("console", "summary")

    writer = CsvWriter(data_dir, [p.name for p in points])

    print("=" * 56)
    print(" 电梯能耗数据采集工具")
    print(" PLC: %s:%s  rack=%s slot=%s"
          % (plc_cfg.get("ip"), plc_cfg.get("port", 102),
             plc_cfg.get("rack", 0), plc_cfg.get("slot", 1)))
    print(" 点位数: %d   DB读取: %s   采集间隔: %ss"
          % (len(points), dict(lengths), interval))
    print(" 数据目录: %s" % data_dir)
    print(" 按 Ctrl+C 停止")
    print("=" * 56)
    logger.info("启动采集，点位数=%d 间隔=%ss", len(points), interval)

    client = S7Client(plc_cfg.get("ip"), plc_cfg.get("rack", 0),
                      plc_cfg.get("slot", 1), plc_cfg.get("port", 102))

    try:
        while True:
            if not client.connected():
                try:
                    print("正在连接 PLC %s ..." % plc_cfg.get("ip"))
                    client.connect()
                    print("已连接 PLC。")
                    logger.info("已连接 PLC %s", plc_cfg.get("ip"))
                except PLCError as e:
                    print("连接失败：%s  %ss 后重试" % (e, reconnect_wait))
                    logger.error("连接失败: %s", e)
                    time.sleep(reconnect_wait)
                    continue

            cycle_start = time.time()
            now = dt.datetime.now()
            try:
                db_data = client.read_dbs(lengths)
            except PLCError as e:
                print("读取失败，将重连：%s" % e)
                logger.error("读取失败: %s", e)
                client.disconnect()
                time.sleep(reconnect_wait)
                continue

            values = plc_points.decode_all(points, db_data)
            writer.write(now, values)
            print_console(console_mode, now, values, points)

            elapsed = time.time() - cycle_start
            sleep_for = interval - elapsed
            if sleep_for > 0:
                time.sleep(sleep_for)
    except KeyboardInterrupt:
        print("\n已停止采集。")
        logger.info("用户停止采集")
    finally:
        writer.close()
        client.destroy()


def main():
    try:
        run()
    except SystemExit:
        raise
    except Exception as e:
        # 打包成 exe 后双击运行时，保证错误信息能被看到
        import traceback
        print("程序异常退出：%s" % e)
        traceback.print_exc()
        try:
            input("按回车键关闭窗口...")
        except Exception:
            pass
        sys.exit(1)


if __name__ == "__main__":
    main()
