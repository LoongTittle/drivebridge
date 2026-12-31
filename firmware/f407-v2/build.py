"""Build the standalone F407 V2 image without touching any board."""
import hashlib
from pathlib import Path
import struct
import subprocess
import sys


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    src = Path(__file__).resolve().parent
    elf = out / "live.elf"
    binary = out / "F407-Live.bin"
    subprocess.run([
        "arm-none-eabi-gcc", "-mcpu=cortex-m4", "-mthumb", "-mfloat-abi=soft",
        "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Os", "-ffreestanding",
        "-ffunction-sections", "-fdata-sections", "-nostdlib", "-Wl,--gc-sections",
        "-T", "flash.ld", "startup.c", "board.c", "imu.c", "-lgcc", "-o", str(elf)
    ], cwd=src, check=True)
    subprocess.run(["arm-none-eabi-objcopy", "-O", "binary", str(elf), str(binary)], check=True)
    data = binary.read_bytes()
    sp, reset = struct.unpack_from("<II", data)
    if not (sp == 0x20020000 and reset & 1 and
            0x08000000 <= reset - 1 < 0x08000000 + len(data) <= 0x08100000):
        raise ValueError("Invalid F407 image size or vector table")
    print(binary.name, len(data), "bytes", hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "build/f407-v2").resolve())
