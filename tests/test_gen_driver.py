"""M4 驱动生成器测试：以真实格式样例 RealDemo 为输入，
断言生成的 <器件>.h / .c 与原理图接线及知识库信息一致。
运行：python3 tests/test_gen_driver.py"""
import copy
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.checks import load_devices
from drivebridge.gen_driver import generate_drivers, write_drivers
from drivebridge.parser import parse_project

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "RealDemo"
DEMO_SENSOR = Path(__file__).resolve().parent / "fixtures" / "DemoSensor"


def main() -> int:
    devices = load_devices()
    board = parse_project(FIXTURE)

    # 1. RealDemo：U2 BME280 挂在 I2C1 上，应生成 bme280.h/.c
    result = generate_drivers(board, devices)
    assert len(result["drivers"]) == 1, result["drivers"]
    drv = result["drivers"][0]
    assert drv["part"] == "BME280" and drv["ref"] == "U2", drv
    assert drv["bus"] == "I2C" and drv["instance"] == "I2C1", drv
    assert "#define BME280_BUS_ADDR 0x76" in drv["header"], drv["header"]
    assert "0x77" in drv["header"], drv["header"]  # 可选地址须在注释里列出
    assert "int bme280_init(void);" in drv["header"], drv["header"]
    assert "int bme280_read_reg(uint8_t reg, uint8_t *buf, uint8_t len);" \
        in drv["header"], drv["header"]
    assert "int bme280_write_reg(uint8_t reg, const uint8_t *buf, uint8_t len);" \
        in drv["header"], drv["header"]
    assert "bsp_i2c1_init()" in drv["source"], drv["source"]
    assert "TODO" in drv["source"], drv["source"]
    assert "0xD0" not in drv["source"] and "0xD0" not in drv["header"], \
        "不编造寄存器地址（如 BME280 芯片 ID 寄存器）"
    assert result["warnings"] == [], result["warnings"]

    # 2. 同一总线换 SSD1306：地址取 0x3C，注释列出 0x3D
    oled = copy.deepcopy(board)
    oled["components"][1]["part"] = "SSD1306"
    oled_result = generate_drivers(oled, devices)
    assert len(oled_result["drivers"]) == 1, oled_result["drivers"]
    assert "#define SSD1306_BUS_ADDR 0x3C" in oled_result["drivers"][0]["header"]
    assert "0x3D" in oled_result["drivers"][0]["header"]
    assert "int ssd1306_init(void);" in oled_result["drivers"][0]["header"]

    # 3. 知识库外器件（DemoSensor 的 AP3216C）：跳过并告警，不生成
    sensor = parse_project(DEMO_SENSOR)
    sensor_result = generate_drivers(sensor, devices)
    assert sensor_result["drivers"] == [], sensor_result["drivers"]
    assert any("AP3216C" in w for w in sensor_result["warnings"]), \
        sensor_result["warnings"]

    # 4. 知识库内器件但未接线：跳过并告警
    unconnected = copy.deepcopy(board)
    unconnected["nets"] = []
    for c in unconnected["components"]:
        for p in c.get("pins", []):
            p["net"] = None
    nc_result = generate_drivers(unconnected, devices)
    assert nc_result["drivers"] == [], nc_result["drivers"]
    assert any("BME280" in w for w in nc_result["warnings"]), \
        nc_result["warnings"]

    # 5. 未知主控：拒绝瞎猜，抛错
    unknown = copy.deepcopy(board)
    unknown["components"][0]["part"] = "NOT_A_REAL_MCU"
    try:
        generate_drivers(unknown, devices)
    except ValueError:
        pass
    else:
        raise AssertionError("未知主控应抛 ValueError")

    # 6. 落盘：write_drivers 写出 bme280.h 与 bme280.c
    with tempfile.TemporaryDirectory() as tmp:
        paths = write_drivers(board, tmp, devices)
        assert "bme280.h" in paths and "bme280.c" in paths, paths
        assert paths["bme280.h"].exists() and paths["bme280.c"].exists()
        assert "bme280_init" in paths["bme280.c"].read_text(encoding="utf-8")

    print("test_gen_driver: ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
