"""M5 构建验证 · 验证骨架 + 静态分析（M5 的第二小步）。

对 M4 生成的工程目录做三件事：
1. 静态语法检查：用宿主 gcc 对目录内全部 .c 做
   ``gcc -fsyntax-only -Wall -Wextra``，逐文件记录通过/失败与警告行；
2. 静态分析：用 ``gcc -fanalyzer -c -o /dev/null`` 对每个 .c 再跑一遍，
   逐文件记录分析发现（空指针解引用、未初始化使用等）。注意：
   ``-fanalyzer`` 必须配合真实编译（``-c``）才生效，``-fsyntax-only``
   下分析器不输出任何结果——这一点已实测确认，所以分析 pass 单独跑。
   分析发现只记录、不参与总体结论（避免误报阻塞生成链路；发现是
   M5 回 M4 修正循环的证据，待后续小步再接自动修复）；
3. 结果留痕：把检查结果写成 verification_report.json 与
   verification_report.md，放在被验证的目录里——按指导文档，
   每次生成必有验证报告文件。

状态口径（不要写高）：
- 这两步都只是宿主检查，不是交叉编译：本机没有 arm-none-eabi-gcc，
  生成物也未链接成目标固件；交叉编译与 cppcheck 是 M5 的后续小步。
- 已跑通（自造样例 + 真实格式样例 RealDemo 生成物）；未经过真实工程
  编译验证，不写成已验证。
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

REPORT_JSON = "verification_report.json"
REPORT_MD = "verification_report.md"


def _analyze_file(path: Path, include_dir: Path) -> list[str]:
    """对单个 .c 做 gcc -fanalyzer 静态分析，返回发现摘要行。

    用 ``-c -o /dev/null`` 做真实编译（-fsyntax-only 下分析器不工作，
    已实测）。stderr 里含 "warning:" 的行即一条发现；分析器事件追踪
    的多行细节不收进摘要，只保留首行，便于报告阅读。
    分析失败（如缺头文件导致编译失败）时不伪造空发现：返回带
    "analyzer-error:" 前缀的说明行，由调用方如实记录。
    """
    cmd = ["gcc", "-fanalyzer", "-c", "-Wall", "-Wextra",
           f"-I{include_dir}", str(path), "-o", "/dev/null"]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    findings = [line.strip() for line in proc.stderr.splitlines()
                if "warning:" in line]
    if proc.returncode != 0 and not findings:
        findings = [f"analyzer-error: {path.name} 分析编译失败 "
                    f"(exit {proc.returncode})"]
    return findings


def _check_file(path: Path, include_dir: Path) -> dict:
    """对单个 .c 做 gcc 语法检查，返回逐文件结果。"""
    cmd = ["gcc", "-fsyntax-only", "-Wall", "-Wextra",
           f"-I{include_dir}", str(path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    warnings = [line for line in proc.stderr.splitlines() if line.strip()]
    return {
        "file": path.name,
        "status": "pass" if proc.returncode == 0 else "fail",
        "warnings": warnings,
        "analyzer_findings": _analyze_file(path, include_dir),
    }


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
        }
        _write_reports(out_dir, result)
        return result

    files = [_check_file(p, out_dir) for p in c_files]
    warnings_total = sum(len(f["warnings"]) for f in files)
    analyzer_total = sum(len(f["analyzer_findings"]) for f in files)
    if not files:
        overall, reason = "fail", "目录内未发现可验证的 .c 文件"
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
        "## 说明",
        "",
        "- 本报告只做宿主 gcc 语法检查与 -fanalyzer 静态分析，不代表交叉编译通过、",
        "  更不代表固件可在目标板上运行；交叉编译是 M5 的后续步骤。",
        "",
    ]
    for f in result["files"]:
        for w in f["warnings"]:
            lines.append(f"- `{f['file']}`：{w}")
    md_path = out_dir / REPORT_MD
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return {"json": json_path, "markdown": md_path}
