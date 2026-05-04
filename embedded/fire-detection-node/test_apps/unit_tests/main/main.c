#include "unity.h"

extern void test_below_threshold(void);
extern void test_at_threshold(void);
extern void test_above_threshold(void);
extern void test_just_below_threshold(void);
extern void test_negative_temperature(void);
extern void test_threshold_change(void);
extern void test_gas_triggers_fire(void);
extern void test_gas_and_temp_both_trigger(void);

void app_main(void)
{
    UNITY_BEGIN();
    RUN_TEST(test_below_threshold);
    RUN_TEST(test_at_threshold);
    RUN_TEST(test_above_threshold);
    RUN_TEST(test_just_below_threshold);
    RUN_TEST(test_negative_temperature);
    RUN_TEST(test_threshold_change);
    RUN_TEST(test_gas_triggers_fire);
    RUN_TEST(test_gas_and_temp_both_trigger);
    UNITY_END();
}
