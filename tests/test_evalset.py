"""M7 评测集骨架测试：清单可读、3 个仓内样例全过、坏断言能被检出。
运行：python tests/test_evalset.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from drivebridge.evalset import check_sample, run_eval  # noqa: E402


def main() -> int:
    report = run_eval(ROOT)
    assert report["summary"] == {"total": 3, "passed": 3, "pass_rate": 1.0,
                                 "compile_attempted": 2, "compile_passed": 2,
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
    # 接反网表必须被检出为失败样例
    import json, tempfile
    manifest = json.loads((ROOT / "eval" / "manifest.json").read_text(encoding="utf-8"))
    for smp in manifest["samples"]:
        if smp["id"] == "real-demo":
            smp["netlist"] = "tests/fixtures/netlists/swapped.net"
    with tempfile.TemporaryDirectory() as tmp:
        mp = Path(tmp) / "manifest.json"
        mp.write_text(json.dumps(manifest), encoding="utf-8")
        bad = run_eval(ROOT, mp)
    entry = next(r for r in bad["samples"] if r["id"] == "real-demo")
    assert not entry["ok"] and entry["netlist_audit"]["match_rate"] < 1.0, entry
    # expect_build 写错必须被检出，不能无条件放行
    for smp in manifest["samples"]:
        if smp["id"] == "ra6e2-official":
            smp["expect_build"] = "pass"
    with tempfile.TemporaryDirectory() as tmp:
        mp = Path(tmp) / "manifest.json"
        mp.write_text(json.dumps(manifest), encoding="utf-8")
        bad2 = run_eval(ROOT, mp)
    entry = next(r for r in bad2["samples"] if r["id"] == "ra6e2-official")
    assert not entry["ok"] and any("构建状态" in f for f in entry["failures"]), entry
    print("test_evalset: ALL PASS (3/3 samples, compile 2/2, RA6E2 blocked, netlist 4/4)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
