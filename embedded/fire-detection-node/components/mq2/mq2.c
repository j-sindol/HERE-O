#include "mq2.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_log.h"

#define MQ2_ADC_CHANNEL  ADC_CHANNEL_2   /* GPIO2 */
#define MQ2_ADC_UNIT     ADC_UNIT_1

static const char *TAG = "mq2";
static adc_oneshot_unit_handle_t s_adc;
static int s_threshold;

void mq2_init(int threshold)
{
    s_threshold = threshold;

    adc_oneshot_unit_init_cfg_t unit_cfg = { .unit_id = MQ2_ADC_UNIT };
    adc_oneshot_new_unit(&unit_cfg, &s_adc);

    adc_oneshot_chan_cfg_t ch_cfg = {
        .atten    = ADC_ATTEN_DB_12,       /* 0~3.1 V */
        .bitwidth = ADC_BITWIDTH_DEFAULT,
    };
    adc_oneshot_config_channel(s_adc, MQ2_ADC_CHANNEL, &ch_cfg);

    ESP_LOGI(TAG, "MQ2 init GPIO%d, threshold=%d", MQ2_ADC_GPIO, threshold);
}

void mq2_read(mq2_result_t *result)
{
    adc_oneshot_read(s_adc, MQ2_ADC_CHANNEL, &result->raw);
    result->gas_detected = (result->raw >= s_threshold);
    ESP_LOGI(TAG, "raw=%d %s", result->raw, result->gas_detected ? "[GAS]" : "");
}
