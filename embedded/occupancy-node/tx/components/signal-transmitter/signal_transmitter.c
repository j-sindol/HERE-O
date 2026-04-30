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
static int s_sock = -1;
static struct sockaddr_in s_dest = {0};

static void set_debug_led_level(bool on)
{
    const occupancy_tx_debug_led_config_t *led = node_config_get_tx_debug_led_config();
    if (!led->enabled) {
        return;
    }

    int level = on ? (led->active_high ? 1 : 0) : (led->active_high ? 0 : 1);
    ESP_ERROR_CHECK(gpio_set_level((gpio_num_t)led->gpio_num, level));
}

static void initialize_debug_led(void)
{
    const occupancy_tx_debug_led_config_t *led = node_config_get_tx_debug_led_config();
    if (!led->enabled) {
        return;
    }

    gpio_reset_pin((gpio_num_t)led->gpio_num);
    ESP_ERROR_CHECK(gpio_set_direction((gpio_num_t)led->gpio_num, GPIO_MODE_OUTPUT));
    set_debug_led_level(false);
}

static void wifi_event_handler(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    (void)arg;
    if (base != WIFI_EVENT) {
        return;
    }

    if (id == WIFI_EVENT_AP_STACONNECTED) {
        wifi_event_ap_staconnected_t *ev = (wifi_event_ap_staconnected_t *)data;
        ESP_LOGI(TAG, "station joined: " MACSTR " aid=%d", MAC2STR(ev->mac), ev->aid);
    } else if (id == WIFI_EVENT_AP_STADISCONNECTED) {
        wifi_event_ap_stadisconnected_t *ev = (wifi_event_ap_stadisconnected_t *)data;
        ESP_LOGI(TAG, "station left:   " MACSTR " aid=%d", MAC2STR(ev->mac), ev->aid);
    }
}

esp_err_t signal_transmitter_start(void)
{
    const occupancy_ap_config_t *ap = node_config_get_ap_config();
    const occupancy_udp_config_t *udp = node_config_get_udp_config();
    const occupancy_radio_config_t *radio = node_config_get_radio_config();

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_ap();

    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_AP));

    wifi_config_t cfg = {
        .ap = {
            .ssid_len = strlen(ap->ssid),
            .channel = ap->channel,
            .authmode = ap->authmode,
            .max_connection = ap->max_connection,
        },
    };
    strncpy((char *)cfg.ap.ssid, ap->ssid, sizeof(cfg.ap.ssid));
    strncpy((char *)cfg.ap.password, ap->password, sizeof(cfg.ap.password));

    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &cfg));
    ESP_ERROR_CHECK(esp_wifi_start());
    initialize_debug_led();
    set_debug_led_level(true);

    if (radio->disable_power_save) {
        ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
    }

    s_sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
    if (s_sock < 0) {
        ESP_LOGE(TAG, "UDP socket failed");
        return ESP_FAIL;
    }

    int bc = 1;
    setsockopt(s_sock, SOL_SOCKET, SO_BROADCAST, &bc, sizeof(bc));

    s_dest.sin_family = AF_INET;
    s_dest.sin_port = htons(udp->uplink_port);
    s_dest.sin_addr.s_addr = htonl(INADDR_BROADCAST);

    ESP_LOGI(TAG, "AP ready: ssid=%s ch=%u (waiting for SWITCH_ROLE)", ap->ssid, ap->channel);
    vTaskDelay(pdMS_TO_TICKS(udp->startup_delay_ms));
    return ESP_OK;
}

void signal_transmitter_send_burst(uint32_t packet_count, uint32_t interval_ms)
{
    if (s_sock < 0) {
        ESP_LOGE(TAG, "socket not ready");
        return;
    }

    char payload[64];
    for (uint32_t i = 0; i < packet_count; i++) {
        set_debug_led_level(false);
        int len = snprintf(
            payload,
            sizeof(payload),
            "PING uptime_ms=%lu",
            (unsigned long)(xTaskGetTickCount() * portTICK_PERIOD_MS)
        );
        sendto(s_sock, payload, (size_t)len, 0, (struct sockaddr *)&s_dest, sizeof(s_dest));
        set_debug_led_level(true);
        vTaskDelay(pdMS_TO_TICKS(interval_ms));
    }

    set_debug_led_level(true);
    ESP_LOGI(TAG, "burst done: %lu packets x %lu ms", (unsigned long)packet_count, (unsigned long)interval_ms);
}
