/* B5 总线抗干扰用例：对真实 sensor.c 做确定性故障注入。
 * 模拟 MMIO/总线模型，非板级验证；干扰模型：SDA 卡死、NACK 突发、
 * 固定种子伪随机 NACK + 读数据位翻转。断言有界终止与恢复不变量。 */
#include "sensor.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static unsigned recoveries, elapsed, writes, reads;
static int stuck;            /* SDA 卡死：bus_recover 前全部事务失败 */
static unsigned nack_burst;  /* 还剩多少次事务被 NACK */
static unsigned rng_state;   /* 0 = 关闭随机干扰 */
static unsigned nack_pct, flip_pct;

void delay_ms(unsigned ms) { elapsed += ms; }
void bus_recover(void) { ++recoveries; stuck = 0; }

static unsigned rng(void)
{
    rng_state = rng_state * 1664525u + 1013904223u;
    return rng_state >> 16;
}

static int interfered(void)
{
    if (stuck) return 1;
    if (nack_burst) { --nack_burst; return 1; }
    if (rng_state && rng() % 100 < nack_pct) return 1;
    return 0;
}

int bus_read(uint8_t addr, uint8_t reg, uint8_t *p, unsigned size)
{
    ++reads;
    if (interfered() || addr != 0x76) return -1;
    switch (reg) {
    case 0xd0: *p = 0x60; break;
    case 0xf3: *p = 0; break;
    case 0x88: memcpy(p, (uint8_t[]){0x70,0x6b,0x43,0x67,0x18,0xfc}, size); break;
    case 0xa1: *p = 75; break;
    case 0xe1: memcpy(p, (uint8_t[]){0x6a,1,0,0x14,0x25,3,30}, size); break;
    case 0xfa: memcpy(p, (uint8_t[]){0x7e,0xed,0,0x75,0x30}, size); break;
    default: assert(0);
    }
    if (rng_state && rng() % 100 < flip_pct)
        p[rng() % size] ^= (uint8_t)(1u << (rng() % 8));
    return 0;
}

int bus_write(uint8_t addr, uint8_t reg, uint8_t value)
{
    (void)reg; (void)value;
    ++writes;
    if (interfered() || addr != 0x76) return -1;
    return 0;
}

static void reset(void)
{
    recoveries = elapsed = writes = reads = 0;
    stuck = 0; nack_burst = 0; rng_state = 0; nack_pct = flip_pct = 0;
}

/* 全场景不变量：重试有界、恢复有界、事务与延时有界（不会挂死），
 * 成功读数必在传感器量程内，失败不携带测量值。 */
static enum result run(struct reading *data)
{
    enum result state = sample(data);
    assert(data->attempts >= 1 && data->attempts <= 3);
    assert(recoveries <= 2);
    assert(reads <= 150 && elapsed <= 200);
    if (state == SAMPLE_OK) {
        assert(data->temperature_centi_c >= -4000 && data->temperature_centi_c <= 8500);
        assert(data->humidity_centi_pct >= 0 && data->humidity_centi_pct <= 10000);
    } else {
        assert(!data->temperature_centi_c && !data->humidity_centi_pct);
    }
    return state;
}

int main(void)
{
    struct reading data;

    /* 1. SDA 卡死：首轮全失败，bus_recover（9 时钟释放）后恢复精确读数 */
    reset(); stuck = 1;
    assert(run(&data) == SAMPLE_OK);
    assert(data.attempts == 2 && recoveries == 1);
    assert(data.temperature_centi_c == 2508 && data.humidity_centi_pct == 5073);
    printf("stuck_sda: recovered attempt=%u recoveries=%u\n", data.attempts, recoveries);

    /* 2. NACK 突发扫掠：突发长度 1..12，无论成败必须有界终止 */
    for (unsigned burst = 1; burst <= 12; ++burst) {
        reset(); nack_burst = burst;
        enum result state = run(&data);
        printf("nack_burst=%u state=%d attempts=%u reads=%u delay_ms=%u\n",
               burst, state, data.attempts, reads, elapsed);
    }

    /* 3. 固定种子随机干扰 200 轮：25% NACK + 10% 位翻转。
     * BME280 无 CRC，位翻转可能产生量程内的错误读数——如实计数，
     * 这是协议层已知局限，不假装能检出。 */
    unsigned ok_exact = 0, ok_wrong = 0, failed = 0;
    for (unsigned seed = 1; seed <= 200; ++seed) {
        reset(); rng_state = seed * 2654435761u; nack_pct = 25; flip_pct = 10;
        if (run(&data) == SAMPLE_OK) {
            if (data.temperature_centi_c == 2508 && data.humidity_centi_pct == 5073)
                ++ok_exact;
            else
                ++ok_wrong;
        } else ++failed;
    }
    printf("random_interference: runs=200 ok_exact=%u ok_wrong_in_range=%u failed_bounded=%u\n",
           ok_exact, ok_wrong, failed);
    assert(ok_exact + ok_wrong + failed == 200);
    assert(ok_exact > 0);
    return 0;
}
