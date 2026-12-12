"""逐个启动仓库中的独立测试脚本，失败时列出全部失败项。"""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    suites = sorted((ROOT / "tests").glob("test_*.py"))
    if not suites:
        raise SystemExit("没有发现测试脚本")
    failures = []
    for suite in suites:
        try:
            subprocess.run([sys.executable, "-X", "utf8", str(suite)], cwd=ROOT,
                           check=True, timeout=180)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            failures.append(suite.name)
    print(f"{len(suites) - len(failures)}/{len(suites)} 套测试通过")
    if failures:
        raise SystemExit("失败：" + ", ".join(failures))


if __name__ == "__main__":
    main()
