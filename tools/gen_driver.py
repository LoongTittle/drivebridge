#!/usr/bin/env python3
"""命令行入口：python3 tools/gen_driver.py <工程目录> [输出目录]，
解析 .eprj3 并生成 M4 外设驱动骨架 <器件小写>.h / .c。默认输出到 ./generated。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.gen_driver import generate_drivers, write_drivers
from drivebridge.parser import parse_project

if __name__ == "__main__":
    if len(sys.argv) < 2 or len(sys.argv) > 3:
        print("用法: python3 tools/gen_driver.py <eprj3工程目录> [输出目录]",
              file=sys.stderr)
        raise SystemExit(2)
    board = parse_project(sys.argv[1])
    out_dir = sys.argv[2] if len(sys.argv) == 3 else "generated"
    result = generate_drivers(board)
    paths = write_drivers(board, out_dir, result=result)
    print(json.dumps({"output": {k: str(v) for k, v in paths.items()},
                      "drivers": [d["part"] for d in result["drivers"]],
                      "warnings": result["warnings"]},
                     ensure_ascii=False, indent=2))
