#include "event_uplink.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_wifi.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_sntp.h"
#include "nvs_flash.h"
#include "mqtt_client.h"
#include "esp_crt_bundle.h"
#include "driver/gpio.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/event_groups.h"
#include <string.h>
#include <time.h>
#include <stdio.h>

static const char *TAG = "event_uplink";

#define WIFI_CONNECTED_BIT BIT0
#define WIFI_FAIL_BIT      BIT1
#define WIFI_MAX_RETRY     5

static EventGroupHandle_t s_wifi_events;
static esp_mqtt_client_handle_t s_mqtt;
static char s_serial[32];
static char s_home_id[64] = CONFIG_MQTT_DEFAULT_HOME_ID;
static bool s_mqtt_connected = false;
static bool s_home_assigned  = false; /* true only after server sends home-assignment */
static bool s_fire_active = false; /* true while temp is above threshold — prevents re-send */
static char s_esp_on_topic[128] = ""; /* hereo/{home_id}/control/esp/on */

static const char *s_ssid_list[]     = { CONFIG_WIFI_SSID,  CONFIG_WIFI_SSID2  };
static const char *s_pass_list[]     = { CONFIG_WIFI_PASSWORD, CONFIG_WIFI_PASSWORD2 };
static int         s_wifi_idx        = 0; /* which SSID we're currently trying */
static int         s_retry_count     = 0;

static void relay_on(void)
{
    gpio_set_level(CONFIG_RELAY_GPIO_NUM, 1);
    ESP_LOGI(TAG, "Relay ON (GPIO %d)", CONFIG_RELAY_GPIO_NUM);
}

static void relay_gpio_init(void)
{
    gpio_config_t io_conf = {
        .pin_bit_mask = (1ULL << CONFIG_RELAY_GPIO_NUM),
        .mode         = GPIO_MODE_OUTPUT,
        .pull_up_en   = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type    = GPIO_INTR_DISABLE,
    };
    gpio_config(&io_conf);
    gpio_set_level(CONFIG_RELAY_GPIO_NUM, 0);
}

static void make_serial(void)
{
    uint8_t mac[6];
    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    snprintf(s_serial, sizeof(s_serial), "FS-MAC-%02x:%02x:%02x:%02x:%02x:%02x",
             mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
}

static void iso8601_now(char *buf, size_t len)
{
    time_t now;
    time(&now);
    struct tm t;
    gmtime_r(&now, &t);
    strftime(buf, len, "%Y-%m-%dT%H:%M:%S.000Z", &t);
}

/* ── WiFi ── */

static void switch_to_next_ssid(void)
{
    int next = (s_wifi_idx + 1) % 2;
    if (s_ssid_list[next][0] == '\0') {
        /* no second SSID configured — keep retrying the first */
        ESP_LOGW(TAG, "No secondary SSID configured, retrying primary");
        s_retry_count = 0;
        esp_wifi_connect();
        return;
    }
    s_wifi_idx = next;
    s_retry_count = 0;
    ESP_LOGI(TAG, "Switching to SSID: [%s]", s_ssid_list[s_wifi_idx]);
    wifi_config_t wcfg = {
        .sta.threshold.authmode = WIFI_AUTH_WPA2_PSK,
        .sta.sae_pwe_h2e        = WPA3_SAE_PWE_BOTH,
    };
    strlcpy((char *)wcfg.sta.ssid,     s_ssid_list[s_wifi_idx],  sizeof(wcfg.sta.ssid));
    strlcpy((char *)wcfg.sta.password, s_pass_list[s_wifi_idx],  sizeof(wcfg.sta.password));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wcfg));
    esp_wifi_connect();
}

static void on_wifi_event(void *arg, esp_event_base_t base,
                          int32_t id, void *data)
{
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        s_retry_count++;
        ESP_LOGW(TAG, "WiFi disconnected (retry %d/%d, SSID: %s)",
                 s_retry_count, WIFI_MAX_RETRY, s_ssid_list[s_wifi_idx]);
        if (s_retry_count >= WIFI_MAX_RETRY) {
            switch_to_next_ssid();
        } else {
            esp_wifi_connect();
        }
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        s_retry_count = 0;
        ESP_LOGI(TAG, "WiFi connected to [%s]", s_ssid_list[s_wifi_idx]);
        xEventGroupSetBits(s_wifi_events, WIFI_CONNECTED_BIT);
    }
}

static void wifi_start(void)
{
    s_wifi_events = xEventGroupCreate();
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();

    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));

    esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_wifi_event, NULL);
    esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_wifi_event, NULL);

    wifi_config_t wcfg = {
        .sta.threshold.authmode = WIFI_AUTH_WPA2_PSK,
        .sta.sae_pwe_h2e        = WPA3_SAE_PWE_BOTH,
    };
    strlcpy((char *)wcfg.sta.ssid,     s_ssid_list[0], sizeof(wcfg.sta.ssid));
    strlcpy((char *)wcfg.sta.password, s_pass_list[0], sizeof(wcfg.sta.password));
    ESP_LOGI(TAG, "Connecting to SSID: [%s]", s_ssid_list[0]);
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wcfg));
    ESP_ERROR_CHECK(esp_wifi_start());
    esp_wifi_set_max_tx_power(34); /* 8.5 dBm (unit: 0.25 dBm) */

    xEventGroupWaitBits(s_wifi_events, WIFI_CONNECTED_BIT,
                        pdFALSE, pdTRUE, portMAX_DELAY);
}

/* ── SNTP ── */

static void sntp_sync(void)
{
    esp_sntp_setoperatingmode(SNTP_OPMODE_POLL);
    esp_sntp_setservername(0, "time.google.com");
    esp_sntp_setservername(1, "time.cloudflare.com");
    esp_sntp_setservername(2, "pool.ntp.org");
    esp_sntp_init();

    time_t now = 0;
    int retry = 0;
    while (now < 1000000000LL && retry++ < 60) {
        vTaskDelay(pdMS_TO_TICKS(1000));
        time(&now);
    }

    if (now < 1000000000LL) {
        ESP_LOGW(TAG, "NTP sync failed, timestamp will be inaccurate");
    } else {
        ESP_LOGI(TAG, "NTP synced");
    }
}

/* ── MQTT ── */

static void handle_home_assignment(const char *data, int data_len)
{
    /* find "home_id":"<value>" in the payload */
    const char *key = "\"home_id\"";
    const char *p = (const char *)memmem(data, data_len, key, strlen(key));
    if (!p) return;

    p += strlen(key);
    p = memchr(p, '"', data_len - (p - data));
    if (!p) return;
    p++; /* skip opening quote */

    const char *end = memchr(p, '"', data_len - (p - data));
    if (!end) return;

    size_t len = end - p;
    if (len >= sizeof(s_home_id)) return;

    memcpy(s_home_id, p, len);
    s_home_id[len] = '\0';
    s_home_assigned = true;
    ESP_LOGI(TAG, "home_id assigned: %s", s_home_id);

    snprintf(s_esp_on_topic, sizeof(s_esp_on_topic),
             "hereo/%s/control/esp/on", s_home_id);
    esp_mqtt_client_subscribe(s_mqtt, s_esp_on_topic, 1);
    ESP_LOGI(TAG, "Subscribed: %s", s_esp_on_topic);
}

static void on_mqtt_event(void *arg, esp_event_base_t base,
                          int32_t id, void *data)
{
    esp_mqtt_event_handle_t ev = data;

    switch (id) {
    case MQTT_EVENT_CONNECTED:
        s_mqtt_connected = true;
        ESP_LOGI(TAG, "MQTT connected");
        {
            char topic[96];
            snprintf(topic, sizeof(topic), "hereo/device/%s/home-assignment", s_serial);
            esp_mqtt_client_subscribe(s_mqtt, topic, 1);
            ESP_LOGI(TAG, "Subscribed: %s", topic);
        }
        break;

    case MQTT_EVENT_DISCONNECTED:
        s_mqtt_connected = false;
        ESP_LOGW(TAG, "MQTT disconnected");
        break;

    case MQTT_EVENT_DATA: {
        char topic[128];
        snprintf(topic, sizeof(topic), "hereo/device/%s/home-assignment", s_serial);
        if (ev->topic_len == (int)strlen(topic) &&
            strncmp(ev->topic, topic, ev->topic_len) == 0) {
            handle_home_assignment(ev->data, ev->data_len);
            break;
        }
        if (s_esp_on_topic[0] != '\0' &&
            ev->topic_len == (int)strlen(s_esp_on_topic) &&
            strncmp(ev->topic, s_esp_on_topic, ev->topic_len) == 0) {
            relay_on();
        }
        break;
    }

    default:
        break;
    }
}

static void mqtt_start(void)
{
    esp_mqtt_client_config_t cfg = {
        .broker.address.uri                        = CONFIG_MQTT_BROKER_URI,
        .broker.verification.crt_bundle_attach     = esp_crt_bundle_attach,
        .credentials.client_id                     = s_serial,
    };
    s_mqtt = esp_mqtt_client_init(&cfg);
    esp_mqtt_client_register_event(s_mqtt, ESP_EVENT_ANY_ID, on_mqtt_event, NULL);
    esp_mqtt_client_start(s_mqtt);
}

/* ── Background task: WiFi 연결 후 NTP + MQTT 시작 ── */

static void uplink_task(void *arg)
{
    xEventGroupWaitBits(s_wifi_events, WIFI_CONNECTED_BIT,
                        pdFALSE, pdTRUE, portMAX_DELAY);
    sntp_sync();
    mqtt_start();
    vTaskDelete(NULL);
}

/* ── Public API ── */

void event_uplink_init(void)
{
    relay_gpio_init();
    make_serial();
    ESP_LOGI(TAG, "Serial: %s", s_serial);

    ESP_ERROR_CHECK(nvs_flash_init());
    wifi_start(); /* non-blocking */
    xTaskCreate(uplink_task, "uplink", 4096, NULL, 5, NULL);
}

void event_uplink_report(const fire_detection_result_t *result)
{
    printf("[TEMP] %.2f C\n", result->temperature);

    if (result->fire_detected) {
        printf("[ALERT] FIRE DETECTED\n");

        if (s_fire_active) return; /* already sent for this trigger */

        if (!s_mqtt_connected) {
            ESP_LOGW(TAG, "MQTT not connected, firealarm not sent");
            return;
        }
        if (!s_home_assigned) {
            ESP_LOGW(TAG, "home_id not received yet, firealarm not sent");
            return;
        }

        char timestamp[32];
        iso8601_now(timestamp, sizeof(timestamp));

        char payload[256];
        snprintf(payload, sizeof(payload),
                 "{\"home_id\":\"%s\",\"serial_number\":\"%s\",\"timestamp\":\"%s\"}",
                 s_home_id, s_serial, timestamp);

        char topic[96];
        snprintf(topic, sizeof(topic), "hereo/%s/event/firealarm", s_home_id);

        int msg_id = esp_mqtt_client_publish(s_mqtt, topic, payload, 0, 1, 0);
        if (msg_id >= 0) {
            s_fire_active = true;
            ESP_LOGI(TAG, "Firealarm sent → %s", topic);
        } else {
            ESP_LOGE(TAG, "Publish failed");
        }
    } else {
        s_fire_active = false; /* reset when temperature drops below threshold */
    }
}
