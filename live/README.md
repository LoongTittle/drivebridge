# 驱桥 Live · 野火霸天虎 V2

[固件](../firmware/f407-v2/) · [串口服务](live.py) · [姿态与曲线](dashboard.js) · [三维模型](board.js) · [回读记录](readback.txt)

## 无板回放

在仓库根目录用 Python 3.10+ 运行以下命令。首次运行请关闭其他占用 64699 端口的仪表盘。

```sh
python live/live.py --preview
```

浏览器会打开 [本机回放页](http://127.0.0.1:64699/?replay)。回放模式不打开串口。橙色回放标记对应 [1,200 帧真机数据](sample.json)，约 30 秒循环一次。使用支持 WebGL 的 Edge 或 Chrome。Three.js 0.160.1 随仓库提供，见 [MIT 许可](vendor/THREE-LICENSE)。

## 编译演示固件

安装带有 arm-none-eabi-gcc 和 arm-none-eabi-objcopy 的 ARM 工具链。在仓库根目录运行以下命令，只编译，不烧录。

```sh
python firmware/f407-v2/build.py
```

输出在 `build/f407-v2/`。仅适用于本次 STM32F407ZGT6 霸天虎 V2 接线。外部晶振 25 MHz，MPU6050 的 SCL/SDA 分别为 PB8/PB9，USART1 TX 为 PA9，115200 8N1。目标采样率 40 Hz。原版 [F407](../firmware/f407/) 的引脚和采样周期不同。

需要部署时请先确认型号、备份原程序，再用 STM32CubeProgrammer 经 ST-Link/SWD 将 `F407-Live.bin` 写入 0x08000000，校验后复位。写入将覆盖原程序。上位机只读串口，不负责下载固件。

## 真机监测

接入 J8 USB 转串口，关闭其他串口软件。在 Windows 下运行以下命令，替换实际 COM 号。

```sh
python -m pip install pyserial==3.5
python live/live.py COM6
```

也可双击“启动仪表盘.cmd”。不指定端口时优先使用 CH340 的 COM6，或唯一的 CH340。由回放服务切换到真机时，先按 Ctrl+C 停止旧服务，再以实时模式启动。服务仅绑定 127.0.0.1，页面关闭后约 90 秒自动退出。

- 平放约 2 秒完成静止校准，再轻轻倾斜。模型为示意图，相对航向会随陀螺积分漂移。
- 拖动改变观察角度，双击复位。可切换坐标轴、暂停、全屏、导出当前窗口的 CSV。点击“实时”回到串口数据。
- 2026-12-31 的 ST-Link 只读回读与当时编译的 2,460 字节一致。编译器版本可能影响二进制哈希。回读证明镜像一致，采样记录证明传感器数据链路运行。板级故障注入、硬实时和自动生成到上板的完整闭环仍待验证。
