idf_component_register(SRCS "sensor.c" INCLUDE_DIRS "." REQUIRES esp_driver_i2c esp_app_format)
target_compile_definitions(${COMPONENT_LIB} PRIVATE BME280_ADDR=${BME280_ADDR})
