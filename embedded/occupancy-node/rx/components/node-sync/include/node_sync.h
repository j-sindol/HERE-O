#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

void node_sync_reset(void);
bool node_sync_extract_sequence(const char *payload, size_t payload_len, uint16_t *out_sequence);
bool node_sync_extract_tx_mac(const char *payload, size_t payload_len, uint8_t out_mac[6]);
void node_sync_record_last_sequence(uint16_t sequence);
uint16_t node_sync_get_last_sequence(void);
void node_sync_record_tx_mac(const uint8_t mac[6]);
bool node_sync_get_tx_mac(uint8_t out_mac[6]);
