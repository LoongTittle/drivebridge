#ifndef DRIVEBRIDGE_IMU_H
#define DRIVEBRIDGE_IMU_H

#include <stdint.h>

/* MPU6050 参考驱动：总线抽象与 firmware/f103/sensor.h 同构，
 * 板级层（board.c）提供 bus_read/bus_write/bus_recover/delay_ms。 */
enum imu_result { IMU_OK, IMU_BUS_ERROR, IMU_BAD_ID, IMU_BAD_SAMPLE };

struct imu_reading {
    int32_t accel_mg[3];     /* ±2 g 量程，16384 LSB/g */
    int32_t gyro_mdps[3];    /* ±250 °/s 量程，131 LSB/(°/s) */
    int32_t temperature_centi_c;
    uint8_t address;         /* 0x68 或 0x69（AD0 电平决定） */
    unsigned attempts;
};

int bus_read(uint8_t address, uint8_t reg, uint8_t *data, unsigned size);
int bus_write(uint8_t address, uint8_t reg, uint8_t data);
void bus_recover(void);
void delay_ms(unsigned ms);
enum imu_result imu_sample(struct imu_reading *out);

#endif
