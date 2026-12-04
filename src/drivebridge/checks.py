"""M3 就绪检查：对解析出的 board.json 做生成前自审。

检查项（每项带 severity 与证据，生成器只在无 fail 时才动手）：
- C1 unknown_part：器件型号不在器件知识库里
- C2 unconnected_pin：器件引脚未落到任何网络上
- C3 pin_conflict：同一器件引脚出现在两个网络上（短路/复用冲突）
- C4 i2c_pullup：I2C 网络上没有接上拉电阻器件
- C5 power_rail：缺少电源网络（VCC/3V3/5V/GND 任一）
- C6 single_pin_net：网络只有 1 个引脚（悬空或提取不完整）
- C7 interface_pin_mismatch：网络名指明的总线引脚与知识库固定复用不符
  （仅对 confidence=verified 的固定复用做硬检查；flexible 器件跳过）
"""
from __future__ import annotations

import json
import re
from pathlib import Path

DEVICES_PATH = Path(__file__).resolve().parents[2] / "data" / "devices.json"

POWER_NAMES = {"VCC", "3V3", "3.3V", "5V", "GND", "VDD", "VSS"}
I2C_RE = re.compile(r"I2C\d*[_-]?(SCL|SDA)", re.IGNORECASE)
BUS_SIGNAL = {"SCL": "SCL", "SDA": "SDA", "TX": "TX", "RX": "RX",
              "SCK": "SCK", "MISO": "MISO", "MOSI": "MOSI", "NSS": "NSS", "SS": "SS"}


def load_devices(path: str | Path = DEVICES_PATH) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {d["part"]: d for d in data["devices"]}


def _is_i2c_net(name: str) -> bool:
    return bool(I2C_RE.search(name or "")) or "I2C" in (name or "").upper()


def check_board(board: dict, devices: dict | None = None) -> dict:
    devices = devices if devices is not None else load_devices()
    findings = []

    def add(check, severity, message, evidence=""):
        findings.append({"check": check, "severity": severity,
                         "message": message, "evidence": evidence})

    comps = board.get("components", [])
    nets = board.get("nets", [])

    # C1：未知型号
    for c in comps:
        if c.get("part") and c["part"] not in devices:
            add("C1", "warn", f"器件 {c.get('ref')} 型号 {c['part']} 不在知识库中",
                "生成时按通用模板处理，复用引脚需人工复核")

    # C2/C3：未连接与冲突
    pin_net: dict[tuple, str] = {}
    for c in comps:
        for p in c.get("pins", []):
            key = (c.get("ref"), p.get("name") or p.get("number"))
            if p.get("net") is None:
                add("C2", "warn", f"{c.get('ref')}.{p.get('name')} 未连接到任何网络")
            elif key in pin_net and pin_net[key] != p["net"]:
                add("C3", "fail", f"{c.get('ref')}.{p.get('name')} 同时出现在 {pin_net[key]} 与 {p['net']}",
                    "同一引脚复用到两个网络，先修原理图再生成")
            else:
                pin_net[key] = p["net"]

    # C4：I2C 上拉
    has_resistor = any(
        "resistor" in (c.get("part") or "").lower() or (c.get("ref") or "").startswith("R")
        for c in comps
    )
    for n in nets:
        if _is_i2c_net(n.get("name", "")) and not has_resistor:
            add("C4", "warn", f"I2C 网络 {n['name']} 未发现上拉电阻器件",
                "SCL/SDA 需上拉到 VDD，否则总线无法拉高")

    # C5：电源网络
    names = {n.get("name", "").upper() for n in nets}
    if not (names & POWER_NAMES):
        add("C5", "warn", "未发现电源网络（VCC/3V3/5V/GND）",
            "样例可不含电源，真实工程应有电源网络")

    # C6：单引脚网络
    for n in nets:
        if len(n.get("pins", [])) < 2:
            add("C6", "fail", f"网络 {n.get('name')} 只有 {len(n.get('pins', []))} 个引脚",
                "悬空网络或提取不完整")

    # C7：总线引脚与固定复用核对
    mcu = next((c for c in comps if c.get("part") in devices
                and devices[c["part"]].get("core")), None)
    if mcu is not None:
        kb = devices[mcu["part"]]
        for iface in kb.get("interfaces", []):
            if iface.get("flexible"):
                continue
            for sig, pin_name in iface.get("signals", {}).items():
                if sig not in BUS_SIGNAL:
                    continue
                want = f"{iface['bus']}{iface['instance'].replace(iface['bus'], '')}_{sig}"
                for n in nets:
                    if n.get("name", "").upper() == want.upper():
                        actual = [p for p in n.get("pins", [])
                                  if p.get("ref") == mcu.get("ref")]
                        if actual and all(p.get("pin") != pin_name for p in actual):
                            add("C7", "fail",
                                f"{want} 在 {mcu['ref']} 上接到了 {actual[0]['pin']}，"
                                f"知识库固定复用为 {pin_name}",
                                f"来源：{kb.get('source', '')}")

    fails = sum(1 for f in findings if f["severity"] == "fail")
    warns = sum(1 for f in findings if f["severity"] == "warn")
    return {
        "project": board.get("project"),
        "verdict": "BLOCKED" if fails else ("PASS_WITH_WARNINGS" if warns else "PASS"),
        "summary": {"fail": fails, "warn": warns},
        "findings": findings,
    }
