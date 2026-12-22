// SPDX-License-Identifier: MIT
#include "earthforge_adapter.hpp"
#include <stdexcept>
#include <utility>

namespace orc {
EarthForgeAdapter::EarthForgeAdapter(const std::filesystem::path& root,
                                     earthforge::MapWindow window,
                                     earthforge::CreditSink credit,
                                     const earthforge::MapCamera& view) {
    auto pack = earthforge::open_map_pack(root, true);
    renderer_ = earthforge::make_maplibre_window(
        std::move(credit), std::move(window), std::move(pack.style));
    if (!renderer_ || !renderer_->camera() || !renderer_->capabilities().geography ||
        !renderer_->camera()->set_view(view))
        throw std::runtime_error("EarthForge window renderer rejected initial configuration");
    controls_ = std::make_unique<earthforge::CameraControls>(
        *renderer_->camera(), earthforge::native_motion_math(),
        renderer_->camera()->limits().maximum_tilt_rad);
    stream_ = std::make_unique<earthforge::FeatureStream>(pack);
}
bool EarthForgeAdapter::render(earthforge::Viewport viewport) {
    if (!viewport.width_px || !viewport.height_px)
        return false;
    stream_->advance(*renderer_, renderer_->camera()->view());
    return renderer_->render_entities(viewport, entities_);
}
void EarthForgeAdapter::update_vehicle(earthforge::VehicleFrame fix,
    std::optional<double> course, std::optional<double> speed, bool smooth, double now) {
    motion_.update(fix, course, speed, smooth, now);
}
bool EarthForgeAdapter::advance(double now) {
    const auto frame = motion_.sample(now);
    if (!frame) return true;
    earthforge::Entity report;
    report.id = "vehicle";
    report.position = frame->position;
    report.heading_rad = frame->heading_rad;
    report.timestamp_s = now;
    entities_.update(std::span<const earthforge::Entity>(&report, 1));
    entities_.sample(now);
    return !follow_.enabled() || follow_.apply(*renderer_->camera(), *frame);
}
bool EarthForgeAdapter::pan_pixels(double right, double up) {
    if (!controls_->drag_pixels(-right, up)) return false;
    suspend_follow();
    return true;
}
bool EarthForgeAdapter::zoom_by(double delta) { return controls_->zoom(delta); }
void EarthForgeAdapter::set_follow(bool enabled) { follow_.set_enabled(enabled); }
void EarthForgeAdapter::suspend_follow() { follow_.suspend(); }
bool EarthForgeAdapter::camera_command(const earthforge::MapCamera& pose, bool follow) {
    auto next = pose;
    auto state = follow_;
    state.camera_update(follow);
    if (follow && !state.enabled()) return true;
    if (follow && entities_.tracks().contains("vehicle"))
        next.center = entities_.tracks().at("vehicle").display.position;
    if (!set_view(next)) return false;
    follow_ = state;
    return true;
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
