"""零依赖 JSON-RPC 通道实测：原始协议客户端（不用 mcp SDK）驱动 tools/agent_jsonrpc.py。

与 tests/agent_stdio.py（SDK 客户端）断言同一组预期，证明工具面不绑单一宿主实现；
但这仍是协议层验证，不计作第二个模型宿主的兼容实测。
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"


class Client:
    def __init__(self, tmp, netlist=None):
        args = [sys.executable, "-X", "utf8", str(ROOT / "tools/agent_jsonrpc.py"),
                str(FIXTURES / "RealDemo"), "-o", tmp,
                "--trace", str(FIXTURES / "recovery.jsonl")]
        if netlist:
            args += ["--netlist", str(FIXTURES / "netlists" / netlist)]
        self.proc = subprocess.Popen(args, stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, text=True,
                                     encoding="utf-8")
        self.next_id = 0

    def request(self, method, params=None):
        self.next_id += 1
        self.proc.stdin.write(json.dumps(
            {"jsonrpc": "2.0", "id": self.next_id, "method": method,
             "params": params or {}}) + "\n")
        self.proc.stdin.flush()
        response = json.loads(self.proc.stdout.readline())
        assert response["id"] == self.next_id, response
        return response

    def notify(self, method):
        self.proc.stdin.write(json.dumps(
            {"jsonrpc": "2.0", "method": method}) + "\n")
        self.proc.stdin.flush()

    def call(self, name, **kwargs):
        result = self.request("tools/call",
                              {"name": name, "arguments": kwargs})["result"]
        assert not result["isError"], result
        return result["structuredContent"]

    def close(self):
        self.proc.stdin.close()
        assert self.proc.wait(timeout=30) == 0


def run(tmp, swapped):
    client = Client(tmp, "swapped.net" if swapped else "expected.net")
    init = client.request("initialize", {"protocolVersion": "2024-11-05"})["result"]
    assert init["serverInfo"]["name"] == "DriveBridge"
    client.notify("notifications/initialized")
    names = {tool["name"] for tool in
             client.request("tools/list")["result"]["tools"]}
    assert names == {"inspect_board", "audit_connections",
                     "build_project", "replay_telemetry"}
    assert client.call("inspect_board")["checks"]["summary"]["fail"] == 0
    assert client.call("audit_connections")["matched"] == (2 if swapped else 4)
    result = client.call("build_project")
    assert result["status"] == ("blocked" if swapped else "pass_with_warnings")
    directory = Path(result["output"])
    assert directory.parent == Path(tmp)
    assert (directory / "generated").exists() != swapped
    assert client.call("replay_telemetry", recovery=True)["status"] == "pass"
    assert client.call("replay_telemetry")["status"] == "fail"
    # 未知工具与多余参数必须报错，不得静默执行
    bad = client.request("tools/call", {"name": "shell", "arguments": {}})["result"]
    assert bad["isError"]
    bad = client.request("tools/call", {"name": "inspect_board",
                                        "arguments": {"path": "/etc"}})["result"]
    assert bad["isError"]
    client.close()


def main():
    with tempfile.TemporaryDirectory() as tmp:
        for swapped in (False, True):
            run(tmp, swapped)
        # 未绑定网表时 audit 必须明确报错，不可宣称已核对
        client = Client(tmp)
        client.request("initialize", {})
        result = client.request("tools/call",
                                {"name": "audit_connections", "arguments": {}})["result"]
        assert result["isError"] and "不可宣称已核对" in result["content"][0]["text"]
        client.close()
    print("test_agent_jsonrpc: ALL PASS")


if __name__ == "__main__":
    main()
