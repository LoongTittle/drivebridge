#!/usr/bin/env python3
"""命令行入口：python tools/parse.py <工程目录> 输出 board.json 到 stdout。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.parser import parse_project

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("用法: python tools/parse.py <eprj3工程目录>", file=sys.stderr)
        raise SystemExit(2)
    print(json.dumps(parse_project(sys.argv[1]), ensure_ascii=False, indent=2))
