# SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.20)
project(orc_earthforge_consumer LANGUAGES CXX)
find_package(EarthForge CONFIG REQUIRED COMPONENTS MapLibre GeoJSON Vector)
add_executable(orc-earthforge-consumer main.cpp)
target_compile_features(orc-earthforge-consumer PRIVATE cxx_std_20)
target_link_libraries(orc-earthforge-consumer PRIVATE
    EarthForge::MapLibre EarthForge::GeoJSON EarthForge::Vector)

find_package(X11 REQUIRED)
find_package(glfw3 CONFIG REQUIRED)
add_library(orc_earthforge_adapter STATIC earthforge_adapter.cpp)
target_compile_features(orc_earthforge_adapter PUBLIC cxx_std_20)
target_include_directories(orc_earthforge_adapter PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}")
target_link_libraries(orc_earthforge_adapter PUBLIC
    EarthForge::MapLibre EarthForge::GeoJSON EarthForge::Vector)
add_executable(orc-earthforge-window window_main.cpp)
target_link_libraries(orc-earthforge-window PRIVATE orc_earthforge_adapter glfw X11::X11)
