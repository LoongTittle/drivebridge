"""一键 demo 回归：四组样例须全部符合预期、退出码 0，与 README 口径一致。"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "review"
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", str(ROOT / "tools/demo.py"), "-o", str(out)],
            cwd=ROOT, capture_output=True, text=True, timeout=180)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        rows = json.loads((out / "acceptance.json").read_text(encoding="utf-8"))
        assert [r["case"] for r in rows] == ["match", "swap", "unknown", "real"]
        assert all(r["accepted"] for r in rows), rows
        assert (out / "index.html").is_file()
    print("test_demo 通过")


if __name__ == "__main__":
    main()
