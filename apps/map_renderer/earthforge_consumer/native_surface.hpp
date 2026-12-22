// SPDX-License-Identifier: MIT
#pragma once

#include "earthforge_adapter.hpp"

namespace orc {
/** @brief Render directly to an existing application-owned X11 drawable.
 * Construct, use and destroy on one thread. The drawable must outlive this object.
 * No window creation, reparenting, event consumption or process transport.
 */
class NativeSurface {
public:
    /** @brief Attach EGL and EarthForge to an existing drawable.
     * @param window Existing X11 window ID.
     * @param root Navigation asset root.
     * @param credit Attribution receiver on the owner thread.
     * @param view Initial camera.
     */
    NativeSurface(unsigned long window, const std::filesystem::path& root,
                  earthforge::CreditSink credit, const earthforge::MapCamera& view);
    ~NativeSurface();
    NativeSurface(const NativeSurface&) = delete;
    NativeSurface& operator=(const NativeSurface&) = delete;
    /** @brief Render at the current drawable size.
     * @return True when a frame was submitted.
     */
    bool render();
    /** @brief Read on the owner thread. @return Lifetime window statistics by value. */
    earthforge::PresentationStatistics presentation_statistics() const noexcept {
        return adapter_->presentation_statistics();
    }
    /** @brief Access the native adapter on the owner thread.
     * @return Borrowed adapter valid until surface destruction.
     */
    EarthForgeAdapter& adapter();
private:
    struct Context;
    std::unique_ptr<Context> context_; ///< EGL resources, destroyed after the adapter.
    std::unique_ptr<EarthForgeAdapter> adapter_; ///< Renderer using the borrowed drawable.
};
}
