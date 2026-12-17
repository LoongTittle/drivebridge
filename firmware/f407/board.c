/* 野火霸天虎 STM32F407ZGT6 参考板骨架（B3 在环联调 / B4 F103→F407 迁移）。
 * 状态：hardware untested——只做到交叉编译验证，烧录与上板读数须 Aldrich 亲手。
 * 板载 MPU6050 的实际 I2C 引脚尚未对照霸天虎原理图核实，默认 PB6/PB7
 * 可用 -DIMU_SCL_PIN/-DIMU_SDA_PIN 覆盖；上板前先核对接线再改默认值。
 * 寄存器口径：RM0090（RCC/GPIO/USART/FLASH）。 */
#include "imu.h"

#define HSE_HZ 25000000
#define PLL_M 25
#define PLL_N 336
#define PLL_P 2
#define PLL_Q 7
#define APB1_DIV 4
#define APB2_DIV 2
/* SYSCLK = 25/25*336/2 = 168 MHz；APB1 42 MHz、APB2 84 MHz、PLLQ 48 MHz。 */

#ifndef IMU_SCL_PIN
#define IMU_SCL_PIN 6
#endif
#ifndef IMU_SDA_PIN
#define IMU_SDA_PIN 7
#endif

#define REG(a) (*(volatile uint32_t *)(uintptr_t)(a))
#define RCC_CR       REG(0x40023800)
#define RCC_PLLCFGR  REG(0x40023804)
#define RCC_CFGR     REG(0x40023808)
#define RCC_AHB1ENR  REG(0x40023830)
#define RCC_APB1ENR  REG(0x40023840)
#define RCC_APB2ENR  REG(0x40023844)
#define FLASH_ACR    REG(0x40023c00)
#define PWR_CR       REG(0x40007000)
#define GPIOA_MODER  REG(0x40020000)
#define GPIOA_AFRH   REG(0x40020024)
#define GPIOB_MODER  REG(0x40020400)
#define GPIOB_OTYPER REG(0x40020404)
#define GPIOB_OSPEEDR REG(0x40020408)
#define GPIOB_PUPDR  REG(0x4002040c)
#define GPIOB_IDR    REG(0x40020410)
#define GPIOB_BSRR   REG(0x40020418)
#define USART_SR     REG(0x40011000)
#define USART_DR     REG(0x40011004)
#define USART_BRR    REG(0x40011008)
#define USART_CR1    REG(0x4001100c)
#define TICK_CTRL    REG(0xe000e010)
#define TICK_LOAD    REG(0xe000e014)
#define TICK_VALUE   REG(0xe000e018)
#define SCL (1u << IMU_SCL_PIN)
#define SDA (1u << IMU_SDA_PIN)

static uint32_t sysclk_hz = 16000000; /* 复位后 HSI 16 MHz，时钟树失败时保持 */
static uint32_t apb2_hz = 16000000;

static int wait_bit(volatile uint32_t *reg, uint32_t mask)
{
    for (unsigned i = 0; i < 1000000; ++i)
        if (*reg & mask) return 0;
    return -1;
}

/* HSE 25 MHz → PLL 168 MHz；任一步超时则留在 HSI 并返回 -1，
 * 遥测里如实报 clock 字段，不假装跑在 168 MHz。 */
static int clock_init(void)
{
    RCC_APB1ENR |= 1u << 28; /* PWREN */
    (void)RCC_APB1ENR;
    PWR_CR |= 1u << 14; /* VOS = 1，168 MHz 所需电压档 */
    RCC_CR |= 1u << 16; /* HSEON */
    if (wait_bit(&RCC_CR, 1u << 17)) return -1; /* HSERDY */
    FLASH_ACR = 5u | (1u << 8) | (1u << 9) | (1u << 10); /* 5 WS + 预取/IC/DC */
    RCC_PLLCFGR = (uint32_t)PLL_M | ((uint32_t)PLL_N << 6) |
                  ((uint32_t)(PLL_P / 2 - 1) << 16) | (1u << 22) |
                  ((uint32_t)PLL_Q << 24); /* PLLSRC = HSE */
    RCC_CFGR = (5u << 10) | (4u << 13); /* PPRE1=/4, PPRE2=/2, HPRE=/1 */
    RCC_CR |= 1u << 24; /* PLLON */
    if (wait_bit(&RCC_CR, 1u << 25)) return -1; /* PLLRDY */
    RCC_CFGR = (RCC_CFGR & ~3u) | 2u; /* SW = PLL */
    for (unsigned i = 0; i < 1000000; ++i)
        if (((RCC_CFGR >> 2) & 3u) == 2u) goto done;
    return -1;
done:
    sysclk_hz = HSE_HZ / PLL_M * PLL_N / PLL_P;
    apb2_hz = sysclk_hz / APB2_DIV;
    return 0;
}

static void delay_us(unsigned us)
{
    uint32_t ticks = us * (sysclk_hz / 1000000);
    while (ticks) {
        uint32_t chunk = ticks > 0xffffffu ? 0xffffffu : ticks;
        uint32_t start = TICK_VALUE;
        while (((start - TICK_VALUE) & 0xffffffu) < chunk) { }
        ticks -= chunk;
    }
}

void delay_ms(unsigned ms)
{
    while (ms--) delay_us(1000);
}

/* GPIO 开漏位模拟 I2C，算法与 firmware/f103/board.c 一致；
 * 内置上拉打开作兜底，板上若有外部上拉则并联无害。 */
static void line(unsigned pin, int release)
{
    GPIOB_BSRR = release ? pin : pin << 16;
    delay_us(5);
}

static int clock_high(void)
{
    line(SCL, 1);
    for (unsigned i = 0; i < 100; ++i) {
        if (GPIOB_IDR & SCL) {
            delay_us(5);
            return 0;
        }
        delay_us(5);
    }
    return -1;
}

static int start(void)
{
    line(SDA, 1);
    if (clock_high() || !(GPIOB_IDR & SDA)) return -1;
    line(SDA, 0);
    line(SCL, 0);
    return 0;
}

static int stop(void)
{
    line(SCL, 0);
    line(SDA, 0);
    int error = clock_high();
    line(SDA, 1);
    return error || !(GPIOB_IDR & SDA) ? -1 : 0;
}

void bus_recover(void)
{
    line(SDA, 1);
    for (unsigned i = 0; i < 9 && !(GPIOB_IDR & SDA); ++i) {
        line(SCL, 0);
        if (clock_high()) break;
    }
    (void)stop();
}

static int bit(int release)
{
    line(SDA, release);
    if (clock_high()) return -1;
    int value = !!(GPIOB_IDR & SDA);
    line(SCL, 0);
    return value;
}

static int send_byte(uint8_t value)
{
    for (unsigned mask = 128; mask; mask >>= 1) {
        int level = !!(value & mask);
        if (bit(level) != level) return -1;
    }
    return bit(1) == 0 ? 0 : -1;
}

int bus_read(uint8_t addr, uint8_t reg, uint8_t *data, unsigned size)
{
    if (start() || send_byte(addr << 1) || send_byte(reg) ||
        start() || send_byte((addr << 1) | 1)) goto fail;
    for (unsigned i = 0; i < size; ++i) {
        uint8_t value = 0;
        for (unsigned n = 0; n < 8; ++n) {
            int level = bit(1);
            if (level < 0) goto fail;
            value = (value << 1) | level;
        }
        int last = i + 1 == size;
        if (bit(last) != last) goto fail;
        data[i] = value;
    }
    return stop();
fail:
    (void)stop();
    return -1;
}

int bus_write(uint8_t addr, uint8_t reg, uint8_t value)
{
    int error = start() || send_byte(addr << 1) || send_byte(reg) || send_byte(value);
    int end = stop();
    return error || end ? -1 : 0;
}

static void serial(const char *s)
{
    while (*s) {
        unsigned limit = 100000;
        while (!(USART_SR & (1u << 7))) { /* TXE */
            if (--limit == 0) return;
        }
        USART_DR = (uint8_t)*s++;
    }
}

static void number(int32_t value)
{
    char buf[12];
    char *p = buf + sizeof buf;
    *--p = 0;
    uint32_t n = value < 0 ? 0u - (uint32_t)value : (uint32_t)value;
    do {
        *--p = '0' + n % 10;
        n /= 10;
    } while (n);
    if (value < 0) *--p = '-';
    serial(p);
}

static void pin_output_open_drain(unsigned pin)
{
    GPIOB_MODER = (GPIOB_MODER & ~(3u << (2 * pin))) | (1u << (2 * pin));
    GPIOB_OTYPER |= 1u << pin;
    GPIOB_OSPEEDR = (GPIOB_OSPEEDR & ~(3u << (2 * pin))) | (1u << (2 * pin));
    GPIOB_PUPDR = (GPIOB_PUPDR & ~(3u << (2 * pin))) | (1u << (2 * pin));
}

int main(void)
{
    int clock_ok = clock_init() == 0;
    TICK_LOAD = 0xffffff;
    TICK_VALUE = 0;
    TICK_CTRL = 5; /* 使能 + 处理器时钟，不开中断 */
    RCC_AHB1ENR |= (1u << 1) | (1u << 0); /* GPIOB, GPIOA */
    RCC_APB2ENR |= 1u << 4; /* USART1 */
    (void)RCC_APB2ENR;
    GPIOB_BSRR = SCL | SDA;
    pin_output_open_drain(IMU_SCL_PIN);
    pin_output_open_drain(IMU_SDA_PIN);
    GPIOA_MODER = (GPIOA_MODER & ~(3u << 18)) | (2u << 18); /* PA9 复用 */
    GPIOA_AFRH = (GPIOA_AFRH & ~(0xfu << 4)) | (7u << 4); /* AF7 = USART1 */
    USART_BRR = (apb2_hz + 57600) / 115200; /* 115200 8N1，四舍五入分频 */
    USART_CR1 = (1u << 13) | (1u << 3); /* UE | TE */
    delay_ms(20);
    for (unsigned seq = 0; ; seq = (seq + 1) & 65535u) {
        struct imu_reading data;
        enum imu_result status = imu_sample(&data);
        serial("{\"seq\":"); number(seq);
        serial(",\"clock\":\""); serial(clock_ok ? "hse168" : "hsi16");
        serial("\",\"status\":"); number(status);
        serial(",\"attempts\":"); number(data.attempts);
        if (status == IMU_OK) {
            serial(",\"address\":"); number(data.address);
            serial(",\"accel_mg\":[");
            number(data.accel_mg[0]); serial(",");
            number(data.accel_mg[1]); serial(",");
            number(data.accel_mg[2]); serial("]");
            serial(",\"gyro_mdps\":[");
            number(data.gyro_mdps[0]); serial(",");
            number(data.gyro_mdps[1]); serial(",");
            number(data.gyro_mdps[2]); serial("]");
            serial(",\"temperature_centi_c\":"); number(data.temperature_centi_c);
        }
        serial("}\r\n");
        delay_ms(1000);
    }
}
