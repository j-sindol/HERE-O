#include <stdio.h>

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
static node_role_t s_runtime_role = NODE_ROLE_RX;
static bool s_runtime_rx_onboarded_mode = false;
static bool s_runtime_active = false;

static esp_err_t log_runtime_error(const char *context, esp_err_t err)
{
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "%s failed: %s", context, esp_err_to_name(err));
    }
    return err;
}

static const char *current_esp_num_label(void)
{
    static char buf[16];
    uint32_t esp_num = 0;
    if (role_control_get_esp_num(&esp_num)) {
        snprintf(buf, sizeof(buf), "%lu", (unsigned long)esp_num);
        return buf;
    }

    return "N/A";
}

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

    role_control_get_current_tx_mac(tx_mac);
    data_sender_send_csi_summary(
        summary,
        tx_mac,
        role_control_get_unix_ms()
    );
}

static esp_err_t start_rx_runtime(bool onboarded)
{
    s_runtime_rx_onboarded_mode = onboarded;
    if (onboarded) {
        wifi_frame_sync_reset();
        esp_err_t err = baseline_storage_init();
        if (err != ESP_OK) {
            return log_runtime_error("baseline_storage_init", err);
        }
        err = data_sender_init();
        if (err != ESP_OK) {
            return log_runtime_error("data_sender_init", err);
        }
        err = csi_measurement_start(handle_csi_summary);
        if (err == ESP_OK) {
            s_runtime_active = true;
        } else {
            log_runtime_error("csi_measurement_start", err);
        }
        return err;
    }

    esp_err_t err = role_control_start_discovery_network();
    if (err == ESP_OK) {
        s_runtime_active = true;
    } else {
        log_runtime_error("role_control_start_discovery_network", err);
    }
    return err;
}

static esp_err_t stop_rx_runtime(bool onboarded)
{
    (void)onboarded;
    if (s_runtime_rx_onboarded_mode) {
        esp_err_t err = data_sender_deinit();
        if (err != ESP_OK) {
            return log_runtime_error("data_sender_deinit", err);
        }
        err = csi_measurement_stop();
        if (err == ESP_OK) {
            s_runtime_active = false;
        } else {
            log_runtime_error("csi_measurement_stop", err);
        }
        return err;
    }

    esp_err_t err = role_control_stop_discovery_network();
    if (err == ESP_OK) {
        s_runtime_active = false;
    } else {
        log_runtime_error("role_control_stop_discovery_network", err);
    }
    return err;
}

static esp_err_t stop_current_runtime(void)
{
    if (!s_runtime_active) {
        return ESP_OK;
    }

    if (s_runtime_role == NODE_ROLE_TX) {
        esp_err_t err = signal_transmitter_stop();
        if (err == ESP_OK) {
            s_runtime_active = false;
        }
        return err;
    }

    return stop_rx_runtime(role_control_is_onboarded());
}

static esp_err_t apply_runtime_role(node_role_t new_role)
{
    bool onboarded = role_control_is_onboarded();

    if (s_runtime_role == new_role && s_runtime_active) {
        return ESP_OK;
    }

    if (s_runtime_active) {
        if (s_runtime_role == NODE_ROLE_TX) {
            esp_err_t err = signal_transmitter_stop();
            if (err != ESP_OK) {
                return log_runtime_error("signal_transmitter_stop", err);
            }
            s_runtime_active = false;
        } else {
            esp_err_t err = stop_rx_runtime(onboarded);
            if (err != ESP_OK) {
                return err;
            }
        }
    }

    if (new_role == NODE_ROLE_TX) {
        esp_err_t err = signal_transmitter_start();
        if (err != ESP_OK) {
            return log_runtime_error("signal_transmitter_start", err);
        }
        s_runtime_active = true;
    } else {
        esp_err_t err = start_rx_runtime(onboarded);
        if (err != ESP_OK) {
            return err;
        }
    }

    s_runtime_role = new_role;
    ESP_LOGI(TAG, "runtime role switched to %s esp_num=%s",
             role_manager_role_name(new_role),
             current_esp_num_label());
    return ESP_OK;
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
    ESP_ERROR_CHECK(esp_netif_init());

    esp_err_t loop_err = esp_event_loop_create_default();
    if (loop_err != ESP_OK && loop_err != ESP_ERR_INVALID_STATE) {
        ESP_ERROR_CHECK(loop_err);
    }

    node_role_t role = role_manager_get();
    node_role_t boot_override_role = NODE_ROLE_RX;
    if (role_control_consume_boot_role_override(&boot_override_role)) {
        role = boot_override_role;
        ESP_LOGI(TAG, "boot role override applied: %s esp_num=%s",
                 role_manager_role_name(role),
                 current_esp_num_label());
    }

    bool onboarded = role_control_is_onboarded();
    ESP_LOGI(TAG, "booting as %s esp_num=%s",
             role_manager_role_name(role),
             current_esp_num_label());
    ESP_LOGI(TAG, "onboarded=%s", onboarded ? "true" : "false");
    log_network_config(role);

    s_runtime_role = role;
    if (role == NODE_ROLE_TX) {
        esp_err_t err = signal_transmitter_start();
        if (err != ESP_OK) {
            ESP_LOGE(TAG, "boot TX runtime start failed: %s", esp_err_to_name(err));
            s_runtime_role = NODE_ROLE_RX;
            err = start_rx_runtime(onboarded);
            if (err != ESP_OK) {
                ESP_LOGE(TAG, "boot RX fallback start failed: %s", esp_err_to_name(err));
            }
        } else {
            s_runtime_active = true;
        }
    } else {
        esp_err_t err = start_rx_runtime(onboarded);
        if (err != ESP_OK) {
            ESP_LOGE(TAG, "boot RX runtime start failed: %s", esp_err_to_name(err));
        }
    }

    role_control_set_role_change_callback(apply_runtime_role);
    role_control_set_stop_callback(stop_current_runtime);
    role_control_set_scan_active_callback(signal_transmitter_set_scan_active);
    role_control_start(role);
    role_control_resume_pending_state();
}
