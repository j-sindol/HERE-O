idf_component_register(
    SRCS "event_uplink.c"
    INCLUDE_DIRS "include"
    REQUIRES fire-detection log nvs_flash esp_wifi esp_event esp_netif mqtt lwip esp-tls
)
