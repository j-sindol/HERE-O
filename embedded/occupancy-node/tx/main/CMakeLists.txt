idf_component_register(
    SRCS "main.c"
    INCLUDE_DIRS "."
    REQUIRES signal-transmitter node-sync node-config
)
