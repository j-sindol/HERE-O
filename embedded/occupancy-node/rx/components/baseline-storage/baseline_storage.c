#include "baseline_storage.h"

#include "esp_log.h"
#include "nvs.h"

static const char *TAG = "baseline_storage";
static const char *NAMESPACE = "baseline";
static const char *KEY_VERSION = "version";

esp_err_t baseline_storage_init(void)
{
    nvs_handle_t nvs_handle;
    esp_err_t err = nvs_open(NAMESPACE, NVS_READWRITE, &nvs_handle);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "nvs_open failed: %s", esp_err_to_name(err));
        return err;
    }

    // The version key makes namespace initialization idempotent without storing placeholder CSI data yet.
    uint32_t version = 0;
    err = nvs_get_u32(nvs_handle, KEY_VERSION, &version);
    if (err == ESP_ERR_NVS_NOT_FOUND) {
        version = 1;
        ESP_ERROR_CHECK(nvs_set_u32(nvs_handle, KEY_VERSION, version));
        ESP_ERROR_CHECK(nvs_commit(nvs_handle));
        ESP_LOGI(TAG, "baseline namespace initialized");
    } else if (err == ESP_OK) {
        ESP_LOGI(TAG, "baseline namespace ready, version=%lu", (unsigned long)version);
    } else {
        ESP_LOGE(TAG, "nvs_get_u32 failed: %s", esp_err_to_name(err));
    }

    nvs_close(nvs_handle);
    return err == ESP_ERR_NVS_NOT_FOUND ? ESP_OK : err;
}
