#pragma once

#include <stdint.h>
#include "driver/gpio.h"

#define DS18B20_PIN GPIO_NUM_4

typedef enum {
    DS18B20_OK = 0,
    DS18B20_ERR_NO_DEVICE,
    DS18B20_ERR_CRC,
} ds18b20_err_t;

ds18b20_err_t ds18b20_init(gpio_num_t pin);
ds18b20_err_t ds18b20_read_temp(float *out_celsius);
void ds18b20_diag_long_pulse(int ms_low, int ms_high);
