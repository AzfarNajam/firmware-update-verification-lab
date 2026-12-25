idf_component_register(SRCS "meter.c" INCLUDE_DIRS "." "../../wokwi"
    PRIV_REQUIRES app_update esp_timer efuse bootloader_support esp_partition esp_app_format)
