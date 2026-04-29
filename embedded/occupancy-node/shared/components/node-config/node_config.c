#include "node_config.h"

// ── IMPORTANT ─────────────────────────────────────────────────────────────────
// Change node_id to a unique integer (1, 2, 3, ...) before flashing each device.
// The RPi uses this value in SWITCH_ROLE commands to identify TX/RX nodes.
// ──────────────────────────────────────────────────────────────────────────────
static const occupancy_node_identity_t NODE_IDENTITY = {
    .node_id = 1,
};

static const occupancy_ap_config_t AP_CONFIG = {
    .ssid           = "CSI_TEST_AP",
    .password       = "12345678",
    .channel        = 1,            // CH 1 per spec (2.4GHz, 20MHz BW)
    .authmode       = WIFI_AUTH_WPA2_PSK,
    .max_connection = 8,
};

static const occupancy_sta_config_t STA_CONFIG = {
    .ssid     = "CSI_TEST_AP",
    .password = "12345678",
    .channel  = 1,
};

static const occupancy_udp_config_t UDP_CONFIG = {
    .uplink_port    = 5001,   // RX → RPi CSI data
    .control_port   = 5002,   // RPi → ESP SWITCH_ROLE (broadcast)
    .discovery_port = 9000,   // ESP → RPi HELLO
    .startup_delay_ms = 2000,
};

static const occupancy_radio_config_t RADIO_CONFIG = {
    .wifi_channel      = 1,
    .disable_power_save = true,
};

static const occupancy_csi_debug_config_t CSI_DEBUG_CONFIG = {
    .mode         = OCCUPANCY_CSI_DEBUG_SAMPLE,
    .sample_pairs = 16,
};

static const occupancy_tx_debug_led_config_t TX_DEBUG_LED_CONFIG = {
    .enabled    = true,
    .gpio_num   = 48,
    .active_high = true,
};

static const occupancy_pairing_button_config_t PAIRING_BUTTON_CONFIG = {
    .enabled    = true,
    .gpio_num   = 0,
    .active_low = true,
};

const occupancy_node_identity_t *node_config_get_node_identity(void)
{
    return &NODE_IDENTITY;
}

const occupancy_ap_config_t *node_config_get_ap_config(void)
{
    return &AP_CONFIG;
}

const occupancy_sta_config_t *node_config_get_sta_config(void)
{
    return &STA_CONFIG;
}

const occupancy_udp_config_t *node_config_get_udp_config(void)
{
    return &UDP_CONFIG;
}

const occupancy_radio_config_t *node_config_get_radio_config(void)
{
    return &RADIO_CONFIG;
}

const occupancy_csi_debug_config_t *node_config_get_csi_debug_config(void)
{
    return &CSI_DEBUG_CONFIG;
}

const occupancy_tx_debug_led_config_t *node_config_get_tx_debug_led_config(void)
{
    return &TX_DEBUG_LED_CONFIG;
}

const occupancy_pairing_button_config_t *node_config_get_pairing_button_config(void)
{
    return &PAIRING_BUTTON_CONFIG;
}
