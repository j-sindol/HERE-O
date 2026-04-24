#include <stdio.h>
#include "nvs_flash.h"
#include "esp_wifi.h"
#include "esp_log.h"

#define WIFI_CHANNEL 11  // 특정 채널 지정
#define IS_RECEIVER   // 받는 놈이면 주석 해제, 쏘는 놈이면 주석 처리

static const char *TAG = "CSI_TEST";

// [Rx 전용] CSI 데이터를 받았을 때 실행되는 함수
void csi_cb(void *ctx, wifi_csi_info_t *data) {
    wifi_csi_info_t *csi_info = data;
    printf("CSI_DATA,");
    for (int i = 0; i < csi_info->len; i++) {
        printf("%d,", csi_info->buf[i]); // CSI 원시 데이터 출력
    }
    printf("\n");
}

void app_main(void) {
    ESP_ERROR_CHECK(nvs_flash_init());
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());

    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_start());

    // 채널 고정
    esp_wifi_set_channel(WIFI_CHANNEL, WIFI_SECOND_CHAN_NONE);

#ifdef IS_RECEIVER
    // [RECEIVER 세팅]
    ESP_LOGI(TAG, "Mode: RECEIVER (Channel %d)", WIFI_CHANNEL);
    esp_wifi_set_csi(true);
    wifi_csi_config_t csi_config = {
        .filter_mask = WIFI_CSI_FILTER_MASK_ALL,
    };
    esp_wifi_set_csi_config(&csi_config);
    esp_wifi_set_csi_rx_cb(csi_cb, NULL);
#else
    // [TRANSMITTER 세팅]
    ESP_LOGI(TAG, "Mode: TRANSMITTER (Channel %d)", WIFI_CHANNEL);
    while (1) {
        // 더미 패킷 송신 (실제로는 비컨이나 데이터 패킷을 주기적으로 쏨)
        esp_wifi_80211_tx(WIFI_IF_STA, "HelloCSI", 8, true);
        vTaskDelay(pdMS_TO_TICKS(100)); // 0.1초 간격
    }
#endif
}