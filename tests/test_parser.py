"""M1 解析器 v0 测试：合成样例。可直接运行：python tests/test_parser.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.parser import parse_project

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "DemoSensor"


def main() -> int:
    board = parse_project(FIXTURE)
    refs = {c["ref"] for c in board["components"]}
    assert refs == {"U1", "U2", "R1"}, f"器件提取不符: {refs}"
    assert board["mcu"]["part"] == "STM32F103C8T6", "主控识别失败"
    net_names = {n["name"] for n in board["nets"]}
    assert net_names == {"I2C1_SCL", "I2C1_SDA"}, f"网络提取不符: {net_names}"
    scl = next(n for n in board["nets"] if n["name"] == "I2C1_SCL")
    assert {"ref": "U2", "pin": "SCL"} in scl["pins"], "引脚连接提取失败"
    assert board["stats"]["unknown_types"].get("SOMETHING_NEW") == 1, "未知记录未计数"
    print("test_parser: ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
