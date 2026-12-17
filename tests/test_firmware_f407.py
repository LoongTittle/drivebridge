"""F407 霸天虎参考固件骨架验证：时钟树算术、MPU6050 驱动主机模拟、
交叉编译镜像检查（工具链缺失时如实跳过并打印，不假装验证过）。
状态口径：已跑通（主机模拟 + 编译），hardware untested。"""
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FW = ROOT / "firmware" / "f407"

MOCK = r"""
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "imu.h"

static int mode; /* 0 正常，1 ID 错误，2 总线全失败 */
static unsigned recoveries;

static const uint8_t raw[14] = {
    0x20, 0x00, /* ax = 8192 -> 500 mg */
    0xe0, 0x00, /* ay = -8192 -> -500 mg */
    0x40, 0x00, /* az = 16384 -> 1000 mg */
    0x00, 0x00, /* temp raw 0 -> 36.53 C */
    0x00, 0x83, /* gx = 131 -> 1000 mdps */
    0xfe, 0xfa, /* gy = -262 -> -2000 mdps */
    0x00, 0x00, /* gz = 0 */
};

int bus_read(uint8_t addr, uint8_t reg, uint8_t *data, unsigned size)
{
    if (mode == 2 || addr != 0x68) return -1;
    if (reg == 0x75) { data[0] = mode == 1 ? 0x71 : 0x68; return 0; }
    if (reg == 0x3b && size == sizeof raw) { memcpy(data, raw, size); return 0; }
    return -1;
}

int bus_write(uint8_t addr, uint8_t reg, uint8_t value)
{
    (void)reg; (void)value;
    return mode == 2 || addr != 0x68 ? -1 : 0;
}

void bus_recover(void) { ++recoveries; }
void delay_ms(unsigned ms) { (void)ms; }

int main(void)
{
    struct imu_reading r;
    mode = 0;
    assert(imu_sample(&r) == IMU_OK);
    assert(r.address == 0x68 && r.attempts == 1);
    assert(r.accel_mg[0] == 500 && r.accel_mg[1] == -500 && r.accel_mg[2] == 1000);
    assert(r.gyro_mdps[0] == 1000 && r.gyro_mdps[1] == -2000 && r.gyro_mdps[2] == 0);
    assert(r.temperature_centi_c == 3653);
    mode = 1;
    assert(imu_sample(&r) == IMU_BAD_ID);
    mode = 2; recoveries = 0;
    assert(imu_sample(&r) == IMU_BUS_ERROR);
    assert(r.attempts == 3 && recoveries == 2);
    puts("imu host mock: PASS");
    return 0;
}
"""


def defines(path):
    out = {}
    for name, value in re.findall(r"^#define (\w+) (\d+)$", path.read_text(), re.M):
        out[name] = int(value)
    return out


def main():
    d = defines(FW / "board.c")
    sysclk = d["HSE_HZ"] // d["PLL_M"] * d["PLL_N"] // d["PLL_P"]
    assert d["HSE_HZ"] == 25_000_000, "霸天虎 HSE 应为 25 MHz"
    assert 1_000_000 <= d["HSE_HZ"] // d["PLL_M"] <= 2_000_000, "PLL 输入须 1–2 MHz"
    assert sysclk == 168_000_000, sysclk
    assert sysclk // d["APB1_DIV"] <= 42_000_000, "APB1 上限 42 MHz"
    assert sysclk // d["APB2_DIV"] <= 84_000_000, "APB2 上限 84 MHz"
    assert d["HSE_HZ"] // d["PLL_M"] * d["PLL_N"] // d["PLL_Q"] == 48_000_000
    brr = (sysclk // d["APB2_DIV"] + 57600) // 115200
    assert abs(sysclk // d["APB2_DIV"] / brr - 115200) / 115200 < 0.01, "波特率误差 <1%"

    startup = (FW / "startup.c").read_text()
    assert "vectors[16 + 82]" in startup, "F407 向量表应为 16+82"
    linker = (FW / "flash.ld").read_text()
    assert "LENGTH = 1024K" in linker and "LENGTH = 128K" in linker

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "mock.c").write_text(MOCK)
        subprocess.run(
            ["gcc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-I", str(FW),
             str(tmp / "mock.c"), str(FW / "imu.c"), "-o", str(tmp / "mock")],
            check=True)
        subprocess.run([str(tmp / "mock")], check=True)

        if shutil.which("arm-none-eabi-gcc"):
            elf, binary = tmp / "imu.elf", tmp / "imu.bin"
            subprocess.run(
                ["arm-none-eabi-gcc", "-mcpu=cortex-m4", "-mthumb",
                 "-mfloat-abi=soft", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                 "-Os", "-ffreestanding", "-ffunction-sections", "-fdata-sections",
                 "-nostdlib", "-Wl,--gc-sections", "-T", str(FW / "flash.ld"),
                 str(FW / "startup.c"), str(FW / "board.c"), str(FW / "imu.c"),
                 "-lgcc", "-o", str(elf)], check=True)
            subprocess.run(["arm-none-eabi-objcopy", "-O", "binary",
                            str(elf), str(binary)], check=True)
            image = binary.read_bytes()
            sp, reset = struct.unpack_from("<II", image)
            assert sp == 0x20020000, hex(sp)
            assert reset & 1 and 0x08000000 <= reset - 1 < 0x08000000 + len(image)
            assert len(image) <= 1024 * 1024
            print(f"f407 cross-compile: PASS ({len(image)} bytes, hardware untested)")
        else:
            print("f407 cross-compile: SKIPPED（arm-none-eabi-gcc 不在，未验证）")
    print("test_firmware_f407: ALL PASS")


if __name__ == "__main__":
    main()
