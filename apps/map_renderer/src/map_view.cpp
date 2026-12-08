// SPDX-FileCopyrightText: 2026 Mark G. Russell
// SPDX-License-Identifier: MIT
#include "map_view.hpp"
#include "embedded_resize.hpp"
#include "glfw_backend.hpp"
#include "map_renderer_frontend.hpp"
#include "orc_logging.hpp"
#include "weather_city_hit.hpp"
#include <mbgl/gfx/backend.hpp>
#include <mbgl/gfx/backend_scope.hpp>
#include <mbgl/renderer/query.hpp>
#include <mbgl/renderer/renderer.hpp>
#include <mbgl/util/logging.hpp>
#include <rapidjson/document.h>
#define GLFW_INCLUDE_ES3
#define GLFW_EXPOSE_NATIVE_X11
#define GL_GLEXT_PROTOTYPES
#include <GLFW/glfw3.h>
#if defined(__linux__)
#include <GLFW/glfw3native.h>
#include <X11/Xlib.h>
#endif
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <mbgl/util/tile_coordinate.hpp>
#include <optional>
#include <sstream>
#include <string>

namespace
{
constexpr std::size_t kPoiSampleLimit = 15;
void                  glfwError(int error, const char *description)
{
    mbgl::Log::Error(mbgl::Event::OpenGL,
                     std::string("GLFW error (") + std::to_string(error) + "): " + description);
}
std::string stringProperty(const mbgl::Feature &feature, const char *key)
{
    const auto it = feature.properties.find(key);
    if (it == feature.properties.end() || !it->second.is<std::string>())
    {
        return {};
    }
    return it->second.get<std::string>();
}
std::string lower(std::string value)
{
    std::transform(value.begin(), value.end(), value.begin(),
                   [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    return value;
}
bool categoryMatches(const mbgl::Feature &feature, const std::string &requested)
{
    const auto c = lower(stringProperty(feature, "class"));
    const auto s = lower(stringProperty(feature, "subclass"));
    if (requested == "food")
    {
        return c == "restaurant" || c == "fast_food" || c == "cafe" || c == "food" ||
               s == "restaurant" || s == "fast_food" || s == "cafe";
    }
    if (requested == "fuel")
    {
        return c == "fuel" || c == "gas_station" || s == "fuel" || s == "gas_station";
    }
    if (requested == "grocery")
    {
        return c == "grocery" || c == "supermarket" || s == "grocery" || s == "supermarket" ||
               s == "convenience";
    }
    return false;
}
std::optional<mbgl::LatLng> pointCoordinate(const mbgl::Feature &feature)
{
    return feature.geometry.match(
        [](const mapbox::geometry::point<double> &p) -> std::optional<mbgl::LatLng>
        { return mbgl::LatLng{p.y, p.x}; },
        [](const auto &) -> std::optional<mbgl::LatLng> { return std::nullopt; });
}
void logPoiSample(const mbgl::Feature &feature, std::size_t index)
{
    std::string name = stringProperty(feature, "name:latin");
    if (name.empty())
    {
        name = stringProperty(feature, "name");
    }
    {
        std::ostringstream details;
        details << "[map_renderer] POI sample " << index << " name=\"" << name << "\" class=\""
                << stringProperty(feature, "class") << "\" subclass=\""
                << stringProperty(feature, "subclass") << "\" amenity=\""
                << stringProperty(feature, "amenity") << "\" shop=\""
                << stringProperty(feature, "shop") << "\" brand=\""
                << stringProperty(feature, "brand") << "\"";
        orc::log("DEBUG", "map_renderer.view", "poi.sample", details.str());
    }
}
#if defined(__linux__)
Window configuredX11Parent()
{
    const char *value = std::getenv("OPENROADCODE_MAP_PARENT_WINDOW");
    if (!value || !*value)
    {
        return 0;
    }
    char               *end      = nullptr;
    const unsigned long parentId = std::strtoul(value, &end, 0);
    return end != value && *end == '\0' ? static_cast<Window>(parentId) : 0;
}
std::optional<EmbeddedResizePlan> fitToX11Parent(GLFWwindow *window, EmbeddedSize mapSize = {},
                                                 EmbeddedSize framebufferSize = {},
                                                 bool         force           = false)
{
    const auto  now       = std::chrono::steady_clock::now();
    static auto lastCheck = now - std::chrono::milliseconds(100);
    if (!force && now - lastCheck < std::chrono::milliseconds(100))
    {
        return std::nullopt;
    }
    lastCheck            = now;
    const Window parent  = configuredX11Parent();
    Display     *display = glfwGetX11Display();
    const Window child   = glfwGetX11Window(window);
    if (!display || parent == 0 || child == 0)
    {
        return std::nullopt;
    }
    XWindowAttributes attributes{};
    XWindowAttributes childAttributes{};
    if (!XGetWindowAttributes(display, parent, &attributes) ||
        !XGetWindowAttributes(display, child, &childAttributes))
    {
        return std::nullopt;
    }
    const auto plan = planEmbeddedResize({attributes.width, attributes.height},
                                         {childAttributes.width, childAttributes.height}, mapSize,
                                         framebufferSize);
    if (!plan)
    {
        return std::nullopt;
    }
    if (plan->resizeWindow || childAttributes.x != 0 || childAttributes.y != 0)
    {
        // Query and resize the actual native child, independently of GLFW's
        // ConfigureNotify cache. X11 window and framebuffer sizes are pixels.
        XMoveResizeWindow(display, child, 0, 0, attributes.width, attributes.height);
        XSync(display, False);
        glfwPollEvents();
    }
    return plan;
}
void embedInX11Parent(GLFWwindow *window)
{
    const Window parentId = configuredX11Parent();
    if (parentId == 0)
    {
        return;
    }
    Display     *display = glfwGetX11Display();
    const Window child   = glfwGetX11Window(window);
    if (!display || child == 0)
    {
        orc::log("ERROR", "map_renderer.view", "window.native_unavailable",
                 "GLFW X11 native window unavailable");
        return;
    }
    XWindowAttributes a{};
    if (!XGetWindowAttributes(display, static_cast<Window>(parentId), &a))
    {
        orc::log("ERROR", "map_renderer.view", "window.parent_unavailable",
                 "X11 parent window unavailable");
        return;
    }
    XReparentWindow(display, child, parentId, 0, 0);
    XMapWindow(display, child);
    XFlush(display);
    fitToX11Parent(window, {}, {}, true);
    {
        std::ostringstream details;
        details << "[map_renderer] embedded in X11 parent " << parentId << " size=" << a.width
                << 'x' << a.height;
        orc::log("INFO", "map_renderer.view", "window.embedded", details.str());
    }
}
#endif
} // namespace
MapView::MapView(const mbgl::ResourceOptions &, const mbgl::ClientOptions &)
{
    glfwSetErrorCallback(glfwError);

#if defined(__linux__) && defined(GLFW_PLATFORM_X11)
    const char *parent = std::getenv("OPENROADCODE_MAP_PARENT_WINDOW");
    const char *prefix = std::getenv("PREFIX");
    if ((parent && *parent) ||
        (prefix && std::string(prefix).starts_with("/data/data/com.termux/files/usr")))
    {
        glfwInitHint(GLFW_PLATFORM, GLFW_PLATFORM_X11);
    }
#endif

    if (!glfwInit())
    {
        mbgl::Log::Error(mbgl::Event::OpenGL, "Failed to initialize GLFW");
        std::exit(1);
    }

    if (mbgl::gfx::Backend::GetType() == mbgl::gfx::Backend::Type::OpenGL)
    {
#if MBGL_WITH_EGL
        glfwWindowHint(GLFW_CONTEXT_CREATION_API, GLFW_EGL_CONTEXT_API);
#endif
        glfwWindowHint(GLFW_CLIENT_API, GLFW_OPENGL_ES_API);
        glfwWindowHint(GLFW_CONTEXT_VERSION_MAJOR, 3);
        glfwWindowHint(GLFW_CONTEXT_VERSION_MINOR, 0);
        glfwWindowHint(GLFW_RED_BITS, 8);
        glfwWindowHint(GLFW_GREEN_BITS, 8);
        glfwWindowHint(GLFW_BLUE_BITS, 8);
        glfwWindowHint(GLFW_ALPHA_BITS, 8);
        glfwWindowHint(GLFW_STENCIL_BITS, 8);
        glfwWindowHint(GLFW_DEPTH_BITS, 16);
    }
    else
    {
        glfwWindowHint(GLFW_CLIENT_API, GLFW_NO_API);
    }
    window = glfwCreateWindow(width, height, "OpenRoadCode Map Renderer", nullptr, nullptr);
#if MBGL_WITH_EGL && defined(__linux__)
    if (!window && mbgl::gfx::Backend::GetType() == mbgl::gfx::Backend::Type::OpenGL &&
        glfwGetX11Display())
    {
        // Termux Mesa can expose a working GLX display while EGL display
        // initialization fails. Keep the ES 3.0 and framebuffer requirements;
        // only switch the context creation API for this second attempt.
        std::cerr << "[map_renderer] EGL context unavailable; retrying X11 native (GLX) context\n";
        glfwWindowHint(GLFW_CONTEXT_CREATION_API, GLFW_NATIVE_CONTEXT_API);
        window = glfwCreateWindow(width, height, "OpenRoadCode Map Renderer", nullptr, nullptr);
        if (window)
        {
            std::cout << "[map_renderer] graphics context: X11 native (GLX), OpenGL ES 3.0\n";
        }
    }
#endif
    if (!window)
    {
        std::cerr << "[map_renderer] no graphics context could be created; check DISPLAY and Mesa "
                     "drivers\n";
        glfwTerminate();
        std::exit(1);
    }
#if defined(__linux__)
    embedInX11Parent(window);
#endif
    glfwSetWindowUserPointer(window, this);
    glfwSetWindowSizeCallback(window, onWindowResize);
    glfwSetFramebufferSizeCallback(window, onFramebufferResize);
    glfwSetCursorPosCallback(window, onMouseMove);
    glfwSetCursorEnterCallback(window, onCursorEnter);
    glfwSetMouseButtonCallback(window, onMouseClick);
    glfwSetScrollCallback(window, onScroll);
    glfwSetWindowFocusCallback(window, onWindowFocus);
    backend = GLFWBackend::Create(window, true);
    glfwGetWindowSize(window, &width, &height);
    pixelRatio = static_cast<float>(backend->getSize().width) / static_cast<float>(width);
    glfwMakeContextCurrent(nullptr);
}
MapView::~MapView()
{
    if (window)
    {
        glfwDestroyWindow(window);
        window = nullptr;
    }
    glfwTerminate();
}
float MapView::getPixelRatio() const
{
    return pixelRatio;
}
mbgl::Size MapView::getSize() const
{
    return {static_cast<uint32_t>(width), static_cast<uint32_t>(height)};
}
mbgl::gfx::RendererBackend &MapView::getRendererBackend()
{
    return backend->getRendererBackend();
}
void MapView::setMap(mbgl::Map *value)
{
    map = value;
}
void MapView::setRendererFrontend(MapRendererFrontend *value)
{
    rendererFrontend = value;
}
void MapView::showWindow()
{
}
void MapView::finishCameraGesture()
{
    // A release can be lost when the pointer/focus moves into the Tk controls.
    // Explicit camera commands take ownership from the gesture and any zoom
    // animation, rather than leaving the map in interactive camera mode.
    tracking               = false;
    manualGesturePublished = false;
    lastClick              = -1.0;
    if (map)
    {
        map->setGestureInProgress(false);
        map->cancelTransitions();
    }
}
void MapView::onWindowFocus(GLFWwindow *window, int focused)
{
    auto *v = static_cast<MapView *>(glfwGetWindowUserPointer(window));
    if (v && !focused)
    {
        v->finishCameraGesture();
    }
}
void MapView::setShouldClose()
{
    glfwSetWindowShouldClose(window, GLFW_TRUE);
    glfwPostEmptyEvent();
}
void MapView::onWindowResize(GLFWwindow *window, int w, int h)
{
    auto *v = static_cast<MapView *>(glfwGetWindowUserPointer(window));
    if (!v || w < 1 || h < 1)
    {
        return;
    }
    v->width  = w;
    v->height = h;
    if (v->map)
    {
        v->map->setSize({static_cast<uint32_t>(w), static_cast<uint32_t>(h)});
    }
}
void MapView::onFramebufferResize(GLFWwindow *window, int w, int h)
{
    auto *v = static_cast<MapView *>(glfwGetWindowUserPointer(window));
    if (!v || !v->backend || w < 1 || h < 1)
    {
        return;
    }
    v->backend->setSize({static_cast<uint32_t>(w), static_cast<uint32_t>(h)});
    v->invalidate();
}
void MapView::onScroll(GLFWwindow *window, double, double y)
{
    auto *v = static_cast<MapView *>(glfwGetWindowUserPointer(window));
    if (!v || !v->map)
    {
        return;
    }
    if (v->manualCameraCallback)
    {
        v->manualCameraCallback();
    }
    v->clearMapHover();
    const double delta = y * 40.0;
    double       scale = 2.0 / (1.0 + std::exp(-std::abs(delta) / 100.0));
    if (delta < 0)
    {
        scale = 1.0 / scale;
    }
    const mbgl::ScreenCoordinate anchor{static_cast<double>(v->width) / 2.0,
                                        static_cast<double>(v->height) / 2.0};
    v->map->scaleBy(scale, anchor);
}
std::vector<InteractivePoiMarker> MapView::interactivePoiMarkers() const
{
    std::vector<InteractivePoiMarker> markers;
    if (!map)
    {
        return markers;
    }
    markers.reserve(poiResults.size());
    constexpr double halfSize = 30.0;
    for (std::size_t index = 0; index < poiResults.size(); ++index)
    {
        const auto &result = poiResults[index];
        const auto  pixel  = map->pixelForLatLng({result.latitude, result.longitude});
        markers.push_back(InteractivePoiMarker{
            index,
            result.id,
            pixel.x - halfSize,
            pixel.y - halfSize,
            pixel.x + halfSize,
            pixel.y + halfSize,
        });
    }
    return markers;
}

// NOLINTNEXTLINE(bugprone-easily-swappable-parameters) -- GLFW callback signature.
void MapView::onMouseClick(GLFWwindow *window, int button, int action, int modifiers)
{
    auto *v = static_cast<MapView *>(glfwGetWindowUserPointer(window));
    if (!v || !v->map || button != GLFW_MOUSE_BUTTON_LEFT)
    {
        return;
    }
    double clickX = v->lastX, clickY = v->lastY;
#if defined(__linux__)
    Display     *display = glfwGetX11Display();
    const Window child   = glfwGetX11Window(window);
    if (display && child != 0)
    {
        Window            rootReturn = 0, childReturn = 0;
        int               rootX = 0, rootY = 0, winX = 0, winY = 0;
        unsigned int      mask = 0;
        XWindowAttributes childAttributes{};
        if (XQueryPointer(display, child, &rootReturn, &childReturn, &rootX, &rootY, &winX, &winY,
                          &mask))
        {
            double scaleX = 1.0, scaleY = 1.0;
            if (XGetWindowAttributes(display, child, &childAttributes) &&
                childAttributes.width > 0 && childAttributes.height > 0)
            {
                scaleX = static_cast<double>(v->width) / static_cast<double>(childAttributes.width);
                scaleY =
                    static_cast<double>(v->height) / static_cast<double>(childAttributes.height);
            }
            clickX = static_cast<double>(winX) * scaleX;
            clickY = static_cast<double>(winY) * scaleY;
            {
                std::ostringstream details;
                details << "[map_renderer] pointer raw=" << winX << "," << winY
                        << " child=" << childAttributes.width << "x" << childAttributes.height
                        << " map=" << v->width << "x" << v->height << " scale=" << scaleX << ","
                        << scaleY << " normalized=" << clickX << "," << clickY;
                orc::log("DEBUG", "map_renderer.view", "pointer.sample", details.str());
            }
        }
    }
#else
    glfwGetCursorPos(window, &clickX, &clickY);
#endif
    if (action == GLFW_PRESS)
    {
        v->pressX                 = clickX;
        v->pressY                 = clickY;
        v->manualGesturePublished = false;
    }
    v->tracking = action == GLFW_PRESS;
    v->map->setGestureInProgress(v->tracking);
    if (action == GLFW_RELEASE)
    {
        const double moved = std::hypot(clickX - v->pressX, clickY - v->pressY);
        const double now   = glfwGetTime();
        if (now - v->lastClick < 0.4)
        {
            if (v->manualCameraCallback)
            {
                v->manualCameraCallback();
            }
            const mbgl::ScreenCoordinate anchor{clickX, clickY};
            v->map->scaleBy(modifiers & GLFW_MOD_SHIFT ? 0.5 : 2.0, anchor,
                            mbgl::AnimationOptions{{mbgl::Milliseconds(500)}});
        }
        else if (moved < 8.0 && v->mapClickCallback)
        {
            const auto       click        = v->map->latLngForPixel({clickX, clickY});
            const auto       edge         = v->map->latLngForPixel({clickX + 48.0, clickY});
            constexpr double earthRadiusM = 6378137.0;
            const double     lat1         = click.latitude() * M_PI / 180.0;
            const double     lat2         = edge.latitude() * M_PI / 180.0;
            const double     dLat         = (edge.latitude() - click.latitude()) * M_PI / 180.0;
            const double     dLon         = (edge.longitude() - click.longitude()) * M_PI / 180.0;
            const double     h =
                std::sin(dLat / 2.0) * std::sin(dLat / 2.0) +
                std::cos(lat1) * std::cos(lat2) * std::sin(dLon / 2.0) * std::sin(dLon / 2.0);
            const double radius =
                std::max(10.0, 2.0 * earthRadiusM * std::asin(std::min(1.0, std::sqrt(h))));
            std::string markerId;
            std::size_t markerIndex = std::numeric_limits<std::size_t>::max();
            if (v->rendererFrontend && v->rendererFrontend->getRenderer())
            {
                const mbgl::ScreenCoordinate hitPoint{clickX, clickY};
                const auto                   renderedFeatures =
                    v->rendererFrontend->getRenderer()->queryRenderedFeatures(hitPoint, {});
                for (const auto &feature : renderedFeatures)
                {
                    const auto aircraft = feature.properties.find("icao");
                    if (aircraft != feature.properties.end() && aircraft->second.is<std::string>())
                    {
                        markerId = "aircraft:" + aircraft->second.get<std::string>();
                        break;
                    }
                }
                for (const auto &feature : renderedFeatures)
                {
                    if (!markerId.empty())
                    {
                        break;
                    }
                    const auto cityId = weatherCityHitId(feature.properties);
                    if (!cityId.empty())
                    {
                        markerId = cityId;
                        break;
                    }
                    const auto idIt = feature.properties.find("id");
                    if (idIt == feature.properties.end() || !idIt->second.is<std::string>())
                    {
                        continue;
                    }
                    const auto candidateId = idIt->second.get<std::string>();
                    for (std::size_t index = 0; index < v->poiResults.size(); ++index)
                    {
                        if (v->poiResults[index].id == candidateId)
                        {
                            markerId    = candidateId;
                            markerIndex = index;
                            break;
                        }
                    }
                    if (!markerId.empty())
                    {
                        break;
                    }
                }
                {
                    std::ostringstream details;
                    details << "[map_renderer] rendered hit features=" << renderedFeatures.size();
                    orc::log("DEBUG", "map_renderer.view", "features.queried", details.str());
                }
            }
            {
                std::ostringstream details;
                details << "[map_renderer] map click x=" << clickX << " y=" << clickY
                        << " lat=" << click.latitude() << " lon=" << click.longitude()
                        << " radius_m=" << radius
                        << " marker_id=" << (markerId.empty() ? "<none>" : markerId)
                        << " marker_index="
                        << (markerIndex == std::numeric_limits<std::size_t>::max()
                                ? -1
                                : static_cast<long long>(markerIndex));
                orc::log("DEBUG", "map_renderer.view", "map.clicked", details.str());
            }
            v->mapClickCallback(click.latitude(), click.longitude(), radius, markerId, markerIndex);
        }
        v->lastClick = now;
    }
}
void MapView::setPoiResultsJson(const std::string &geojson)
{
    poiHover.setData(geojson);
    publishPoiHover();
    poiResults.clear();

    rapidjson::Document document;
    document.Parse(geojson.c_str());
    if (document.HasParseError() || !document.IsObject() || !document.HasMember("features") ||
        !document["features"].IsArray())
    {
        return;
    }

    for (const auto &feature : document["features"].GetArray())
    {
        if (!feature.IsObject() || !feature.HasMember("geometry") ||
            !feature["geometry"].IsObject())
        {
            continue;
        }
        const auto &geometry = feature["geometry"];
        if (!geometry.HasMember("type") || !geometry["type"].IsString() ||
            std::string(geometry["type"].GetString()) != "Point")
        {
            continue;
        }
        if (!geometry.HasMember("coordinates") || !geometry["coordinates"].IsArray())
        {
            continue;
        }
        const auto &coordinates = geometry["coordinates"];
        if (coordinates.Size() < 2 || !coordinates[0].IsNumber() || !coordinates[1].IsNumber())
        {
            continue;
        }

        CachedPoiResult result;
        result.longitude = coordinates[0].GetDouble();
        result.latitude  = coordinates[1].GetDouble();

        if (feature.HasMember("properties") && feature["properties"].IsObject())
        {
            const auto &properties = feature["properties"];
            auto        readString = [&properties](const char *key) -> std::string
            {
                return properties.HasMember(key) && properties[key].IsString()
                           ? properties[key].GetString()
                           : "";
            };
            result.id             = readString("id");
            result.name           = readString("name");
            result.category       = readString("category");
            result.brand          = readString("brand");
            result.sourceClass    = readString("class");
            result.sourceSubclass = readString("subclass");
        }

        if (!result.name.empty())
        {
            poiResults.push_back(std::move(result));
        }
    }
}

PoiSearchResult MapView::searchVisiblePois(const std::string &category) const
{
    PoiSearchResult result;
    if (!map || !rendererFrontend || !rendererFrontend->getRenderer())
    {
        return result;
    }
    const auto topLeft = map->latLngForPixel({0.0, 0.0});
    const auto bottomRight =
        map->latLngForPixel({static_cast<double>(width), static_cast<double>(height)});
    const double viewportSouth = std::min(topLeft.latitude(), bottomRight.latitude());
    const double viewportNorth = std::max(topLeft.latitude(), bottomRight.latitude());
    const double viewportWest  = std::min(topLeft.longitude(), bottomRight.longitude());
    const double viewportEast  = std::max(topLeft.longitude(), bottomRight.longitude());

    // The search-result bounds are a viewport contract. The Python POI controller
    // uses them to query the offline SQLite index, so they must describe what the
    // driver can actually see rather than the extent of whatever vector-tile POIs
    // happened to match this category.
    result.south = viewportSouth;
    result.west  = viewportWest;
    result.north = viewportNorth;
    result.east  = viewportEast;

    const mbgl::SourceQueryOptions options{{{"poi"}}, {}};
    const auto features = rendererFrontend->getRenderer()->querySourceFeatures("openroad", options);
    std::size_t sampleCount = 0;
    for (const auto &feature : features)
    {
        const auto coordinate = pointCoordinate(feature);
        if (!coordinate)
        {
            continue;
        }
        const double lat = coordinate->latitude(), lon = coordinate->longitude();
        if (lat < viewportSouth || lat > viewportNorth || lon < viewportWest || lon > viewportEast)
        {
            continue;
        }
        if (sampleCount < kPoiSampleLimit)
        {
            ++sampleCount;
            logPoiSample(feature, sampleCount);
        }
        if (categoryMatches(feature, category))
        {
            ++result.count;
        }
    }
    {
        std::ostringstream details;
        details << "[map_renderer] POI viewport category=" << category
                << " source_features=" << features.size() << " visible_samples=" << sampleCount
                << " vector_matches=" << result.count << " bounds=" << result.west << ','
                << result.south << ',' << result.east << ',' << result.north;
        orc::log("DEBUG", "map_renderer.view", "poi.viewport", details.str());
    }
    return result;
}
// NOLINTNEXTLINE(bugprone-easily-swappable-parameters) -- GLFW callback signature.
void MapView::onMouseMove(GLFWwindow *window, double x, double y)
{
    auto *v = static_cast<MapView *>(glfwGetWindowUserPointer(window));
    if (!v || !v->map)
    {
        return;
    }
    v->pointerInside = true;
    if (v->tracking)
    {
        v->clearMapHover();
        const double dx = x - v->lastX, dy = y - v->lastY;
        if (dx != 0 || dy != 0)
        {
            if (!v->manualGesturePublished && v->manualCameraCallback)
            {
                v->manualCameraCallback();
                v->manualGesturePublished = true;
            }
            v->map->moveBy({dx, dy});
        }
    }
    v->lastX = x;
    v->lastY = y;
}
void MapView::render()
{
    if (!dirty || !rendererFrontend)
    {
        return;
    }
    dirty = false;
    mbgl::gfx::BackendScope scope{backend->getRendererBackend()};
    rendererFrontend->render();
}
void MapView::run()
{
    auto callback = [&]()
    {
        if (glfwWindowShouldClose(window))
        {
            runLoop.stop();
            return;
        }
        glfwPollEvents();
#if defined(__linux__)
        const auto framebuffer = backend->getSize();
        const auto resize      = fitToX11Parent(
            window, {width, height},
            {static_cast<int>(framebuffer.width), static_cast<int>(framebuffer.height)});
        if (resize && (resize->resizeWindow || resize->resizeMap || resize->resizeFramebuffer))
        {
            // Callback delivery is best-effort for a reparented GLFW window.
            // Reconcile both MapLibre sizes even if the native child already fits.
            onWindowResize(window, resize->target.width, resize->target.height);
            onFramebufferResize(window, resize->target.width, resize->target.height);
            invalidate();
            std::ostringstream details;
            details << "parent=" << resize->target.width << 'x' << resize->target.height
                    << " native_resize=" << resize->resizeWindow
                    << " map_resize=" << resize->resizeMap
                    << " framebuffer_resize=" << resize->resizeFramebuffer;
            orc::log("DEBUG", "map_renderer.view", "window.resize_synced", details.str());
        }
#endif
        if (updateCallback)
            updateCallback();
        render();
        updateMapHover();
#ifndef __APPLE__
        runLoop.updateTime();
#endif
    };
    frameTick.start(mbgl::Duration::zero(), mbgl::Milliseconds(1000 / 60), callback);
#if defined(__APPLE__)
    while (!glfwWindowShouldClose(window))
    {
        runLoop.run();
    }
#else
    runLoop.run();
#endif
}
void MapView::invalidate()
{
    dirty = true;
    glfwPostEmptyEvent();
}
void MapView::onWillStartRenderingFrame()
{
    invalidate();
}
void MapView::setUpdateCallback(std::function<void()> callback)
{
    updateCallback = std::move(callback);
}

void MapView::onDidFailLoadingMap(mbgl::MapLoadError, const std::string &message)
{
    std::cerr << "[map_renderer] MapLibre load error: " << message << '\n';
}

void MapView::onTileAction(mbgl::TileOperation operation, const mbgl::OverscaledTileID &tileId,
                           const std::string &sourceId)
{
    if (sourceId != "weather-radar" && sourceId != "weather-field")
    {
        return;
    }

    const char *action = nullptr;
    switch (operation)
    {
    case mbgl::TileOperation::RequestedFromCache:
        action = "cache-request";
        break;
    case mbgl::TileOperation::RequestedFromNetwork:
        action = "network-request";
        break;
    case mbgl::TileOperation::LoadFromNetwork:
        action = "network-loaded";
        break;
    case mbgl::TileOperation::LoadFromCache:
        action = "cache-loaded";
        break;
    case mbgl::TileOperation::Error:
        action = "error";
        break;
    case mbgl::TileOperation::Cancelled:
        action = "cancelled";
        break;
    default:
        return;
    }

    std::cout << "[map_renderer] " << (sourceId == "weather-field" ? "weather field" : "radar")
              << " tile " << action << " canonical=" << static_cast<int>(tileId.canonical.z) << '/'
              << tileId.canonical.x << '/' << tileId.canonical.y
              << " display_z=" << static_cast<int>(tileId.overscaledZ) << '\n';
}
void MapView::setPoiSelectedCallback(PoiSelectedCallback callback)
{
    poiSelectedCallback = std::move(callback);
}
void MapView::setManualCameraCallback(ManualCameraCallback callback)
{
    manualCameraCallback = std::move(callback);
}
void MapView::setMapClickCallback(MapClickCallback callback)
{
    mapClickCallback = std::move(callback);
}
