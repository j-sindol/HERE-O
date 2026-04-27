#include "data_uplink.h"

#include <stdio.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "lwip/sockets.h"

#include "node_config.h"
#include "node_sync.h"

static const char *TAG = "data_sender";
static int s_sender_socket = -1;
static struct sockaddr_in s_sender_destination = {0};

static void udp_listener_task(void *pv_parameters)
{
    const occupancy_udp_config_t *tx_udp_config = node_config_get_tx_udp_config();
    int listener_socket = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
    if (listener_socket < 0) {
        ESP_LOGE(TAG, "failed to create listener socket");
        vTaskDelete(NULL);
        return;
    }

    // RX는 별도 브리지 노드가 아니라, tx가 뿌린 PING seq만 관측해서 CSI summary에 실어 보낸다.
    struct sockaddr_in listen_address = {
        .sin_family = AF_INET,
        .sin_port = htons(tx_udp_config->destination_port),
        .sin_addr.s_addr = htonl(INADDR_ANY),
    };

    if (bind(listener_socket, (struct sockaddr *)&listen_address, sizeof(listen_address)) < 0) {
        ESP_LOGE(TAG, "failed to bind listener socket");
        close(listener_socket);
        vTaskDelete(NULL);
        return;
    }

    ESP_LOGI(TAG, "tx sequence listener started on port=%u", tx_udp_config->destination_port);

    while (1) {
        struct sockaddr_in source_address = {0};
        socklen_t source_length = sizeof(source_address);
        char rx_buffer[128] = {0};

        int len = recvfrom(
            listener_socket,
            rx_buffer,
            sizeof(rx_buffer) - 1,
            0,
            (struct sockaddr *)&source_address,
            &source_length
        );

        if (len < 0) {
            ESP_LOGW(TAG, "recvfrom failed");
            continue;
        }

        rx_buffer[len] = '\0';

        uint16_t sequence = 0;
        if (node_sync_extract_sequence(rx_buffer, (size_t)len, &sequence)) {
            uint8_t tx_mac[6] = {0};
            // 가장 최근에 본 tx seq를 저장해 두었다가, 다음 CSI callback에서 sequence_hint로 재사용한다.
            node_sync_record_last_sequence(sequence);
            if (node_sync_extract_tx_mac(rx_buffer, (size_t)len, tx_mac)) {
                node_sync_record_tx_mac(tx_mac);
            }
            ESP_LOGI(
                TAG,
                "tx UDP received from %s:%u seq=%u payload=%s",
                inet_ntoa(source_address.sin_addr),
                ntohs(source_address.sin_port),
                sequence,
                rx_buffer
            );
        } else {
            ESP_LOGI(TAG, "UDP payload received: %s", rx_buffer);
        }
    }
}

esp_err_t data_sender_init(void)
{
    const occupancy_udp_config_t *tx_udp_config = node_config_get_tx_udp_config();

    s_sender_socket = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
    if (s_sender_socket < 0) {
        ESP_LOGE(TAG, "failed to create sender socket");
        return ESP_FAIL;
    }

    // RPi는 유일한 목적지이며, 목적지 IP/포트는 TX_UDP_CONFIG 하나에서만 관리한다.
    s_sender_destination.sin_family = AF_INET;
    s_sender_destination.sin_port = htons(tx_udp_config->destination_port);
    s_sender_destination.sin_addr.s_addr = inet_addr(tx_udp_config->destination_ip);

    ESP_LOGI(TAG, "send target configured: %s:%u", tx_udp_config->destination_ip, tx_udp_config->destination_port);
    return ESP_OK;
}

void data_sender_start_sequence_listener(void)
{
    xTaskCreate(udp_listener_task, "udp_listener_task", 4096, NULL, 5, NULL);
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
        summary->sequence_hint
    );

    if (s_sender_socket < 0) {
        return;
    }

    char payload[128];
    int written = snprintf(
        payload,
        sizeof(payload),
        "CSI seq=%u src=" MACSTR " rssi=%d len=%d",
        summary->sequence_hint,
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
