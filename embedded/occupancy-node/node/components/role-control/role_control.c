#include "role_control.h"

#include <stdbool.h>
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
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_system.h"
#include "lwip/sockets.h"
#include "nvs.h"

#include "node_config.h"
#include "role_manager.h"
#include "signal_transmitter.h"

#define HELLO_INTERVAL_MS 10000
#define BUTTON_EVENT_REPEAT_COUNT 3
#define BUTTON_EVENT_REPEAT_INTERVAL_MS 120
#define PAIRING_POLL_MS 50
#define PAIRING_LONG_PRESS_MS 3000
#define CMD_BUF_SIZE 512

#define ROLE_CTRL_NAMESPACE "role_ctrl"
#define KEY_PENDING_VALID "pending"
#define KEY_PENDING_TX_MAC "tx_mac"
#define KEY_PENDING_PKT_COUNT "pkt_cnt"
#define KEY_PENDING_INTERVAL_MS "int_ms"
#define KEY_PENDING_GUARD_MS "guard_ms"
#define KEY_PAIRING_TX "pair_tx"
#define KEY_SYNC_VALID "sync_valid"
#define KEY_SYNC_TX_MAC "sync_tx_mac"
#define KEY_SYNC_SERVER_MS "sync_server_ms"

static const char *TAG = "role_ctrl";
static node_role_t s_role;
static TaskHandle_t s_burst_task_handle = NULL;
static volatile bool s_burst_active = false;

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

static void format_mac_string(const uint8_t mac[6], char out[18])
{
    snprintf(out, 18, MACSTR, MAC2STR(mac));
}

static void sync_server_time(int64_t server_time_ms)
{
    if (server_time_ms <= 0) {
        return;
    }

    s_server_time_ms_at_sync = server_time_ms;
    s_local_ticks_at_sync = xTaskGetTickCount();
}

static esp_err_t persist_switch_sync(const uint8_t tx_mac[6], int64_t server_time_ms)
{
    if (tx_mac == NULL || server_time_ms <= 0) {
        return ESP_ERR_INVALID_ARG;
    }

    nvs_handle_t handle;
    esp_err_t err = nvs_open(ROLE_CTRL_NAMESPACE, NVS_READWRITE, &handle);
    if (err != ESP_OK) {
        return err;
    }

    char tx_mac_str[18];
    format_mac_string(tx_mac, tx_mac_str);
    err = nvs_set_u8(handle, KEY_SYNC_VALID, 1);
    if (err != ESP_OK) goto exit;
    err = nvs_set_str(handle, KEY_SYNC_TX_MAC, tx_mac_str);
    if (err != ESP_OK) goto exit;
    err = nvs_set_i64(handle, KEY_SYNC_SERVER_MS, server_time_ms);
    if (err != ESP_OK) goto exit;
    err = nvs_commit(handle);

exit:
    nvs_close(handle);
    return err;
}

static void clear_switch_sync(void)
{
    nvs_handle_t handle;
    if (nvs_open(ROLE_CTRL_NAMESPACE, NVS_READWRITE, &handle) != ESP_OK) {
        return;
    }

    nvs_erase_key(handle, KEY_SYNC_VALID);
    nvs_erase_key(handle, KEY_SYNC_TX_MAC);
    nvs_erase_key(handle, KEY_SYNC_SERVER_MS);
    nvs_commit(handle);
    nvs_close(handle);
}

static bool load_switch_sync(uint8_t tx_mac[6], int64_t *server_time_ms)
{
    nvs_handle_t handle;
    if (tx_mac == NULL || server_time_ms == NULL) {
        return false;
    }
    if (nvs_open(ROLE_CTRL_NAMESPACE, NVS_READONLY, &handle) != ESP_OK) {
        return false;
    }

    uint8_t valid = 0;
    char tx_mac_str[18] = {0};
    size_t tx_mac_len = sizeof(tx_mac_str);
    int64_t stored_server_time_ms = 0;

    bool ok =
        nvs_get_u8(handle, KEY_SYNC_VALID, &valid) == ESP_OK &&
        valid == 1 &&
        nvs_get_str(handle, KEY_SYNC_TX_MAC, tx_mac_str, &tx_mac_len) == ESP_OK &&
        nvs_get_i64(handle, KEY_SYNC_SERVER_MS, &stored_server_time_ms) == ESP_OK &&
        parse_mac_string(tx_mac_str, tx_mac);

    nvs_close(handle);

    if (!ok) {
        return false;
    }

    *server_time_ms = stored_server_time_ms;
    return true;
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
    nvs_erase_key(h, KEY_PAIRING_TX);
    nvs_erase_key(h, KEY_SYNC_VALID);
    nvs_erase_key(h, KEY_SYNC_TX_MAC);
    nvs_erase_key(h, KEY_SYNC_SERVER_MS);
    nvs_commit(h);
    nvs_close(h);
    ESP_LOGI(TAG, "role control state cleared from NVS");
}

static void set_pairing_tx_flag(void)
{
    nvs_handle_t h;
    if (nvs_open(ROLE_CTRL_NAMESPACE, NVS_READWRITE, &h) != ESP_OK) return;
    nvs_set_u8(h, KEY_PAIRING_TX, 1);
    nvs_commit(h);
    nvs_close(h);
}

static bool consume_pairing_tx_flag(void)
{
    nvs_handle_t h;
    if (nvs_open(ROLE_CTRL_NAMESPACE, NVS_READWRITE, &h) != ESP_OK) return false;
    uint8_t val = 0;
    bool found = (nvs_get_u8(h, KEY_PAIRING_TX, &val) == ESP_OK && val == 1);
    if (found) {
        nvs_erase_key(h, KEY_PAIRING_TX);
        nvs_commit(h);
    }
    nvs_close(h);
    return found;
}

static void pairing_announce_task(void *pv)
{
    vTaskDelay(pdMS_TO_TICKS(3000));
    send_button_event();
    ESP_LOGI(TAG, "pairing TX boot: re-sent BUTTON_EVENT after network settle");
    vTaskDelete(NULL);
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
    while (s_burst_active && s_role == NODE_ROLE_TX) {
        signal_transmitter_send_burst(args->packet_count, args->interval_ms);
    }
    s_burst_task_handle = NULL;
    free(args);
    vTaskDelete(NULL);
}

static void stop_tx_burst(void)
{
    s_burst_active = false;
}

static void schedule_tx_burst(const uint8_t tx_mac[6], uint32_t packet_count, uint32_t interval_ms, uint32_t guard_time_ms)
{
    memcpy(s_current_tx_mac, tx_mac, sizeof(s_current_tx_mac));
    stop_tx_burst();

    burst_args_t *args = malloc(sizeof(burst_args_t));
    if (args == NULL) {
        ESP_LOGE(TAG, "failed to allocate burst args");
        return;
    }

    memcpy(args->tx_mac, tx_mac, sizeof(args->tx_mac));
    args->packet_count = packet_count;
    args->interval_ms = interval_ms;
    args->guard_time_ms = guard_time_ms;
    s_burst_active = true;
    xTaskCreate(burst_task, "tx_burst", 2048, args, 5, &s_burst_task_handle);
}

static void restart_with_role(node_role_t new_role, const burst_args_t *pending_burst, bool persist_role)
{
    stop_tx_burst();
    if (pending_burst != NULL && new_role == NODE_ROLE_TX) {
        ESP_ERROR_CHECK(persist_pending_tx_burst(pending_burst));
    } else {
        clear_pending_tx_burst();
    }

    if (persist_role) {
        role_manager_set(new_role);
    }
    s_role = new_role;
    ESP_LOGI(TAG, "restarting to apply role=%s (persist=%s)",
             role_manager_role_name(new_role),
             persist_role ? "true" : "false");
    vTaskDelay(pdMS_TO_TICKS(100));
    esp_restart();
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

    int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
    if (sock < 0) {
        return;
    }

    int bc = 1;
    setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &bc, sizeof(bc));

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
        role_manager_role_name(s_role),
        MAC2STR(mac)
    );

    sendto(sock, msg, (size_t)len, 0, (struct sockaddr *)&dest, sizeof(dest));
    close(sock);
    ESP_LOGI(TAG, "HELLO: %s", msg);
}

static void send_button_event(void)
{
    const occupancy_udp_config_t *udp = node_config_get_udp_config();
    uint8_t mac[6] = {0};
    if (!get_canonical_mac(mac)) {
        return;
    }

    int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
    if (sock < 0) {
        return;
    }

    int bc = 1;
    setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &bc, sizeof(bc));

    struct sockaddr_in dest = {
        .sin_family = AF_INET,
        .sin_port = htons(udp->discovery_port),
        .sin_addr.s_addr = htonl(INADDR_BROADCAST),
    };

    char msg[96];
    int len = snprintf(
        msg,
        sizeof(msg),
        "{\"type\":\"BUTTON_EVENT\",\"mac\":\"" MACSTR "\",\"action\":\"PAIR_OR_SELECT_TX\"}",
        MAC2STR(mac)
    );

    for (int i = 0; i < BUTTON_EVENT_REPEAT_COUNT; i++) {
        sendto(sock, msg, (size_t)len, 0, (struct sockaddr *)&dest, sizeof(dest));
        vTaskDelay(pdMS_TO_TICKS(BUTTON_EVENT_REPEAT_INTERVAL_MS));
    }

    close(sock);
    ESP_LOGI(TAG, "BUTTON_EVENT: %s", msg);
}

static void activate_tx_locally(void)
{
    if (s_role == NODE_ROLE_TX) {
        ESP_LOGI(TAG, "button press ignored - already TX");
        return;
    }

    send_button_event();
    set_pairing_tx_flag();
    ESP_LOGI(TAG, "button press: switching RX -> TX for pairing/selection");
    restart_with_role(NODE_ROLE_TX, NULL, true);
}

static void reset_role_to_rx_locally(void)
{
    stop_tx_burst();
    clear_pending_tx_burst();
    clear_role_control_state();
    role_manager_clear();
    s_role = NODE_ROLE_RX;
    s_has_switch_role_sync = false;
    memset(s_current_tx_mac, 0, sizeof(s_current_tx_mac));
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
        bool pressed = cfg->active_low ? (level == 0) : (level == 1);
        bool was_pressed = cfg->active_low ? (last_level == 0) : (last_level == 1);
        if (pressed && !was_pressed) {
            press_started = xTaskGetTickCount();
            long_press_handled = false;
        }
        if (pressed) {
            TickType_t held_ms = (xTaskGetTickCount() - press_started) * portTICK_PERIOD_MS;
            if (!long_press_handled && held_ms >= PAIRING_LONG_PRESS_MS) {
                long_press_handled = true;
                reset_role_to_rx_locally();
            }
        }
        if (!pressed && was_pressed) {
            TickType_t held_ms = (xTaskGetTickCount() - press_started) * portTICK_PERIOD_MS;
            if (!long_press_handled && held_ms < PAIRING_LONG_PRESS_MS) {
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

    if (!get_canonical_mac(my_mac) || !cJSON_IsString(j_target) || !cJSON_IsString(j_role)) {
        ESP_LOGW(TAG, "SET_ROLE: missing fields");
        return;
    }
    if (!parse_mac_string(j_target->valuestring, target_mac) || !mac_equals(target_mac, my_mac)) {
        return;
    }

    next_role = (strcmp(j_role->valuestring, "TX") == 0) ? NODE_ROLE_TX : NODE_ROLE_RX;
    if (s_role == next_role) {
        if (persist_role) {
            role_manager_set(next_role);
        }
        ESP_LOGI(TAG, "SET_ROLE: already %s (persist=%s)",
                 role_manager_role_name(next_role),
                 persist_role ? "true" : "false");
        return;
    }

    ESP_LOGI(TAG, "SET_ROLE: switching %s -> %s (persist=%s)",
             role_manager_role_name(s_role),
             role_manager_role_name(next_role),
             persist_role ? "true" : "false");
    restart_with_role(next_role, NULL, persist_role);
}

static void handle_switch_role(const cJSON *root)
{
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

    if (!cJSON_IsString(j_tx) || !cJSON_IsArray(j_rx) ||
        !cJSON_IsNumber(j_count) || !cJSON_IsNumber(j_ivl) ||
        !cJSON_IsNumber(j_guard) || !cJSON_IsNumber(j_time)) {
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

    sync_server_time((int64_t)j_time->valuedouble);
    memcpy(s_current_tx_mac, tx_mac, sizeof(s_current_tx_mac));
    s_has_switch_role_sync = true;
    esp_err_t sync_err = persist_switch_sync(tx_mac, (int64_t)j_time->valuedouble);
    if (sync_err != ESP_OK) {
        ESP_LOGW(TAG, "failed to persist switch sync: %s", esp_err_to_name(sync_err));
    }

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
            ESP_LOGI(TAG, "SWITCH_ROLE: switching RX -> TX via reboot");
            restart_with_role(NODE_ROLE_TX, &pending, true);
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
            ESP_LOGI(TAG, "SWITCH_ROLE: switching TX -> RX via reboot");
            restart_with_role(NODE_ROLE_RX, NULL, true);
            return;
        }

        ESP_LOGI(TAG, "SWITCH_ROLE: I am RX (tx=" MACSTR ")", MAC2STR(tx_mac));
        return;
    }

    ESP_LOGD(TAG, "SWITCH_ROLE: not addressed (my_mac=" MACSTR " tx=" MACSTR ")", MAC2STR(my_mac), MAC2STR(tx_mac));
}

static void command_listener_task(void *pv)
{
    const occupancy_udp_config_t *udp = node_config_get_udp_config();

    int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
    if (sock < 0) {
        ESP_LOGE(TAG, "socket failed");
        vTaskDelete(NULL);
        return;
    }

    int bc = 1;
    setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &bc, sizeof(bc));

    struct sockaddr_in bind_addr = {
        .sin_family = AF_INET,
        .sin_port = htons(udp->control_port),
        .sin_addr.s_addr = htonl(INADDR_ANY),
    };
    if (bind(sock, (struct sockaddr *)&bind_addr, sizeof(bind_addr)) < 0) {
        ESP_LOGE(TAG, "bind failed on port %u", udp->control_port);
        close(sock);
        vTaskDelete(NULL);
        return;
    }

    ESP_LOGI(TAG, "command listener on port %u", udp->control_port);

    static char buf[CMD_BUF_SIZE];
    struct sockaddr_in src;
    socklen_t src_len = sizeof(src);

    while (1) {
        int n = recvfrom(sock, buf, sizeof(buf) - 1, 0, (struct sockaddr *)&src, &src_len);
        if (n <= 0) {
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
            if (strcmp(j_cmd->valuestring, "SWITCH_ROLE") == 0) {
                handle_switch_role(root);
            } else if (strcmp(j_cmd->valuestring, "SET_ROLE") == 0) {
                handle_set_role(root);
            } else if (strcmp(j_cmd->valuestring, "STOP") == 0) {
                ESP_LOGI(TAG, "STOP received");
                stop_tx_burst();
                clear_pending_tx_burst();
                clear_switch_sync();
                s_has_switch_role_sync = false;
                memset(s_current_tx_mac, 0, sizeof(s_current_tx_mac));
            }
        }

        cJSON_Delete(root);
    }
}

void role_control_start(node_role_t current_role)
{
    s_role = current_role;
    xTaskCreate(command_listener_task, "role_cmd", 4096, NULL, 4, NULL);
    xTaskCreate(hello_task, "role_hello", 2048, NULL, 3, NULL);
    xTaskCreate(pairing_button_task, "pair_button", 3072, NULL, 3, NULL);
    if (current_role == NODE_ROLE_TX && consume_pairing_tx_flag()) {
        xTaskCreate(pairing_announce_task, "pair_ann", 2048, NULL, 3, NULL);
    }
}

void role_control_resume_pending_state(void)
{
    burst_args_t pending = {0};
    uint8_t my_mac[6] = {0};
    uint8_t sync_tx_mac[6] = {0};
    int64_t sync_server_time_ms = 0;

    if (load_switch_sync(sync_tx_mac, &sync_server_time_ms)) {
        memcpy(s_current_tx_mac, sync_tx_mac, sizeof(s_current_tx_mac));
        sync_server_time(sync_server_time_ms);
        s_has_switch_role_sync = true;
        ESP_LOGI(TAG, "restored switch sync after reboot (tx=" MACSTR ")", MAC2STR(sync_tx_mac));
    }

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
