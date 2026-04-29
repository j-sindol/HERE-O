idf_component_register(
    SRCS "role_manager.c"
    INCLUDE_DIRS "include"
    REQUIRES nvs_flash log node-config
)