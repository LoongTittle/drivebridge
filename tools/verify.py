#!/usr/bin/env python3
"""命令行入口：python3 tools/verify.py <生成目录>，
对 M4 生成物做宿主 gcc 语法检查并写 verification_report.json/.md。
退出码 0 = 全部通过，1 = 检查未通过或出错。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.verify import verify_generated

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("用法: python3 tools/verify.py <生成目录>", file=sys.stderr)
        raise SystemExit(2)
    result = verify_generated(sys.argv[1])
    print(json.dumps({k: v for k, v in result.items()
                      if k != "files"},
                     ensure_ascii=False, indent=2))
    for f in result["files"]:
        print(f"{f['status']}: {f['file']}（警告 {len(f['warnings'])} 条，"
              f"静态分析发现 {len(f['analyzer_findings'])} 条）")
    print(f"待修复清单 {result['fix_list_total']} 条")
    raise SystemExit(0 if result["overall"] == "pass" else 1)
