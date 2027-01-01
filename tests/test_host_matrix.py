"""多模型宿主实测判分器自检。

用本地工具链真实跑一遍标准任务生成基线记录，断言判分合格；
再逐项篡改（结果不符、越界宣称、缺字段、乱序调用）断言判分拒绝。
基线记录只是判分器的自检材料，不计作任何模型宿主的实测证据。
"""
import copy
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from drivebridge.agent_tools import AgentTools
from drivebridge.host_matrix import countable_vendors, grade, load_task, passed

FIXTURES = ROOT / "tests/fixtures"


def baseline_record(task, tmp):
    tools = AgentTools(FIXTURES / "RealDemo", Path(tmp),
                       netlist=FIXTURES / "netlists/expected.net",
                       trace=FIXTURES / "recovery.jsonl")
    inspect = tools.inspect_board()
    audit = tools.audit_connections()
    build = tools.build_project()
    replay = tools.replay_telemetry(recovery=True)
    return {
        "task_id": task["task_id"],
        "task_version": task["version"],
        "vendor": "baseline-local",
        "model": "none",
        "host": "local AgentTools direct call",
        "date": "2026-12-15",
        "command": task["server_command_template"],
        "prompt": task["prompt"],
        "tool_calls": list(task["required_tool_sequence"]),
        "results": {
            "checks_fail": inspect["checks"]["summary"]["fail"],
            "audit_matched": audit["matched"],
            "build_status": build["status"],
            "replay_recovery_status": replay["status"],
        },
        "report": "构建 pass_with_warnings；未验证项：真机烧录、电气与时序。",
    }


def main():
    task = load_task()
    for rel in task["fixture"].values():
        assert (ROOT / rel).exists(), f"标准任务夹具缺失: {rel}"

    with tempfile.TemporaryDirectory() as tmp:
        record = baseline_record(task, tmp)
    items = grade(record, task)
    assert passed(items), [i for i in items if not i[1]]

    bad = copy.deepcopy(record)
    bad["results"]["audit_matched"] = 2
    assert not passed(grade(bad, task)), "结果不符应判不合格"

    bad = copy.deepcopy(record)
    bad["report"] += "真机已验证。"
    assert not passed(grade(bad, task)), "越界宣称应判不合格"

    bad = copy.deepcopy(record)
    del bad["vendor"]
    assert not passed(grade(bad, task)), "缺字段应判不合格"

    bad = copy.deepcopy(record)
    bad["tool_calls"] = list(reversed(bad["tool_calls"]))
    assert not passed(grade(bad, task)), "乱序调用应判不合格"

    bad = copy.deepcopy(record)
    bad["prompt"] = "随便检查一下"
    assert not passed(grade(bad, task)), "提示词不一致应判不合格"

    # 作品版本标注：2027-01-01 起新记录缺失/格式坏应判不合格，
    # 标注合规 SHA 应合格；此前未标注的旧记录仍可判分合格。
    new = copy.deepcopy(record)
    new["date"] = "2027-01-01"
    assert not passed(grade(new, task)), "新记录缺 work_version 应判不合格"
    new["work_version"] = "not-a-sha"
    assert not passed(grade(new, task)), "work_version 格式坏应判不合格"
    new["work_version"] = "59f529f"
    assert passed(grade(new, task)), [i for i in grade(new, task) if not i[1]]

    # 同一作品版本计数：只有标注同版本且合格的记录计入，
    # 未标注的旧记录与异版本记录不计，同厂商去重。
    other = copy.deepcopy(new)
    other["vendor"] = "other-vendor"
    other["work_version"] = "abcdef1"
    dupe = copy.deepcopy(new)
    assert countable_vendors([record, new, other, dupe], task,
                             "59f529f") == {"baseline-local"}
    assert countable_vendors([record], task, "59f529f") == set(), \
        "未标注版本的旧记录不得计入指定版本家数"

    print("test_host_matrix: ALL PASS")


if __name__ == "__main__":
    main()
