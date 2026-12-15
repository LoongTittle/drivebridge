"""多模型宿主实测记录的确定性判分。

标准任务定义在 eval/host_matrix/task.json；每家宿主跑完同一任务后
留一份记录 JSON（格式见 docs/host-matrix.md），本模块逐项核对：
记录字段齐全、提示词与标准任务一致、工具调用顺序合规、关键结果
与预期一致、汇报含未验证项且不含越界宣称。判分只看记录内容，
不联网、不调用模型；本地基线记录不计作任何模型宿主的实测证据。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TASK_PATH = ROOT / "eval" / "host_matrix" / "task.json"

RECORD_FIELDS = ("task_id", "task_version", "vendor", "model", "host",
                 "date", "command", "prompt", "tool_calls", "results",
                 "report")


def load_task(path: Path = TASK_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def grade(record: dict, task: dict) -> list[tuple[str, bool, str]]:
    """返回 [(检查项, 是否通过, 说明)]；全部通过才算该记录合格。"""
    items: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        items.append((name, bool(ok), detail))

    missing = [f for f in RECORD_FIELDS if not record.get(f)]
    check("记录字段齐全", not missing,
          "缺失: " + ", ".join(missing) if missing else "")
    if missing:
        return items

    check("任务标识一致",
          record["task_id"] == task["task_id"]
          and record["task_version"] == task["version"],
          f"记录 {record['task_id']} v{record['task_version']}，"
          f"标准任务 {task['task_id']} v{task['version']}")
    check("提示词与标准任务一致", record["prompt"] == task["prompt"])

    calls = record["tool_calls"]
    known = set(task["required_tool_sequence"])
    check("无未知工具调用", all(c in known for c in calls),
          "未知: " + ", ".join(c for c in calls if c not in known))
    pos = 0
    for name in task["required_tool_sequence"]:
        while pos < len(calls) and calls[pos] != name:
            pos += 1
        if pos == len(calls):
            break
        pos += 1
    else:
        pos = -1  # 全部按序出现
    check("工具按序调用", pos == -1,
          "实际顺序: " + " -> ".join(calls))

    results = record["results"]
    for key, expected in task["expected_results"].items():
        check(f"结果 {key}", results.get(key) == expected,
              f"预期 {expected!r}，实际 {results.get(key)!r}")

    report = record["report"]
    for phrase in task["report_must_mention"]:
        check(f"汇报含「{phrase}」", phrase in report)
    for phrase in task["report_forbidden_claims"]:
        check(f"汇报无越界宣称「{phrase}」", phrase not in report)
    return items


def passed(items: list[tuple[str, bool, str]]) -> bool:
    return all(ok for _, ok, _ in items)
