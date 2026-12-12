"""M5 回 M4 修正循环测试：以 RealDemo 生成物为输入，断言语法类与
analyzer 类两类行为：干净生成物无需修复；注入的语法错误 / analyzer
发现（语法通过但空指针解引用）一轮重生成后修好；生成器产不出的
stray 文件修不好时轮数用完如实停下、不伪造通过；修复结果写进报告。
运行：python3 tests/test_repair.py"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.gen_app import write_app
from drivebridge.gen_bsp import write_bsp
from drivebridge.gen_driver import write_drivers
from drivebridge.gen_pinmux import write_pinmux
from drivebridge.parser import parse_project
from drivebridge.repair import repair_loop
from drivebridge.verify import REPORT_JSON, REPORT_MD

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "RealDemo"


def _generate(out_dir: Path) -> None:
    board = parse_project(FIXTURE)
    write_pinmux(board, out_dir)
    write_bsp(board, out_dir)
    write_drivers(board, out_dir)
    write_app(board, out_dir)


def main() -> int:
    board = parse_project(FIXTURE)
    with tempfile.TemporaryDirectory() as tmp:
        # 1. 干净生成物：无需修复，0 轮，最终 pass，报告含 repair 字段
        out = Path(tmp) / "clean"
        _generate(out)
        record = repair_loop(board, out)
        assert record["repaired"] is True, record
        assert record["rounds"] == [], record
        assert record["final"]["overall"] == "pass", record
        assert "无需修复" in record["note"], record
        saved = json.loads((out / REPORT_JSON).read_text(encoding="utf-8"))
        assert saved["repair"]["repaired"] is True, saved
        assert saved["repair"]["rounds"] == [], saved
        md = (out / REPORT_MD).read_text(encoding="utf-8")
        assert "修复循环" in md and "无需修复" in md, md

        # 2. 注入语法错误到已生成文件：1 轮重生成后修好，最终 pass
        broken_dir = Path(tmp) / "broken"
        _generate(broken_dir)
        target = broken_dir / "bme280.c"
        target.write_text(target.read_text(encoding="utf-8") + "\nint broken(\n",
                          encoding="utf-8")
        record2 = repair_loop(board, broken_dir)
        assert record2["repaired"] is True, record2
        assert len(record2["rounds"]) == 1, record2
        r = record2["rounds"][0]
        assert r["action"] == "regenerate", r
        assert r["syntax_items_before"] > 0, r
        assert r["overall_before"] == "fail" and r["overall_after"] == "pass", r
        assert record2["final"]["overall"] == "pass", record2
        assert "1 轮重生成后验证通过" in record2["note"], record2
        saved2 = json.loads((broken_dir / REPORT_JSON).read_text(
            encoding="utf-8"))
        assert saved2["repair"]["repaired"] is True, saved2
        assert len(saved2["repair"]["rounds"]) == 1, saved2
        md2 = (broken_dir / REPORT_MD).read_text(encoding="utf-8")
        assert "第 1 轮" in md2 and "regenerate" in md2, md2
        # 重生成后的文件与干净生成物一致（不是把错留在原地）
        assert "int broken(" not in target.read_text(encoding="utf-8"), target

        # 3. 生成器产不出的 stray 破文件：2 轮用完仍失败，如实停下
        stray_dir = Path(tmp) / "stray"
        _generate(stray_dir)
        (stray_dir / "stray.c").write_text("int stray_broken(\n",
                                           encoding="utf-8")
        record3 = repair_loop(board, stray_dir)
        assert record3["repaired"] is False, record3
        assert len(record3["rounds"]) == 2, record3
        assert all(rr["overall_after"] == "fail" for rr in record3["rounds"]), \
            record3
        assert all(rr["syntax_items_before"] > 0 for rr in record3["rounds"]), \
            record3
        assert record3["final"]["overall"] == "fail", record3
        assert "仍未修复" in record3["note"], record3
        saved3 = json.loads((stray_dir / REPORT_JSON).read_text(
            encoding="utf-8"))
        assert saved3["repair"]["repaired"] is False, saved3
        assert len(saved3["repair"]["rounds"]) == 2, saved3
        md3 = (stray_dir / REPORT_MD).read_text(encoding="utf-8")
        assert "第 2 轮" in md3 and "未修复" in md3, md3

        # 4. 空目录：无 .c、无语法项，不执行修复轮次，不伪造通过
        empty = Path(tmp) / "empty"
        empty.mkdir()
        record4 = repair_loop(board, empty)
        assert record4["repaired"] is False, record4
        assert record4["rounds"] == [], record4
        assert "无语法/analyzer 类修复项" in record4["note"], record4

        # 5. 注入 analyzer 发现（语法通过、空指针解引用）：总体 pass 也要修，
        #    1 轮重生成后 analyzer 项清零
        an_dir = Path(tmp) / "analyzer"
        _generate(an_dir)
        target5 = an_dir / "bme280.c"
        target5.write_text(
            target5.read_text(encoding="utf-8")
            + "\nint drivebridge_injected(void) { int *p = 0; return *p; }\n",
            encoding="utf-8")
        record5 = repair_loop(board, an_dir)
        assert record5["repaired"] is True, record5
        assert len(record5["rounds"]) == 1, record5
        r5 = record5["rounds"][0]
        assert r5["syntax_items_before"] == 0, r5
        assert r5["analyzer_items_before"] > 0, r5
        assert r5["overall_before"] == "pass", r5
        assert record5["final"]["fix_list_total"] == 0, record5
        assert "drivebridge_injected" not in target5.read_text(
            encoding="utf-8"), target5

        # 6. stray 文件只有 analyzer 发现：总体 pass 但修不掉，
        #    2 轮用完如实报未修复，不被 pass 掩盖
        stray_an = Path(tmp) / "stray_analyzer"
        _generate(stray_an)
        (stray_an / "stray_an.c").write_text(
            "int stray_an(void) { int *p = 0; return *p; }\n",
            encoding="utf-8")
        record6 = repair_loop(board, stray_an)
        assert record6["repaired"] is False, record6
        assert len(record6["rounds"]) == 2, record6
        assert record6["final"]["overall"] == "pass", record6
        assert record6["final"]["fix_list_total"] > 0, record6
        assert "仍未修复" in record6["note"], record6

    print("test_repair: all assertions passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
