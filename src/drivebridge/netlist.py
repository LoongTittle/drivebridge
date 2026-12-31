"""用嘉立创 EDA 的 Protel2 网表交叉核对 board.json。"""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import re
import subprocess

# 固定只读脚本。工程内容、路径、会话 ID 均不插入 JavaScript。
EXPORT = """
await eda.sch_Document.waitForAllDocsConsistent({timeoutMs: 60000});
const file = await eda.sch_ManufactureData.getNetlistFile('DriveBridge', 'Protel2');
if (!file) throw new Error('Protel2 export returned no file');
return {netlist: await file.text()};
"""


def export_netlist(session: str, cli: str = "lceda-pro") -> str:
    if not session.strip() or session.startswith("-"):
        raise ValueError("请提供有效的 CLI 会话 ID")
    proc = subprocess.run([cli, "invoke", "--session", session, "--code", EXPORT],
                          capture_output=True, encoding="utf-8", timeout=90)
    if proc.returncode:
        raise ValueError(f"EDA CLI 退出码 {proc.returncode}，请检查会话和原理图")
    reply = json.loads(proc.stdout)
    if not isinstance(reply, dict) or reply.get("ok") is not True:
        raise ValueError("EDA CLI 调用失败，未取得网表")
    value = reply.get("value")
    data = value.get("netlist") if isinstance(value, dict) else None
    if not isinstance(data, str) or not data.strip():
        raise ValueError("EDA CLI 未返回有效的 Protel2 文本")
    return data


def read_protel(text: str) -> dict[str, set[str]]:
    """跳过方括号元件块。圆括号内只取每行首列的位号-脚号。"""
    nets = {}
    state = "outside"
    seen = set()
    for index, line in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        token = line.strip()
        if not token:
            continue
        if index == 1 and token == "PROTEL NETLIST 2.0":
            continue
        if state == "component":
            if token == "]":
                state = "outside"
            continue
        if state == "outside":
            if token == "[":
                state = "component"
            elif token == "(":
                state = "name"
            else:
                raise ValueError(f"Protel2 第 {index} 行出现未知块")
        elif state == "name":
            if token in "()[]" or token in nets:
                raise ValueError(f"第 {index} 行网名缺失或重复")
            name = token
            nets[name] = set()
            state = "pins"
        elif token == ")":
            if not nets[name]:
                raise ValueError(f"空网络：{name}")
            state = "outside"
        else:
            endpoint = token.split()[0]
            if not re.fullmatch(r"[^\s()]+-[^\s()-]+", endpoint) or endpoint in seen:
                raise ValueError(f"第 {index} 行端点无效或重复：{endpoint}")
            seen.add(endpoint)
            nets[name].add(endpoint)
    if state != "outside" or not nets:
        raise ValueError("网表不完整或缺少网络块")
    return nets


def compare_netlist(board: dict, text: str) -> dict:
    reference = read_protel(text)
    numbers = defaultdict(set)
    for comp in board["components"]:
        for pin in comp.get("pins", []):
            if pin.get("number"):
                numbers[comp["ref"], pin.get("name") or pin["number"], pin.get("net")].add(
                    str(pin["number"]))

    actual = defaultdict(set)
    unresolved = []
    for net in board["nets"]:
        for endpoint in net["pins"]:
            ref, label = endpoint.get("ref"), endpoint.get("pin")
            if not ref:  # 无位号的网络标识没有封装焊盘
                continue
            candidates = numbers[ref, label, net["name"]]
            if not candidates and str(label).isdigit():
                candidates = {str(label)}
            # 同名同网的多个焊盘只能按原理图端点携带的脚号区分。
            if len(candidates) > 1 and endpoint.get("number") in candidates:
                candidates = {endpoint["number"]}
            if len(candidates) != 1:
                unresolved.append({"ref": ref, "pin": label, "net": net["name"],
                                   "candidates": sorted(candidates)})
                continue
            actual[net["name"]].add(f"{ref}-{next(iter(candidates))}")

    # 自动网名序号与编辑器无关，只在整个端点集合相等时配对。
    anonymous = {frozenset(pins): name for name, pins in reference.items()
                 if re.fullmatch(r"\$\d+N\d+", name)}
    expected = {pin: name for name, pins in reference.items() for pin in pins}
    found = {}
    for name, pins in actual.items():
        if re.fullmatch(r"NET-\d+", name):
            name = anonymous.get(frozenset(pins), name)
        for pin in pins:
            if pin in found:
                raise ValueError(f"物理端点 {pin} 被分配给多个网络")
            found[pin] = name
    differences = [{"endpoint": pin, "reference": expected.get(pin), "parsed": found.get(pin)}
                   for pin in sorted(expected.keys() | found.keys())
                   if expected.get(pin) != found.get(pin)]
    matched = sum(found.get(pin) == net for pin, net in expected.items())
    return {"status": "mismatch" if differences or unresolved else "match",
            "sha256_utf8": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "reference_endpoints": len(expected), "parsed_endpoints": len(found),
            "matched": matched, "differences": differences, "unresolved": unresolved}
