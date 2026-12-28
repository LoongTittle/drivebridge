"""E5 校验门 CLI：默认校验 data/devices.json，也可传一个待并入的条目文件。

用法：python3 tools/validate_device.py [文件.json]
退出码 0 = 全部通过；1 = 有问题（逐条打印）。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from drivebridge.device_template import DEVICES_PATH, validate_devices  # noqa: E402


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEVICES_PATH
    data = json.loads(path.read_text(encoding="utf-8"))
    problems = validate_devices(data)
    if problems:
        print(f"{path.name} 未过校验门（{len(problems)} 个问题）：")
        for p in problems:
            print(" -", p)
        return 1
    print(f"{path.name} 过校验门：{len(data['devices'])} 条器件结构自洽"
          "（引脚属实与否仍以 source 出处为准）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
