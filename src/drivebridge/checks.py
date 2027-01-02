"""M3 就绪检查：对解析出的 board.json 做生成前自审。

检查项（每项带 severity 与证据，生成器只在无 fail 时才动手）：
- C1 unknown_part：器件型号不在器件知识库里
- C2 unconnected_pin：器件引脚未落到任何网络上
- C3 pin_conflict：同一器件引脚出现在两个网络上（短路/复用冲突）
- C4 i2c_pullup：I2C 网络上没有接上拉电阻器件
- C5 power_rail：缺少电源网络（VCC/3V3/5V/GND 任一）
- C6 single_pin_net：网络只有 1 个引脚（悬空或提取不完整）
- C7 interface_pin_mismatch：网络名指明的总线引脚与知识库固定复用不符
  （C7 仅对 confidence=verified 的固定复用做硬检查；flexible 器件跳过）
- C8 已知外设接口不完整或接反
- C9 已知封装的信号名与物理脚号不符
- C10 interface_role_contention：主控引脚的固定复用总线与同网络上
  其他器件引脚名表明的接口角色不一致（如 I2C1 的 SCL 脚又接 UART 的 TX）
"""
from __future__ import annotations

import json
import re
from pathlib import Path

DEVICES_PATH = Path(__file__).resolve().parents[2] / "data" / "devices.json"

# STM32F103x8 LQFP48 引脚图与 Bosch BST-BME280-DS002 封装图。
PACKAGE_PINS = {
    "STM32F103C8T6": {"PB6": "42", "PB7": "43", "PA9": "30"},
    "BME280": {"SCL": "4", "SCK": "4", "SDA": "3", "SDI": "3"},
}

POWER_NAMES = {"VCC", "3V3", "3.3V", "5V", "GND", "VDD", "VSS"}
I2C_RE = re.compile(r"I2C\d*[_-]?(SCL|SDA)", re.IGNORECASE)
BUS_SIGNAL = {"SCL": "SCL", "SDA": "SDA", "TX": "TX", "RX": "RX",
              "SCK": "SCK", "MISO": "MISO", "MOSI": "MOSI", "NSS": "NSS", "SS": "SS"}
# 引脚名中的角色词 → 总线族；USART/UART 视为同一族，CS/SS 太泛不作角色证据。
ROLE_BUS = {"SCL": "I2C", "SDA": "I2C", "TX": "UART", "RX": "UART",
            "MOSI": "SPI", "MISO": "SPI", "SCK": "SPI", "NSS": "SPI"}


def _bus_family(bus: str) -> str:
    return "UART" if bus.upper() in ("UART", "USART") else bus.upper()


def _role_hints(pin_name: str) -> set:
    tokens = re.split(r"[^A-Za-z]+", (pin_name or "").upper())
    return {ROLE_BUS[t] for t in tokens if t in ROLE_BUS}


def load_devices(path: str | Path = DEVICES_PATH) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return {d["part"]: d for d in data["devices"]}


def _is_i2c_net(name: str) -> bool:
    return bool(I2C_RE.search(name or "")) or "I2C" in (name or "").upper()


def peripheral_connections(comp: dict, kb: dict, nets: list[dict]) -> set:
    """从网表读取外设总线端点，兼容没有 components[].pins 的旧格式。"""
    buses = {i["bus"] for i in kb["interfaces"]}
    if "I2C" in buses:
        buses.add("TWI")
    pattern = re.compile(r"(?:" + "|".join(map(re.escape, sorted(buses))) +
                         r")\d*_(?:SCL|SDA|SCK|MISO|MOSI|NSS|CS|SS|TX|RX)", re.I)
    return {(net["name"], p["pin"]) for net in nets
            if pattern.fullmatch(net["name"])
            for p in net["pins"] if p.get("ref") == comp["ref"]}


def matching_interfaces(kb: dict, connections: set) -> list[tuple[str, str]]:
    """同一实例上所有必需信号均须接到对应外设引脚。"""
    matches = []
    for iface in kb["interfaces"]:
        bus = iface["bus"]
        instances = {name.rsplit("_", 1)[0].upper() for name, _ in connections}
        for instance in sorted(instances):
            if not (instance.startswith(bus) or (instance == "TWI" and bus == "I2C")):
                continue
            expected = {(f"{instance}_{sig}", pin) for sig, pin in iface["signals"].items()}
            actual = {(name.upper(), pin) for name, pin in connections
                      if name.upper().startswith(instance + "_")}
            if actual == expected:
                matches.append((bus, instance))
    return matches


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
                "跳过未知器件的驱动生成，请人工复核")

    if not any(devices.get(c.get("part"), {}).get("core") for c in comps):
        add("C1", "fail", "未识别到知识库支持的主控，无法生成 BSP",
            "核对主控型号和封装，补充器件库后再生成。")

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

    # C4：逐线检查两端电阻，接地、跨线和无关电阻都不能证明有上拉。
    positive = (POWER_NAMES - {"GND", "VSS"}) | {
        rail["net"].upper() for rail in board.get("power_rails", [])
        if rail.get("net") and (rail.get("voltage") or 0) > 0}
    resistors = {c["ref"] for c in comps if
                 re.fullmatch(r"R[0-9]+", c.get("ref") or "", re.I)
                 or (c.get("part") or "").lower() == "resistor"}
    terminals = {}
    for n in nets:
        for pin in n.get("pins", []):
            if pin.get("ref") in resistors:
                terminals.setdefault(pin["ref"], set()).add((pin["pin"], n["name"]))
    pulled = set()
    for ends in terminals.values():
        if len(ends) == 2 and len({pin for pin, _ in ends}) == 2:
            if any(net.upper() in positive for _, net in ends):
                pulled.update(net for _, net in ends)
    for n in nets:
        if _is_i2c_net(n["name"]) and n["name"] not in pulled:
            add("C4", "warn", f"I2C 网络 {n['name']} 未确认上拉",
                "未找到该线经两端电阻接正电源的路径，请核对外部上拉和电源网名")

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
                want = f"{iface['instance']}_{sig}"
                allowed = {pin_name, iface.get("alt_signals", {}).get(sig, "")}
                for n in nets:
                    if n.get("name", "").upper() == want.upper():
                        actual = [p for p in n.get("pins", [])
                                  if p.get("ref") == mcu.get("ref")]
                        if actual and any(p.get("pin") not in allowed for p in actual):
                            add("C7", "fail" if kb.get("confidence") == "verified" else "warn",
                                f"{want} 在 {mcu['ref']} 上接到了 {actual[0]['pin']}，"
                                f"知识库固定复用为 {pin_name}",
                                f"来源：{kb.get('source', '')}")

    for comp in comps:
        kb = devices.get(comp.get("part"))
        if not kb or kb.get("core") or not kb.get("interfaces"):
            continue
        connections = peripheral_connections(comp, kb, nets)
        if connections and len(matching_interfaces(kb, connections)) != 1:
            add("C8", "fail", f"{comp['ref']}（{comp['part']}）总线接线不完整或信号不符",
                "；".join(f"{name} → {pin}" for name, pin in sorted(connections)))

    for comp in comps:
        pinout = PACKAGE_PINS.get(comp.get("part"), {})
        for pin in comp.get("pins", []):
            expected = pinout.get(pin.get("name"))
            if expected and pin.get("number") and str(pin["number"]) != expected:
                add("C9", "fail", f"{comp['ref']}.{pin['name']} 脚号不符",
                    f"{comp['part']} 预期 {expected}，原理图为 {pin['number']}")

    # C10：接口角色争用。主控脚的固定复用只允许一种总线角色；
    # 同网络上其他器件脚名若表明另一种总线（如 SCL 脚上挂 MCU_TX），
    # 说明同一物理脚被两个接口同时占用，生成任何一侧都会踩另一侧。
    # 主控脚本身可复用到多条总线时（如 RP2040 GP0），角色命中任一即放行。
    if mcu is not None:
        pin_roles: dict[str, set] = {}
        for iface in devices[mcu["part"]].get("interfaces", []):
            for sig, pin_name in iface.get("signals", {}).items():
                pin_roles.setdefault(pin_name, set()).add(
                    (_bus_family(iface["bus"]), f"{iface['instance']}_{sig}"))
        for n in nets:
            mcu_pins = [p for p in n.get("pins", [])
                        if p.get("ref") == mcu.get("ref") and p.get("pin") in pin_roles]
            if not mcu_pins:
                continue
            others = [(p.get("ref"), p.get("pin"), _role_hints(p.get("pin")))
                      for p in n.get("pins", [])
                      if p.get("ref") and p.get("ref") != mcu.get("ref")]
            for mp in mcu_pins:
                allowed = {fam for fam, _ in pin_roles[mp["pin"]]}
                for ref, pin_name, hints in others:
                    bad = hints - allowed
                    if bad:
                        roles = "/".join(sorted(r for _, r in pin_roles[mp["pin"]]))
                        add("C10", "fail",
                            f"网络 {n.get('name')} 上 {mcu['ref']}.{mp['pin']}（{roles}）"
                            f"又接 {ref}.{pin_name}（{'/'.join(sorted(bad))} 角色），接口角色争用",
                            "同一主控脚被两个接口占用，先改原理图分开两路信号再生成")

    fails = sum(1 for f in findings if f["severity"] == "fail")
    warns = sum(1 for f in findings if f["severity"] == "warn")
    return {
        "project": board.get("project"),
        "verdict": "BLOCKED" if fails else ("PASS_WITH_WARNINGS" if warns else "PASS"),
        "summary": {"fail": fails, "warn": warns},
        "findings": findings,
    }
