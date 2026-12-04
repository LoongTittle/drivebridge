"""M4 引脚复用生成器测试：以真实格式样例 RealDemo 为输入，
断言生成的 pinmux.h 与原理图接线一致。运行：python3 tests/test_gen_pinmux.py"""
import copy
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.checks import load_devices
from drivebridge.gen_pinmux import generate_pinmux, write_pinmux
from drivebridge.parser import parse_project

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "RealDemo"


def main() -> int:
    devices = load_devices()
    board = parse_project(FIXTURE)

    # 1. RealDemo：I2C1 两条线应原样落进头文件，主控引脚与原理图一致
    result = generate_pinmux(board, devices)
    assert result["header"].startswith("/* 由 DriveBridge 生成"), "缺少生成头注释"
    assert '#define PIN_I2C1_SCL "PB6"' in result["header"], result["header"]
    assert '#define PIN_I2C1_SDA "PB7"' in result["header"], result["header"]
    assert len(result["pins"]) == 2, result["pins"]
    assert result["pins"][0]["net"] == "I2C1_SCL"
    assert result["warnings"] == [], result["warnings"]

    # 2. 错接引脚：以原理图为准输出实测引脚，只记 warning，不擅自改值
    bad = copy.deepcopy(board)
    for n in bad["nets"]:
        if n["name"] == "I2C1_SCL":
            for p in n["pins"]:
                if p["ref"] == "U1":
                    p["pin"] = "PB5"
    bad_result = generate_pinmux(bad, devices)
    assert '#define PIN_I2C1_SCL "PB5"' in bad_result["header"], bad_result["header"]
    assert any("PB6" in w and "PB5" in w for w in bad_result["warnings"]), \
        bad_result["warnings"]

    # 3. 只接一半信号：应警告缺失的 SDA
    half = copy.deepcopy(board)
    half["nets"] = [n for n in half["nets"] if n["name"] != "I2C1_SDA"]
    half_result = generate_pinmux(half, devices)
    assert len(half_result["pins"]) == 1, half_result["pins"]
    assert any("SDA" in w for w in half_result["warnings"]), half_result["warnings"]

    # 4. 未知主控：拒绝瞎猜，抛错
    unknown = copy.deepcopy(board)
    unknown["components"][0]["part"] = "NOT_A_REAL_MCU"
    try:
        generate_pinmux(unknown, devices)
    except ValueError:
        pass
    else:
        raise AssertionError("未知主控应抛 ValueError")

    # 5. 落盘：write_pinmux 写出可读的 pinmux.h
    with tempfile.TemporaryDirectory() as tmp:
        path = write_pinmux(board, tmp, devices)
        assert path.name == "pinmux.h" and path.exists()
        assert '#define PIN_I2C1_SDA "PB7"' in path.read_text(encoding="utf-8")

    print("test_gen_pinmux: ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
