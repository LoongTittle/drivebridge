#include "sensor.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static enum { GOOD, SECOND, WRONG, LOST, TRANSIENT, BUSY, TRIM, INVALID, NEGATIVE } mode;
static unsigned recoveries, elapsed, writes, reads;

void delay_ms(unsigned ms) { elapsed += ms; }
void bus_recover(void) { ++recoveries; }

int bus_read(uint8_t addr, uint8_t reg, uint8_t *p, unsigned size)
{
    ++reads;
    if (mode == LOST || (mode == TRANSIENT && recoveries == 0) ||
        addr != (mode == SECOND ? 0x77 : 0x76)) return -1;
    switch (reg) {
    case 0xd0: assert(size == 1); *p = mode == WRONG ? 0x58 : 0x60; break;
    case 0xf3: assert(size == 1); *p = mode == BUSY ? 8 : 0; break;
    case 0x88:
        assert(size == 6);
        memcpy(p, (uint8_t[]){0x70,0x6b,0x43,0x67,0x18,0xfc}, size);
        if (mode == TRIM) memset(p, 0, size);
        break;
    case 0xa1: assert(size == 1); *p = 75; break;
    case 0xe1:
        assert(size == 7);
        memcpy(p, (uint8_t[]){0x6a,1,0,0x14,0x25,3,30}, size);
        break;
    case 0xfa:
        assert(size == 5 && writes == 2 && elapsed >= 10);
        memcpy(p, (uint8_t[]){0x7e,0xed,0,0x75,0x30}, size);
        if (mode == INVALID) { p[0] = 0x80; p[1] = 0; }
        if (mode == NEGATIVE) p[0] = 0x60;
        break;
    default: assert(0);
    }
    return 0;
}

int bus_write(uint8_t addr, uint8_t reg, uint8_t value)
{
    assert(addr == (mode == SECOND ? 0x77 : 0x76));
    if (writes++ == 0) assert(reg == 0xf2 && value == 1);
    else assert(reg == 0xf4 && value == 0x21);
    return 0;
}

int main(void)
{
    const enum result expected[] = {SAMPLE_OK,SAMPLE_OK,BAD_ID,BUS_ERROR,SAMPLE_OK,
                                    SENSOR_BUSY,BAD_CALIBRATION,BAD_SAMPLE,SAMPLE_OK};
    for (mode = GOOD; mode <= NEGATIVE; ++mode) {
        struct reading data;
        recoveries = elapsed = writes = reads = 0;
        enum result state = sample(&data);
        assert(state == expected[mode]);
        assert(data.attempts == (mode == LOST || mode == BUSY ? 3u : mode == TRANSIENT ? 2u : 1u));
        assert(recoveries == (mode == LOST ? 2u : mode == TRANSIENT ? 1u : 0u));
        assert(elapsed <= 70 && reads <= 63);
        if (state == SAMPLE_OK) {
            assert(data.address == (mode == SECOND ? 0x77 : 0x76));
            if (mode == NEGATIVE) assert(data.temperature_centi_c < 0);
            else assert(data.temperature_centi_c == 2508 && data.humidity_centi_pct == 5073);
        } else {
            assert(!data.temperature_centi_c && !data.humidity_centi_pct);
            if (mode != INVALID) assert(!writes);
        }
        printf("case=%d state=%d attempts=%u recoveries=%u simulated_delay_ms=%u\n",
               mode, state, data.attempts, recoveries, elapsed);
    }
    return 0;
}
