#include "data_uplink.h"

#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "lwip/sockets.h"

#include "node_config.h"
#include "role_control.h"

static const char *TAG = "data_uplink";
static const TickType_t DUPLICATE_WINDOW_TICKS = pdMS_TO_TICKS(2000);
#define DEDUP_CACHE_SIZE 8
static int s_sock = -1;
static struct sockaddr_in s_dest = {0};
static char s_json_buf[1600];
static bool s_debug_logging_enabled = false;

typedef struct {
    bool valid;
    uint8_t rx_mac[6];
    uint8_t tx_mac[6];
    uint16_t sequence_number;
    TickType_t seen_at;
} uplink_cache_entry_t;

static uplink_cache_entry_t s_recent_uplinks[DEDUP_CACHE_SIZE];

static void format_iso8601_utc(int64_t unix_ms, char *buf, size_t buf_len)
{
    if (buf == NULL || buf_len == 0) {
        return;
    }

    if (unix_ms < 0) {
        unix_ms = 0;
    }

    time_t seconds = (time_t)(unix_ms / 1000);
    int millis = (int)(unix_ms % 1000);
    struct tm utc_tm = {0};
    gmtime_r(&seconds, &utc_tm);

    snprintf(
        buf,
        buf_len,
        "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ",
        utc_tm.tm_year + 1900,
        utc_tm.tm_mon + 1,
        utc_tm.tm_mday,
        utc_tm.tm_hour,
        utc_tm.tm_min,
        utc_tm.tm_sec,
        millis
    );
}

static void reset_recent_uplink_cache(void)
{
    memset(s_recent_uplinks, 0, sizeof(s_recent_uplinks));
}

static bool is_duplicate_uplink(const csi_measurement_summary_t *summary, const uint8_t tx_mac[6])
{
    TickType_t now = xTaskGetTickCount();
    size_t replacement_index = 0;
    bool replacement_found = false;
    TickType_t oldest_seen_at = now;

    for (size_t i = 0; i < DEDUP_CACHE_SIZE; i++) {
        uplink_cache_entry_t *entry = &s_recent_uplinks[i];
        bool expired = !entry->valid || (now - entry->seen_at) > DUPLICATE_WINDOW_TICKS;
        if (
            entry->valid &&
            memcmp(entry->rx_mac, summary->rx_mac, sizeof(entry->rx_mac)) == 0 &&
            memcmp(entry->tx_mac, tx_mac, sizeof(entry->tx_mac)) == 0 &&
            entry->sequence_number == summary->sequence_number &&
            !expired
        ) {
            return true;
        }

        if (!replacement_found) {
            if (expired) {
                replacement_index = i;
                replacement_found = true;
            } else {
                replacement_index = i;
                oldest_seen_at = entry->seen_at;
                replacement_found = true;
            }
            continue;
        }

        if (expired) {
            replacement_index = i;
            replacement_found = true;
            break;
        }

        if (entry->seen_at < oldest_seen_at) {
            replacement_index = i;
            oldest_seen_at = entry->seen_at;
        }
    }

    uplink_cache_entry_t *replacement = &s_recent_uplinks[replacement_index];
    replacement->valid = true;
    memcpy(replacement->rx_mac, summary->rx_mac, sizeof(replacement->rx_mac));
    memcpy(replacement->tx_mac, tx_mac, sizeof(replacement->tx_mac));
    replacement->sequence_number = summary->sequence_number;
    replacement->seen_at = now;
    return false;
}

esp_err_t data_sender_init(void)
{
    const occupancy_udp_config_t *udp = node_config_get_udp_config();

    s_sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
    if (s_sock < 0) {
        ESP_LOGE(TAG, "socket failed");
        return ESP_FAIL;
    }

    s_dest.sin_family = AF_INET;
    s_dest.sin_port = htons(udp->uplink_port);
    s_dest.sin_addr.s_addr = htonl(INADDR_BROADCAST);

    int bc = 1;
    setsockopt(s_sock, SOL_SOCKET, SO_BROADCAST, &bc, sizeof(bc));
    reset_recent_uplink_cache();

    ESP_LOGI(TAG, "uplink ready: broadcast :%u", udp->uplink_port);
    return ESP_OK;
}

esp_err_t data_sender_deinit(void)
{
    if (s_sock >= 0) {
        close(s_sock);
        s_sock = -1;
    }
    memset(&s_dest, 0, sizeof(s_dest));
    reset_recent_uplink_cache();
    return ESP_OK;
}

void data_sender_set_debug_logging(bool enabled)
{
    s_debug_logging_enabled = enabled;
}

void data_sender_send_csi_summary(
    const csi_measurement_summary_t *summary,
    const uint8_t tx_mac[6],
    int64_t unix_ms)
{
    if (summary == NULL || tx_mac == NULL || s_sock < 0) {
        return;
    }

    char timestamp[32];
    char device_serial[32] = {0};
    format_iso8601_utc(unix_ms, timestamp, sizeof(timestamp));
    if (!role_control_get_device_serial(device_serial, sizeof(device_serial))) {
        ESP_LOGW(TAG, "uplink skipped: onboarding device_serial unavailable");
        return;
    }
    if (is_duplicate_uplink(summary, tx_mac)) {
        if (s_debug_logging_enabled) {
            ESP_LOGI(
                TAG,
                "uplink deduped: rx=" MACSTR " tx=" MACSTR " seq=%u",
                MAC2STR(summary->rx_mac),
                MAC2STR(tx_mac),
                (unsigned int)summary->sequence_number
            );
        }
        return;
    }

    int pos = snprintf(
        s_json_buf,
        sizeof(s_json_buf),
        "{\"device_serial\":\"%s\",\"rx_mac\":\"" MACSTR "\",\"tx_mac\":\"" MACSTR "\",\"sequence\":%u,\"rssi\":%d,\"noise_floor\":%d,\"timestamp\":\"%s\",\"raw_csi\":[",
        device_serial,
        MAC2STR(summary->rx_mac),
        MAC2STR(tx_mac),
        (unsigned int)summary->sequence_number,
        summary->rssi,
        summary->noise_floor,
        timestamp
    );

    for (int i = 0; i < summary->csi_len && pos < (int)sizeof(s_json_buf) - 12; i++) {
        int n = snprintf(
            s_json_buf + pos,
            sizeof(s_json_buf) - (size_t)pos,
            "%d,",
            summary->raw_csi[i]
        );
        if (n < 0) {
            break;
        }
        pos += n;
    }

    if (summary->csi_len > 0 && pos > 0 && s_json_buf[pos - 1] == ',') {
        pos--;
    }
    pos += snprintf(s_json_buf + pos, sizeof(s_json_buf) - (size_t)pos, "]}");

    sendto(s_sock, s_json_buf, (size_t)pos, 0, (struct sockaddr *)&s_dest, sizeof(s_dest));

    if (s_debug_logging_enabled) {
        ESP_LOGI(
            TAG,
            "uplink sent: device_serial=%s rx=" MACSTR " tx=" MACSTR " seq=%u len=%d rssi=%d noise_floor=%d",
            device_serial,
            MAC2STR(summary->rx_mac),
            MAC2STR(tx_mac),
            (unsigned int)summary->sequence_number,
            summary->csi_len,
            summary->rssi,
            summary->noise_floor
        );
    }
}
