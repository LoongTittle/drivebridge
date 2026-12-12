"""M4 代码生成器 · 业务固件骨架（四类生成中的第四类，最后一类）。

输入 board.json（唯一事实源）+ 器件知识库，输出 main.c：
- 头部 include bsp.h 与每个已接线外设的驱动头文件；
- main() 按「系统初始化 -> 各总线 BSP 初始化 -> 各外设驱动初始化」
  的顺序调用，任一步失败返回 -1；
- 主循环 ``while (1)`` 只留 TODO：业务采样/换算/输出逻辑由人工或
  后续生成器按数据手册填充，本模块不编造寄存器地址、换算公式或
  业务行为；
- 器件与总线清单一律以 pinmux / 驱动生成结果（原理图实际接线）为准；
  无已接线外设时仍生成空应用骨架（系统初始化 + 空主循环），并告警。

状态口径：已跑通（自造样例 + 真实格式样例 RealDemo）；生成结果尚未经过
真实工程编译验证（那是 M5 的事），不写成已验证。
"""
from __future__ import annotations

from pathlib import Path

from drivebridge.checks import load_devices
from drivebridge.gen_bsp import generate_bsp
from drivebridge.gen_driver import _slug, generate_drivers


def generate_app(board: dict, devices: dict | None = None) -> dict:
    """生成业务固件骨架 main.c。

    返回 {"source", "devices", "buses", "warnings"}。
    主控不在知识库时抛 ValueError（与 pinmux / BSP / 驱动同口径，拒绝瞎猜）。
    """
    devices = devices if devices is not None else load_devices()
    bsp = generate_bsp(board, devices)
    drivers = generate_drivers(board, devices)
    warnings = list(bsp["warnings"])
    for w in drivers["warnings"]:
        if w not in warnings:
            warnings.append(w)
    buses = bsp["buses"]
    names = [_slug(d["part"]) for d in drivers["drivers"]]
    if not names:
        warnings.append("无已接线外设，仅生成空应用骨架（系统初始化 + 空主循环）")

    lines = [
        "/* 由 DriveBridge 生成：业务固件骨架",
        " * 来源：board.json（原理图实际接线）+ data/devices.json",
        " * 注意：本文件只含应用骨架；主循环里的业务逻辑（采样、换算、输出）",
        " *       由人工按数据手册填充，不在此处编造寄存器地址或换算公式。",
        " */",
        '#include "bsp.h"',
    ]
    for name in names:
        lines.append(f'#include "{name}.h"')
    lines += [
        "",
        "int main(void)",
        "{",
        "    if (bsp_system_init() != 0)",
        "        return -1;",
    ]
    for b in buses:
        lines += [
            "",
            f"    if (bsp_{b.lower()}_init() != 0)",
            "        return -1;",
        ]
    for d, name in zip(drivers["drivers"], names):
        lines += [
            "",
            f"    /* 外设：{d['part']}（{d['ref']}），{d['bus']} {d['instance']} */",
            f"    if ({name}_init() != 0)",
            "        return -1;",
        ]
    lines += [
        "",
        "    /* 常驻主循环是固件入口的预期行为，仅豁免此循环头。 */",
        "#if defined(__GNUC__) && __GNUC__ >= 14 && !defined(__clang__)",
        '#pragma GCC diagnostic push',
        '#pragma GCC diagnostic ignored "-Wanalyzer-infinite-loop"',
        "#endif",
        "    while (1) {",
        "#if defined(__GNUC__) && __GNUC__ >= 14 && !defined(__clang__)",
        "#pragma GCC diagnostic pop",
        "#endif",
    ]
    if names:
        lines.append(
            "        /* TODO: 业务主循环——按数据手册调用各外设驱动读取数据，")
        lines.append(
            "         *       在此做换算与业务处理（如经总线读到原始值再换算成物理量）；")
        lines.append(
            "         *       当前骨架不实现采样与换算，只留循环供人工填充。 */")
        for d, name in zip(drivers["drivers"], names):
            lines.append(
                f"        /* TODO: 调用 {name}_read_reg 读取 {d['part']} 数据 */")
    else:
        lines.append(
            "        /* TODO: 业务主循环——当前工程无已接线外设，接线后重新生成。 */")
    lines += [
        "    }",
        "",
        "    return 0;",
        "}",
        "",
    ]
    source = "\n".join(lines)

    return {"source": source,
            "devices": [d["part"] for d in drivers["drivers"]],
            "buses": buses, "warnings": warnings}


def write_app(board: dict, out_dir: str | Path,
              devices: dict | None = None, result: dict | None = None
              ) -> dict[str, Path]:
    """把 main.c 写到输出目录，返回 {"main.c": 路径}。"""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if result is None:
        result = generate_app(board, devices)
    main_path = out_dir / "main.c"
    main_path.write_text(result["source"], encoding="utf-8")
    return {"main.c": main_path}
