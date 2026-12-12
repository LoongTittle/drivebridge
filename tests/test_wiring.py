"""检查网表路径、外设接反和驱动生成的一致性。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.checks import check_board
from drivebridge.gen_driver import generate_drivers
from drivebridge.parser import parse_project

FIXTURES = Path(__file__).parent / "fixtures"


def issues(board, code):
    return [f["message"] for f in check_board(board)["findings"] if f["check"] == code]


def main():
    # DemoSensor 的 R1 跨接 SCL/SDA，不能视为任一信号的上拉。
    assert len(issues(parse_project(FIXTURES / "DemoSensor"), "C4")) == 2
    board = parse_project(FIXTURES / "RealDemo")
    scl, sda = board["nets"]
    supply = {"name": "GND", "pins": []}
    board["nets"].append(supply)
    for i, net in enumerate((scl, sda), 1):
        ref = f"R{i}"
        board["components"].append({"ref": ref, "part": "Resistor"})
        net["pins"].append({"ref": ref, "pin": "1"})
        supply["pins"].append({"ref": ref, "pin": "2"})
        if i == 1:
            assert len(issues(board, "C4")) == 2
            supply["name"] = "3V3"
            missing = issues(board, "C4")
            assert len(missing) == 1 and "SDA" in missing[0]
    assert not issues(board, "C4")

    for fault in ("swap", "missing", "split"):
        board = parse_project(FIXTURES / "RealDemo")
        scl, sda = board["nets"]
        if fault == "swap":
            scl["pins"][1]["pin"], sda["pins"][1]["pin"] = "SDA", "SCL"
        elif fault == "missing":
            board["nets"].pop()
        else:
            sda["name"] = "I2C2_SDA"
        assert issues(board, "C8"), fault
        assert not generate_drivers(board)["drivers"], fault

    board = parse_project(FIXTURES / "RealDemo")
    board["components"][0]["part"] = "STM32F407ZGT6"
    for net, pin in zip(board["nets"], ["PB8", "PB9"]):
        net["name"] = net["name"].lower()
        net["pins"][0]["pin"] = pin
    assert not issues(board, "C7")
    assert generate_drivers(board)["drivers"][0]["instance"] == "I2C1"
    print("test_wiring: ALL PASS")


if __name__ == "__main__":
    main()
