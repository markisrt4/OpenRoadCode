// SPDX-License-Identifier: MIT
#pragma once

#include <rapidjson/document.h>
#include <rapidjson/stringbuffer.h>
#include <rapidjson/writer.h>
#include <stdexcept>
#include <string>

/** Add a dedicated aircraft layer without modifying existing map overlays. */
inline std::string withAircraftStyle(const std::string& style) {
    rapidjson::Document document;
    document.Parse(style.c_str());
    if (document.HasParseError() || !document.IsObject() ||
        !document.HasMember("sources") || !document["sources"].IsObject() ||
        !document.HasMember("layers") || !document["layers"].IsArray()) {
        throw std::runtime_error("map style has invalid sources or layers");
    }
    rapidjson::Document additions;
    additions.Parse(R"({
      "source":{"type":"geojson","data":{"type":"FeatureCollection","features":[]}},
      "layers":[
        {"id":"aircraft-trail","type":"line","source":"aircraft","filter":["==","$type","LineString"],"paint":{"line-color":"#ffca55","line-width":2,"line-opacity":0.75}},
        {"id":"aircraft-points","type":"circle","source":"aircraft","filter":["==","$type","Point"],
         "paint":{"circle-radius":["*",7,["interpolate",["linear"],["number",["get","altitude_ft"],15000],0,1.4,5000,1.25,10000,1.1,15000,1,20000,0.9,30000,0.75,40000,0.6]],"circle-color":["case",["==",["get","selected"],true],"#ffca55","#27d4ed"],
                  "circle-stroke-color":"#10202b","circle-stroke-width":["case",["==",["get","selected"],true],3,2]}},
        {"id":"aircraft-headings","type":"symbol","source":"aircraft","filter":["==","$type","Point"],
         "layout":{"text-field":"▲","text-size":["*",16,["interpolate",["linear"],["number",["get","altitude_ft"],15000],0,1.4,5000,1.25,10000,1.1,15000,1,20000,0.9,30000,0.75,40000,0.6]],
                   "text-font":["KlokanTech Noto Sans CJK Regular"],
                   "text-rotate":["coalesce",["get","heading_deg"],0],
                   "text-rotation-alignment":"map",
                   "text-allow-overlap":true},
         "paint":{"text-color":"#ffffff","text-halo-color":"#10202b","text-halo-width":1}},
        {"id":"aircraft-labels","type":"symbol","source":"aircraft","filter":["==","$type","Point"],
         "layout":{"text-field":["concat",["coalesce",["get","callsign"],["get","icao"]],["case",["has","altitude_ft"],["concat","\n",["to-string",["round",["number",["get","altitude_ft"],0]]]," ft"],""]],
                   "text-size":11,"text-font":["KlokanTech Noto Sans CJK Regular"],
                   "text-anchor":"top","text-offset":[0,1.8]},
         "paint":{"text-color":"#ffffff","text-halo-color":"#10202b","text-halo-width":2}}
      ]})");
    auto& allocator = document.GetAllocator();
    if (!document["sources"].HasMember("aircraft")) {
        rapidjson::Value source;
        source.CopyFrom(additions["source"], allocator);
        document["sources"].AddMember("aircraft", source, allocator);
        for (const auto& layer : additions["layers"].GetArray()) {
            rapidjson::Value copy;
            copy.CopyFrom(layer, allocator);
            document["layers"].PushBack(copy, allocator);
        }
    }
    rapidjson::StringBuffer buffer;
    rapidjson::Writer<rapidjson::StringBuffer> writer(buffer);
    document.Accept(writer);
    return buffer.GetString();
}
