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

static void log_network_config(node_role_t role)
{
    const occupancy_ap_config_t *ap = node_config_get_ap_config();
    const occupancy_sta_config_t *sta = node_config_get_sta_config();
    const occupancy_radio_config_t *radio = node_config_get_radio_config();

    ESP_LOGI(
        TAG,
        "config: role=%s radio_ch=%u ap_ssid=%s ap_ch=%u ap_password_set=%s sta_ssid=%s sta_ch=%u sta_password_set=%s",
        role_manager_role_name(role),
        radio->wifi_channel,
        ap->ssid,
        ap->channel,
        ap->password[0] != '\0' ? "yes" : "no",
        sta->ssid,
        sta->channel,
        sta->password[0] != '\0' ? "yes" : "no"
    );
}

static void handle_csi_summary(const csi_measurement_summary_t *summary)
{
    uint8_t tx_mac[6] = {0};
    if (!role_control_has_sync()) {
        return;
    }

    // tx_mac and unix_ms come from role_control (updated on each SWITCH_ROLE).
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

    node_role_t role = role_manager_get();
    node_role_t boot_override_role = NODE_ROLE_RX;
    if (role_control_consume_boot_role_override(&boot_override_role)) {
        role = boot_override_role;
        ESP_LOGI(TAG, "boot role override applied: %s", role_manager_role_name(role));
    }
    bool onboarded = role_control_is_onboarded();
    ESP_LOGI(TAG, "booting as %s", role_manager_role_name(role));
    ESP_LOGI(TAG, "onboarded=%s", onboarded ? "true" : "false");
    log_network_config(role);

    if (role == NODE_ROLE_TX) {
        // signal_transmitter_start owns its own netif + event loop + WiFi AP.
        // It does NOT start autonomous broadcasting — waits for SWITCH_ROLE.
        ESP_ERROR_CHECK(signal_transmitter_start());
    } else {
        ESP_ERROR_CHECK(esp_netif_init());
        ESP_ERROR_CHECK(esp_event_loop_create_default());

        if (onboarded) {
            wifi_frame_sync_reset();
            ESP_ERROR_CHECK(baseline_storage_init());
            ESP_ERROR_CHECK(data_sender_init());
            ESP_ERROR_CHECK(csi_measurement_start(handle_csi_summary));
        } else {
            ESP_ERROR_CHECK(role_control_start_discovery_network());
        }
    }

    // role_control binds the command socket and broadcasts HELLO with canonical MAC identity.
    // First HELLO is sent immediately; subsequent ones every 10 s.
    role_control_start(role);
    role_control_resume_pending_state();
}
