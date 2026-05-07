#pragma once

#include <stdint.h>
#include "esp_err.h"
#include "csi_measurement.h"

esp_err_t data_sender_init(void);
esp_err_t data_sender_deinit(void);
void data_sender_set_debug_logging(bool enabled);

// tx_mac: the current TX MAC, supplied by role_control via the SWITCH_ROLE command.
// unix_ms: NTP-corrected Unix timestamp in milliseconds; use role_control_get_unix_ms().
void data_sender_send_csi_summary(
    const csi_measurement_summary_t *summary,
    const uint8_t tx_mac[6],
    int64_t unix_ms
);
