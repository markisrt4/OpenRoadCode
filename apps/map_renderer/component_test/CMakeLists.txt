# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

cmake_minimum_required(VERSION 3.16)
project(openroadcode-map-command-server-test LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

find_package(PkgConfig REQUIRED)
find_package(spdlog REQUIRED)
pkg_check_modules(ZMQ REQUIRED IMPORTED_TARGET libzmq)

find_path(CPPZMQ_INCLUDE_DIR zmq.hpp REQUIRED)
find_path(RAPIDJSON_INCLUDE_DIR rapidjson/document.h REQUIRED)

add_executable(
    openroadcode-map-command-server-test
    map_command_server_cli.cpp
    ../src/map_command_server.cpp
)

target_include_directories(
    openroadcode-map-command-server-test
    PRIVATE
        ${CPPZMQ_INCLUDE_DIR}
        ${RAPIDJSON_INCLUDE_DIR}
        ../src
)

target_link_libraries(
    openroadcode-map-command-server-test
    PRIVATE
        PkgConfig::ZMQ
        spdlog::spdlog
)

# This contract gate compiles without MapLibre or a graphical display.
add_executable(openroadcode-logging-contract-test logging_contract_cli.cpp)
target_include_directories(openroadcode-logging-contract-test PRIVATE
    ${RAPIDJSON_INCLUDE_DIR} ../src)
target_link_libraries(openroadcode-logging-contract-test PRIVATE spdlog::spdlog)

include(CTest)
add_executable(openroadcode-embedded-resize-test embedded_resize_cli.cpp)
add_executable(openroadcode-vehicle-motion-test vehicle_motion_cli.cpp)
add_executable(openroadcode-vehicle-style-test vehicle_style_cli.cpp)
target_include_directories(openroadcode-vehicle-style-test PRIVATE ${RAPIDJSON_INCLUDE_DIR})
add_executable(openroadcode-vehicle-commands-test vehicle_commands_cli.cpp ../src/map_command_server.cpp)
target_include_directories(openroadcode-vehicle-commands-test PRIVATE
    ${CPPZMQ_INCLUDE_DIR} ${RAPIDJSON_INCLUDE_DIR} ../src)
target_link_libraries(openroadcode-vehicle-commands-test PRIVATE PkgConfig::ZMQ spdlog::spdlog)
# Keep assertion-based regression programs active in Release builds as well.
foreach(component IN ITEMS poi-brand poi-hover weather-city-hit weather-city-hover)
    string(REPLACE "-" "_" source_name "${component}")
    add_executable(openroadcode-${component}-test ${source_name}_cli.cpp)
    target_include_directories(openroadcode-${component}-test PRIVATE ${RAPIDJSON_INCLUDE_DIR})
    target_compile_options(openroadcode-${component}-test PRIVATE -UNDEBUG)
endforeach()

if(BUILD_TESTING)
    add_test(NAME poi-brand COMMAND openroadcode-poi-brand-test
        ${CMAKE_CURRENT_SOURCE_DIR}/fixtures/poi-brands.json
        ${CMAKE_CURRENT_SOURCE_DIR}/../../../tools/map_builder/templates/openroadcode-style.json)
    add_test(NAME poi-hover COMMAND openroadcode-poi-hover-test
        ${CMAKE_CURRENT_SOURCE_DIR}/../../../tools/map_builder/templates/openroadcode-style.json)
    add_test(NAME weather-city-hit COMMAND openroadcode-weather-city-hit-test)
    add_test(NAME weather-city-hover COMMAND openroadcode-weather-city-hover-test)
    add_test(NAME embedded-resize COMMAND openroadcode-embedded-resize-test)
    add_test(NAME vehicle-motion COMMAND openroadcode-vehicle-motion-test)
    add_test(NAME vehicle-style COMMAND openroadcode-vehicle-style-test
        ${CMAKE_CURRENT_SOURCE_DIR}/../../../tools/map_builder/templates/openroadcode-style.json)
    add_test(NAME vehicle-commands COMMAND openroadcode-vehicle-commands-test)
    find_package(Python3 REQUIRED COMPONENTS Interpreter)
    add_test(NAME logging-contract
        COMMAND ${Python3_EXECUTABLE}
            ${CMAKE_CURRENT_SOURCE_DIR}/check_logging_contract.py
            $<TARGET_FILE:openroadcode-logging-contract-test>)
endif()
