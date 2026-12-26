# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

cmake_minimum_required(VERSION 3.20)
project(openroadcode_map_renderer LANGUAGES CXX)
set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

# Accept existing build caches during qualification.
if(DEFINED ORC_EARTHFORGE_CONSUMER AND NOT DEFINED ORC_EARTHFORGE_ADAPTER)
    set(ORC_EARTHFORGE_ADAPTER "${ORC_EARTHFORGE_CONSUMER}")
endif()
option(ORC_EARTHFORGE_ADAPTER "Build the independent EarthForge native integration probe" OFF)
if(ORC_EARTHFORGE_ADAPTER)
    add_subdirectory(earthforge_adapter)
endif()

set(MAPLIBRE_ROOT "/src/maplibre-native" CACHE PATH "Path to MapLibre Native source tree")
set(MAPLIBRE_BUILD "${MAPLIBRE_ROOT}/build-linux-opengl" CACHE PATH "Path to MapLibre Native build tree")

find_package(PkgConfig REQUIRED)
find_package(X11 REQUIRED)
find_package(spdlog REQUIRED)
pkg_check_modules(ZMQ REQUIRED libzmq)

add_executable(openroadcode-map-renderer
    src/main.cpp
    src/map_view.cpp
    src/weather_city_view.cpp
    src/map_renderer_frontend.cpp
    src/map_command_server.cpp
    src/map_event_publisher.cpp
    src/navigation_config.cpp
    ${MAPLIBRE_ROOT}/platform/glfw/glfw_gl_backend.cpp
)

target_include_directories(openroadcode-map-renderer PRIVATE
    ${ZMQ_INCLUDE_DIRS}
    ${X11_INCLUDE_DIR}
    ${MAPLIBRE_ROOT}/include
    ${MAPLIBRE_ROOT}/src
    ${MAPLIBRE_ROOT}/platform/default/include
    ${MAPLIBRE_ROOT}/platform/glfw
    ${MAPLIBRE_ROOT}/vendor/unordered_dense/include
    ${MAPLIBRE_ROOT}/vendor/maplibre-native-base/include
    ${MAPLIBRE_ROOT}/vendor/maplibre-native-base/deps/geometry.hpp/include
    ${MAPLIBRE_ROOT}/vendor/maplibre-native-base/deps/geojson.hpp/include
    ${MAPLIBRE_ROOT}/vendor/maplibre-native-base/deps/variant/include
    ${MAPLIBRE_ROOT}/vendor/maplibre-native-base/deps/cheap-ruler-cpp/include
    ${MAPLIBRE_ROOT}/vendor/rapidjson/include
    ${MAPLIBRE_ROOT}/vendor/sqlite/include
)

target_compile_definitions(openroadcode-map-renderer PRIVATE
    EGL_NO_X11 MBGL_WITH_EGL=1 MESA_EGL_NO_X11_HEADERS
    MLN_RENDER_BACKEND_OPENGL=1 MLN_USE_UNORDERED_DENSE=1
    MLN_WITH_WAYLAND=1 RAPIDJSON_HAS_STDSTRING=1 WL_EGL_PLATFORM
)
target_compile_options(openroadcode-map-renderer PRIVATE -fno-rtti)
target_link_directories(openroadcode-map-renderer PRIVATE ${MAPLIBRE_BUILD})

target_link_libraries(openroadcode-map-renderer PRIVATE
    ${ZMQ_LIBRARIES}
    spdlog::spdlog
    ${X11_LIBRARIES}
    glfw
    ${MAPLIBRE_BUILD}/libmbgl-core.a
    ${MAPLIBRE_BUILD}/libmbgl-vendor-parsedate.a
    ${MAPLIBRE_BUILD}/vendor/maplibre-tile-spec/cpp/libmlt-cpp.a
    ${MAPLIBRE_BUILD}/vendor/maplibre-tile-spec/cpp/libfastpfor-lib.a
    ${MAPLIBRE_BUILD}/libmbgl-vendor-csscolorparser.a
    ${MAPLIBRE_BUILD}/libmbgl-harfbuzz.a
    ${MAPLIBRE_BUILD}/libmbgl-freetype.a
    ${MAPLIBRE_BUILD}/libmbgl-vendor-nunicode.a
    ${MAPLIBRE_BUILD}/libmbgl-vendor-sqlite.a
    EGL GLESv2 curl jpeg uv pthread dl rt webp icuuc icudata icui18n png z GLX OpenGL
)

# Fingerprint renderer inputs independently of unrelated application changes.
file(GLOB_RECURSE RENDERER_INPUTS CONFIGURE_DEPENDS RELATIVE "${CMAKE_CURRENT_SOURCE_DIR}"
    "${CMAKE_CURRENT_SOURCE_DIR}/src/*")
list(APPEND RENDERER_INPUTS CMakeLists.txt)
list(SORT RENDERER_INPUTS)
set(RENDERER_HASH_INPUT "")
foreach(input IN LISTS RENDERER_INPUTS)
    set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${CMAKE_CURRENT_SOURCE_DIR}/${input}")
    file(SHA256 "${CMAKE_CURRENT_SOURCE_DIR}/${input}" input_hash)
    string(APPEND RENDERER_HASH_INPUT "${input_hash}  ${input}\n")
endforeach()
string(SHA256 RENDERER_SOURCE_HASH "${RENDERER_HASH_INPUT}")
target_compile_definitions(openroadcode-map-renderer PRIVATE
    ORC_RENDERER_SOURCE_HASH="${RENDERER_SOURCE_HASH}")
