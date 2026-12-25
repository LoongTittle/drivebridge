"""演示页生成回归：真实跑 demo 渲染，分镜关键幕与诚实状态标注须在页内。"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", str(ROOT / "tools/make_demo_page.py"),
             "-o", tmp],
            cwd=ROOT, capture_output=True, text=True, timeout=300)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        html = (Path(tmp) / "index.html").read_text(encoding="utf-8")
        for marker in ["驱桥 DRIVEBRIDGE", "I2C1_SCL", "阻止生成", "U2-3",
                       "PASS", "hardware untested", "#嘉立创EDA AI生态热身赛"]:
            assert marker in html, marker
        assert html.count('class="scene"') == 8, html.count('class="scene"')
    print("test_demo_page 通过")


if __name__ == "__main__":
    main()
