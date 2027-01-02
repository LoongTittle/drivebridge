"""M3 就绪检查测试：真实格式样例应通过关键检查并报出预期警告；
人为接错引脚的板子必须被 C7 拦下。运行：python tests/test_checks.py"""
import copy
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.checks import check_board
from drivebridge.parser import parse_project

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "RealDemo"


def _codes(report):
    return {(f["check"], f["severity"]) for f in report["findings"]}


def main() -> int:
    board = parse_project(FIXTURE)
    report = check_board(board)
    codes = _codes(report)
    # 样例无上拉电阻、无电源网络：应报 C4/C5 警告，但不阻塞
    assert ("C4", "warn") in codes, f"应报 I2C 上拉警告: {codes}"
    assert ("C5", "warn") in codes, f"应报电源网络警告: {codes}"
    # 引脚连接正确：不应出现冲突、单引脚网络、复用不符
    assert not any(c in ("C3", "C6", "C7") for c, _ in codes), f"不应有 fail: {codes}"
    assert report["verdict"] == "PASS_WITH_WARNINGS", report["verdict"]

    # 负例：把 SCL 从 PB6 改接到 PB5，C7 必须 fail
    bad = copy.deepcopy(board)
    for n in bad["nets"]:
        if n["name"] == "I2C1_SCL":
            for p in n["pins"]:
                if p["ref"] == "U1":
                    p["pin"] = "PB5"
    bad_report = check_board(bad)
    assert ("C7", "fail") in _codes(bad_report), f"C7 未能拦下接错引脚: {bad_report}"
    assert bad_report["verdict"] == "BLOCKED"

    # C10 接口角色争用：正常样例不应误报
    assert ("C10", "fail") not in codes, f"C10 误报: {codes}"
    # 负例：在 I2C1_SCL 网络上再挂一个 UART 角色脚，C10 必须 fail
    clash = copy.deepcopy(board)
    for n in clash["nets"]:
        if n["name"] == "I2C1_SCL":
            n["pins"].append({"ref": "J9", "pin": "MCU_TX", "number": "1"})
    clash_report = check_board(clash)
    assert ("C10", "fail") in _codes(clash_report), f"C10 未拦下角色争用: {clash_report}"
    assert clash_report["verdict"] == "BLOCKED"
    # 真实 conflict 样例：PB6/PB7（I2C1）同时接 Debug UART，两路都应报 C10
    conflict = parse_project(Path(__file__).resolve().parents[1]
                             / "eval" / "native" / "conflict")
    conflict_report = check_board(conflict)
    c10 = [f for f in conflict_report["findings"] if f["check"] == "C10"]
    assert len(c10) == 2 and all(f["severity"] == "fail" for f in c10), c10
    assert conflict_report["verdict"] == "BLOCKED"
    print("test_checks: ALL PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
