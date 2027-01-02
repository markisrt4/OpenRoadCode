// SPDX-FileCopyrightText: 2026 Mark G. Russell
// SPDX-License-Identifier: MIT

#include "map_event_publisher.hpp"

#include <rapidjson/document.h>
#include <rapidjson/stringbuffer.h>
#include <rapidjson/writer.h>
#include <utility>
#include <limits>

namespace {
constexpr const char* kPoiSelectedTopic = "map.poi.selected";
constexpr const char* kPoiSearchResultTopic = "map.poi.search_result";
constexpr const char* kManualCameraTopic = "map.camera.manual";
constexpr const char* kMapClickTopic = "map.click";

std::string jsonString(rapidjson::Document& document)
{
    rapidjson::StringBuffer buffer;
    rapidjson::Writer<rapidjson::StringBuffer> writer(buffer);
    document.Accept(writer);
    return buffer.GetString();
}
}

MapEventPublisher::MapEventPublisher(std::string endpoint)
{
    socket.set(zmq::sockopt::linger, 0);
    socket.connect(std::move(endpoint));
}

void MapEventPublisher::publishJson(const char* topic, const std::string& json)
{
    socket.send(zmq::buffer(topic, std::char_traits<char>::length(topic)), zmq::send_flags::sndmore);
    socket.send(zmq::buffer(json), zmq::send_flags::none);
}

void MapEventPublisher::publishPoiSelected(
    const std::string& name,
    const std::string& brand,
    const std::string& sourceClass,
    const std::string& sourceSubclass,
    double latitude,
    double longitude)
{
    rapidjson::Document document;
    document.SetObject();
    auto& allocator = document.GetAllocator();
    document.AddMember("name", rapidjson::Value(name.c_str(), allocator), allocator);
    document.AddMember("brand", rapidjson::Value(brand.c_str(), allocator), allocator);
    document.AddMember("class", rapidjson::Value(sourceClass.c_str(), allocator), allocator);
    document.AddMember("subclass", rapidjson::Value(sourceSubclass.c_str(), allocator), allocator);
    document.AddMember("latitude", latitude, allocator);
    document.AddMember("longitude", longitude, allocator);
    publishJson(kPoiSelectedTopic, jsonString(document));
}

void MapEventPublisher::publishManualCameraInteraction()
{
    rapidjson::Document document;
    document.SetObject();
    publishJson(kManualCameraTopic, jsonString(document));
}

void MapEventPublisher::publishMapClick(
    double latitude,
    double longitude,
    double selectionRadiusM,
    const std::string& markerId,
    std::size_t markerIndex)
{
    rapidjson::Document document;
    document.SetObject();
    auto& allocator = document.GetAllocator();
    document.AddMember("latitude", latitude, allocator);
    document.AddMember("longitude", longitude, allocator);
    if (markerId.rfind("aircraft:", 0) == 0) {
        const auto icao = markerId.substr(9);
        document.SetObject();
        document.AddMember("icao", rapidjson::Value(icao.c_str(), allocator), allocator);
        publishJson("map.aircraft.selected", jsonString(document));
        return;
    }
    document.AddMember("selection_radius_m", selectionRadiusM, allocator);
    document.AddMember("marker_id", rapidjson::Value(markerId.c_str(), allocator), allocator);
    if (markerIndex != std::numeric_limits<std::size_t>::max()) {
        document.AddMember("marker_index", static_cast<uint64_t>(markerIndex), allocator);
    }
    publishJson(kMapClickTopic, jsonString(document));
}

void MapEventPublisher::publishPoiSearchResult(
    const std::string& category,
    int count,
    double south,
    double west,
    double north,
    double east)
{
    rapidjson::Document document;
    document.SetObject();
    auto& allocator = document.GetAllocator();
    document.AddMember("category", rapidjson::Value(category.c_str(), allocator), allocator);
    document.AddMember("count", count, allocator);
    document.AddMember("south", south, allocator);
    document.AddMember("west", west, allocator);
    document.AddMember("north", north, allocator);
    document.AddMember("east", east, allocator);
    publishJson(kPoiSearchResultTopic, jsonString(document));
}

void MapEventPublisher::publishWeatherCities(long long requestId, const std::string& cities)
{
    rapidjson::Document parsed;
    parsed.Parse(cities.c_str());
    if (parsed.HasParseError() || !parsed.IsArray()) return;
    rapidjson::Document document;
    document.SetObject();
    auto& allocator = document.GetAllocator();
    rapidjson::Value values;
    values.CopyFrom(parsed, allocator);
    document.AddMember("request_id", static_cast<int64_t>(requestId), allocator);
    document.AddMember("cities", values, allocator);
    publishJson("map.weather.cities", jsonString(document));
}

void MapEventPublisher::publishCameraState(double latitude, double longitude, double zoom, double bearing, double pitch)
{
    rapidjson::Document document;
    document.SetObject();
    auto& allocator = document.GetAllocator();
    document.AddMember("latitude", latitude, allocator);
    document.AddMember("longitude", longitude, allocator);
    document.AddMember("zoom", zoom, allocator);
    document.AddMember("bearing", bearing, allocator);
    document.AddMember("pitch", pitch, allocator);
    publishJson("map.camera.changed", jsonString(document));
}

void MapEventPublisher::publishAircraftCameraReport(long long generation, long long applied)
{
    rapidjson::Document document;
    document.SetObject();
    auto& allocator = document.GetAllocator();
    document.AddMember("version", 1, allocator);
    document.AddMember("generation", static_cast<int64_t>(generation), allocator);
    document.AddMember("applied", static_cast<int64_t>(applied), allocator);
    publishJson("map.camera.aircraft", jsonString(document));
}
