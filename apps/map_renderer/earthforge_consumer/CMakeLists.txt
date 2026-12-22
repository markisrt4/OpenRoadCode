# SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.20)
project(orc_earthforge_consumer LANGUAGES CXX)
find_package(EarthForge CONFIG REQUIRED COMPONENTS MapLibre GeoJSON Vector)
add_executable(orc-earthforge-consumer main.cpp)
target_compile_features(orc-earthforge-consumer PRIVATE cxx_std_20)
target_link_libraries(orc-earthforge-consumer PRIVATE
    EarthForge::MapLibre EarthForge::GeoJSON EarthForge::Vector)
