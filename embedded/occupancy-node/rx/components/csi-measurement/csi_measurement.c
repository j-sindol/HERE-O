#include "csi_measurement.h"

#include <stdio.h>
#include <string.h>

#include "esp_err.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_wifi.h"

#include "node_config.h"
#include "role_control.h"
#include "wifi_runtime.h"
#include "wifi_frame_sync.h"

#if __has_include("secret.h")
#include "secret.h"
#endif

#ifndef OCCUPANCY_WIFI_HARD_ON
#define OCCUPANCY_WIFI_HARD_ON 0
#endif

#ifndef OCCUPANCY_WIFI_BSSID
#define OCCUPANCY_WIFI_BSSID ""
#endif

static const char *TAG = "csi_rx";
static csi_measurement_callback_t s_callback = NULL;
static bool s_debug_logging_enabled = false;
static bool s_event_handler_registered = false;

static void csi_cb(void *ctx, wifi_csi_info_t *data);
void csi_measurement_set_debug_logging(bool enabled);

static void build_sta_runtime_config(wifi_runtime_sta_config_t *config)
{
    const occupancy_sta_config_t *sta = node_config_get_sta_config();
    char ssid[OCCUPANCY_WIFI_SSID_MAX_LEN] = {0};
    char password[OCCUPANCY_WIFI_PASSWORD_MAX_LEN] = {0};
    char bssid[18] = {0};
    bool has_onboarding_wifi = role_control_get_onboarding_wifi(
        ssid, sizeof(ssid),
        password, sizeof(password),
        bssid, sizeof(bssid)
    );

    memset(config, 0, sizeof(*config));
    if (!OCCUPANCY_WIFI_HARD_ON && has_onboarding_wifi) {
        strncpy(config->ssid, ssid, sizeof(config->ssid) - 1);
        strncpy(config->password, password, sizeof(config->password) - 1);
        snprintf(config->bssid, sizeof(config->bssid), "%s", bssid);
        config->bssid_set = bssid[0] != '\0';
        return;
    }

    strncpy(config->ssid, sta->ssid, sizeof(config->ssid) - 1);
    strncpy(config->password, sta->password, sizeof(config->password) - 1);
    snprintf(config->bssid, sizeof(config->bssid), "%s", OCCUPANCY_WIFI_BSSID);
    config->bssid_set = OCCUPANCY_WIFI_BSSID[0] != '\0';
}

static bool get_canonical_mac(uint8_t mac[6])
{
    return esp_read_mac(mac, ESP_MAC_WIFI_STA) == ESP_OK;
}

static void enable_csi(void)
{
    wifi_csi_config_t csi_config = {
        .lltf_en           = true,
        .htltf_en          = true,
        .stbc_htltf2_en    = true,
        .ltf_merge_en      = true,
        .channel_filter_en = true,
        .manu_scale        = false,
        .shift             = 0,
        .dump_ack_en       = false,
    };

    esp_err_t err = esp_wifi_set_csi_config(&csi_config);
    ESP_LOGI(TAG, "esp_wifi_set_csi_config -> %s", esp_err_to_name(err));
    if (err != ESP_OK) {
        return;
    }

    err = esp_wifi_set_csi_rx_cb(csi_cb, NULL);
    ESP_LOGI(TAG, "esp_wifi_set_csi_rx_cb -> %s", esp_err_to_name(err));
    if (err != ESP_OK) {
        return;
    }

    // Promiscuous reception is required for CSI capture on ESP32.
    err = esp_wifi_set_promiscuous(true);
    ESP_LOGI(TAG, "esp_wifi_set_promiscuous(true) -> %s", esp_err_to_name(err));
    if (err != ESP_OK) {
        return;
    }

    err = esp_wifi_set_csi(true);
    ESP_LOGI(TAG, "esp_wifi_set_csi(true) -> %s", esp_err_to_name(err));
    if (err != ESP_OK) {
        return;
    }

    ESP_LOGI(TAG, "CSI enabled successfully");
}

static void log_iq_sample(const int8_t *buf, int len)
{
    if (!s_debug_logging_enabled) {
        return;
    }

    const occupancy_csi_debug_config_t *dbg = node_config_get_csi_debug_config();
    if (dbg->mode == OCCUPANCY_CSI_DEBUG_DISABLED || buf == NULL || len < 2) {
        return;
    }

    int total_pairs = len / 2;
    int limit = (dbg->mode == OCCUPANCY_CSI_DEBUG_SAMPLE)
                ? ((int)dbg->sample_pairs < total_pairs ? (int)dbg->sample_pairs : total_pairs)
                : total_pairs;

    char line[256];
    int cursor = snprintf(line, sizeof(line), "CSI I/Q (%d/%d):", limit, total_pairs);
    for (int i = 0; i < limit && cursor < (int)sizeof(line) - 16; i++) {
        cursor += snprintf(line + cursor, sizeof(line) - (size_t)cursor,
                           " (%d,%d)", buf[i * 2], buf[i * 2 + 1]);
    }
    ESP_LOGI(TAG, "%s", line);
}

static void csi_cb(void *ctx, wifi_csi_info_t *data)
{
    (void)ctx;

    wifi_frame_sync_frame_info_t frame_info = {0};
    if (data->hdr == NULL || !wifi_frame_sync_parse_header(data->hdr, data->rx_ctrl.sig_len, &frame_info)) {
        return;
    }

    if (!wifi_frame_sync_is_data_frame(&frame_info)) {
        return;
    }

    // Update expected transmitter from the most recent SWITCH_ROLE.
    // WPA2 infrastructure mode: TX ESP sends as STA, so addr2 = TX MAC (not AP BSSID).
    uint8_t current_tx_mac[6] = {0};
    static const uint8_t s_zero_mac[6] = {0};
    role_control_get_current_tx_mac(current_tx_mac);
    if (memcmp(current_tx_mac, s_zero_mac, 6) != 0) {
        wifi_frame_sync_set_expected_transmitter(current_tx_mac);
    }

    if (!wifi_frame_sync_is_expected_transmitter(frame_info.transmitter_mac)) {
        return;
    }

    // Burst signature check omitted: WPA2 encrypts the payload, so the
    // plaintext "HEREO_BURST_V1" marker is never visible in raw frame bytes.

    wifi_frame_sync_record_frame(&frame_info);

    csi_measurement_summary_t summary = {
        .rx_antenna_index = data->rx_ctrl.ant,
        // ESP32-S3 CSI capture is single-chain. The driver exposes which antenna
        // handled this frame (`ant`), but not a dynamic antenna-count field.
        .n_antennas      = 1,
        .rssi           = data->rx_ctrl.rssi,
        .noise_floor    = data->rx_ctrl.noise_floor,
        .sequence_number = frame_info.sequence_number,
        .csi_len        = (data->len < CSI_IQ_MAX_LEN) ? data->len : CSI_IQ_MAX_LEN,
    };
    if (!get_canonical_mac(summary.rx_mac)) {
        return;
    }
    memcpy(summary.tx_mac, frame_info.transmitter_mac, sizeof(summary.tx_mac));

    if (data->buf != NULL) {
        memcpy(summary.raw_csi, data->buf, (size_t)summary.csi_len);
    }

    if (s_debug_logging_enabled) {
        ESP_LOGI(TAG, "CSI: src=" MACSTR " len=%d rssi=%d noise_floor=%d seq=%u ant=%u n_ant=%u",
                 MAC2STR(summary.tx_mac), summary.csi_len, summary.rssi, summary.noise_floor,
                 summary.sequence_number, summary.rx_antenna_index, summary.n_antennas);
        log_iq_sample(summary.raw_csi, summary.csi_len);
    }

    if (s_callback != NULL) {
        s_callback(&summary);
    }
}

static void wifi_event_handler(void *arg, esp_event_base_t base, int32_t id, void *event_data)
{
    (void)arg;
    if (base != WIFI_EVENT) return;

    if (id == WIFI_EVENT_STA_CONNECTED) {
        wifi_event_sta_connected_t *ev = (wifi_event_sta_connected_t *)event_data;
        // Expected transmitter is set dynamically in csi_cb() from role_control_get_current_tx_mac().
        // Setting AP BSSID here was wrong for WPA2 infra mode: TX ESP addr2 = TX MAC, not AP BSSID.
        ESP_LOGI(TAG, "connected: bssid=" MACSTR " ch=%u", MAC2STR(ev->bssid), ev->channel);

        const occupancy_radio_config_t *radio = node_config_get_radio_config();
        if (radio->disable_power_save) {
            ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
        }
        enable_csi();
        role_control_send_ready_for_tx();
    } else if (id == WIFI_EVENT_STA_DISCONNECTED) {
        ESP_LOGW(TAG, "disconnected");
        wifi_frame_sync_reset();
    }
}

esp_err_t csi_measurement_start(csi_measurement_callback_t callback)
{
    s_callback = callback;
    wifi_runtime_sta_config_t config = {0};
    build_sta_runtime_config(&config);

    esp_err_t err = wifi_runtime_ensure_started(&config);
    if (err != ESP_OK) {
        s_callback = NULL;
        return err;
    }
    if (!s_event_handler_registered) {
        err = esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL);
        if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
            s_callback = NULL;
            return err;
        }
        s_event_handler_registered = true;
    }

    ESP_LOGI(
        TAG,
        "connecting to AP: ssid=%s ch=%u bssid=%s source=%s",
        config.ssid,
        node_config_get_sta_config()->channel,
        config.bssid,
        (!OCCUPANCY_WIFI_HARD_ON && role_control_is_onboarded()) ? "onboarding" : "secret.h"
    );
    if (wifi_runtime_is_connected()) {
        const occupancy_radio_config_t *radio = node_config_get_radio_config();
        if (radio->disable_power_save) {
            ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
        }
        enable_csi();
        role_control_send_ready_for_tx();
    }
    return ESP_OK;
}

esp_err_t csi_measurement_stop(void)
{
    esp_wifi_set_csi(false);
    esp_wifi_set_promiscuous(false);
    if (s_event_handler_registered) {
        esp_event_handler_unregister(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler);
        s_event_handler_registered = false;
    }

    s_callback = NULL;
    wifi_frame_sync_reset();
    ESP_LOGI(TAG, "RX runtime stopped");
    return ESP_OK;
}

void csi_measurement_set_debug_logging(bool enabled)
{
    s_debug_logging_enabled = enabled;
}
