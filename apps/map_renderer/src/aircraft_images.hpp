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

inline bool aircraftSilhouette(double x, double y, unsigned kind)
{
    if (kind == 1)
    {
        return (x >= 43 && x <= 53 && y >= 8 && y <= 88) ||
               (x >= 8 && x <= 88 && y >= 38 && y <= 49) ||
               (x >= 29 && x <= 67 && y >= 75 && y <= 84);
    }
    if (kind == 2)
    {
        const double dx = x - 48;
        const double dy = y - 39;
        return (dx * dx / 144 + dy * dy / 484 <= 1) ||
               (x >= 44 && x <= 52 && y >= 39 && y <= 86) ||
               (x >= 32 && x <= 64 && y >= 79 && y <= 85) ||
               (x >= 5 && x <= 91 && y >= 36 && y <= 42) ||
               (x >= 45 && x <= 51 && y >= 5 && y <= 73);
    }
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

inline mbgl::PremultipliedImage aircraftImage(bool selected, unsigned kind = 0)
{
    mbgl::PremultipliedImage image({aircraftImageSize, aircraftImageSize});
    const std::array<unsigned, 3> color = selected
        ? std::array<unsigned, 3>{255, 202, 85}
        : std::array<unsigned, 3>{255, 77, 216};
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
                    if (aircraftSilhouette(px, py, kind))
                    {
                        for (unsigned c = 0; c < 3; ++c)
                        {
                            sum[c] += color[c];
                        }
                        sum[3] += 255;
                    }
                    else if (aircraftSilhouette(px - 3, py, kind) ||
                             aircraftSilhouette(px + 3, py, kind) ||
                             aircraftSilhouette(px, py - 3, kind) ||
                             aircraftSilhouette(px, py + 3, kind))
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
    style.addImage(std::make_unique<mbgl::style::Image>("orc-light", aircraftImage(false, 1), 2.0f));
    style.addImage(std::make_unique<mbgl::style::Image>("orc-light-selected", aircraftImage(true, 1), 2.0f));
    style.addImage(std::make_unique<mbgl::style::Image>("orc-rotor", aircraftImage(false, 2), 2.0f));
    style.addImage(std::make_unique<mbgl::style::Image>("orc-rotor-selected", aircraftImage(true, 2), 2.0f));
}
}
