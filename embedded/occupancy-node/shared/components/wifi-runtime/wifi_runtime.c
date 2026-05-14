#include "wifi_runtime.h"

#include <stdio.h>
#include <string.h>

#include "esp_event.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_wifi.h"

static const char *TAG = "wifi_runtime";

static esp_netif_t *s_sta_netif = NULL;
static bool s_wifi_initialized = false;
static bool s_wifi_started = false;
static bool s_wifi_connected = false;
static bool s_event_handler_registered = false;
static bool s_has_config = false;
static wifi_runtime_sta_config_t s_current_config = {0};

static bool sta_config_equals(
    const wifi_runtime_sta_config_t *left,
    const wifi_runtime_sta_config_t *right
)
{
    if (left == NULL || right == NULL) {
        return false;
    }

    return strcmp(left->ssid, right->ssid) == 0 &&
           strcmp(left->password, right->password) == 0 &&
           left->bssid_set == right->bssid_set &&
           strcmp(left->bssid, right->bssid) == 0;
}

static bool parse_mac_string(const char *text, uint8_t mac[6])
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

static void wifi_event_handler(void *arg, esp_event_base_t base, int32_t id, void *event_data)
{
    (void)arg;
    if (base != WIFI_EVENT) {
        return;
    }

    if (id == WIFI_EVENT_STA_START) {
        esp_err_t err = esp_wifi_connect();
        if (err != ESP_OK && err != ESP_ERR_WIFI_NOT_STARTED) {
            ESP_LOGW(TAG, "connect on start failed: %s", esp_err_to_name(err));
        }
        return;
    }

    if (id == WIFI_EVENT_STA_CONNECTED) {
        s_wifi_connected = true;
        wifi_event_sta_connected_t *ev = (wifi_event_sta_connected_t *)event_data;
        if (ev != NULL) {
            ESP_LOGI(TAG, "connected: bssid=" MACSTR " ch=%u", MAC2STR(ev->bssid), ev->channel);
        } else {
            ESP_LOGI(TAG, "connected");
        }
        return;
    }

    if (id == WIFI_EVENT_STA_DISCONNECTED) {
        s_wifi_connected = false;
        ESP_LOGW(TAG, "disconnected, retrying");
        esp_err_t err = esp_wifi_connect();
        if (err != ESP_OK && err != ESP_ERR_WIFI_NOT_STARTED) {
            ESP_LOGW(TAG, "reconnect failed: %s", esp_err_to_name(err));
        }
    }
}

static esp_err_t ensure_wifi_stack_initialized(void)
{
    esp_err_t err = esp_netif_init();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }

    err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }

    if (s_sta_netif == NULL) {
        s_sta_netif = esp_netif_create_default_wifi_sta();
        if (s_sta_netif == NULL) {
            return ESP_FAIL;
        }
    }

    if (!s_wifi_initialized) {
        wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
        err = esp_wifi_init(&init);
        if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
            return err;
        }
        s_wifi_initialized = true;
    }

    if (!s_event_handler_registered) {
        err = esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, NULL);
        if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
            return err;
        }
        s_event_handler_registered = true;
    }

    err = esp_wifi_set_mode(WIFI_MODE_STA);
    if (err != ESP_OK) {
        return err;
    }

    return ESP_OK;
}

esp_err_t wifi_runtime_ensure_started(const wifi_runtime_sta_config_t *config)
{
    if (config == NULL || config->ssid[0] == '\0') {
        return ESP_ERR_INVALID_ARG;
    }

    esp_err_t err = ensure_wifi_stack_initialized();
    if (err != ESP_OK) {
        return err;
    }

    bool config_changed = !s_has_config || !sta_config_equals(&s_current_config, config);
    if (config_changed) {
        wifi_config_t wifi_config = {.sta = {}};
        strncpy((char *)wifi_config.sta.ssid, config->ssid, sizeof(wifi_config.sta.ssid));
        strncpy((char *)wifi_config.sta.password, config->password, sizeof(wifi_config.sta.password));
        wifi_config.sta.scan_method = WIFI_ALL_CHANNEL_SCAN;
        wifi_config.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;

        if (config->bssid_set) {
            uint8_t bssid_bytes[6] = {0};
            if (parse_mac_string(config->bssid, bssid_bytes)) {
                memcpy(wifi_config.sta.bssid, bssid_bytes, sizeof(wifi_config.sta.bssid));
                wifi_config.sta.bssid_set = 1;
            }
        }

        err = esp_wifi_set_config(WIFI_IF_STA, &wifi_config);
        if (err != ESP_OK) {
            return err;
        }

        s_current_config = *config;
        s_has_config = true;
    }

    if (!s_wifi_started) {
        err = esp_wifi_start();
        if (err != ESP_OK && err != ESP_ERR_WIFI_CONN) {
            return err;
        }
        s_wifi_started = true;
        s_wifi_connected = false;
    } else if (config_changed) {
        s_wifi_connected = false;
        err = esp_wifi_disconnect();
        if (err != ESP_OK && err != ESP_ERR_WIFI_NOT_STARTED && err != ESP_ERR_WIFI_NOT_INIT) {
            ESP_LOGW(TAG, "disconnect before reconfigure failed: %s", esp_err_to_name(err));
        }
        err = esp_wifi_connect();
        if (err != ESP_OK && err != ESP_ERR_WIFI_NOT_STARTED) {
            return err;
        }
    }

    return ESP_OK;
}

esp_err_t wifi_runtime_stop(void)
{
    if (s_event_handler_registered) {
        esp_event_handler_unregister(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler);
        s_event_handler_registered = false;
    }

    if (s_wifi_started) {
        esp_wifi_stop();
        s_wifi_started = false;
    }

    if (s_wifi_initialized) {
        esp_wifi_deinit();
        s_wifi_initialized = false;
    }

    if (s_sta_netif != NULL) {
        esp_netif_destroy(s_sta_netif);
        s_sta_netif = NULL;
    }

    s_wifi_connected = false;
    s_has_config = false;
    memset(&s_current_config, 0, sizeof(s_current_config));
    return ESP_OK;
}

bool wifi_runtime_is_started(void)
{
    return s_wifi_started;
}

bool wifi_runtime_is_connected(void)
{
    return s_wifi_connected;
}
