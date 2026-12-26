/* B5 故障自恢复用例：对真实 sensor.c 做跨采样周期的器件级故障注入。
 * 模拟总线模型，非板级验证。与总线抗干扰用例的区别：那里是单次
 * sample() 内的瞬态干扰，这里是器件整周期掉线/错 ID/坏校准/忙卡死，
 * 断言故障期每周期有界失败且不携带脏数据、故障消除后下一周期
 * 无需重启即恢复精确读数。 */
#include "sensor.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

enum mode { MODE_OK, MODE_ABSENT, MODE_WRONG_ID, MODE_BAD_CAL, MODE_BUSY };

static enum mode mode;
static uint8_t present_addr; /* 器件实际应答地址 0x76/0x77 */
static unsigned recoveries, elapsed, reads, writes;

void delay_ms(unsigned ms) { elapsed += ms; }
void bus_recover(void) { ++recoveries; }

int bus_read(uint8_t addr, uint8_t reg, uint8_t *p, unsigned size)
{
    ++reads;
    if (mode == MODE_ABSENT || addr != present_addr) return -1;
    switch (reg) {
    case 0xd0: *p = (mode == MODE_WRONG_ID) ? 0x58 : 0x60; break;
    case 0xf3: *p = (mode == MODE_BUSY) ? 0x09 : 0; break;
    case 0x88:
        if (mode == MODE_BAD_CAL) memset(p, 0, size);
        else memcpy(p, (uint8_t[]){0x70,0x6b,0x43,0x67,0x18,0xfc}, size);
        break;
    case 0xa1: *p = 75; break;
    case 0xe1: memcpy(p, (uint8_t[]){0x6a,1,0,0x14,0x25,3,30}, size); break;
    case 0xfa: memcpy(p, (uint8_t[]){0x7e,0xed,0,0x75,0x30}, size); break;
    default: assert(0);
    }
    return 0;
}

int bus_write(uint8_t addr, uint8_t reg, uint8_t value)
{
    (void)reg; (void)value;
    ++writes;
    if (mode == MODE_ABSENT || addr != present_addr) return -1;
    return 0;
}

static void reset(void)
{
    mode = MODE_OK; present_addr = 0x76;
    recoveries = elapsed = reads = writes = 0;
}

/* 单周期不变量：重试/事务/延时有界；失败不携带测量值。 */
static enum result cycle(struct reading *data)
{
    unsigned reads0 = reads, elapsed0 = elapsed;
    enum result state = sample(data);
    assert(data->attempts >= 1 && data->attempts <= 3);
    assert(reads - reads0 <= 150 && elapsed - elapsed0 <= 200);
    if (state != SAMPLE_OK)
        assert(!data->temperature_centi_c && !data->humidity_centi_pct);
    return state;
}

static void assert_exact(const struct reading *data)
{
    assert(data->temperature_centi_c == 2508);
    assert(data->humidity_centi_pct == 5073);
}

int main(void)
{
    struct reading data;

    /* 1. 掉线 5 个周期后器件回来：故障期 BUS_ERROR，恢复周期
     *    首试即精确读数（无残留状态需清）。 */
    reset(); mode = MODE_ABSENT;
    for (unsigned i = 0; i < 5; ++i) assert(cycle(&data) == BUS_ERROR);
    mode = MODE_OK;
    assert(cycle(&data) == SAMPLE_OK && data.attempts == 1);
    assert_exact(&data);
    printf("outage_5_cycles: recovered_next_cycle attempts=%u recoveries=%u\n",
           data.attempts, recoveries);

    /* 2. 器件重启后地址迁移 0x76→0x77（SDO 电平变化）：
     *    下一周期自动在新地址找到并精确读数。 */
    reset();
    assert(cycle(&data) == SAMPLE_OK && data.address == 0x76);
    present_addr = 0x77;
    assert(cycle(&data) == SAMPLE_OK && data.address == 0x77);
    assert_exact(&data);
    printf("address_migration: 0x76->0x77 rediscovered\n");

    /* 3. 错 ID（同总线挂了别的器件）3 个周期：BAD_ID 立即返回
     *    不空转重试；换回正确器件后恢复。 */
    reset(); mode = MODE_WRONG_ID;
    for (unsigned i = 0; i < 3; ++i) {
        assert(cycle(&data) == BAD_ID);
        assert(data.attempts == 1);
    }
    mode = MODE_OK;
    assert(cycle(&data) == SAMPLE_OK);
    assert_exact(&data);
    printf("wrong_id_3_cycles: BAD_ID bounded, recovered\n");

    /* 4. 校准寄存器读出全零（器件未就绪/被复位）：BAD_CALIBRATION
     *    不产出伪读数；校准恢复后精确读数。 */
    reset(); mode = MODE_BAD_CAL;
    assert(cycle(&data) == BAD_CALIBRATION);
    mode = MODE_OK;
    assert(cycle(&data) == SAMPLE_OK);
    assert_exact(&data);
    printf("bad_calibration: rejected, recovered\n");

    /* 5. 忙状态卡死 2 个周期：SENSOR_BUSY 有界等待不挂死；
     *    状态位清除后恢复。 */
    reset(); mode = MODE_BUSY;
    for (unsigned i = 0; i < 2; ++i) assert(cycle(&data) == SENSOR_BUSY);
    mode = MODE_OK;
    assert(cycle(&data) == SAMPLE_OK);
    assert_exact(&data);
    printf("busy_stuck_2_cycles: bounded wait, recovered\n");

    /* 6. 持续掉线 100 个周期：每周期都必须有界终止，
     *    累计延时有界（不会越等越久或挂死）。 */
    reset(); mode = MODE_ABSENT;
    for (unsigned i = 0; i < 100; ++i) assert(cycle(&data) == BUS_ERROR);
    assert(elapsed <= 100 * 200);
    mode = MODE_OK;
    assert(cycle(&data) == SAMPLE_OK);
    assert_exact(&data);
    printf("persistent_outage_100_cycles: total_delay_ms=%u, recovered\n", elapsed);
    return 0;
}
