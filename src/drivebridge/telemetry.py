"""验收 F103 参考固件的 JSONL。仅判断收到的记录，不推断硬件精度。"""
from __future__ import annotations

import json
import time
from pathlib import Path


def capture(port: Path, count: int, timeout: float) -> list[str]:
    """POSIX 9600 8N1，忽略打开时可能截断的首帧，退出恢复终端配置。"""
    import os
    import select
    import termios
    import tty

    fd = os.open(port, os.O_RDONLY | os.O_NONBLOCK | os.O_NOCTTY)
    try:
        original = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            attrs = termios.tcgetattr(fd)
            attrs[4] = attrs[5] = termios.B9600
            attrs[2] |= termios.CLOCAL | termios.CREAD
            attrs[2] &= ~(termios.CSTOPB | getattr(termios, "CRTSCTS", 0))
            termios.tcsetattr(fd, termios.TCSAFLUSH, attrs)
            deadline = time.monotonic() + timeout
            lines = []
            pending = b""
            while len(lines) < count + 1:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
                    break
                chunk = os.read(fd, 4096)
                if not chunk:
                    break
                *complete, pending = (pending + chunk).split(b"\n")
                if len(pending) > 1024:
                    raise ValueError("串口帧超长，请核对波特率")
                lines.extend(line.decode("ascii", errors="replace").rstrip("\r") for line in complete)
            return lines[1:count + 1]
        finally:
            termios.tcsetattr(fd, termios.TCSANOW, original)
    except termios.error as exc:
        raise ValueError(f"串口配置失败：{exc}") from exc
    finally:
        os.close(fd)


def assess(lines: list[str], recovery: bool = False, minimum: int = 3) -> dict:
    errors = []
    prev = None
    address = None
    good = consecutive = bad = 0
    first_loss = None
    for i, line in enumerate(lines, 1):
        try:
            row = json.loads(line)
            if not isinstance(row, dict) or not all(type(v) is int for v in row.values()):
                raise ValueError("需要整数值 JSON 对象")
            seq, status, attempts = row["seq"], row["status"], row["attempts"]
            if not (0 <= seq <= 65535 and 0 <= status <= 5 and 1 <= attempts <= 3):
                raise ValueError("序号、状态或尝试次数越界")
            if prev is not None and seq != (prev + 1) % 65536:
                errors.append(f"第 {i} 帧序号不连续")
            prev = seq
            if status:
                if "temperature_centi_c" in row or "humidity_centi_pct" in row:
                    raise ValueError("故障帧携带测量值")
                bad += 1
                consecutive = 0
                if recovery and status == 1 and attempts == 3 and good:
                    if first_loss is None:
                        first_loss = good
                else:
                    errors.append(f"第 {i} 帧异常状态 {status}")
                continue
            if row["address"] not in (118, 119) or address not in (None, row["address"]):
                raise ValueError("传感器地址异常或发生切换")
            if not (-4000 <= row["temperature_centi_c"] <= 8500 and
                    0 <= row["humidity_centi_pct"] <= 10000):
                raise ValueError("温湿度越界")
            address = row["address"]
            good += 1
            consecutive += 1
        except (KeyError, ValueError) as exc:
            errors.append(f"第 {i} 帧无效：{exc}")
    if len(lines) < minimum:
        errors.append(f"仅收到 {len(lines)}/{minimum} 帧")
    if recovery and first_loss is None:
        errors.append("缺少正常采样后的总线失联证据")
    if consecutive < 3:
        errors.append("结尾缺少连续三帧正常采样")
    return {"status": "fail" if errors else "pass", "frames": len(lines),
            "valid_before_first_loss": first_loss, "consecutive_final": consecutive,
            "valid_samples": good, "fault_frames": bad, "address": address,
            "mode": "recovery" if recovery else "steady", "errors": errors}
