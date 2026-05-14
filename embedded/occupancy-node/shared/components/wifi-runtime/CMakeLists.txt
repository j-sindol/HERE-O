idf_component_register(
    SRCS "wifi_runtime.c"
    INCLUDE_DIRS "include"
    REQUIRES esp_wifi esp_event esp_netif node-config
)
