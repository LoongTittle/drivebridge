"""M5 构建验证测试：以 RealDemo 生成物为输入，断言宿主 gcc 语法检查
与验证报告留痕行为正确；并覆盖注入语法错误与空目录两种负向情形。
运行：python3 tests/test_verify.py"""
import json
import sys
import tempfile
import subprocess
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.gen_app import write_app
from drivebridge.gen_bsp import write_bsp
from drivebridge.gen_driver import write_drivers
from drivebridge.gen_pinmux import write_pinmux
from drivebridge.parser import parse_project
from drivebridge.verify import REPORT_JSON, REPORT_MD, verify_generated

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "RealDemo"


def _generate(out_dir: Path) -> None:
    board = parse_project(FIXTURE)
    write_pinmux(board, out_dir)
    write_bsp(board, out_dir)
    write_drivers(board, out_dir)
    write_app(board, out_dir)


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "generated"

        # 1. RealDemo 完整生成物：全部 .c 通过，报告两文件齐全且口径一致
        _generate(out)
        result = verify_generated(out)
        assert result["overall"] == "pass", result
        assert result["mode"] == "host-syntax-only", result
        assert result["warnings_total"] == 0, result
        assert result["analyzer_findings_total"] == 0, result
        assert result["fix_list"] == [] and result["fix_list_total"] == 0, \
            result
        names = {f["file"] for f in result["files"]}
        assert names == {"bsp.c", "bme280.c", "main.c"}, names
        assert all(f["status"] == "pass" for f in result["files"]), result
        assert all(not f["analyzer_findings"] for f in result["files"]), result
        assert (out / REPORT_JSON).is_file(), "缺 verification_report.json"
        assert (out / REPORT_MD).is_file(), "缺 verification_report.md"
        saved = json.loads((out / REPORT_JSON).read_text(encoding="utf-8"))
        assert saved["overall"] == "pass" and saved["files"] == result["files"]
        md = (out / REPORT_MD).read_text(encoding="utf-8")
        assert "总体结论：**pass**" in md and "宿主 gcc 语法检查" in md
        assert "不代表交叉编译通过" in md, "报告须如实说明不是交叉编译"
        assert "待修复清单：0 条" in md and "无待修复项。" in md, md

        # 2. 注入语法错误：应检出 fail，且报告与返回值一致；修复清单
        #    须含该文件的 syntax 条目，总体结论仍由语法检查决定
        broken = out / "bme280.c"
        broken.write_text(broken.read_text(encoding="utf-8") + "\nint broken(\n",
                          encoding="utf-8")
        result2 = verify_generated(out)
        assert result2["overall"] == "fail", result2
        bad = [f for f in result2["files"] if f["file"] == "bme280.c"][0]
        assert bad["status"] == "fail" and bad["warnings"], bad
        assert result2["fix_list_total"] > 0, result2
        assert any(item["file"] == "bme280.c" and item["kind"] == "syntax"
                   for item in result2["fix_list"]), result2
        saved2 = json.loads((out / REPORT_JSON).read_text(encoding="utf-8"))
        assert saved2["overall"] == "fail"
        assert saved2["fix_list"] == result2["fix_list"], saved2
        md2 = (out / REPORT_MD).read_text(encoding="utf-8")
        assert "待修复清单" in md2 and "[syntax]" in md2, md2

        # 3. 空目录：不静默通过，判 fail 且写报告
        empty = Path(tmp) / "empty"
        empty.mkdir()
        result3 = verify_generated(empty)
        assert result3["overall"] == "fail", result3
        assert "未发现可验证的 .c 文件" in result3["reason"], result3
        assert (empty / REPORT_JSON).is_file(), "空目录也须留痕"

        # 4. 注入空指针解引用（语法合法）：分析器须检出发现，但总体结论
        #    仍由语法检查决定（pass），发现只记录在报告里
        probe_dir = Path(tmp) / "probe"
        _generate(probe_dir)
        (probe_dir / "probe_null.c").write_text(
            "int probe_null(int x) {\n"
            "    int *p = 0;\n"
            "    if (x) { return *p; }\n"
            "    return 0;\n"
            "}\n", encoding="utf-8")
        result4 = verify_generated(probe_dir)
        assert result4["overall"] == "pass", result4
        assert result4["analyzer_findings_total"] > 0, result4
        probe = [f for f in result4["files"]
                 if f["file"] == "probe_null.c"][0]
        assert probe["status"] == "pass", probe
        assert any("null-dereference" in fd
                   for fd in probe["analyzer_findings"]), probe
        assert any(item["file"] == "probe_null.c"
                   and item["kind"] == "analyzer"
                   and "null-dereference" in item["detail"]
                   for item in result4["fix_list"]), result4
        assert result4["fix_list_total"] == len(result4["fix_list"]), result4
        md4 = (probe_dir / REPORT_MD).read_text(encoding="utf-8")
        assert "静态分析发现" in md4 and "null-dereference" in md4, md4
        saved4 = json.loads((probe_dir / REPORT_JSON).read_text(
            encoding="utf-8"))
        assert saved4["analyzer_findings_total"] > 0, saved4

        with patch("drivebridge.verify.run_compiler",
                   side_effect=subprocess.TimeoutExpired("gcc", 60)):
            timeout = verify_generated(probe_dir)
            assert timeout["overall"] == "error" and not timeout["fix_list"]
            assert "timed out" in (probe_dir / REPORT_MD).read_text(encoding="utf-8")

    print("test_verify: all assertions passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
