idf_component_register(
    SRCS "main.c"
    INCLUDE_DIRS "."
    REQUIRES 
        role-manager
        role-control
        signal-transmitter
        csi-measurement
        wifi-frame-sync
        baseline-storage
        data-uplink
        node-config
        nvs_flash
        esp_netif
        esp_event
        log  # esp_log 대신 log로 작성 (v5.0+ 권장)
)