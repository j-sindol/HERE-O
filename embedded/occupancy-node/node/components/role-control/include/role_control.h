#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"
#include "role_manager.h"

typedef esp_err_t (*role_control_role_change_callback_t)(node_role_t new_role);
typedef esp_err_t (*role_control_stop_callback_t)(void);
typedef void (*role_control_scan_active_callback_t)(bool active);

// Starts the SWITCH_ROLE command listener (port 5002) and periodic HELLO broadcaster (port 9000).
void role_control_start(node_role_t current_role);

// Returns true when provisioning/onboarding information is already stored in NVS.
bool role_control_is_onboarded(void);

// Consumes a one-shot boot role override staged before reboot. Returns true if an override was applied.
bool role_control_consume_boot_role_override(node_role_t *out_role);

// Starts a minimal STA connection path for discovery/onboarding without enabling CSI capture.
esp_err_t role_control_start_discovery_network(void);
esp_err_t role_control_stop_discovery_network(void);

// Copies the stored owning gateway serial into out_serial. Returns false if onboarding is incomplete.
bool role_control_get_device_serial(char *out_serial, size_t out_len);
bool role_control_get_esp_num(uint32_t *out_esp_num);
bool role_control_get_onboarding_wifi(char *out_ssid, size_t ssid_len,
                                      char *out_password, size_t password_len,
                                      char *out_bssid, size_t bssid_len);
esp_err_t role_control_request_wifi_reconnect(const char *reason, bool force_disconnect);
void role_control_mark_wifi_connected(void);
void role_control_mark_wifi_disconnected(void);

// Registers the application callback that applies TX/RX runtime changes without reboot.
void role_control_set_role_change_callback(role_control_role_change_callback_t callback);
void role_control_set_stop_callback(role_control_stop_callback_t callback);
void role_control_set_scan_active_callback(role_control_scan_active_callback_t callback);
void role_control_send_ready_for_tx(void);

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

// Returns the CSI burst sampling rate derived from the most recent SWITCH_ROLE interval_ms.
// Returns 0.0f if no valid interval has been synchronized yet.
float role_control_get_sampling_rate_hz(void);
