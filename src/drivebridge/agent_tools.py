"""宿主无关的 Agent 工具核心：MCP SDK 服务端与零依赖 JSON-RPC 服务端共用同一实现。

工程、输出根目录、参考网表与采样日志在启动时绑定，工具调用不接受任意路径，
避免 Agent 宿主把服务变成通用文件/脚本执行入口。
"""
from pathlib import Path
from uuid import uuid4

from .checks import check_board
from .netlist import compare_netlist
from .parser import parse_project
from .pipeline import build
from .telemetry import assess

# 工具元数据与实现同源，两个服务端都从这里生成 tools/list，避免工具面漂移。
TOOLS = [
    {
        "name": "inspect_board",
        "description": "解析启动时指定的工程，返回预检结论、器件与接线证据，不生成代码。",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "audit_connections",
        "description": "核对启动时指定的 Protel2 参考网表，报告物理端点差异和无法映射的脚号。",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "build_project",
        "description": "在新目录构建和验证。firmware=True 仅适用 F103 + BME280，不烧录。",
        "inputSchema": {
            "type": "object",
            "properties": {"firmware": {"type": "boolean", "default": False}},
        },
    },
    {
        "name": "replay_telemetry",
        "description": "回放指定的 JSONL 采样记录。仅判定记录行为，不代表已经上板实测。",
        "inputSchema": {
            "type": "object",
            "properties": {"recovery": {"type": "boolean", "default": False}},
        },
    },
]


class AgentTools:
    def __init__(self, project: Path, output: Path,
                 netlist: Path | None = None, trace: Path | None = None):
        self.project = project
        self.output = output
        self.netlist = netlist
        self.trace = trace

    def inspect_board(self) -> dict[str, object]:
        board = parse_project(self.project)
        return {"board": board, "checks": check_board(board)}

    def audit_connections(self) -> dict[str, object]:
        if self.netlist is None:
            raise ValueError("启动时未指定 --netlist，不可宣称已核对")
        return compare_netlist(parse_project(self.project),
                               self.netlist.read_bytes().decode("utf-8"))

    def build_project(self, firmware: bool = False) -> dict[str, object]:
        return build(self.project, self.output / uuid4().hex,
                     netlist=self.netlist, firmware=firmware)

    def replay_telemetry(self, recovery: bool = False) -> dict[str, object]:
        if self.trace is None:
            raise ValueError("启动时未指定 --trace")
        return {**assess(self.trace.read_text(encoding="utf-8").splitlines(), recovery),
                "source": "replay"}

    def call(self, name: str, arguments: dict | None = None) -> dict[str, object]:
        """按工具名分发；未知工具或多余参数直接报错，不静默忽略。"""
        arguments = arguments or {}
        known = {tool["name"]: set(tool["inputSchema"]["properties"]) for tool in TOOLS}
        if name not in known:
            raise ValueError(f"未知工具：{name}")
        extra = set(arguments) - known[name]
        if extra:
            raise ValueError(f"工具 {name} 不接受参数：{sorted(extra)}")
        return getattr(self, name)(**arguments)
