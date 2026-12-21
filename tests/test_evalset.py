"""M7 评测集骨架测试：清单可读、3 个仓内样例全过、坏断言能被检出。
运行：python tests/test_evalset.py"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from drivebridge.evalset import check_sample, run_eval  # noqa: E402


def main() -> int:
    report = run_eval(ROOT)
    assert report["summary"] == {"total": 3, "passed": 3, "pass_rate": 1.0}, report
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
    print("test_evalset: ALL PASS (3/3 samples, checker rejects bad expects)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
