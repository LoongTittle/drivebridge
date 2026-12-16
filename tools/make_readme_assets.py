#!/usr/bin/env python3
"""生成 README 案例图（docs/assets/*.svg）。

数据全部来自当次真实运行：先跑一键 demo，再读 acceptance.json /
build.json / netlist_diff.json 渲染，不写死结果数字。用 SVG 是因为
GitHub 快照推送只支持 UTF-8 文本文件。
用法：python3 tools/make_readme_assets.py
"""
import json
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "assets"
BG, CARD, BORDER = "#0d1117", "#161b22", "#30363d"
TEXT, MUTED = "#e6edf3", "#8b949e"
GREEN, RED, BLUE = "#3fb950", "#f85149", "#58a6ff"
FONT = "font-family=\"-apple-system,'Segoe UI','Noto Sans CJK SC','Microsoft YaHei',sans-serif\""


def svg(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
            f'viewBox="0 0 {w} {h}" {FONT}>\n'
            f'<rect width="{w}" height="{h}" fill="{BG}"/>\n{body}</svg>\n')


def t(x, y, s, size=15, color=TEXT, anchor="start", weight="normal"):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
            f'text-anchor="{anchor}" font-weight="{weight}">{escape(s)}</text>\n')


def box(x, y, w, h, outline=BORDER):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" '
            f'fill="{CARD}" stroke="{outline}"/>\n')


def save(name, content):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(content, encoding="utf-8")
    print("wrote", OUT / name)


def pipeline():
    b = t(40, 52, "驱桥 DriveBridge · 确定性内核 + AI 在边缘", 26, TEXT, weight="bold")
    b += t(40, 84, "解析、检查、生成、编译全部由确定性工具完成，输入定则输出定；Agent 只做任务编排与证据汇报",
           15, MUTED)
    stages = [
        (".eprj3 工程", ["嘉立创 EDA", "原理图"]),
        ("M1 解析器", ["器件 / 引脚", "网络连接"]),
        ("board.json", ["中间模型", "唯一事实源"]),
        ("M3 就绪检查", ["C1–C9 接错", "直接阻断"]),
        ("M4 生成器", ["引脚复用 / BSP", "驱动 / 业务固件"]),
        ("M5 构建验证", ["编译 + 静态分析", "修正循环留痕"]),
    ]
    x, y, w, h, gap = 40, 120, 178, 110, 22
    for i, (title, subs) in enumerate(stages):
        hi = i in (2, 3)
        b += box(x, y, w, h, BLUE if hi else BORDER)
        b += t(x + w / 2, y + 38, title, 18, BLUE if hi else TEXT, "middle", "bold")
        for j, line in enumerate(subs):
            b += t(x + w / 2, y + 68 + j * 24, line, 14, MUTED, "middle")
        if i < len(stages) - 1:
            ax = x + w + 3
            b += (f'<line x1="{ax}" y1="{y + h / 2}" x2="{ax + gap - 6}" '
                  f'y2="{y + h / 2}" stroke="{MUTED}" stroke-width="2"/>'
                  f'<polygon points="{ax + gap - 3},{y + h / 2} {ax + gap - 11},'
                  f'{y + h / 2 - 5} {ax + gap - 11},{y + h / 2 + 5}" fill="{MUTED}"/>\n')
        x += w + gap
    b += box(40, 268, 1200, 124)
    b += t(64, 306, "Agent 接入（三形态，同一工具核心）", 17, BLUE, weight="bold")
    b += t(64, 340, "Agent Skill 包  ·  MCP stdio 服务（inspect_board / audit_connections / build_project / replay_telemetry）  ·  零依赖 JSON-RPC 通道", 15)
    b += t(64, 370, "验证通道：与嘉立创 EDA 官方 CLI 导出的 Protel2 网表逐项比对，不一致或端点缺失时阻断生成",
           15, MUTED)
    save("pipeline.svg", svg(1280, 430, b))


def demo_acceptance(cases):
    b = t(40, 52, "一键 demo · 四组验收", 26, TEXT, weight="bold")
    b += t(40, 84, "python3 tools/demo.py -o build/review   退出码 0 = 四组行为均符合预期（下表为真实运行输出）",
           15, MUTED)
    names = {"match": "match · 正常工程", "swap": "swap · 信号交换",
              "unknown": "unknown · 未知器件", "real": "real · 真实工程 RA6E2"}
    y = 112
    for c in cases:
        color = GREEN if c["status"] == "pass_with_warnings" else RED
        b += box(40, y, 1200, 96)
        b += t(64, y + 34, names.get(c["case"], c["case"]), 18, TEXT, weight="bold")
        pill = c["status"]
        pw = len(pill) * 8.5 + 28
        b += (f'<rect x="{1216 - pw}" y="{y + 14}" width="{pw}" height="28" rx="14" '
              f'fill="none" stroke="{color}"/>\n')
        b += t(1216 - pw / 2, y + 33, pill, 14, color, "middle")
        b += t(64, y + 60, "预期：" + c["expected"], 14, MUTED)
        detail = "实际：" + c["detail"]
        if len(detail) > 88:
            detail = detail[:88] + "…"
        b += t(64, y + 84, detail, 14, GREEN if c["accepted"] else RED)
        y += 110
    save("demo-acceptance.svg", svg(1280, 560, b))


def blocked(swap_diff, match_build):
    b = t(40, 52, "接错拦在打板之前 · 网表核对阻断示例", 26, TEXT, weight="bold")
    b += t(40, 84, "同一工程、同一条命令，只换参考网表：接对了生成固件，接错了精确指出端点并拒绝生成",
           15, MUTED)
    b += box(40, 112, 580, 318, RED)
    b += t(64, 150, "✕ swapped.net —— BME280 的 SCL/SDA 对调", 17, RED, weight="bold")
    y = 192
    for diff in swap_diff["differences"]:
        b += t(64, y, f"{diff['endpoint']}  参考网表 {diff['reference']}  ≠  解析结果 {diff['parsed']}", 15)
        y += 32
    b += t(64, y + 12, f"端点匹配 {swap_diff['matched']}/{swap_diff['reference_endpoints']}，状态 {swap_diff['status']}",
           15, MUTED)
    b += t(64, y + 52, "→ 阻止生成，不产出任何代码，退出码 1", 16, RED, weight="bold")
    gen = match_build["generation"]
    b += box(660, 112, 580, 318, GREEN)
    b += t(684, 150, "✓ expected.net —— 接线一致", 17, GREEN, weight="bold")
    b += t(684, 192, f"端点匹配 {match_build['netlist']['matched']}/{match_build['netlist']['reference_endpoints']}"
           f"，总线 {'/'.join(gen['buses'])}，驱动 {'、'.join(gen['devices'])}", 15)
    y = 228
    for f in gen["files"]:
        b += t(684, y, "generated/" + f, 15, MUTED)
        y += 28
    b += t(684, y + 16, f"宿主编译链接 {match_build['host_link']['status']} · 验证 {match_build['verification']['overall']}"
           f" · 状态 {match_build['status']}", 15, GREEN)
    save("blocked-swap.svg", svg(1280, 470, b))


def main():
    with tempfile.TemporaryDirectory() as td:
        td = str(Path(td) / "review")  # demo 要求输出目录不存在
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "demo.py"),
                            "-o", td], capture_output=True, text=True)
        if r.returncode != 0:
            print("demo 退出码非 0，中止生成案例图", file=sys.stderr)
            return 1
        cases = json.loads((Path(td) / "acceptance.json").read_text("utf-8"))
        swap_diff = json.loads(
            (Path(td) / "swap" / "netlist_diff.json").read_text("utf-8"))
        match_build = json.loads(
            (Path(td) / "match" / "build.json").read_text("utf-8"))
    pipeline()
    demo_acceptance(cases)
    blocked(swap_diff, match_build)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
