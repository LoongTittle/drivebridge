#ifndef DRIVEBRIDGE_SENSOR_H
#define DRIVEBRIDGE_SENSOR_H

#include <stdint.h>

enum result { SAMPLE_OK, BUS_ERROR, BAD_ID, BAD_CALIBRATION, SENSOR_BUSY, BAD_SAMPLE };

struct reading {
    int32_t temperature_centi_c;
    int32_t humidity_centi_pct;
    uint8_t address;
    unsigned attempts;
};

int bus_read(uint8_t address, uint8_t reg, uint8_t *data, unsigned size);
int bus_write(uint8_t address, uint8_t reg, uint8_t data);
void bus_recover(void);
void delay_ms(unsigned ms);
enum result sample(struct reading *out);

#endif
