"""把 CI 实际执行的 BIN 与串口回放结果汇入同一份离线验收页。"""
import hashlib
import json
from pathlib import Path
import sys
from html import escape

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.telemetry import assess


def attach(root: Path) -> None:
    target = root / "target"
    build = json.loads((target / "build.json").read_text(encoding="utf-8"))
    info = build["firmware"]
    binary = (target / "firmware/sensor.bin").read_bytes()
    digest = hashlib.sha256(binary).hexdigest()
    if info["status"] != "pass" or info["sha256"] != digest:
        raise ValueError("固件与构建报告不一致")
    raw = (target / "firmware/emulated.jsonl").read_bytes()
    replay = (root / "recovery/frames.jsonl").read_bytes()
    if raw != replay:
        raise ValueError("回放记录和仿真输出不一致")
    lines = raw.decode("utf-8").splitlines()
    result = assess(lines, recovery=True, minimum=5)
    if result["status"] != "pass":
        raise ValueError(result["errors"])
    frames = []
    for line in lines:
        row = json.loads(line)
        ok = row["status"] == 0
        text = (f'{row["temperature_centi_c"]/100:.2f} °C<br>'
                f'{row["humidity_centi_pct"]/100:.2f} %RH' if ok else "总线失联<br>无测量值")
        frames.append(f"""<div class="{'normal' if ok else 'lost'}">
        <small>帧 {row['seq']} · {row['attempts']} 次尝试</small><div>{text}</div></div>""")
    panel = f"""<section id="firmware"><style>
    #firmware{{background:#112c40;color:white;border-radius:16px;padding:24px;margin:22px 0}}
    #firmware small,#firmware a{{color:#bde4ff}}#firmware code{{overflow-wrap:anywhere}}
    .trace{{display:grid;grid-template-columns:repeat(auto-fit,minmax(135px,1fr));gap:8px;margin:18px 0}}
    .trace>div{{padding:10px;border-radius:8px;line-height:1.8;font-variant-numeric:tabular-nums}}
    .normal{{background:#154744;border-top:3px solid #61dbb1}}
    .lost{{background:#5a302b;border-top:3px solid #ff9960}}
    </style><small>ARM THUMB · GPIO 仿真 · 无实板</small>
    <h2>传感器停止应答后，固件能恢复采样吗？</h2>
    <p>STM32F103C8T6 · {len(binary):,} 字节 · Flash 占用 {info['flash_used_pct']}%</p>
    <div class="trace">{''.join(frames)}</div>
    <p>连续恢复 {result['consecutive_final']} 帧。时间轴按采样序号排列，模拟时钟经过加速。</p>
    <small>SHA-256　<code>{escape(digest)}</code></small>
    <nav><a href="target/build.json">构建记录</a>
    <a href="target/firmware/emulated.jsonl">串口原文</a>
    <a href="recovery/result.json">恢复判定</a>
    <a href="target/firmware/sensor.map">内存映射</a></nav></section>"""
    index = root / "index.html"
    page = index.read_text(encoding="utf-8")
    if '<section id="firmware">' in page:
        raise ValueError("本页已经包含固件证据")
    index.write_text(page.replace("<article>", panel + "<article>", 1), encoding="utf-8")


if __name__ == "__main__":
    attach(Path(sys.argv[1]))
