# 驱桥 DriveBridge

从嘉立创 EDA 专业版工程提取引脚和网络，检查接线，生成 C 固件骨架，并记录每一步的验证结果。面向嘉立创 EDA AI 驱动硬件开发工具生态热身赛 · AI Agent 赛道。

## 运行第一个工程

需要 Python 3.10+ 和支持 `-fanalyzer` 的 GNU GCC。内核仅依赖 Python 标准库，无需启动 EDA 客户端。在仓库根目录执行：

```sh
python3 tools/build.py tests/fixtures/RealDemo -o build/demo
python3 tools/test.py
```

RealDemo 是按真实格式构造的 STM32F103C8T6 + BME280 样例。预期得到 `pass_with_warnings`，I2C1 使用 PB6、PB7。两条信号均未确认上拉，且样例缺少电源网络。三个 C 文件应通过宿主编译和链接。

替换为自己的工程时，传入包含 `.eprj3` 索引和 `.esch2` 图页的**目录**。每次指定新的输出目录，避免混入旧驱动或覆盖手写代码。若只需查看接线，可运行 `python3 tools/check.py tests/fixtures/RA6E2`。

## 如何判断结果

| 文件 | 用途 |
| --- | --- |
| `build.json` | 先读 status、stage 和 reason，再看主控总线、已生成驱动、告警与链接结果 |
| `board.json` | 逐项核对器件、网络和实际引脚 |
| `checks.json` | 查看每条检查的级别、原因和证据，出现 fail 时停止生成 |
| `generated/` | pinmux.h、BSP、外设驱动、main.c |
| `generated/verification_report.md` 和同名 JSON | 宿主语法、静态分析、待修复项、重生成轮次 |

退出码 0 表示所要求的构建步骤通过，仍应检查 `pass_with_warnings` 和跳过的外设。1 表示预检阻塞或验证失败。2 表示输入、工具或输出目录错误。只会产生执行到的阶段对应的文件。

Agent 调用时直接读取标准输出的 JSON。遇到 `blocked` 提供检查编号与接线证据，保留原图。遇到 `error` 报告缺失条件。通过后列出已生成文件、跳过的器件、实际执行的检查和未验证项。自动修复最多重生成两轮，无法修复模板自身的错误。

## ARM 目标文件检查

安装 `arm-none-eabi-gcc` 后执行：

```sh
python3 tools/build.py tests/fixtures/RealDemo -o build/arm-demo --arm
```

当前映射覆盖知识库的 STM32F103C8T6 和 STM32F407ZGT6。该选项逐文件编译 ARM 目标文件，缺少工具链或不支持的主控会返回错误。宿主链接和 ARM 编译使用临时目录，不执行生成程序。尚未接入启动文件、目标链接脚本或板级测试。

## 能力边界

- 真实 RA6E2 样例解析出 35 个器件、46 个网络。当前预检报告 29 条单引脚网络，需结合原图复核。知识库尚未支持该主控。
- 总线识别依赖规范网名，如 `I2C1_SCL`、`I2C1_SDA`。上拉检查只追踪直连正电源的两端电阻，不判断阻值、模块内部上拉或实际电平。
- 已有 BME280 和 SSD1306 的 I²C 驱动骨架。寄存器读写、业务逻辑和板级初始化需要补全。同型号多实例会拒绝覆盖同名文件。
- 旧的 `tools/gen_*.py` 可独立调试模板，会跳过统一预检。单独调用 `tools/repair.py` 可能覆盖生成目录里的人工修改。

[开发指导](docs/开发指导.md) · [开发日志](docs/devlog) · [器件知识库](data/devices.json)

#嘉立创EDA AI生态热身赛
