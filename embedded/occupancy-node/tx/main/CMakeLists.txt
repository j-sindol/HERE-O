idf_component_register(
    SRCS "main.c"
    INCLUDE_DIRS "."
    REQUIRES signal-transmitter node-sync node-config nvs_flash esp_event esp_netif esp_wifi
)
