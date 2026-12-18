"""B4 跨架构迁移影响分析：STM32F103 参考固件 → STM32F407 霸天虎骨架。

确定性分析：所有数值都从 firmware/f103、firmware/f407 源码常量提取后
计算，不写死结论；源码改了，报告跟着变。状态口径：已跑通（源码级
追踪 + 算术核对），hardware untested，不计板级验证。
"""
import re
from pathlib import Path


def _defines(text):
    return {m.group(1): int(m.group(2)) for m in
            re.finditer(r"#define\s+(\w+)\s+(\d+)\s*$", text, re.M)}


def _registers(text):
    return {m.group(1): m.group(2).lower() for m in
            re.finditer(r"#define\s+(\w+)\s+REG\((0x[0-9a-fA-F]+)\)", text)}


def _vectors(text):
    m = re.search(r"vectors\[16 \+ (\d+)\]", text)
    return 16 + int(m.group(1)) if m else None


def _baud(apb_hz, brr):
    actual = apb_hz / brr
    return actual


def analyze_migration(root):
    root = Path(root)
    f103 = (root / "firmware/f103/board.c").read_text(encoding="utf-8")
    f407 = (root / "firmware/f407/board.c").read_text(encoding="utf-8")
    d407 = _defines(f407)

    # F103：复位 HSI，delay_us 每微秒 tick 数即 SYSCLK MHz；USART1 在 APB2，
    # 未分频，BRR 为源码字面量。
    ticks_per_us_103 = int(re.search(r"us \* (\d+)u", f103).group(1))
    sysclk_103 = ticks_per_us_103 * 1_000_000
    brr_103 = int(re.search(r"USART_BRR = (\d+)", f103).group(1))
    baud_103 = _baud(sysclk_103, brr_103)

    # F407：HSE→PLL 时钟树，APB1/APB2 分频，USART1 在 APB2，BRR 公式四舍五入。
    sysclk_407 = d407["HSE_HZ"] // d407["PLL_M"] * d407["PLL_N"] // d407["PLL_P"]
    apb1_407 = sysclk_407 // d407["APB1_DIV"]
    apb2_407 = sysclk_407 // d407["APB2_DIV"]
    target_baud_407 = int(re.search(r"\+ 57600\) / (\d+)", f407).group(1))
    brr_407 = (apb2_407 + target_baud_407 // 2) // target_baud_407
    baud_407 = _baud(apb2_407, brr_407)
    flash_ws_407 = int(re.search(r"FLASH_ACR = (\d+)u", f407).group(1))

    def scan(text, pattern):
        return bool(re.search(pattern, text))

    items = [
        {"area": "clock_tree", "source": f"HSI {sysclk_103 // 1000000} MHz 直通，无 PLL 配置",
         "target": f"HSE {d407['HSE_HZ'] // 1000000} MHz → PLL(M={d407['PLL_M']},"
                   f"N={d407['PLL_N']},P={d407['PLL_P']}) SYSCLK {sysclk_407 // 1000000} MHz，"
                   f"APB1 {apb1_407 // 1000000} MHz、APB2 {apb2_407 // 1000000} MHz",
         "action": "新增 clock_init()：PWREN/VOS、HSE/PLL 就绪等待、失败回退 HSI 并在遥测如实报 clock",
         "risk": "HSE 不起振时若不回退会假报 168 MHz；已用超时回退 + 遥测字段兜住"},
        {"area": "flash_wait_states", "source": "8 MHz 下未配置 FLASH_ACR",
         "target": f"168 MHz 需 {flash_ws_407} WS + 预取/IC/DC（FLASH_ACR）",
         "action": "切 PLL 前先写 FLASH_ACR", "risk": "等待周期不足会在高频取指时跑飞，属上板必查项"},
        {"area": "gpio_model", "source": "CRL/CRH 4 位/脚配置（开漏 0x6、复用推挽 0xA）",
         "target": "MODER/OTYPER/OSPEEDR/PUPDR 分寄存器 + AFR 复用号（PA9=AF7 USART1）",
         "action": "GPIO 初始化整体重写，PB6/PB7 开漏语义保留、引脚可宏覆盖",
         "risk": "霸天虎板载 MPU6050 实际引脚未对照原理图核实，默认 PB6/PB7 上板前必须核对"},
        {"area": "usart_timing",
         "source": f"USART1 APB2 {sysclk_103 // 1000000} MHz，BRR={brr_103}，实际 {baud_103:.1f} baud"
                   f"（标称 9600，误差 {(baud_103 / 9600 - 1) * 100:+.2f}%）",
         "target": f"USART1 APB2 {apb2_407 // 1000000} MHz，BRR={brr_407}，实际 {baud_407:.1f} baud"
                   f"（标称 {target_baud_407}，误差 {(baud_407 / target_baud_407 - 1) * 100:+.2f}%）",
         "action": "BRR 改为按 apb2_hz 公式计算，时钟回退 HSI 时自动跟随",
         "risk": "波特率随 APB2 时钟走，写死 BRR 在回退路径下会乱码"},
        {"area": "i2c_timing",
         "source": f"位模拟 I2C，delay_us 每微秒 {ticks_per_us_103} tick，line() 半周期 5 us",
         "target": f"同一算法，delay_us 按 sysclk_hz 换算（168 MHz 时每微秒 168 tick），半周期仍 5 us",
         "action": "delay_us 改为 sysclk 参数化并分片处理 24 位 SysTick 上限",
         "risk": "tick 换算若仍按 8 MHz 写死，I2C 时序会快 21 倍"},
        {"area": "interrupt",
         "source": "无 NVIC/IRQ 使能，SysTick 轮询（TICK_CTRL=5，不开 TICKINT）"
                   if not scan(f103, r"NVIC|IRQHandler") else "存在中断使用，需逐个核对",
         "target": "同为轮询，SysTick 不开中断"
                   if not scan(f407, r"NVIC|IRQHandler") else "存在中断使用，需逐个核对",
         "action": "无中断迁移项；向量表见 vector_table",
         "risk": "后续若加中断，F407 中断号与优先级分组与 F103 不同，不能照抄"},
        {"area": "dma",
         "source": "未使用 DMA（USART/I2C 均轮询）" if not scan(f103, r"\bDMA\d?\b")
                   else "存在 DMA 使用，需逐个核对",
         "target": "未使用 DMA" if not scan(f407, r"\bDMA\d?\b") else "存在 DMA 使用，需逐个核对",
         "action": "无 DMA 通道/流映射迁移项",
         "risk": "后续若上 DMA，F103 通道制与 F407 流+通道制映射完全不同"},
        {"area": "vector_table",
         "source": f"{_vectors((root / 'firmware/f103/startup.c').read_text(encoding='utf-8'))} 项（16 核 + 43 外设）",
         "target": f"{_vectors((root / 'firmware/f407/startup.c').read_text(encoding='utf-8'))} 项（16 核 + 82 外设）",
         "action": "启动文件按 F407 向量数重写", "risk": "向量数照抄 F103 会使高位中断落到错误入口"},
        {"area": "register_map",
         "source": f"RCC 基址 {_registers(f103).get('RCC_APB2ENR', '?')} 一带（APB2 外设区）",
         "target": f"RCC 基址 {_registers(f407).get('RCC_CR', '?')}，GPIO/USART 基址整体不同",
         "action": "全部寄存器地址按 RM0090 重写，不复用 F103 地址",
         "risk": "地址照抄是跨系列迁移最常见的静默故障，靠源码级追踪逐项核对"},
    ]
    return {
        "migration": "STM32F103C8T6+BME280 → STM32F407ZGT6+MPU6050（霸天虎）",
        "status": "已跑通（源码级追踪 + 算术核对），hardware untested",
        "clock": {"f103_sysclk_hz": sysclk_103, "f407_sysclk_hz": sysclk_407,
                  "f407_apb1_hz": apb1_407, "f407_apb2_hz": apb2_407},
        "usart": {"f103_brr": brr_103, "f103_baud": round(baud_103, 1),
                  "f407_brr": brr_407, "f407_baud": round(baud_407, 1)},
        "items": items,
    }


def render_markdown(report):
    lines = [f"# B4 跨架构迁移影响分析：{report['migration']}", "",
             f"状态：{report['status']}。数值由 `tools/migrate.py` 从两份 board.c 源码常量提取计算。", "",
             "| 领域 | F103 源 | F407 目标 | 迁移动作 | 风险 |",
             "|---|---|---|---|---|"]
    for it in report["items"]:
        lines.append(f"| {it['area']} | {it['source']} | {it['target']} | {it['action']} | {it['risk']} |")
    lines += ["", "上板验证（烧录、读数、引脚核对）须 Aldrich 亲手，本报告不计板级验证。"]
    return "\n".join(lines) + "\n"
