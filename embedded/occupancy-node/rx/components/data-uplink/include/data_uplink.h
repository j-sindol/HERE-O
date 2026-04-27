#pragma once

#include <stddef.h>
#include <stdint.h>

#include "esp_err.h"

#include "csi_measurement.h"

// The data uplink component forwards processed CSI summaries to the edge gateway over UDP.
esp_err_t data_sender_init(void);
void data_sender_send_csi_summary(const csi_measurement_summary_t *summary);
