"""B4 迁移分析验证：时钟树/波特率算术、九个追踪领域、报告口径。
状态：已跑通（源码级追踪），hardware untested。"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from drivebridge.migration import analyze_migration, render_markdown  # noqa: E402

r = analyze_migration(ROOT)
assert r["clock"] == {"f103_sysclk_hz": 8_000_000, "f407_sysclk_hz": 168_000_000,
                      "f407_apb1_hz": 42_000_000, "f407_apb2_hz": 84_000_000}, r["clock"]
assert r["usart"]["f103_brr"] == 833 and abs(r["usart"]["f103_baud"] - 9603.8) < 0.1
assert r["usart"]["f407_brr"] == 729 and abs(r["usart"]["f407_baud"] - 115226.3) < 0.1
areas = [i["area"] for i in r["items"]]
assert areas == ["clock_tree", "flash_wait_states", "gpio_model", "usart_timing",
                 "i2c_timing", "interrupt", "dma", "vector_table", "register_map"], areas
for i in r["items"]:
    assert all(i[k] for k in ("source", "target", "action", "risk")), i
assert "hardware untested" in r["status"]
md = render_markdown(r)
assert "168 MHz" in md and "hardware untested" in md and "不计板级验证" in md
json.dumps(r, ensure_ascii=False)  # 可序列化
out = subprocess.run([sys.executable, "-X", "utf8", "tools/migrate.py", "--format", "json"],
                     cwd=ROOT, capture_output=True, text=True, check=True)
assert json.loads(out.stdout)["clock"]["f407_sysclk_hz"] == 168_000_000
print("test_migration 通过：时钟树/波特率算术与九领域追踪一致（hardware untested）")
