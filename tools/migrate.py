"""B4 迁移影响分析 CLI：python3 tools/migrate.py [--format md|json] [-o 文件]"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from drivebridge.migration import analyze_migration, render_markdown  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description="F103→F407 跨架构迁移影响分析")
    ap.add_argument("--format", choices=("md", "json"), default="md")
    ap.add_argument("-o", "--output", help="输出文件，缺省打印到标准输出")
    args = ap.parse_args()
    report = analyze_migration(ROOT)
    text = render_markdown(report) if args.format == "md" else \
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        print(f"已写入 {args.output}")
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
