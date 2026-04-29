#include "csi_measurement.h"
#include "baseline_storage.h"
#include "wifi_frame_sync.h"
#include "data_uplink.h"
#include "role_control.h"
#include "role_manager.h"
#include "esp_err.h"
#include "nvs_flash.h"
#include "esp_netif.h"
#include "esp_event.h"

static void handle_csi_summary(const csi_measurement_summary_t *summary)
{
    uint8_t tx_mac[6] = {0};
    if (!role_control_has_sync()) {
        return;
    }

    role_control_get_current_tx_mac(tx_mac);
    data_sender_send_csi_summary(
        summary,
        tx_mac,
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

    // Global event-loop and netif setup must happen once before any Wi-Fi component starts.
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());

    wifi_frame_sync_reset();
    ESP_ERROR_CHECK(baseline_storage_init());

    // RX joins the TX AP, parses 802.11 headers from CSI packets, and forwards compact summaries upstream.
    ESP_ERROR_CHECK(data_sender_init());
    ESP_ERROR_CHECK(csi_measurement_start(handle_csi_summary));
    role_control_start(NODE_ROLE_RX);
}
