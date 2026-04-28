#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "ds18b20.h"
#include "fire_detection.h"
#include "event_uplink.h"

void app_main(void)
{
    ds18b20_init(DS18B20_PIN);
    fire_detection_init(FIRE_THRESHOLD_CELSIUS);
    event_uplink_init();

    while (1) {
        float temp;
        ds18b20_err_t err = ds18b20_read_temp(&temp);

        if (err == DS18B20_OK) {
            fire_detection_result_t result;
            fire_detection_check(temp, &result);
            event_uplink_report(&result);
        } else if (err == DS18B20_ERR_NO_DEVICE) {
            printf("[ERROR] DS18B20 not found\n");
        } else if (err == DS18B20_ERR_CRC) {
            printf("[ERROR] DS18B20 CRC mismatch, retrying\n");
        }

        vTaskDelay(pdMS_TO_TICKS(2000));
    }
}
