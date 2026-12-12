"""一键运行四组公开样例，按预期行为验收，保留原始构建证据。"""
import argparse
from html import escape
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from drivebridge.pipeline import build

FIXTURES = ROOT / "tests/fixtures"
CASES = [
    ("match", "正常接线", "RealDemo", "expected.net", "4 个端点一致，BME280 宿主链接通过"),
    ("swap", "交换两条信号", "RealDemo", "swapped.net", "定位 U2-5、U2-6，阻止生成"),
    ("unknown", "未知外设", "DemoSensor", None, "跳过 AP3216C，明确提示空应用骨架"),
    ("real", "真实工程", "RA6E2", None, "35 个器件、46 个网络，预检阻止生成"),
]


def evaluate(case, result, out):
    status = result["status"]
    if status == "error":
        return False, result["reason"]
    if case == "match":
        audit = result["netlist"]
        return (status == "pass_with_warnings" and audit["matched"] == 4
                and result["generation"]["devices"] == ["BME280"]
                and result["host_link"]["status"] == "pass",
                f'{audit["matched"]}/{audit["reference_endpoints"]} 端点匹配')
    if case == "swap":
        diff = json.loads((out / "netlist_diff.json").read_text(encoding="utf-8"))
        rows = diff["differences"]
        return (status == "blocked" and not (out / "generated").exists()
                and {r["endpoint"] for r in rows} == {"U2-5", "U2-6"},
                "；".join(f'{r["endpoint"]} 参考 {r["reference"]}，解析 {r["parsed"]}' for r in rows))
    if case == "unknown":
        gen = result.get("generation", {})
        warnings = "；".join(gen.get("warnings", []))
        return (status == "pass_with_warnings" and gen.get("devices") == []
                and "AP3216C" in warnings and "空应用骨架" in warnings, warnings)
    return (status == "blocked" and result["stage"] == "check"
            and result["components"] == 35 and result["nets"] == 46
            and not (out / "generated").exists(),
            f'{result["components"]} 个器件 · {result["nets"]} 个网络 · {result["checks"]["fail"]} 项阻断')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-o", type=Path, required=True, help="新的验收目录")
    parser.add_argument("--arm", action="store_true", help="对正常接线样例追加 ARM 编译")
    args = parser.parse_args()
    try:
        args.o.mkdir(parents=True)
    except OSError as exc:
        parser.error(str(exc))
    rows = []
    cards = []
    for case, title, project, net, expected in CASES:
        out = args.o / case
        result = build(FIXTURES / project, out, netlist=FIXTURES / "netlists" / net if net else None,
                       arm=args.arm and case == "match")
        ok, detail = evaluate(case, result, out)
        rows.append(dict(case=case, accepted=ok, expected=expected, status=result["status"],
                         detail=detail))
        links = "".join(f'<a href="{case}/{path}">{label}</a>' for path, label in [
            ("build.json", "构建"), ("checks.json", "预检"), ("netlist_diff.json", "网表差异"),
            ("board.json", "原理图模型"), ("generated/verification_report.md", "编译报告")]
                        if (out / path).is_file())
        cards.append(f"""<article><small>{project} / {result['status']}</small>
        <h2>{title} <b class="{'ok' if ok else 'fail'}">{'符合预期' if ok else '未达预期'}</b></h2>
        <p>预期 · {expected}</p><p>实测 · {escape(detail)}</p><nav>{links}</nav></article>""")
    count = sum(r["accepted"] for r in rows)
    page = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>驱桥 · 样例验收</title><style>
    body{{max-width:940px;margin:5vh auto;background:#f3f6fa;padding:0 5%;font:16px/1.6 system-ui;color:#13263c}}
    article{{background:white;border:1px solid #d9e2eb;border-radius:14px;padding:22px;margin:16px 0}}
    h2{{margin:6px 0;font-size:21px}}small{{color:#48617c}}b{{float:right;font-size:15px}}
    .ok{{color:#06705a}}.fail{{color:#ac3016}}a{{color:#145aa8;margin-right:18px}}p{{margin:6px 0}}
    nav{{margin-top:16px}}strong{{color:#1462aa}}</style>
    <main><small>DRIVEBRIDGE / 工程验收</small><h1>样例行为符合预期 <strong>{count} / {len(rows)}</strong></h1>
    <p>前两项使用手工构造的 Protel2 对照数据。符合预期包含正确拦截异常，不代表真机通过。</p>
    {''.join(cards)}</main></html>"""
    (args.o / "index.html").write_text(page, encoding="utf-8")
    summary = json.dumps(rows, ensure_ascii=False, indent=2)
    (args.o / "acceptance.json").write_text(summary + "\n", encoding="utf-8")
    print(summary)
    return int(count != len(rows))


if __name__ == "__main__":
    sys.exit(main())
