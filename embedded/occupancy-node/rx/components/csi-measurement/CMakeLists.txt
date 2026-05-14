idf_component_register(
    SRCS "csi_measurement.c"
    INCLUDE_DIRS "include"
    REQUIRES esp_wifi esp_event node-config wifi-frame-sync role-control wifi-runtime
)
