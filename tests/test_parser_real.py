"""M1 解析器真实工程测试：嘉立创官方示例工程 RA6E2（瑞萨 RA6E2 开发板，
来源 easyeda/easyeda-viewer 官方仓库 samples/RA6E2-eprj3，取其主原理图页）。
运行：python tests/test_parser_real.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.parser import parse_project

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "RA6E2"


def main() -> int:
    board = parse_project(FIXTURE)
    comps = {c["ref"]: c for c in board["components"]}
    assert len(comps) >= 30, f"器件数异常: {len(comps)}"
    assert comps["U1"]["part"].startswith("R7FA6E2"), \
        f"主控型号解析不符: {comps['U1']['part']}"
    assert len(comps["U1"]["pins"]) >= 40, "主控多部件合并后引脚数异常"

    nets = {n["name"]: n for n in board["nets"]}
    assert "3V3" in nets and "GND" in nets and "+5V" in nets, "电源网络缺失"
    # 该页四种电源符号重复使用同一 partId。七个 3V3 标识各只能贡献一个端点。
    power = nets["3V3"]["pins"]
    assert sum(not pin["ref"] for pin in power) == 7, power
    physical = [(p["ref"], p["pin"]) for p in power if p["ref"]]
    assert len(physical) == len(set(physical)) == 15, physical
    assert {("LDO1", "VOUT"), ("H2", "3"), ("H2", "20"), ("C14", "1")} <= set(physical)
    named = [n for n in nets if not n.startswith("NET-")]
    assert len(named) >= 35, f"命名网络数异常: {len(named)}"
    assert board["stats"]["unnamed_nets"] <= 10, "未命名网络过多"
    print("test_parser_real: ALL PASS "
          f"(components={len(comps)}, nets={len(nets)}, named={len(named)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
