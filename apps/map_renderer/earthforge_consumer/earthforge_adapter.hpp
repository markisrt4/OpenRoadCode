// SPDX-License-Identifier: MIT
#pragma once
#include "earthforge/backends/native.hpp"
#include "earthforge/geography/feature_stream.hpp"
#include <filesystem>
#include "earthforge/scene/scene.hpp"
#include "earthforge/camera/camera_controls.hpp"
#include "earthforge/scene/entities.hpp"

namespace orc {
/** @brief Adapt a host-owned graphics window to native EarthForge.
 * Construct, render and destroy on the window thread.
 */
class EarthForgeAdapter {
public:
    /** @brief Open shared geography and direct window rendering.
     * @param root Existing navigation assets.
     * @param window Host callbacks, valid until adapter destruction.
     * @param credit Host attribution receiver.
     * @param view Initial native camera.
     */
    EarthForgeAdapter(const std::filesystem::path& root, earthforge::MapWindow window,
                      earthforge::CreditSink credit, const earthforge::MapCamera& view);
    /** @brief Submit a frame using the current camera.
     * @param viewport Physical framebuffer dimensions.
     * @return Whether the renderer accepted the frame.
     */
    bool render(earthforge::Viewport viewport);
    /** @brief Read on the owner thread. @return Lifetime window statistics by value. */
    earthforge::PresentationStatistics presentation_statistics() const noexcept {
        return renderer_->presentation_statistics();
    }
    /** @brief Update the native camera.
     * @param view Requested native camera.
     * @return Whether the camera accepted the view.
     */
    bool set_view(const earthforge::MapCamera& view);
    /** @brief Return the current native camera. */
    earthforge::MapCamera view() const;
    /** @brief Return whether a geographic snapshot has been accepted. */
    bool geography_ready() const noexcept;
    /** @brief Submit an authoritative vehicle report.
     * @param fix Native pose.
     * @param course Optional course.
     * @param speed Optional speed.
     * @param smooth Whether to smooth motion.
     * @param now Current motion timestamp.
     */
    void update_vehicle(earthforge::VehicleFrame fix, std::optional<double> course,
                        std::optional<double> speed, bool smooth, double now);
    bool pan_pixels(double right, double up);
    bool zoom_by(double delta);
    void set_follow(bool enabled);
    bool camera_command(const earthforge::MapCamera& pose, bool follow);
    void suspend_follow();
    bool advance(double now);
    bool fit_dataset(earthforge::Viewport viewport, double padding);
    std::optional<earthforge::FeatureHit> pick(earthforge::ScreenPoint pixel);
    std::optional<earthforge::GeographicPoint> ground(earthforge::ScreenPoint pixel) const;
    bool set_raster_overlay(const earthforge::RasterOverlay& overlay);
    bool fit_bounds(earthforge::GeographicPoint southwest,
                    earthforge::GeographicPoint northeast,
                    earthforge::Viewport viewport, double padding);
    bool update_overlay(std::string_view command, std::string_view geojson);
private:
    earthforge::Scene scene_;
    std::optional<std::pair<earthforge::GeographicPoint, earthforge::GeographicPoint>> bounds_; ///< Native entity inventory.
    std::unique_ptr<earthforge::RendererIf> renderer_; ///< Native renderer.
    earthforge::VehicleMotion motion_{earthforge::native_motion_math()};
    earthforge::VehicleFollow follow_;
    std::unique_ptr<earthforge::CameraControls> controls_;
    std::unique_ptr<earthforge::FeatureStream> stream_; ///< Shared native streaming.
};
}
