# 驱桥 DriveBridge

**读你的嘉立创 EDA 原理图（.eprj3），检查接线，生成能编译的固件骨架——接错拦在打板之前，而不是烧板之后。**

嵌入式开发者画完原理图后常卡在「图是对的、固件起不来」：引脚复用配错、I2C 忘上拉、驱动地址写错、封装脚号对不上。驱桥把这段衔接自动化：解析原理图连接 → 就绪检查（接错直接阻断并指出端点）→ 生成引脚复用 / BSP / 外设驱动 / 业务固件 → 编译与静态检查验证留痕。面向嘉立创 EDA AI 驱动硬件开发工具生态热身赛 · AI Agent 赛道，官方推荐选题「嵌入式开发 AI 助手」。

![流水线架构](docs/assets/pipeline.svg)

架构原则：**确定性内核 + AI 在边缘**。解析、检查、生成、编译全部由确定性工具完成，输入定则输出定、可自动化测试；Agent 只做任务编排与证据汇报，不让模型猜接线。同一工具核心提供 Agent Skill 包、MCP stdio 服务、零依赖 JSON-RPC 通道三种接入形态。

## 视频中的 F407 V2 真机演示

[40 Hz 固件源码](firmware/f407-v2/) · [姿态监测上位机与复现说明](live/) · [ST-Link 回读记录](live/readback.txt)

在仓库根目录运行 `python live/live.py --preview`，无需硬件即可查看 1,200 帧真机采样回放。连接已烧录演示固件的野火霸天虎 V2 后，安装 `pyserial==3.5` 并运行 `python live/live.py COM6`，端口按实际情况替换。

## 快速开始

需要 Python 3.10+ 和支持 `-fanalyzer` 的 GNU GCC（Ubuntu 24.04：`sudo apt-get install python3 gcc`；ARM 检查另需 `gcc-arm-none-eabi` 和 `libnewlib-dev`）。内核仅依赖 Python 标准库，无需启动 EDA 客户端。

```sh
git clone https://github.com/LoongTittle/drivebridge.git
cd drivebridge
python3 tools/demo.py -o build/review   # 一键四组验收，退出码 0 = 全部符合预期
python3 tools/test.py                   # 全部自动化测试
```

打开 `build/review/index.html` 看四组验收报告，或读 `build/review/acceptance.json`。四组案例覆盖正常生成、信号交换被阻断、未知器件跳过、真实工程预检阻断：

![一键 demo 四组验收](docs/assets/demo-acceptance.svg)

同一工程只换参考网表，接对了生成固件、接错了精确指出端点并拒绝生成：

![网表核对阻断示例](docs/assets/blocked-swap.svg)

（以上图片由 `python3 tools/make_readme_assets.py` 从当次真实运行输出生成，可复现。）

## 功能清单（对齐官方挑战目标 B1–B5）

| # | 官方挑战目标 | 交付 | 当前状态 |
|---|-------------|------|----------|
| B1 | 解析原理图网络连接与器件手册 | .eprj3 直读解析器 + 器件知识库（首批 8 个） | 已验证：官方真实工程 RA6E2 解析出 35 个器件、46 个网络 |
| B2 | 生成引脚复用、BSP、驱动、业务固件 | 四类生成器，输出可编译工程 | 已跑通：STM32F103C8T6 + BME280 样例端到端生成，宿主编译链接通过 |
| B3 | 自动编译、静态检查、在环联调闭环 | 构建验证流水线 + 参考固件 + 故障注入回放 | 语法检查、gcc -fanalyzer、ARM 交叉编译与修正循环已跑通。F407 V2 已完成真机采集、串口联调和固件回读。故障注入仍在仿真中验证 |
| B4 | 换型追踪时钟树 / DMA / 中断，跨架构迁移 | 影响分析报告 + 1 条迁移路径实证 | 已跑通：F103→F407 霸天虎时钟树/DMA/中断/时序源码级追踪（`tools/migrate.py`）。V2 演示固件已上板，迁移分析仍为源码级 |
| B5 | 硬实时、总线抗干扰、故障自恢复自动化测试 | 三类各 1 个可运行用例 | 已跑通：三类用例齐套（模拟总线/MMIO 模型，未实测板级时序） |

增强项：公开评测集（分层抽样，标准答案以 EDA 导出网表比对）、多模型实测矩阵、生成前自审门、CI 一键复现、器件适配模板。

## 当前状态（不拔高）

- 仓库包含 32 套自动化测试（`python3 tools/test.py`），CI 自动跑验收并归档制品。
- **F407 V2 已上板**。MPU6050 六轴采集和姿态监测已在真机跑通。ST-Link 回读的 2,460 字节与演示固件逐字节一致。
- V2 演示使用独立的板级固件。通用生成物、F103 参考固件和原版 `firmware/f407` 未据此获得板级验证，自动生成到烧录的硬件闭环尚未验证。
- 多模型实测标准任务与判分器已固化，**已实测 1 家**（DeepSeek，OpenCode 桌面版，判分器 14/14，记录见 `eval/host_matrix/records/`）；该记录对应旧作品版本且未标注版本，最新版须重跑，逐家补齐中。
- 解析结果可与嘉立创 EDA 官方 CLI 导出的 Protel2 网表逐项比对；已在 Windows 版 4.1.148 离线会话实测。见 [M7 评测集](eval/README.md)，12 份原生网表共 528 个端点，含 3 个按 GitHub 仓库 Stars 选取的工程。

## 从原理图到运行证据

[参考固件与板级复核](docs/firmware.md) · [Agent 接入与复现提示词](docs/agent.md)

| 要验证的问题 | 实现与证据 |
| --- | --- |
| 原理图和参考网表都写错了脚号怎么办？ | C9 按 F103 与 BME280 的已知封装映射独立校验指定信号 |
| 同一主控脚被两个接口占用怎么办？ | C10 比对知识库固定复用与同网络器件脚名角色，争用即拦截生成（conflict 样例） |
| 主控能否加载程序？ | `--firmware` 为指定接线链接 ELF 和 BIN，检查栈顶、Thumb 入口、Flash 容量 |
| 外设掉线后软件会怎样？ | CI 从 BIN 复位向量执行，模拟 GPIO 总线中断应答，检查串口状态序列及温湿度 |
| Agent 如何复现？ | MCP stdio 提供工程预检、网表核对、构建、遥测回放四个工具 |

在 GitHub Actions 对应运行下载 RealDemo 制品并解压。打开 index.html 查看四组原理图验收，进入 target/firmware 查看 sensor.bin、sensor.elf 和 emulated.jsonl，recovery/result.json 给出恢复判定。仿真未覆盖板级时序、真实温湿度精度和电气噪声。

## 评委复现与目标验收表

在 Ubuntu 24.04 使用 `sudo apt-get install python3 gcc` 安装基础工具。ARM 检查另需 `gcc-arm-none-eabi` 和 `libnewlib-dev`。克隆仓库并进入根目录，运行：

```sh
python3 tools/demo.py -o build/review
```

打开 `build/review/index.html` 查看四个案例，也可读取 `acceptance.json`。退出码 0 表示四组行为均符合预期。每个案例可单独执行，以下命令使用独立输出目录。

| 验收目标 | 命令 | 预期结果 |
| --- | --- | --- |
| 核对物理脚号并生成 | `python3 tools/build.py tests/fixtures/RealDemo --netlist tests/fixtures/netlists/expected.net -o build/a` | 4/4 端点一致，BME280 宿主链接成功，退出 0 |
| 拦截信号交换 | `python3 tools/build.py tests/fixtures/RealDemo --netlist tests/fixtures/netlists/swapped.net -o build/b` | U2-4、U2-3 不符，保留差异，不生成代码，退出 1 |
| 未支持的器件 | `python3 tools/build.py tests/fixtures/DemoSensor -o build/c` | AP3216C 跳过，空应用告警，退出 0 |
| 真实工程解析 | `python3 tools/build.py tests/fixtures/RA6E2 -o build/d` | 35 个器件、46 个网络，预检阻断，退出 1 |

前两份 .net 是人工构造的测试输入，仅用于验证比对算法。真实解析准确率需要另行导出同版本、同范围的官方网表。四组样例不计作实板验证。

## 接入嘉立创 EDA 专业版 CLI

已有网表可直接使用 `--netlist 文件.net`。如需读取编辑器画布，在安装专业版且 CLI 位于 PATH 的机器上操作：

1. 执行 `lceda-pro doctor`，再执行 `lceda-pro open --mode offline --path "/绝对路径/工程/工程.eprj3"`。
2. 确认目标原理图已激活、磁盘工程已保存，且画布和输入目录覆盖同一组图页。取 open 返回的 `value.sessionId`。
3. 执行 `python3 tools/build.py "/绝对路径/工程" --session "替换为会话ID" -o build/live`。国际版可加 `--cli easyeda-pro`，也支持可执行文件绝对路径。

DriveBridge 只使用传入的会话。等待文档同步后调用 `sch_ManufactureData.getNetlistFile` 读取 Protel2，不写图、不保存、不关闭会话。该 API 处于 Beta 阶段。已验证 Windows 4.1.148 离线会话，其他版本仍需复核。若客户端不支持该 API，可在编辑器手动导出 Protel2 再用离线模式。

查看 `netlist_diff.json` 中的参考值、解析值、无法映射的引脚与参考文本 SHA-256。遇到同名引脚无法唯一确定脚号、不同网名或端点缺失时停止生成。自动网名只对 `NET-数字` 和 `$数字N数字` 采用端点集合匹配。发生差异时先核对工程版本和导出范围，不能直接断言原理图接错。

[官方 CLI 指南](https://prodocs.lceda.cn/cn/api/guide/cli.html) · [网表 API](https://prodocs.lceda.cn/cn/api/reference/pro-api.sch_manufacturedata.getnetlistfile.html) · [赛事要求](https://oshwhub.com/activities/ai-hardware-tool-ecosystem)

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

当前映射覆盖知识库的 STM32F103C8T6 和 STM32F407ZGT6。该选项逐文件编译 ARM 目标文件，缺少工具链或不支持的主控会返回错误。宿主链接和 ARM 编译使用临时目录，不执行生成程序。完整链接请单独启用 `--firmware`，目前仅支持上述 F103 参考接线。

## 能力边界

- 真实 RA6E2 样例解析出 35 个器件、46 个网络。当前预检报告 29 条单引脚网络，需结合原图复核。知识库尚未支持该主控。
- 总线识别依赖规范网名，如 `I2C1_SCL`、`I2C1_SDA`。上拉检查只追踪直连正电源的两端电阻，不判断阻值、模块内部上拉或实际电平。
- 通用模板提供 BME280 和 SSD1306 的 I²C 驱动骨架。寄存器读写、业务逻辑和板级初始化需要补全。同型号多实例会拒绝覆盖同名文件。
- 旧的 `tools/gen_*.py` 可独立调试模板，会跳过统一预检。单独调用 `tools/repair.py` 可能覆盖生成目录里的人工修改。

[开发指导](docs/开发指导.md) · [开发日志](docs/devlog) · [器件知识库](data/devices.json)

#嘉立创EDA AI生态热身赛
