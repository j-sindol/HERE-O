idf_component_register(
    SRCS "data_uplink.c"
    INCLUDE_DIRS "include"
    REQUIRES lwip node-config csi-measurement role-control
)
