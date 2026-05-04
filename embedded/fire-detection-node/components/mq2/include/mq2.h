#pragma once

#include <stdbool.h>

#define MQ2_ADC_GPIO     2
#define MQ2_GAS_THRESHOLD 2000  /* raw ADC (0-4095) — tune after calibration */

typedef struct {
    int  raw;
    bool gas_detected;
} mq2_result_t;

void mq2_init(int threshold);
void mq2_read(mq2_result_t *result);
