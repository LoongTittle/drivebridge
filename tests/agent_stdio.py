"""Optional integration suite using the MCP SDK client against a child process."""
import asyncio
from pathlib import Path
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures"


async def run(tmp, swapped):
    net = "swapped.net" if swapped else "expected.net"
    args = [str(ROOT / "tools/agent.py"), str(FIXTURES / "RealDemo"), "-o", tmp,
            "--netlist", str(FIXTURES / "netlists" / net),
            "--trace", str(FIXTURES / "recovery.jsonl")]
    async with stdio_client(StdioServerParameters(command=sys.executable, args=args)) as pipes:
        async with ClientSession(*pipes) as client:
            await client.initialize()
            names = {tool.name for tool in (await client.list_tools()).tools}
            assert names == {"inspect_board", "audit_connections", "build_project", "replay_telemetry"}

            async def call(name, **kwargs):
                result = await client.call_tool(name, kwargs)
                assert not result.isError, result
                return result.structuredContent

            assert (await call("inspect_board"))["checks"]["summary"]["fail"] == 0
            audit = await call("audit_connections")
            assert audit["matched"] == (2 if swapped else 4)
            result = await call("build_project")
            assert result["status"] == ("blocked" if swapped else "pass_with_warnings")
            directory = Path(result["output"])
            assert directory.parent == Path(tmp)
            assert (directory / "generated").exists() != swapped
            assert (await call("replay_telemetry", recovery=True))["status"] == "pass"
            assert (await call("replay_telemetry"))["status"] == "fail"


async def main():
    with tempfile.TemporaryDirectory() as tmp:
        for swapped in (False, True):
            await asyncio.wait_for(run(tmp, swapped), timeout=30)
    print("agent_stdio: ALL PASS")


if __name__ == "__main__":
    asyncio.run(main())
