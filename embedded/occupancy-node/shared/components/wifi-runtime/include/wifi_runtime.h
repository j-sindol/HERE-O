#pragma once

#include <stdbool.h>

#include "esp_err.h"
#include "node_config.h"

typedef struct {
    char ssid[OCCUPANCY_WIFI_SSID_MAX_LEN];
    char password[OCCUPANCY_WIFI_PASSWORD_MAX_LEN];
    char bssid[18];
    bool bssid_set;
} wifi_runtime_sta_config_t;

esp_err_t wifi_runtime_ensure_started(const wifi_runtime_sta_config_t *config);
esp_err_t wifi_runtime_stop(void);
bool wifi_runtime_is_started(void);
bool wifi_runtime_is_connected(void);
