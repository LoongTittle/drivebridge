"""E5 器件适配模板校验门：社区贡献的新器件条目进 data/devices.json 前先过这一关。

确定性校验，只查结构与自洽，不替数据手册背书：引脚映射是否属实仍靠
source 字段标注出处、confidence 区分 verified/standard（见 devices.json note）。
状态：已跑通（现有 8 条 + 注入坏条目），非板级验证。
"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEVICES_PATH = ROOT / "data" / "devices.json"
TEMPLATE_PATH = ROOT / "data" / "device_template.json"

REQUIRED_FIELDS = ("part", "vendor", "package", "core", "clock_mhz", "flash_kb",
                   "ram_kb", "io_voltage_v", "interfaces", "confidence", "source")
CONFIDENCE_VALUES = ("verified", "standard")
KNOWN_BUSES = ("I2C", "SPI", "USART", "UART", "GPIO", "CAN", "USB", "ADC", "PWM")
_SIGNAL_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")


def validate_device(entry: dict) -> list[str]:
    """校验单条器件条目，返回问题清单（空 = 通过）。"""
    problems: list[str] = []
    if not isinstance(entry, dict):
        return ["条目不是对象"]
    part = entry.get("part") or "<无 part>"
    for field in REQUIRED_FIELDS:
        if field not in entry:
            problems.append(f"{part}: 缺字段 {field}")
    for field in ("part", "vendor", "package", "source"):
        if field in entry and not (isinstance(entry[field], str) and entry[field].strip()):
            problems.append(f"{part}: {field} 必须是非空字符串")
    if entry.get("confidence") not in CONFIDENCE_VALUES:
        problems.append(f"{part}: confidence 必须是 {'/'.join(CONFIDENCE_VALUES)}")
    voltage = entry.get("io_voltage_v")
    if not (isinstance(voltage, (int, float)) and 0 < voltage <= 5.5):
        problems.append(f"{part}: io_voltage_v 必须是 0–5.5 的数")
    # 主控（core 非空）须给齐时钟/存储；外设（core 为 null）这三项须为 null，避免混记
    if entry.get("core"):
        for field in ("clock_mhz", "ram_kb"):
            if not (isinstance(entry.get(field), (int, float)) and entry[field] > 0):
                problems.append(f"{part}: 主控的 {field} 必须是正数")
        # flash_kb 允许 0：RP2040 这类无片内 Flash、外置存储的主控
        if not (isinstance(entry.get("flash_kb"), (int, float)) and entry["flash_kb"] >= 0):
            problems.append(f"{part}: 主控的 flash_kb 必须是非负数（0 = 无片内 Flash）")
    elif "core" in entry:
        for field in ("clock_mhz", "flash_kb", "ram_kb"):
            if entry.get(field) is not None:
                problems.append(f"{part}: 外设的 {field} 须为 null（有值请先确认它是不是主控）")
    interfaces = entry.get("interfaces")
    if not (isinstance(interfaces, list) and interfaces):
        problems.append(f"{part}: interfaces 必须是非空列表")
        return problems
    for iface in interfaces:
        if not isinstance(iface, dict):
            problems.append(f"{part}: 接口条目不是对象")
            continue
        bus, instance = iface.get("bus"), iface.get("instance")
        if bus not in KNOWN_BUSES:
            problems.append(f"{part}: 未知总线 {bus!r}（新总线先扩 KNOWN_BUSES 并说明）")
        if not (isinstance(instance, str) and instance.strip()):
            problems.append(f"{part}: 接口 {bus} 缺 instance")
        signals = iface.get("signals")
        if not (isinstance(signals, dict) and signals):
            problems.append(f"{part}: 接口 {instance} 的 signals 必须是非空对象")
            continue
        for name, pin in signals.items():
            if not _SIGNAL_RE.match(name):
                problems.append(f"{part}: 信号名 {name!r} 须大写字母开头、只含大写/数字/下划线")
            if not (isinstance(pin, str) and pin.strip()):
                problems.append(f"{part}: 信号 {name} 的引脚必须是非空字符串")
    return problems


def validate_devices(data: dict) -> list[str]:
    """校验整个 devices.json 结构（含 part 不重复）。"""
    problems: list[str] = []
    devices = data.get("devices") if isinstance(data, dict) else None
    if not (isinstance(devices, list) and devices):
        return ["devices 必须是非空列表"]
    seen: set[str] = set()
    for entry in devices:
        problems.extend(validate_device(entry))
        part = entry.get("part") if isinstance(entry, dict) else None
        if part in seen:
            problems.append(f"{part}: part 重复，知识库按 part 索引会互相覆盖")
        seen.add(part)
    return problems


def load_and_validate(path: str | Path = DEVICES_PATH) -> list[str]:
    return validate_devices(json.loads(Path(path).read_text(encoding="utf-8")))
