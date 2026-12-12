"""M6 确定性入口：每次运行独占新目录，失败保留现场。"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from drivebridge.checks import check_board, load_devices
from drivebridge.firmware import link_firmware, validate_profile
from drivebridge.gen_pinmux import find_mcu
from drivebridge.netlist import compare_netlist, export_netlist
from drivebridge.parser import parse_project
from drivebridge.repair import generate_all, repair_loop
from drivebridge.verify import run_compiler

ARM_CPUS = {"Cortex-M3": "cortex-m3", "Cortex-M4F": "cortex-m4"}


def _save(path: Path, obj: dict) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")


def compile_sources(directory: Path, cpu: str | None = None) -> dict:
    """宿主链接或 ARM 裸机逐文件编译。临时产物不运行，也不作为固件发布。"""
    sources = sorted(str(p.resolve()) for p in directory.glob("*.c"))
    if not sources:
        raise ValueError("缺少 C 源文件")
    flags = ["-std=c11", "-Wall", "-Wextra", "-Werror"]
    with TemporaryDirectory() as tmp:
        if cpu:
            commands = [["arm-none-eabi-gcc", *flags, "-ffreestanding", "-mthumb",
                         f"-mcpu={cpu}", "-c", source, "-o", str(Path(tmp) / f"{i}.o")]
                        for i, source in enumerate(sources)]
        else:
            commands = [["gcc", *flags, *sources, "-o", str(Path(tmp) / "host.elf")]]
        for cmd in commands:
            proc = run_compiler(cmd)
            if proc.returncode:
                return {"status": "fail", "diagnostic": proc.stderr.strip(),
                        "compiler": cmd[0], "cpu": cpu}
    return {"status": "pass", "compiler": commands[0][0], "cpu": cpu,
            "sources": len(sources)}


def build(project: Path, output: Path, *, arm: bool = False, firmware: bool = False,
          netlist: Path | None = None, session: str | None = None,
          cli: str = "lceda-pro") -> dict:
    """输出目录必须不存在。拒绝混入旧源文件或覆盖手写代码。"""
    output.mkdir(parents=True, exist_ok=False)
    generated = output / "generated"
    report = {"status": "error", "stage": "parse", "output": str(output),
              "arm_requested": arm, "firmware_requested": firmware}
    try:
        board = parse_project(project)
        _save(output / "board.json", board)
        report["project"] = board["project"]
        report["components"] = len(board["components"])
        report["nets"] = len(board["nets"])
        report["stage"] = "check"
        checks = check_board(board)
        _save(output / "checks.json", checks)
        report["checks"] = checks["summary"]
        if netlist is not None or session is not None:
            report["stage"] = "netlist"
            if netlist is not None and session is not None:
                raise ValueError("会话与离线网表只能选择一种")
            if netlist is not None:
                text = netlist.read_bytes().decode("utf-8")
            else:
                text = export_netlist(session, cli)
            audit = compare_netlist(board, text)
            audit["source"] = "file" if netlist is not None else "cli"
            _save(output / "netlist_diff.json", audit)
            report["netlist"] = {k: audit[k] for k in
                                 ("source", "status", "matched", "reference_endpoints")}
            if audit["status"] != "match":
                report.update(status="blocked", reason="网表核对未通过，详见 netlist_diff.json")
                return report

        report["stage"] = "check"
        if checks["verdict"] == "BLOCKED":
            report.update(status="blocked", reason="原理图检查未通过，详见 checks.json")
            return report

        if firmware:
            report["stage"] = "profile"
            try:
                validate_profile(board)
            except ValueError as exc:
                report.update(status="blocked", reason=str(exc))
                return report

        report["stage"] = "generate"
        report["generation"] = generate_all(board, generated)
        report["stage"] = "verify"
        repair = repair_loop(board, generated)
        final = repair["final"]
        report["verification"] = {"overall": final["overall"],
                                  "rounds": len(repair["rounds"]),
                                  "remaining": final["fix_list_total"]}
        if not repair["repaired"]:
            report.update(status="error" if final["overall"] == "error" else "fail",
                          reason=final["reason"] if final["overall"] == "error"
                          else repair["note"])
            return report

        report["stage"] = "host_link"
        report["host_link"] = compile_sources(generated)
        if report["host_link"]["status"] != "pass":
            report.update(status="fail", reason="宿主编译或链接失败")
            return report

        if arm:
            report["stage"] = "arm_compile"
            devices = load_devices()
            mcu = find_mcu(board, devices)
            cpu = ARM_CPUS.get(devices[mcu["part"]]["core"])
            if not cpu:
                raise ValueError(f"不支持该主控的 ARM 编译配置：{mcu['part']}")
            report["arm_compile"] = compile_sources(generated, cpu)
            if report["arm_compile"]["status"] != "pass":
                report.update(status="fail", reason="ARM 目标文件编译失败")
                return report

        if firmware:
            report["stage"] = "firmware"
            report["firmware"] = link_firmware(output / "firmware")
            if report["firmware"]["status"] != "pass":
                report.update(status="fail", reason="参考固件链接或导出失败")
                return report

        warnings = checks["summary"]["warn"] or report["generation"]["warnings"]
        report.update(stage="done", status="pass_with_warnings" if warnings else "pass")
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        report["reason"] = str(exc)
    finally:
        _save(output / "build.json", report)
    return report
