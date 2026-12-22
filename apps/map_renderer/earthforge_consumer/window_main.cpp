// SPDX-License-Identifier: MIT
#include "earthforge_adapter.hpp"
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
