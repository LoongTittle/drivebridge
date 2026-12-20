"""B5 硬实时：真实 sensor.c + 虚拟时间最坏路径枚举（时间模型，非板级实测）。"""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "firmware/f103"


def main():
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "realtime-test"
        subprocess.run(["gcc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=undefined", "-fno-sanitize-recover=all", "-I", str(SRC),
                        str(SRC / "sensor.c"), str(ROOT / "tests/native/realtime_test.c"),
                        "-o", str(exe)], check=True)
        out = subprocess.run([str(exe)], timeout=10, check=True,
                             capture_output=True, text=True)
        print(out.stdout, end="")


if __name__ == "__main__":
    main()
