// SPDX-FileCopyrightText: 2026 Mark G. Russell
// SPDX-License-Identifier: MIT

#include "map_command_server.hpp"
#include "orc_logging.hpp"

#include <rapidjson/document.h>
#include <rapidjson/stringbuffer.h>
#include <rapidjson/writer.h>

#include <cmath>
#include <iostream>
#include <utility>

namespace
{
constexpr const char *kMapCommandTopic = "map.command";
}

MapCommandServer::MapCommandServer(std::string endpoint_) : endpoint(std::move(endpoint_))
{
    socket.set(zmq::sockopt::linger, 0);
    socket.set(zmq::sockopt::subscribe, kMapCommandTopic);
    socket.connect(endpoint);
    orc::log("INFO", "map_renderer.commands", "broker.configured",
             "Map command subscriber configured", "", "", endpoint);
}

std::optional<MapCommand> MapCommandServer::poll()
{
    // Read one complete multipart message without waiting for a missing frame.
    // Concurrent/legacy publishers may send malformed framing; discard it so
    // the render loop and later toolbar commands remain responsive.
    zmq::message_t frame;
    if (!socket.recv(frame, zmq::recv_flags::dontwait))
    {
        return std::nullopt;
    }
    const std::string topic(static_cast<const char *>(frame.data()), frame.size());
    std::string       payload;
    std::size_t       frameCount = 1;
    while (socket.get(zmq::sockopt::rcvmore))
    {
        if (!socket.recv(frame, zmq::recv_flags::dontwait))
        {
            return std::nullopt;
        }
        ++frameCount;
        if (frameCount == 2)
        {
            payload.assign(static_cast<const char *>(frame.data()), frame.size());
        }
    }
    if (frameCount != 2)
    {
        orc::log("WARNING", "map_renderer.commands", "command.framing_rejected",
                 "Invalid map command framing");
        return std::nullopt;
    }
    if (topic != kMapCommandTopic)
    {
        return std::nullopt;
    }
    const auto command = parseCommand(payload);
    if (!command)
    {
        orc::log("WARNING", "map_renderer.commands", "command.rejected", "Invalid map command");
    }
    else
    {
        orc::log(command->command == "set_route" ? "INFO" : "DEBUG", "map_renderer.commands",
                 "command.received", "Map command received", command->operationId,
                 command->command);
    }
    return command;
}

std::optional<MapCommand> MapCommandServer::parseCommand(const std::string &payload) const
{
    rapidjson::Document document;
    document.Parse(payload.c_str());
    if (document.HasParseError() || !document.IsObject() || !document.HasMember("command") ||
        !document["command"].IsString())
    {
        return std::nullopt;
    }

    MapCommand command;
    command.command = document["command"].GetString();
    if (document.HasMember("operation_id") && document["operation_id"].IsString())
    {
        command.operationId = document["operation_id"].GetString();
    }

    if (command.command == "set_route" || command.command == "set_poi_results" ||
        command.command == "set_route_weather" || command.command == "set_city_weather" ||
        command.command == "set_aircraft")
    {
        if (!document.HasMember("geojson") || !document["geojson"].IsObject())
        {
            return std::nullopt;
        }
        rapidjson::StringBuffer                    buffer;
        rapidjson::Writer<rapidjson::StringBuffer> writer(buffer);
        document["geojson"].Accept(writer);
        command.geojson = buffer.GetString();
        return command;
    }
    if (command.command == "search_weather_cities")
    {
        if (!document.HasMember("request_id") || !document["request_id"].IsInt64() ||
            document["request_id"].GetInt64() < 0)
        {
            return std::nullopt;
        }
        command.requestId = document["request_id"].GetInt64();
        return command;
    }
    if (command.command == "set_poi_focus" || command.command == "search_pois")
    {
        if (!document.HasMember("category") || !document["category"].IsString())
        {
            return std::nullopt;
        }
        command.category = document["category"].GetString();
        command.enabled  = document.HasMember("enabled") && document["enabled"].IsBool()
                               ? document["enabled"].GetBool()
                               : !command.category.empty();
        return command;
    }
    if (command.command == "set_weather_radar" || command.command == "set_weather_field")
    {
        if (!document.HasMember("enabled") || !document["enabled"].IsBool())
        {
            return std::nullopt;
        }
        command.enabled = document["enabled"].GetBool();
        if (document.HasMember("opacity"))
        {
            if (!document["opacity"].IsNumber())
            {
                return std::nullopt;
            }
            command.opacity = document["opacity"].GetDouble();
            if (command.opacity < 0.0 || command.opacity > 1.0)
            {
                return std::nullopt;
            }
        }
        if (document.HasMember("tile_url"))
        {
            if (!document["tile_url"].IsString())
            {
                return std::nullopt;
            }
            command.tileUrl = document["tile_url"].GetString();
        }
        if (document.HasMember("frame_time") && !document["frame_time"].IsNull())
        {
            if (!document["frame_time"].IsInt64())
            {
                return std::nullopt;
            }
            command.frameTime = document["frame_time"].GetInt64();
        }
        if (document.HasMember("max_zoom"))
        {
            if (!document["max_zoom"].IsInt())
            {
                return std::nullopt;
            }
            command.maxZoom = document["max_zoom"].GetInt();
            if (command.maxZoom < 0 || command.maxZoom > 22)
            {
                return std::nullopt;
            }
        }
        return command;
    }
    if (command.command == "set_center" || command.command == "set_position")
    {
        if (!document.HasMember("latitude") || !document["latitude"].IsNumber() ||
            !document.HasMember("longitude") || !document["longitude"].IsNumber())
        {
            return std::nullopt;
        }
        command.latitude  = document["latitude"].GetDouble();
        command.longitude = document["longitude"].GetDouble();
        if (!std::isfinite(command.latitude) || !std::isfinite(command.longitude) ||
            command.latitude < -90 || command.latitude > 90 || command.longitude < -180 ||
            command.longitude > 180)
        {
            return std::nullopt;
        }
        if (command.command == "set_position")
        {
            for (const auto &entry :
                 {std::pair<const char *, std::optional<double> *>{"heading", &command.heading},
                  {"course", &command.course},
                  {"speed_m_s", &command.speedMps}})
            {
                if (!document.HasMember(entry.first) || document[entry.first].IsNull())
                {
                    continue;
                }
                if (!document[entry.first].IsNumber())
                {
                    return std::nullopt;
                }
                const double value = document[entry.first].GetDouble();
                if (!std::isfinite(value))
                {
                    return std::nullopt;
                }
                *entry.second = value;
            }
            if (command.speedMps && *command.speedMps < 0)
            {
                return std::nullopt;
            }
            if (document.HasMember("smooth"))
            {
                if (!document["smooth"].IsBool())
                {
                    return std::nullopt;
                }
                command.smoothPosition = document["smooth"].GetBool();
            }
        }
        return command;
    }
    if (command.command == "set_follow")
    {
        if (!document.HasMember("enabled") || !document["enabled"].IsBool())
        {
            return std::nullopt;
        }
        command.enabled = document["enabled"].GetBool();
        return command;
    }
    if (command.command == "set_camera")
    {
        if (!document.HasMember("latitude") || !document["latitude"].IsNumber() ||
            !document.HasMember("longitude") || !document["longitude"].IsNumber() ||
            !document.HasMember("zoom") || !document["zoom"].IsNumber() ||
            !document.HasMember("bearing") || !document["bearing"].IsNumber() ||
            !document.HasMember("pitch") || !document["pitch"].IsNumber())
        {
            return std::nullopt;
        }
        command.latitude  = document["latitude"].GetDouble();
        command.longitude = document["longitude"].GetDouble();
        command.zoom      = document["zoom"].GetDouble();
        command.bearing   = document["bearing"].GetDouble();
        command.pitch     = document["pitch"].GetDouble();
        if (document.HasMember("follow_position"))
        {
            if (!document["follow_position"].IsBool())
            {
                return std::nullopt;
            }
            command.followPosition = document["follow_position"].GetBool();
        }
        return command;
    }
    if (command.command == "set_zoom" || command.command == "set_bearing" ||
        command.command == "set_pitch")
    {
        const char *key = command.command == "set_zoom"      ? "zoom"
                          : command.command == "set_bearing" ? "bearing"
                                                             : "pitch";
        if (!document.HasMember(key) || !document[key].IsNumber())
        {
            return std::nullopt;
        }
        if (command.command == "set_zoom")
        {
            command.zoom = document[key].GetDouble();
        }
        else if (command.command == "set_bearing")
        {
            command.bearing = document[key].GetDouble();
        }
        else
        {
            command.pitch = document[key].GetDouble();
        }
        return command;
    }
    if (command.command == "pan_screen")
    {
        if (!document.HasMember("right_px") || !document["right_px"].IsNumber() ||
            !document.HasMember("up_px") || !document["up_px"].IsNumber())
        {
            return std::nullopt;
        }
        command.rightPx = document["right_px"].GetDouble();
        command.upPx    = document["up_px"].GetDouble();
        return command;
    }
    if (command.command == "fit_bounds")
    {
        if (!document.HasMember("south") || !document["south"].IsNumber() ||
            !document.HasMember("west") || !document["west"].IsNumber() ||
            !document.HasMember("north") || !document["north"].IsNumber() ||
            !document.HasMember("east") || !document["east"].IsNumber())
        {
            return std::nullopt;
        }
        command.south = document["south"].GetDouble();
        command.west  = document["west"].GetDouble();
        command.north = document["north"].GetDouble();
        command.east  = document["east"].GetDouble();
        if (document.HasMember("padding") && document["padding"].IsNumber())
        {
            command.padding = document["padding"].GetDouble();
        }
        return command;
    }
    if (command.command == "fit_dataset")
    {
        if (document.HasMember("padding") && document["padding"].IsNumber())
        {
            command.padding = document["padding"].GetDouble();
        }
        return command;
    }
    orc::log("WARNING", "map_renderer.commands", "command.unknown", "Unknown map command",
             command.operationId, command.command);
    return std::nullopt;
}
