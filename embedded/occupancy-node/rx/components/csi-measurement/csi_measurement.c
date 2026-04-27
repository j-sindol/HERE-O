#include "csi_measurement.h"

#include <stdio.h>
#include <string.h>

#include "esp_err.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_wifi.h"

#include "node_config.h"
#include "node_sync.h"

static const char *TAG = "csi_rx";
static csi_measurement_callback_t s_callback = NULL;

static void csi_cb(void *ctx, wifi_csi_info_t *data);

static void enable_csi(void)
{
    // Split CSI setup into explicit steps so the failing WiFi API is obvious in the boot log.
    wifi_csi_config_t csi_config = {
        .lltf_en = true,
        .htltf_en = true,
        .stbc_htltf2_en = true,
        .ltf_merge_en = true,
        .channel_filter_en = true,
        .manu_scale = false,
        .shift = 0,
        .dump_ack_en = false,
    };

    esp_err_t err = esp_wifi_set_csi_config(&csi_config);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_wifi_set_csi_config failed: %s", esp_err_to_name(err));
        ESP_ERROR_CHECK(err);
    }

    err = esp_wifi_set_csi_rx_cb(csi_cb, NULL);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_wifi_set_csi_rx_cb failed: %s", esp_err_to_name(err));
        ESP_ERROR_CHECK(err);
    }

    // CSI capture is tied to promiscuous reception on ESP32, so the callback may stay silent if this is skipped.
    err = esp_wifi_set_promiscuous(true);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_wifi_set_promiscuous(true) failed: %s", esp_err_to_name(err));
        ESP_ERROR_CHECK(err);
    }

    err = esp_wifi_set_csi(true);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "esp_wifi_set_csi(true) failed: %s", esp_err_to_name(err));
        ESP_ERROR_CHECK(err);
    }
}

static void log_iq_pairs(const int8_t *buf, int len)
{
    const occupancy_csi_debug_config_t *debug_config = node_config_get_csi_debug_config();
    if (debug_config->mode == OCCUPANCY_CSI_DEBUG_DISABLED || buf == NULL || len < 2) {
        return;
    }

    int total_pairs = len / 2;
    int pair_limit = total_pairs;
    if (debug_config->mode == OCCUPANCY_CSI_DEBUG_SAMPLE && debug_config->sample_pairs < (uint16_t)pair_limit) {
        pair_limit = (int)debug_config->sample_pairs;
    }

    char line[256];
    int cursor = snprintf(line, sizeof(line), "CSI I/Q pairs (%d/%d):", pair_limit, total_pairs);

    for (int i = 0; i < pair_limit; ++i) {
        int required = snprintf(
            line + cursor,
            sizeof(line) - (size_t)cursor,
            " (%d,%d)",
            buf[i * 2],
            buf[i * 2 + 1]
        );

        if (required < 0) {
            break;
        }

        if (required >= (int)(sizeof(line) - (size_t)cursor)) {
            ESP_LOGI(TAG, "%s", line);
            cursor = snprintf(line, sizeof(line), "CSI I/Q cont:");
            required = snprintf(
                line + cursor,
                sizeof(line) - (size_t)cursor,
                " (%d,%d)",
                buf[i * 2],
                buf[i * 2 + 1]
            );
            if (required < 0 || required >= (int)(sizeof(line) - (size_t)cursor)) {
                break;
            }
        }

        cursor += required;
    }

    ESP_LOGI(TAG, "%s", line);
}

static void csi_cb(void *ctx, wifi_csi_info_t *data)
{
    uint8_t expected_tx_mac[6] = {0};
    if (node_sync_get_tx_mac(expected_tx_mac)) {
        if (memcmp(data->mac, expected_tx_mac, sizeof(expected_tx_mac)) != 0) {
            return;
        }
    }

    csi_measurement_summary_t summary = {
        .rssi = data->rx_ctrl.rssi,
        // The latest TX seq is attached as a hint so RPi can loosely line up PING and CSI observations.
        .sequence_hint = node_sync_get_last_sequence(),
        .csi_len = data->len,
    };

    memcpy(summary.source_mac, data->mac, sizeof(summary.source_mac));

    ESP_LOGI(
        TAG,
        "CSI received: src=" MACSTR " len=%d rssi=%d seq_hint=%u",
        MAC2STR(summary.source_mac),
        summary.csi_len,
        summary.rssi,
        summary.sequence_hint
    );
    log_iq_pairs((const int8_t *)data->buf, data->len);

    if (s_callback != NULL) {
        s_callback(&summary);
    }
}

static void wifi_event_handler(void *arg, esp_event_base_t event_base, int32_t event_id, void *event_data)
{
    if (event_base != WIFI_EVENT) {
        return;
    }

    if (event_id == WIFI_EVENT_STA_START) {
        ESP_ERROR_CHECK(esp_wifi_connect());
    } else if (event_id == WIFI_EVENT_STA_CONNECTED) {
        const occupancy_radio_config_t *radio_config = node_config_get_radio_config();

        ESP_LOGI(TAG, "connected to AP, enabling CSI");
        if (radio_config->disable_power_save) {
            ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
        }

        // CSI callback is enabled only after the STA link is up, so samples match the target AP traffic.
        enable_csi();
    } else if (event_id == WIFI_EVENT_STA_DISCONNECTED) {
        ESP_LOGW(TAG, "disconnected from AP, retrying");
        ESP_ERROR_CHECK(esp_wifi_connect());
    }
}

esp_err_t csi_measurement_start(csi_measurement_callback_t callback)
{
    const occupancy_sta_config_t *sta_config = node_config_get_sta_config();
    s_callback = callback;

    // esp_netif/event loop are initialized once in app_main before this component starts.
    esp_netif_create_default_wifi_sta();

    wifi_init_config_t init_config = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init_config));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));

    wifi_config_t wifi_config = {
        .sta = {},
    };

    strncpy((char *)wifi_config.sta.ssid, sta_config->ssid, sizeof(wifi_config.sta.ssid));
    strncpy((char *)wifi_config.sta.password, sta_config->password, sizeof(wifi_config.sta.password));
    wifi_config.sta.scan_method = WIFI_ALL_CHANNEL_SCAN;
    wifi_config.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;

    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi_config));
    ESP_ERROR_CHECK(esp_wifi_start());

    ESP_LOGI(TAG, "connecting to AP: ssid=%s", sta_config->ssid);
    return ESP_OK;
}
