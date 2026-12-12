"""DriveBridge MCP stdio server. Bind one project and one output root at launch."""
import argparse
from pathlib import Path
import sys
from uuid import uuid4

from mcp.server.fastmcp import FastMCP

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.checks import check_board
from drivebridge.netlist import compare_netlist
from drivebridge.parser import parse_project
from drivebridge.pipeline import build
from drivebridge.telemetry import assess


def server(project: Path, output: Path, netlist: Path | None, trace: Path | None):
    agent = FastMCP("DriveBridge")

    @agent.tool()
    def inspect_board() -> dict[str, object]:
        """解析启动时指定的工程，返回预检结论、器件与接线证据，不生成代码。"""
        board = parse_project(project)
        return {"board": board, "checks": check_board(board)}

    @agent.tool()
    def audit_connections() -> dict[str, object]:
        """核对启动时指定的 Protel2 参考网表，报告物理端点差异和无法映射的脚号。"""
        if netlist is None:
            raise ValueError("启动时未指定 --netlist，不可宣称已核对")
        return compare_netlist(parse_project(project), netlist.read_bytes().decode("utf-8"))

    @agent.tool()
    def build_project(firmware: bool = False) -> dict[str, object]:
        """在新目录构建和验证。firmware=True 仅适用 F103 + BME280，不烧录。"""
        return build(project, output / uuid4().hex, netlist=netlist, firmware=firmware)

    @agent.tool()
    def replay_telemetry(recovery: bool = False) -> dict[str, object]:
        """回放指定的 JSONL 采样记录。仅判定记录行为，不代表已经上板实测。"""
        if trace is None:
            raise ValueError("启动时未指定 --trace")
        return {**assess(trace.read_text(encoding="utf-8").splitlines(), recovery),
                "source": "replay"}

    return agent


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("-o", type=Path, required=True)
    parser.add_argument("--netlist", type=Path)
    parser.add_argument("--trace", type=Path)
    args = parser.parse_args()
    server(args.project, args.o, args.netlist, args.trace).run(transport="stdio")
