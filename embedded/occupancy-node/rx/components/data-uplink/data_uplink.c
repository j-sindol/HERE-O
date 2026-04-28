#include "data_uplink.h"

#include <stdio.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

#include "esp_log.h"
#include "esp_mac.h"
#include "lwip/sockets.h"

#include "node_config.h"

static const char *TAG = "data_uplink";
static int s_sender_socket = -1;
static struct sockaddr_in s_sender_destination = {0};

esp_err_t data_sender_init(void)
{
    const occupancy_udp_config_t *tx_udp_config = node_config_get_tx_udp_config();

    s_sender_socket = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
    if (s_sender_socket < 0) {
        ESP_LOGE(TAG, "failed to create sender socket");
        return ESP_FAIL;
    }

    // The gateway address lives in shared config so RX only focuses on formatting and sending summaries.
    s_sender_destination.sin_family = AF_INET;
    s_sender_destination.sin_port = htons(tx_udp_config->destination_port);
    s_sender_destination.sin_addr.s_addr = inet_addr(tx_udp_config->destination_ip);

    ESP_LOGI(TAG, "send target configured: %s:%u", tx_udp_config->destination_ip, tx_udp_config->destination_port);
    return ESP_OK;
}

void data_sender_send_csi_summary(const csi_measurement_summary_t *summary)
{
    if (summary == NULL) {
        return;
    }

    ESP_LOGI(
        TAG,
        "CSI summary ready: src=" MACSTR " len=%d rssi=%d seq=%u",
        MAC2STR(summary->source_mac),
        summary->csi_len,
        summary->rssi,
        summary->sequence_number
    );

    if (s_sender_socket < 0) {
        return;
    }

    char payload[128];
    int written = snprintf(
        payload,
        sizeof(payload),
        "CSI seq=%u src=" MACSTR " rssi=%d len=%d",
        summary->sequence_number,
        MAC2STR(summary->source_mac),
        summary->rssi,
        summary->csi_len
    );

    sendto(
        s_sender_socket,
        payload,
        written,
        0,
        (struct sockaddr *)&s_sender_destination,
        sizeof(s_sender_destination)
    );
}
