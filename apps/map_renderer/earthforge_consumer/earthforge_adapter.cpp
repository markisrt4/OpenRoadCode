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
    stream_ = std::make_unique<earthforge::FeatureStream>(pack);
}
bool EarthForgeAdapter::render(earthforge::Viewport viewport) {
    if (!viewport.width_px || !viewport.height_px)
        return false;
    stream_->advance(*renderer_, renderer_->camera()->view());
    return renderer_->render_entities(viewport, entities_);
}
void EarthForgeAdapter::update_vehicle(const earthforge::Entity& report) {
    entities_.update(std::span<const earthforge::Entity>(&report, 1));
    entities_.sample(report.timestamp_s);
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
