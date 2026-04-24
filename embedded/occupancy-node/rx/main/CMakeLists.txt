idf_component_register(
    SRCS "main.c"
    INCLUDE_DIRS "."
    REQUIRES csi-measurement baseline-storage node-sync data-uplink node-config
)
