#include "alarm_player.h"

#include "driver/gpio.h"
#include "driver/uart.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static const char *TAG = "alarm_player";

#define DFPLAYER_UART_NUM UART_NUM_1
#define DFPLAYER_FRAME_LEN 10
#define DFPLAYER_RX_BUF_SIZE 256
#define DFPLAYER_RX_READ_SIZE 32

static bool s_initialized = false;
static bool s_alarm_active = false;
static bool s_available = false;

static void dfplayer_send(uint8_t cmd, uint16_t arg)
{
    if (!s_available) {
        return;
    }

    uint8_t frame[DFPLAYER_FRAME_LEN] = {
        0x7E, 0xFF, 0x06, cmd, 0x00,
        (uint8_t)((arg >> 8) & 0xFF),
        (uint8_t)(arg & 0xFF),
        0x00, 0x00, 0xEF,
    };
    uint16_t sum = 0;
    for (int i = 1; i <= 6; ++i) {
        sum += frame[i];
    }
    uint16_t checksum = (uint16_t)(0U - sum);
    frame[7] = (uint8_t)((checksum >> 8) & 0xFF);
    frame[8] = (uint8_t)(checksum & 0xFF);
    ESP_LOGI(TAG, "DFPlayer TX cmd=0x%02X arg=%u", cmd, arg);
    uart_write_bytes(DFPLAYER_UART_NUM, (const char *)frame, sizeof(frame));
}

static bool dfplayer_uses_console_pins(void)
{
    return CONFIG_DFPLAYER_UART_TX_GPIO == 21 || CONFIG_DFPLAYER_UART_TX_GPIO == 20 ||
           CONFIG_DFPLAYER_UART_RX_GPIO == 21 || CONFIG_DFPLAYER_UART_RX_GPIO == 20;
}

static void alarm_button_task(void *arg)
{
    int last_level = 1;
    while (true) {
        int level = gpio_get_level(CONFIG_ALARM_STOP_BUTTON_GPIO);
        if (last_level == 1 && level == 0 && s_alarm_active) {
            ESP_LOGI(TAG, "stop button pressed -> alarm off");
            alarm_player_stop();
        }
        last_level = level;
        vTaskDelay(pdMS_TO_TICKS(30));
    }
}

static void alarm_uart_rx_task(void *arg)
{
    uint8_t buf[DFPLAYER_RX_READ_SIZE];

    while (true) {
        int len = uart_read_bytes(
            DFPLAYER_UART_NUM,
            buf,
            sizeof(buf),
            pdMS_TO_TICKS(200));
        if (len > 0) {
            ESP_LOG_BUFFER_HEXDUMP(TAG, buf, len, ESP_LOG_INFO);
        }
    }
}

void alarm_player_init(void)
{
    if (s_initialized) {
        return;
    }

    s_initialized = true;

    if (dfplayer_uses_console_pins()) {
        ESP_LOGW(
            TAG,
            "DFPlayer UART is using GPIO %d/%d, which conflicts with the ESP32-C3 console UART pins 20/21. Reassign these pins in menuconfig before expecting stable DFPlayer behavior.",
            CONFIG_DFPLAYER_UART_TX_GPIO,
            CONFIG_DFPLAYER_UART_RX_GPIO);
    }

    uart_config_t uart_cfg = {
        .baud_rate = CONFIG_DFPLAYER_UART_BAUD_RATE,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };

    esp_err_t err = uart_driver_install(DFPLAYER_UART_NUM, DFPLAYER_RX_BUF_SIZE, 0, 0, NULL, 0);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "uart_driver_install failed: %s", esp_err_to_name(err));
        return;
    }

    err = uart_param_config(DFPLAYER_UART_NUM, &uart_cfg);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "uart_param_config failed: %s", esp_err_to_name(err));
        return;
    }

    err = uart_set_pin(
        DFPLAYER_UART_NUM,
        CONFIG_DFPLAYER_UART_TX_GPIO,
        CONFIG_DFPLAYER_UART_RX_GPIO,
        UART_PIN_NO_CHANGE,
        UART_PIN_NO_CHANGE);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "uart_set_pin failed: %s", esp_err_to_name(err));
        return;
    }

    gpio_config_t button_cfg = {
        .pin_bit_mask = 1ULL << CONFIG_ALARM_STOP_BUTTON_GPIO,
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    err = gpio_config(&button_cfg);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "gpio_config failed: %s", esp_err_to_name(err));
        return;
    }

    s_available = true;

    if (xTaskCreate(alarm_uart_rx_task, "alarm_uart_rx", 3072, NULL, 4, NULL) != pdPASS) {
        ESP_LOGE(TAG, "failed to create DFPlayer RX task");
    }

    vTaskDelay(pdMS_TO_TICKS(300));
    dfplayer_send(0x3F, 0);
    vTaskDelay(pdMS_TO_TICKS(200));
    dfplayer_send(0x06, CONFIG_DFPLAYER_VOLUME);
    vTaskDelay(pdMS_TO_TICKS(200));
    dfplayer_send(0x3F, 0);

    if (xTaskCreate(alarm_button_task, "alarm_btn", 2048, NULL, 4, NULL) != pdPASS) {
        ESP_LOGE(TAG, "failed to create alarm button task");
    }

    ESP_LOGI(
        TAG,
        "DFPlayer ready: tx=%d rx=%d stop_button=%d track=%d",
        CONFIG_DFPLAYER_UART_TX_GPIO,
        CONFIG_DFPLAYER_UART_RX_GPIO,
        CONFIG_ALARM_STOP_BUTTON_GPIO,
        CONFIG_DFPLAYER_TRACK_INDEX);
}

void alarm_player_start(void)
{
    if (!s_initialized) {
        alarm_player_init();
    }
    if (!s_available) {
        ESP_LOGW(TAG, "alarm start requested, but DFPlayer is unavailable");
        return;
    }
    if (s_alarm_active) {
        return;
    }

    /* Put the mp3 file on the SD card as /mp3/0001*.mp3 for track 1 by default. */
    dfplayer_send(0x08, 0x0002);
    vTaskDelay(pdMS_TO_TICKS(100));
    dfplayer_send(0x12, CONFIG_DFPLAYER_TRACK_INDEX);
    s_alarm_active = true;
    ESP_LOGI(TAG, "alarm started (track=%d)", CONFIG_DFPLAYER_TRACK_INDEX);
}

void alarm_player_stop(void)
{
    if (!s_initialized || !s_available) {
        return;
    }
    dfplayer_send(0x16, 0);
    s_alarm_active = false;
    ESP_LOGI(TAG, "alarm stopped");
}

bool alarm_player_is_active(void)
{
    return s_alarm_active;
}
