"""读取串口或回放 JSONL，保存证据并判定稳态采样或掉线恢复。"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.telemetry import assess, capture


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--port", type=Path)
    group.add_argument("--replay", type=Path)
    parser.add_argument("--recovery", action="store_true")
    parser.add_argument("--count", type=int, default=10, help="实时串口帧数")
    parser.add_argument("--timeout", type=int, default=30)
    parser.add_argument("-o", type=Path, required=True)
    args = parser.parse_args()
    if not 3 <= args.count <= 10000 or args.timeout <= 0:
        parser.error("帧数须为 3..10000，超时须为正")
    try:
        args.o.mkdir(parents=True)
    except OSError as exc:
        parser.error(str(exc))
    try:
        lines = (args.replay.read_text(encoding="utf-8").splitlines() if args.replay
                 else capture(args.port, args.count, args.timeout))
        (args.o / "frames.jsonl").write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        result = assess(lines, args.recovery, 3 if args.replay else args.count)
    except (OSError, ValueError, ImportError) as exc:
        result = {"status": "error", "reason": str(exc)}
    result["source"] = "replay" if args.replay else "serial"
    text = json.dumps(result, ensure_ascii=False, indent=2)
    (args.o / "result.json").write_text(text + "\n", encoding="utf-8")
    print(text)
    return {"pass": 0, "fail": 1, "error": 2}[result["status"]]


if __name__ == "__main__":
    sys.exit(main())
