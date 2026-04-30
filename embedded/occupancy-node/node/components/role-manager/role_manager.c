#include "role_manager.h"

#include "nvs.h"
#include "esp_log.h"

#define NVS_NAMESPACE "cfg"
#define NVS_KEY_ROLE  "role"

static const char *TAG = "role_mgr";

node_role_t role_manager_get(void)
{
    nvs_handle_t handle;
    if (nvs_open(NVS_NAMESPACE, NVS_READONLY, &handle) != ESP_OK) {
        return NODE_ROLE_RX;
    }

    uint8_t val = 0;
    esp_err_t err = nvs_get_u8(handle, NVS_KEY_ROLE, &val);
    nvs_close(handle);

    return (err == ESP_OK) ? (node_role_t)val : NODE_ROLE_RX;
}

void role_manager_set(node_role_t role)
{
    nvs_handle_t handle;
    ESP_ERROR_CHECK(nvs_open(NVS_NAMESPACE, NVS_READWRITE, &handle));
    ESP_ERROR_CHECK(nvs_set_u8(handle, NVS_KEY_ROLE, (uint8_t)role));
    ESP_ERROR_CHECK(nvs_commit(handle));
    nvs_close(handle);
    ESP_LOGI(TAG, "role saved: %s", role_manager_role_name(role));
}

void role_manager_clear(void)
{
    nvs_handle_t handle;
    if (nvs_open(NVS_NAMESPACE, NVS_READWRITE, &handle) != ESP_OK) {
        return;
    }
    nvs_erase_key(handle, NVS_KEY_ROLE);
    nvs_commit(handle);
    nvs_close(handle);
    ESP_LOGI(TAG, "role cleared from NVS");
}

const char *role_manager_role_name(node_role_t role)
{
    return role == NODE_ROLE_TX ? "TX" : "RX";
}
