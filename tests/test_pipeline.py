"""真实子进程执行 CLI，核对退出码和落盘证据。"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from drivebridge.pipeline import build, compile_sources
from drivebridge.verify import verify_generated

FIXTURES = ROOT / "tests" / "fixtures"


def invoke(project, out, code):
    proc = subprocess.run([sys.executable, str(ROOT / "tools/build.py"),
                           str(FIXTURES / project), "-o", str(out)],
                          text=True, capture_output=True)
    assert proc.returncode == code, (proc.stdout, proc.stderr)
    result = json.loads(proc.stdout)
    if result["stage"] != "output":
        assert result == json.loads((out / "build.json").read_text(encoding="utf-8"))
    return result


def main():
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        out = base / "带 空格"
        result = invoke("RealDemo", out, 0)
        assert result["status"] == "pass_with_warnings"
        assert result["generation"]["devices"] == ["BME280"]
        assert result["host_link"]["sources"] == 3
        assert result["verification"]["remaining"] == 0
        generated = out / "generated"
        assert (generated / "verification_report.md").is_file()
        # 删除实现，保留声明，单文件语法合法但链接必定失败。
        (generated / "bme280.c").unlink()
        assert verify_generated(generated)["overall"] == "pass"
        assert compile_sources(generated)["status"] == "fail"
        assert invoke("RealDemo", out, 2)["stage"] == "output"
        assert not (generated / "bme280.c").exists()

        blocked = base / "blocked"
        assert invoke("RA6E2", blocked, 1)["status"] == "blocked"
        assert (blocked / "checks.json").is_file()
        assert not (blocked / "generated").exists()
        assert invoke("missing", base / "missing", 2)["stage"] == "parse"
        with patch("drivebridge.verify.shutil.which", return_value=None):
            missing = build(FIXTURES / "RealDemo", base / "nogcc")
            assert missing["status"] == "error" and missing["stage"] == "verify"
        with patch("drivebridge.pipeline.run_compiler",
                   side_effect=[subprocess.CompletedProcess([], 0), FileNotFoundError("arm")]):
            arm = build(FIXTURES / "RealDemo", base / "noarm", arm=True)
            assert arm["status"] == "error" and arm["stage"] == "arm_compile"
    print("test_pipeline: ALL PASS")


if __name__ == "__main__":
    main()
