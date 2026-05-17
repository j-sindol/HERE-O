#include "role_control.h"

#include <stdbool.h>
#include <ctype.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

#include "cJSON.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/gpio.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_system.h"
#include "esp_wifi.h"
#include "lwip/sockets.h"
#include "nvs.h"

#include "node_config.h"
#include "role_manager.h"
#include "signal_transmitter.h"

#define HELLO_INTERVAL_MS 10000
#define BUTTON_EVENT_REPEAT_COUNT 3
#define BUTTON_EVENT_REPEAT_INTERVAL_MS 120
#define TX_HELLO_ADVERTISE_WINDOW_MS 15000
#define PAIRING_POLL_MS 50
#define PAIRING_DEBOUNCE_MS 80
#define PAIRING_LONG_PRESS_MS 3000
#define CMD_BUF_SIZE 512
#define SOCKET_RETRY_DELAY_MS 1000
#define SOCKET_RECREATE_DELAY_MS 50
#define ROLE_HELLO_STACK_BYTES 4096
#define TX_BURST_STACK_BYTES 4096

#define ROLE_CTRL_NAMESPACE "role_ctrl"
#define KEY_PENDING_VALID "pending"
#define KEY_PENDING_TX_MAC "tx_mac"
#define KEY_PENDING_PKT_COUNT "pkt_cnt"
#define KEY_PENDING_INTERVAL_MS "int_ms"
#define KEY_PENDING_GUARD_MS "guard_ms"
#define KEY_BOOT_ROLE_VALID "boot_role_valid"
#define KEY_BOOT_ROLE "boot_role"
#define KEY_ONBOARD_STATE "ob_state"
#define KEY_ONBOARD_SSID "ssid"
#define KEY_ONBOARD_PASS "password"
#define KEY_ONBOARD_BSSID "bssid"
#define KEY_ONBOARD_SERIAL "device_serial"
#define KEY_ONBOARD_ESP_NUM "esp_num"

static const char *TAG = "role_ctrl";
static node_role_t s_role;
static bool s_discovery_network_started = false;
static esp_netif_t *s_discovery_sta_netif = NULL;
static role_control_role_change_callback_t s_role_change_callback = NULL;
static role_control_csi_ready_provider_t s_csi_ready_provider = NULL;
static volatile bool s_temp_tx_advertise = false;
static volatile TickType_t s_temp_tx_advertise_until = 0;
static portMUX_TYPE s_listener_sock_mux = portMUX_INITIALIZER_UNLOCKED;
static int s_command_listener_sock = -1;
static int s_discovery_listener_sock = -1;
static volatile bool s_command_listener_recreate_requested = false;
static portMUX_TYPE s_ready_for_tx_mux = portMUX_INITIALIZER_UNLOCKED;
static bool s_ready_for_tx_pending = false;
static uint8_t s_ready_for_tx_mac[6] = {0};
static uint32_t s_ready_for_tx_switch_id = 0;

static void send_hello(void);
static void send_onboarding_request(void);
static void send_ready_for_tx(const uint8_t tx_mac[6], uint32_t switch_id);

static void track_listener_socket(int *slot, int sock)
{
    taskENTER_CRITICAL(&s_listener_sock_mux);
    *slot = sock;
    taskEXIT_CRITICAL(&s_listener_sock_mux);
}

static bool release_listener_socket(int *slot, int sock)
{
    bool should_close = false;
    taskENTER_CRITICAL(&s_listener_sock_mux);
    if (*slot == sock) {
        *slot = -1;
        should_close = true;
    }
    taskEXIT_CRITICAL(&s_listener_sock_mux);
    return should_close;
}

static void close_tracked_listener_socket(int *slot)
{
    int sock = -1;
    taskENTER_CRITICAL(&s_listener_sock_mux);
    sock = *slot;
    *slot = -1;
    taskEXIT_CRITICAL(&s_listener_sock_mux);

    if (sock >= 0) {
        close(sock);
    }
}

static void close_listener_sockets_for_role_change(void)
{
    // Close listener sockets before Wi-Fi deinit/reinit. Keeping the command
    // socket alive across the transition can leave queued lwIP pbufs tied to
    // the old netif and panic on the next recvfrom(). The command listener is
    // executing this handler, so mark it to leave the inner loop immediately
    // after the current command is processed and bind a fresh socket.
    s_command_listener_recreate_requested = true;
    close_tracked_listener_socket(&s_command_listener_sock);
    close_tracked_listener_socket(&s_discovery_listener_sock);
    vTaskDelay(pdMS_TO_TICKS(SOCKET_RECREATE_DELAY_MS));
}

static void clear_pending_ready_for_tx(void)
{
    taskENTER_CRITICAL(&s_ready_for_tx_mux);
    s_ready_for_tx_pending = false;
    memset(s_ready_for_tx_mac, 0, sizeof(s_ready_for_tx_mac));
    s_ready_for_tx_switch_id = 0;
    taskEXIT_CRITICAL(&s_ready_for_tx_mux);
}

static void stage_ready_for_tx(const uint8_t tx_mac[6], uint32_t switch_id)
{
    taskENTER_CRITICAL(&s_ready_for_tx_mux);
    memcpy(s_ready_for_tx_mac, tx_mac, sizeof(s_ready_for_tx_mac));
    s_ready_for_tx_switch_id = switch_id;
    s_ready_for_tx_pending = true;
    taskEXIT_CRITICAL(&s_ready_for_tx_mux);
    ESP_LOGI(TAG, "READY_FOR_TX staged until CSI-ready: id=%lu tx=" MACSTR,
             (unsigned long)switch_id,
             MAC2STR(tx_mac));
}

static void send_ready_for_tx_when_csi_ready(const uint8_t tx_mac[6], uint32_t switch_id)
{
    if (s_csi_ready_provider != NULL && s_csi_ready_provider()) {
        clear_pending_ready_for_tx();
        ESP_LOGI(TAG, "CSI already ready -> READY_FOR_TX now: id=%lu tx=" MACSTR,
                 (unsigned long)switch_id,
                 MAC2STR(tx_mac));
        send_ready_for_tx(tx_mac, switch_id);
        return;
    }

    stage_ready_for_tx(tx_mac, switch_id);
}

static uint8_t s_current_tx_mac[6] = {0};
static volatile int64_t s_server_time_ms_at_sync = 0;
static volatile TickType_t s_local_ticks_at_sync = 0;
static volatile bool s_has_switch_role_sync = false;

typedef struct {
    uint8_t tx_mac[6];
    uint32_t packet_count;
    uint32_t interval_ms;
    uint32_t guard_time_ms;
} burst_args_t;

typedef enum {
    ONBOARDING_STATE_UNPROVISIONED = 0,
    ONBOARDING_STATE_PAIRED_RX = 1,
    ONBOARDING_STATE_INITIAL_TX = 2,
} onboarding_state_t;

typedef struct {
    char ssid[OCCUPANCY_WIFI_SSID_MAX_LEN];
    char password[OCCUPANCY_WIFI_PASSWORD_MAX_LEN];
    char bssid[18];
    char device_serial[32];
    uint32_t esp_num;
} onboarding_record_t;

static bool get_canonical_mac(uint8_t mac[6])
{
    return esp_read_mac(mac, ESP_MAC_WIFI_STA) == ESP_OK;
}

static bool parse_mac_string(const char *text, uint8_t mac[6])
{
    unsigned int parts[6] = {0};
    if (text == NULL || mac == NULL) {
        return false;
    }

    if (sscanf(text, "%2x:%2x:%2x:%2x:%2x:%2x",
               &parts[0], &parts[1], &parts[2],
               &parts[3], &parts[4], &parts[5]) != 6) {
        return false;
    }

    for (int i = 0; i < 6; i++) {
        mac[i] = (uint8_t)parts[i];
    }
    return true;
}

static bool mac_equals(const uint8_t a[6], const uint8_t b[6])
{
    return memcmp(a, b, 6) == 0;
}

static void lowercase_copy(char *dst, size_t dst_size, const char *src)
{
    if (dst == NULL || dst_size == 0) {
        return;
    }

    size_t i = 0;
    if (src != NULL) {
        for (; i + 1 < dst_size && src[i] != '\0'; i++) {
            dst[i] = (char)tolower((unsigned char)src[i]);
        }
    }
    dst[i] = '\0';
}

static void format_mac_string(const uint8_t mac[6], char out[18])
{
    snprintf(out, 18, MACSTR, MAC2STR(mac));
}

static const char *onboarding_state_name(onboarding_state_t state)
{
    switch (state) {
        case ONBOARDING_STATE_PAIRED_RX:
            return "PAIRED_RX";
        case ONBOARDING_STATE_INITIAL_TX:
            return "INITIAL_TX";
        case ONBOARDING_STATE_UNPROVISIONED:
        default:
            return "UNPROVISIONED";
    }
}

static int open_broadcast_socket(void)
{
    int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
    if (sock < 0) {
        ESP_LOGE(TAG, "broadcast socket creation failed");
        return -1;
    }

    int enabled = 1;
    if (setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &enabled, sizeof(enabled)) < 0) {
        ESP_LOGE(TAG, "failed to enable SO_BROADCAST");
        close(sock);
        return -1;
    }

    return sock;
}

static void log_task_create_failure(const char *task_name)
{
    ESP_LOGE(TAG, "failed to create task: %s", task_name);
}

static node_role_t advertised_role(void)
{
    if (s_temp_tx_advertise && xTaskGetTickCount() <= s_temp_tx_advertise_until) {
        return NODE_ROLE_TX;
    }

    s_temp_tx_advertise = false;
    return s_role;
}

static void clear_temp_tx_advertise(void)
{
    s_temp_tx_advertise = false;
    s_temp_tx_advertise_until = 0;
}

static void start_temp_tx_advertise(void)
{
    s_temp_tx_advertise = true;
    s_temp_tx_advertise_until = xTaskGetTickCount() + pdMS_TO_TICKS(TX_HELLO_ADVERTISE_WINDOW_MS);
    ESP_LOGI(TAG, "temporary TX HELLO advertise enabled for %u ms", TX_HELLO_ADVERTISE_WINDOW_MS);
}

static esp_err_t stage_boot_role_override(node_role_t role)
{
    nvs_handle_t handle;
    esp_err_t err = nvs_open(ROLE_CTRL_NAMESPACE, NVS_READWRITE, &handle);
    if (err != ESP_OK) {
        return err;
    }

    err = nvs_set_u8(handle, KEY_BOOT_ROLE_VALID, 1);
    if (err != ESP_OK) goto exit;
    err = nvs_set_u8(handle, KEY_BOOT_ROLE, (uint8_t)role);
    if (err != ESP_OK) goto exit;
    err = nvs_commit(handle);

exit:
    nvs_close(handle);
    return err;
}

bool role_control_consume_boot_role_override(node_role_t *out_role)
{
    if (out_role == NULL) {
        return false;
    }

    nvs_handle_t handle;
    if (nvs_open(ROLE_CTRL_NAMESPACE, NVS_READWRITE, &handle) != ESP_OK) {
        return false;
    }

    uint8_t valid = 0;
    uint8_t role = 0;
    bool found =
        nvs_get_u8(handle, KEY_BOOT_ROLE_VALID, &valid) == ESP_OK &&
        valid == 1 &&
        nvs_get_u8(handle, KEY_BOOT_ROLE, &role) == ESP_OK;

    if (found) {
        *out_role = (node_role_t)role;
        nvs_erase_key(handle, KEY_BOOT_ROLE_VALID);
        nvs_erase_key(handle, KEY_BOOT_ROLE);
        nvs_commit(handle);
    }

    nvs_close(handle);
    return found;
}

static onboarding_state_t load_onboarding_state(void)
{
    nvs_handle_t handle;
    if (nvs_open(ROLE_CTRL_NAMESPACE, NVS_READONLY, &handle) != ESP_OK) {
        return ONBOARDING_STATE_UNPROVISIONED;
    }

    uint8_t value = (uint8_t)ONBOARDING_STATE_UNPROVISIONED;
    esp_err_t err = nvs_get_u8(handle, KEY_ONBOARD_STATE, &value);
    nvs_close(handle);
    if (err != ESP_OK || value > (uint8_t)ONBOARDING_STATE_INITIAL_TX) {
        return ONBOARDING_STATE_UNPROVISIONED;
    }

    return (onboarding_state_t)value;
}

static esp_err_t save_onboarding_record(const onboarding_record_t *record)
{
    if (record == NULL) {
        return ESP_ERR_INVALID_ARG;
    }

    nvs_handle_t handle;
    esp_err_t err = nvs_open(ROLE_CTRL_NAMESPACE, NVS_READWRITE, &handle);
    if (err != ESP_OK) {
        return err;
    }

    err = nvs_set_str(handle, KEY_ONBOARD_SSID, record->ssid);
    if (err != ESP_OK) goto exit;
    err = nvs_set_str(handle, KEY_ONBOARD_PASS, record->password);
    if (err != ESP_OK) goto exit;
    err = nvs_set_str(handle, KEY_ONBOARD_BSSID, record->bssid);
    if (err != ESP_OK) goto exit;
    err = nvs_set_str(handle, KEY_ONBOARD_SERIAL, record->device_serial);
    if (err != ESP_OK) goto exit;
    err = nvs_set_u32(handle, KEY_ONBOARD_ESP_NUM, record->esp_num);
    if (err != ESP_OK) goto exit;
    err = nvs_set_u8(handle, KEY_ONBOARD_STATE, (uint8_t)ONBOARDING_STATE_PAIRED_RX);
    if (err != ESP_OK) goto exit;
    err = nvs_commit(handle);

exit:
    nvs_close(handle);
    return err;
}

static bool load_onboarding_record(onboarding_record_t *out_record)
{
    if (out_record == NULL) {
        return false;
    }

    nvs_handle_t handle;
    if (nvs_open(ROLE_CTRL_NAMESPACE, NVS_READONLY, &handle) != ESP_OK) {
        return false;
    }

    size_t ssid_len = sizeof(out_record->ssid);
    size_t password_len = sizeof(out_record->password);
    size_t bssid_len = sizeof(out_record->bssid);
    size_t serial_len = sizeof(out_record->device_serial);

    bool ok =
        nvs_get_str(handle, KEY_ONBOARD_SSID, out_record->ssid, &ssid_len) == ESP_OK &&
        nvs_get_str(handle, KEY_ONBOARD_PASS, out_record->password, &password_len) == ESP_OK &&
        nvs_get_str(handle, KEY_ONBOARD_BSSID, out_record->bssid, &bssid_len) == ESP_OK &&
        nvs_get_str(handle, KEY_ONBOARD_SERIAL, out_record->device_serial, &serial_len) == ESP_OK &&
        nvs_get_u32(handle, KEY_ONBOARD_ESP_NUM, &out_record->esp_num) == ESP_OK;

    nvs_close(handle);
    return ok;
}

static void log_onboarding_record(const onboarding_record_t *record)
{
    if (record == NULL) {
        return;
    }

    ESP_LOGI(
        TAG,
        "onboarding saved: ssid=%s bssid=%s device_serial=%s esp_num=%lu",
        record->ssid,
        record->bssid,
        record->device_serial,
        (unsigned long)record->esp_num
    );
}

bool role_control_is_onboarded(void)
{
    return load_onboarding_state() != ONBOARDING_STATE_UNPROVISIONED;
}

bool role_control_get_device_serial(char *out_serial, size_t out_len)
{
    if (out_serial == NULL || out_len == 0) {
        return false;
    }

    onboarding_record_t record = {0};
    if (!load_onboarding_record(&record)) {
        out_serial[0] = '\0';
        return false;
    }

    strncpy(out_serial, record.device_serial, out_len - 1);
    out_serial[out_len - 1] = '\0';
    return true;
}

bool role_control_get_onboarding_wifi(char *out_ssid, size_t ssid_len,
                                      char *out_password, size_t password_len,
                                      char *out_bssid, size_t bssid_len)
{
    onboarding_record_t record = {0};
    if (!load_onboarding_record(&record)) {
        if (out_ssid && ssid_len > 0) out_ssid[0] = '\0';
        if (out_password && password_len > 0) out_password[0] = '\0';
        if (out_bssid && bssid_len > 0) out_bssid[0] = '\0';
        return false;
    }

    if (out_ssid != NULL && ssid_len > 0) {
        strncpy(out_ssid, record.ssid, ssid_len - 1);
        out_ssid[ssid_len - 1] = '\0';
    }
    if (out_password != NULL && password_len > 0) {
        strncpy(out_password, record.password, password_len - 1);
        out_password[password_len - 1] = '\0';
    }
    if (out_bssid != NULL && bssid_len > 0) {
        strncpy(out_bssid, record.bssid, bssid_len - 1);
        out_bssid[bssid_len - 1] = '\0';
    }
    return true;
}

void role_control_set_role_change_callback(role_control_role_change_callback_t callback)
{
    s_role_change_callback = callback;
}

void role_control_set_csi_ready_provider(role_control_csi_ready_provider_t provider)
{
    s_csi_ready_provider = provider;
}

void role_control_send_pending_ready_for_tx(void)
{
    uint8_t tx_mac[6] = {0};
    uint32_t switch_id = 0;
    bool pending = false;

    taskENTER_CRITICAL(&s_ready_for_tx_mux);
    if (s_ready_for_tx_pending) {
        memcpy(tx_mac, s_ready_for_tx_mac, sizeof(tx_mac));
        switch_id = s_ready_for_tx_switch_id;
        s_ready_for_tx_pending = false;
        memset(s_ready_for_tx_mac, 0, sizeof(s_ready_for_tx_mac));
        s_ready_for_tx_switch_id = 0;
        pending = true;
    }
    taskEXIT_CRITICAL(&s_ready_for_tx_mux);

    if (pending) {
        ESP_LOGI(TAG, "CSI-ready barrier satisfied -> READY_FOR_TX: id=%lu tx=" MACSTR,
                 (unsigned long)switch_id,
                 MAC2STR(tx_mac));
        send_ready_for_tx(tx_mac, switch_id);
    }
}

static void discovery_wifi_event_handler(void *arg, esp_event_base_t base, int32_t id, void *event_data)
{
    (void)arg;
    (void)event_data;

    if (base != WIFI_EVENT) {
        return;
    }

    if (id == WIFI_EVENT_STA_START) {
        if (!s_discovery_network_started) {
            return;
        }
        esp_err_t err = esp_wifi_connect();
        if (err != ESP_OK && err != ESP_ERR_WIFI_NOT_STARTED) {
            ESP_LOGE(TAG, "discovery connect failed on start: %s", esp_err_to_name(err));
        }
    } else if (id == WIFI_EVENT_STA_CONNECTED) {
        ESP_LOGI(TAG, "discovery network connected");
    } else if (id == WIFI_EVENT_STA_DISCONNECTED) {
        if (!s_discovery_network_started) {
            return;
        }
        ESP_LOGW(TAG, "discovery network disconnected, retrying");
        esp_err_t err = esp_wifi_connect();
        if (err != ESP_OK && err != ESP_ERR_WIFI_NOT_STARTED) {
            ESP_LOGE(TAG, "discovery reconnect failed: %s", esp_err_to_name(err));
        }
    }
}

static void discovery_ip_event_handler(void *arg, esp_event_base_t base, int32_t id, void *event_data)
{
    (void)arg;
    (void)event_data;

    if (base != IP_EVENT || id != IP_EVENT_STA_GOT_IP || !s_discovery_network_started) {
        return;
    }

    if (load_onboarding_state() == ONBOARDING_STATE_UNPROVISIONED) {
        ESP_LOGI(TAG, "discovery got IP -> auto onboarding request");
        send_onboarding_request();
    }
}

static bool control_device_serial_matches(const cJSON *root, const char *context, bool required)
{
    char stored_serial[32] = {0};
    bool onboarded = role_control_get_device_serial(stored_serial, sizeof(stored_serial));
    cJSON *j_device_serial = cJSON_GetObjectItemCaseSensitive(root, "device_serial");

    if (!onboarded) {
        return true;
    }

    if (!cJSON_IsString(j_device_serial)) {
        if (required) {
            ESP_LOGW(TAG, "%s: missing device_serial", context);
            return false;
        }
        return true;
    }

    char incoming_serial[32] = {0};
    lowercase_copy(incoming_serial, sizeof(incoming_serial), j_device_serial->valuestring);
    if (strcmp(stored_serial, incoming_serial) != 0) {
        ESP_LOGI(TAG, "%s: ignored for device_serial=%s", context, j_device_serial->valuestring);
        return false;
    }

    return true;
}

esp_err_t role_control_start_discovery_network(void)
{
    if (s_discovery_network_started) {
        return ESP_OK;
    }

    const occupancy_sta_config_t *sta = node_config_get_sta_config();
    esp_err_t err = esp_netif_init();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }
    err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }
    if (s_discovery_sta_netif == NULL) {
        s_discovery_sta_netif = esp_netif_create_default_wifi_sta();
    }

    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    err = esp_wifi_init(&init);
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &discovery_wifi_event_handler, NULL));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, &discovery_ip_event_handler, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));

    wifi_config_t cfg = {.sta = {}};
    strncpy((char *)cfg.sta.ssid, sta->ssid, sizeof(cfg.sta.ssid));
    strncpy((char *)cfg.sta.password, sta->password, sizeof(cfg.sta.password));
    cfg.sta.scan_method = WIFI_ALL_CHANNEL_SCAN;
    cfg.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;

    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &cfg));
    ESP_ERROR_CHECK(esp_wifi_start());
    s_discovery_network_started = true;

    ESP_LOGI(TAG, "discovery network connecting to AP: ssid=%s ch=%u", sta->ssid, sta->channel);
    return ESP_OK;
}

esp_err_t role_control_stop_discovery_network(void)
{
    if (!s_discovery_network_started && s_discovery_sta_netif == NULL) {
        return ESP_OK;
    }

    s_discovery_network_started = false;
    esp_event_handler_unregister(WIFI_EVENT, ESP_EVENT_ANY_ID, &discovery_wifi_event_handler);
    esp_event_handler_unregister(IP_EVENT, IP_EVENT_STA_GOT_IP, &discovery_ip_event_handler);
    esp_wifi_stop();
    esp_wifi_deinit();

    if (s_discovery_sta_netif != NULL) {
        esp_netif_destroy(s_discovery_sta_netif);
        s_discovery_sta_netif = NULL;
    }
    ESP_LOGI(TAG, "discovery network stopped");
    return ESP_OK;
}

static void sync_server_time(int64_t server_time_ms)
{
    if (server_time_ms <= 0) {
        return;
    }

    s_server_time_ms_at_sync = server_time_ms;
    s_local_ticks_at_sync = xTaskGetTickCount();
}

static void clear_switch_role_sync(void)
{
    s_has_switch_role_sync = false;
    memset(s_current_tx_mac, 0, sizeof(s_current_tx_mac));
    clear_pending_ready_for_tx();
}

static esp_err_t persist_pending_tx_burst(const burst_args_t *args)
{
    nvs_handle_t handle;
    esp_err_t err = nvs_open(ROLE_CTRL_NAMESPACE, NVS_READWRITE, &handle);
    if (err != ESP_OK) {
        return err;
    }

    err = nvs_set_u8(handle, KEY_PENDING_VALID, 1);
    if (err != ESP_OK) goto exit;
    char tx_mac_str[18];
    format_mac_string(args->tx_mac, tx_mac_str);
    err = nvs_set_str(handle, KEY_PENDING_TX_MAC, tx_mac_str);
    if (err != ESP_OK) goto exit;
    err = nvs_set_u32(handle, KEY_PENDING_PKT_COUNT, args->packet_count);
    if (err != ESP_OK) goto exit;
    err = nvs_set_u32(handle, KEY_PENDING_INTERVAL_MS, args->interval_ms);
    if (err != ESP_OK) goto exit;
    err = nvs_set_u32(handle, KEY_PENDING_GUARD_MS, args->guard_time_ms);
    if (err != ESP_OK) goto exit;
    err = nvs_commit(handle);

exit:
    nvs_close(handle);
    return err;
}

static void clear_pending_tx_burst(void)
{
    nvs_handle_t handle;
    if (nvs_open(ROLE_CTRL_NAMESPACE, NVS_READWRITE, &handle) != ESP_OK) {
        return;
    }

    nvs_erase_key(handle, KEY_PENDING_VALID);
    nvs_erase_key(handle, KEY_PENDING_TX_MAC);
    nvs_erase_key(handle, KEY_PENDING_PKT_COUNT);
    nvs_erase_key(handle, KEY_PENDING_INTERVAL_MS);
    nvs_erase_key(handle, KEY_PENDING_GUARD_MS);
    nvs_commit(handle);
    nvs_close(handle);
}

static void send_button_event(void);
static void send_onboarding_request(void);

static void clear_role_control_state(void)
{
    nvs_handle_t h;
    if (nvs_open(ROLE_CTRL_NAMESPACE, NVS_READWRITE, &h) != ESP_OK) {
        return;
    }
    nvs_erase_key(h, KEY_PENDING_VALID);
    nvs_erase_key(h, KEY_PENDING_TX_MAC);
    nvs_erase_key(h, KEY_PENDING_PKT_COUNT);
    nvs_erase_key(h, KEY_PENDING_INTERVAL_MS);
    nvs_erase_key(h, KEY_PENDING_GUARD_MS);
    nvs_erase_key(h, KEY_BOOT_ROLE_VALID);
    nvs_erase_key(h, KEY_BOOT_ROLE);
    nvs_erase_key(h, KEY_ONBOARD_STATE);
    nvs_erase_key(h, KEY_ONBOARD_SSID);
    nvs_erase_key(h, KEY_ONBOARD_PASS);
    nvs_erase_key(h, KEY_ONBOARD_BSSID);
    nvs_erase_key(h, KEY_ONBOARD_SERIAL);
    nvs_erase_key(h, KEY_ONBOARD_ESP_NUM);
    nvs_commit(h);
    nvs_close(h);
    ESP_LOGI(TAG, "role control state cleared from NVS");
}

static bool load_pending_tx_burst(burst_args_t *out_args)
{
    nvs_handle_t handle;
    if (nvs_open(ROLE_CTRL_NAMESPACE, NVS_READONLY, &handle) != ESP_OK) {
        return false;
    }

    uint8_t valid = 0;
    char tx_mac_str[18] = {0};
    size_t tx_mac_len = sizeof(tx_mac_str);
    uint32_t packet_count = 0;
    uint32_t interval_ms = 0;
    uint32_t guard_time_ms = 0;

    bool ok =
        nvs_get_u8(handle, KEY_PENDING_VALID, &valid) == ESP_OK &&
        valid == 1 &&
        nvs_get_str(handle, KEY_PENDING_TX_MAC, tx_mac_str, &tx_mac_len) == ESP_OK &&
        nvs_get_u32(handle, KEY_PENDING_PKT_COUNT, &packet_count) == ESP_OK &&
        nvs_get_u32(handle, KEY_PENDING_INTERVAL_MS, &interval_ms) == ESP_OK &&
        nvs_get_u32(handle, KEY_PENDING_GUARD_MS, &guard_time_ms) == ESP_OK;

    nvs_close(handle);

    if (!ok || out_args == NULL) {
        return false;
    }

    if (!parse_mac_string(tx_mac_str, out_args->tx_mac)) {
        return false;
    }
    out_args->packet_count = packet_count;
    out_args->interval_ms = interval_ms;
    out_args->guard_time_ms = guard_time_ms;
    return true;
}

static void burst_task(void *pv)
{
    burst_args_t *args = (burst_args_t *)pv;
    vTaskDelay(pdMS_TO_TICKS(args->guard_time_ms));
    signal_transmitter_send_burst(args->packet_count, args->interval_ms);
    send_hello();
    ESP_LOGI(TAG, "TX burst complete -> HELLO(role=TX) sent");
    free(args);
    vTaskDelete(NULL);
}

static void schedule_tx_burst(const uint8_t tx_mac[6], uint32_t packet_count, uint32_t interval_ms, uint32_t guard_time_ms)
{
    memcpy(s_current_tx_mac, tx_mac, sizeof(s_current_tx_mac));

    burst_args_t *args = malloc(sizeof(burst_args_t));
    if (args == NULL) {
        ESP_LOGE(TAG, "failed to allocate burst args");
        return;
    }

    memcpy(args->tx_mac, tx_mac, sizeof(args->tx_mac));
    args->packet_count = packet_count;
    args->interval_ms = interval_ms;
    args->guard_time_ms = guard_time_ms;
    xTaskCreate(burst_task, "tx_burst", TX_BURST_STACK_BYTES, args, 5, NULL);
}

static void restart_with_role(node_role_t new_role, const burst_args_t *pending_burst, bool persist_role)
{
    if (pending_burst != NULL && new_role == NODE_ROLE_TX) {
        ESP_ERROR_CHECK(persist_pending_tx_burst(pending_burst));
    } else {
        clear_pending_tx_burst();
    }

    if (persist_role) {
        role_manager_set(new_role);
    } else {
        ESP_ERROR_CHECK(stage_boot_role_override(new_role));
    }
    s_role = new_role;
    ESP_LOGI(TAG, "restarting to apply role=%s (persist=%s)",
             role_manager_role_name(new_role),
             persist_role ? "true" : "false");
    vTaskDelay(pdMS_TO_TICKS(100));
    esp_restart();
}

static esp_err_t apply_role_change(node_role_t new_role, const burst_args_t *pending_burst, bool persist_role)
{
    if (new_role == NODE_ROLE_TX) {
        clear_pending_ready_for_tx();
    }

    if (pending_burst != NULL && new_role == NODE_ROLE_TX) {
        clear_pending_tx_burst();
    } else {
        clear_pending_tx_burst();
    }

    if (persist_role) {
        role_manager_set(new_role);
    }

    if (s_role == NODE_ROLE_TX && new_role == NODE_ROLE_RX) {
        ESP_LOGW(TAG, "TX -> RX requires reboot to restore fresh CSI driver state");
        restart_with_role(new_role, pending_burst, persist_role);
        return ESP_OK;
    }

    if (s_role_change_callback != NULL) {
        close_listener_sockets_for_role_change();
        esp_err_t err = s_role_change_callback(new_role);
        if (err != ESP_OK) {
            ESP_LOGE(TAG, "runtime role change failed -> fallback reboot (%s)", esp_err_to_name(err));
            restart_with_role(new_role, pending_burst, persist_role);
            return err;
        }

        s_role = new_role;
        ESP_LOGI(TAG, "role applied without reboot: %s (persist=%s)",
                 role_manager_role_name(new_role),
                 persist_role ? "true" : "false");

        if (pending_burst != NULL && new_role == NODE_ROLE_TX) {
            schedule_tx_burst(
                pending_burst->tx_mac,
                pending_burst->packet_count,
                pending_burst->interval_ms,
                pending_burst->guard_time_ms
            );
        }
        return ESP_OK;
    }

    restart_with_role(new_role, pending_burst, persist_role);
    return ESP_OK;
}

void role_control_get_current_tx_mac(uint8_t out_mac[6])
{
    if (out_mac != NULL) {
        memcpy(out_mac, s_current_tx_mac, 6);
    }
}

bool role_control_has_sync(void)
{
    return s_has_switch_role_sync;
}

int64_t role_control_get_unix_ms(void)
{
    if (s_server_time_ms_at_sync == 0) {
        return (int64_t)(xTaskGetTickCount() * portTICK_PERIOD_MS);
    }

    TickType_t elapsed = xTaskGetTickCount() - s_local_ticks_at_sync;
    return s_server_time_ms_at_sync + (int64_t)((uint64_t)elapsed * portTICK_PERIOD_MS);
}

static void send_hello(void)
{
    const occupancy_udp_config_t *udp = node_config_get_udp_config();

    uint8_t mac[6] = {0};
    if (!get_canonical_mac(mac)) {
        return;
    }

    int sock = open_broadcast_socket();
    if (sock < 0) {
        return;
    }

    struct sockaddr_in dest = {
        .sin_family = AF_INET,
        .sin_port = htons(udp->discovery_port),
        .sin_addr.s_addr = htonl(INADDR_BROADCAST),
    };

    char msg[96];
    int len = snprintf(
        msg,
        sizeof(msg),
        "{\"type\":\"HELLO\",\"role\":\"%s\",\"mac\":\"" MACSTR "\"}",
        role_manager_role_name(advertised_role()),
        MAC2STR(mac)
    );

    if (sendto(sock, msg, (size_t)len, 0, (struct sockaddr *)&dest, sizeof(dest)) < 0) {
        ESP_LOGE(TAG, "HELLO broadcast failed on port %u", udp->discovery_port);
        close(sock);
        return;
    }

    close(sock);
    ESP_LOGI(TAG, "HELLO: %s", msg);
}

static void send_ready_for_tx(const uint8_t tx_mac[6], uint32_t switch_id)
{
    const occupancy_udp_config_t *udp = node_config_get_udp_config();
    uint8_t mac[6] = {0};
    char device_serial[32] = {0};

    if (tx_mac == NULL ||
        !get_canonical_mac(mac) ||
        !role_control_get_device_serial(device_serial, sizeof(device_serial))) {
        return;
    }

    int sock = open_broadcast_socket();
    if (sock < 0) {
        return;
    }

    struct sockaddr_in dest = {
        .sin_family = AF_INET,
        .sin_port = htons(udp->discovery_port),
        .sin_addr.s_addr = htonl(INADDR_BROADCAST),
    };

    char msg[192];
    int len = snprintf(
        msg,
        sizeof(msg),
        "{\"type\":\"READY_FOR_TX\",\"switch_id\":%lu,\"mac\":\"" MACSTR "\",\"tx_mac\":\"" MACSTR "\",\"device_serial\":\"%s\"}",
        (unsigned long)switch_id,
        MAC2STR(mac),
        MAC2STR(tx_mac),
        device_serial
    );

    if (sendto(sock, msg, (size_t)len, 0, (struct sockaddr *)&dest, sizeof(dest)) < 0) {
        ESP_LOGE(TAG, "READY_FOR_TX broadcast failed on port %u", udp->discovery_port);
        close(sock);
        return;
    }

    close(sock);
    ESP_LOGI(TAG, "READY_FOR_TX: %s", msg);
}

static void send_button_event(void)
{
    const occupancy_udp_config_t *udp = node_config_get_udp_config();
    uint8_t mac[6] = {0};
    if (!get_canonical_mac(mac)) {
        return;
    }

    int sock = open_broadcast_socket();
    if (sock < 0) {
        return;
    }

    struct sockaddr_in dest = {
        .sin_family = AF_INET,
        .sin_port = htons(udp->discovery_port),
        .sin_addr.s_addr = htonl(INADDR_BROADCAST),
    };

    char device_serial[32] = {0};
    bool has_device_serial = role_control_get_device_serial(device_serial, sizeof(device_serial));

    char msg[160];
    int len = 0;
    if (has_device_serial) {
        len = snprintf(
            msg,
            sizeof(msg),
            "{\"type\":\"BUTTON_EVENT\",\"mac\":\"" MACSTR "\",\"device_serial\":\"%s\",\"action\":\"PAIR_OR_SELECT_TX\"}",
            MAC2STR(mac),
            device_serial
        );
    } else {
        len = snprintf(
            msg,
            sizeof(msg),
            "{\"type\":\"BUTTON_EVENT\",\"mac\":\"" MACSTR "\",\"action\":\"PAIR_OR_SELECT_TX\"}",
            MAC2STR(mac)
        );
    }

    for (int i = 0; i < BUTTON_EVENT_REPEAT_COUNT; i++) {
        if (sendto(sock, msg, (size_t)len, 0, (struct sockaddr *)&dest, sizeof(dest)) < 0) {
            ESP_LOGE(TAG, "BUTTON_EVENT broadcast failed on port %u", udp->discovery_port);
            break;
        }
        vTaskDelay(pdMS_TO_TICKS(BUTTON_EVENT_REPEAT_INTERVAL_MS));
    }

    close(sock);
    ESP_LOGI(TAG, "BUTTON_EVENT: %s", msg);
}

static void send_onboarding_request(void)
{
    const occupancy_udp_config_t *udp = node_config_get_udp_config();
    uint8_t mac[6] = {0};
    if (!get_canonical_mac(mac)) {
        ESP_LOGE(TAG, "failed to read MAC for onboarding request");
        return;
    }

    int sock = open_broadcast_socket();
    if (sock < 0) {
        return;
    }

    struct sockaddr_in dest = {
        .sin_family = AF_INET,
        .sin_port = htons(udp->discovery_port),
        .sin_addr.s_addr = htonl(INADDR_BROADCAST),
    };

    char msg[112];
    int len = snprintf(
        msg,
        sizeof(msg),
        "{\"type\":\"PROVISION_AND_PAIR_REQUEST\",\"mac\":\"" MACSTR "\"}",
        MAC2STR(mac)
    );

    if (sendto(sock, msg, (size_t)len, 0, (struct sockaddr *)&dest, sizeof(dest)) < 0) {
        ESP_LOGE(TAG, "onboarding request broadcast failed on port %u", udp->discovery_port);
        close(sock);
        return;
    }

    close(sock);
    ESP_LOGI(TAG, "PROVISION_AND_PAIR_REQUEST: %s", msg);
}

static void handle_provision_and_pair_response(const cJSON *root)
{
    uint8_t my_mac[6] = {0};
    uint8_t target_mac[6] = {0};
    cJSON *j_ssid = cJSON_GetObjectItemCaseSensitive(root, "ssid");
    cJSON *j_password = cJSON_GetObjectItemCaseSensitive(root, "password");
    cJSON *j_bssid = cJSON_GetObjectItemCaseSensitive(root, "bssid");
    cJSON *j_device_serial = cJSON_GetObjectItemCaseSensitive(root, "device_serial");
    cJSON *j_esp_num = cJSON_GetObjectItemCaseSensitive(root, "esp_num");
    cJSON *j_mac = cJSON_GetObjectItemCaseSensitive(root, "mac");

    if (!cJSON_IsString(j_ssid) || !cJSON_IsString(j_password) ||
        !cJSON_IsString(j_bssid) || !cJSON_IsString(j_device_serial) ||
        !cJSON_IsString(j_mac) ||
        !cJSON_IsNumber(j_esp_num)) {
        ESP_LOGW(TAG, "PROVISION_AND_PAIR_RESPONSE: missing fields");
        return;
    }

    if (!get_canonical_mac(my_mac) || !parse_mac_string(j_mac->valuestring, target_mac)) {
        ESP_LOGW(TAG, "PROVISION_AND_PAIR_RESPONSE: invalid mac");
        return;
    }
    if (!mac_equals(my_mac, target_mac)) {
        ESP_LOGI(TAG, "PROVISION_AND_PAIR_RESPONSE: ignoring response for mac=%s", j_mac->valuestring);
        return;
    }

    onboarding_record_t record = {0};
    strncpy(record.ssid, j_ssid->valuestring, sizeof(record.ssid) - 1);
    strncpy(record.password, j_password->valuestring, sizeof(record.password) - 1);
    lowercase_copy(record.bssid, sizeof(record.bssid), j_bssid->valuestring);
    lowercase_copy(record.device_serial, sizeof(record.device_serial), j_device_serial->valuestring);
    record.esp_num = (uint32_t)j_esp_num->valueint;

    esp_err_t err = save_onboarding_record(&record);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "failed to save onboarding response: %d", (int)err);
        return;
    }

    if (s_discovery_network_started) {
        wifi_config_t cfg = {.sta = {}};
        strncpy((char *)cfg.sta.ssid, record.ssid, sizeof(cfg.sta.ssid));
        strncpy((char *)cfg.sta.password, record.password, sizeof(cfg.sta.password));
        cfg.sta.scan_method = WIFI_ALL_CHANNEL_SCAN;
        cfg.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;

        uint8_t bssid_bytes[6] = {0};
        if (parse_mac_string(record.bssid, bssid_bytes)) {
            memcpy(cfg.sta.bssid, bssid_bytes, sizeof(cfg.sta.bssid));
            cfg.sta.bssid_set = 1;
        }

        esp_err_t wifi_err = esp_wifi_set_config(WIFI_IF_STA, &cfg);
        if (wifi_err == ESP_OK) {
            esp_wifi_disconnect();
            wifi_err = esp_wifi_connect();
        }
        if (wifi_err != ESP_OK && wifi_err != ESP_ERR_WIFI_NOT_STARTED) {
            ESP_LOGW(TAG, "failed to apply onboarding Wi-Fi config immediately: %s", esp_err_to_name(wifi_err));
        }
    }

    log_onboarding_record(&record);
    ESP_LOGI(TAG, "onboarding state -> %s", onboarding_state_name(load_onboarding_state()));
    ESP_LOGI(TAG, "onboarding complete -> restarting as RX");
    vTaskDelay(pdMS_TO_TICKS(200));
    esp_restart();
}

static bool is_button_pressed(const occupancy_pairing_button_config_t *cfg, int level)
{
    return cfg->active_low ? (level == 0) : (level == 1);
}

static bool confirm_button_level(const occupancy_pairing_button_config_t *cfg, int expected_level)
{
    vTaskDelay(pdMS_TO_TICKS(PAIRING_DEBOUNCE_MS));
    return gpio_get_level(cfg->gpio_num) == expected_level;
}

static void activate_tx_locally(void)
{
    if (load_onboarding_state() == ONBOARDING_STATE_UNPROVISIONED) {
        ESP_LOGI(TAG, "button press: unprovisioned -> sending onboarding request");
        send_onboarding_request();
        return;
    }

    if (s_role == NODE_ROLE_TX) {
        ESP_LOGI(TAG, "button press ignored - already TX");
        return;
    }

    send_button_event();
    start_temp_tx_advertise();
    send_hello();
    ESP_LOGI(TAG, "button press: advertising HELLO(role=TX) for pairing/selection without reboot");
}

static void reset_role_to_rx_locally(void)
{
    clear_temp_tx_advertise();
    clear_pending_tx_burst();
    clear_role_control_state();
    role_manager_clear();
    s_role = NODE_ROLE_RX;
    clear_switch_role_sync();
    ESP_LOGI(TAG, "long press: cleared role state -> restarting as RX");
    vTaskDelay(pdMS_TO_TICKS(100));
    esp_restart();
}

static void hello_task(void *pv)
{
    while (1) {
        send_hello();
        vTaskDelay(pdMS_TO_TICKS(HELLO_INTERVAL_MS));
    }
}

static void discovery_listener_task(void *pv)
{
    const occupancy_udp_config_t *udp = node_config_get_udp_config();
    static char buf[CMD_BUF_SIZE];

    while (1) {
        int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
        if (sock < 0) {
            ESP_LOGE(TAG, "discovery socket failed");
            vTaskDelay(pdMS_TO_TICKS(SOCKET_RETRY_DELAY_MS));
            continue;
        }

        int reuse = 1;
        setsockopt(sock, SOL_SOCKET, SO_REUSEADDR, &reuse, sizeof(reuse));

        struct sockaddr_in bind_addr = {
            .sin_family = AF_INET,
            .sin_port = htons(udp->discovery_port),
            .sin_addr.s_addr = htonl(INADDR_ANY),
        };
        if (bind(sock, (struct sockaddr *)&bind_addr, sizeof(bind_addr)) < 0) {
            ESP_LOGE(TAG, "discovery bind failed on port %u", udp->discovery_port);
            close(sock);
            vTaskDelay(pdMS_TO_TICKS(SOCKET_RETRY_DELAY_MS));
            continue;
        }

        ESP_LOGI(TAG, "discovery listener on port %u", udp->discovery_port);
        track_listener_socket(&s_discovery_listener_sock, sock);

        while (1) {
            int n = recvfrom(sock, buf, sizeof(buf) - 1, 0, NULL, NULL);
            if (n < 0) {
                ESP_LOGW(TAG, "discovery recv failed, recreating socket");
                break;
            }
            if (n == 0) {
                continue;
            }
            buf[n] = '\0';

            cJSON *root = cJSON_ParseWithLength(buf, (size_t)n);
            if (!root) {
                continue;
            }

            cJSON *j_type = cJSON_GetObjectItemCaseSensitive(root, "type");
            if (cJSON_IsString(j_type) &&
                strcmp(j_type->valuestring, "PROVISION_AND_PAIR_RESPONSE") == 0) {
                handle_provision_and_pair_response(root);
            }

            cJSON_Delete(root);
        }

        if (release_listener_socket(&s_discovery_listener_sock, sock)) {
            close(sock);
        }
        vTaskDelay(pdMS_TO_TICKS(SOCKET_RECREATE_DELAY_MS));
    }
}

static void pairing_button_task(void *pv)
{
    const occupancy_pairing_button_config_t *cfg = node_config_get_pairing_button_config();
    if (!cfg->enabled || cfg->gpio_num < 0) {
        vTaskDelete(NULL);
        return;
    }

    gpio_config_t io_conf = {
        .pin_bit_mask = 1ULL << cfg->gpio_num,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = cfg->active_low ? GPIO_PULLUP_ENABLE : GPIO_PULLUP_DISABLE,
        .pull_down_en = cfg->active_low ? GPIO_PULLDOWN_DISABLE : GPIO_PULLDOWN_ENABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    gpio_config(&io_conf);

    int last_level = gpio_get_level(cfg->gpio_num);
    TickType_t press_started = 0;
    bool long_press_handled = false;
    while (1) {
        int level = gpio_get_level(cfg->gpio_num);
        bool pressed = is_button_pressed(cfg, level);
        bool was_pressed = is_button_pressed(cfg, last_level);
        if (pressed && !was_pressed) {
            if (!confirm_button_level(cfg, level)) {
                last_level = gpio_get_level(cfg->gpio_num);
                vTaskDelay(pdMS_TO_TICKS(PAIRING_POLL_MS));
                continue;
            }
            press_started = xTaskGetTickCount();
            long_press_handled = false;
            ESP_LOGI(TAG, "pair button pressed");
        }
        if (pressed) {
            TickType_t held_ms = (xTaskGetTickCount() - press_started) * portTICK_PERIOD_MS;
            if (!long_press_handled && held_ms >= PAIRING_LONG_PRESS_MS) {
                long_press_handled = true;
                reset_role_to_rx_locally();
            }
        }
        if (!pressed && was_pressed) {
            if (!confirm_button_level(cfg, level)) {
                last_level = gpio_get_level(cfg->gpio_num);
                vTaskDelay(pdMS_TO_TICKS(PAIRING_POLL_MS));
                continue;
            }
            TickType_t held_ms = (xTaskGetTickCount() - press_started) * portTICK_PERIOD_MS;
            if (!long_press_handled && held_ms < PAIRING_LONG_PRESS_MS) {
                ESP_LOGI(TAG, "pair button released after %lu ms", (unsigned long)held_ms);
                activate_tx_locally();
            }
        }
        last_level = level;
        vTaskDelay(pdMS_TO_TICKS(PAIRING_POLL_MS));
    }
}

static void handle_set_role(const cJSON *root)
{
    uint8_t my_mac[6] = {0};
    uint8_t target_mac[6] = {0};
    node_role_t next_role;
    cJSON *j_target = cJSON_GetObjectItemCaseSensitive(root, "target_mac");
    cJSON *j_role = cJSON_GetObjectItemCaseSensitive(root, "role");
    cJSON *j_persist = cJSON_GetObjectItemCaseSensitive(root, "persist");
    bool persist_role = !cJSON_IsBool(j_persist) || cJSON_IsTrue(j_persist);

    if (!control_device_serial_matches(root, "SET_ROLE", false)) {
        return;
    }

    if (!get_canonical_mac(my_mac) || !cJSON_IsString(j_target) || !cJSON_IsString(j_role)) {
        ESP_LOGW(TAG, "SET_ROLE: missing fields");
        return;
    }
    if (!parse_mac_string(j_target->valuestring, target_mac) || !mac_equals(target_mac, my_mac)) {
        return;
    }

    next_role = (strcmp(j_role->valuestring, "TX") == 0) ? NODE_ROLE_TX : NODE_ROLE_RX;
    if (next_role == NODE_ROLE_RX) {
        clear_temp_tx_advertise();
        clear_pending_tx_burst();
        clear_switch_role_sync();
    }

    if (s_role == next_role) {
        if (persist_role) {
            role_manager_set(next_role);
        }
        ESP_LOGI(TAG, "SET_ROLE: already %s (persist=%s)",
                 role_manager_role_name(next_role),
                 persist_role ? "true" : "false");
        send_hello();
        return;
    }

    ESP_LOGI(TAG, "SET_ROLE: switching %s -> %s (persist=%s)",
             role_manager_role_name(s_role),
             role_manager_role_name(next_role),
             persist_role ? "true" : "false");
    clear_temp_tx_advertise();
    if (apply_role_change(next_role, NULL, persist_role) == ESP_OK) {
        send_hello();
    }
}

static void handle_prepare_switch(const cJSON *root)
{
    clear_temp_tx_advertise();
    uint8_t my_mac[6] = {0};
    if (!get_canonical_mac(my_mac)) {
        ESP_LOGW(TAG, "PREPARE_SWITCH: failed to read canonical MAC");
        return;
    }

    cJSON *j_tx = cJSON_GetObjectItemCaseSensitive(root, "target_tx_mac");
    cJSON *j_rx = cJSON_GetObjectItemCaseSensitive(root, "participant_rx_macs");
    cJSON *j_switch_id = cJSON_GetObjectItemCaseSensitive(root, "switch_id");
    cJSON *j_time = cJSON_GetObjectItemCaseSensitive(root, "server_time_ms");

    if (!control_device_serial_matches(root, "PREPARE_SWITCH", true)) {
        return;
    }

    if (!cJSON_IsString(j_tx) || !cJSON_IsArray(j_rx) || !cJSON_IsNumber(j_switch_id)) {
        ESP_LOGW(TAG, "PREPARE_SWITCH: missing fields");
        return;
    }

    uint8_t tx_mac[6] = {0};
    if (!parse_mac_string(j_tx->valuestring, tx_mac)) {
        ESP_LOGW(TAG, "PREPARE_SWITCH: invalid target_tx_mac");
        return;
    }

    uint32_t switch_id = (uint32_t)j_switch_id->valueint;
    if (cJSON_IsNumber(j_time)) {
        sync_server_time((int64_t)j_time->valuedouble);
    }
    memcpy(s_current_tx_mac, tx_mac, sizeof(s_current_tx_mac));
    s_has_switch_role_sync = true;

    bool addressed_as_rx = false;
    int rx_count = cJSON_GetArraySize(j_rx);
    for (int i = 0; i < rx_count; i++) {
        cJSON *item = cJSON_GetArrayItem(j_rx, i);
        uint8_t rx_mac[6] = {0};
        if (cJSON_IsString(item) && parse_mac_string(item->valuestring, rx_mac) && mac_equals(rx_mac, my_mac)) {
            addressed_as_rx = true;
            break;
        }
    }

    if (addressed_as_rx) {
        clear_pending_tx_burst();
        if (s_role != NODE_ROLE_RX) {
            ESP_LOGI(TAG, "PREPARE_SWITCH: switching TX -> RX before tx=" MACSTR, MAC2STR(tx_mac));
            if (apply_role_change(NODE_ROLE_RX, NULL, false) != ESP_OK) {
                return;
            }
        } else {
            ESP_LOGI(TAG, "PREPARE_SWITCH: RX ready candidate for tx=" MACSTR, MAC2STR(tx_mac));
        }
        send_ready_for_tx_when_csi_ready(tx_mac, switch_id);
        return;
    }

    if (mac_equals(tx_mac, my_mac)) {
        clear_pending_tx_burst();
        if (s_role != NODE_ROLE_RX) {
            ESP_LOGI(TAG, "PREPARE_SWITCH: target TX waits as RX until START_TX");
            if (apply_role_change(NODE_ROLE_RX, NULL, false) != ESP_OK) {
                return;
            }
        } else {
            ESP_LOGI(TAG, "PREPARE_SWITCH: target TX waiting for START_TX");
        }
        return;
    }

    ESP_LOGD(TAG, "PREPARE_SWITCH: not addressed (my_mac=" MACSTR " tx=" MACSTR ")", MAC2STR(my_mac), MAC2STR(tx_mac));
}

static void handle_start_tx(const cJSON *root)
{
    clear_temp_tx_advertise();
    uint8_t my_mac[6] = {0};
    uint8_t target_mac[6] = {0};
    if (!get_canonical_mac(my_mac)) {
        ESP_LOGW(TAG, "START_TX: failed to read canonical MAC");
        return;
    }

    cJSON *j_target = cJSON_GetObjectItemCaseSensitive(root, "target_mac");
    cJSON *j_tx = cJSON_GetObjectItemCaseSensitive(root, "tx_mac");
    cJSON *j_switch_id = cJSON_GetObjectItemCaseSensitive(root, "switch_id");
    cJSON *j_count = cJSON_GetObjectItemCaseSensitive(root, "packet_count");
    cJSON *j_ivl = cJSON_GetObjectItemCaseSensitive(root, "interval_ms");
    cJSON *j_guard = cJSON_GetObjectItemCaseSensitive(root, "guard_time_ms");
    cJSON *j_time = cJSON_GetObjectItemCaseSensitive(root, "server_time_ms");

    if (!control_device_serial_matches(root, "START_TX", true)) {
        return;
    }

    if (!cJSON_IsString(j_target) || !cJSON_IsString(j_tx) ||
        !cJSON_IsNumber(j_switch_id) || !cJSON_IsNumber(j_count) ||
        !cJSON_IsNumber(j_ivl) || !cJSON_IsNumber(j_guard)) {
        ESP_LOGW(TAG, "START_TX: missing fields");
        return;
    }

    if (!parse_mac_string(j_target->valuestring, target_mac) || !mac_equals(target_mac, my_mac)) {
        return;
    }

    uint8_t tx_mac[6] = {0};
    if (!parse_mac_string(j_tx->valuestring, tx_mac) || !mac_equals(tx_mac, my_mac)) {
        ESP_LOGW(TAG, "START_TX: invalid tx_mac");
        return;
    }

    uint32_t switch_id = (uint32_t)j_switch_id->valueint;
    uint32_t pkt_count = (uint32_t)j_count->valueint;
    uint32_t interval_ms = (uint32_t)j_ivl->valueint;
    uint32_t guard_ms = (uint32_t)j_guard->valueint;

    if (cJSON_IsNumber(j_time)) {
        sync_server_time((int64_t)j_time->valuedouble);
    }
    memcpy(s_current_tx_mac, tx_mac, sizeof(s_current_tx_mac));
    s_has_switch_role_sync = true;

    if (s_role != NODE_ROLE_TX) {
        burst_args_t pending = {
            .packet_count = pkt_count,
            .interval_ms = interval_ms,
            .guard_time_ms = guard_ms,
        };
        memcpy(pending.tx_mac, tx_mac, sizeof(pending.tx_mac));
        ESP_LOGI(TAG, "START_TX: id=%lu switching RX -> TX", (unsigned long)switch_id);
        if (apply_role_change(NODE_ROLE_TX, &pending, false) == ESP_OK) {
            send_hello();
        }
        return;
    }

    ESP_LOGI(TAG, "START_TX: id=%lu already TX -> %lu pkts x %lu ms (guard %lu ms)",
             (unsigned long)switch_id,
             (unsigned long)pkt_count, (unsigned long)interval_ms, (unsigned long)guard_ms);
    schedule_tx_burst(tx_mac, pkt_count, interval_ms, guard_ms);
    send_hello();
}

static void handle_switch_role(const cJSON *root)
{
    clear_temp_tx_advertise();
    uint8_t my_mac[6] = {0};
    if (!get_canonical_mac(my_mac)) {
        ESP_LOGW(TAG, "SWITCH_ROLE: failed to read canonical MAC");
        return;
    }

    cJSON *j_tx = cJSON_GetObjectItemCaseSensitive(root, "current_tx_mac");
    cJSON *j_rx = cJSON_GetObjectItemCaseSensitive(root, "current_rx_macs");
    cJSON *j_count = cJSON_GetObjectItemCaseSensitive(root, "packet_count");
    cJSON *j_ivl = cJSON_GetObjectItemCaseSensitive(root, "interval_ms");
    cJSON *j_guard = cJSON_GetObjectItemCaseSensitive(root, "guard_time_ms");
    cJSON *j_time = cJSON_GetObjectItemCaseSensitive(root, "server_time_ms");
    cJSON *j_switch_id = cJSON_GetObjectItemCaseSensitive(root, "switch_id");

    if (!control_device_serial_matches(root, "SWITCH_ROLE", true)) {
        return;
    }

    if (!cJSON_IsString(j_tx) || !cJSON_IsArray(j_rx) ||
        !cJSON_IsNumber(j_count) || !cJSON_IsNumber(j_ivl) ||
        !cJSON_IsNumber(j_guard)) {
        ESP_LOGW(TAG, "SWITCH_ROLE: missing fields");
        return;
    }

    uint8_t tx_mac[6] = {0};
    if (!parse_mac_string(j_tx->valuestring, tx_mac)) {
        ESP_LOGW(TAG, "SWITCH_ROLE: invalid current_tx_mac");
        return;
    }
    uint32_t pkt_count = (uint32_t)j_count->valueint;
    uint32_t interval_ms = (uint32_t)j_ivl->valueint;
    uint32_t guard_ms = (uint32_t)j_guard->valueint;
    uint32_t switch_id = cJSON_IsNumber(j_switch_id) ? (uint32_t)j_switch_id->valueint : 0;

    if (cJSON_IsNumber(j_time)) {
        sync_server_time((int64_t)j_time->valuedouble);
    }
    memcpy(s_current_tx_mac, tx_mac, sizeof(s_current_tx_mac));
    s_has_switch_role_sync = true;

    bool addressed_as_rx = false;
    int rx_count = cJSON_GetArraySize(j_rx);
    for (int i = 0; i < rx_count; i++) {
        cJSON *item = cJSON_GetArrayItem(j_rx, i);
        uint8_t rx_mac[6] = {0};
        if (cJSON_IsString(item) && parse_mac_string(item->valuestring, rx_mac) && mac_equals(rx_mac, my_mac)) {
            addressed_as_rx = true;
            break;
        }
    }

    if (mac_equals(tx_mac, my_mac)) {
        if (s_role != NODE_ROLE_TX) {
            burst_args_t pending = {
                .packet_count = pkt_count,
                .interval_ms = interval_ms,
                .guard_time_ms = guard_ms,
            };
            memcpy(pending.tx_mac, tx_mac, sizeof(pending.tx_mac));
            ESP_LOGI(TAG, "SWITCH_ROLE: switching RX -> TX");
            apply_role_change(NODE_ROLE_TX, &pending, true);
            return;
        }

        ESP_LOGI(TAG, "SWITCH_ROLE: I am TX (" MACSTR ") -> %lu pkts x %lu ms (guard %lu ms)",
                 MAC2STR(tx_mac),
                 (unsigned long)pkt_count, (unsigned long)interval_ms, (unsigned long)guard_ms);
        schedule_tx_burst(tx_mac, pkt_count, interval_ms, guard_ms);
        return;
    }

    if (addressed_as_rx) {
        if (s_role != NODE_ROLE_RX) {
            ESP_LOGI(TAG, "SWITCH_ROLE: switching TX -> RX");
            if (apply_role_change(NODE_ROLE_RX, NULL, true) == ESP_OK) {
                send_ready_for_tx(tx_mac, switch_id);
            }
            return;
        }

        ESP_LOGI(TAG, "SWITCH_ROLE: I am RX (tx=" MACSTR ")", MAC2STR(tx_mac));
        send_ready_for_tx(tx_mac, switch_id);
        return;
    }

    ESP_LOGD(TAG, "SWITCH_ROLE: not addressed (my_mac=" MACSTR " tx=" MACSTR ")", MAC2STR(my_mac), MAC2STR(tx_mac));
}

static void command_listener_task(void *pv)
{
    const occupancy_udp_config_t *udp = node_config_get_udp_config();
    static char buf[CMD_BUF_SIZE];
    struct sockaddr_in src;
    socklen_t src_len = sizeof(src);

    while (1) {
        int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
        if (sock < 0) {
            ESP_LOGE(TAG, "socket failed");
            vTaskDelay(pdMS_TO_TICKS(SOCKET_RETRY_DELAY_MS));
            continue;
        }

        int bc = 1;
        setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &bc, sizeof(bc));
        int reuse = 1;
        setsockopt(sock, SOL_SOCKET, SO_REUSEADDR, &reuse, sizeof(reuse));

        struct sockaddr_in bind_addr = {
            .sin_family = AF_INET,
            .sin_port = htons(udp->control_port),
            .sin_addr.s_addr = htonl(INADDR_ANY),
        };
        if (bind(sock, (struct sockaddr *)&bind_addr, sizeof(bind_addr)) < 0) {
            ESP_LOGE(TAG, "bind failed on port %u", udp->control_port);
            close(sock);
            vTaskDelay(pdMS_TO_TICKS(SOCKET_RETRY_DELAY_MS));
            continue;
        }

        ESP_LOGI(TAG, "command listener on port %u", udp->control_port);
        track_listener_socket(&s_command_listener_sock, sock);

        while (1) {
            src_len = sizeof(src);
            int n = recvfrom(sock, buf, sizeof(buf) - 1, 0, (struct sockaddr *)&src, &src_len);
            if (n < 0) {
                ESP_LOGW(TAG, "command recv failed, recreating socket");
                break;
            }
            if (n == 0) {
                continue;
            }
            buf[n] = '\0';

            cJSON *root = cJSON_ParseWithLength(buf, (size_t)n);
            if (!root) {
                ESP_LOGW(TAG, "JSON parse failed");
                continue;
            }

            cJSON *j_cmd = cJSON_GetObjectItemCaseSensitive(root, "cmd");
            if (cJSON_IsString(j_cmd)) {
                if (strcmp(j_cmd->valuestring, "PREPARE_SWITCH") == 0) {
                    handle_prepare_switch(root);
                } else if (strcmp(j_cmd->valuestring, "START_TX") == 0) {
                    handle_start_tx(root);
                } else if (strcmp(j_cmd->valuestring, "SWITCH_ROLE") == 0) {
                    handle_switch_role(root);
                } else if (strcmp(j_cmd->valuestring, "SET_ROLE") == 0) {
                    handle_set_role(root);
                } else if (strcmp(j_cmd->valuestring, "STOP") == 0) {
                    if (!control_device_serial_matches(root, "STOP", true)) {
                        cJSON_Delete(root);
                        continue;
                    }
                    ESP_LOGI(TAG, "STOP received");
                    clear_temp_tx_advertise();
                    clear_pending_tx_burst();
                    clear_switch_role_sync();
                    if (s_role != NODE_ROLE_RX) {
                        apply_role_change(NODE_ROLE_RX, NULL, false);
                    }
                }
            }

            cJSON_Delete(root);

            if (s_command_listener_recreate_requested) {
                s_command_listener_recreate_requested = false;
                ESP_LOGI(TAG, "command listener recreating after role change");
                break;
            }
        }

        if (release_listener_socket(&s_command_listener_sock, sock)) {
            close(sock);
        }
        vTaskDelay(pdMS_TO_TICKS(SOCKET_RECREATE_DELAY_MS));
    }
}

void role_control_start(node_role_t current_role)
{
    s_role = current_role;
    onboarding_record_t record = {0};
    if (load_onboarding_record(&record)) {
        log_onboarding_record(&record);
    } else {
        ESP_LOGI(TAG, "onboarding state -> %s", onboarding_state_name(load_onboarding_state()));
    }

    if (xTaskCreate(command_listener_task, "role_cmd", 4096, NULL, 4, NULL) != pdPASS) {
        log_task_create_failure("role_cmd");
    }
    if (xTaskCreate(discovery_listener_task, "role_disc", 4096, NULL, 4, NULL) != pdPASS) {
        log_task_create_failure("role_disc");
    }
    if (xTaskCreate(hello_task, "role_hello", ROLE_HELLO_STACK_BYTES, NULL, 3, NULL) != pdPASS) {
        log_task_create_failure("role_hello");
    }
    if (xTaskCreate(pairing_button_task, "pair_button", 3072, NULL, 3, NULL) != pdPASS) {
        log_task_create_failure("pair_button");
    }
}

void role_control_resume_pending_state(void)
{
    burst_args_t pending = {0};
    uint8_t my_mac[6] = {0};
    if (!load_pending_tx_burst(&pending)) {
        return;
    }

    if (!get_canonical_mac(my_mac) || s_role != NODE_ROLE_TX || !mac_equals(pending.tx_mac, my_mac)) {
        clear_pending_tx_burst();
        return;
    }

    clear_pending_tx_burst();
    ESP_LOGI(TAG, "resuming pending TX burst after reboot");
    schedule_tx_burst(
        pending.tx_mac,
        pending.packet_count,
        pending.interval_ms,
        pending.guard_time_ms
    );
}
