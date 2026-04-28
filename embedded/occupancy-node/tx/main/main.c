#include "signal_transmitter.h"
#include "role_control.h"
#include "role_manager.h"
#include "esp_err.h"
#include "nvs_flash.h"

static void initialize_nvs(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }

    ESP_ERROR_CHECK(err);
}

void app_main(void)
{
    // NVS is initialized once at boot because the Wi-Fi stack depends on it for calibration and credentials.
    initialize_nvs();
    ESP_ERROR_CHECK(signal_transmitter_start());
    role_control_start(NODE_ROLE_TX);
    role_control_resume_pending_state();
}
