#include "unity.h"
#include "fire_detection.h"

void test_below_threshold(void)
{
    fire_detection_init(50.0f);
    fire_detection_result_t result;
    fire_detection_check(25.0f, false, &result);
    TEST_ASSERT_EQUAL_FLOAT(25.0f, result.temperature);
    TEST_ASSERT_FALSE(result.fire_detected);
}

void test_at_threshold(void)
{
    fire_detection_init(50.0f);
    fire_detection_result_t result;
    fire_detection_check(50.0f, false, &result);
    TEST_ASSERT_TRUE(result.fire_detected);
}

void test_above_threshold(void)
{
    fire_detection_init(50.0f);
    fire_detection_result_t result;
    fire_detection_check(75.0f, false, &result);
    TEST_ASSERT_EQUAL_FLOAT(75.0f, result.temperature);
    TEST_ASSERT_TRUE(result.fire_detected);
}

void test_just_below_threshold(void)
{
    fire_detection_init(50.0f);
    fire_detection_result_t result;
    fire_detection_check(49.9f, false, &result);
    TEST_ASSERT_FALSE(result.fire_detected);
}

void test_negative_temperature(void)
{
    fire_detection_init(50.0f);
    fire_detection_result_t result;
    fire_detection_check(-10.0f, false, &result);
    TEST_ASSERT_EQUAL_FLOAT(-10.0f, result.temperature);
    TEST_ASSERT_FALSE(result.fire_detected);
}

void test_threshold_change(void)
{
    fire_detection_result_t result;

    fire_detection_init(80.0f);
    fire_detection_check(60.0f, false, &result);
    TEST_ASSERT_FALSE(result.fire_detected);

    fire_detection_init(50.0f);
    fire_detection_check(60.0f, false, &result);
    TEST_ASSERT_TRUE(result.fire_detected);
}

void test_gas_triggers_fire(void)
{
    fire_detection_init(50.0f);
    fire_detection_result_t result;
    /* temperature below threshold but gas detected → fire */
    fire_detection_check(25.0f, true, &result);
    TEST_ASSERT_TRUE(result.gas_detected);
    TEST_ASSERT_TRUE(result.fire_detected);
}

void test_gas_and_temp_both_trigger(void)
{
    fire_detection_init(50.0f);
    fire_detection_result_t result;
    fire_detection_check(60.0f, true, &result);
    TEST_ASSERT_TRUE(result.fire_detected);
}
