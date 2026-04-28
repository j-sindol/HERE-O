idf_component_register(
    SRCS "main.c"
         "../../../components/fire-detection/test/test_fire_detection.c"
    REQUIRES unity fire-detection
)
