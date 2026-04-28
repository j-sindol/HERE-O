#include "fire_detection.h"

static float s_threshold = FIRE_THRESHOLD_CELSIUS;

void fire_detection_init(float threshold)
{
    s_threshold = threshold;
}

bool fire_detection_check(float temperature, fire_detection_result_t *result)
{
    result->temperature = temperature;
    result->fire_detected = (temperature >= s_threshold);
    return result->fire_detected;
}
