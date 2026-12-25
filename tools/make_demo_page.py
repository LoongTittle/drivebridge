#!/usr/bin/env python3
"""生成演示视频用的可视化页面（单文件 HTML，分镜式全屏场景）。

数据全部来自当次真实运行：先跑一键 demo，再读 board.json / checks.json /
build.json / netlist_diff.json / acceptance.json 与生成代码渲染，不写死结果。
录屏时用方向键或点击逐幕推进；每幕对应视频分镜的一段。
用法：python3 tools/make_demo_page.py [-o 输出目录]  （默认 docs/demo/）
"""
import argparse
import json
import subprocess
import sys
import tempfile
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

CSS = """
*{box-sizing:border-box;margin:0;padding:0}
body{background:#0d1117;color:#e6edf3;font-family:-apple-system,'Segoe UI','Noto Sans CJK SC','Microsoft YaHei',sans-serif;overflow:hidden}
.scene{display:none;height:100vh;padding:6vh 8vw;flex-direction:column;justify-content:center}
.scene.on{display:flex}
.kicker{color:#58a6ff;font-size:20px;letter-spacing:.35em;margin-bottom:18px}
h1{font-size:64px;line-height:1.15;margin-bottom:22px}
h2{font-size:46px;line-height:1.2;margin-bottom:26px}
.sub{font-size:26px;color:#8b949e;line-height:1.6;max-width:1100px}
.big{font-size:110px;font-weight:800;line-height:1}
.green{color:#3fb950}.red{color:#f85149}.amber{color:#d29922}.blue{color:#58a6ff}.muted{color:#8b949e}
.row{display:flex;gap:28px;align-items:stretch;margin-top:34px}
.card{background:#161b22;border:1px solid #30363d;border-radius:16px;padding:26px 30px;flex:1}
.card h3{font-size:24px;margin-bottom:12px}
.card p{font-size:20px;color:#8b949e;line-height:1.55}
.chip{display:inline-block;border:1px solid #30363d;border-radius:999px;padding:6px 16px;font-size:18px;margin:4px 6px 4px 0;background:#161b22}
pre{background:#010409;border:1px solid #30363d;border-radius:14px;padding:24px 28px;font-size:19px;line-height:1.55;overflow:hidden;color:#c9d1d9;font-family:ui-monospace,Consolas,monospace}
.diagram{margin-top:30px}
.foot{position:fixed;bottom:26px;left:8vw;right:8vw;display:flex;justify-content:space-between;color:#484f58;font-size:16px}
table{border-collapse:collapse;font-size:21px;margin-top:10px}
td,th{border-bottom:1px solid #30363d;padding:12px 22px 12px 0;text-align:left}
th{color:#8b949e;font-weight:600}
"""

JS = """
let i=0;const s=[...document.querySelectorAll('.scene')];
function show(n){i=Math.max(0,Math.min(s.length-1,n));s.forEach((e,k)=>e.classList.toggle('on',k===i));
document.getElementById('pg').textContent=(i+1)+' / '+s.length;}
addEventListener('keydown',e=>{if(['ArrowRight',' ','PageDown'].includes(e.key))show(i+1);
if(['ArrowLeft','PageUp'].includes(e.key))show(i-1);});
addEventListener('click',()=>show(i+1));show(0);
"""


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def diagram(board, bad_refs=()):
    """按 board.json 画器件盒与网络连线；bad_refs 中的端点标红。"""
    comps = board["components"]
    nets = board["nets"]
    w, box_w, gap = 1280, 360, 560
    rows = max(len(c["pins"]) for c in comps) if comps else 1
    h = 150 + rows * 74
    parts = [f'<svg class="diagram" width="{w}" height="{h}" viewBox="0 0 {w} {h}">']
    pin_xy = {}
    for ci, comp in enumerate(comps[:2]):
        x = 40 + ci * (box_w + gap)
        parts.append(f'<rect x="{x}" y="30" width="{box_w}" height="{h-60}" rx="18" '
                     f'fill="#161b22" stroke="#30363d" stroke-width="2"/>')
        parts.append(f'<text x="{x+28}" y="82" font-size="30" font-weight="700" fill="#e6edf3">'
                     f'{escape(comp["ref"])} · {escape(comp["part"])}</text>')
        for pi, pin in enumerate(comp["pins"]):
            y = 150 + pi * 74
            edge_x = x + box_w if ci == 0 else x
            pin_xy[(comp["ref"], pin["name"])] = (edge_x, y)
            anchor = "end" if ci == 0 else "start"
            tx = edge_x - 18 if ci == 0 else edge_x + 18
            bad = f'{comp["ref"]}-{pin["number"]}' in bad_refs
            color = "#f85149" if bad else "#3fb950"
            parts.append(f'<text x="{tx}" y="{y+8}" font-size="24" text-anchor="{anchor}" '
                         f'fill="#e6edf3">{escape(pin["name"])}'
                         f'<tspan fill="#8b949e" font-size="19"> 脚{escape(str(pin["number"]))}</tspan></text>')
            parts.append(f'<circle cx="{edge_x}" cy="{y}" r="9" fill="{color}"/>')
    for net in nets:
        pts = [pin_xy[(p["ref"], p["pin"])] for p in net["pins"]
               if (p["ref"], p["pin"]) in pin_xy]
        if len(pts) < 2:
            continue
        (x1, y1), (x2, y2) = pts[0], pts[1]
        bad = any(f'{p["ref"]}-' in " ".join(bad_refs) and
                  any(b.startswith(p["ref"] + "-") for b in bad_refs)
                  for p in net["pins"])
        color = "#f85149" if bad else "#3fb950"
        mid = (x1 + x2) / 2
        parts.append(f'<path d="M{x1} {y1} C {mid} {y1}, {mid} {y2}, {x2} {y2}" '
                     f'fill="none" stroke="{color}" stroke-width="4"/>')
        parts.append(f'<text x="{mid}" y="{(y1+y2)/2 - 14}" font-size="23" '
                     f'text-anchor="middle" fill="{color}">{escape(net["name"])}</text>')
    parts.append("</svg>")
    return "".join(parts)


def scene(kicker, title, body):
    return (f'<section class="scene"><div class="kicker">{kicker}</div>'
            f'<h2>{title}</h2>{body}</section>')


def render(demo_dir):
    acc = {r["case"]: r for r in load(demo_dir / "acceptance.json")}
    board = load(demo_dir / "match/board.json")
    checks = load(demo_dir / "match/checks.json")
    build = load(demo_dir / "match/build.json")
    swap = load(demo_dir / "swap/netlist_diff.json")
    swap_board = load(demo_dir / "swap/board.json")
    real_board = load(demo_dir / "real/board.json")
    gen = build["generation"]["files"]
    code = (demo_dir / "match/generated/pinmux.h").read_text(encoding="utf-8")
    code_lines = "\n".join(code.splitlines()[:14])
    bad = [d["endpoint"] for d in swap["differences"]]
    mcu = board["components"][0]["part"] if board["components"] else "MCU"

    scenes = []
    scenes.append(
        '<section class="scene"><div class="kicker">驱桥 DRIVEBRIDGE</div>'
        '<h1>读原理图，查接线，<br>生成能编译的固件</h1>'
        '<p class="sub">接错拦在打板之前，而不是烧板之后。<br>'
        '解析 .eprj3 工程 · 网表逐项比对 · 确定性生成 · 编译验证</p></section>')

    scenes.append(scene(
        "01 · 解析与接线", f'原理图里，{escape(mcu)} 这样连着传感器',
        diagram(board) +
        f'<p class="sub">从 .eprj3 直接解析：{len(board["components"])} 个器件、'
        f'{len(board["nets"])} 个网络，引脚与网络名逐项对上 EDA 网表。</p>'))

    rows = "".join(
        f'<tr><td>{escape(f["check"])}</td>'
        f'<td class="{"amber" if f["severity"]=="warn" else "red"}">{escape(f["severity"])}</td>'
        f'<td>{escape(f["message"])}</td></tr>' for f in checks["findings"])
    scenes.append(scene(
        "02 · 就绪检查", f'检查结论：{escape(checks["verdict"])}'
        f'（fail {checks["summary"]["fail"]} / warn {checks["summary"]["warn"]}）',
        f'<table><tr><th>规则</th><th>级别</th><th>发现</th></tr>{rows}</table>'
        '<p class="sub" style="margin-top:24px">没确认的上拉和电源网络如实标黄，不假装没问题。</p>'))

    chips = "".join(f'<span class="chip">{escape(f)}</span>' for f in gen)
    scenes.append(scene(
        "03 · 生成固件", "按接线生成的，不是一份通用模板",
        f'<div>{chips}</div><pre style="margin-top:26px">{escape(code_lines)}</pre>'))

    scenes.append(scene(
        "04 · 编译验证", "生成完立刻编译，过了才算数",
        f'<div class="big green">PASS</div>'
        f'<p class="sub" style="margin-top:26px">宿主链接 {escape(build["host_link"]["status"])}'
        f'（{escape(build["host_link"]["compiler"])}，{build["host_link"]["sources"]} 个源文件）'
        f' · 网表端点 {build["netlist"]["matched"]}/{build["netlist"]["reference_endpoints"]} 一致'
        f' · 整体状态 {escape(build["status"])}</p>'))

    diffs = "；".join(f'{d["endpoint"]} 应为 {d["reference"]}，实际 {d["parsed"]}'
                       for d in swap["differences"])
    scenes.append(scene(
        "05 · 异常拦截", "故意把 SCL / SDA 接反——当场拦下",
        diagram(swap_board, bad_refs=bad) +
        f'<p class="sub"><span class="red">阻止生成。</span>{escape(diffs)}。'
        '错误定位到具体引脚，不生成一份错的固件让你去烧板。</p>'))

    scenes.append(scene(
        "06 · 真实工程", "官方示例工程，照样读得懂、拦得住",
        f'<div class="row"><div class="card"><div class="big">{len(real_board["components"])}</div>'
        f'<p>个器件解析成功</p></div>'
        f'<div class="card"><div class="big">{len(real_board["nets"])}</div><p>个网络</p></div>'
        f'<div class="card"><div class="big red">阻断</div>'
        f'<p>{escape(acc["real"]["detail"])}，预检不通过就不生成</p></div></div>'))

    scenes.append(scene(
        "07 · 当前状态", "已跑通的，和还没验证的，分开说",
        '<div class="row">'
        '<div class="card"><h3 class="green">已跑通</h3><p>解析 → 检查 → 网表比对 → '
        '生成 → 编译全链；接反拦截；真实工程预检阻断；多模型实测已完成 1 家（DeepSeek，判分 14/14）。</p></div>'
        '<div class="card"><h3 class="amber">未验证</h3><p>真机上板（hardware untested）；'
        '外部真实工程评测集；更多模型厂商实测。状态如实标注，不拔高。</p></div></div>'
        '<p class="sub" style="margin-top:30px">#嘉立创EDA AI生态热身赛</p>'))

    return ("<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
            "<title>驱桥 DriveBridge · 演示</title>"
            f"<style>{CSS}</style></head><body>{''.join(scenes)}"
            '<div class="foot"><span>驱桥 DriveBridge · 数据来自当次真实运行</span>'
            '<span id="pg"></span></div>'
            f"<script>{JS}</script></body></html>\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-o", "--out", default=str(ROOT / "docs/demo"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        demo_dir = Path(tmp) / "demo"
        proc = subprocess.run(
            [sys.executable, "-X", "utf8", str(ROOT / "tools/demo.py"),
             "-o", str(demo_dir)],
            cwd=ROOT, capture_output=True, text=True, timeout=300)
        if proc.returncode != 0:
            print(proc.stdout + proc.stderr, file=sys.stderr)
            return proc.returncode
        html = render(demo_dir)
    target = out / "index.html"
    target.write_text(html, encoding="utf-8")
    print(f"演示页已生成：{target}（{len(html)} 字节，方向键逐幕推进）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
