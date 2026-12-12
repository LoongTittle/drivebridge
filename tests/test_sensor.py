"""运行与目标固件相同的 C 采样代码，外设换成受控寄存器模型。"""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "firmware/f103"


def main():
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "sensor-test"
        subprocess.run(["gcc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=undefined", "-fno-sanitize-recover=all", "-I", str(SRC),
                        str(SRC / "sensor.c"), str(ROOT / "tests/native/sensor_test.c"),
                        "-o", str(exe)], check=True)
        subprocess.run([str(exe)], timeout=5, check=True)


if __name__ == "__main__":
    main()
