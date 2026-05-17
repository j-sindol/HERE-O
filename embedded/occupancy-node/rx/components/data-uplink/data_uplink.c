#include "data_uplink.h"

#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

#include "esp_log.h"
#include "esp_mac.h"
#include "esp_timer.h"
#include "lwip/sockets.h"

#include "node_config.h"
#include "role_control.h"

static const char *TAG = "data_uplink";
#define UPLINK_LOG_INITIAL_FRAMES 3U
#define UPLINK_LOG_EVERY_N_FRAMES 100U
#define UPLINK_DIAG_LOG_INTERVAL_US (5LL * 1000LL * 1000LL)

typedef struct {
    uint32_t attempt;
    uint32_t sent_ok;
    uint32_t send_fail;
    uint32_t skipped_not_ready;
    uint32_t skipped_no_serial;
    uint32_t json_truncated;
} uplink_diag_counters_t;

static int s_sock = -1;
static struct sockaddr_in s_dest = {0};
static char s_json_buf[1600];
static uint32_t s_uplink_sent_count = 0;
static uplink_diag_counters_t s_uplink_diag = {0};
static int64_t s_last_uplink_diag_log_us = 0;

static void maybe_log_uplink_diag(void)
{
    int64_t now_us = esp_timer_get_time();
    if (s_last_uplink_diag_log_us != 0 &&
        now_us - s_last_uplink_diag_log_us < UPLINK_DIAG_LOG_INTERVAL_US) {
        return;
    }

    if (s_last_uplink_diag_log_us == 0) {
        s_last_uplink_diag_log_us = now_us;
        return;
    }

    ESP_LOGI(
        TAG,
        "uplink diag: attempt=%lu ok=%lu fail=%lu not_ready=%lu no_serial=%lu truncated=%lu",
        (unsigned long)s_uplink_diag.attempt,
        (unsigned long)s_uplink_diag.sent_ok,
        (unsigned long)s_uplink_diag.send_fail,
        (unsigned long)s_uplink_diag.skipped_not_ready,
        (unsigned long)s_uplink_diag.skipped_no_serial,
        (unsigned long)s_uplink_diag.json_truncated
    );
    memset(&s_uplink_diag, 0, sizeof(s_uplink_diag));
    s_last_uplink_diag_log_us = now_us;
}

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

    s_uplink_sent_count = 0;
    memset(&s_uplink_diag, 0, sizeof(s_uplink_diag));
    s_last_uplink_diag_log_us = 0;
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
    return ESP_OK;
}

void data_sender_send_csi_summary(
    const csi_measurement_summary_t *summary,
    const uint8_t tx_mac[6],
    int64_t unix_ms)
{
    if (summary == NULL || tx_mac == NULL) {
        return;
    }
    s_uplink_diag.attempt++;
    if (s_sock < 0) {
        s_uplink_diag.skipped_not_ready++;
        maybe_log_uplink_diag();
        return;
    }

    char timestamp[32];
    char device_serial[32] = {0};
    format_iso8601_utc(unix_ms, timestamp, sizeof(timestamp));
    if (!role_control_get_device_serial(device_serial, sizeof(device_serial))) {
        s_uplink_diag.skipped_no_serial++;
        ESP_LOGW(TAG, "uplink skipped: onboarding device_serial unavailable");
        maybe_log_uplink_diag();
        return;
    }

    bool truncated = false;
    int pos = snprintf(
        s_json_buf,
        sizeof(s_json_buf),
        "{\"device_serial\":\"%s\",\"rx_mac\":\"" MACSTR "\",\"tx_mac\":\"" MACSTR "\",\"sequence\":%u,\"rssi\":%d,\"timestamp\":\"%s\",\"raw_csi\":[",
        device_serial,
        MAC2STR(summary->rx_mac),
        MAC2STR(tx_mac),
        (unsigned int)summary->sequence_number,
        summary->rssi,
        timestamp
    );
    if (pos < 0) {
        s_uplink_diag.send_fail++;
        maybe_log_uplink_diag();
        return;
    }
    if (pos >= (int)sizeof(s_json_buf)) {
        pos = (int)sizeof(s_json_buf) - 1;
        truncated = true;
    }

    for (int i = 0; i < summary->csi_len && pos < (int)sizeof(s_json_buf) - 12; i++) {
        int remaining = (int)sizeof(s_json_buf) - pos;
        if (remaining <= 12) {
            truncated = true;
            break;
        }
        int n = snprintf(
            s_json_buf + pos,
            (size_t)remaining,
            "%d,",
            summary->raw_csi[i]
        );
        if (n < 0) {
            s_uplink_diag.send_fail++;
            maybe_log_uplink_diag();
            return;
        }
        if (n >= remaining) {
            pos = (int)sizeof(s_json_buf) - 1;
            truncated = true;
            break;
        }
        pos += n;
    }

    if (summary->csi_len > 0 && pos > 0 && s_json_buf[pos - 1] == ',') {
        pos--;
    }
    int remaining = (int)sizeof(s_json_buf) - pos;
    if (remaining <= 0) {
        s_uplink_diag.send_fail++;
        maybe_log_uplink_diag();
        return;
    }
    int suffix_len = snprintf(s_json_buf + pos, (size_t)remaining, "]}");
    if (suffix_len < 0) {
        s_uplink_diag.send_fail++;
        maybe_log_uplink_diag();
        return;
    }
    if (suffix_len >= remaining) {
        truncated = true;
        pos = (int)sizeof(s_json_buf) - 1;
    } else {
        pos += suffix_len;
    }
    if (truncated) {
        s_uplink_diag.json_truncated++;
        maybe_log_uplink_diag();
        return;
    }

    int sent = sendto(s_sock, s_json_buf, (size_t)pos, 0, (struct sockaddr *)&s_dest, sizeof(s_dest));
    if (sent < 0) {
        s_uplink_diag.send_fail++;
        ESP_LOGE(TAG, "uplink send failed");
        maybe_log_uplink_diag();
        return;
    }
    s_uplink_diag.sent_ok++;

    uint32_t sent_count = ++s_uplink_sent_count;
    if (sent_count <= UPLINK_LOG_INITIAL_FRAMES ||
        (sent_count % UPLINK_LOG_EVERY_N_FRAMES) == 0) {
        ESP_LOGI(
            TAG,
            "uplink sent: count=%lu device_serial=%s rx=" MACSTR " tx=" MACSTR " seq=%u len=%d rssi=%d",
            (unsigned long)sent_count,
            device_serial,
            MAC2STR(summary->rx_mac),
            MAC2STR(tx_mac),
            (unsigned int)summary->sequence_number,
            summary->csi_len,
            summary->rssi
        );
    }
    maybe_log_uplink_diag();
}
