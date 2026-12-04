#!/usr/bin/env python3
"""命令行入口：python tools/check.py <工程目录>，输出 M3 就绪检查报告（JSON）。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.checks import check_board
from drivebridge.parser import parse_project

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("用法: python tools/check.py <eprj3工程目录>", file=sys.stderr)
        raise SystemExit(2)
    print(json.dumps(check_board(parse_project(sys.argv[1])),
                     ensure_ascii=False, indent=2))
