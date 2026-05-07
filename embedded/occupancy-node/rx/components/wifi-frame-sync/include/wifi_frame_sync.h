#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// Parsed subset of the 802.11 MAC header that the RX pipeline uses for CSI alignment.
typedef struct {
    uint8_t transmitter_mac[6];
    uint16_t sequence_number;
    uint16_t frame_control;
} wifi_frame_sync_frame_info_t;

void wifi_frame_sync_reset(void);
bool wifi_frame_sync_parse_header(
    const uint8_t *frame,
    size_t frame_len,
    wifi_frame_sync_frame_info_t *out_frame_info
);
void wifi_frame_sync_set_expected_transmitter(const uint8_t mac[6]);
bool wifi_frame_sync_get_expected_transmitter(uint8_t out_mac[6]);
bool wifi_frame_sync_is_expected_transmitter(const uint8_t mac[6]);
bool wifi_frame_sync_is_data_frame(const wifi_frame_sync_frame_info_t *frame_info);
bool wifi_frame_sync_has_burst_signature(const uint8_t *frame, size_t frame_len);
void wifi_frame_sync_record_frame(const wifi_frame_sync_frame_info_t *frame_info);
bool wifi_frame_sync_get_last_frame(wifi_frame_sync_frame_info_t *out_frame_info);
