#pragma once

#include <stdint.h>
#include "esp_err.h"

// HT20: 64 subcarriers × 2 (I+Q) × 1 antenna = 128, ×2 for STBC = 256 max.
#define CSI_IQ_MAX_LEN 256

// Full CSI summary forwarded to the RPi via data-uplink.
// raw_csi carries the flat [I,Q,I,Q,...] array required by the D2D spec.
typedef struct {
    uint8_t rx_mac[6];                   // this node's canonical MAC
    uint8_t tx_mac[6];                   // TX AP BSSID (802.11 addr2)
    uint8_t rx_antenna_index;            // active RX antenna index reported by Wi-Fi metadata
    uint8_t n_antennas;                  // CSI capture chain count for this frame
    int8_t  rssi;
    int8_t  noise_floor;
    uint16_t sequence_number;
    int     csi_len;                     // actual number of valid bytes in raw_csi
    int8_t  raw_csi[CSI_IQ_MAX_LEN];    // [I,Q,I,Q,...] flat array
} csi_measurement_summary_t;

typedef void (*csi_measurement_callback_t)(const csi_measurement_summary_t *summary);

esp_err_t csi_measurement_start(csi_measurement_callback_t callback);
esp_err_t csi_measurement_stop(void);
void csi_measurement_set_debug_logging(bool enabled);
