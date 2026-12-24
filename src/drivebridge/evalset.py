"""M7 评测集评分：按 eval/manifest.json 逐样例解析并比对关键断言，出汇总指标。

一条命令出全部指标（开发指导 M7 验收）。外部工程的标准答案须来自
嘉立创EDA本体导出的网表；仓内样例的 hand-checked 断言只验证骨架，
不冒充外部评测结论。解析失败记为失败样例，不中断整轮。
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from .netlist import compare_netlist
from .parser import parse_project
from .pipeline import build


def check_sample(board: dict, expect: dict) -> list[str]:
    """返回未通过的断言说明列表，空列表即通过。"""
    failures = []
    comps = {c["ref"]: c for c in board["components"]}
    nets = {n["name"] for n in board["nets"]}
    if "mcu_part" in expect:
        got = (board.get("mcu") or {}).get("part")
        if got != expect["mcu_part"]:
            failures.append(f"mcu_part 期望 {expect['mcu_part']}，实际 {got}")
    if len(comps) < expect.get("min_components", 0):
        failures.append(f"器件数 {len(comps)} < {expect['min_components']}")
    named = [n for n in nets if not n.startswith("NET-")]
    if len(named) < expect.get("min_named_nets", 0):
        failures.append(f"命名网络数 {len(named)} < {expect['min_named_nets']}")
    for net in expect.get("required_nets", []):
        if net not in nets:
            failures.append(f"缺失网络 {net}")
    for ref, part in expect.get("required_parts", {}).items():
        got = comps.get(ref, {}).get("part")
        if got != part:
            failures.append(f"{ref} 期望 {part}，实际 {got}")
    for ref, prefix in expect.get("required_part_prefix", {}).items():
        got = comps.get(ref, {}).get("part") or ""
        if not got.startswith(prefix):
            failures.append(f"{ref} 期望以 {prefix} 开头，实际 {got}")
    return failures


# E1 分层抽样计划的最低门槛（开发指导 §2 E1）：热榜层 3–5、疑难层 2–3、
# 平台分层随机层 STM32/ESP32/CH32/RP2040 各抽几个（此处只查每平台至少 1 个，
# 是缺口下限不是目标数）。外部样例标准答案须为 EDA 本体导出网表。
STRATA_PLAN = {"hot_min": 3, "hard_min": 2,
               "platform_random_platforms": ["STM32", "ESP32", "CH32", "RP2040"]}


def coverage(entries: list[dict]) -> dict:
    """按分层/平台/标准答案来源计数，并列出与 E1 计划的缺口。

    缺口只报告、不判样例失败：仓内样例全过也不等于评测集已齐，
    防止把骨架跑通写成外部评测结论。
    """
    def count(key: str) -> dict:
        out: dict[str, int] = {}
        for e in entries:
            out[e[key]] = out.get(e[key], 0) + 1
        return dict(sorted(out.items()))

    by_stratum, by_platform = count("stratum"), count("platform")
    by_truth = count("ground_truth")
    gaps = []
    if by_stratum.get("hot", 0) < STRATA_PLAN["hot_min"]:
        gaps.append(f"热榜层 {by_stratum.get('hot', 0)}/{STRATA_PLAN['hot_min']}（下限）")
    if by_stratum.get("hard", 0) < STRATA_PLAN["hard_min"]:
        gaps.append(f"疑难层 {by_stratum.get('hard', 0)}/{STRATA_PLAN['hard_min']}（下限）")
    random_platforms = {e["platform"] for e in entries
                        if e["stratum"] == "platform_random"}
    for plat in STRATA_PLAN["platform_random_platforms"]:
        if plat not in random_platforms:
            gaps.append(f"平台分层随机层缺 {plat} 样例")
    if not by_truth.get("eda-netlist"):
        gaps.append("无 eda-netlist 标准答案样例（外部工程须 EDA 本体导出网表）")
    return {"by_stratum": by_stratum, "by_platform": by_platform,
            "by_ground_truth": by_truth, "gaps": gaps}


def run_eval(root: Path, manifest_path: Path | None = None) -> dict:
    manifest = json.loads(
        (manifest_path or root / "eval" / "manifest.json").read_text(encoding="utf-8"))
    results = []
    for sample in manifest["samples"]:
        entry = {"id": sample["id"], "stratum": sample["stratum"],
                 "platform": sample["platform"],
                 "ground_truth": sample["ground_truth"]}
        try:
            board = parse_project(root / sample["path"])
        except Exception as exc:  # 解析失败是评测结果，不是程序崩溃
            entry.update(ok=False, failures=[f"解析异常: {exc}"])
        else:
            failures = check_sample(board, sample["expect"])
            if sample.get("netlist"):
                # 标准答案网表比对：端点一致率进报告，不一致即样例失败。
                # 外部工程的网表须嘉立创EDA本体导出；仓内夹具网表只验通道。
                audit = compare_netlist(
                    board, (root / sample["netlist"]).read_text(encoding="utf-8"))
                entry["netlist_audit"] = {
                    "status": audit["status"], "matched": audit["matched"],
                    "reference_endpoints": audit["reference_endpoints"],
                    "match_rate": (audit["matched"] / audit["reference_endpoints"]
                                   if audit["reference_endpoints"] else 0.0)}
                if audit["status"] != "match":
                    failures.append(
                        f"网表比对不一致: {audit['matched']}/"
                        f"{audit['reference_endpoints']} 端点一致")
            # 生成+宿主编译维度（E1 编译通过率）：走完整流水线，
            # 被检查门拦下记 blocked 且不计入编译分母，不冒充编译失败；
            # 宿主 gcc 编译只是生成物可编译证据，不是交叉编译/真机验证。
            with tempfile.TemporaryDirectory() as tmp:
                result = build(root / sample["path"], Path(tmp) / "out")
            host = (result.get("host_link") or {}).get("status", "not_reached")
            entry["build"] = {"status": result["status"],
                              "stage": result["stage"],
                              "host_compile": host}
            expect_build = sample.get("expect_build")
            if expect_build and result["status"] != expect_build:
                failures.append(
                    f"构建状态期望 {expect_build}，实际 {result['status']}")
            entry.update(ok=not failures, failures=failures,
                         components=len(board["components"]),
                         nets=len(board["nets"]))
        results.append(entry)
    passed = sum(r["ok"] for r in results)
    attempted = [r for r in results
                 if r.get("build", {}).get("host_compile") in ("pass", "fail")]
    compiled = sum(r["build"]["host_compile"] == "pass" for r in attempted)
    return {"samples": results, "coverage": coverage(results),
            "summary": {"total": len(results), "passed": passed,
                        "pass_rate": passed / len(results) if results else 0.0,
                        "compile_attempted": len(attempted),
                        "compile_passed": compiled,
                        "compile_pass_rate": (compiled / len(attempted)
                                              if attempted else 0.0)}}
