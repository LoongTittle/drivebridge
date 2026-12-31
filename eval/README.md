# M7 原理图评测集

在仓库根目录执行 `python -X utf8 tools/eval.py --json`。加上 `--strict-coverage` 后，只要分层未齐就返回 1。运行依赖 Python 3.10+ 与支持静态分析的 GCC，回放已有网表无需启动 EDA。

| 样例 | 来源与用途 | EDA 端点 | 预期构建 |
| --- | --- | ---: | --- |
| demo-sensor、real-demo、ra6e2-official | 既有人工断言，real-demo 另有手写 4 端点网表 | 不计 | 前两项宿主编译，RA6E2 拦截 |
| rev-a、rev-b、usart2、conflict | yangwei251003 的四个生成式 F103 接口演示，归入合成层 | 35+35+35+33 | 带警告的初始化骨架 |
| STM32 | lsdd10520-hub 的重映射案例，含两个 VOUT 焊盘 | 36 | 空网络和单引脚网络导致拦截 |
| ESP32 | yxwh11888-xy 的 ESP32-C3-MINI-1 电池节点 | 28 | 器件库未支持该模块，拦截 |
| CH32、RP2040 | yxwh11888-xy 的工业网关和机器人控制器 | 43+36 | 带警告的宿主编译 |
| multi | AAAclc 的 PID 平衡车载板，44 个器件、37 个网络 | 159 | 主控为核心板封装，不能按裸芯片生成，拦截 |

9 份 Protel2 共 440 个物理端点。通过表示原理图断言、网表核对和构建状态符合预期。conflict 的接口角色争用尚未自动诊断，网表一致只证明读到了同样的接线。宿主编译包含空应用骨架，不代表目标固件可用或实板通过。

## 取样及复核

[清单](manifest.json) 逐项记录固定提交和目录。每个外部工程只保留原索引及 sch 下的图页与配置，原始字节已与上游归档比对。对应 MIT 声明在 native/LICENSE-*，f103 对应 yangwei251003，其余按作者标识命名。

[抽样记录](native/sampling.json) 保存两个 MIT 示例仓库 PinBridge 和 pinsync-eda-agent 中带 owner_uuid 的原生单页候选，按索引文件名中的平台标识归类。用 Python 3.12 的 random.Random(20261231)，按 STM32、ESP32、CH32、RP2040 顺序对各层 sorted(pool[平台]) 调用一次 choice。池容量分别为 5、7、1、1。后两层只有一个候选，结果仅适用于该有限样本池。multi 单独按规模和总线复杂度入选疑难层。热榜层仍缺至少 3 个可核对排名、来源与许可的工程。

Windows 嘉立创 EDA 专业版 4.1.148.7025a4ca 使用独立工程副本及 `open --mode offline --headless true --path <索引绝对路径>`。核对工程、唯一图页与当前文档，等图页就绪，调用 src/drivebridge/netlist.py 中的 EXPORT 脚本，按 UTF-8 原样保存结果。关闭本次后台会话后复核索引和图页散列。重导出须使用同版本同范围工程，先独立比对差异再决定是否更新清单中的 SHA-256。
