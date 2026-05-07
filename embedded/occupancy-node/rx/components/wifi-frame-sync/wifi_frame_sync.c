#include "wifi_frame_sync.h"

#include <string.h>

enum {
    IEEE80211_MIN_HEADER_LEN = 24,
    IEEE80211_ADDR2_OFFSET = 10,
    IEEE80211_SEQUENCE_CONTROL_OFFSET = 22,
    IEEE80211_SEQUENCE_NUMBER_SHIFT = 4,
    IEEE80211_FRAME_TYPE_SHIFT = 2,
    IEEE80211_FRAME_TYPE_MASK = 0x3,
    IEEE80211_FRAME_TYPE_DATA = 0x2,
};

static const char BURST_SIGNATURE[] = "HEREO_BURST_V1";

// The connected AP BSSID is the only transmitter that should be accepted by this RX node.
static uint8_t s_expected_tx_mac[6] = {0};
static bool s_has_expected_tx_mac = false;

// The most recent parsed frame is cached for debugging and downstream inspection.
static wifi_frame_sync_frame_info_t s_last_frame = {0};
static bool s_has_last_frame = false;

void wifi_frame_sync_reset(void)
{
    memset(s_expected_tx_mac, 0, sizeof(s_expected_tx_mac));
    s_has_expected_tx_mac = false;
    memset(&s_last_frame, 0, sizeof(s_last_frame));
    s_has_last_frame = false;
}

bool wifi_frame_sync_parse_header(
    const uint8_t *frame,
    size_t frame_len,
    wifi_frame_sync_frame_info_t *out_frame_info
)
{
    if (frame == NULL || out_frame_info == NULL || frame_len < IEEE80211_MIN_HEADER_LEN) {
        return false;
    }

    // The 802.11 frame control and sequence control fields are little-endian.
    uint16_t frame_control = (uint16_t)frame[0] | ((uint16_t)frame[1] << 8);
    uint16_t sequence_control = (uint16_t)frame[IEEE80211_SEQUENCE_CONTROL_OFFSET]
        | ((uint16_t)frame[IEEE80211_SEQUENCE_CONTROL_OFFSET + 1] << 8);

    memcpy(
        out_frame_info->transmitter_mac,
        frame + IEEE80211_ADDR2_OFFSET,
        sizeof(out_frame_info->transmitter_mac)
    );
    out_frame_info->sequence_number = sequence_control >> IEEE80211_SEQUENCE_NUMBER_SHIFT;
    out_frame_info->frame_control = frame_control;
    return true;
}

void wifi_frame_sync_set_expected_transmitter(const uint8_t mac[6])
{
    if (mac == NULL) {
        return;
    }

    memcpy(s_expected_tx_mac, mac, sizeof(s_expected_tx_mac));
    s_has_expected_tx_mac = true;
}

bool wifi_frame_sync_get_expected_transmitter(uint8_t out_mac[6])
{
    if (!s_has_expected_tx_mac || out_mac == NULL) {
        return false;
    }

    memcpy(out_mac, s_expected_tx_mac, sizeof(s_expected_tx_mac));
    return true;
}

bool wifi_frame_sync_is_expected_transmitter(const uint8_t mac[6])
{
    if (!s_has_expected_tx_mac || mac == NULL) {
        return false;
    }

    return memcmp(mac, s_expected_tx_mac, sizeof(s_expected_tx_mac)) == 0;
}

bool wifi_frame_sync_is_data_frame(const wifi_frame_sync_frame_info_t *frame_info)
{
    if (frame_info == NULL) {
        return false;
    }

    return ((frame_info->frame_control >> IEEE80211_FRAME_TYPE_SHIFT) & IEEE80211_FRAME_TYPE_MASK)
        == IEEE80211_FRAME_TYPE_DATA;
}

bool wifi_frame_sync_has_burst_signature(const uint8_t *frame, size_t frame_len)
{
    size_t signature_len = sizeof(BURST_SIGNATURE) - 1;
    if (frame == NULL || frame_len < signature_len || frame_len < IEEE80211_MIN_HEADER_LEN) {
        return false;
    }

    for (size_t i = IEEE80211_MIN_HEADER_LEN; i + signature_len <= frame_len; i++) {
        if (memcmp(frame + i, BURST_SIGNATURE, signature_len) == 0) {
            return true;
        }
    }

    return false;
}

void wifi_frame_sync_record_frame(const wifi_frame_sync_frame_info_t *frame_info)
{
    if (frame_info == NULL) {
        return;
    }

    s_last_frame = *frame_info;
    s_has_last_frame = true;
}

bool wifi_frame_sync_get_last_frame(wifi_frame_sync_frame_info_t *out_frame_info)
{
    if (!s_has_last_frame || out_frame_info == NULL) {
        return false;
    }

    *out_frame_info = s_last_frame;
    return true;
}
