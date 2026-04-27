#include "event_uplink.h"
#include <stdio.h>

void event_uplink_init(void)
{
    /* 향후 WiFi 초기화, MQTT 클라이언트 설정 */
}

void event_uplink_report(const fire_detection_result_t *result)
{
    printf("[TEMP] %.2f C\n", result->temperature);
    if (result->fire_detected) {
        printf("[ALERT] FIRE DETECTED\n");
    }
}
