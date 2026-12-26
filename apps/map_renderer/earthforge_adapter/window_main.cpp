// SPDX-License-Identifier: MIT
#include "pointer_input.hpp"
#include "earthforge_adapter.hpp"
#include "map_command_server.hpp"
#include "map_event_publisher.hpp"
#include <chrono>
#include <cmath>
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
            [last_credit = std::optional<std::string>{}](std::string_view credit) mutable {
                if (last_credit && *last_credit == credit) return;
                last_credit = std::string(credit);
                std::cout << "Attribution: " << credit << '\n';
            },
            {{-83.05 * radians, 42.33 * radians}, 12.0, 0.0, 0.0});
        const auto endpoint = [](const char* key, const char* fallback) {
            const auto* value = std::getenv(key);
            return std::string(value && *value ? value : fallback);
        };
        MapCommandServer commands(endpoint("OPENROADCODE_BROKER_SUBSCRIBER_ENDPOINT",
                                           "tcp://127.0.0.1:5557"));
        MapEventPublisher events(endpoint("OPENROADCODE_BROKER_PUBLISHER_ENDPOINT",
                                          "tcp://127.0.0.1:5556"));
        const auto seconds = [] {
            return std::chrono::duration<double>(
                std::chrono::steady_clock::now().time_since_epoch()).count();
        };
        struct Input {
            orc::EarthForgeAdapter& adapter;
            MapEventPublisher& events;
            orc::PointerInput pointer{};

            void zoom(double delta) {
                if (delta != 0 && adapter.zoom_by(delta))
                    events.publishManualCameraInteraction();
            }

            void move(GLFWwindow* window, double x, double y) {
                if (pointer.move(x, y, [&](double right, double up) {
                    int w, h, fw, fh;
                    glfwGetWindowSize(window, &w, &h);
                    glfwGetFramebufferSize(window, &fw, &fh);
                    return w > 0 && h > 0 && fw > 0 && fh > 0 &&
                           adapter.pan_pixels(right * fw / w, up * fh / h);
                })) events.publishManualCameraInteraction();
            }
        } input{earthForgeAdapter, events};
        glfwSetWindowUserPointer(raw, &input);
        glfwSetMouseButtonCallback(raw, [](GLFWwindow* window, int button, int action, int mods) {
            if (button != GLFW_MOUSE_BUTTON_LEFT) return;
            auto& state = *static_cast<Input*>(glfwGetWindowUserPointer(window));
            double x, y;
            glfwGetCursorPos(window, &x, &y);
            if (action == GLFW_PRESS) {
                state.pointer.press(x, y);
                return;
            }
            try {
                using Release = orc::PointerInput::Release;
                const auto result = state.pointer.release(x, y, glfwGetTime(), mods & GLFW_MOD_SHIFT);
                if (result == Release::ignored) return;
                if (result != Release::click) {
                    state.zoom(result == Release::zoom_in ? 1.0 : -1.0);
                    return;
                }
                int w, h, fw, fh;
                glfwGetWindowSize(window, &w, &h);
                glfwGetFramebufferSize(window, &fw, &fh);
                if (w <= 0 || h <= 0 || fw <= 0 || fh <= 0) return;
                const earthforge::ScreenPoint pixel{x * fw / w, y * fh / h};
                const auto point = state.adapter.ground(pixel);
                if (!point) return;
                const auto hit = state.adapter.pick(pixel);
                constexpr double degrees = 180.0 / std::numbers::pi;
                const double radius = 6 * earthforge::ground_metres_per_pixel(state.adapter.view());
                state.events.publishMapClick(point->latitude_rad * degrees,
                    point->longitude_rad * degrees, radius, hit ? hit->id : "", 0);
            } catch (const std::exception& error) { std::cerr << error.what() << '\n'; }
        });
        glfwSetWindowFocusCallback(raw, [](GLFWwindow* window, int focused) {
            if (!focused) static_cast<Input*>(glfwGetWindowUserPointer(window))->pointer = {};
        });
        glfwSetFramebufferSizeCallback(raw, [](GLFWwindow* window, int, int) {
            static_cast<Input*>(glfwGetWindowUserPointer(window))->pointer = {};
        });
        glfwSetCursorPosCallback(raw, [](GLFWwindow* window, double x, double y) {
            auto& state = *static_cast<Input*>(glfwGetWindowUserPointer(window));
            try {
                state.move(window, x, y);
            } catch (const std::exception& error) { std::cerr << error.what() << '\n'; }
        });
        glfwSetScrollCallback(raw, [](GLFWwindow* window, double, double y) {
            auto& state = *static_cast<Input*>(glfwGetWindowUserPointer(window));
            try {
                state.pointer.last_click.reset();
                state.zoom(orc::wheel_zoom(y));
            } catch (const std::exception& error) { std::cerr << error.what() << '\n'; }
        });
        std::set<std::string> unsupported;
        auto last_report = std::chrono::steady_clock::time_point{};
        while (!glfwWindowShouldClose(raw)) {
            glfwPollEvents();
            if (parent) {
                XWindowAttributes p{}, c{};
                if (!XGetWindowAttributes(display, parent, &p) ||
                    !XGetWindowAttributes(display, child, &c)) break;
                if (p.width > 0 && p.height > 0 &&
                    (p.width != c.width || p.height != c.height || c.x || c.y)) {
                    XMoveResizeWindow(display, child, 0, 0, p.width, p.height);
                    XSync(display, False);
                    glfwPollEvents();
                }
            }
            int width = 0, height = 0;
            glfwGetFramebufferSize(raw, &width, &height);
            // Bound command processing so a busy telemetry feed cannot starve rendering.
            for (unsigned count = 0; count < 256; ++count) {
                auto command = commands.poll();
                if (!command) break;
                try {
                    auto view = earthForgeAdapter.view();
                    const auto& name = command->command;
                    if (name == "set_follow") {
                        earthForgeAdapter.set_follow(command->enabled);
                        continue;
                    }
                    if (name == "set_position") {
                        const auto angle = [radians](std::optional<double> degrees) {
                            if (degrees) *degrees *= radians;
                            return degrees;
                        };
                        earthForgeAdapter.update_vehicle(
                            {{command->longitude * radians, command->latitude * radians},
                             angle(command->heading ? command->heading : command->course)},
                            angle(command->course), command->speedMps,
                            command->smoothPosition, seconds());
                        continue;
                    }
                    if (name == "set_camera") {
                        if (!earthForgeAdapter.camera_command(
                            {{command->longitude * radians, command->latitude * radians},
                             command->zoom, command->bearing * radians, command->pitch * radians},
                            command->followPosition))
                            std::cerr << "EarthForge preview: camera rejected\n";
                        continue;
                    }
                    if (name == "set_weather_radar" || name == "set_weather_field") {
                        if (!earthForgeAdapter.set_raster_overlay({
                            name == "set_weather_radar" ? "weather-radar" : "weather-field",
                            command->tileUrl, command->enabled, command->opacity,
                            static_cast<unsigned>(command->maxZoom), command->frameTime}))
                            std::cerr << "EarthForge preview: raster rejected " << name << '\n';
                        continue;
                    }
                    if (name == "set_route" || name == "set_aircraft" || name == "set_poi_results") {
                        if (!earthForgeAdapter.update_overlay(name, command->geojson))
                            std::cerr << "EarthForge preview: overlay rejected " << name << '\n';
                        continue;
                    }
                    if (name == "fit_bounds" || name == "fit_dataset") {
                        if (width > 0 && height > 0 &&
                            !(name == "fit_dataset" ? earthForgeAdapter.fit_dataset(
                                {static_cast<unsigned>(width), static_cast<unsigned>(height)}, command->padding) :
                            earthForgeAdapter.fit_bounds(
                                {command->west * radians, command->south * radians},
                                {command->east * radians, command->north * radians},
                                {static_cast<unsigned>(width), static_cast<unsigned>(height)},
                                command->padding)))
                            std::cerr << "EarthForge preview: bounds rejected\n";
                        continue;
                    }
                    if (name == "pan_screen") {
                        earthForgeAdapter.pan_pixels(command->rightPx, command->upPx);
                        continue;
                    }
                    if (name == "set_center") {
                        earthForgeAdapter.suspend_follow();
                        view.center = {command->longitude * radians, command->latitude * radians};
                    } else if (name == "set_zoom") {
                        view.zoom_level = command->zoom;
                    } else if (name == "set_bearing") {
                        earthForgeAdapter.suspend_follow();
                        view.bearing_rad = command->bearing * radians;
                    } else if (name == "set_pitch") {
                        earthForgeAdapter.suspend_follow();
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
            if (!earthForgeAdapter.advance(seconds()))
                std::cerr << "EarthForge preview: follow camera rejected\n";
            const auto now = std::chrono::steady_clock::now();
            if (now - last_report >= std::chrono::milliseconds(250)) {
                const auto view = earthForgeAdapter.view();
                events.publishCameraState(view.center.latitude_rad / radians,
                    view.center.longitude_rad / radians, view.zoom_level,
                    view.bearing_rad / radians, view.pitch_rad / radians);
                last_report = now;
            }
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
