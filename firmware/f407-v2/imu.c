/* InvenSense MPU-6000/6050 Register Map and Descriptions (RM-MPU-6000A):
 * WHO_AM_I 0x75 返回 0x68；PWR_MGMT_1 0x6B 上电默认睡眠；
 * ACCEL_XOUT_H 0x3B 起 14 字节 = 加速度 6 + 温度 2 + 陀螺 6。
 * 温度换算 raw/340 + 36.53 °C（数据手册公式）。 */
#include "imu.h"

static int32_t be16(const uint8_t *p)
{
    return (int32_t)(int16_t)(((unsigned)p[0] << 8) | p[1]);
}

static enum imu_result measure(struct imu_reading *out)
{
    uint8_t addr = out->address;
    uint8_t raw[14];
    static uint8_t active;
    uint8_t power;
    if (active != addr || bus_read(addr, 0x6b, &power, 1) || power != 0) {
        active = 0;
        /* 唤醒（清 SLEEP）、量程固定 ±2 g / ±250 °/s，与换算常数绑定。 */
        if (bus_write(addr, 0x6b, 0x00) || bus_write(addr, 0x1b, 0x00) ||
            bus_write(addr, 0x1c, 0x00) || bus_write(addr, 0x1a, 0x04))
            return IMU_BUS_ERROR;
        delay_ms(100);
        active = addr;
    }
    if (bus_read(addr, 0x3b, raw, sizeof raw)) {
        active = 0;
        return IMU_BUS_ERROR;
    }
    for (int i = 0; i < 3; ++i) {
        out->accel_mg[i] = be16(raw + 2 * i) * 1000 / 16384;
        out->gyro_mdps[i] = be16(raw + 8 + 2 * i) * 1000 / 131;
    }
    out->temperature_centi_c = be16(raw + 6) * 100 / 340 + 3653;
    if (out->temperature_centi_c < -4000 || out->temperature_centi_c > 8500)
        return IMU_BAD_SAMPLE;
    return IMU_OK;
}

enum imu_result imu_sample(struct imu_reading *out)
{
    *out = (struct imu_reading){0};
    enum imu_result state = IMU_BUS_ERROR;
    for (unsigned attempt = 1; attempt <= 3; ++attempt) {
        out->attempts = attempt;
        state = IMU_BUS_ERROR;
        for (uint8_t addr = 0x68; addr <= 0x69; ++addr) {
            uint8_t id;
            if (bus_read(addr, 0x75, &id, 1)) continue;
            if (id != 0x68) {
                state = IMU_BAD_ID;
                continue;
            }
            out->address = addr;
            state = measure(out);
            break;
        }
        if (state != IMU_BUS_ERROR) return state;
        if (attempt < 3) {
            bus_recover();
            delay_ms(5);
        }
    }
    return state;
}
