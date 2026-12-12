#!/usr/bin/env python3
"""命令行入口：python3 tools/repair.py <工程目录> [输出目录]，
解析 .eprj3、生成 M4 四类输出并跑 M5 回 M4 修正循环（语法 + analyzer 类）。
退出码 0 = 最终验证通过，1 = 修复后仍未通过。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.parser import parse_project
from drivebridge.repair import repair_loop
from drivebridge.gen_app import write_app
from drivebridge.gen_bsp import write_bsp
from drivebridge.gen_driver import write_drivers
from drivebridge.gen_pinmux import write_pinmux

if __name__ == "__main__":
    if len(sys.argv) < 2 or len(sys.argv) > 3:
        print("用法: python3 tools/repair.py <eprj3工程目录> [输出目录]",
              file=sys.stderr)
        raise SystemExit(2)
    board = parse_project(sys.argv[1])
    out_dir = sys.argv[2] if len(sys.argv) == 3 else "generated"
    write_pinmux(board, out_dir)
    write_bsp(board, out_dir)
    write_drivers(board, out_dir)
    write_app(board, out_dir)
    record = repair_loop(board, out_dir)
    print(json.dumps({"repaired": record["repaired"],
                      "rounds": record["rounds"],
                      "note": record["note"],
                      "final_overall": record["final"]["overall"],
                      "fix_list_total": record["final"]["fix_list_total"]},
                     ensure_ascii=False, indent=2))
    raise SystemExit(0 if record["repaired"] else 1)
