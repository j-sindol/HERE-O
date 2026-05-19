idf_component_register(
    SRCS "alarm_player.c"
    INCLUDE_DIRS "include"
    REQUIRES driver esp_driver_gpio esp_driver_uart freertos log
)
