#!/usr/bin/env python3
"""给一份多模型宿主实测记录判分：python3 tools/host_matrix_grade.py <record.json>

逐项打印结果，全部通过退出码 0，否则 1。标准任务见
eval/host_matrix/task.json，记录格式见 docs/host-matrix.md。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.host_matrix import grade, load_task, passed


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    record = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    items = grade(record, load_task())
    for name, ok, detail in items:
        line = f"{'PASS' if ok else 'FAIL'}  {name}"
        if detail and not ok:
            line += f"（{detail}）"
        print(line)
    print("结论:", "合格" if passed(items) else "不合格")
    return 0 if passed(items) else 1


if __name__ == "__main__":
    raise SystemExit(main())
