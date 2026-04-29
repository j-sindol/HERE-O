#include "data_uplink.h"

#include <stdio.h>
#include <string.h>
#include <time.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

#include "esp_log.h"
#include "lwip/sockets.h"

#include "node_config.h"

static const char *TAG = "data_uplink";
static int s_sock = -1;
static struct sockaddr_in s_dest = {0};
static char s_json_buf[1600];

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
    if (!inet_aton(udp->rpi_ipv4, &s_dest.sin_addr)) {
        ESP_LOGE(TAG, "invalid RPi IPv4: %s", udp->rpi_ipv4);
        close(s_sock);
        s_sock = -1;
        return ESP_FAIL;
    }

    ESP_LOGI(TAG, "uplink ready: %s:%u", udp->rpi_ipv4, udp->uplink_port);
    return ESP_OK;
}

void data_sender_send_csi_summary(
    const csi_measurement_summary_t *summary,
    uint8_t tx_esp_num,
    int64_t unix_ms)
{
    if (summary == NULL || s_sock < 0) {
        return;
    }

    char timestamp[32];
    format_iso8601_utc(unix_ms, timestamp, sizeof(timestamp));

    int pos = snprintf(
        s_json_buf,
        sizeof(s_json_buf),
        "{\"rx_esp_num\":%u,\"tx_esp_num\":%u,\"rssi\":%d,\"timestamp\":\"%s\",\"raw_csi\":[",
        summary->rx_esp_num,
        tx_esp_num,
        summary->rssi,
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

    ESP_LOGD(
        TAG,
        "uplink sent: rx=%u tx=%u len=%d rssi=%d",
        summary->rx_esp_num,
        tx_esp_num,
        summary->csi_len,
        summary->rssi
    );
}
