"""M1 解析器 v1 测试：按官方格式文档构造的真实格式样例（shell||body| 记录、
多文档分段、ATTR 属性、LINE/WIRE 几何连通）。运行：python tests/test_parser_v1.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.parser import parse_project

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "RealDemo"


def main() -> int:
    board = parse_project(FIXTURE)
    comps = {c["ref"]: c for c in board["components"]}
    assert set(comps) == {"U1", "U2"}, f"器件提取不符: {set(comps)}"
    assert comps["U1"]["part"] == "STM32F103C8T6", f"主控型号不符: {comps['U1']['part']}"
    assert comps["U2"]["part"] == "BME280", f"传感器型号不符: {comps['U2']['part']}"

    nets = {n["name"]: n for n in board["nets"]}
    assert "I2C1_SCL" in nets and "I2C1_SDA" in nets, f"网络命名不符: {set(nets)}"
    scl_pins = {(p["ref"], p["pin"]) for p in nets["I2C1_SCL"]["pins"]}
    assert scl_pins == {("U1", "PB6"), ("U2", "SCL")}, f"SCL 连接不符: {scl_pins}"
    sda_pins = {(p["ref"], p["pin"]) for p in nets["I2C1_SDA"]["pins"]}
    assert sda_pins == {("U1", "PB7"), ("U2", "SDA")}, f"SDA 连接不符: {sda_pins}"

    u1_pins = {p["name"]: p for p in comps["U1"]["pins"]}
    assert u1_pins["PB6"]["net"] == "I2C1_SCL" and u1_pins["PB6"]["number"] == "25"
    assert board["stats"]["documents"] == 4, f"文档分段不符: {board['stats']['documents']}"
    assert board["stats"]["unconnected_pins"] == 0, "不应有未连接引脚"
    print("test_parser_v1: ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
