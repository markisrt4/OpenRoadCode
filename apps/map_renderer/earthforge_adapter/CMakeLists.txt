# SPDX-License-Identifier: MIT
cmake_minimum_required(VERSION 3.20)
project(orc_earthforge_adapter LANGUAGES CXX)
# Reference revision (verify installed provenance separately): 89a6ca62af2b61769acb72895c47cd84035611fb (v0.1.0).
find_package(EarthForge 0.1.0 EXACT CONFIG REQUIRED COMPONENTS MapLibre GeoJSON Vector)
find_package(nlohmann_json 3.10 CONFIG REQUIRED)
add_executable(orc-earthforge-probe main.cpp)
target_compile_features(orc-earthforge-probe PRIVATE cxx_std_20)
target_link_libraries(orc-earthforge-probe PRIVATE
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

find_package(PkgConfig REQUIRED)
pkg_check_modules(ORC_ZMQ REQUIRED IMPORTED_TARGET libzmq)
find_package(spdlog REQUIRED)
find_path(ORC_RAPIDJSON_INCLUDE rapidjson/document.h REQUIRED)
find_path(ORC_CPPZMQ_INCLUDE zmq.hpp REQUIRED)
target_sources(orc-earthforge-window PRIVATE
    ../src/map_command_server.cpp ../src/map_event_publisher.cpp)
target_include_directories(orc-earthforge-window PRIVATE
    ../src ${ORC_RAPIDJSON_INCLUDE} ${ORC_CPPZMQ_INCLUDE})
target_link_libraries(orc-earthforge-window PRIVATE PkgConfig::ORC_ZMQ spdlog::spdlog)

# Keep the system RapidJSON templates separate from the SDK's vendored ABI.
target_compile_definitions(orc-earthforge-window PRIVATE
    RAPIDJSON_NAMESPACE=orc_rapidjson rapidjson=orc_rapidjson)


target_sources(orc_earthforge_adapter PRIVATE orc_overlays.cpp orc_presentation.cpp)
target_link_libraries(orc_earthforge_adapter PRIVATE nlohmann_json::nlohmann_json)

option(ORC_EARTHFORGE_TESTS "Exercise application protocol parity" OFF)
if(ORC_EARTHFORGE_TESTS)
    enable_testing()
    find_package(GTest REQUIRED)
    add_executable(orc_presentation_test orc_presentation_test.cpp)
    target_link_libraries(orc_presentation_test PRIVATE orc_earthforge_adapter GTest::gtest_main)
    add_test(NAME orc_presentation COMMAND orc_presentation_test)
endif()

# Application-owned X11 drawable; no GLFW window or process transport.
pkg_check_modules(ORC_EGL REQUIRED IMPORTED_TARGET egl)
add_library(orc_earthforge_surface STATIC native_surface.cpp)
target_compile_features(orc_earthforge_surface PUBLIC cxx_std_20)
target_link_libraries(orc_earthforge_surface PUBLIC orc_earthforge_adapter
    PRIVATE X11::X11 PkgConfig::ORC_EGL)

option(ORC_EARTHFORGE_PYTHON "Build in-process native surface bindings" OFF)
if(ORC_EARTHFORGE_PYTHON)
    find_package(Python3 REQUIRED COMPONENTS Interpreter Development.Module)
    find_package(pybind11 CONFIG REQUIRED)
    set_target_properties(orc_earthforge_adapter orc_earthforge_surface
        PROPERTIES POSITION_INDEPENDENT_CODE ON)
    pybind11_add_module(_earthforge_surface MODULE surface_bindings.cpp)
    target_link_libraries(_earthforge_surface PRIVATE orc_earthforge_surface)
endif()
