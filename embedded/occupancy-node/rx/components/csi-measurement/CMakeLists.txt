idf_component_register(
    SRCS "csi_measurement.c"
    INCLUDE_DIRS "include"
    REQUIRES esp_wifi esp_event esp_netif esp_timer freertos node-config wifi-frame-sync role-control
)
