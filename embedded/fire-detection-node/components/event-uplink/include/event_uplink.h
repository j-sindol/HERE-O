#pragma once

#include "fire_detection.h"

void event_uplink_init(void);
void event_uplink_report(const fire_detection_result_t *result);
