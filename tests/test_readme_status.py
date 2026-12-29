"""README 状态防漂移：套数与多模型实测家数必须与仓库实际一致。

README 是评委第一眼，数字过期等于自述不实。本测试从仓库现数：
测试套数 = tests/test_*.py 个数（含本套），实测家数 =
eval/host_matrix/records/*.json 里 vendor 去重数；README 须写同样的数，
且不得残留已知过期口径。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    suites = len(list((ROOT / "tests").glob("test_*.py")))
    vendors = {json.loads(p.read_text(encoding="utf-8"))["vendor"]
               for p in (ROOT / "eval/host_matrix/records").glob("*.json")}
    assert f"{suites} 套自动化测试" in readme, \
        f"README 测试套数与实际 {suites} 不符"
    assert f"已实测 {len(vendors)} 家" in readme, \
        f"README 多模型家数与实际 {len(vendors)}（{sorted(vendors)}）不符"
    for stale in ("仍为 0 家", "| 计划中 |", "部分起步"):
        assert stale not in readme, f"README 残留过期口径：{stale}"
    print(f"README 状态一致：{suites} 套测试、多模型已实测 {len(vendors)} 家")


if __name__ == "__main__":
    main()
