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
#include "role_control.h"
#include "wifi_frame_sync.h"

static const char *TAG = "csi_rx";
static csi_measurement_callback_t s_callback = NULL;
static esp_netif_t *s_sta_netif = NULL;
static bool s_wifi_started = false;
static bool s_debug_logging_enabled = false;

static void csi_cb(void *ctx, wifi_csi_info_t *data);
void csi_measurement_set_debug_logging(bool enabled);

static bool parse_mac_string_local(const char *text, uint8_t mac[6])
{
    unsigned int parts[6] = {0};
    if (text == NULL || mac == NULL) {
        return false;
    }

    if (sscanf(text, "%2x:%2x:%2x:%2x:%2x:%2x",
               &parts[0], &parts[1], &parts[2],
               &parts[3], &parts[4], &parts[5]) != 6) {
        return false;
    }

    for (int i = 0; i < 6; i++) {
        mac[i] = (uint8_t)parts[i];
    }
    return true;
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

    if (id == WIFI_EVENT_STA_START) {
        if (!s_wifi_started) {
            return;
        }
        esp_err_t err = role_control_request_wifi_reconnect("csi rx start", false);
        if (err != ESP_OK && err != ESP_ERR_WIFI_NOT_STARTED) {
            ESP_LOGE(TAG, "RX connect failed on start: %s", esp_err_to_name(err));
        }
    } else if (id == WIFI_EVENT_STA_CONNECTED) {
        role_control_mark_wifi_connected();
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
        if (!s_wifi_started) {
            return;
        }
        role_control_mark_wifi_disconnected();
        ESP_LOGW(TAG, "disconnected, retrying");
        wifi_frame_sync_reset();
        esp_err_t err = role_control_request_wifi_reconnect("csi rx disconnect", false);
        if (err != ESP_OK && err != ESP_ERR_WIFI_NOT_STARTED) {
            ESP_LOGE(TAG, "RX reconnect failed: %s", esp_err_to_name(err));
        }
    }
}

esp_err_t csi_measurement_start(csi_measurement_callback_t callback)
{
    const occupancy_sta_config_t *sta = node_config_get_sta_config();
    s_callback = callback;
    char ssid[OCCUPANCY_WIFI_SSID_MAX_LEN] = {0};
    char password[OCCUPANCY_WIFI_PASSWORD_MAX_LEN] = {0};
    char bssid[18] = {0};
    bool has_onboarding_wifi = role_control_get_onboarding_wifi(
        ssid, sizeof(ssid),
        password, sizeof(password),
        bssid, sizeof(bssid)
    );

    esp_err_t err = esp_netif_init();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }
    err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }

    if (s_sta_netif == NULL) {
        s_sta_netif = esp_netif_create_default_wifi_sta();
    }

    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    err = esp_wifi_init(&init);
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));

    wifi_config_t cfg = {.sta = {}};
    strncpy((char *)cfg.sta.ssid, has_onboarding_wifi ? ssid : sta->ssid, sizeof(cfg.sta.ssid));
    strncpy((char *)cfg.sta.password, has_onboarding_wifi ? password : sta->password, sizeof(cfg.sta.password));
    cfg.sta.scan_method         = WIFI_ALL_CHANNEL_SCAN;
    cfg.sta.threshold.authmode  = WIFI_AUTH_WPA2_PSK;
    if (has_onboarding_wifi) {
        uint8_t bssid_bytes[6] = {0};
        if (parse_mac_string_local(bssid, bssid_bytes)) {
            memcpy(cfg.sta.bssid, bssid_bytes, sizeof(cfg.sta.bssid));
            cfg.sta.bssid_set = 1;
        }
    }

    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &cfg));
    ESP_ERROR_CHECK(esp_wifi_start());
    s_wifi_started = true;

    ESP_LOGI(TAG, "connecting to AP: ssid=%s ch=%u", has_onboarding_wifi ? ssid : sta->ssid, sta->channel);
    return ESP_OK;
}

esp_err_t csi_measurement_stop(void)
{
    s_wifi_started = false;
    esp_wifi_set_csi(false);
    esp_wifi_set_promiscuous(false);
    esp_event_handler_unregister(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler);

    esp_wifi_stop();
    esp_wifi_deinit();

    if (s_sta_netif != NULL) {
        esp_netif_destroy(s_sta_netif);
        s_sta_netif = NULL;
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
