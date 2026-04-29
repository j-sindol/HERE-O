#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "esp_wifi_types_generic.h"

#define OCCUPANCY_WIFI_SSID_MAX_LEN     32
#define OCCUPANCY_WIFI_PASSWORD_MAX_LEN 64
#define OCCUPANCY_IPV4_STR_MAX_LEN      16

// Each physical device must have a unique esp_num (1, 2, 3, ...).
// Change esp_num in node_config.c before flashing each device.
typedef struct {
    uint8_t esp_num;
} occupancy_node_identity_t;

typedef struct {
    char ssid[OCCUPANCY_WIFI_SSID_MAX_LEN];
    char password[OCCUPANCY_WIFI_PASSWORD_MAX_LEN];
    uint8_t channel;
    wifi_auth_mode_t authmode;
    uint8_t max_connection;
} occupancy_ap_config_t;

typedef struct {
    char ssid[OCCUPANCY_WIFI_SSID_MAX_LEN];
    char password[OCCUPANCY_WIFI_PASSWORD_MAX_LEN];
    uint8_t channel;
} occupancy_sta_config_t;

typedef struct {
    char rpi_ipv4[OCCUPANCY_IPV4_STR_MAX_LEN];
    uint16_t uplink_port;
    uint16_t control_port;
    uint16_t discovery_port;
    uint32_t startup_delay_ms;
} occupancy_udp_config_t;

typedef struct {
    uint8_t wifi_channel;
    bool disable_power_save;
} occupancy_radio_config_t;

typedef enum {
    OCCUPANCY_CSI_DEBUG_DISABLED = 0,
    OCCUPANCY_CSI_DEBUG_SAMPLE = 1,
    OCCUPANCY_CSI_DEBUG_FULL = 2,
} occupancy_csi_debug_mode_t;

typedef struct {
    occupancy_csi_debug_mode_t mode;
    uint16_t sample_pairs;
} occupancy_csi_debug_config_t;

typedef struct {
    bool enabled;
    int8_t gpio_num;
    bool active_high;
} occupancy_tx_debug_led_config_t;

typedef struct {
    bool enabled;
    int8_t gpio_num;
    bool active_low;
} occupancy_pairing_button_config_t;

const occupancy_node_identity_t *node_config_get_node_identity(void);
const occupancy_ap_config_t *node_config_get_ap_config(void);
const occupancy_sta_config_t *node_config_get_sta_config(void);
const occupancy_udp_config_t *node_config_get_udp_config(void);
const occupancy_radio_config_t *node_config_get_radio_config(void);
const occupancy_csi_debug_config_t *node_config_get_csi_debug_config(void);
const occupancy_tx_debug_led_config_t *node_config_get_tx_debug_led_config(void);
const occupancy_pairing_button_config_t *node_config_get_pairing_button_config(void);
