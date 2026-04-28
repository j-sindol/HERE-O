#pragma once

#include <stdbool.h>
#include <stdint.h>
#include "role_manager.h"

// Starts the SWITCH_ROLE command listener (port 5002) and periodic HELLO broadcaster (port 9000).
void role_control_start(node_role_t current_role);

// Applies any persisted TX burst that was staged before an intentional role-switch reboot.
void role_control_resume_pending_state(void);

// Returns the tx_node_id from the most recent SWITCH_ROLE command.
// Used by data-uplink to populate the tx_node_id field in the CSI JSON payload.
uint8_t role_control_get_current_tx_node_id(void);

// Returns true only after a valid SWITCH_ROLE with both current_tx and server_time_ms
// has been received and applied locally.
bool role_control_has_sync(void);

// Returns a Unix-ms timestamp corrected by the server_time_ms from the last SWITCH_ROLE.
// Falls back to uptime-ms if no SWITCH_ROLE has been received yet.
int64_t role_control_get_unix_ms(void);
