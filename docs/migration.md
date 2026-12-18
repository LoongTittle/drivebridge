# B4 跨架构迁移影响分析：STM32F103C8T6+BME280 → STM32F407ZGT6+MPU6050（霸天虎）

状态：已跑通（源码级追踪 + 算术核对），hardware untested。数值由 `tools/migrate.py` 从两份 board.c 源码常量提取计算。

| 领域 | F103 源 | F407 目标 | 迁移动作 | 风险 |
|---|---|---|---|---|
| clock_tree | HSI 8 MHz 直通，无 PLL 配置 | HSE 25 MHz → PLL(M=25,N=336,P=2) SYSCLK 168 MHz，APB1 42 MHz、APB2 84 MHz | 新增 clock_init()：PWREN/VOS、HSE/PLL 就绪等待、失败回退 HSI 并在遥测如实报 clock | HSE 不起振时若不回退会假报 168 MHz；已用超时回退 + 遥测字段兜住 |
| flash_wait_states | 8 MHz 下未配置 FLASH_ACR | 168 MHz 需 5 WS + 预取/IC/DC（FLASH_ACR） | 切 PLL 前先写 FLASH_ACR | 等待周期不足会在高频取指时跑飞，属上板必查项 |
| gpio_model | CRL/CRH 4 位/脚配置（开漏 0x6、复用推挽 0xA） | MODER/OTYPER/OSPEEDR/PUPDR 分寄存器 + AFR 复用号（PA9=AF7 USART1） | GPIO 初始化整体重写，PB6/PB7 开漏语义保留、引脚可宏覆盖 | 霸天虎板载 MPU6050 实际引脚未对照原理图核实，默认 PB6/PB7 上板前必须核对 |
| usart_timing | USART1 APB2 8 MHz，BRR=833，实际 9603.8 baud（标称 9600，误差 +0.04%） | USART1 APB2 84 MHz，BRR=729，实际 115226.3 baud（标称 115200，误差 +0.02%） | BRR 改为按 apb2_hz 公式计算，时钟回退 HSI 时自动跟随 | 波特率随 APB2 时钟走，写死 BRR 在回退路径下会乱码 |
| i2c_timing | 位模拟 I2C，delay_us 每微秒 8 tick，line() 半周期 5 us | 同一算法，delay_us 按 sysclk_hz 换算（168 MHz 时每微秒 168 tick），半周期仍 5 us | delay_us 改为 sysclk 参数化并分片处理 24 位 SysTick 上限 | tick 换算若仍按 8 MHz 写死，I2C 时序会快 21 倍 |
| interrupt | 无 NVIC/IRQ 使能，SysTick 轮询（TICK_CTRL=5，不开 TICKINT） | 同为轮询，SysTick 不开中断 | 无中断迁移项；向量表见 vector_table | 后续若加中断，F407 中断号与优先级分组与 F103 不同，不能照抄 |
| dma | 未使用 DMA（USART/I2C 均轮询） | 未使用 DMA | 无 DMA 通道/流映射迁移项 | 后续若上 DMA，F103 通道制与 F407 流+通道制映射完全不同 |
| vector_table | 59 项（16 核 + 43 外设） | 98 项（16 核 + 82 外设） | 启动文件按 F407 向量数重写 | 向量数照抄 F103 会使高位中断落到错误入口 |
| register_map | RCC 基址 0x40021018 一带（APB2 外设区） | RCC 基址 0x40023800，GPIO/USART 基址整体不同 | 全部寄存器地址按 RM0090 重写，不复用 F103 地址 | 地址照抄是跨系列迁移最常见的静默故障，靠源码级追踪逐项核对 |

上板验证（烧录、读数、引脚核对）须 Aldrich 亲手，本报告不计板级验证。
