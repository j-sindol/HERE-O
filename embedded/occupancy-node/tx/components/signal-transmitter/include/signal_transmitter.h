#pragma once

#include <stdint.h>
#include "esp_err.h"

// Initialises the STA connection to the owning RPi AP and the UDP socket.
// TX only sends on explicit RPi SWITCH_ROLE command (Leader-Follower principle).
esp_err_t signal_transmitter_start(void);
esp_err_t signal_transmitter_stop(void);

// Sends exactly `packet_count` UDP frames spaced `interval_ms` ms apart.
// Called by role_control after guard_time_ms delay following a SWITCH_ROLE command.
void signal_transmitter_send_burst(uint32_t packet_count, uint32_t interval_ms);
void signal_transmitter_set_scan_active(bool active);
