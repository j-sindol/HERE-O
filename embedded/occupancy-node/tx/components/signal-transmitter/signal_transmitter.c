#include "signal_transmitter.h"

#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

#include "driver/gpio.h"
#include "driver/rmt_tx.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "led_strip.h"
#include "lwip/sockets.h"

#include "node_config.h"
#include "role_control.h"

static const char *TAG = "signal_tx";
static int s_sock = -1;
static struct sockaddr_in s_dest = {0};
static esp_netif_t *s_sta_netif = NULL;
static bool s_wifi_started = false;
static led_strip_handle_t s_tx_status_rgb_led = NULL;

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

static bool initialize_tx_status_rgb_led(void)
{
    const occupancy_status_rgb_led_config_t *rgb = node_config_get_status_rgb_led_config();
    if (!rgb->enabled || rgb->gpio_num < 0 || rgb->pixel_count == 0) {
        return false;
    }
    if (s_tx_status_rgb_led != NULL) {
        return true;
    }

    led_strip_config_t strip_config = {
        .strip_gpio_num = rgb->gpio_num,
        .max_leds = rgb->pixel_count,
        .led_model = LED_MODEL_WS2812,
        .led_pixel_format = LED_PIXEL_FORMAT_GRB,
        .flags = {
            .invert_out = false,
        },
    };
    led_strip_rmt_config_t rmt_config = {
        .clk_src = RMT_CLK_SRC_DEFAULT,
        .resolution_hz = 10 * 1000 * 1000,
        .mem_block_symbols = 64,
        .flags = {
            .with_dma = false,
        },
    };

    esp_err_t err = led_strip_new_rmt_device(&strip_config, &rmt_config, &s_tx_status_rgb_led);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "TX RGB led init failed on GPIO%d: %s", rgb->gpio_num, esp_err_to_name(err));
        s_tx_status_rgb_led = NULL;
        return false;
    }

    led_strip_clear(s_tx_status_rgb_led);
    return true;
}

static bool set_tx_status_rgb_led(uint8_t red, uint8_t green, uint8_t blue)
{
    if (!initialize_tx_status_rgb_led()) {
        return false;
    }

    esp_err_t err = led_strip_set_pixel(s_tx_status_rgb_led, 0, red, green, blue);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "TX RGB led set failed: %s", esp_err_to_name(err));
        return false;
    }
    err = led_strip_refresh(s_tx_status_rgb_led);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "TX RGB led refresh failed: %s", esp_err_to_name(err));
        return false;
    }
    return true;
}

static void set_debug_led_level(bool on)
{
    if (set_tx_status_rgb_led(0, on ? 10 : 0, 0)) {
        return;
    }

    const occupancy_tx_debug_led_config_t *led = node_config_get_tx_debug_led_config();
    if (!led->enabled) {
        return;
    }

    int level = on ? (led->active_high ? 1 : 0) : (led->active_high ? 0 : 1);
    ESP_ERROR_CHECK(gpio_set_level((gpio_num_t)led->gpio_num, level));
}

static void initialize_debug_led(void)
{
    if (initialize_tx_status_rgb_led()) {
        set_tx_status_rgb_led(0, 0, 0);
        return;
    }

    const occupancy_tx_debug_led_config_t *led = node_config_get_tx_debug_led_config();
    if (!led->enabled) {
        return;
    }

    gpio_reset_pin((gpio_num_t)led->gpio_num);
    ESP_ERROR_CHECK(gpio_set_direction((gpio_num_t)led->gpio_num, GPIO_MODE_OUTPUT));
    set_debug_led_level(false);
}

void signal_transmitter_clear_status_led(void)
{
    if (initialize_tx_status_rgb_led()) {
        set_tx_status_rgb_led(0, 0, 0);
        return;
    }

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

    if (id == WIFI_EVENT_STA_START) {
        if (!s_wifi_started) {
            return;
        }
        esp_err_t err = esp_wifi_connect();
        if (err != ESP_OK && err != ESP_ERR_WIFI_NOT_STARTED) {
            ESP_LOGE(TAG, "TX connect failed on start: %s", esp_err_to_name(err));
        }
    } else if (id == WIFI_EVENT_STA_CONNECTED) {
        wifi_event_sta_connected_t *ev = (wifi_event_sta_connected_t *)data;
        ESP_LOGI(TAG, "TX connected: bssid=" MACSTR " ch=%u", MAC2STR(ev->bssid), ev->channel);
    } else if (id == WIFI_EVENT_STA_DISCONNECTED) {
        if (!s_wifi_started) {
            return;
        }
        ESP_LOGW(TAG, "TX disconnected, retrying");
        esp_err_t err = esp_wifi_connect();
        if (err != ESP_OK && err != ESP_ERR_WIFI_NOT_STARTED) {
            ESP_LOGE(TAG, "TX reconnect failed: %s", esp_err_to_name(err));
        }
    }
}

esp_err_t signal_transmitter_start(void)
{
    const occupancy_sta_config_t *sta = node_config_get_sta_config();
    const occupancy_udp_config_t *udp = node_config_get_udp_config();
    const occupancy_radio_config_t *radio = node_config_get_radio_config();
    char ssid[OCCUPANCY_WIFI_SSID_MAX_LEN] = {0};
    char password[OCCUPANCY_WIFI_PASSWORD_MAX_LEN] = {0};
    char bssid[18] = {0};
    bool has_onboarding_wifi = role_control_get_onboarding_wifi(
        ssid, sizeof(ssid),
        password, sizeof(password),
        bssid, sizeof(bssid)
    );

    initialize_debug_led();

    esp_err_t err = esp_netif_init();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        set_tx_status_rgb_led(16, 0, 0);
        return err;
    }
    err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        set_tx_status_rgb_led(16, 0, 0);
        return err;
    }
    if (s_sta_netif == NULL) {
        s_sta_netif = esp_netif_create_default_wifi_sta();
    }

    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    err = esp_wifi_init(&init);
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        set_tx_status_rgb_led(16, 0, 0);
        return err;
    }
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));

    wifi_config_t cfg = {.sta = {}};
    strncpy((char *)cfg.sta.ssid, has_onboarding_wifi ? ssid : sta->ssid, sizeof(cfg.sta.ssid));
    strncpy((char *)cfg.sta.password, has_onboarding_wifi ? password : sta->password, sizeof(cfg.sta.password));
    cfg.sta.scan_method = WIFI_ALL_CHANNEL_SCAN;
    cfg.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;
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
        set_tx_status_rgb_led(16, 0, 0);
        return err;
    }
    set_debug_led_level(true);

    if (radio->disable_power_save) {
        ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));
    }

    s_sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
    if (s_sock < 0) {
        ESP_LOGE(TAG, "UDP socket failed");
        set_tx_status_rgb_led(16, 0, 0);
        return ESP_FAIL;
    }

    int bc = 1;
    setsockopt(s_sock, SOL_SOCKET, SO_BROADCAST, &bc, sizeof(bc));

    s_dest.sin_family = AF_INET;
    s_dest.sin_port = htons(udp->uplink_port);
    s_dest.sin_addr.s_addr = htonl(INADDR_BROADCAST);

    ESP_LOGI(TAG, "TX ready: ssid=%s ch=%u", has_onboarding_wifi ? ssid : sta->ssid, sta->channel);
    vTaskDelay(pdMS_TO_TICKS(udp->startup_delay_ms));
    return ESP_OK;
}

esp_err_t signal_transmitter_stop(void)
{
    if (s_sock >= 0) {
        close(s_sock);
        s_sock = -1;
    }

    set_debug_led_level(false);
    esp_event_handler_unregister(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler);

    if (s_wifi_started) {
        esp_wifi_stop();
        s_wifi_started = false;
    }
    esp_wifi_deinit();

    if (s_sta_netif != NULL) {
        esp_netif_destroy(s_sta_netif);
        s_sta_netif = NULL;
    }

    memset(&s_dest, 0, sizeof(s_dest));
    ESP_LOGI(TAG, "TX runtime stopped");
    return ESP_OK;
}

void signal_transmitter_send_burst(uint32_t packet_count, uint32_t interval_ms)
{
    if (s_sock < 0) {
        ESP_LOGE(TAG, "socket not ready");
        set_tx_status_rgb_led(16, 0, 0);
        return;
    }

    char payload[64];
    set_debug_led_level(true);
    for (uint32_t i = 0; i < packet_count; i++) {
        int len = snprintf(
            payload,
            sizeof(payload),
            "PING uptime_ms=%lu",
            (unsigned long)(xTaskGetTickCount() * portTICK_PERIOD_MS)
        );
        int sent = sendto(s_sock, payload, (size_t)len, 0, (struct sockaddr *)&s_dest, sizeof(s_dest));
        if (sent < 0) {
            set_tx_status_rgb_led(16, 0, 0);
            ESP_LOGE(TAG, "burst send failed");
            break;
        }
        vTaskDelay(pdMS_TO_TICKS(interval_ms));
    }

    ESP_LOGI(TAG, "burst done: %lu packets x %lu ms", (unsigned long)packet_count, (unsigned long)interval_ms);
}
