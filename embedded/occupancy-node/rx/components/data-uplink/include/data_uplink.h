#pragma once

#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"
#include "csi_measurement.h"

esp_err_t data_sender_init(void);
void data_sender_start_sequence_listener(void);
void data_sender_send_csi_summary(const csi_measurement_summary_t *summary);
