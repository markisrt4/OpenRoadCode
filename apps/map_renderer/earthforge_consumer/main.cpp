// SPDX-License-Identifier: MIT
#include "earthforge/backends/asset_renderer.hpp"
#include "earthforge/geography/feature_stream.hpp"

#include <chrono>
#include <iostream>
#include <numbers>
#include <thread>

int main(int argc, char** argv) {
    if (argc != 2) {
        std::cerr << "Usage: orc-earthforge-consumer <navigation-data-root>\n";
        return 2;
    }
    try {
        constexpr double radians = std::numbers::pi / 180.0;
        earthforge::AssetRendererOptions options;
        options.root = argv[1];
        options.initial_view = {{-83.05 * radians, 42.33 * radians}, 12.0, 0.0, 0.0};
        auto pack = earthforge::open_map_pack(options.root, true);
        earthforge::FeatureStream stream(pack);
        std::size_t frames = 0;
        auto renderer = earthforge::make_maplibre(
            [](std::string_view) {},
            [&frames](earthforge::Viewport size, std::span<const unsigned char> pixels) {
                if (pixels.size() == std::size_t(size.width_px) * size.height_px * 4)
                    ++frames;
            }, std::move(pack.style));
        if (!renderer || !renderer->camera() ||
            !renderer->camera()->set_view(options.initial_view))
            return 1;
        const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(30);
        while (std::chrono::steady_clock::now() < deadline) {
            stream.advance(*renderer, renderer->camera()->view());
            if (!renderer->render({640, 360}))
                return 1;
            if (stream.ready() && frames > 0) {
                std::cout << "EarthForge native consumer accepted geography and frame\n";
                return 0;
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(16));
        }
        std::cerr << "EarthForge consumer timed out\n";
        return 1;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
