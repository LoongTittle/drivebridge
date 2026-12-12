/* STM32F103C8T6, reset HSI 8 MHz. RM0008 GPIO, RCC, USART, SysTick.
 * Single master, external pull-ups. GPIO open drain on PB6 / PB7. */
#include "sensor.h"

#define REG(a) (*(volatile uint32_t *)(uintptr_t)(a))
#define RCC_APB2ENR REG(0x40021018)
#define GPIOA_CRH   REG(0x40010804)
#define GPIOB_CRL   REG(0x40010c00)
#define GPIOB_IDR   REG(0x40010c08)
#define GPIOB_BSRR  REG(0x40010c10)
#define USART_SR    REG(0x40013800)
#define USART_DR    REG(0x40013804)
#define USART_BRR   REG(0x40013808)
#define USART_CR1   REG(0x4001380c)
#define TICK_CTRL   REG(0xe000e010)
#define TICK_LOAD   REG(0xe000e014)
#define TICK_VALUE  REG(0xe000e018)
#define SCL (1u << 6)
#define SDA (1u << 7)

static void delay_us(unsigned us)
{
    uint32_t start = TICK_VALUE;
    while (((start - TICK_VALUE) & 0xffffffu) < us * 8u) { }
}

void delay_ms(unsigned ms)
{
    while (ms--) delay_us(1000);
}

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
        while (!(USART_SR & (1u << 7))) {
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

int main(void)
{
    TICK_LOAD = 0xffffff;
    TICK_VALUE = 0;
    TICK_CTRL = 5;
    RCC_APB2ENR |= (1u << 14) | (1u << 3) | (1u << 2);
    (void)RCC_APB2ENR;
    GPIOB_BSRR = SCL | SDA;
    GPIOB_CRL = (GPIOB_CRL & 0x00ffffffu) | 0x66000000u;
    GPIOA_CRH = (GPIOA_CRH & ~0xf0u) | 0xa0u; /* PA9 USART1_TX */
    USART_BRR = 833; /* 9600 8N1 */
    USART_CR1 = (1u << 13) | (1u << 3);
    delay_ms(20);
    for (unsigned seq = 0; ; seq = (seq + 1) & 65535u) {
        struct reading data;
        enum result status = sample(&data);
        serial("{\"seq\":"); number(seq);
        serial(",\"status\":"); number(status);
        serial(",\"attempts\":"); number(data.attempts);
        if (status == SAMPLE_OK) {
            serial(",\"address\":"); number(data.address);
            serial(",\"temperature_centi_c\":"); number(data.temperature_centi_c);
            serial(",\"humidity_centi_pct\":"); number(data.humidity_centi_pct);
        }
        serial("}\r\n");
        delay_ms(1000);
    }
}
