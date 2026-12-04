// SPDX-License-Identifier: MIT
#pragma once

#include <mbgl/style/image.hpp>
#include <mbgl/style/style.hpp>
#include <mbgl/util/image.hpp>
#include <array>
#include <cstdint>
#include <memory>
#include <utility>

namespace orc
{
inline constexpr unsigned aircraftImageSize = 96;

inline bool aircraftSilhouette(double x, double y)
{
    constexpr std::array<std::array<double, 2>, 18> outline{{
        {48, 5}, {53, 13}, {55, 34}, {88, 55}, {88, 64},
        {55, 53}, {54, 72}, {67, 83}, {67, 89}, {48, 83},
        {29, 89}, {29, 83}, {42, 72}, {41, 53}, {8, 64},
        {8, 55}, {41, 34}, {43, 13}
    }};
    bool inside = false;
    for (std::size_t i = 0, j = outline.size() - 1; i < outline.size(); j = i++)
    {
        const auto& a = outline[i];
        const auto& b = outline[j];
        if ((a[1] > y) != (b[1] > y) &&
            x < (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) + a[0])
        {
            inside = !inside;
        }
    }
    return inside;
}

inline mbgl::PremultipliedImage aircraftImage(bool selected)
{
    mbgl::PremultipliedImage image({aircraftImageSize, aircraftImageSize});
    const std::array<unsigned, 3> color = selected
        ? std::array<unsigned, 3>{255, 202, 85}
        : std::array<unsigned, 3>{39, 212, 237};
    for (unsigned y = 0; y < aircraftImageSize; ++y)
    {
        for (unsigned x = 0; x < aircraftImageSize; ++x)
        {
            std::array<unsigned, 4> sum{};
            for (unsigned sy = 0; sy < 4; ++sy)
            {
                for (unsigned sx = 0; sx < 4; ++sx)
                {
                    const double px = x + (sx + 0.5) / 4;
                    const double py = y + (sy + 0.5) / 4;
                    if (aircraftSilhouette(px, py))
                    {
                        for (unsigned c = 0; c < 3; ++c)
                        {
                            sum[c] += color[c];
                        }
                        sum[3] += 255;
                    }
                    else if (aircraftSilhouette(px - 2, py) ||
                             aircraftSilhouette(px + 2, py) ||
                             aircraftSilhouette(px, py - 2) ||
                             aircraftSilhouette(px, py + 2))
                    {
                        sum[0] += 16;
                        sum[1] += 32;
                        sum[2] += 43;
                        sum[3] += 255;
                    }
                }
            }
            const auto offset = (y * aircraftImageSize + x) * 4;
            for (unsigned c = 0; c < 4; ++c)
            {
                image.data[offset + c] = static_cast<std::uint8_t>(sum[c] / 16);
            }
        }
    }
    return image;
}

inline void addAircraftImages(mbgl::style::Style& style)
{
    style.addImage(std::make_unique<mbgl::style::Image>(
        "orc-aircraft", aircraftImage(false), 2.0f));
    style.addImage(std::make_unique<mbgl::style::Image>(
        "orc-aircraft-selected", aircraftImage(true), 2.0f));
}
}
