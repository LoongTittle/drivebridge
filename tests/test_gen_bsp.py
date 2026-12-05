"""M4 BSP 生成器测试：以真实格式样例 RealDemo 为输入，
断言生成的 bsp.h / bsp.c 与原理图接线及知识库主控信息一致。
运行：python3 tests/test_gen_bsp.py"""
import copy
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.checks import load_devices
from drivebridge.gen_bsp import generate_bsp, write_bsp
from drivebridge.parser import parse_project

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "RealDemo"


def main() -> int:
    devices = load_devices()
    board = parse_project(FIXTURE)

    # 1. RealDemo：只接了 I2C1，应只生成 i2c1 初始化；系统初始化含主控信息
    result = generate_bsp(board, devices)
    assert result["buses"] == ["I2C1"], result["buses"]
    assert '#include "pinmux.h"' in result["header"], result["header"]
    assert "int bsp_system_init(void);" in result["header"], result["header"]
    assert "int bsp_i2c1_init(void);" in result["header"], result["header"]
    assert "bsp_usart1_init" not in result["header"], result["header"]
    assert "STM32F103C8T6" in result["source"], result["source"]
    assert "Cortex-M3" in result["source"], result["source"]
    assert "72 MHz" in result["source"], result["source"]
    assert "int bsp_i2c1_init(void)" in result["source"], result["source"]
    assert "SCL=PB6" in result["source"] and "SDA=PB7" in result["source"], \
        result["source"]
    assert "TODO" in result["source"], result["source"]
    assert result["warnings"] == [], result["warnings"]

    # 2. 只接一半信号：仍生成 i2c1 初始化，pinmux 的缺失告警应透传
    half = copy.deepcopy(board)
    half["nets"] = [n for n in half["nets"] if n["name"] != "I2C1_SDA"]
    half_result = generate_bsp(half, devices)
    assert half_result["buses"] == ["I2C1"], half_result["buses"]
    assert "int bsp_i2c1_init(void);" in half_result["header"]
    assert any("SDA" in w for w in half_result["warnings"]), \
        half_result["warnings"]

    # 3. 无接线总线：只生成系统初始化，并告警
    empty = copy.deepcopy(board)
    empty["nets"] = []
    empty_result = generate_bsp(empty, devices)
    assert empty_result["buses"] == [], empty_result["buses"]
    assert "bsp_system_init" in empty_result["header"]
    assert "bsp_i2c1_init" not in empty_result["header"]
    assert any("仅生成系统初始化" in w for w in empty_result["warnings"]), \
        empty_result["warnings"]

    # 4. 未知主控：拒绝瞎猜，抛错
    unknown = copy.deepcopy(board)
    unknown["components"][0]["part"] = "NOT_A_REAL_MCU"
    try:
        generate_bsp(unknown, devices)
    except ValueError:
        pass
    else:
        raise AssertionError("未知主控应抛 ValueError")

    # 5. 落盘：write_bsp 写出 bsp.h 与 bsp.c
    with tempfile.TemporaryDirectory() as tmp:
        paths = write_bsp(board, tmp, devices)
        assert paths["header"].name == "bsp.h" and paths["header"].exists()
        assert paths["source"].name == "bsp.c" and paths["source"].exists()
        assert "bsp_system_init" in paths["source"].read_text(encoding="utf-8")

    print("test_gen_bsp: ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
