#pragma once

typedef enum {
    NODE_ROLE_RX = 0,
    NODE_ROLE_TX = 1,
} node_role_t;

// Reads role from NVS. Returns NODE_ROLE_RX if not set (safe default: RX does no harm on boot).
node_role_t role_manager_get(void);

// Persists role to NVS. Call before esp_restart() to take effect on next boot.
void role_manager_set(node_role_t role);

// Clears persisted role so next boot falls back to NODE_ROLE_RX.
void role_manager_clear(void);

const char *role_manager_role_name(node_role_t role);
