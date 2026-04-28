#pragma once

#include <stdint.h>

#include "esp_err.h"

// This summary is emitted only after the CSI callback has parsed and validated the 802.11 header.
typedef struct {
    uint8_t source_mac[6];
    int8_t rssi;
    uint16_t sequence_number;
    int csi_len;
} csi_measurement_summary_t;

typedef void (*csi_measurement_callback_t)(const csi_measurement_summary_t *summary);

esp_err_t csi_measurement_start(csi_measurement_callback_t callback);
