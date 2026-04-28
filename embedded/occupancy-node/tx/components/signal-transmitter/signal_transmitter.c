#include "signal_transmitter.h"

#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

#include "driver/gpio.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "lwip/sockets.h"

#include "node_config.h"

static const char *TAG = "signal_tx";

static void initialize_debug_led(void)
{
    const occupancy_tx_debug_led_config_t *led_config = node_config_get_tx_debug_led_config();
    if (!led_config->enabled) {
        return;
    }

    gpio_reset_pin((gpio_num_t)led_config->gpio_num);
    ESP_ERROR_CHECK(gpio_set_direction((gpio_num_t)led_config->gpio_num, GPIO_MODE_OUTPUT));
}

static void set_tx_debug_led_green(void)
{
    const occupancy_tx_debug_led_config_t *led_config = node_config_get_tx_debug_led_config();
    if (!led_config->enabled) {
        return;
    }

    // TX role indication stays behind config so it can be disabled without touching the RF flow.
    ESP_ERROR_CHECK(gpio_set_level((gpio_num_t)led_config->gpio_num, led_config->active_high ? 1 : 0));
}

static void wifi_event_handler(void *arg, esp_event_base_t event_base, int32_t event_id, void *event_data)
{
    (void)arg;

    if (event_base != WIFI_EVENT) {
        return;
    }

    if (event_id == WIFI_EVENT_AP_STACONNECTED) {
        wifi_event_ap_staconnected_t *event = (wifi_event_ap_staconnected_t *)event_data;
        ESP_LOGI(
            TAG,
            "station joined: " MACSTR " aid=%d",
            MAC2STR(event->mac),
            event->aid
        );
    } else if (event_id == WIFI_EVENT_AP_STADISCONNECTED) {
        wifi_event_ap_stadisconnected_t *event = (wifi_event_ap_stadisconnected_t *)event_data;
        ESP_LOGI(
            TAG,
            "station left: " MACSTR " aid=%d",
            MAC2STR(event->mac),
            event->aid
        );
    }
}

static void udp_send_task(void *pv_parameters)
{
    (void)pv_parameters;

    const occupancy_udp_config_t *udp_config = node_config_get_tx_udp_config();
    vTaskDelay(pdMS_TO_TICKS(udp_config->startup_delay_ms));

    int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
    if (sock < 0) {
        ESP_LOGE(TAG, "failed to create UDP socket");
        vTaskDelete(NULL);
        return;
    }

    int broadcast = 1;
    setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &broadcast, sizeof(broadcast));

    // TX keeps sending periodic UDP traffic to stimulate CSI on the air.
    // RX no longer trusts the payload for synchronization and instead parses the actual 802.11 header.
    struct sockaddr_in destination = {
        .sin_family = AF_INET,
        .sin_port = htons(udp_config->destination_port),
        .sin_addr.s_addr = htonl(INADDR_BROADCAST),
    };

    char payload[128];

    while (1) {
        int written = snprintf(
            payload,
            sizeof(payload),
            "PING uptime_ms=%lu",
            (unsigned long)(xTaskGetTickCount() * portTICK_PERIOD_MS)
        );

        int sent = sendto(
            sock,
            payload,
            written,
            0,
            (struct sockaddr *)&destination,
            sizeof(destination)
        );

        if (sent < 0) {
            ESP_LOGE(TAG, "UDP send failed");
        } else {
            ESP_LOGI(TAG, "UDP broadcast sent: %s", payload);
        }

        vTaskDelay(pdMS_TO_TICKS(udp_config->send_interval_ms));
    }
}

esp_err_t signal_transmitter_start(void)
{
    const occupancy_ap_config_t *ap_config = node_config_get_ap_config();
    const occupancy_radio_config_t *radio_config = node_config_get_radio_config();

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_ap();

    wifi_init_config_t init_config = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init_config));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_AP));

    wifi_config_t wifi_config = {
        .ap = {
            .ssid_len = strlen(ap_config->ssid),
            .channel = ap_config->channel,
            .authmode = ap_config->authmode,
            .max_connection = ap_config->max_connection,
        },
    };

    strncpy((char *)wifi_config.ap.ssid, ap_config->ssid, sizeof(wifi_config.ap.ssid));
    strncpy((char *)wifi_config.ap.password, ap_config->password, sizeof(wifi_config.ap.password));

    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &wifi_config));
    ESP_ERROR_CHECK(esp_wifi_start());
    initialize_debug_led();
    set_tx_debug_led_green();

    if (radio_config->disable_power_save) {
        ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
    }

    xTaskCreate(udp_send_task, "udp_send_task", 4096, NULL, 5, NULL);

    // The AP mostly exists to generate stable Wi-Fi traffic whose MAC header can be parsed on the RX node.
    ESP_LOGI(TAG, "AP started: ssid=%s channel=%u", ap_config->ssid, ap_config->channel);
    return ESP_OK;
}
