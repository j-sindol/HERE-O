#include "ds18b20.h"
#include "esp_rom_sys.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/portmacro.h"

static const char *TAG = "ds18b20";

static gpio_num_t s_pin;

static void pull_low(void)
{
    gpio_set_level(s_pin, 0);
}

static void release(void)
{
    gpio_set_level(s_pin, 1);
}

static ds18b20_err_t onewire_reset(void)
{
    int idle = gpio_get_level(s_pin);
    if (!idle) {
        ESP_LOGW(TAG, "bus stuck LOW before reset");
    }

    /* Long power-on style hold: 1ms LOW to fully reset the slave, then check presence */
    int lo200, lo400, lo600, lo800;
    int s30, s60, s100, s150, s200, s300, s500;

    portDISABLE_INTERRUPTS();
    pull_low();
    esp_rom_delay_us(200);
    lo200 = gpio_get_level(s_pin);
    esp_rom_delay_us(200);
    lo400 = gpio_get_level(s_pin);
    esp_rom_delay_us(200);
    lo600 = gpio_get_level(s_pin);
    esp_rom_delay_us(200);
    lo800 = gpio_get_level(s_pin);   /* total 800us LOW so far */
    release();
    esp_rom_delay_us(30);
    s30  = gpio_get_level(s_pin);
    esp_rom_delay_us(30);
    s60  = gpio_get_level(s_pin);
    esp_rom_delay_us(40);
    s100 = gpio_get_level(s_pin);
    esp_rom_delay_us(50);
    s150 = gpio_get_level(s_pin);
    esp_rom_delay_us(50);
    s200 = gpio_get_level(s_pin);
    esp_rom_delay_us(100);
    s300 = gpio_get_level(s_pin);
    esp_rom_delay_us(200);
    s500 = gpio_get_level(s_pin);
    portENABLE_INTERRUPTS();

    ESP_LOGI(TAG,
             "rst LOW{200=%d 400=%d 600=%d 800=%d} HI{30=%d 60=%d 100=%d 150=%d 200=%d 300=%d 500=%d}",
             lo200, lo400, lo600, lo800,
             s30, s60, s100, s150, s200, s300, s500);

    int presence_any = (s30 == 0) || (s60 == 0) || (s100 == 0) ||
                       (s150 == 0) || (s200 == 0) || (s300 == 0);
    return presence_any ? DS18B20_OK : DS18B20_ERR_NO_DEVICE;
}

static void onewire_write_bit(int bit)
{
    portDISABLE_INTERRUPTS();
    pull_low();
    if (bit) {
        esp_rom_delay_us(1);
        release();
        esp_rom_delay_us(60);
    } else {
        esp_rom_delay_us(60);
        release();
        esp_rom_delay_us(1);
    }
    portENABLE_INTERRUPTS();
}

static int onewire_read_bit(void)
{
    portDISABLE_INTERRUPTS();
    pull_low();
    esp_rom_delay_us(3);
    release();
    esp_rom_delay_us(7);  /* sample at t=10us from falling edge, well inside 15us window */
    int bit = gpio_get_level(s_pin);
    portENABLE_INTERRUPTS();
    esp_rom_delay_us(50); /* recovery: total slot = 3+7+50 = 60us */
    return bit;
}

static void onewire_write_byte(uint8_t byte)
{
    for (int i = 0; i < 8; i++) {
        onewire_write_bit(byte & 0x01);
        byte >>= 1;
    }
}

static uint8_t onewire_read_byte(void)
{
    uint8_t byte = 0;
    for (int i = 0; i < 8; i++) {
        if (onewire_read_bit()) {
            byte |= (1 << i);
        }
    }
    return byte;
}

/* Dallas/Maxim CRC8 (polynomial 0x31) */
static uint8_t crc8(const uint8_t *data, size_t len)
{
    uint8_t crc = 0;
    for (size_t i = 0; i < len; i++) {
        uint8_t byte = data[i];
        for (int j = 0; j < 8; j++) {
            uint8_t mix = (crc ^ byte) & 0x01;
            crc >>= 1;
            if (mix) crc ^= 0x8C;
            byte >>= 1;
        }
    }
    return crc;
}

ds18b20_err_t ds18b20_init(gpio_num_t pin)
{
    s_pin = pin;
    gpio_config_t cfg = {
        .pin_bit_mask   = (1ULL << pin),
        .mode           = GPIO_MODE_INPUT_OUTPUT_OD,
        .pull_up_en     = GPIO_PULLUP_ENABLE,
        .pull_down_en   = GPIO_PULLDOWN_DISABLE,
        .intr_type      = GPIO_INTR_DISABLE,
    };
    gpio_config(&cfg);
    release();
    vTaskDelay(pdMS_TO_TICKS(10));
    int idle = gpio_get_level(pin);

    /* drive test: pull low and check, release and check */
    portDISABLE_INTERRUPTS();
    pull_low();
    esp_rom_delay_us(50);
    int low_drv = gpio_get_level(pin);
    release();
    esp_rom_delay_us(50);
    int rel = gpio_get_level(pin);
    portENABLE_INTERRUPTS();

    ESP_LOGI(TAG, "init pin=%d idle=%d after_pull_low=%d (expect 0) after_release=%d (expect 1)",
             pin, idle, low_drv, rel);
    return DS18B20_OK;
}

void ds18b20_diag_long_pulse(int ms_low, int ms_high)
{
    ESP_LOGW(TAG, "DIAG: holding LOW for %dms (probe sensor DQ pin now)", ms_low);
    pull_low();
    vTaskDelay(pdMS_TO_TICKS(ms_low));
    ESP_LOGW(TAG, "DIAG: releasing HIGH for %dms (probe sensor DQ pin now)", ms_high);
    release();
    vTaskDelay(pdMS_TO_TICKS(ms_high));
    ESP_LOGI(TAG, "DIAG: end, idle level=%d", gpio_get_level(s_pin));
}

ds18b20_err_t ds18b20_read_temp(float *out_celsius)
{
    ds18b20_err_t err;

    err = onewire_reset();
    if (err != DS18B20_OK) return err;
    onewire_write_byte(0xCC); /* SKIP ROM */
    onewire_write_byte(0x44); /* Convert T */

    vTaskDelay(pdMS_TO_TICKS(750)); /* 12-bit conversion time */

    err = onewire_reset();
    if (err != DS18B20_OK) return err;
    onewire_write_byte(0xCC); /* SKIP ROM */
    onewire_write_byte(0xBE); /* Read Scratchpad */

    uint8_t data[9];
    for (int i = 0; i < 9; i++) {
        data[i] = onewire_read_byte();
    }

    ESP_LOGI(TAG, "scratchpad: %02x %02x %02x %02x %02x %02x %02x %02x | crc=%02x (calc=%02x)",
             data[0], data[1], data[2], data[3], data[4],
             data[5], data[6], data[7], data[8], crc8(data, 8));

    if (crc8(data, 8) != data[8]) return DS18B20_ERR_CRC;

    int16_t raw = (int16_t)((data[1] << 8) | data[0]);
    *out_celsius = raw / 16.0f;
    return DS18B20_OK;
}
