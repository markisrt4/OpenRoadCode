// SPDX-License-Identifier: MIT
#include "earthforge_adapter.hpp"
#include "map_command_server.hpp"
#include "map_event_publisher.hpp"
#include <chrono>
#include <set>
#include <optional>
#include <utility>
#define GLFW_INCLUDE_NONE
#define GLFW_EXPOSE_NATIVE_X11
#include <GLFW/glfw3.h>
#include <GLFW/glfw3native.h>
#include <X11/Xlib.h>
#include <cstdlib>
#include <iostream>
#include <numbers>
#include <stdexcept>
#include <memory>

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "Usage: orc-earthforge-window <navigation-data-root>\n";
        return 2;
    }
#if defined(GLFW_PLATFORM_X11)
    glfwInitHint(GLFW_PLATFORM, GLFW_PLATFORM_X11);
#endif
    if (!glfwInit()) return 1;
    struct Terminate { ~Terminate() { glfwTerminate(); } } terminate;
    glfwWindowHint(GLFW_CLIENT_API, GLFW_OPENGL_ES_API);
    glfwWindowHint(GLFW_CONTEXT_VERSION_MAJOR, 3);
    glfwWindowHint(GLFW_CONTEXT_VERSION_MINOR, 0);
    glfwWindowHint(GLFW_STENCIL_BITS, 8);
    glfwWindowHint(GLFW_DEPTH_BITS, 16);
    glfwWindowHint(GLFW_CONTEXT_CREATION_API, GLFW_EGL_CONTEXT_API);
    auto* raw = glfwCreateWindow(640, 360, "EarthForge adapter", nullptr, nullptr);
    if (!raw) {
        glfwWindowHint(GLFW_CONTEXT_CREATION_API, GLFW_NATIVE_CONTEXT_API);
        raw = glfwCreateWindow(640, 360, "EarthForge adapter", nullptr, nullptr);
    }
    if (!raw) return 1;
    std::unique_ptr<GLFWwindow, decltype(&glfwDestroyWindow)> window(raw, glfwDestroyWindow);
    try {
        auto* display = glfwGetX11Display();
        const auto child = glfwGetX11Window(raw);
        Window parent = 0;
        if (const auto* value = std::getenv("OPENROADCODE_MAP_PARENT_WINDOW")) {
            char* end = nullptr;
            parent = std::strtoul(value, &end, 0);
            if (!parent || end == value || *end || !display || !child)
                throw std::runtime_error("Invalid X11 embedding configuration");
            XWindowAttributes attributes{};
            if (!XGetWindowAttributes(display, parent, &attributes))
                throw std::runtime_error("X11 parent unavailable");
            XReparentWindow(display, child, parent, 0, 0);
            XMapWindow(display, child);
            XSync(display, False);
        }
        earthforge::MapWindow callbacks{
            [raw] {
                glfwMakeContextCurrent(raw);
                if (glfwGetCurrentContext() != raw)
                    throw std::runtime_error("Graphics activation failed");
            },
            [] { glfwMakeContextCurrent(nullptr); },
            [raw] { glfwSwapBuffers(raw); },
            [](const char* name) { return reinterpret_cast<void*>(glfwGetProcAddress(name)); }
        };
        constexpr double radians = std::numbers::pi / 180.0;
        orc::EarthForgeAdapter earthForgeAdapter(
            argv[1], std::move(callbacks),
            [](std::string_view credit) { std::cout << "Attribution: " << credit << '\n'; },
            {{-83.05 * radians, 42.33 * radians}, 12.0, 0.0, 0.0});
        const auto endpoint = [](const char* key, const char* fallback) {
            const auto* value = std::getenv(key);
            return std::string(value && *value ? value : fallback);
        };
        MapCommandServer commands(endpoint("OPENROADCODE_BROKER_SUBSCRIBER_ENDPOINT",
                                           "tcp://127.0.0.1:5557"));
        MapEventPublisher events(endpoint("OPENROADCODE_BROKER_PUBLISHER_ENDPOINT",
                                          "tcp://127.0.0.1:5556"));
        bool follow = false;
        std::optional<earthforge::GeographicPoint> position;
        std::set<std::string> unsupported;
        auto last_report = std::chrono::steady_clock::time_point{};
        while (!glfwWindowShouldClose(raw)) {
            // Bound command processing so a busy telemetry feed cannot starve rendering.
            for (unsigned count = 0; count < 256; ++count) {
                auto command = commands.poll();
                if (!command) break;
                try {
                    auto view = earthForgeAdapter.view();
                    const auto& name = command->command;
                    if (name == "set_follow") {
                        follow = command->enabled;
                        continue;
                    }
                    if (name == "set_position") {
                        earthforge::Entity report;
                        report.id = "vehicle";
                        report.position = {command->longitude * radians,
                                           command->latitude * radians};
                        report.timestamp_s = std::chrono::duration<double>(
                            std::chrono::steady_clock::now().time_since_epoch()).count();
                        if (command->heading) report.heading_rad = *command->heading * radians;
                        else if (command->course) report.heading_rad = *command->course * radians;
                        earthForgeAdapter.update_vehicle(report);
                        position = report.position;
                        if (!follow) continue;
                        view.center = *position;
                    } else if (name == "set_camera") {
                        if (command->followPosition && !follow) continue;
                        view = {{command->longitude * radians, command->latitude * radians},
                                command->zoom, command->bearing * radians,
                                command->pitch * radians};
                        if (command->followPosition && position) view.center = *position;
                        if (!command->followPosition) follow = false;
                    } else if (name == "set_center") {
                        follow = false;
                        view.center = {command->longitude * radians, command->latitude * radians};
                    } else if (name == "set_zoom") {
                        view.zoom_level = command->zoom;
                    } else if (name == "set_bearing") {
                        follow = false;
                        view.bearing_rad = command->bearing * radians;
                    } else if (name == "set_pitch") {
                        follow = false;
                        view.pitch_rad = command->pitch * radians;
                    } else {
                        if (unsupported.insert(name).second)
                            std::cerr << "EarthForge preview: unsupported command " << name << '\n';
                        continue;
                    }
                    if (!earthForgeAdapter.set_view(view))
                        std::cerr << "EarthForge preview: camera rejected " << name << '\n';
                } catch (const std::exception& error) {
                    std::cerr << "EarthForge preview: command rejected: " << error.what() << '\n';
                }
            }
            const auto now = std::chrono::steady_clock::now();
            if (now - last_report >= std::chrono::milliseconds(250)) {
                const auto view = earthForgeAdapter.view();
                events.publishCameraState(view.center.latitude_rad / radians,
                    view.center.longitude_rad / radians, view.zoom_level,
                    view.bearing_rad / radians, view.pitch_rad / radians);
                last_report = now;
            }
            glfwPollEvents();
            if (parent) {
                XWindowAttributes p{}, c{};
                if (!XGetWindowAttributes(display, parent, &p) ||
                    !XGetWindowAttributes(display, child, &c)) break;
                if (p.width > 0 && p.height > 0 &&
                    (p.width != c.width || p.height != c.height || c.x || c.y)) {
                    XMoveResizeWindow(display, child, 0, 0, p.width, p.height);
                    XSync(display, False);
                }
            }
            int width = 0, height = 0;
            glfwGetFramebufferSize(raw, &width, &height);
            if (width <= 0 || height <= 0) {
                glfwWaitEventsTimeout(0.05);
                continue;
            }
            if (!earthForgeAdapter.render({static_cast<unsigned>(width),
                                           static_cast<unsigned>(height)}))
                throw std::runtime_error("EarthForge frame rejected");
            glfwWaitEventsTimeout(0.016);
        }
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
