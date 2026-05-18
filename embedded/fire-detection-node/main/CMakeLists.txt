idf_component_register(
    SRCS "main.c"
    INCLUDE_DIRS "."
    REQUIRES ds18b20 mq2 fire-detection event-uplink alarm-player
)
