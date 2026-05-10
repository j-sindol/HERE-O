#include "data_uplink.h"

#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "lwip/sockets.h"

#include "node_config.h"
#include "role_control.h"

static const char *TAG = "data_uplink";
static const TickType_t DUPLICATE_WINDOW_TICKS = pdMS_TO_TICKS(2000);
static const TickType_t STATS_LOG_INTERVAL_TICKS = pdMS_TO_TICKS(5000);
#define DEDUP_CACHE_SIZE 8
#define UPLINK_QUEUE_LEN 16
static int s_sock = -1;
static struct sockaddr_in s_dest = {0};
static char s_json_buf[1600];
static bool s_debug_logging_enabled = false;
static QueueHandle_t s_uplink_queue = NULL;
static TaskHandle_t s_uplink_task = NULL;
static TaskHandle_t s_stats_task = NULL;
static char s_device_serial[32] = {0};
static bool s_has_device_serial = false;
static uint32_t s_stats_sent = 0;
static uint32_t s_stats_deduped = 0;
static uint32_t s_stats_queue_full = 0;

typedef struct {
    bool valid;
    uint8_t rx_mac[6];
    uint8_t tx_mac[6];
    uint16_t sequence_number;
    TickType_t seen_at;
} uplink_cache_entry_t;

static uplink_cache_entry_t s_recent_uplinks[DEDUP_CACHE_SIZE];

typedef struct {
    csi_measurement_summary_t summary;
    uint8_t tx_mac[6];
    int64_t unix_ms;
} uplink_packet_t;

static bool is_duplicate_uplink(const csi_measurement_summary_t *summary, const uint8_t tx_mac[6]);
static void uplink_task(void *pv);
static void uplink_stats_task(void *pv);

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

static void send_uplink_packet(const uplink_packet_t *packet)
{
    if (packet == NULL || s_sock < 0 || !s_has_device_serial) {
        return;
    }

    char timestamp[32];
    const csi_measurement_summary_t *summary = &packet->summary;
    format_iso8601_utc(packet->unix_ms, timestamp, sizeof(timestamp));

    int pos = snprintf(
        s_json_buf,
        sizeof(s_json_buf),
        "{\"device_serial\":\"%s\",\"rx_mac\":\"" MACSTR "\",\"tx_mac\":\"" MACSTR "\",\"sequence\":%u,\"rssi\":%d,\"noise_floor\":%d,\"n_antennas\":%u,\"rx_antenna_index\":%u,\"sampling_rate_hz\":%.3f,\"timestamp\":\"%s\",\"raw_csi\":[",
        s_device_serial,
        MAC2STR(summary->rx_mac),
        MAC2STR(packet->tx_mac),
        (unsigned int)summary->sequence_number,
        summary->rssi,
        summary->noise_floor,
        (unsigned int)summary->n_antennas,
        (unsigned int)summary->rx_antenna_index,
        role_control_get_sampling_rate_hz(),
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
    s_stats_sent++;

    if (s_debug_logging_enabled) {
        ESP_LOGI(
            TAG,
            "uplink sent: device_serial=%s rx=" MACSTR " tx=" MACSTR " seq=%u len=%d rssi=%d noise_floor=%d ant=%u n_ant=%u",
            s_device_serial,
            MAC2STR(summary->rx_mac),
            MAC2STR(packet->tx_mac),
            (unsigned int)summary->sequence_number,
            summary->csi_len,
            summary->rssi,
            summary->noise_floor,
            (unsigned int)summary->rx_antenna_index,
            (unsigned int)summary->n_antennas
        );
    }
}

static void uplink_task(void *pv)
{
    (void)pv;
    uplink_packet_t packet = {0};

    while (1) {
        if (xQueueReceive(s_uplink_queue, &packet, portMAX_DELAY) != pdTRUE) {
            continue;
        }

        if (is_duplicate_uplink(&packet.summary, packet.tx_mac)) {
            s_stats_deduped++;
            if (s_debug_logging_enabled) {
                ESP_LOGI(
                    TAG,
                    "uplink deduped: rx=" MACSTR " tx=" MACSTR " seq=%u",
                    MAC2STR(packet.summary.rx_mac),
                    MAC2STR(packet.tx_mac),
                    (unsigned int)packet.summary.sequence_number
                );
            }
            continue;
        }

        send_uplink_packet(&packet);
    }
}

static void uplink_stats_task(void *pv)
{
    (void)pv;
    uint32_t prev_sent = 0;
    uint32_t prev_deduped = 0;
    uint32_t prev_queue_full = 0;

    while (1) {
        vTaskDelay(STATS_LOG_INTERVAL_TICKS);

        uint32_t sent = s_stats_sent;
        uint32_t deduped = s_stats_deduped;
        uint32_t queue_full = s_stats_queue_full;

        uint32_t delta_sent = sent - prev_sent;
        uint32_t delta_deduped = deduped - prev_deduped;
        uint32_t delta_queue_full = queue_full - prev_queue_full;

        prev_sent = sent;
        prev_deduped = deduped;
        prev_queue_full = queue_full;

        if (delta_sent == 0 && delta_deduped == 0 && delta_queue_full == 0) {
            continue;
        }

        ESP_LOGI(
            TAG,
            "uplink stats: interval_s=5 sent=%lu deduped=%lu queue_full=%lu",
            (unsigned long)delta_sent,
            (unsigned long)delta_deduped,
            (unsigned long)delta_queue_full
        );
    }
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
    memset(s_device_serial, 0, sizeof(s_device_serial));
    s_has_device_serial = role_control_get_device_serial(s_device_serial, sizeof(s_device_serial));
    s_stats_sent = 0;
    s_stats_deduped = 0;
    s_stats_queue_full = 0;
    if (!s_has_device_serial) {
        ESP_LOGW(TAG, "uplink sender init: onboarding device_serial unavailable");
    }
    if (s_uplink_queue == NULL) {
        s_uplink_queue = xQueueCreate(UPLINK_QUEUE_LEN, sizeof(uplink_packet_t));
        if (s_uplink_queue == NULL) {
            close(s_sock);
            s_sock = -1;
            return ESP_FAIL;
        }
    }
    if (s_uplink_task == NULL) {
        if (xTaskCreate(uplink_task, "uplink_tx", 4096, NULL, 5, &s_uplink_task) != pdPASS) {
            vQueueDelete(s_uplink_queue);
            s_uplink_queue = NULL;
            close(s_sock);
            s_sock = -1;
            return ESP_FAIL;
        }
    }
    if (s_stats_task == NULL) {
        if (xTaskCreate(uplink_stats_task, "uplink_stats", 3072, NULL, 1, &s_stats_task) != pdPASS) {
            vTaskDelete(s_uplink_task);
            s_uplink_task = NULL;
            vQueueDelete(s_uplink_queue);
            s_uplink_queue = NULL;
            close(s_sock);
            s_sock = -1;
            return ESP_FAIL;
        }
    }

    ESP_LOGI(TAG, "uplink ready: broadcast :%u", udp->uplink_port);
    return ESP_OK;
}

esp_err_t data_sender_deinit(void)
{
    if (s_stats_task != NULL) {
        vTaskDelete(s_stats_task);
        s_stats_task = NULL;
    }
    if (s_uplink_task != NULL) {
        vTaskDelete(s_uplink_task);
        s_uplink_task = NULL;
    }
    if (s_uplink_queue != NULL) {
        vQueueDelete(s_uplink_queue);
        s_uplink_queue = NULL;
    }
    if (s_sock >= 0) {
        close(s_sock);
        s_sock = -1;
    }
    memset(&s_dest, 0, sizeof(s_dest));
    memset(s_device_serial, 0, sizeof(s_device_serial));
    s_has_device_serial = false;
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
    uplink_packet_t packet = {0};

    if (summary == NULL || tx_mac == NULL || s_sock < 0 || s_uplink_queue == NULL) {
        return;
    }

    if (!s_has_device_serial) {
        ESP_LOGW(TAG, "uplink skipped: onboarding device_serial unavailable");
        return;
    }

    packet.summary = *summary;
    memcpy(packet.tx_mac, tx_mac, sizeof(packet.tx_mac));
    packet.unix_ms = unix_ms;

    if (xQueueSendToBack(s_uplink_queue, &packet, 0) != pdTRUE) {
        s_stats_queue_full++;
        if (s_debug_logging_enabled) {
            ESP_LOGW(
                TAG,
                "uplink queue full: rx=" MACSTR " tx=" MACSTR " seq=%u",
                MAC2STR(summary->rx_mac),
                MAC2STR(tx_mac),
                (unsigned int)summary->sequence_number
            );
        }
    }
}
