"""M7 评测集一条命令出指标：python tools/eval.py [--json] [--strict-coverage]

默认覆盖缺口只报告不判失败（开发期如实看缺口）；--strict-coverage 是收官门：
只要与 E1 分层计划仍有缺口就退出 1，防止样例全过被误读成评测集已齐。
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from drivebridge.evalset import run_eval  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="M7 评测集评分")
    ap.add_argument("--json", action="store_true", help="输出 JSON 报告")
    ap.add_argument("--strict-coverage", action="store_true",
                    help="覆盖缺口非空即退出 1（收官门）")
    args = ap.parse_args()
    report = run_eval(ROOT)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        if report.get("manifest_errors"):
            return 1
        if report["summary"]["passed"] != report["summary"]["total"]:
            return 1
        return 1 if args.strict_coverage and report["coverage"]["gaps"] else 0
    if report.get("manifest_errors"):
        for err in report["manifest_errors"]:
            print(f"[MANIFEST] {err}")
        print("清单校验未通过，未运行样例（不出假指标）")
        return 1
    else:
        for r in report["samples"]:
            mark = "PASS" if r["ok"] else "FAIL"
            detail = (f"器件 {r['components']} / 网络 {r['nets']}"
                      if r["ok"] else "; ".join(r["failures"]))
            if r.get("build"):
                detail += (f" / 构建 {r['build']['status']}"
                           f"（宿主编译 {r['build']['host_compile']}）")
            if r.get("netlist_audit"):
                a = r["netlist_audit"]
                detail += (f" / 网表端点 {a['matched']}/"
                           f"{a['reference_endpoints']} ({a['match_rate']:.0%})")
            print(f"[{mark}] {r['id']} ({r['stratum']}/{r['platform']}, "
                  f"{r['ground_truth']}) {detail}")
        s = report["summary"]
        print(f"汇总: {s['passed']}/{s['total']} 通过 "
              f"(pass_rate={s['pass_rate']:.0%})，宿主编译 "
              f"{s['compile_passed']}/{s['compile_attempted']} "
              f"(compile_pass_rate={s['compile_pass_rate']:.0%}，"
              f"被检查门拦下不计分母)")
        cov = report["coverage"]
        print(f"覆盖: 分层 {cov['by_stratum']} / 平台 {cov['by_platform']} / "
              f"标准答案 {cov['by_ground_truth']}")
        if cov["gaps"]:
            print("与 E1 分层计划的缺口: " + "；".join(cov["gaps"]))
            if args.strict_coverage:
                print("[STRICT] 覆盖缺口未清零，收官门未通过")
    if report["summary"]["passed"] != report["summary"]["total"]:
        return 1
    return 1 if args.strict_coverage and report["coverage"]["gaps"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
