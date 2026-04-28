#pragma once

#include "esp_err.h"

// Baseline storage currently validates the namespace and leaves room for future persisted calibration values.
esp_err_t baseline_storage_init(void);
