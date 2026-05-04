#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "mq2.h"
#include "ds18b20.h"
#include "fire_detection.h"
#include "event_uplink.h"

void app_main(void)
{
    event_uplink_init();
    mq2_init(MQ2_GAS_THRESHOLD);
    ds18b20_init(DS18B20_PIN);
    fire_detection_init(FIRE_THRESHOLD_CELSIUS);

    while (1) {
        mq2_result_t gas;
        mq2_read(&gas);
        printf("[GAS] raw=%d %s\n", gas.raw, gas.gas_detected ? "DETECTED" : "normal");

        float temp = 0.0f;
        ds18b20_err_t err = ds18b20_read_temp(&temp);
        if (err == DS18B20_OK) {
            printf("[TEMP] %.2f C\n", temp);
        } else {
            printf("[TEMP] read error %d\n", err);
        }

        fire_detection_result_t result;
        fire_detection_check(temp, gas.gas_detected, &result);
        event_uplink_report(&result);

        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}
