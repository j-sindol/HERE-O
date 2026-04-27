#include "unity.h"
#include "fire_detection.h"

TEST_CASE("정상 온도 - 화재 미감지", "[fire_detection]")
{
    fire_detection_init(50.0f);
    fire_detection_result_t result;

    fire_detection_check(25.0f, &result);

    TEST_ASSERT_EQUAL_FLOAT(25.0f, result.temperature);
    TEST_ASSERT_FALSE(result.fire_detected);
}

TEST_CASE("임계값 정확히 - 화재 감지", "[fire_detection]")
{
    fire_detection_init(50.0f);
    fire_detection_result_t result;

    fire_detection_check(50.0f, &result);

    TEST_ASSERT_TRUE(result.fire_detected);
}

TEST_CASE("임계값 초과 - 화재 감지", "[fire_detection]")
{
    fire_detection_init(50.0f);
    fire_detection_result_t result;

    fire_detection_check(75.0f, &result);

    TEST_ASSERT_EQUAL_FLOAT(75.0f, result.temperature);
    TEST_ASSERT_TRUE(result.fire_detected);
}

TEST_CASE("임계값 바로 아래 - 화재 미감지", "[fire_detection]")
{
    fire_detection_init(50.0f);
    fire_detection_result_t result;

    fire_detection_check(49.9f, &result);

    TEST_ASSERT_FALSE(result.fire_detected);
}

TEST_CASE("음수 온도 - 화재 미감지", "[fire_detection]")
{
    fire_detection_init(50.0f);
    fire_detection_result_t result;

    fire_detection_check(-10.0f, &result);

    TEST_ASSERT_EQUAL_FLOAT(-10.0f, result.temperature);
    TEST_ASSERT_FALSE(result.fire_detected);
}

TEST_CASE("임계값 변경 반영", "[fire_detection]")
{
    fire_detection_result_t result;

    fire_detection_init(80.0f);
    fire_detection_check(60.0f, &result);
    TEST_ASSERT_FALSE(result.fire_detected);

    fire_detection_init(50.0f);
    fire_detection_check(60.0f, &result);
    TEST_ASSERT_TRUE(result.fire_detected);
}
