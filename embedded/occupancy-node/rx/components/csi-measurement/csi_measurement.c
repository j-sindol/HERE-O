#include "csi_measurement.h"

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "esp_err.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "node_config.h"
#include "role_control.h"
#include "wifi_frame_sync.h"

static const char *TAG = "csi_rx";
#define CSI_SUMMARY_SAMPLE_MOD 5U
#define CSI_EXACT_TX_SAMPLE_MOD 1U
#define CSI_BSSID_FALLBACK_SAMPLE_MOD CSI_SUMMARY_SAMPLE_MOD
#define CSI_STORE_BSSID_FALLBACK 0
#define CSI_DEBUG_LOG_INITIAL_FRAMES 3U
#define CSI_DEBUG_LOG_EVERY_N_FRAMES 256U
#define CSI_RAMP_CHECK_BYTES 16U
#define CSI_RAMP_LOG_BYTES 32U
#define CSI_DIAG_LOG_INTERVAL_US (5LL * 1000LL * 1000LL)
#define CSI_READY_GUARD_MS 500U
#define CSI_READY_NOTIFY_STACK_BYTES 2048
#define IEEE80211_FC_TODS 0x0100U
#define IEEE80211_FC_FROMDS 0x0200U

typedef enum {
    CSI_SOURCE_MATCH_NONE = 0,
    CSI_SOURCE_MATCH_TX_MAC,
    CSI_SOURCE_MATCH_BSSID,
} csi_source_match_t;

typedef struct {
    uint32_t callback_total;
    uint32_t header_parse_fail;
    uint32_t not_data_frame;
    uint32_t source_mismatch_drop;
    uint32_t exact_tx_hit;
    uint32_t bssid_fallback_hit;
    uint32_t exact_tx_sample_drop;
    uint32_t bssid_fallback_sample_drop;
    uint32_t exact_tx_ramp_drop;
    uint32_t bssid_fallback_ramp_drop;
    uint32_t exact_tx_passed;
    uint32_t bssid_fallback_passed;
    uint32_t bssid_fallback_suppressed;
    uint32_t callback_passed;
} csi_diag_counters_t;

static csi_measurement_callback_t s_callback = NULL;
static esp_netif_t *s_sta_netif = NULL;
static bool s_wifi_started = false;
static uint32_t s_csi_debug_frame_count = 0;
static uint32_t s_csi_ramp_drop_count = 0;
static uint32_t s_exact_tx_ramp_log_count = 0;
static uint32_t s_bssid_fallback_ramp_log_count = 0;
static csi_diag_counters_t s_csi_diag = {0};
static int64_t s_last_csi_diag_log_us = 0;
static uint8_t s_connected_bssid[6] = {0};
static bool s_has_connected_bssid = false;
static volatile bool s_csi_ready = false;
static volatile bool s_ready_notify_task_scheduled = false;

static void csi_cb(void *ctx, wifi_csi_info_t *data);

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

bool csi_measurement_is_ready(void)
{
    return s_csi_ready;
}

static void csi_ready_notify_task(void *pv)
{
    (void)pv;
    vTaskDelay(pdMS_TO_TICKS(CSI_READY_GUARD_MS));
    if (s_csi_ready) {
        role_control_send_pending_ready_for_tx();
    }
    s_ready_notify_task_scheduled = false;
    vTaskDelete(NULL);
}

static void schedule_csi_ready_notification(void)
{
    if (s_ready_notify_task_scheduled) {
        return;
    }

    s_ready_notify_task_scheduled = true;
    BaseType_t ok = xTaskCreate(
        csi_ready_notify_task,
        "csi_ready",
        CSI_READY_NOTIFY_STACK_BYTES,
        NULL,
        4,
        NULL
    );
    if (ok != pdPASS) {
        s_ready_notify_task_scheduled = false;
        ESP_LOGW(TAG, "failed to create CSI-ready notify task; sending pending READY immediately");
        role_control_send_pending_ready_for_tx();
    }
}

static void enable_csi(void)
{
    s_csi_ready = false;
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

    s_csi_ready = true;
    ESP_LOGI(TAG, "CSI enabled successfully; READY_FOR_TX guard=%lu ms", (unsigned long)CSI_READY_GUARD_MS);
    schedule_csi_ready_notification();
}

static void log_iq_sample(const int8_t *buf, int len)
{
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

static bool should_log_csi_debug(void)
{
    const occupancy_csi_debug_config_t *dbg = node_config_get_csi_debug_config();
    if (dbg->mode == OCCUPANCY_CSI_DEBUG_DISABLED) {
        return false;
    }

    uint32_t count = ++s_csi_debug_frame_count;
    return count <= CSI_DEBUG_LOG_INITIAL_FRAMES ||
           (count % CSI_DEBUG_LOG_EVERY_N_FRAMES) == 0;
}

static const char *source_match_name(csi_source_match_t source_match)
{
    switch (source_match) {
    case CSI_SOURCE_MATCH_TX_MAC:
        return "exact_tx";
    case CSI_SOURCE_MATCH_BSSID:
        return "bssid";
    case CSI_SOURCE_MATCH_NONE:
    default:
        return "none";
    }
}

static void log_raw_csi_prefix(const char *label, csi_source_match_t source_match, const int8_t *buf, int len)
{
    if (buf == NULL || len <= 0) {
        return;
    }

    int limit = len < (int)CSI_RAMP_LOG_BYTES ? len : (int)CSI_RAMP_LOG_BYTES;
    char line[320];
    int cursor = snprintf(line, sizeof(line), "%s source=%s bytes(%d/%d):",
                          label,
                          source_match_name(source_match),
                          limit,
                          len);
    for (int i = 0; i < limit && cursor < (int)sizeof(line) - 8; i++) {
        cursor += snprintf(line + cursor, sizeof(line) - (size_t)cursor,
                           " %d", buf[i]);
    }
    ESP_LOGW(TAG, "%s", line);
}

static void log_csi_rx_metadata(
    const wifi_csi_info_t *data,
    const wifi_frame_sync_frame_info_t *frame_info,
    csi_source_match_t source_match
)
{
    if (data == NULL || frame_info == NULL) {
        return;
    }

    ESP_LOGW(
        TAG,
        "CSI meta source=%s rx_state=%u first_invalid=%d len=%u payload_len=%u rx_seq=%u "
        "rssi=%d rate=%u sig=%u mcs=%u cwb=%u stbc=%u agg=%u sgi=%u fec=%u noise=%d ch=%u sec=%u ant=%u "
        "fc=0x%04x tods=%u fromds=%u addr1=" MACSTR " addr2=" MACSTR " addr3=" MACSTR " csi_mac=" MACSTR " dmac=" MACSTR,
        source_match_name(source_match),
        (unsigned)data->rx_ctrl.rx_state,
        data->first_word_invalid ? 1 : 0,
        (unsigned)data->len,
        (unsigned)data->payload_len,
        (unsigned)data->rx_seq,
        data->rx_ctrl.rssi,
        (unsigned)data->rx_ctrl.rate,
        (unsigned)data->rx_ctrl.sig_mode,
        (unsigned)data->rx_ctrl.mcs,
        (unsigned)data->rx_ctrl.cwb,
        (unsigned)data->rx_ctrl.stbc,
        (unsigned)data->rx_ctrl.aggregation,
        (unsigned)data->rx_ctrl.sgi,
        (unsigned)data->rx_ctrl.fec_coding,
        data->rx_ctrl.noise_floor,
        (unsigned)data->rx_ctrl.channel,
        (unsigned)data->rx_ctrl.secondary_channel,
        (unsigned)data->rx_ctrl.ant,
        frame_info->frame_control,
        (frame_info->frame_control & IEEE80211_FC_TODS) ? 1U : 0U,
        (frame_info->frame_control & IEEE80211_FC_FROMDS) ? 1U : 0U,
        MAC2STR(frame_info->addr1),
        MAC2STR(frame_info->transmitter_mac),
        MAC2STR(frame_info->addr3),
        MAC2STR(data->mac),
        MAC2STR(data->dmac)
    );
}

static bool is_monotonic_ramp_csi(const int8_t *buf, int len)
{
    if (buf == NULL || len < (int)CSI_RAMP_CHECK_BYTES) {
        return false;
    }

    for (int i = 0; i < (int)CSI_RAMP_CHECK_BYTES; i++) {
        if (buf[i] != (int8_t)i) {
            return false;
        }
    }
    return true;
}

static bool mac_is_zero(const uint8_t mac[6])
{
    static const uint8_t zero_mac[6] = {0};
    return mac == NULL || memcmp(mac, zero_mac, sizeof(zero_mac)) == 0;
}

static bool mac_equals(const uint8_t lhs[6], const uint8_t rhs[6])
{
    return lhs != NULL && rhs != NULL && memcmp(lhs, rhs, 6) == 0;
}

static void maybe_log_csi_diag(void)
{
    int64_t now_us = esp_timer_get_time();
    if (s_last_csi_diag_log_us != 0 &&
        now_us - s_last_csi_diag_log_us < CSI_DIAG_LOG_INTERVAL_US) {
        return;
    }

    if (s_last_csi_diag_log_us == 0) {
        s_last_csi_diag_log_us = now_us;
        return;
    }

    ESP_LOGI(
        TAG,
        "CSI diag: cb=%lu hdr_fail=%lu not_data=%lu src_drop=%lu exact(hit=%lu sample=%lu ramp=%lu pass=%lu) bssid(hit=%lu sample=%lu ramp=%lu pass=%lu suppress=%lu) cb_pass=%lu",
        (unsigned long)s_csi_diag.callback_total,
        (unsigned long)s_csi_diag.header_parse_fail,
        (unsigned long)s_csi_diag.not_data_frame,
        (unsigned long)s_csi_diag.source_mismatch_drop,
        (unsigned long)s_csi_diag.exact_tx_hit,
        (unsigned long)s_csi_diag.exact_tx_sample_drop,
        (unsigned long)s_csi_diag.exact_tx_ramp_drop,
        (unsigned long)s_csi_diag.exact_tx_passed,
        (unsigned long)s_csi_diag.bssid_fallback_hit,
        (unsigned long)s_csi_diag.bssid_fallback_sample_drop,
        (unsigned long)s_csi_diag.bssid_fallback_ramp_drop,
        (unsigned long)s_csi_diag.bssid_fallback_passed,
        (unsigned long)s_csi_diag.bssid_fallback_suppressed,
        (unsigned long)s_csi_diag.callback_passed
    );
    memset(&s_csi_diag, 0, sizeof(s_csi_diag));
    s_last_csi_diag_log_us = now_us;
}

static uint32_t sample_mod_for_source(csi_source_match_t source_match)
{
    return source_match == CSI_SOURCE_MATCH_TX_MAC
        ? CSI_EXACT_TX_SAMPLE_MOD
        : CSI_BSSID_FALLBACK_SAMPLE_MOD;
}

static void record_sample_drop_for_source(csi_source_match_t source_match)
{
    if (source_match == CSI_SOURCE_MATCH_TX_MAC) {
        s_csi_diag.exact_tx_sample_drop++;
    } else if (source_match == CSI_SOURCE_MATCH_BSSID) {
        s_csi_diag.bssid_fallback_sample_drop++;
    }
}

static uint32_t record_ramp_drop_for_source(csi_source_match_t source_match)
{
    if (source_match == CSI_SOURCE_MATCH_TX_MAC) {
        s_csi_diag.exact_tx_ramp_drop++;
        return ++s_exact_tx_ramp_log_count;
    } else if (source_match == CSI_SOURCE_MATCH_BSSID) {
        s_csi_diag.bssid_fallback_ramp_drop++;
        return ++s_bssid_fallback_ramp_log_count;
    }
    return 0;
}

static void record_pass_for_source(csi_source_match_t source_match)
{
    if (source_match == CSI_SOURCE_MATCH_TX_MAC) {
        s_csi_diag.exact_tx_passed++;
    } else if (source_match == CSI_SOURCE_MATCH_BSSID) {
        s_csi_diag.bssid_fallback_passed++;
    }
}

static csi_source_match_t classify_csi_source(const uint8_t transmitter_mac[6], const uint8_t current_tx_mac[6])
{
    if (transmitter_mac == NULL) {
        return CSI_SOURCE_MATCH_NONE;
    }

    if (!mac_is_zero(current_tx_mac) && mac_equals(transmitter_mac, current_tx_mac)) {
        return CSI_SOURCE_MATCH_TX_MAC;
    }

    // In WPA2 infrastructure mode, TX data can be relayed over the air by the AP.
    // Accepting the connected BSSID keeps CSI capture alive while the payload is
    // still labeled with current_tx_mac by role_control.
    if (s_has_connected_bssid && mac_equals(transmitter_mac, s_connected_bssid)) {
        return CSI_SOURCE_MATCH_BSSID;
    }

    return CSI_SOURCE_MATCH_NONE;
}

static void csi_cb(void *ctx, wifi_csi_info_t *data)
{
    (void)ctx;
    s_csi_diag.callback_total++;

    wifi_frame_sync_frame_info_t frame_info = {0};
    if (data == NULL || data->hdr == NULL ||
        !wifi_frame_sync_parse_header(data->hdr, data->rx_ctrl.sig_len, &frame_info)) {
        s_csi_diag.header_parse_fail++;
        maybe_log_csi_diag();
        return;
    }

    if (!wifi_frame_sync_is_data_frame(&frame_info)) {
        s_csi_diag.not_data_frame++;
        maybe_log_csi_diag();
        return;
    }

    uint8_t current_tx_mac[6] = {0};
    role_control_get_current_tx_mac(current_tx_mac);
    if (!mac_is_zero(current_tx_mac)) {
        wifi_frame_sync_set_expected_transmitter(current_tx_mac);
    }

    csi_source_match_t source_match = classify_csi_source(frame_info.transmitter_mac, current_tx_mac);
    if (source_match == CSI_SOURCE_MATCH_NONE) {
        s_csi_diag.source_mismatch_drop++;
        maybe_log_csi_diag();
        return;
    }
    if (source_match == CSI_SOURCE_MATCH_TX_MAC) {
        s_csi_diag.exact_tx_hit++;
    } else if (source_match == CSI_SOURCE_MATCH_BSSID) {
        s_csi_diag.bssid_fallback_hit++;
    }

    wifi_frame_sync_record_frame(&frame_info);
    uint32_t sample_mod = sample_mod_for_source(source_match);
    if (sample_mod > 1U &&
        ((uint32_t)frame_info.sequence_number % sample_mod) != 0U) {
        record_sample_drop_for_source(source_match);
        maybe_log_csi_diag();
        return;
    }

    csi_measurement_summary_t summary = {
        .rssi           = data->rx_ctrl.rssi,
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

    if (is_monotonic_ramp_csi(summary.raw_csi, summary.csi_len)) {
        uint32_t drop_count = ++s_csi_ramp_drop_count;
        uint32_t source_drop_count = record_ramp_drop_for_source(source_match);
        if (source_drop_count <= CSI_DEBUG_LOG_INITIAL_FRAMES ||
            (source_drop_count % CSI_DEBUG_LOG_EVERY_N_FRAMES) == 0) {
            ESP_LOGW(TAG,
                     "CSI ramp-like sample dropped: count=%lu source_count=%lu source=%s src=" MACSTR " len=%d seq=%u rssi=%d",
                     (unsigned long)drop_count,
                     (unsigned long)source_drop_count,
                     source_match_name(source_match),
                     MAC2STR(summary.tx_mac),
                     summary.csi_len,
                     summary.sequence_number,
                     summary.rssi);
            log_raw_csi_prefix("CSI ramp raw", source_match, summary.raw_csi, summary.csi_len);
            log_csi_rx_metadata(data, &frame_info, source_match);
        }
        maybe_log_csi_diag();
        return;
    }

    record_pass_for_source(source_match);

#if !CSI_STORE_BSSID_FALLBACK
    if (source_match == CSI_SOURCE_MATCH_BSSID) {
        s_csi_diag.bssid_fallback_suppressed++;
        maybe_log_csi_diag();
        return;
    }
#endif

    if (should_log_csi_debug()) {
        ESP_LOGI(TAG, "CSI sample: src=" MACSTR " len=%d rssi=%d seq=%u",
                 MAC2STR(summary.tx_mac), summary.csi_len, summary.rssi, summary.sequence_number);
        log_iq_sample(summary.raw_csi, summary.csi_len);
    }

    if (s_callback != NULL) {
        s_csi_diag.callback_passed++;
        s_callback(&summary);
    }
    maybe_log_csi_diag();
}

static void wifi_event_handler(void *arg, esp_event_base_t base, int32_t id, void *event_data)
{
    (void)arg;
    if (base != WIFI_EVENT) return;

    if (id == WIFI_EVENT_STA_START) {
        if (!s_wifi_started) {
            return;
        }
        esp_err_t err = esp_wifi_connect();
        if (err != ESP_OK && err != ESP_ERR_WIFI_NOT_STARTED) {
            ESP_LOGE(TAG, "RX connect failed on start: %s", esp_err_to_name(err));
        }
    } else if (id == WIFI_EVENT_STA_CONNECTED) {
        wifi_event_sta_connected_t *ev = (wifi_event_sta_connected_t *)event_data;
        memcpy(s_connected_bssid, ev->bssid, sizeof(s_connected_bssid));
        s_has_connected_bssid = true;
        // CSI source filtering accepts the current SWITCH_ROLE tx_mac and, for
        // infrastructure/WPA2 relay traffic, the connected AP BSSID.
        ESP_LOGI(TAG, "connected: bssid=" MACSTR " ch=%u", MAC2STR(ev->bssid), ev->channel);

        const occupancy_radio_config_t *radio = node_config_get_radio_config();
        if (radio->disable_power_save) {
            ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
        }
        enable_csi();
    } else if (id == WIFI_EVENT_STA_DISCONNECTED) {
        if (!s_wifi_started) {
            return;
        }
        ESP_LOGW(TAG, "disconnected, retrying");
        s_csi_ready = false;
        wifi_frame_sync_reset();
        memset(s_connected_bssid, 0, sizeof(s_connected_bssid));
        s_has_connected_bssid = false;
        esp_err_t err = esp_wifi_connect();
        if (err != ESP_OK && err != ESP_ERR_WIFI_NOT_STARTED) {
            ESP_LOGE(TAG, "RX reconnect failed: %s", esp_err_to_name(err));
        }
    }
}

esp_err_t csi_measurement_start(csi_measurement_callback_t callback)
{
    const occupancy_sta_config_t *sta = node_config_get_sta_config();
    s_callback = callback;
    s_csi_debug_frame_count = 0;
    s_csi_ramp_drop_count = 0;
    memset(&s_csi_diag, 0, sizeof(s_csi_diag));
    s_last_csi_diag_log_us = 0;
    memset(s_connected_bssid, 0, sizeof(s_connected_bssid));
    s_has_connected_bssid = false;
    s_csi_ready = false;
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
    s_wifi_started = true;
    err = esp_wifi_start();
    if (err != ESP_OK) {
        s_wifi_started = false;
        return err;
    }

    ESP_LOGI(TAG, "connecting to AP: ssid=%s ch=%u", has_onboarding_wifi ? ssid : sta->ssid, sta->channel);
    return ESP_OK;
}

esp_err_t csi_measurement_stop(void)
{
    s_wifi_started = false;
    s_csi_ready = false;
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
    memset(s_connected_bssid, 0, sizeof(s_connected_bssid));
    s_has_connected_bssid = false;
    ESP_LOGI(TAG, "RX runtime stopped");
    return ESP_OK;
}
