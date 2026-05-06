#pragma once

#include <stdbool.h>
#include <stdint.h>
#include "esp_err.h"
#include "role_manager.h"

// Starts the SWITCH_ROLE command listener (port 5002) and periodic HELLO broadcaster (port 9000).
void role_control_start(node_role_t current_role);

// Returns true when provisioning/onboarding information is already stored in NVS.
bool role_control_is_onboarded(void);

// Consumes a one-shot boot role override staged before reboot. Returns true if an override was applied.
bool role_control_consume_boot_role_override(node_role_t *out_role);

// Starts a minimal STA connection path for discovery/onboarding without enabling CSI capture.
esp_err_t role_control_start_discovery_network(void);

// Applies any persisted TX burst that was staged before an intentional role-switch reboot.
void role_control_resume_pending_state(void);

// Copies the TX device MAC from the most recent SWITCH_ROLE command.
// Used by data-uplink to populate the tx_mac field in the CSI JSON payload.
void role_control_get_current_tx_mac(uint8_t out_mac[6]);

// Returns true only after a valid SWITCH_ROLE with both current_tx_mac and server_time_ms
// has been received and applied locally.
bool role_control_has_sync(void);

// Returns a Unix-ms timestamp corrected by the server_time_ms from the last SWITCH_ROLE.
// Falls back to uptime-ms if no SWITCH_ROLE has been received yet.
int64_t role_control_get_unix_ms(void);
