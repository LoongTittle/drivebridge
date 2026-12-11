"""M5 回 M4 自动修正循环 · 第一轮：语法类错误回填生成器。

接 2026-12-10 遗留：把 verify.py 产出的机器可读 fix_list 接成修正循环，
先做一轮——只处理 kind == "syntax" 的修复项：

1. verify 生成目录；总体通过则无需修复，直接返回；
2. 总体失败且 fix_list 含 syntax 项时，从 board.json 重新生成全部
   M4 输出（pinmux / BSP / 驱动 / 业务固件），覆盖失败文件，再 verify；
3. 最多 max_rounds（默认 2）轮；轮数用完仍失败就如实停下，不伪造通过。

口径与边界（不要写高）：
- 重生成是确定性模板输出：同一 board.json 重新生成的结果与上次相同。
  所以本轮能修好的只是「生成物被外部改坏/写坏」这类情形；模板本身
  的 bug 导致语法错误时，重生成会原样复现错误，循环会如实报告修不好
  （靠 rounds 里的 syntax_items_before 不变看出来），那时要修模板，
  不是多跑几轮。analyzer 类修复项本轮只记录、不触发重生成，后续小步再接。
- 仍只是宿主 gcc 语法检查层面的循环，不代表交叉编译通过、更不代表
  固件可上板，不写成已验证。
- 修复过程留痕：每轮的动作、修复前 syntax 条数、修复后总体结论写进
  verification_report.json 的 "repair" 字段与 .md 的「修复循环」小节，
  与验证报告放在同一目录。
"""
from __future__ import annotations

import json
from pathlib import Path

from drivebridge.gen_app import write_app
from drivebridge.gen_bsp import write_bsp
from drivebridge.gen_driver import write_drivers
from drivebridge.gen_pinmux import write_pinmux
from drivebridge.verify import REPORT_JSON, REPORT_MD, verify_generated

DEFAULT_MAX_ROUNDS = 2


def _regenerate(board: dict, out_dir: str | Path) -> list[str]:
    """从 board.json 重新生成全部四类 M4 输出，返回写出的文件名。"""
    out_dir = Path(out_dir)
    written: list[str] = []
    write_pinmux(board, out_dir)
    written.append("pinmux.h")
    paths = write_bsp(board, out_dir)
    written += [p.name for p in paths.values()]
    paths = write_drivers(board, out_dir)
    written += [p.name for p in paths.values()]
    paths = write_app(board, out_dir)
    written += [p.name for p in paths.values()]
    return sorted(set(written))


def _syntax_count(result: dict) -> int:
    return sum(1 for item in result.get("fix_list", [])
               if item.get("kind") == "syntax")


def repair_loop(board: dict, out_dir: str | Path,
                max_rounds: int = DEFAULT_MAX_ROUNDS) -> dict:
    """跑 M5 回 M4 修正循环。返回 {"repaired", "rounds", "final", "note"}。

    rounds 每轮：{"round", "action", "syntax_items_before",
    "overall_before", "overall_after", "fix_list_total_after"}；
    重生成抛错时该轮记 "error" 并停止，不伪造通过。
    修复结果追加进验证报告（JSON 的 "repair" 字段与 MD 的修复循环小节）。
    """
    out_dir = Path(out_dir)
    result = verify_generated(out_dir)
    rounds: list[dict] = []

    while (result["overall"] == "fail"
           and len(rounds) < max_rounds
           and _syntax_count(result) > 0):
        round_no = len(rounds) + 1
        syntax_before = _syntax_count(result)
        overall_before = result["overall"]
        try:
            _regenerate(board, out_dir)
            action = "regenerate"
            error = None
        except Exception as exc:  # 生成器拒绝瞎猜时会抛错，如实记录并停下
            action = "regenerate-failed"
            error = str(exc)
        result = verify_generated(out_dir)
        round_rec: dict = {
            "round": round_no,
            "action": action,
            "syntax_items_before": syntax_before,
            "overall_before": overall_before,
            "overall_after": result["overall"],
            "fix_list_total_after": result["fix_list_total"],
        }
        if error is not None:
            round_rec["error"] = error
        rounds.append(round_rec)
        if error is not None:
            break

    repaired = result["overall"] == "pass"
    if not rounds:
        if repaired:
            note = "初始验证已通过，无需修复"
        elif _syntax_count(result) == 0:
            note = "验证未通过但无语法类修复项，未尝试重生成"
        else:
            note = "验证未通过，未执行修复轮次"
    elif repaired:
        note = f"{len(rounds)} 轮重生成后验证通过"
    else:
        note = (f"{len(rounds)} 轮重生成后仍未通过（可能为模板本身的 bug，"
                "需修模板而非多跑轮次）")

    record = {
        "repaired": repaired,
        "rounds": rounds,
        "max_rounds": max_rounds,
        "final": result,
        "note": note,
    }
    _write_repair_report(out_dir, record)
    return record


def _write_repair_report(out_dir: Path, record: dict) -> None:
    """把修复循环结果追加进验证报告：JSON 加 "repair" 字段，MD 加小节。"""
    json_path = out_dir / REPORT_JSON
    if json_path.is_file():
        saved = json.loads(json_path.read_text(encoding="utf-8"))
        saved["repair"] = {
            "repaired": record["repaired"],
            "rounds": record["rounds"],
            "max_rounds": record["max_rounds"],
            "note": record["note"],
        }
        json_path.write_text(json.dumps(saved, ensure_ascii=False, indent=2)
                             + "\n", encoding="utf-8")

    md_path = out_dir / REPORT_MD
    if md_path.is_file():
        lines = ["", "## 修复循环（M5 回 M4，第一轮：语法类）", ""]
        lines.append(f"- 修复结果：**{'已修复' if record['repaired'] else '未修复'}**"
                     f"——{record['note']}")
        lines.append(f"- 轮次上限：{record['max_rounds']} 轮，实际执行："
                     f"{len(record['rounds'])} 轮")
        if not record["rounds"]:
            lines.append("- 未执行修复轮次。")
        for r in record["rounds"]:
            lines.append(
                f"- 第 {r['round']} 轮：{r['action']}，修复前 syntax "
                f"{r['syntax_items_before']} 条，总体 "
                f"{r['overall_before']} → {r['overall_after']}，"
                f"修复后待修复清单 {r['fix_list_total_after']} 条"
                + (f"，错误：{r['error']}" if r.get("error") else ""))
        lines.append("")
        lines.append("说明：本轮只处理语法类修复项；analyzer 类只记录、不触发"
                     "重生成。重生成是确定性模板输出，模板本身的 bug 需修模板。")
        with md_path.open("a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
