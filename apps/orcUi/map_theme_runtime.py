# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief MapLibre style generation owned by the ORC map runtime."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

from ui.theme import ThemeMode

_MAP_DARK = {
    "background": "#103f56",
    "wood": "#164a35",
    "grass": "#28523a",
    "scrub": "#314b3b",
    "farmland": "#2d3f35",
    "land_default": "#17262d",
    "reference_land": "#18372b",
    "residential": "#22343d",
    "commercial": "#493044",
    "industrial": "#33444a",
    "cemetery": "#24513b",
    "hospital": "#542f42",
    "school": "#24525a",
    "landuse_default": "#293940",
    "park": "#17613b",
    "water": "#103f56",
    "waterway": "#4c8297",
    "country_boundary": "#dce8ef",
    "disputed_boundary": "#d5a84f",
    "state_boundary": "#9cd6ac",
    "michigan_boundary": "#59d8ff",
    "rail": "#718087",
    "path": "#7b898f",
    "service_casing": "#39484f",
    "service": "#718087",
    "residential_casing": "#46565d",
    "residential_road": "#8d9ba1",
    "secondary_casing": "#275e78",
    "secondary_road": "#73b7d8",
    "primary_casing": "#075d8d",
    "primary_road": "#31ace9",
    "motorway_casing": "#034c79",
    "motorway": "#00a9ff",
    "aeroway": "#75848b",
    "building": "#596a72",
    "building_outline": "#596970",
    "route_casing": "#ffffff",
    "route": "#ff4935",
    "label": "#e1e9ec",
    "label_major": "#ffffff",
    "label_minor": "#c5d0d5",
    "label_halo": "#081116",
    "water_label": "#76ddff",
    "road_ref": "#b1e3f5",
    "poi": "#bfff55",
    "poi_food": "#ff7448",
    "house": "#a8b6bc",
    "building_tall": "#86969e",
}
_MAP_LIGHT = {
    "background": "#75bee3",
    "wood": "#a9d4b8",
    "grass": "#c8e3b2",
    "scrub": "#d1e1c3",
    "farmland": "#dce6b4",
    "land_default": "#e1e8e8",
    "reference_land": "#d7e4d5",
    "residential": "#e1e7eb",
    "commercial": "#eddbe7",
    "industrial": "#d9e2e5",
    "cemetery": "#c5dfcb",
    "hospital": "#efd7e2",
    "school": "#c9e4e2",
    "landuse_default": "#dee6e7",
    "park": "#a9dcb7",
    "water": "#75bee3",
    "waterway": "#2da6df",
    "country_boundary": "#536872",
    "disputed_boundary": "#a16d19",
    "state_boundary": "#346449",
    "michigan_boundary": "#087ba0",
    "rail": "#8b989e",
    "path": "#a1acae",
    "service_casing": "#b9c3c7",
    "service": "#f2f5f6",
    "residential_casing": "#b1bdc3",
    "residential_road": "#ffffff",
    "secondary_casing": "#70a5bc",
    "secondary_road": "#c1e2f1",
    "primary_casing": "#277fae",
    "primary_road": "#62b8e2",
    "motorway_casing": "#146e9f",
    "motorway": "#269bd4",
    "aeroway": "#a1adb2",
    "building": "#c6d1d6",
    "building_outline": "#9eacb3",
    "route_casing": "#ffffff",
    "route": "#e33b24",
    "label": "#2e3d45",
    "label_major": "#17252c",
    "label_minor": "#52636c",
    "label_halo": "#f5f8f9",
    "water_label": "#146f9f",
    "road_ref": "#205f80",
    "poi": "#477f12",
    "poi_food": "#c54226",
    "house": "#697980",
    "building_tall": "#9cabb7",
}


def install_map_style(mode: ThemeMode, data_root: str | Path | None = None) -> Path | None:
    """! @brief Install the generated MapLibre style for the requested presentation mode.
    @param mode Selected presentation or operating mode.
    @param data_root Directory containing renderer style assets.
    @return Destination of the installed map style, or None when no install was performed.
    """
    template = (
        Path(__file__).resolve().parents[2]
        / "tools"
        / "map_builder"
        / "templates"
        / "openroadcode-style.json"
    )
    root = Path(data_root) if data_root is not None else _default_data_root()
    destination = root / "maps" / "styles" / "openroadcode.json"
    if not template.is_file() or not destination.parent.is_dir():
        return None
    document = json.loads(template.read_text(encoding="utf-8"))
    if not (root / "maps" / "vector" / "us-freeways.mbtiles").is_file():
        _use_regional_freeway_fallback(document)
    _apply_map_palette(document, _MAP_DARK if mode is ThemeMode.DARK else _MAP_LIGHT)
    try:
        _install_reference_maps(root)
        destination.write_text(json.dumps(document, separators=(",", ":")), encoding="utf-8")
    except PermissionError:
        logging.getLogger(__name__).warning(
            "Cannot update map theme at %s; retaining the installed style. "
            "Run bash scripts/runtime/install_navigation_style.sh as the ORC runtime user.",
            destination,
        )
        return destination if destination.is_file() else None
    return destination


def _install_reference_maps(root: Path) -> None:
    """Deploy bundled global land and boundaries alongside the generated style.

    Older regional packs predate these assets. Updating only their style leaves
    file sources missing, so an upgrade must install the reference files too.
    """
    source = Path(__file__).resolve().parents[2] / "resources" / "maps"
    destination = root / "maps" / "boundaries"
    destination.mkdir(parents=True, exist_ok=True)
    for name in (
        "world_land.geojson",
        "world_lakes.geojson",
        "world_country_boundaries.geojson",
        "us_state_boundaries.geojson",
        "us_state_internal_boundaries.geojson",
        "ca_province_territory_boundaries.geojson",
        "us_ca_subdivision_labels.geojson",
    ):
        payload = (source / name).read_bytes()
        target = destination / name
        if not target.is_file() or target.read_bytes() != payload:
            target.write_bytes(payload)


def _default_data_root() -> Path:
    configured = os.environ.get("OPENROADCODE_DATA_ROOT")
    if configured:
        return Path(configured).expanduser()

    legacy_root = Path("/srv/openroadcode")
    if (legacy_root / "maps" / "styles").is_dir():
        return legacy_root

    return Path.home() / ".local" / "share" / "openroadcode"


def _apply_map_palette(document: dict[str, Any], colors: dict[str, str]) -> None:
    layers = {layer.get("id"): layer for layer in document.get("layers", [])}
    _paint(layers, "background", "background-color", colors["background"])
    _paint(layers, "reference-land", "fill-color", colors["reference_land"])
    _paint(layers, "reference-coastlines", "line-color", colors["country_boundary"])
    _paint(layers, "reference-lakes", "fill-color", colors["water"])
    _paint(
        layers,
        "landcover",
        "fill-color",
        [
            "match",
            ["get", "class"],
            "wood",
            colors["wood"],
            "grass",
            colors["grass"],
            "scrub",
            colors["scrub"],
            "farmland",
            colors["farmland"],
            colors["land_default"],
        ],
    )
    _paint(
        layers,
        "landuse",
        "fill-color",
        [
            "match",
            ["get", "class"],
            "residential",
            colors["residential"],
            "commercial",
            colors["commercial"],
            "industrial",
            colors["industrial"],
            "cemetery",
            colors["cemetery"],
            "hospital",
            colors["hospital"],
            "school",
            colors["school"],
            colors["landuse_default"],
        ],
    )
    for layer_id, property_name, key in (
        ("parks", "fill-color", "park"),
        ("water", "fill-color", "water"),
        ("waterways", "line-color", "waterway"),
        ("country-boundaries", "line-color", "country_boundary"),
        ("disputed-boundaries", "line-color", "disputed_boundary"),
        ("state-boundaries", "line-color", "state_boundary"),
        ("canadian-boundaries", "line-color", "state_boundary"),
        ("michigan-boundary", "line-color", "michigan_boundary"),
        ("railways", "line-color", "rail"),
        ("paths", "line-color", "path"),
        ("service-roads-casing", "line-color", "service_casing"),
        ("service-roads", "line-color", "service"),
        ("residential-roads-casing", "line-color", "residential_casing"),
        ("residential-roads", "line-color", "residential_road"),
        ("secondary-roads-casing", "line-color", "secondary_casing"),
        ("secondary-roads", "line-color", "secondary_road"),
        ("primary-roads-casing", "line-color", "primary_casing"),
        ("primary-roads", "line-color", "primary_road"),
        ("national-motorways-casing", "line-color", "motorway_casing"),
        ("national-motorways", "line-color", "motorway"),
        ("motorways-casing", "line-color", "motorway_casing"),
        ("motorways", "line-color", "motorway"),
        ("aeroways", "line-color", "aeroway"),
        ("buildings", "fill-extrusion-color", "building"),
        ("route-line-casing", "line-color", "route_casing"),
        ("route-line", "line-color", "route"),
    ):
        _paint(layers, layer_id, property_name, colors[key])
    _paint(layers, "buildings-flat", "fill-color", colors["building"])
    _paint(layers, "buildings-flat", "fill-outline-color", colors["building_outline"])
    # Map-anchored light keeps building faces consistently shaded when rotating.
    document["light"] = {
        "anchor": "map",
        "position": [1.15, 210, 35],
        "intensity": 0.4,
        "color": "#dce8ff" if colors is _MAP_DARK else "#fff4e5",
    }
    _paint(
        layers,
        "buildings",
        "fill-extrusion-color",
        [
            "interpolate",
            ["linear"],
            ["coalesce", ["get", "render_height"], 3.66],
            0,
            colors["building"],
            80,
            colors["building_tall"],
        ],
    )
    _paint(layers, "primary-roads-casing", "line-width", 5.5)
    _paint(layers, "primary-roads", "line-width", 4.5)
    _paint(layers, "waterways", "line-width", 1.35)
    _paint(layers, "waterways", "line-opacity", 0.58)
    for layer_id, key in (
        ("water-labels", "water_label"),
        ("road-refs-national", "road_ref"),
        ("road-refs-major", "road_ref"),
        ("freeway-labels-national", "label"),
        ("freeway-labels-regional", "label"),
        ("road-labels", "label"),
        ("subdivision-labels", "state_boundary"),
        ("place-labels", "label_major"),
        ("aerodrome-labels", "label_minor"),
        ("mountain-peaks", "label_minor"),
        ("poi-labels-important", "poi"),
        ("poi-labels-food", "poi_food"),
        ("house-numbers", "house"),
    ):
        _paint_label(layers, layer_id, colors[key], colors["label_halo"])


def _use_regional_freeway_fallback(document: dict[str, Any]) -> None:
    """Keep an older regional dataset usable until national freeway tiles exist."""
    (document.get("sources") or {}).pop("national-freeways", None)
    layers = document.get("layers") or []
    document["layers"] = [layer for layer in layers if layer.get("source") != "national-freeways"]
    for layer in document["layers"]:
        if layer.get("id") == "road-refs-major":
            layer["filter"] = ["has", "ref"]
        elif layer.get("id") == "road-labels":
            layer.pop("filter", None)


def _paint_label(
    layers: dict[str, dict[str, Any]], layer_id: str, text_color: str, halo_color: str
) -> None:
    _paint(layers, layer_id, "text-color", text_color)
    _paint(layers, layer_id, "text-halo-color", halo_color)


def _paint(
    layers: dict[str, dict[str, Any]], layer_id: str, property_name: str, value: Any
) -> None:
    layer = layers.get(layer_id)
    if layer is not None:
        layer.setdefault("paint", {})[property_name] = value
