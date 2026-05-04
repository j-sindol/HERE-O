#include "fire_detection.h"

static float s_threshold = FIRE_THRESHOLD_CELSIUS;

void fire_detection_init(float threshold)
{
    s_threshold = threshold;
}

bool fire_detection_check(float temperature, bool gas_detected, fire_detection_result_t *result)
{
    result->temperature   = temperature;
    result->gas_detected  = gas_detected;
    result->fire_detected = (temperature >= s_threshold) || gas_detected;
    return result->fire_detected;
}
