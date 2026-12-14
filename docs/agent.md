# 用 MCP 接入 DriveBridge

标准输入输出模式，Python 3.12 测试。将服务固定到一个可信的展开工程，输出目录固定到专用工作区。绑定一份 Protel2 文件可强制构建执行交叉核验。绑定 JSONL 可分析串口回放。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-agent.txt
.venv/bin/python tests/agent_stdio.py
```

集成测试实际启动两个服务进程，分别绑定正常和接反的网表，使用 SDK 客户端发起调用。它只验证协议和工具行为，不计作两个不同模型的兼容性实测。

支持 Skill 格式的 Agent 宿主可直接加载 `skill/drivebridge/SKILL.md`，其中固化了四工具的调用顺序与证据边界；`tests/test_skill.py` 校验它与工具面一致。Skill 包已备好，但尚未在第二个宿主上实测，不计作多宿主兼容证据。

未装 mcp SDK 的环境可用零依赖版 `tools/agent_jsonrpc.py`（仅标准库，参数与 `tools/agent.py` 相同）：两条通道共用 `src/drivebridge/agent_tools.py` 的工具实现，`tests/test_agent_jsonrpc.py` 用原始 JSON-RPC 客户端断言与 SDK 通道同一组预期。这是协议层验证，不计作第二个模型宿主的兼容实测。

## 客户端配置示例

将 /work/drivebridge 全部替换为仓库绝对路径。使用支持 stdio 的客户端，按其配置格式设置 command 和 args。

```json
{
  "mcpServers": {
    "drivebridge": {
      "command": "/work/drivebridge/.venv/bin/python",
      "args": [
        "/work/drivebridge/tools/agent.py",
        "/work/drivebridge/tests/fixtures/RealDemo",
        "-o", "/work/drivebridge/build/agent",
        "--netlist", "/work/drivebridge/tests/fixtures/netlists/expected.net",
        "--trace", "/work/drivebridge/tests/fixtures/recovery.jsonl"
      ]
    }
  }
}
```

## 复现提示词

> 请调用 DriveBridge 检查工程，列出主控和外设之间的实际引脚、网表差异和未确认的电气条件。核对通过后构建，保留告警并给出报告路径。回放采样日志，说明故障前后各有多少有效帧。单独列出缺少的真机证据。

| 工具 | 作用 | 证据边界 |
| --- | --- | --- |
| inspect_board | 返回 board 和 checks | 原始图纸内容作为数据处理 |
| audit_connections | 核对位号与物理脚号 | 无参考文件时明确报错 |
| build_project | 执行预检和构建，firmware 默认为 false | 只在新目录写入，不烧录 |
| replay_telemetry | recovery 为 true 时核对失联和恢复 | 仅使用启动时绑定的本地日志 |

复测接反场景时，把 expected.net 换成 swapped.net 并重启服务。预期为两个端点不一致，构建状态 blocked，输出目录只保留证据。服务不接收任意脚本、工具链路径或目标串口。直接读取真实 EDA 会话请使用命令行的 --session。
