"""一条命令完成原理图预检、代码生成与验证。"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.pipeline import build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path, help="含 .eprj3 的工程目录")
    parser.add_argument("-o", "--output", type=Path, required=True, help="新的输出目录")
    parser.add_argument("--arm", action="store_true", help="要求 ARM 裸机目标文件编译通过")
    parser.add_argument("--firmware", action="store_true", help="链接 F103 + BME280 参考固件")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--netlist", type=Path, help="离线核对 Protel2 .net 文件")
    source.add_argument("--session", help="从已打开的嘉立创原理图会话只读导出网表")
    parser.add_argument("--cli", default="lceda-pro", help="EDA 客户端可执行文件路径")
    args = parser.parse_args()
    try:
        result = build(args.project, args.output, arm=args.arm, firmware=args.firmware,
                       netlist=args.netlist,
                       session=args.session, cli=args.cli)
    except OSError as exc:
        result = {"status": "error", "stage": "output", "reason": str(exc)}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {"pass": 0, "pass_with_warnings": 0, "blocked": 1, "fail": 1,
            "error": 2}[result["status"]]


if __name__ == "__main__":
    sys.exit(main())
