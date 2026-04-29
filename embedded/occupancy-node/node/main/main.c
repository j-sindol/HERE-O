#include "role_manager.h"
#include "role_control.h"
#include "signal_transmitter.h"
#include "csi_measurement.h"
#include "baseline_storage.h"
#include "data_uplink.h"
#include "wifi_frame_sync.h"
#include "node_config.h"
#include "esp_err.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_event.h"
#include "nvs_flash.h"

static const char *TAG = "main";

static void handle_csi_summary(const csi_measurement_summary_t *summary)
{
    if (!role_control_has_sync()) {
        return;
    }

    // tx_esp_num and unix_ms come from role_control (updated on each SWITCH_ROLE).
    data_sender_send_csi_summary(
        summary,
        role_control_get_current_tx_esp_num(),
        role_control_get_unix_ms()
    );
}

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
    initialize_nvs();

    node_role_t role = role_manager_get();
    ESP_LOGI(TAG, "booting as %s (esp_num=%u)",
             role_manager_role_name(role),
             node_config_get_node_identity()->esp_num);

    if (role == NODE_ROLE_TX) {
        // signal_transmitter_start owns its own netif + event loop + WiFi AP.
        // It does NOT start autonomous broadcasting — waits for SWITCH_ROLE.
        ESP_ERROR_CHECK(signal_transmitter_start());
    } else {
        ESP_ERROR_CHECK(esp_netif_init());
        ESP_ERROR_CHECK(esp_event_loop_create_default());

        wifi_frame_sync_reset();
        ESP_ERROR_CHECK(baseline_storage_init());
        ESP_ERROR_CHECK(data_sender_init());
        ESP_ERROR_CHECK(csi_measurement_start(handle_csi_summary));
    }

    // role_control binds the command socket and unicasts HELLO to the RPi.
    // First HELLO is sent immediately; subsequent ones every 10 s.
    role_control_start(role);
    role_control_resume_pending_state();
}
