"""M1 解析器 v1：.eprj3 工程文件夹 -> board.json 中间模型。

格式依据（嘉立创EDA专业版官方格式文档，2026-12-03 校准）：
- .esch2 每行一条记录：``{shell}||{body}|``，shell 含 type/ticket/id，
  body 为该图元的字段；也兼容整行单 JSON（含 "body" 键或 v0 合成格式）。
- 一个 .esch2 内含多个文档，以 DOCHEAD 分段，body.docType 区分
  SYMBOL / FOOTPRINT / DEVICE / BLOB / SCH_PAGE；只有 SCH_PAGE 是图页业务数据。
- SCH_PAGE 中：COMPONENT 是器件实例（body.partId 指向 SYMBOL 文档的 PART 行，
  body.x/y/rotation/isMirror 为放置变换）；ATTR 以 body.parentId 挂到器件或
  引脚上（key/value，如 Designator / Manufacturer Part / Pin Name）。
- SYMBOL 文档中：PART 与 PIN 定义符号引脚（PIN 的位置为引脚远端点）。
- 连通性：LINE 段以 body.lineGroup 归属 WIRE 组，按端点重合与 T 型搭接合并
  成网络；引脚经放置变换后的端点落在某网络上，即完成引脚级连接提取。
- 网络命名：优先取挂在 WIRE 上的 ATTR(key="Net")；其次取与该网络相连的
  网络标识器件的 "Global Net Name" 属性；都没有则自动命名 NET-<序号>。

未验证项：字段细节以官方文档为准，真实客户端导出工程的最终确认待完成
（见里程碑 M0）。解析器对未知记录/字段一律跳过并计数，不崩溃。
"""
from __future__ import annotations

import json
import math
from itertools import count
from pathlib import Path

KNOWN_TYPES = {
    "DOCHEAD", "META", "COMPONENT", "ATTR", "WIRE", "LINE", "TEXT",
    "PART", "PIN", "POLY", "PORT", "NETLABEL", "OBJ", "NET",
}


def _parse_line(line: str):
    """解析一行记录，返回 (shell_dict, body_dict) 或 None。"""
    line = line.strip()
    if not line:
        return None
    if line.endswith("|"):
        line = line[:-1]
    if "||" in line:
        shell_s, body_s = line.split("||", 1)
        try:
            shell = json.loads(shell_s)
            body = json.loads(body_s) if body_s.strip() else {}
        except json.JSONDecodeError:
            return None
        return (shell, body) if isinstance(shell, dict) and isinstance(body, dict) else None
    try:
        obj = json.loads(line)
    except json.JSONDecodeError:
        return None
    if isinstance(obj, dict) and "body" in obj and isinstance(obj["body"], dict):
        shell = {k: obj.get(k) for k in ("type", "ticket", "id")}
        return shell, obj["body"]
    return (obj, obj) if isinstance(obj, dict) else None  # v0 合成格式：整行即记录


def _load_documents(sch_file: Path):
    """把一个 .esch2 切成文档段：[{docType, uuid, records:[(shell, body)]}]"""
    docs, current = [], None
    for raw in sch_file.read_text(encoding="utf-8").splitlines():
        parsed = _parse_line(raw)
        if parsed is None:
            continue
        shell, body = parsed
        if shell.get("type") == "DOCHEAD":
            current = {
                "docType": body.get("docType", ""),
                "uuid": body.get("uuid", ""),
                "records": [],
            }
            docs.append(current)
        elif current is None:
            current = {"docType": "", "uuid": "", "records": []}
            docs.append(current)
        current["records"].append((shell, body))
    return docs


def _rotate(x: float, y: float, deg: float):
    rad = math.radians(deg)
    c, s = math.cos(rad), math.sin(rad)
    return (x * c - y * s, x * s + y * c)


class _UnionFind:
    def __init__(self):
        self.parent = {}

    def find(self, a):
        self.parent.setdefault(a, a)
        while self.parent[a] != a:
            self.parent[a] = self.parent[self.parent[a]]
            a = self.parent[a]
        return a

    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def _pt(x, y):
    return (round(float(x), 3), round(float(y), 3))


def _on_segment(p, a, b) -> bool:
    (px, py), (ax, ay), (bx, by) = p, a, b
    cross = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
    if abs(cross) > 1e-6:
        return False
    return min(ax, bx) - 1e-9 <= px <= max(ax, bx) + 1e-9 and \
        min(ay, by) - 1e-9 <= py <= max(ay, by) + 1e-9


def parse_project(project_dir: str | Path) -> dict:
    project_dir = Path(project_dir)
    if not list(project_dir.glob("*.eprj3")):
        raise FileNotFoundError(f"未找到 .eprj3 索引文件: {project_dir}")

    board = {
        "project": project_dir.name,
        "mcu": None,
        "components": [],
        "nets": [],
        "power_rails": [],
        "stats": {"records": 0, "documents": 0, "unknown_types": {},
                  "unnamed_nets": 0, "unconnected_pins": 0},
    }
    stats = board["stats"]

    # ---- 汇总全部文档 ----
    all_docs = []
    for sch_file in sorted(project_dir.rglob("*.esch2")):
        all_docs.extend(_load_documents(sch_file))
    stats["documents"] = len(all_docs)

    # ---- DEVICE 文档：uuid -> 器件名（META.title） ----
    device_names: dict[str, str] = {}
    for doc in all_docs:
        if doc["docType"] != "DEVICE":
            continue
        for shell, body in doc["records"]:
            if shell.get("type") == "META" and body.get("title"):
                device_names[doc["uuid"]] = body["title"]

    # ---- SYMBOL 文档：PART -> 引脚定义 ----
    # pin: {pin_id, name, number, x, y}（符号本地坐标，位置为引脚远端点）
    part_pins = {}
    symbol_docs = {}
    for doc in all_docs:
        if doc["docType"] != "SYMBOL":
            continue
        if doc["uuid"]:
            if doc["uuid"] in symbol_docs:
                if symbol_docs[doc["uuid"]] != doc["records"]:
                    raise ValueError(f"同一符号 UUID 的定义不一致：{doc['uuid']}")
                continue
            symbol_docs[doc["uuid"]] = doc["records"]
        pin_attrs: dict[str, dict] = {}
        pins: dict[str, dict] = {}
        for shell, body in doc["records"]:
            rtype = shell.get("type")
            if rtype == "PIN":
                pid = shell.get("id", "")
                pins[pid] = {
                    "pin_id": pid,
                    "partId": body.get("partId", ""),
                    "x": body.get("x", body.get("positionX", 0)),
                    "y": body.get("y", body.get("positionY", 0)),
                    "name": "",
                    "number": "",
                }
            elif rtype == "ATTR":
                parent = body.get("parentId", "")
                pin_attrs.setdefault(parent, {})[body.get("key", "")] = body.get("value", "")
        for pid, pin in pins.items():
            attrs = pin_attrs.get(pid, {})
            pin["name"] = attrs.get("Pin Name", attrs.get("Name", ""))
            pin["number"] = attrs.get("Pin Number", attrs.get("Number", ""))
            part_pins.setdefault(pin["partId"], {}).setdefault(doc["uuid"], []).append(pin)

    # 页内按几何连通，跨页仅合并同名网络与同位号部件。
    reserved = {body.get("name") if shell.get("type") == "NET" else body.get("value")
                for doc in all_docs for shell, body in doc["records"]
                if shell.get("type") == "NET" or body.get("key") in ("NET", "Net", "Global Net Name")}
    anonymous = (f"NET-{i}" for i in count(1) if f"NET-{i}" not in reserved)
    by_ref = {}
    for doc in all_docs:
        if doc["docType"] in ("SCH_PAGE", ""):
            _parse_page(doc, part_pins, device_names, board, by_ref, anonymous)

    # 同名网络合并：网络标识（NetFlag）按名字全局连接，不同导线组同名即同网
    merged: dict[str, dict] = {}
    for net in board["nets"]:
        name = net["name"]
        if name in merged:
            merged[name]["pins"].extend(net["pins"])
        else:
            merged[name] = {"name": name, "pins": list(net["pins"])}
    board["nets"] = list(merged.values())

    board["components"] = [by_ref[r] for r in sorted(by_ref)]

    board["nets"].sort(key=lambda n: n["name"])
    return board


def _parse_page(doc, part_pins, device_names, board, by_ref, anonymous):
    stats = board["stats"]
    # ---- SCH_PAGE：器件实例 + 属性 + 导线 ----
    components = {}   # id -> {id, ref, part, x, y, rotation, isMirror, partId, pins:[]}
    attributes: dict[str, dict] = {}  # 复合 parentId(器件id+引脚id) -> {key: value}
    segments = []     # (a, b, wire_id)
    netflag_names: dict[str, str] = {}   # 器件id -> 全局网络名

    for shell, body in doc["records"]:
        stats["records"] += 1
        rtype = shell.get("type")
        if rtype == "COMPONENT":
            cid = shell.get("id", "")
            if "ref" in body:  # v0 合成格式兼容
                components[cid] = {
                    "id": cid, "ref": body.get("ref", ""), "part": body.get("part", ""),
                    "x": 0, "y": 0, "rotation": 0, "isMirror": False,
                    "partId": "", "pins": [],
                }
                if body.get("role") == "mcu":
                    board["mcu"] = {"part": body.get("part", ""),
                                     "package": body.get("package", "")}
                continue
            comp = {
                "id": cid, "ref": "", "part": "",
                "x": body.get("x", 0), "y": body.get("y", 0),
                "rotation": body.get("rotation", 0),
                "isMirror": bool(body.get("isMirror", False)),
                "partId": body.get("partId", ""), "pins": [],
            }
            attrs_inline = body.get("attrs") or {}
            if attrs_inline.get("DeviceName"):
                # 新版 EDA 将器件名和 UUID 一起编码为 JSON 字符串。
                name = attrs_inline["DeviceName"]
                if isinstance(name, str) and name.lstrip().startswith("{"):
                    try:
                        info = json.loads(name)
                    except ValueError:
                        info = {}
                    if isinstance(info.get("name"), str) and info["name"].strip():
                        name = info["name"].strip()
                comp["part"] = name
            components[cid] = comp
        elif rtype == "ATTR":
            parent = body.get("parentId", "")
            key, value = body.get("key", ""), body.get("value", "")
            if parent:
                attributes.setdefault(parent, {})[key] = value
        elif rtype == "LINE":
            a = _pt(body.get("startX", 0), body.get("startY", 0))
            b = _pt(body.get("endX", 0), body.get("endY", 0))
            segments.append((a, b, body.get("lineGroup", "")))
        elif rtype == "WIRE":
            pass  # 线组本体无几何，几何在 LINE 段上
        elif rtype == "NET":  # v0 合成格式兼容
            board["nets"].append({"name": body.get("name", ""), "pins": body.get("pins", [])})
        elif rtype in KNOWN_TYPES:
            pass
        else:
            unk = stats["unknown_types"]
            unk[rtype] = unk.get(rtype, 0) + 1

    # 器件属性归位
    for cid, comp in components.items():
        attrs = attributes.get(cid, {})
        comp["ref"] = attrs.get("Designator", comp["ref"])
        if not comp["part"]:
            comp["part"] = device_names.get(attrs.get("Device", ""), "") \
                or attrs.get("Manufacturer Part", "")
        if attrs.get("Global Net Name"):
            netflag_names[cid] = attrs["Global Net Name"]
        # 引脚：按 partId 找符号引脚，做放置变换
        variants = part_pins.get(comp["partId"], {})
        symbol = attrs.get("Symbol")
        if symbol:
            pins = variants.get(symbol, [])
            # 部分单分部符号实例使用默认 partId，库内仍为旧名称。
            if not pins and comp["partId"] == "pid8a0e77bacb214e":
                matches = [v[symbol] for v in part_pins.values() if symbol in v]
                if len(matches) == 1:
                    pins = matches[0]
        elif len(variants) > 1:
            raise ValueError(f"{comp['ref']} 的 partId 对应多个符号，缺少 Symbol UUID")
        else:
            pins = next(iter(variants.values()), [])
        for pin in pins:
            x, y = _rotate(float(pin["x"]), float(pin["y"]), float(comp["rotation"]))
            if comp["isMirror"]:
                x = -x
            endpoint = _pt(x + float(comp["x"]), y + float(comp["y"]))
            over = attributes.get(cid + pin["pin_id"], {})
            comp["pins"].append({
                "name": over.get("Pin Name", pin["name"]),
                "number": over.get("Pin Number", pin["number"]),
                "endpoint": endpoint,
                "net": None,
            })

    # ---- 导线合并成网络（端点重合 + T 型搭接） ----
    uf = _UnionFind()
    endpoints = []
    for a, b, _wid in segments:
        uf.union(a, b)
        endpoints += [a, b]
    for a, b, _wid in segments:
        for p in endpoints:
            if p != a and p != b and _on_segment(p, a, b):
                uf.union(p, a)
    groups = {}
    for a, _, wid in segments:
        groups.setdefault(uf.find(a), set()).add(wid)

    # 引脚可以落在线段内部。没有引脚或端点的几何交叉不构成连接。
    pins_by_root = {}
    for comp in components.values():
        for pin in comp["pins"]:
            point = pin["endpoint"]
            roots = {uf.find(a) for a, b, _ in segments if _on_segment(point, a, b)}
            if len(roots) > 1:
                raise ValueError(f"引脚 {comp['ref']}.{pin['name']} 落在多条独立网络交点 {point}")
            if roots:
                pins_by_root.setdefault(roots.pop(), []).append((comp, pin))

    wire_names = {parent: attrs.get("NET") or attrs.get("Net")
                  for parent, attrs in attributes.items()}
    for root, wires in groups.items():
        attached = pins_by_root.get(root, [])
        labels = {wire_names[w] for w in wires if wire_names.get(w)}
        labels.update(netflag_names[c["id"]] for c, _ in attached if c["id"] in netflag_names)
        if len(labels) > 1:
            raise ValueError(f"同一导线存在冲突网络名：{sorted(labels)}")
        if labels:
            name = labels.pop()
        else:
            stats["unnamed_nets"] += 1
            name = next(anonymous)
        pins_on = []
        for comp, pin in attached:
            pin["net"] = name
            endpoint = {"ref": comp["ref"], "pin": pin["name"] or pin["number"]}
            if pin["number"]:
                endpoint["number"] = str(pin["number"])
            pins_on.append(endpoint)
        board["nets"].append({"name": name, "pins": pins_on})

    # 多部件符号合并：同一 Designator 的多个 COMPONENT 实例是一个器件
    for comp in components.values():
        for pin in comp["pins"]:
            if pin["net"] is None:
                stats["unconnected_pins"] += 1
        if not comp["ref"]:
            continue  # 图框/网络标识等无位号实例不进器件清单
        entry = by_ref.setdefault(comp["ref"], {"ref": comp["ref"], "part": "", "pins": []})
        if not entry["part"] and comp["part"]:
            entry["part"] = comp["part"]
        seen = {(p["name"], p["number"]) for p in entry["pins"]}
        for p in comp["pins"]:
            if (p["name"], p["number"]) not in seen:
                seen.add((p["name"], p["number"]))
                entry["pins"].append({"name": p["name"], "number": p["number"], "net": p["net"]})
