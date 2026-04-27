#pragma once

#include <stdbool.h>

#define FIRE_THRESHOLD_CELSIUS 50.0f

typedef struct {
    float temperature;
    bool fire_detected;
} fire_detection_result_t;

void fire_detection_init(float threshold);
bool fire_detection_check(float temperature, fire_detection_result_t *result);
