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
#include "esp_log.h"
#include "esp_wifi.h"
#include "led_strip.h"
#include "lwip/sockets.h"

#include "node_config.h"
#include "role_control.h"
#include "wifi_runtime.h"

#if __has_include("secret.h")
#include "secret.h"
#endif

#ifndef OCCUPANCY_WIFI_HARD_ON
#define OCCUPANCY_WIFI_HARD_ON 0
#endif

#ifndef OCCUPANCY_WIFI_BSSID
#define OCCUPANCY_WIFI_BSSID ""
#endif

static const char *TAG = "signal_tx";
static const char *BURST_SIGNATURE = "HEREO_BURST_V1";
static int s_sock = -1;
static struct sockaddr_in s_dest = {0};
static led_strip_handle_t s_tx_status_rgb_led = NULL;
static bool s_scan_active = false;

static void build_sta_runtime_config(wifi_runtime_sta_config_t *config)
{
    const occupancy_sta_config_t *sta = node_config_get_sta_config();
    char ssid[OCCUPANCY_WIFI_SSID_MAX_LEN] = {0};
    char password[OCCUPANCY_WIFI_PASSWORD_MAX_LEN] = {0};
    char bssid[18] = {0};
    bool has_onboarding_wifi = role_control_get_onboarding_wifi(
        ssid, sizeof(ssid),
        password, sizeof(password),
        bssid, sizeof(bssid)
    );

    memset(config, 0, sizeof(*config));
    if (!OCCUPANCY_WIFI_HARD_ON && has_onboarding_wifi) {
        strncpy(config->ssid, ssid, sizeof(config->ssid) - 1);
        strncpy(config->password, password, sizeof(config->password) - 1);
        snprintf(config->bssid, sizeof(config->bssid), "%s", bssid);
        config->bssid_set = bssid[0] != '\0';
        return;
    }

    strncpy(config->ssid, sta->ssid, sizeof(config->ssid) - 1);
    strncpy(config->password, sta->password, sizeof(config->password) - 1);
    snprintf(config->bssid, sizeof(config->bssid), "%s", OCCUPANCY_WIFI_BSSID);
    config->bssid_set = OCCUPANCY_WIFI_BSSID[0] != '\0';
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
        .color_component_format = LED_STRIP_COLOR_COMPONENT_FMT_GRB,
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
    bool visible = on && s_scan_active;
    if (set_tx_status_rgb_led(0, visible ? 10 : 0, 0)) {
        return;
    }

    const occupancy_tx_debug_led_config_t *led = node_config_get_tx_debug_led_config();
    if (!led->enabled) {
        return;
    }

    int level = visible ? (led->active_high ? 1 : 0) : (led->active_high ? 0 : 1);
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

esp_err_t signal_transmitter_start(void)
{
    const occupancy_udp_config_t *udp = node_config_get_udp_config();
    const occupancy_radio_config_t *radio = node_config_get_radio_config();
    wifi_runtime_sta_config_t config = {0};
    build_sta_runtime_config(&config);

    esp_err_t err = wifi_runtime_ensure_started(&config);
    if (err != ESP_OK) {
        return err;
    }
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

    ESP_LOGI(
        TAG,
        "TX ready on RPi AP: ssid=%s ch=%u bssid=%s source=%s",
        config.ssid,
        node_config_get_sta_config()->channel,
        config.bssid,
        (!OCCUPANCY_WIFI_HARD_ON && role_control_is_onboarded()) ? "onboarding" : "secret.h"
    );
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
    memset(&s_dest, 0, sizeof(s_dest));
    ESP_LOGI(TAG, "TX runtime stopped");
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
            "%s uptime_ms=%lu",
            BURST_SIGNATURE,
            (unsigned long)(xTaskGetTickCount() * portTICK_PERIOD_MS)
        );
        sendto(s_sock, payload, (size_t)len, 0, (struct sockaddr *)&s_dest, sizeof(s_dest));
        set_debug_led_level(true);
        vTaskDelay(pdMS_TO_TICKS(interval_ms));
    }

    set_debug_led_level(true);
    ESP_LOGI(TAG, "burst done: %lu packets x %lu ms", (unsigned long)packet_count, (unsigned long)interval_ms);
}

void signal_transmitter_set_scan_active(bool active)
{
    s_scan_active = active;
    if (wifi_runtime_is_started()) {
        set_debug_led_level(true);
    } else {
        set_debug_led_level(false);
    }
    ESP_LOGI(TAG, "TX status LED scan_active=%s", active ? "true" : "false");
}
