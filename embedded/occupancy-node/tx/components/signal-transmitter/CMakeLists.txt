idf_component_register(
    SRCS "signal_transmitter.c"
    INCLUDE_DIRS "include"
    REQUIRES esp_wifi esp_event esp_netif lwip node-config esp_driver_gpio esp_driver_rmt led_strip role-control
)
