#include "node_sync.h"

#include <string.h>
#include <stdio.h>

static uint16_t s_last_sequence = 0;
static uint8_t s_tx_mac[6] = {0};
static bool s_has_tx_mac = false;

void node_sync_reset(void)
{
    s_last_sequence = 0;
    memset(s_tx_mac, 0, sizeof(s_tx_mac));
    s_has_tx_mac = false;
}

bool node_sync_extract_sequence(const char *payload, size_t payload_len, uint16_t *out_sequence)
{
    if (payload == NULL || out_sequence == NULL) {
        return false;
    }

    unsigned int sequence = 0;
    int parsed = sscanf(payload, "PING seq=%u", &sequence);
    if (parsed != 1) {
        return false;
    }

    if (payload_len == 0) {
        return false;
    }

    *out_sequence = (uint16_t)sequence;
    return true;
}

bool node_sync_extract_tx_mac(const char *payload, size_t payload_len, uint8_t out_mac[6])
{
    if (payload == NULL || out_mac == NULL || payload_len == 0) {
        return false;
    }

    unsigned int mac_parts[6] = {0};
    int parsed = sscanf(
        payload,
        "PING seq=%*u tx_mac=%02x:%02x:%02x:%02x:%02x:%02x",
        &mac_parts[0],
        &mac_parts[1],
        &mac_parts[2],
        &mac_parts[3],
        &mac_parts[4],
        &mac_parts[5]
    );

    if (parsed != 6) {
        return false;
    }

    for (int i = 0; i < 6; ++i) {
        out_mac[i] = (uint8_t)mac_parts[i];
    }

    return true;
}

void node_sync_record_last_sequence(uint16_t sequence)
{
    s_last_sequence = sequence;
}

uint16_t node_sync_get_last_sequence(void)
{
    return s_last_sequence;
}

void node_sync_record_tx_mac(const uint8_t mac[6])
{
    if (mac == NULL) {
        return;
    }

    memcpy(s_tx_mac, mac, sizeof(s_tx_mac));
    s_has_tx_mac = true;
}

bool node_sync_get_tx_mac(uint8_t out_mac[6])
{
    if (!s_has_tx_mac || out_mac == NULL) {
        return false;
    }

    memcpy(out_mac, s_tx_mac, sizeof(s_tx_mac));
    return true;
}
