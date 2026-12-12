/* Bosch BST-BME280-DS002 sections 4.2, 5 and appendix A.
 * Forced mode, 1x temperature/humidity, pressure disabled. */
#include "sensor.h"

static int signed_bits(unsigned value, unsigned width)
{
    int sign = 1 << (width - 1);
    return ((int)value ^ sign) - sign;
}

static unsigned le16(const uint8_t *p)
{
    return p[0] | ((unsigned)p[1] << 8);
}

static enum result compensate(const uint8_t *t, const uint8_t *h, unsigned h1,
                              const uint8_t *raw, struct reading *out)
{
    unsigned adc_t = ((unsigned)raw[0] << 12) | (raw[1] << 4) | (raw[2] >> 4);
    unsigned adc_h = (raw[3] << 8) | raw[4];
    if (adc_t == 0x80000 || adc_h == 0x8000)
        return BAD_SAMPLE;
    double t1 = le16(t);
    double t2 = signed_bits(le16(t + 2), 16);
    double t3 = signed_bits(le16(t + 4), 16);
    double delta = adc_t / 131072.0 - t1 / 8192.0;
    double fine = (adc_t / 16384.0 - t1 / 1024.0) * t2 + delta * delta * t3;
    double temp = fine / 5120.0;
    if (temp < -40.0 || temp > 85.0)
        return BAD_SAMPLE;

    double h2 = signed_bits(le16(h), 16);
    double h3 = h[2];
    double h4 = signed_bits((h[3] << 4) | (h[4] & 15), 12);
    double h5 = signed_bits((h[5] << 4) | (h[4] >> 4), 12);
    double h6 = signed_bits(h[6], 8);
    double offset = fine - 76800.0;
    double gain = h2 / 65536.0 * (1.0 + offset * h6 / 67108864.0 *
                                  (1.0 + offset * h3 / 67108864.0));
    double rh = (adc_h - h4 * 64.0 - h5 * offset / 16384.0) * gain;
    rh *= 1.0 - h1 * rh / 524288.0;
    if (rh < 0.0) rh = 0.0;
    if (rh > 100.0) rh = 100.0;
    out->temperature_centi_c = (int32_t)(temp * 100.0 + (temp < 0 ? -0.5 : 0.5));
    out->humidity_centi_pct = (int32_t)(rh * 100.0 + 0.5);
    return SAMPLE_OK;
}

static enum result wait_ready(uint8_t addr)
{
    for (unsigned i = 0; i < 20; ++i) {
        uint8_t status;
        if (bus_read(addr, 0xf3, &status, 1)) return BUS_ERROR;
        if (!(status & 0x09)) return SAMPLE_OK;
        delay_ms(1);
    }
    return SENSOR_BUSY;
}

static enum result measure(struct reading *out)
{
    uint8_t addr = out->address;
    uint8_t t[6], h[7], h1, raw[5];
    enum result state = wait_ready(addr);
    if (state != SAMPLE_OK) return state;
    if (bus_read(addr, 0x88, t, sizeof t) || bus_read(addr, 0xa1, &h1, 1) ||
        bus_read(addr, 0xe1, h, sizeof h)) return BUS_ERROR;
    if (!le16(t) || le16(t) == 65535 || !le16(h) || le16(h) == 65535)
        return BAD_CALIBRATION;
    /* ctrl_hum is latched by the following ctrl_meas write. */
    if (bus_write(addr, 0xf2, 1) || bus_write(addr, 0xf4, 0x21)) return BUS_ERROR;
    delay_ms(10);
    state = wait_ready(addr);
    if (state != SAMPLE_OK) return state;
    if (bus_read(addr, 0xfa, raw, sizeof raw)) return BUS_ERROR;
    return compensate(t, h, h1, raw, out);
}

enum result sample(struct reading *out)
{
    *out = (struct reading){0};
    enum result state = BUS_ERROR;
    for (unsigned attempt = 1; attempt <= 3; ++attempt) {
        out->attempts = attempt;
        state = BUS_ERROR;
        for (uint8_t addr = 0x76; addr <= 0x77; ++addr) {
            uint8_t id;
            if (bus_read(addr, 0xd0, &id, 1)) continue;
            if (id != 0x60) {
                state = BAD_ID;
                continue;
            }
            out->address = addr;
            state = measure(out);
            break;
        }
        if (state != BUS_ERROR && state != SENSOR_BUSY) return state;
        if (attempt < 3) {
            if (state == BUS_ERROR) bus_recover();
            delay_ms(5);
        }
    }
    return state;
}
