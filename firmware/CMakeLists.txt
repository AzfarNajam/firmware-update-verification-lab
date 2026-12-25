cmake_minimum_required(VERSION 3.16)
set(COMPONENTS main)
set(PROJECT_VER "1.0")
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(meter)
# Set the signed app descriptor from the same fixture header as the UART label.
idf_component_get_property(desc esp_app_format COMPONENT_LIB)
target_compile_options(${desc} PRIVATE "-include" "${CMAKE_CURRENT_SOURCE_DIR}/main/release.h")
