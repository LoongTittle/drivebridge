"""零依赖 MCP stdio 服务端（仅标准库），供未装 mcp SDK 的宿主/环境接入。

实现 MCP 的 initialize、ping、tools/list、tools/call 子集，行分隔 JSON-RPC 2.0。
工具实现与 tools/agent.py（FastMCP 版）共用 drivebridge.agent_tools，
两条通道的工具面与证据边界一致；本通道不引入任何第三方依赖。
"""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from drivebridge.agent_tools import TOOLS, AgentTools

PROTOCOL_VERSION = "2024-11-05"


def handle(tools: AgentTools, request: dict) -> dict | None:
    """处理一条 JSON-RPC 请求；通知（无 id）返回 None。"""
    method = request.get("method", "")
    request_id = request.get("id")
    if request_id is None:  # notifications/initialized 等通知不回复
        return None

    def result(payload):
        return {"jsonrpc": "2.0", "id": request_id, "result": payload}

    def error(code, message):
        return {"jsonrpc": "2.0", "id": request_id,
                "error": {"code": code, "message": message}}

    params = request.get("params") or {}
    if method == "initialize":
        return result({
            "protocolVersion": params.get("protocolVersion", PROTOCOL_VERSION),
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "DriveBridge", "version": "0.1.0"},
        })
    if method == "ping":
        return result({})
    if method == "tools/list":
        return result({"tools": TOOLS})
    if method == "tools/call":
        try:
            payload = tools.call(params.get("name", ""), params.get("arguments"))
        except Exception as exc:  # 工具级错误按 MCP 约定回 isError，不中断会话
            return result({"content": [{"type": "text", "text": str(exc)}],
                           "isError": True})
        return result({
            "content": [{"type": "text",
                         "text": json.dumps(payload, ensure_ascii=False)}],
            "structuredContent": payload,
            "isError": False,
        })
    return error(-32601, f"不支持的方法：{method}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("-o", type=Path, required=True)
    parser.add_argument("--netlist", type=Path)
    parser.add_argument("--trace", type=Path)
    args = parser.parse_args()
    tools = AgentTools(args.project, args.o, netlist=args.netlist, trace=args.trace)
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            response = {"jsonrpc": "2.0", "id": None,
                        "error": {"code": -32700, "message": "JSON 解析失败"}}
        else:
            response = handle(tools, request)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
