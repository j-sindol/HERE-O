idf_component_register(
    SRCS "main.c"
    INCLUDE_DIRS "."
    REQUIRES
        csi-measurement
        baseline-storage
        data-uplink
        node-config
        wifi-frame-sync
        role-control
        role-manager
        signal-transmitter
)
