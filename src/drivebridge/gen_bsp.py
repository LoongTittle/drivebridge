"""M4 代码生成器 · BSP 骨架（四类生成中的第二类）。

输入 board.json（唯一事实源）+ 器件知识库，输出 bsp.h / bsp.c：
- bsp.h：``#include "pinmux.h"`` + ``bsp_system_init()`` 与每条已接线总线
  的 ``bsp_<实例>_init()`` 原型（实例名小写，如 bsp_i2c1_init）；
- bsp.c：系统时钟初始化骨架（时钟值取自知识库）+ 每条已接线总线的
  初始化骨架，函数内只列出实际接线引脚并留 TODO，寄存器配置由
  M4 驱动生成器接手——本模块不编造寄存器值。
- 已接线总线以 pinmux 生成结果为准（原理图实际接线），未接线的
  总线不生成初始化函数；warnings 原样透传 pinmux 的告警。

状态口径：已跑通（自造样例 + 真实格式样例 RealDemo）；生成结果尚未经过
真实工程编译验证（那是 M5 的事），不写成已验证。
"""
from __future__ import annotations

from pathlib import Path

from drivebridge.checks import load_devices
from drivebridge.gen_pinmux import find_mcu, generate_pinmux


def _bus_instances(pins: list[dict]) -> list[str]:
    """按 pinmux 生成结果去重出已接线总线实例，保持首次出现顺序。"""
    seen: list[str] = []
    for p in pins:
        if p["instance"] not in seen:
            seen.append(p["instance"])
    return seen


def generate_bsp(board: dict, devices: dict | None = None) -> dict:
    """生成 BSP 骨架。返回 {"header", "source", "buses", "warnings"}。

    主控不在知识库时抛 ValueError（与 pinmux 同口径，拒绝瞎猜）。
    """
    devices = devices if devices is not None else load_devices()
    mcu = find_mcu(board, devices)
    if mcu is None:
        raise ValueError("未找到知识库中有 core 字段的主控器件，无法生成 BSP")
    kb = devices[mcu["part"]]
    pinmux = generate_pinmux(board, devices)
    buses = _bus_instances(pinmux["pins"])
    warnings = list(pinmux["warnings"])
    if not buses:
        warnings.append("未发现已接线总线，仅生成系统初始化")

    core = kb.get("core") or "未知内核"
    clock = kb.get("clock_mhz")
    clock_text = f"{clock} MHz" if clock else "未知（查数据手册补）"
    package = kb.get("package") or "未知封装"
    vendor = kb.get("vendor") or "未知厂商"
    pins_by_bus = {b: [p for p in pinmux["pins"] if p["instance"] == b]
                   for b in buses}

    h_lines = [
        "/* 由 DriveBridge 生成：BSP 骨架",
        " * 来源：board.json（原理图实际接线）+ data/devices.json",
        " * 注意：本文件只含初始化骨架；寄存器级配置由 M4 驱动生成器接手，",
        " *       不在此处编造寄存器值。",
        " */",
        "#ifndef DRIVEBRIDGE_BSP_H",
        "#define DRIVEBRIDGE_BSP_H",
        "",
        '#include "pinmux.h"',
        "",
        f"/* 主控：{mcu['part']}（{mcu['ref']}），{core}，{clock_text}，{package} */",
        "",
        "/* 系统时钟与基础初始化 */",
        "int bsp_system_init(void);",
        "",
    ]
    for b in buses:
        h_lines.append(f"/* {b} 初始化（接线见 bsp.c 注释） */")
        h_lines.append(f"int bsp_{b.lower()}_init(void);")
    h_lines.append("")
    h_lines.append("#endif /* DRIVEBRIDGE_BSP_H */")
    header = "\n".join(h_lines) + "\n"

    c_lines = [
        "/* 由 DriveBridge 生成：BSP 骨架",
        f" * 主控：{mcu['part']}，{core}，{clock_text}，{package}，{vendor}",
        " * 本文件只做初始化骨架：函数体留 TODO，寄存器配置由驱动生成器接手。",
        " */",
        '#include "bsp.h"',
        "",
        "int bsp_system_init(void)",
        "{",
        f"    /* TODO: 按 {vendor} 参考手册配置系统时钟到 {clock_text}；",
        "     *       当前骨架不写寄存器，只留接口供驱动生成器填充。 */",
        "    return 0;",
        "}",
        "",
    ]
    for b in buses:
        pins = pins_by_bus[b]
        pin_list = ", ".join(f"{p['signal']}={p['mcu_pin']}" for p in pins)
        c_lines += [
            f"int bsp_{b.lower()}_init(void)",
            "{",
            f"    /* {b} 已接线：{pin_list}（引脚宏见 pinmux.h：PIN_{b}_*） */",
            "    /* TODO: 按参考手册填寄存器配置（时钟使能、复用、速率等）；",
            "     *       当前骨架不写寄存器，只留接口供驱动生成器填充。 */",
            "    return 0;",
            "}",
            "",
        ]
    source = "\n".join(c_lines)

    return {"header": header, "source": source, "buses": buses,
            "warnings": warnings}


def write_bsp(board: dict, out_dir: str | Path,
              devices: dict | None = None, result: dict | None = None
              ) -> dict[str, Path]:
    """把 bsp.h / bsp.c 写到输出目录，返回 {"header": 路径, "source": 路径}。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if result is None:
        result = generate_bsp(board, devices)
    header_path = out_dir / "bsp.h"
    source_path = out_dir / "bsp.c"
    header_path.write_text(result["header"], encoding="utf-8")
    source_path.write_text(result["source"], encoding="utf-8")
    return {"header": header_path, "source": source_path}
