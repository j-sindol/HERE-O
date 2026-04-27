#pragma once

#include "esp_err.h"

// The signal transmitter brings up the dedicated AP and generates periodic Wi-Fi traffic for CSI capture.
esp_err_t signal_transmitter_start(void);
