#include "node_config.h"

// Keep the testbed configuration centralized so TX, RX, and the gateway-facing uplink stay aligned.
static const occupancy_ap_config_t AP_CONFIG = {
    .ssid = "CSI_TEST_AP",
    .password = "12345678",
    .channel = 11,
    .authmode = WIFI_AUTH_WPA2_PSK,
    .max_connection = 8,
};

static const occupancy_sta_config_t STA_CONFIG = {
    .ssid = "CSI_TEST_AP",
    .password = "12345678",
    .channel = 11,
};

static const occupancy_udp_config_t TX_UDP_CONFIG = {
    .destination_ip = "70.12.108.101",
    .destination_port = 1234,
    .startup_delay_ms = 3000,
    .send_interval_ms = 100,
};

static const occupancy_radio_config_t RADIO_CONFIG = {
    .wifi_channel = 11,
    .disable_power_save = true,
};

static const occupancy_csi_debug_config_t CSI_DEBUG_CONFIG = {
    .mode = OCCUPANCY_CSI_DEBUG_SAMPLE,
    .sample_pairs = 16,
};

static const occupancy_tx_debug_led_config_t TX_DEBUG_LED_CONFIG = {
    .enabled = true,
    .gpio_num = 48,
    .active_high = true,
};

const occupancy_ap_config_t *node_config_get_ap_config(void)
{
    return &AP_CONFIG;
}

const occupancy_sta_config_t *node_config_get_sta_config(void)
{
    return &STA_CONFIG;
}

const occupancy_udp_config_t *node_config_get_tx_udp_config(void)
{
    return &TX_UDP_CONFIG;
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
