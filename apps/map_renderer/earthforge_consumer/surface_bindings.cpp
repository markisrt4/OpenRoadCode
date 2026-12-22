// SPDX-License-Identifier: MIT
#include "native_surface.hpp"

#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include <cstdio>
#include <memory>
#include <numbers>
#include <thread>

namespace py = pybind11;
namespace {
constexpr double radians = std::numbers::pi / 180.0;

// The host must close explicitly before destroying its drawable.
class SurfaceBinding {
public:
    SurfaceBinding(unsigned long window, const std::string& root,
                   double longitude, double latitude, double zoom) {
        surface_ = std::make_unique<orc::NativeSurface>(
            window, root, [credit = credit_](std::string_view value) { *credit = value; },
            earthforge::MapCamera{{longitude * radians, latitude * radians}, zoom, 0, 0});
    }
    ~SurfaceBinding() {
        // Never destroy a GL context on a foreign thread.
        if (surface_ && owner_ != std::this_thread::get_id()) {
            std::fputs("EarthForge: unclosed surface destroyed on foreign thread; "
                       "native resources retained for safety\n", stderr);
            (void)surface_.release();
        }
    }
    void close() {
        check_thread();
        surface_.reset();
    }
    bool render(double now) {
        auto& surface = get();
        py::gil_scoped_release release;
        return surface.adapter().advance(now) && surface.render();
    }
    void camera(double longitude, double latitude, double zoom, double bearing,
                double pitch, bool follow) {
        if (!get().adapter().camera_command(
                {{longitude * radians, latitude * radians}, zoom, bearing * radians,
                 pitch * radians}, follow))
            throw std::runtime_error("Camera rejected");
    }
    py::tuple view() {
        const auto v = get().adapter().view();
        return py::make_tuple(v.center.longitude_rad / radians, v.center.latitude_rad / radians,
                              v.zoom_level, v.bearing_rad / radians, v.pitch_rad / radians);
    }
    bool pan(double right, double up) { return get().adapter().pan_pixels(right, up); }
    bool zoom(double delta) { return get().adapter().zoom_by(delta); }
    void follow(bool enabled) { get().adapter().set_follow(enabled); }
    void position(double longitude, double latitude, std::optional<double> heading,
                  std::optional<double> course, std::optional<double> speed,
                  bool smooth, double now) {
        if (heading) *heading *= radians;
        if (course) *course *= radians;
        get().adapter().update_vehicle({{longitude * radians, latitude * radians}, heading},
                                       course, speed, smooth, now);
    }
    bool overlay(const std::string& command, const std::string& geojson) {
        return get().adapter().update_overlay(command, geojson);
    }
    py::object ground(double x, double y) {
        const auto p = get().adapter().ground({x, y});
        if (!p) return py::none();
        return py::make_tuple(p->longitude_rad / radians, p->latitude_rad / radians);
    }
    earthforge::PresentationStatistics presentation_statistics() {
        return get().presentation_statistics();
    }
    bool ready() { return get().adapter().geography_ready(); }
    std::string credit() { check_thread(); return *credit_; }
private:
    void check_thread() const {
        if (owner_ != std::this_thread::get_id())
            throw std::logic_error("Surface must be used on its owner thread");
    }
    orc::NativeSurface& get() {
        check_thread();
        if (!surface_) throw std::logic_error("Surface is closed");
        return *surface_;
    }
    const std::thread::id owner_ = std::this_thread::get_id();
    // The native callback may outlive this binding on the foreign-thread fallback.
    std::shared_ptr<std::string> credit_ = std::make_shared<std::string>();
    std::unique_ptr<orc::NativeSurface> surface_;
};
}
PYBIND11_MODULE(_earthforge_surface, module) {
    using Stats = earthforge::PresentationStatistics;
    py::class_<Stats>(module, "PresentationStatistics")
        .def_readonly("render_requests", &Stats::render_requests)
        .def_readonly("presented_frames", &Stats::presented_frames)
        .def_readonly("skipped_presentations", &Stats::skipped_presentations)
        .def_readonly("last_render_s", &Stats::last_render_s)
        .def_readonly("last_swap_s", &Stats::last_swap_s)
        .def_readonly("total_swap_s", &Stats::total_swap_s);
    py::class_<SurfaceBinding>(module, "NativeSurface")
        .def(py::init<unsigned long, const std::string&, double, double, double>())
        .def("close", &SurfaceBinding::close)
        .def_property_readonly("presentation_statistics", &SurfaceBinding::presentation_statistics)
        .def("render", &SurfaceBinding::render)
        .def("set_camera", &SurfaceBinding::camera)
        .def("view", &SurfaceBinding::view)
        .def("pan", &SurfaceBinding::pan)
        .def("zoom", &SurfaceBinding::zoom)
        .def("set_follow", &SurfaceBinding::follow)
        .def("set_position", &SurfaceBinding::position)
        .def("set_overlay", &SurfaceBinding::overlay)
        .def("ground", &SurfaceBinding::ground)
        .def("geography_ready", &SurfaceBinding::ready)
        .def("credit", &SurfaceBinding::credit);
}
