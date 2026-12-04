"""M4 代码生成器 · 引脚复用配置（四类生成中的第一类）。

输入 board.json（唯一事实源）+ 器件知识库，输出 pinmux.h：
- 每条已接线的总线信号一条 ``#define PIN_<总线>_<实例>_<信号> "<主控引脚>"``；
- 附一张网表注释：网络名 -> 主控引脚 -> 总线功能，便于人工核对。
- 引脚一律以原理图实际接线为准；与知识库固定复用不符时只记 warning，
  不擅自改成知识库值（错接由 M3 的 C7 拦，生成器不替原理图做主）。

状态口径：已跑通（自造样例 + 真实格式样例 RealDemo）；生成结果尚未经过
真实工程编译验证（那是 M5 的事），不写成已验证。
"""
from __future__ import annotations

import json
from pathlib import Path

from drivebridge.checks import load_devices

HEADER = """/* 由 DriveBridge 生成：引脚复用配置
 * 来源：board.json（原理图实际接线）+ data/devices.json
 * 注意：confidence=standard 的映射生成前仍需以数据手册复核；
 * 本文件只做引脚定义，不含外设初始化（那是 BSP 生成器的事）。
 */
#ifndef DRIVEBRIDGE_PINMUX_H
#define DRIVEBRIDGE_PINMUX_H

"""


def find_mcu(board: dict, devices: dict) -> dict | None:
    """找主控：器件库中有 core 字段的第一个器件。"""
    for c in board.get("components", []):
        kb = devices.get(c.get("part", ""))
        if kb and kb.get("core"):
            return c
    return None


def _expected_pins(iface: dict, signal: str) -> set[str]:
    pins = {iface.get("signals", {}).get(signal, "")}
    pins.add(iface.get("alt_signals", {}).get(signal, ""))
    return {p for p in pins if p}


def generate_pinmux(board: dict, devices: dict | None = None) -> dict:
    """生成引脚复用配置。返回 {"header": str, "pins": [...], "warnings": [...]}。

    pins 每项：{"bus", "instance", "signal", "net", "mcu_pin"}。
    主控不在知识库时抛 ValueError（无法确定复用表，拒绝瞎猜）。
    """
    devices = devices if devices is not None else load_devices()
    mcu = find_mcu(board, devices)
    if mcu is None:
        raise ValueError("未找到知识库中有 core 字段的主控器件，无法生成引脚复用配置")

    kb = devices[mcu["part"]]
    nets = {n.get("name", ""): n for n in board.get("nets", [])}
    mcu_ref = mcu.get("ref")
    pins, warnings = [], []

    for iface in kb.get("interfaces", []):
        bus = iface.get("bus", "")
        instance = iface.get("instance", "")
        suffix = instance[len(bus):] if instance.startswith(bus) else ""
        found = 0
        for signal in iface.get("signals", {}):
            net_name = f"{bus}{suffix}_{signal}"
            net = nets.get(net_name)
            if net is None:
                continue
            found += 1
            mcu_pins = [p.get("pin") for p in net.get("pins", [])
                        if p.get("ref") == mcu_ref]
            if not mcu_pins:
                warnings.append(f"{net_name} 未接主控 {mcu_ref} 引脚")
                continue
            mcu_pin = mcu_pins[0]
            if not iface.get("flexible") and mcu_pin not in _expected_pins(iface, signal):
                expected = sorted(_expected_pins(iface, signal))
                warnings.append(
                    f"{net_name} 在 {mcu_ref} 上接 {mcu_pin}，知识库固定复用为 "
                    f"{'/'.join(expected)}（以原理图为准输出，错接由 M3 C7 拦）")
            pins.append({"bus": bus, "instance": instance, "signal": signal,
                         "net": net_name, "mcu_pin": mcu_pin})
        if 0 < found < len(iface.get("signals", {})):
            missing = [s for s in iface.get("signals", {})
                       if f"{bus}{suffix}_{s}" not in nets]
            warnings.append(f"{instance} 只接了部分信号，缺失：{', '.join(missing)}")

    lines = [HEADER]
    lines.append(f"/* 主控：{mcu['part']}（{mcu_ref}）"
                 f"；来源：{kb.get('source', '')} */\n")
    lines.append("/* 网络 -> 主控引脚 -> 总线功能 */")
    for p in pins:
        lines.append(f"/*   {p['net']:<12} {p['mcu_pin']:<6} "
                     f"{p['instance']} {p['signal']} */")
    lines.append("")
    for p in pins:
        macro = f"PIN_{p['instance']}_{p['signal']}"
        lines.append(f'#define {macro} "{p["mcu_pin"]}"')
    lines.append("")
    lines.append("#endif /* DRIVEBRIDGE_PINMUX_H */")
    return {"header": "\n".join(lines) + "\n", "pins": pins, "warnings": warnings}


def write_pinmux(board: dict, out_dir: str | Path,
                 devices: dict | None = None, result: dict | None = None) -> Path:
    """把 pinmux.h 写到输出目录，返回文件路径。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if result is None:
        result = generate_pinmux(board, devices)
    path = out_dir / "pinmux.h"
    path.write_text(result["header"], encoding="utf-8")
    return path
