idf_component_register(
    SRCS "main.c"
    INCLUDE_DIRS "."
    REQUIRES signal-transmitter role-control role-manager node-config nvs_flash esp_event esp_netif esp_wifi
)
