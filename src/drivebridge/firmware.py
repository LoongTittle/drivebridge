"""将已核对的 F103 + BME280 连接绑定到固定板级实现。"""
from __future__ import annotations

import hashlib
from pathlib import Path
import shutil
import struct

from drivebridge.checks import PACKAGE_PINS
from drivebridge.verify import run_compiler

TEMPLATE = Path(__file__).resolve().parents[2] / "firmware/f103"


def validate_profile(board: dict) -> None:
    mcu, sensor = "STM32F103C8T6", "BME280"
    for part, pins in [(mcu, ("PB6", "PB7")), (sensor, ("SCL", "SDA"))]:
        matches = [c for c in board["components"] if c["part"] == part]
        if len(matches) != 1:
            raise ValueError(f"参考固件要求恰好一个 {part}")
        comp = matches[0]
        if part == mcu:
            for net in board["nets"]:
                for pin in net["pins"]:
                    if pin["ref"] == comp["ref"] and pin["pin"] in ("PA9", "30"):
                        if net["name"].upper() != "USART1_TX":
                            raise ValueError("PA9 已用于其他网络，无法输出 USART1 日志")
        for pin, net in zip(pins, ("I2C1_SCL", "I2C1_SDA")):
            physical = PACKAGE_PINS[part][pin]
            records = [p for p in comp["pins"] if str(p.get("number")) == physical]
            if (len(records) != 1 or records[0]["name"] != pin or
                    (records[0]["net"] or "").upper() != net):
                raise ValueError(f"参考固件需要 {part} {pin} 第 {physical} 脚连接 {net}")


def inspect_image(image: bytes, elf: bytes) -> dict:
    if len(elf) < 52 or elf[:6] != b"\x7fELF\x01\x01" or struct.unpack_from("<HH", elf, 16) != (2, 40):
        raise ValueError("需要小端 ELF32 ARM 可执行文件")
    if not 59 * 4 < len(image) <= 65536:
        raise ValueError("固件大小超出 F103C8 Flash 布局")
    sp, reset = struct.unpack_from("<II", image)
    entry, = struct.unpack_from("<I", elf, 24)
    if sp != 0x20005000 or reset != entry or not reset & 1:
        raise ValueError("初始栈指针或 Thumb 入口错误")
    if not 0x08000000 + 59 * 4 <= reset - 1 < 0x08000000 + len(image):
        raise ValueError("复位入口超出固件范围")
    return {"bytes": len(image), "sha256": hashlib.sha256(image).hexdigest(),
            "stack": hex(sp), "reset": hex(reset), "flash_used_pct": round(len(image)/655.36, 2)}


def link_firmware(out: Path) -> dict:
    out.mkdir()
    for name in ("sensor.c", "sensor.h", "board.c", "startup.c", "flash.ld"):
        shutil.copyfile(TEMPLATE / name, out / name)
    elf, binary = out / "sensor.elf", out / "sensor.bin"
    commands = [
        ["arm-none-eabi-gcc", "-mcpu=cortex-m3", "-mthumb", "-mfloat-abi=soft",
         "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Os", "-ffreestanding",
         "-ffunction-sections", "-fdata-sections", "-nostdlib", "-Wl,--gc-sections",
         "-Xlinker", "-Map", "-Xlinker", str(out / "sensor.map"), "-T", str(out / "flash.ld"),
         str(out / "startup.c"), str(out / "board.c"), str(out / "sensor.c"), "-lgcc", "-o", str(elf)],
        ["arm-none-eabi-objcopy", "-O", "binary", str(elf), str(binary)],
    ]
    for command in commands:
        proc = run_compiler(command)
        if proc.returncode:
            return {"status": "fail", "diagnostic": proc.stderr, "tool": command[0]}
    return {"status": "pass", "target": "STM32F103C8T6", "hardware": "untested",
            "transport": "GPIO I2C PB6/PB7", "telemetry": "USART1 PA9 9600 8N1",
            **inspect_image(binary.read_bytes(), elf.read_bytes())}
