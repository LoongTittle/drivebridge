"""M4 代码生成器 · 外设驱动骨架（四类生成中的第三类）。

输入 board.json（唯一事实源）+ 器件知识库，为每个已接线外设生成
``<器件小写>.h / .c``，例如 BME280 -> bme280.h / bme280.c：
- 头文件：总线地址宏（仅当知识库 notes 里写明地址时才生成；多个
  可选地址时取第一个并在注释里列出其余选项与取决条件，不瞎猜）、
  ``<器件>_init()`` 与通用总线读写桩 ``<器件>_read_reg()`` /
  ``<器件>_write_reg()`` 原型；
- 源文件：init 先调 ``bsp_<实例>_init()`` 再留 TODO；读写桩只做总线
   plumbing 骨架，函数体留 TODO。
- 知识库里没有寄存器表，本模块不编造任何器件寄存器地址/值；寄存器
  级实现是业务固件生成器（M4 第四类）与人工补全的事。
- 外设挂在哪条总线实例上，以 pinmux 生成结果（原理图实际接线）为准；
  未接线外设不生成、只告警；不在知识库的外设跳过并告警。

状态口径：已跑通（自造样例 + 真实格式样例 RealDemo）；生成结果尚未经过
真实工程编译验证（那是 M5 的事），不写成已验证。
"""
from __future__ import annotations

import re
from pathlib import Path

from drivebridge.checks import load_devices
from drivebridge.gen_pinmux import find_mcu, generate_pinmux

_ADDR_RE = re.compile(r"0[xX][0-9A-Fa-f]+")


def _slug(part: str) -> str:
    """器件型号 -> C 标识符小写，如 BME280 -> bme280。"""
    return re.sub(r"[^0-9a-z]+", "_", part.lower()).strip("_")


def _addresses(iface: dict) -> list[str]:
    """从知识库接口 notes 里提取写明的总线地址（保持出现顺序、去重）。"""
    seen: list[str] = []
    for addr in _ADDR_RE.findall(iface.get("notes", "")):
        if addr not in seen:
            seen.append(addr)
    return seen


def _peripheral_bus(comp: dict, kb: dict, pinmux_pins: list[dict]
                    ) -> tuple[str, str] | None:
    """外设所挂的总线：它的引脚落在哪些 pinmux 已确认接线的网络上。

    返回 (bus, instance)，如 ("I2C", "I2C1")；未接上任何总线返回 None。
    """
    comp_nets = {p.get("net") for p in comp.get("pins", []) if p.get("net")}
    for pin in pinmux_pins:
        if pin["net"] in comp_nets:
            return pin["bus"], pin["instance"]
    return None


def _generate_one(comp: dict, kb: dict, bus: str, instance: str) -> dict:
    """为单个已接线外设生成头文件与源文件文本。"""
    part = comp["part"]
    name = _slug(part)
    iface = (kb.get("interfaces") or [{}])[0]
    addrs = _addresses(iface)
    notes = iface.get("notes", "")

    addr_lines = []
    if addrs:
        addr_lines.append(f"#define {name.upper()}_BUS_ADDR {addrs[0]}")
        if len(addrs) > 1:
            addr_lines.append(
                f"/* 注意：知识库 notes 写明可选地址 {'/'.join(addrs)}"
                f"（{notes}）；")
            addr_lines.append(
                " * 默认取第一个，实际值取决于硬件接法，生成后请按原理图核对。 */")
        else:
            addr_lines.append(f"/* 总线地址（来源：知识库 notes：{notes}） */")
    else:
        addr_lines.append("/* 注意：知识库未写明总线地址，生成后请查数据手册补上。 */")

    guard = f"DRIVEBRIDGE_{name.upper()}_H"
    h_lines = [
        "/* 由 DriveBridge 生成：外设驱动骨架",
        " * 来源：board.json（原理图实际接线）+ data/devices.json",
        " * 注意：本文件只含驱动骨架；知识库无寄存器表，寄存器级实现",
        " *       不在此处编造，由业务固件生成器与人工补全。",
        " */",
        f"#ifndef {guard}",
        f"#define {guard}",
        "",
        '#include "bsp.h"',
        "#include <stdint.h>",
        "",
        f"/* 外设：{part}（{comp.get('ref', '?')}），挂在 {bus} 总线 {instance} 上 */",
        "",
    ] + addr_lines + [
        "",
        f"/* 初始化：先调 bsp_{instance.lower()}_init()，再做器件级配置 */",
        f"int {name}_init(void);",
        "",
        "/* 通用总线读写桩：只做 plumbing 骨架，寄存器地址由调用方按数据手册给 */",
        f"int {name}_read_reg(uint8_t reg, uint8_t *buf, uint8_t len);",
        f"int {name}_write_reg(uint8_t reg, const uint8_t *buf, uint8_t len);",
        "",
        f"#endif /* {guard} */",
    ]
    header = "\n".join(h_lines) + "\n"

    c_lines = [
        "/* 由 DriveBridge 生成：外设驱动骨架",
        f" * 外设：{part}（{comp.get('ref', '?')}），{bus} {instance}",
        " * 本文件只做驱动骨架：函数体留 TODO，不编造寄存器地址/值。",
        " */",
        f'#include "{name}.h"',
        "",
        f"int {name}_init(void)",
        "{",
        f"    if (bsp_{instance.lower()}_init() != 0)",
        "        return -1;",
        "    /* TODO: 按数据手册填器件级初始化（复位、配置寄存器等）；",
        "     *       当前骨架不写寄存器，只留接口供业务固件生成器填充。 */",
        "    return 0;",
        "}",
        "",
        f"int {name}_read_reg(uint8_t reg, uint8_t *buf, uint8_t len)",
        "{",
        "    (void)reg; (void)buf; (void)len;",
        f"    /* TODO: 经 {instance} 读 len 字节（I2C 用总线地址宏，SPI 用片选）；",
        "     *       当前骨架不实现总线事务，只留接口。 */",
        "    return -1;",
        "}",
        "",
        f"int {name}_write_reg(uint8_t reg, const uint8_t *buf, uint8_t len)",
        "{",
        "    (void)reg; (void)buf; (void)len;",
        "    /* TODO: 经 " + instance + " 写寄存器（同 read_reg 的总线约定）。 */",
        "    return -1;",
        "}",
        "",
    ]
    source = "\n".join(c_lines)

    return {"part": part, "ref": comp.get("ref", ""), "bus": bus,
            "instance": instance, "header": header, "source": source}


def generate_drivers(board: dict, devices: dict | None = None) -> dict:
    """生成全部已接线外设的驱动骨架。

    返回 {"drivers": [...], "warnings": [...]}。
    主控不在知识库时抛 ValueError（与 pinmux / BSP 同口径，拒绝瞎猜）。
    """
    devices = devices if devices is not None else load_devices()
    mcu = find_mcu(board, devices)
    if mcu is None:
        raise ValueError("未找到知识库中有 core 字段的主控器件，无法生成驱动")
    pinmux = generate_pinmux(board, devices)
    warnings = list(pinmux["warnings"])

    drivers = []
    for comp in board.get("components", []):
        part = comp.get("part", "")
        if comp is mcu or comp.get("ref") == mcu.get("ref"):
            continue
        kb = devices.get(part)
        if kb is None:
            warnings.append(f"{comp.get('ref')}（{part}）不在知识库中，跳过驱动生成")
            continue
        if kb.get("core"):
            continue
        if not kb.get("interfaces"):
            warnings.append(f"{part} 知识库无接口定义，跳过驱动生成")
            continue
        bus = _peripheral_bus(comp, kb, pinmux["pins"])
        if bus is None:
            warnings.append(
                f"{comp.get('ref')}（{part}）未接上任何已确认总线，跳过驱动生成")
            continue
        drivers.append(_generate_one(comp, kb, bus[0], bus[1]))
    return {"drivers": drivers, "warnings": warnings}


def write_drivers(board: dict, out_dir: str | Path,
                  devices: dict | None = None, result: dict | None = None
                  ) -> dict[str, Path]:
    """把每个外设的 <器件小写>.h / .c 写到输出目录，返回 {文件名: 路径}。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if result is None:
        result = generate_drivers(board, devices)
    paths: dict[str, Path] = {}
    for d in result["drivers"]:
        name = _slug(d["part"])
        h_path = out_dir / f"{name}.h"
        c_path = out_dir / f"{name}.c"
        h_path.write_text(d["header"], encoding="utf-8")
        c_path.write_text(d["source"], encoding="utf-8")
        paths[f"{name}.h"] = h_path
        paths[f"{name}.c"] = c_path
    return paths
