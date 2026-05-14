idf_component_register(
    SRCS "role_control.c"
    INCLUDE_DIRS "include"
    REQUIRES role-manager node-config signal-transmitter lwip esp_wifi log esp_system freertos cjson nvs_flash led_strip esp_driver_gpio esp_driver_rmt wifi-runtime
)
