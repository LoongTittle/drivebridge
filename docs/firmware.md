# STM32F103C8T6 与 BME280 参考固件

视频中的野火霸天虎 V2 使用[独立的 40 Hz 固件](../firmware/f407-v2/)和[姿态监测上位机](../live/)。下文的 F103 参考流程与 V2 真机记录分开验收。

本案例回答三个可以独立检查的问题。两个器件的物理脚号是否相符？编译器能否产出有正确启动向量的镜像？传感器失联时，运行中的程序能否报告故障并恢复采样？

## 1. 生成镜像

Ubuntu 24.04 使用 Python 3、GNU GCC、Arm GNU Toolchain 和 Python 虚拟环境。在仓库根目录运行，所有输出目录须为新目录。

```sh
sudo apt-get install python3 python3-venv gcc gcc-arm-none-eabi libnewlib-dev
python3 tools/build.py tests/fixtures/RealDemo --firmware \
  --netlist tests/fixtures/netlists/expected.net -o build/target
arm-none-eabi-size build/target/firmware/sensor.elf
```

预期为 `pass_with_warnings`。RealDemo 只画了两根信号线，不能证明电源接线、外部上拉或串口连接。参考网表是合成测试输入。

| 路径 | 检查内容 |
| --- | --- |
| `build/target/netlist_diff.json` | 参考网表与解析结果匹配 4 个端点 |
| `build/target/generated/` | 通用模板输出，继续供语法检查与修复循环使用 |
| `build/target/firmware/` | 独立参考板源码、启动代码、链接脚本、sensor.elf、sensor.bin 和 sensor.map |
| `build/target/build.json` | BIN 的 SHA-256、占用、栈顶、复位入口和上板状态 |

`--firmware` 根据接线选择固定板级实现。仅支持单个 STM32F103C8T6、单个 BME280 和指定接线。额外外设不会自动进入参考镜像。通用模板修改不会传递到该镜像。只有报告中 firmware.status 为 pass 时才使用本次产物。

## 2. 无开发板复现

```sh
python3 tests/test_sensor.py
python3 -m venv .venv
.venv/bin/python -m pip install unicorn==2.1.4
.venv/bin/python tests/arm_replay.py build/target/firmware/sensor.bin
python3 tools/telemetry.py --recovery \
  --replay build/target/firmware/emulated.jsonl -o build/replay
```

第一层使用主机 GCC 和未定义行为检测，直接运行相同的 sensor.c。九组输入覆盖正常地址、另一地址、错误芯片 ID、永久失联、短时失联、持续忙、损坏的校准数据、无效原始值和负温度。

第二层从 BIN 的初始栈和复位向量启动 Thumb 代码。模拟器监听 PB6/PB7 输出，逐位返回地址响应、校准系数与测量数据，并收集 USART1 数据寄存器写入。第二个采样周期不应答，期望状态序列为 0、1、0、0、0，异常帧不得携带测量值。模拟器加速了 SysTick，未验证真实时序、电气特性、振荡器误差或绝对精度。

第三层只解析接收记录。没有 ARM 工具链也可用独立合成日志练习：

```sh
python3 tools/telemetry.py --recovery --replay tests/fixtures/recovery.jsonl -o build/trace
```

## 3. 板级复核

| 连接 | 参考配置 |
| --- | --- |
| SCL | PB6，LQFP48 第 42 脚 → BME280 SCK，第 4 脚 |
| SDA | PB7，LQFP48 第 43 脚 → BME280 SDI，第 3 脚 |
| 供电 | 3.3 V 逻辑，共地，SCL 和 SDA 各自上拉至 3.3 V，核对模块已有上拉 |
| 模式与地址 | CSB 接 VDDIO，SDO 接地或 VDDIO，依次探测 0x76、0x77 |
| 遥测 | PA9 输出至 3.3 V USB 转串口 RX，共地，9600 8N1 |

固件使用复位默认 8 MHz HSI、开漏 GPIO 模拟 I²C、单主机轮询。确认引脚未被其他器件占用。目标地址 0x08000000，前提是没有需要保留的引导程序。构建和验收命令均不会写入开发板。

在已运行该固件的 Linux 主机上，串口路径按实际设备替换：

```sh
python3 tools/telemetry.py --port /dev/ttyUSB0 --count 10 -o build/steady
python3 tools/telemetry.py --port /dev/ttyUSB0 --recovery --count 20 --timeout 45 -o build/recovery
```

采集会跳过打开串口时可能不完整的第一帧。稳态要求序号连续、地址稳定、温湿度在范围内，且没有错误帧。恢复验收需要先正常采样、再出现三次尝试均失败的总线失联帧，最后至少连续三帧有效。可通过受控 I²C 隔离夹具模拟失联，避免直接带电插拔器件。两种模式均保存 frames.jsonl 和 result.json。

温度和湿度单位分别为 0.01 °C、0.01 %RH。状态码 0 成功，1 总线错误，2 芯片 ID 错误，3 校准值无效，4 转换忙超时，5 采样无效。当前实现只测温湿度，未启用气压测量。

## 4. 参数依据

- [Bosch BME280 数据手册](https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bme280-ds002.pdf) 的补偿参数、寄存器表、封装图与附录公式。
- [STM32F103x8 数据手册](https://www.st.com/resource/en/datasheet/stm32f103c8.pdf) 的 LQFP48 引脚图与存储容量。
- [ST RM0008](https://www.st.com/resource/en/reference_manual/rm0008-stm32f101-stm32f102-stm32f103-stm32f105-and-stm32f107-advanced-armbased-32bit-mcus-stmicroelectronics.pdf) 的 RCC、GPIO 和 USART 寄存器。
