// SPDX-License-Identifier: MIT
#include "native_surface.hpp"

#include <EGL/egl.h>
#include <X11/Xlib.h>
#include <stdexcept>
#include <thread>
#include <vector>

namespace orc {
struct NativeSurface::Context {
    Display* x = nullptr;
    EGLDisplay display = EGL_NO_DISPLAY;
    EGLContext context = EGL_NO_CONTEXT;
    EGLSurface surface = EGL_NO_SURFACE;
    bool initialized = false;
    const std::thread::id owner = std::this_thread::get_id();

    ~Context() {
        if (display != EGL_NO_DISPLAY && initialized) {
            if (context != EGL_NO_CONTEXT && eglGetCurrentContext() == context)
                eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
            if (surface != EGL_NO_SURFACE) eglDestroySurface(display, surface);
            if (context != EGL_NO_CONTEXT) eglDestroyContext(display, context);
            eglTerminate(display);
        }
        if (x) XCloseDisplay(x);
    }

    void check_thread() const {
        if (owner != std::this_thread::get_id())
            throw std::logic_error("EarthForge surface used outside its owner thread");
    }

    static void require(bool success, const char* message) {
        if (!success)
            throw std::runtime_error(std::string(message) + " (EGL error " +
                                     std::to_string(eglGetError()) + ")");
    }

    void open(unsigned long window) {
        x = XOpenDisplay(nullptr);
        if (!x) throw std::runtime_error("Cannot open application X11 display");
        XWindowAttributes attributes{};
        if (!window || !XGetWindowAttributes(x, window, &attributes))
            throw std::runtime_error("Invalid application drawable");
        display = eglGetDisplay(reinterpret_cast<EGLNativeDisplayType>(x));
        require(display != EGL_NO_DISPLAY, "Cannot obtain EGL display");
        require(eglInitialize(display, nullptr, nullptr), "Cannot initialize EGL");
        initialized = true;
        require(eglBindAPI(EGL_OPENGL_ES_API), "Cannot bind OpenGL ES");
        const EGLint requested[] = {
            EGL_SURFACE_TYPE, EGL_WINDOW_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES3_BIT,
            EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8,
            EGL_DEPTH_SIZE, 16, EGL_STENCIL_SIZE, 8, EGL_NONE};
        EGLint count = 0;
        require(eglChooseConfig(display, requested, nullptr, 0, &count),
                "Cannot enumerate EGL configurations");
        std::vector<EGLConfig> configs(static_cast<std::size_t>(count));
        require(eglChooseConfig(display, requested, configs.data(), count, &count),
                "Cannot select EGL configuration");
        EGLConfig chosen = nullptr;
        for (EGLint i = 0; i < count; ++i) {
            EGLint visual = 0;
            if (eglGetConfigAttrib(display, configs[i], EGL_NATIVE_VISUAL_ID, &visual) &&
                static_cast<unsigned long>(visual) == XVisualIDFromVisual(attributes.visual)) {
                chosen = configs[i];
                break;
            }
        }
        if (!chosen) throw std::runtime_error("Application drawable has no compatible ES3 EGL visual");
        const EGLint version[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
        context = eglCreateContext(display, chosen, EGL_NO_CONTEXT, version);
        require(context != EGL_NO_CONTEXT, "Cannot create ES3 context");
        surface = eglCreateWindowSurface(display, chosen,
                                         static_cast<EGLNativeWindowType>(window), nullptr);
        require(surface != EGL_NO_SURFACE, "Cannot attach EGL to application drawable");
    }

    earthforge::MapWindow callbacks() {
        return {
            [this] {
                check_thread();
                require(eglMakeCurrent(display, surface, surface, context),
                        "Cannot activate application context");
            },
            [this] {
                check_thread();
                require(eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT),
                        "Cannot release application context");
            },
            [this] {
                check_thread();
                require(eglSwapBuffers(display, surface), "Cannot present application frame");
            },
            [](const char* name) { return reinterpret_cast<void*>(eglGetProcAddress(name)); }
        };
    }
};

NativeSurface::NativeSurface(unsigned long window, const std::filesystem::path& root,
                             earthforge::CreditSink credit, const earthforge::MapCamera& view)
    : context_(std::make_unique<Context>()) {
    context_->open(window);
    adapter_ = std::make_unique<EarthForgeAdapter>(root, context_->callbacks(),
                                                  std::move(credit), view);
}

NativeSurface::~NativeSurface() = default;

bool NativeSurface::render() {
    context_->check_thread();
    EGLint width = 0, height = 0;
    Context::require(eglQuerySurface(context_->display, context_->surface, EGL_WIDTH, &width) &&
                     eglQuerySurface(context_->display, context_->surface, EGL_HEIGHT, &height),
                     "Cannot query application drawable size");
    if (width <= 0 || height <= 0) return false;
    return adapter_->render({static_cast<unsigned>(width), static_cast<unsigned>(height)});
}

EarthForgeAdapter& NativeSurface::adapter() {
    context_->check_thread();
    return *adapter_;
}
}
