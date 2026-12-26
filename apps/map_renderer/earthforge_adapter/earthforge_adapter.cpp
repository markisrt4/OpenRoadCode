// SPDX-License-Identifier: MIT
#include "earthforge_adapter.hpp"
#include "earthforge/transport/orc_presentation.hpp"
#include <stdexcept>
#include <utility>

namespace orc {
EarthForgeAdapter::EarthForgeAdapter(const std::filesystem::path& root,
                                     earthforge::MapWindow window,
                                     earthforge::CreditSink credit,
                                     const earthforge::MapCamera& view) {
    auto pack = earthforge::open_map_pack(root, false);
    auto source_credit = pack.regional_credit;
    if (!pack.national.empty())
        source_credit += " · U.S. Census Bureau (TIGER/Line)";
    credit(source_credit);
    renderer_ = earthforge::make_maplibre_window(
        [sink = std::move(credit), source_credit = std::move(source_credit)](
            std::string_view additional) {
            auto combined = source_credit;
            if (!additional.empty() && additional != source_credit)
                combined += " · " + std::string(additional);
            sink(combined);
        }, std::move(window), std::move(pack.style));
    if (!renderer_ || !renderer_->camera() || !renderer_->capabilities().geography ||
        !renderer_->camera()->set_view(view))
        throw std::runtime_error("EarthForge window renderer rejected initial configuration");
    controls_ = std::make_unique<earthforge::CameraControls>(
        *renderer_->camera(), earthforge::native_motion_math(),
        renderer_->camera()->limits().maximum_tilt_rad);
    bounds_ = earthforge::vector_pack_bounds(pack.regional);
    stream_ = std::make_unique<earthforge::FeatureStream>(pack);
}
bool EarthForgeAdapter::render(earthforge::Viewport viewport) {
    if (!viewport.width_px || !viewport.height_px)
        return false;
    // MapLibre retains native vector styling; shared snapshots remain available for queries.
    stream_->advance(*renderer_, renderer_->camera()->view(), false);
    return scene_.render(*renderer_, viewport);
}
void EarthForgeAdapter::update_vehicle(earthforge::VehicleFrame fix,
    std::optional<double> course, std::optional<double> speed, bool smooth, double now) {
    motion_.update(fix, course, speed, smooth, now);
}
bool EarthForgeAdapter::advance(double now) {
    const auto frame = motion_.sample(now);
    if (!frame) return true;
    scene_.overlays().update_vehicle(frame);
    return !follow_.enabled() || follow_.apply(*renderer_->camera(), *frame);
}
bool EarthForgeAdapter::pan_pixels(double right, double up) {
    if (!controls_->drag_pixels(-right, up)) return false;
    suspend_follow();
    return true;
}
bool EarthForgeAdapter::zoom_by(double delta) {
    const double before = view().zoom_level;
    if (!controls_->zoom(delta) || view().zoom_level == before) return false;
    suspend_follow();
    return true;
}
void EarthForgeAdapter::set_follow(bool enabled) { follow_.set_enabled(enabled); }
void EarthForgeAdapter::suspend_follow() { follow_.suspend(); }
bool EarthForgeAdapter::camera_command(const earthforge::MapCamera& pose, bool follow) {
    auto next = pose;
    auto state = follow_;
    state.camera_update(follow);
    if (follow && !state.enabled()) return true;
    if (follow && scene_.overlays().snapshot().vehicle)
        next.center = scene_.overlays().snapshot().vehicle->position;
    if (!set_view(next)) return false;
    follow_ = state;
    return true;
}
bool EarthForgeAdapter::fit_bounds(earthforge::GeographicPoint southwest,
    earthforge::GeographicPoint northeast, earthforge::Viewport viewport, double padding) {
    if (!controls_->fit_bounds(southwest, northeast, viewport.width_px,
                              viewport.height_px, padding)) return false;
    suspend_follow();
    return true;
}
bool EarthForgeAdapter::update_overlay(std::string_view command, std::string_view geojson) {
    if (command != "set_route" && command != "set_aircraft" && command != "set_poi_results")
        return false;
    std::string payload = "{\"command\":\"";
    payload += command;
    payload += "\",\"geojson\":";
    payload += geojson;
    payload += '}';
    return earthforge::apply_orc_overlay(payload, scene_.overlays());
}
bool EarthForgeAdapter::set_raster_overlay(const earthforge::RasterOverlay& overlay) {
    return renderer_->set_raster_overlay(overlay);
}
bool EarthForgeAdapter::fit_dataset(earthforge::Viewport viewport, double padding) {
    return bounds_ && fit_bounds(bounds_->first, bounds_->second, viewport, padding);
}
std::optional<earthforge::FeatureHit> EarthForgeAdapter::pick(earthforge::ScreenPoint pixel) {
    return scene_.pick(pixel, [this](earthforge::GeographicPoint point, double height) {
        if (height != 0) return std::optional<earthforge::ScreenPoint>{};
        return renderer_->project_ground(point);
    }, 6);
}
std::optional<earthforge::GeographicPoint> EarthForgeAdapter::ground(
    earthforge::ScreenPoint pixel) const {
    return renderer_->unproject_ground(pixel);
}
bool EarthForgeAdapter::set_view(const earthforge::MapCamera& view) {
    return renderer_->camera()->set_view(view);
}
earthforge::MapCamera EarthForgeAdapter::view() const {
    return renderer_->camera()->view();
}
bool EarthForgeAdapter::geography_ready() const noexcept {
    return stream_->ready();
}
}
