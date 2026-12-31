"""M7 评测集骨架测试：清单可读、15 个样例全过、坏断言能被检出。
运行：python tests/test_evalset.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from drivebridge.evalset import check_sample, coverage, run_eval, validate_manifest  # noqa: E402


def main() -> int:
    report = run_eval(ROOT)
    assert report["summary"] == {"total": 15, "passed": 15, "pass_rate": 1.0,
                                 "compile_attempted": 9, "compile_passed": 9,
                                 "compile_pass_rate": 1.0}, report
    builds = {r["id"]: r["build"] for r in report["samples"]}
    assert builds["ra6e2-official"]["status"] == "blocked"
    assert builds["ra6e2-official"]["host_compile"] == "not_reached", builds
    strata = {r["stratum"] for r in report["samples"]}
    assert "hard" in strata, strata
    # 评分器必须能检出错误断言，不能无条件放行
    board = {"mcu": {"part": "X"}, "components": [{"ref": "U1", "part": "Y"}],
             "nets": [{"name": "GND"}]}
    failures = check_sample(board, {"mcu_part": "Z", "min_components": 5,
                                    "required_nets": ["3V3"],
                                    "required_parts": {"U1": "W"},
                                    "required_part_prefix": {"U1": "V"}})
    assert len(failures) == 5, failures
    # 网表标准答案通道：real-demo 挂夹具网表，4/4 端点一致
    audit = next(r for r in report["samples"] if r["id"] == "real-demo")["netlist_audit"]
    assert audit == {"status": "match", "matched": 4,
                     "reference_endpoints": 4, "match_rate": 1.0}, audit
    # 同名同网引脚需有独立脚号证据，不能从标准答案反推。
    from drivebridge.netlist import compare_netlist
    from drivebridge.parser import parse_project
    shared = parse_project(ROOT / "eval/native/STM32")
    reference = (ROOT / "eval/native/STM32.net").read_text(encoding="utf-8")
    pads = [p for net in shared["nets"] for p in net["pins"]
            if p["ref"] == "U2" and p["pin"] == "VOUT"]
    assert {p["number"] for p in pads} == {"2", "4"}
    pads[0].pop("number")
    assert compare_netlist(shared, reference)["unresolved"]
    # 接反网表必须被检出为失败样例
    import json, tempfile
    manifest = json.loads((ROOT / "eval" / "manifest.json").read_text(encoding="utf-8"))
    samples = {s["id"]: s for s in manifest["samples"]}
    for smp in manifest["samples"]:
        if smp["id"] == "real-demo":
            smp["netlist"] = "tests/fixtures/netlists/swapped.net"
    with tempfile.TemporaryDirectory() as tmp:
        mp = Path(tmp) / "manifest.json"
        mp.write_text(json.dumps({"samples": [samples["real-demo"]]}), encoding="utf-8")
        bad = run_eval(ROOT, mp)
    entry = next(r for r in bad["samples"] if r["id"] == "real-demo")
    assert not entry["ok"] and entry["netlist_audit"]["match_rate"] < 1.0, entry
    # 篡改标准答案指纹和无效网表只令对应样例失败。
    subset = {"samples": [dict(samples["eda-rev-a"], netlist_sha256="0"*64),
                          dict(samples["eda-rev-b"], netlist="eval/manifest.json"),
                          samples["eda-usart2"]]}
    with tempfile.TemporaryDirectory() as tmp:
        mp = Path(tmp) / "manifest.json"
        mp.write_text(json.dumps(subset), encoding="utf-8")
        rows = run_eval(ROOT, mp)["samples"]
    assert [row["ok"] for row in rows] == [False, False, True]
    assert "SHA-256" in rows[0]["failures"][0]
    assert any("网表读取" in f for f in rows[1]["failures"])
    # expect_build 写错必须被检出，不能无条件放行
    for smp in manifest["samples"]:
        if smp["id"] == "ra6e2-official":
            smp["expect_build"] = "pass"
    with tempfile.TemporaryDirectory() as tmp:
        mp = Path(tmp) / "manifest.json"
        mp.write_text(json.dumps({"samples": [samples["ra6e2-official"]]}), encoding="utf-8")
        bad2 = run_eval(ROOT, mp)
    entry = next(r for r in bad2["samples"] if r["id"] == "ra6e2-official")
    assert not entry["ok"] and any("构建状态" in f for f in entry["failures"]), entry
    # 覆盖度对账：检查当前清单及删除任一热度样例后的缺口
    cov = report["coverage"]
    assert cov["by_stratum"] == {"hard": 2, "hot": 3, "synthetic": 6, "platform_random": 4}, cov
    assert cov["by_ground_truth"] == {"hand-checked": 3, "eda-netlist": 12}, cov
    assert cov["gaps"] == [], cov
    ranks = json.loads((ROOT / "eval/native/github-stars.json").read_bytes())["first_page"]
    hot = [s for s in samples.values() if s["stratum"] == "hot"]
    assert len({s["github_rank"] for s in hot}) == 3
    for item in hot:
        row = ranks[item["github_rank"] - 1]
        assert row["stars"] == item["github_stars"] > 0
        assert item["source"].startswith(f"https://github.com/{row['repo']}/tree/")
        reduced = coverage([s for s in report["samples"] if s["id"] != item["id"]])
        assert reduced["gaps"] == ["热榜层 2/3（下限）"]
    native = [r for r in report["samples"] if r["ground_truth"] == "eda-netlist"]
    assert sum(r["netlist_audit"]["matched"] for r in native) == 528
    assert all(r["netlist_audit"]["status"] == "match" for r in native)
    assert builds["eda-esp32"]["stage"] == "check"
    # 凑齐 E1 下限时缺口为空（纯函数构造，不冒充真实样例）
    full = ([{"stratum": "hot", "platform": "STM32",
              "ground_truth": "eda-netlist"}] * 3
            + [{"stratum": "hard", "platform": "STM32",
                "ground_truth": "eda-netlist"}] * 2
            + [{"stratum": "platform_random", "platform": p,
                "ground_truth": "eda-netlist"}
               for p in ("STM32", "ESP32", "CH32", "RP2040")])
    assert coverage(full)["gaps"] == [], coverage(full)
    # 清单入库校验门：现清单合格；各类违规逐一被拦，不出假指标
    import copy
    base = json.loads((ROOT / "eval" / "manifest.json").read_text(encoding="utf-8"))
    assert validate_manifest(base) == [], validate_manifest(base)
    assert report["manifest_errors"] == []
    def mutated(fn):
        m = copy.deepcopy(base); fn(m); return validate_manifest(m)
    assert any("id 重复" in e for e in mutated(
        lambda m: m["samples"].append(copy.deepcopy(m["samples"][0]))))
    assert any("eda-netlist" in e for e in mutated(
        lambda m: m["samples"][0].update(stratum="hot")))  # 热榜手写断言冒充
    assert any("netlist" in e for e in mutated(
        lambda m: m["samples"][0].update(ground_truth="eda-netlist")))
    assert any("source" in e for e in mutated(
        lambda m: m["samples"][0].update(stratum="hot", ground_truth="eda-netlist",
                                         netlist="x.net")))
    assert any("platform_random 平台" in e for e in mutated(
        lambda m: m["samples"][0].update(stratum="platform_random", platform="Renesas RA",
                                         ground_truth="eda-netlist", netlist="x.net",
                                         source="test")))
    assert any("未知键" in e for e in mutated(
        lambda m: m["samples"][0]["expect"].update(min_component=3)))  # 拼写错静默忽略
    assert any("expect_build" in e for e in mutated(
        lambda m: m["samples"][0].update(expect_build="ok")))
    assert validate_manifest({"samples": []})
    bad_manifest = copy.deepcopy(base)
    bad_manifest["samples"][0]["stratum"] = "hot"
    with tempfile.TemporaryDirectory() as tmp:
        mp = Path(tmp) / "manifest.json"
        mp.write_text(json.dumps(bad_manifest), encoding="utf-8")
        gated = run_eval(ROOT, mp)
    assert gated["manifest_errors"] and gated["summary"]["total"] == 0, gated
    # 路径存在门：path/netlist 写错是清单错误，不混进样例失败率
    def mutated_root(fn):
        m = copy.deepcopy(base); fn(m); return validate_manifest(m, ROOT)
    assert validate_manifest(base, ROOT) == []
    assert any("不存在" in e for e in mutated_root(
        lambda m: m["samples"][0].update(path="tests/fixtures/NoSuch"))), "missing path"
    assert any("不存在" in e for e in mutated_root(
        lambda m: m["samples"][1].update(netlist="tests/fixtures/netlists/nope.net"))), "missing netlist"
    assert any("仓库内相对路径" in e for e in mutated_root(
        lambda m: m["samples"][0].update(path="../outside"))), "escaping path"
    assert any("仓库内相对路径" in e for e in mutated_root(
        lambda m: m["samples"][0].update(path="/etc"))), "absolute path"
    bad_path = copy.deepcopy(base)
    bad_path["samples"][0]["path"] = "tests/fixtures/NoSuch"
    with tempfile.TemporaryDirectory() as tmp:
        mp = Path(tmp) / "manifest.json"
        mp.write_text(json.dumps(bad_path), encoding="utf-8")
        gated2 = run_eval(ROOT, mp)
    assert gated2["manifest_errors"] and gated2["summary"]["total"] == 0, gated2
    # 实际 CLI 必须严格通过；模拟缺一项时，只有严格模式应报错。
    import subprocess
    from unittest.mock import patch
    from contextlib import redirect_stdout
    import io
    cli = [sys.executable, "-X", "utf8", str(ROOT / "tools/eval.py")]
    strict = subprocess.run(cli + ["--strict-coverage"], cwd=ROOT,
                            capture_output=True, encoding="utf-8")
    assert strict.returncode == 0, (strict.stdout, strict.stderr)
    import importlib.util
    spec = importlib.util.spec_from_file_location("drivebridge_cli_eval", ROOT / "tools/eval.py")
    eval_cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(eval_cli)
    for item in hot:
        remaining = [s for s in report["samples"] if s["id"] != item["id"]]
        partial = dict(report, samples=remaining, coverage=coverage(remaining),
                       summary=dict(report["summary"], passed=len(remaining),
                                    total=len(remaining)))
        with patch.object(eval_cli, "run_eval", return_value=partial):
            for args, code in [([], 0), (["--strict-coverage"], 1)]:
                with patch.object(sys, "argv", ["eval.py", *args]), redirect_stdout(io.StringIO()):
                    assert eval_cli.main() == code
    print("test_evalset: ALL PASS (15/15 samples, compile 9/9, native endpoints 528/528)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
