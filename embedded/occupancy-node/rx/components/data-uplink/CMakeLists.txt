idf_component_register(
    SRCS "data_uplink.c"
    INCLUDE_DIRS "include"
    REQUIRES lwip esp_timer node-config csi-measurement role-control
)
