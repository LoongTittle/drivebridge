/* B5 硬实时用例：对真实 sensor.c 做虚拟时间最坏路径枚举。
 * 时间模型（源自 firmware/f103/board.c，非板级实测）：
 *   bit = line(SDA)5 + clock_high(5+5) + line(SCL,0)5 = 20 us；
 *   byte = 9 bit = 180 us；start/stop 各 25 us；
 *   read(size) = 2*start + 3 byte + size byte + stop = 75 + 180*(3+size) us；
 *   write = start + 3 byte + stop = 590 us；
 *   clock_high 拉伸超时 = 100*5 = 500 us 后事务中止；
 *   bus_recover 名义 200 us，SCL 被拉死时 9 时钟各等满超时约 4700 us。
 * delay_ms 按名义值计入。主循环采样节拍为 sample() 后 delay_ms(1000)，
 * 故给 sample() 定 200 ms 截止预算（节拍的 20%），断言所有最坏路径不超。 */
#include "sensor.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

#define DEADLINE_US 200000u

static unsigned long virtual_us, delay_total_ms, recoveries;
static enum { NOMINAL, BUSY_FIRST, BUSY_AFTER_TRIGGER, ALL_NACK,
              LATE_NACK, STRETCH_TIMEOUT } scenario;
static int triggered;

void delay_ms(unsigned ms) { delay_total_ms += ms; virtual_us += (unsigned long)ms * 1000; }

void bus_recover(void)
{
    ++recoveries;
    virtual_us += scenario == STRETCH_TIMEOUT ? 4700 : 200;
}

int bus_read(uint8_t addr, uint8_t reg, uint8_t *p, unsigned size)
{
    virtual_us += 75 + 180ul * (3 + size);
    if (scenario == STRETCH_TIMEOUT) { virtual_us += 500; return -1; }
    if (scenario == ALL_NACK || addr != 0x76) return -1;
    if (scenario == LATE_NACK && reg == 0xfa) return -1;
    switch (reg) {
    /* 每轮探测时传感器已恢复、转换时又挂住，才是最坏时延形态 */
    case 0xd0: *p = 0x60; triggered = 0; break;
    case 0xf3:
        *p = (scenario == BUSY_FIRST ||
              (scenario == BUSY_AFTER_TRIGGER && triggered)) ? 0x09 : 0;
        break;
    case 0x88: memcpy(p, (uint8_t[]){0x70,0x6b,0x43,0x67,0x18,0xfc}, size); break;
    case 0xa1: *p = 75; break;
    case 0xe1: memcpy(p, (uint8_t[]){0x6a,1,0,0x14,0x25,3,30}, size); break;
    case 0xfa: memcpy(p, (uint8_t[]){0x7e,0xed,0,0x75,0x30}, size); break;
    default: assert(0);
    }
    return 0;
}

int bus_write(uint8_t addr, uint8_t reg, uint8_t value)
{
    (void)value;
    virtual_us += 590;
    if (scenario == STRETCH_TIMEOUT) { virtual_us += 500; return -1; }
    if (scenario == ALL_NACK || addr != 0x76) return -1;
    if (reg == 0xf4) triggered = 1;
    return 0;
}

static unsigned long run(const char *name, enum result want_state,
                         unsigned want_attempts, unsigned want_delay_ms)
{
    virtual_us = delay_total_ms = recoveries = 0;
    triggered = 0;
    struct reading data;
    enum result state = sample(&data);
    printf("%-20s state=%d attempts=%u delay_ms=%lu virtual_us=%lu recoveries=%lu\n",
           name, state, data.attempts, delay_total_ms, virtual_us, recoveries);
    fflush(stdout);
    assert(state == want_state);
    assert(data.attempts == want_attempts);
    assert(delay_total_ms == want_delay_ms);
    assert(virtual_us <= DEADLINE_US);
    return virtual_us;
}

int main(void)
{
    unsigned long worst = 0, t;

    scenario = NOMINAL;            /* 仅转换等待 10 ms */
    t = run("nominal", SAMPLE_OK, 1, 10); if (t > worst) worst = t;
    scenario = BUSY_FIRST;         /* 每轮 wait_ready 20 轮询满额：3*20+2*5 */
    t = run("busy_first", SENSOR_BUSY, 3, 70); if (t > worst) worst = t;
    scenario = BUSY_AFTER_TRIGGER; /* 最坏：每轮 10+20，3 轮 + 2*5 间隔 */
    t = run("busy_after_trigger", SENSOR_BUSY, 3, 100); if (t > worst) worst = t;
    scenario = ALL_NACK;           /* 双地址全 NACK，仅重试间隔 2*5 */
    t = run("all_nack", BUS_ERROR, 3, 10); if (t > worst) worst = t;
    scenario = LATE_NACK;          /* 每轮走到最后读数才失败：3*10+2*5 */
    t = run("late_nack", BUS_ERROR, 3, 40); if (t > worst) worst = t;
    scenario = STRETCH_TIMEOUT;    /* SCL 拉死：每事务 500 us 超时中止，仍有界 */
    t = run("stretch_timeout", BUS_ERROR, 3, 10); if (t > worst) worst = t;

    printf("worst_virtual_us=%lu deadline_us=%u margin_pct=%lu\n",
           worst, DEADLINE_US, (DEADLINE_US - worst) * 100 / DEADLINE_US);
    assert(worst <= DEADLINE_US);
    return 0;
}
