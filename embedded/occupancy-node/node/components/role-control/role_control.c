#include "role_control.h"

#include <string.h>
#include <stdio.h>
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>

#include "cJSON.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_system.h"
#include "esp_wifi.h"
#include "lwip/sockets.h"

#include "node_config.h"
#include "role_manager.h"
#include "signal_transmitter.h"

#define HELLO_INTERVAL_MS 10000
#define MAX_RX_NODES      8
#define CMD_BUF_SIZE      512

static const char *TAG = "role_ctrl";
static node_role_t s_role;

// State shared between command listener and data-uplink caller.
static volatile uint8_t s_current_tx_node_id = 0;

// Time synchronisation from server_time_ms in SWITCH_ROLE.
static volatile int64_t  s_server_time_ms_at_sync = 0;
static volatile TickType_t s_local_ticks_at_sync   = 0;

// ── Public API ────────────────────────────────────────────────────────────────

uint8_t role_control_get_current_tx_node_id(void)
{
    return s_current_tx_node_id;
}

int64_t role_control_get_unix_ms(void)
{
    if (s_server_time_ms_at_sync == 0) {
        return (int64_t)(xTaskGetTickCount() * portTICK_PERIOD_MS);
    }
    TickType_t elapsed = xTaskGetTickCount() - s_local_ticks_at_sync;
    return s_server_time_ms_at_sync + (int64_t)((uint64_t)elapsed * portTICK_PERIOD_MS);
}

// ── HELLO broadcast ───────────────────────────────────────────────────────────

// Format: {"role":"TX","mac":"AA:BB:CC:DD:EE:FF","node_id":1}
static void send_hello(void)
{
    const occupancy_udp_config_t     *udp      = node_config_get_udp_config();
    const occupancy_node_identity_t  *identity = node_config_get_node_identity();

    uint8_t mac[6] = {0};
    wifi_interface_t iface = (s_role == NODE_ROLE_TX) ? WIFI_IF_AP : WIFI_IF_STA;
    if (esp_wifi_get_mac(iface, mac) != ESP_OK) return;

    int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
    if (sock < 0) return;

    int bc = 1;
    setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &bc, sizeof(bc));

    struct sockaddr_in dest = {
        .sin_family      = AF_INET,
        .sin_port        = htons(udp->discovery_port),
        .sin_addr.s_addr = htonl(INADDR_BROADCAST),
    };

    char msg[96];
    int len = snprintf(msg, sizeof(msg),
        "{\"role\":\"%s\",\"mac\":\"" MACSTR "\",\"node_id\":%u}",
        role_manager_role_name(s_role), MAC2STR(mac), identity->node_id);

    sendto(sock, msg, (size_t)len, 0, (struct sockaddr *)&dest, sizeof(dest));
    close(sock);
    ESP_LOGI(TAG, "HELLO: %s", msg);
}

static void hello_task(void *pv)
{
    while (1) {
        send_hello();
        vTaskDelay(pdMS_TO_TICKS(HELLO_INTERVAL_MS));
    }
}

// ── SWITCH_ROLE burst task ────────────────────────────────────────────────────

typedef struct {
    uint32_t packet_count;
    uint32_t interval_ms;
    uint32_t guard_time_ms;
} burst_args_t;

static void burst_task(void *pv)
{
    burst_args_t *args = (burst_args_t *)pv;
    vTaskDelay(pdMS_TO_TICKS(args->guard_time_ms));
    signal_transmitter_send_burst(args->packet_count, args->interval_ms);
    free(args);
    vTaskDelete(NULL);
}

// ── Command listener ──────────────────────────────────────────────────────────

// Parses SWITCH_ROLE JSON and acts according to Leader-Follower principle.
//
// Command format:
//   {
//     "cmd": "SWITCH_ROLE",
//     "current_tx": 1,
//     "current_rx": [2, 3, 4],
//     "packet_count": 100,
//     "interval_ms": 10,
//     "guard_time_ms": 3,
//     "server_time_ms": 1713781200000
//   }
static void handle_switch_role(const cJSON *root)
{
    const occupancy_node_identity_t *identity = node_config_get_node_identity();

    cJSON *j_tx    = cJSON_GetObjectItemCaseSensitive(root, "current_tx");
    cJSON *j_rx    = cJSON_GetObjectItemCaseSensitive(root, "current_rx");
    cJSON *j_count = cJSON_GetObjectItemCaseSensitive(root, "packet_count");
    cJSON *j_ivl   = cJSON_GetObjectItemCaseSensitive(root, "interval_ms");
    cJSON *j_guard = cJSON_GetObjectItemCaseSensitive(root, "guard_time_ms");
    cJSON *j_time  = cJSON_GetObjectItemCaseSensitive(root, "server_time_ms");

    if (!cJSON_IsNumber(j_tx) || !cJSON_IsArray(j_rx) ||
        !cJSON_IsNumber(j_count) || !cJSON_IsNumber(j_ivl) || !cJSON_IsNumber(j_guard)) {
        ESP_LOGW(TAG, "SWITCH_ROLE: missing fields");
        return;
    }

    uint8_t  tx_id       = (uint8_t)j_tx->valueint;
    uint32_t pkt_count   = (uint32_t)j_count->valueint;
    uint32_t interval_ms = (uint32_t)j_ivl->valueint;
    uint32_t guard_ms    = (uint32_t)j_guard->valueint;

    // Sync server time for timestamp generation in uplink payloads.
    if (cJSON_IsNumber(j_time)) {
        s_server_time_ms_at_sync = (int64_t)j_time->valuedouble;
        s_local_ticks_at_sync    = xTaskGetTickCount();
    }

    s_current_tx_node_id = tx_id;

    if (tx_id == identity->node_id) {
        // This node is the current TX: burst after guard time.
        ESP_LOGI(TAG, "SWITCH_ROLE: I am TX → %lu pkts × %lu ms (guard %lu ms)",
                 (unsigned long)pkt_count, (unsigned long)interval_ms, (unsigned long)guard_ms);

        burst_args_t *args = malloc(sizeof(burst_args_t));
        if (args) {
            args->packet_count = pkt_count;
            args->interval_ms  = interval_ms;
            args->guard_time_ms = guard_ms;
            xTaskCreate(burst_task, "tx_burst", 2048, args, 5, NULL);
        }
        return;
    }

    // Check if this node is in current_rx.
    int rx_count = cJSON_GetArraySize(j_rx);
    for (int i = 0; i < rx_count; i++) {
        cJSON *item = cJSON_GetArrayItem(j_rx, i);
        if (cJSON_IsNumber(item) && (uint8_t)item->valueint == identity->node_id) {
            ESP_LOGI(TAG, "SWITCH_ROLE: I am RX (tx=%u)", tx_id);
            // CSI collection is always-on via csi_measurement; nothing extra to trigger.
            return;
        }
    }

    ESP_LOGD(TAG, "SWITCH_ROLE: not addressed (my_id=%u tx=%u)", identity->node_id, tx_id);
}

static void command_listener_task(void *pv)
{
    const occupancy_udp_config_t *udp = node_config_get_udp_config();

    int sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_IP);
    if (sock < 0) { ESP_LOGE(TAG, "socket failed"); vTaskDelete(NULL); return; }

    // Allow receiving broadcasts.
    int bc = 1;
    setsockopt(sock, SOL_SOCKET, SO_BROADCAST, &bc, sizeof(bc));

    struct sockaddr_in bind_addr = {
        .sin_family      = AF_INET,
        .sin_port        = htons(udp->control_port),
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
        if (n <= 0) continue;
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
            } else if (strcmp(j_cmd->valuestring, "STOP") == 0) {
                ESP_LOGI(TAG, "STOP received — idle");
                // TX burst task completes naturally; no forced stop needed for MVP.
            }
        }

        cJSON_Delete(root);
    }
}

// ── Entry point ───────────────────────────────────────────────────────────────

void role_control_start(node_role_t current_role)
{
    s_role = current_role;
    xTaskCreate(command_listener_task, "role_cmd",   4096, NULL, 4, NULL);
    xTaskCreate(hello_task,            "role_hello", 2048, NULL, 3, NULL);
}
