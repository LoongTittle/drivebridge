# M7 原理图评测集

在仓库根目录执行 `python -X utf8 tools/eval.py --json`。加上 `--strict-coverage` 后，只要分层未齐就返回 1。运行依赖 Python 3.10+ 与支持静态分析的 GCC，回放已有网表无需启动 EDA。

| 样例 | 来源与用途 | EDA 端点 | 预期构建 |
| --- | --- | ---: | --- |
| demo-sensor、real-demo、ra6e2-official | 既有人工断言，real-demo 另有手写 4 端点网表 | 不计 | 前两项宿主编译，RA6E2 拦截 |
| rev-a、rev-b、usart2、conflict | yangwei251003 的四个生成式 F103 接口演示，归入合成层 | 35+35+35+33 | 前三项带警告的初始化骨架；conflict 因接口角色争用（C10）拦截 |
| STM32 | lsdd10520-hub 的重映射案例，含两个 VOUT 焊盘 | 36 | 空网络和单引脚网络导致拦截 |
| ESP32 | yxwh11888-xy 的 ESP32-C3-MINI-1 电池节点 | 28 | 器件库未支持该模块，拦截 |
| CH32、RP2040 | yxwh11888-xy 的工业网关和机器人控制器 | 43+36 | 带警告的宿主编译 |
| multi | AAAclc 的 PID 平衡车载板，44 个器件、37 个网络 | 159 | 主控为核心板封装，不能按裸芯片生成，拦截 |
| hot-emc | 四层 MCU 板修订版，30 个端点 | 30 | 带警告的宿主编译 |
| hot-kelvin | 双路电流采样板，两个 INA240A1D | 32 | 模拟板无主控，拦截 |
| hot-temperature | STM32 温敏报警与光敏采集接线图 | 26 | 开发板模块不按裸芯片生成，拦截 |

12 份 Protel2 共 528 个物理端点。通过表示原理图断言、网表核对和构建状态符合预期。conflict 的接口角色争用已由检查 C10 自动诊断（PB6/PB7 的 I2C1 角色与 Debug UART 的 TX/RX 争用同一物理脚，构建拦截）；网表一致只证明读到了同样的接线，争用判断来自脚名角色与知识库固定复用的比对。宿主编译包含空应用骨架，不代表目标固件可用或实板通过。

## 取样及复核

[清单](manifest.json) 逐项记录固定提交和目录。每个外部工程只保留原索引及 sch 下的图页与配置，原始字节已与上游归档比对。对应 MIT 声明在 native/LICENSE-*，f103 对应 yangwei251003，其余按作者标识命名。

[抽样记录](native/sampling.json) 保存两个 MIT 示例仓库 PinBridge 和 pinsync-eda-agent 中带 owner_uuid 的原生单页候选，按索引文件名中的平台标识归类。用 Python 3.12 的 random.Random(20261231)，按 STM32、ESP32、CH32、RP2040 顺序对各层 sorted(pool[平台]) 调用一次 choice。池容量分别为 5、7、1、1。后两层只有一个候选，结果仅适用于该有限样本池。multi 单独按规模和总线复杂度入选疑难层。

Windows 嘉立创 EDA 专业版 4.1.148.7025a4ca 使用独立工程副本及 `open --mode offline --headless true --path <索引绝对路径>`。核对工程、唯一图页与当前文档，等图页就绪，调用 src/drivebridge/netlist.py 中的 EXPORT 脚本，按 UTF-8 原样保存结果。关闭本次后台会话后复核索引和图页散列。重导出须使用同版本同范围工程，先独立比对差异再决定是否更新清单中的 SHA-256。

## GitHub Stars 层

2026-12-31 查询 GitHub 仓库搜索 `eprj3 in:readme license:mit stars:>0`，按 Stars 降序取第一页，106 条结果中保留前 100 条的[排名快照](native/github-stars.json)。同星按当次 API 顺序。排名属于包含工程的仓库，不能解释为单块板的获星数或立创开源广场排名。

从前 23 条中有目的地选取三个不同仓库的单页工程，覆盖 MCU 板、模拟采样板与模块接线图。要求有可复核的许可、完整索引和图页，能独立导出网表。排除空模板与上游授权不清的素材。这是按热度筛选的案例集，不代表全部搜索结果的通过率。

| 快照位置 | Stars | 仓库与样例 |
| --- | ---: | --- |
| 7 | 18 | linxi27667/agent-eda-flow · hot-emc |
| 10 | 10 | hillihill161/KelvinScope · hot-kelvin |
| 23 | 3 | SteelAndWater/temperature_survey · hot-temperature |

各工程固定提交、目录及原始网表指纹见清单。温敏接线图首次打开时 EDA 去掉索引末尾的换行。确认图页未变、索引仅有行尾差异后，在稳定副本重新导出，再以原始索引运行评测。仓库保留上游原始文件。
