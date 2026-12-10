# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Renderer-independent point-of-interest value objects."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto

from ui.navigation import GeoPoint


class PoiCategory(Enum):
    """Semantic POI categories understood by OpenRoadCode."""

    FOOD = auto()
    FUEL = auto()
    GROCERY = auto()
    TRANSIT = auto()
    OTHER = auto()


class TransitMode(Enum):
    """Optional public-transport filters within the TRANSIT category."""

    ALL = auto()
    BUS = auto()
    RAIL = auto()
    TRAM_SUBWAY = auto()


class PoiActionKind(Enum):
    """Semantic actions that can be offered for a POI."""

    ORDER = auto()
    OPEN_WEBSITE = auto()
    EXPLORE_3D = auto()
    OPEN_ANDROID_APP = auto()
    OPEN_PLAY_LISTING = auto()


class PoiAppAvailability(Enum):
    """Observed ordering-app availability; unknown never means not installed."""

    INSTALLED = auto()
    NOT_INSTALLED = auto()
    UNKNOWN = auto()
    WEB_ONLY = auto()


@dataclass(frozen=True, slots=True)
class PoiAppStatus:
    """Asynchronous app query result scoped to a particular card request."""

    request_id: int
    poi_id: str
    availability: PoiAppAvailability


@dataclass(frozen=True, slots=True)
class PoiTitleStyle:
    """Business title color and preferred locally available font families."""

    color: str
    font_families: tuple[str, ...] = ("Sans",)


@dataclass(frozen=True, slots=True)
class PoiAction:
    """Describe an action without prescribing how a platform executes it."""

    kind: PoiActionKind
    label: str
    provider_id: str | None = None
    uri: str | None = None


@dataclass(frozen=True, slots=True)
class PoiIcon:
    """Validated business image bytes supplied to presentation without file access."""

    data: bytes
    media_type: str = "image/png"


@dataclass(frozen=True, slots=True)
class PointOfInterest:
    """Describe a selected or discovered place independently of its renderer."""

    poi_id: str
    name: str
    category: PoiCategory
    position: GeoPoint
    brand: str | None = None
    source_class: str | None = None
    source_subclass: str | None = None
    actions: tuple[PoiAction, ...] = ()
    website: str | None = None
    address: str = ""
    brand_wikidata: str | None = None
    operator: str | None = None
    business_id: str | None = None
    icon_id: str | None = None
    icon: PoiIcon | None = None
    title_style: PoiTitleStyle | None = None
    distance_m: float | None = None


@dataclass(frozen=True, slots=True)
class PoiSearchResult:
    """Describe the geographic result of a semantic POI search."""

    category: PoiCategory
    count: int
    south: float
    west: float
    north: float
    east: float
    pois: tuple[PointOfInterest, ...] = ()
    error: str = ""
