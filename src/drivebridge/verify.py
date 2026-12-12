"""M5 构建验证 · 验证骨架 + 静态分析 + 修复清单（M5 的第三小步）。

对 M4 生成的工程目录做四件事：
1. 静态语法检查：用宿主 gcc 对目录内全部 .c 做
   ``gcc -fsyntax-only -Wall -Wextra``，逐文件记录通过/失败与警告行；
2. 静态分析：用 ``gcc -fanalyzer -c -o /dev/null`` 对每个 .c 再跑一遍，
   逐文件记录分析发现（空指针解引用、未初始化使用等）。注意：
   ``-fanalyzer`` 必须配合真实编译（``-c``）才生效，``-fsyntax-only``
   下分析器不输出任何结果——这一点已实测确认，所以分析 pass 单独跑。
   分析发现只记录、不参与总体结论（避免误报阻塞生成链路；发现是
   M5 回 M4 修正循环的证据，待后续小步再接自动修复）；
3. 修复清单：把语法失败的报错行与静态分析发现汇总成机器可读的
   fix_list（每条含文件、类型、详情），写进 JSON 与 Markdown 报告，
   供后续 M5 回 M4 修正循环消费。清单本身不改变总体结论；
4. 结果留痕：把检查结果写成 verification_report.json 与
   verification_report.md，放在被验证的目录里——按指导文档，
   每次生成必有验证报告文件。

状态口径（不要写高）：
- 这几步都只是宿主检查，不是交叉编译：本机没有 arm-none-eabi-gcc，
  生成物也未链接成目标固件；交叉编译与 cppcheck 是 M5 的后续小步。
  2026-12-10 实测：apt-get update 在本机 6 分钟以上无输出，cppcheck
  安装通道暂不通，已放弃本次安装、未改动系统；cppcheck 仍待后续小步。
- 已跑通（自造样例 + 真实格式样例 RealDemo 生成物）；未经过真实工程
  编译验证，不写成已验证。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

REPORT_JSON = "verification_report.json"
REPORT_MD = "verification_report.md"


def run_compiler(cmd: list[str], timeout: int = 120) -> subprocess.CompletedProcess:
    """统一诊断语言，避免非英文系统漏掉 warning。"""
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                          env={**os.environ, "LC_ALL": "C"}, timeout=timeout)


def _check_file(path: Path, include_dir: Path) -> dict:
    result = {"file": path.name, "status": "error", "warnings": [],
              "analyzer_findings": []}
    args = ["-Wall", "-Wextra", f"-I{include_dir}", str(path.resolve())]
    try:
        proc = run_compiler(["gcc", "-fsyntax-only", *args], timeout=60)
        result["warnings"] = proc.stderr.splitlines()
        if proc.returncode:
            result["status"] = "fail"
            return result
        proc = run_compiler(["gcc", "-fanalyzer", "-c", *args, "-o", os.devnull])
        if proc.returncode:
            result["error"] = proc.stderr.strip() or f"分析失败 (exit {proc.returncode})"
            return result
        result["analyzer_findings"] = [
            line.strip() for line in proc.stderr.splitlines()
            if "warning:" in line and "-Wanalyzer-" in line]
        result["status"] = "pass"
    except (OSError, subprocess.TimeoutExpired) as exc:
        result["error"] = str(exc)
    return result


def _build_fix_list(files: list[dict]) -> list[dict]:
    """汇总修复清单：语法失败的报错行 + 静态分析发现。

    每条含文件、类型（syntax/analyzer）、详情原文。清单只汇总、不改
    总体结论；供后续 M5 回 M4 修正循环按文件与类型消费。
    """
    fix_list: list[dict] = []
    for f in files:
        if f["status"] == "fail":
            for w in f["warnings"]:
                fix_list.append({"file": f["file"], "kind": "syntax",
                                 "detail": w})
        for finding in f["analyzer_findings"]:
            fix_list.append({"file": f["file"], "kind": "analyzer",
                             "detail": finding})
    return fix_list


def verify_generated(out_dir: str | Path) -> dict:
    """验证生成目录。返回结构化结果；同时把报告文件写进该目录。

    无 .c 文件时整体判 fail（不静默通过）；本机无 gcc 时整体判 error，
    如实记录原因，不伪造通过。
    """
    out_dir = Path(out_dir)
    c_files = sorted(p for p in out_dir.glob("*.c") if p.is_file())
    gcc = shutil.which("gcc")
    if gcc is None:
        result = {
            "generated_dir": str(out_dir),
            "compiler": None,
            "mode": "host-syntax-only",
            "overall": "error",
            "reason": "本机未找到 gcc，无法做语法检查",
            "files": [],
            "warnings_total": 0,
            "analyzer_findings_total": 0,
            "fix_list": [],
            "fix_list_total": 0,
        }
        _write_reports(out_dir, result)
        return result

    files = [_check_file(p, out_dir) for p in c_files]
    warnings_total = sum(len(f["warnings"]) for f in files)
    analyzer_total = sum(len(f["analyzer_findings"]) for f in files)
    fix_list = _build_fix_list(files)
    if not files:
        overall, reason = "fail", "目录内未发现可验证的 .c 文件"
    elif any(f["status"] == "error" for f in files):
        overall, reason = "error", "编译器或静态分析未完成，详见逐文件诊断"
    elif any(f["status"] == "fail" for f in files):
        overall, reason = "fail", "存在语法检查未通过的文件"
    else:
        overall, reason = "pass", "全部 .c 文件通过宿主 gcc 语法检查"

    result = {
        "generated_dir": str(out_dir),
        "compiler": f"gcc ({gcc})",
        "mode": "host-syntax-only",
        "overall": overall,
        "reason": reason,
        "files": files,
        "warnings_total": warnings_total,
        "analyzer_findings_total": analyzer_total,
        "fix_list": fix_list,
        "fix_list_total": len(fix_list),
    }
    _write_reports(out_dir, result)
    return result


def _write_reports(out_dir: Path, result: dict) -> dict[str, Path]:
    """把 JSON 与 Markdown 两份报告写进被验证目录，返回路径。"""
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / REPORT_JSON
    json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2)
                         + "\n", encoding="utf-8")

    lines = [
        "# DriveBridge 构建验证报告",
        "",
        f"- 生成目录：`{result['generated_dir']}`",
        f"- 检查方式：{result['mode']}（{result['compiler'] or '无编译器'}）",
        f"- 总体结论：**{result['overall']}**——{result['reason']}",
        f"- 警告总数：{result['warnings_total']}",
        f"- 静态分析发现：{result['analyzer_findings_total']} 条"
        "（只记录、不参与总体结论）",
        f"- 待修复清单：{result['fix_list_total']} 条"
        "（供 M5 回 M4 修正循环消费，不改变总体结论）",
        "",
        "## 逐文件结果",
        "",
        "| 文件 | 状态 | 警告 | 静态分析发现 |",
        "|---|---|---|---|",
    ]
    for f in result["files"]:
        lines.append(f"| {f['file']} | {f['status']} | {len(f['warnings'])} | "
                     f"{len(f['analyzer_findings'])} |")
    if not result["files"]:
        lines.append("| （无） | — | — | — |")
    lines += [
        "",
        "## 静态分析发现",
        "",
    ]
    any_findings = any(f["analyzer_findings"] for f in result["files"])
    if not any_findings:
        lines.append("无发现。")
    for f in result["files"]:
        for finding in f["analyzer_findings"]:
            lines.append(f"- `{f['file']}`：{finding}")
    lines += [
        "",
        "## 待修复清单",
        "",
        "机器可读的 fix_list（见 verification_report.json 同名字段），"
        "供后续 M5 回 M4 修正循环消费；清单本身不改变总体结论。",
        "",
    ]
    if not result["fix_list"]:
        lines.append("无待修复项。")
    for item in result["fix_list"]:
        lines.append(f"- `{item['file']}` [{item['kind']}]：{item['detail']}")
    lines += [
        "",
        "## 说明",
        "",
        "- 本报告只做宿主 gcc 语法检查与 -fanalyzer 静态分析，不代表交叉编译通过、",
        "  更不代表固件可在目标板上运行；交叉编译是 M5 的后续步骤。",
        "",
    ]
    for f in result["files"]:
        if "error" in f:
            lines.append(f"- `{f['file']}`：{f['error']}")
        for w in f["warnings"]:
            lines.append(f"- `{f['file']}`：{w}")
    md_path = out_dir / REPORT_MD
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return {"json": json_path, "markdown": md_path}
