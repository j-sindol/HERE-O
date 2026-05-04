#pragma once

#include <stdbool.h>

#define FIRE_THRESHOLD_CELSIUS 30.0f

typedef struct {
    float temperature;
    bool  gas_detected;
    bool  fire_detected;
} fire_detection_result_t;

void fire_detection_init(float threshold);
bool fire_detection_check(float temperature, bool gas_detected, fire_detection_result_t *result);
