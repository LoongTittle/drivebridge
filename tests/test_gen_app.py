"""M4 业务固件生成器测试：以真实格式样例 RealDemo 为输入，
断言生成的 main.c 与原理图接线及知识库信息一致，初始化顺序正确。
运行：python3 tests/test_gen_app.py"""
import copy
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.checks import load_devices
from drivebridge.gen_app import generate_app, write_app
from drivebridge.parser import parse_project

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "RealDemo"
DEMO_SENSOR = Path(__file__).resolve().parent / "fixtures" / "DemoSensor"


def main() -> int:
    devices = load_devices()
    board = parse_project(FIXTURE)

    # 1. RealDemo：BME280 挂在 I2C1 上，main.c 应按序初始化并留主循环
    result = generate_app(board, devices)
    src = result["source"]
    assert result["devices"] == ["BME280"], result["devices"]
    assert result["buses"] == ["I2C1"], result["buses"]
    assert '#include "bsp.h"' in src, src
    assert '#include "bme280.h"' in src, src
    assert "bsp_system_init()" in src, src
    assert "bsp_i2c1_init()" in src, src
    assert "bme280_init()" in src, src
    assert "while (1)" in src, src
    assert "TODO" in src, src
    # 初始化顺序：系统 -> 总线 -> 外设
    assert src.index("bsp_system_init()") < src.index("bsp_i2c1_init()") \
        < src.index("bme280_init()"), src
    assert "0xD0" not in src, "不编造寄存器地址（如 BME280 芯片 ID 寄存器）"
    assert result["warnings"] == [], result["warnings"]

    # 2. 同一总线换 SSD1306：头文件与 init 调用跟着换
    oled = copy.deepcopy(board)
    oled["components"][1]["part"] = "SSD1306"
    oled_result = generate_app(oled, devices)
    assert oled_result["devices"] == ["SSD1306"], oled_result["devices"]
    assert '#include "ssd1306.h"' in oled_result["source"]
    assert "ssd1306_init()" in oled_result["source"]
    assert "bme280" not in oled_result["source"], oled_result["source"]

    # 3. 知识库外器件（DemoSensor 的 AP3216C）：无驱动可引，仍生成空骨架并告警
    sensor = parse_project(DEMO_SENSOR)
    sensor_result = generate_app(sensor, devices)
    assert sensor_result["devices"] == [], sensor_result["devices"]
    assert "bsp_system_init()" in sensor_result["source"]
    assert "while (1)" in sensor_result["source"]
    assert "ap3216c" not in sensor_result["source"], sensor_result["source"]
    assert any("AP3216C" in w for w in sensor_result["warnings"]), \
        sensor_result["warnings"]
    assert any("空应用骨架" in w for w in sensor_result["warnings"]), \
        sensor_result["warnings"]

    # 4. 未知主控：拒绝瞎猜，抛错
    unknown = copy.deepcopy(board)
    unknown["components"][0]["part"] = "NOT_A_REAL_MCU"
    try:
        generate_app(unknown, devices)
    except ValueError:
        pass
    else:
        raise AssertionError("未知主控应抛 ValueError")

    # 5. 落盘：write_app 写出 main.c
    with tempfile.TemporaryDirectory() as tmp:
        paths = write_app(board, tmp, devices)
        assert "main.c" in paths, paths
        assert paths["main.c"].exists()
        assert "bme280_init" in paths["main.c"].read_text(encoding="utf-8")

    print("test_gen_app: ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
