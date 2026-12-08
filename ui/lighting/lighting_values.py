# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Toolkit-independent lighting values shared by the controller and UI."""

from dataclasses import dataclass
from enum import Enum


def validate_integer(name: str, value: int, maximum: int) -> None:
    """Validate an integer with an inclusive lower bound of zero."""
    if not isinstance(value, int) or isinstance(value, bool):
        raise TypeError(f"{name} must be an integer")
    if not 0 <= value <= maximum:
        raise ValueError(f"{name} must be in range 0..{maximum}")


@dataclass(frozen=True, slots=True)
class LightingColor:
    """Represent an RGB color with integer channels in the range 0..255.

    @param red Red channel.
    @param green Green channel.
    @param blue Blue channel.
    """

    red: int
    green: int
    blue: int

    def __post_init__(self) -> None:
        validate_integer("red", self.red, 255)
        validate_integer("green", self.green, 255)
        validate_integer("blue", self.blue, 255)


class LightingConnection(Enum):
    """Connection lifecycle reported by the configured controller."""

    UNAVAILABLE = "unavailable"
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    CONNECTED = "connected"
    RECONNECTING = "reconnecting"
    DISCONNECTING = "disconnecting"
    FAILED = "failed"


class LightingMode(Enum):
    """Output mode established by the last successful mode-setting command."""

    UNKNOWN = "unknown"
    STATIC_RGB = "static_rgb"
    COLOR_TEMPERATURE = "color_temperature"
    BUILTIN_PATTERN = "builtin_pattern"
    CUSTOM_PATTERN = "custom_pattern"
    DEVICE_MUSIC = "device_music"
    HOST_MUSIC = "host_music"
    EFFECT_OFF = "effect_off"


class LightingValidity(Enum):
    """Provenance of known output settings in a snapshot."""

    UNKNOWN = "unknown"
    UNAVAILABLE = "unavailable"
    LAST_KNOWN = "last_known"
    COMMANDED = "commanded"
    CONFIRMED = "confirmed"


class CustomPatternMode(Enum):
    """Animation modes supported by the custom-pattern controls."""

    GRADUAL = 0
    FADE = 1
    FORWARD = 2
    FLASH = 3
    OFF = 4
    PULSE = 5
    FLOW = 6
    HOP = 7


@dataclass(frozen=True, slots=True)
class LightingOption:
    """Describe one selectable lighting option with a stable identifier.

    @param identifier Semantic identifier in the request interface.
    @param label Display name.
    """

    identifier: int
    label: str

    def __post_init__(self) -> None:
        validate_integer("identifier", self.identifier, 255)
        if not isinstance(self.label, str) or not self.label.strip():
            raise ValueError("lighting option requires a label")


@dataclass(frozen=True, slots=True)
class LightingCapabilities:
    """Describe operations supported by the configured lighting backend."""

    power: bool = False
    rgb: bool = False
    brightness: bool = False
    color_temperature: bool = False
    patterns: tuple[LightingOption, ...] = ()
    music_modes: tuple[LightingOption, ...] = ()
    custom_pattern_modes: tuple[CustomPatternMode, ...] = ()
    pattern_direction: bool = False
    reconnect: bool = False
    host_music: bool = False
    device_reported_state: bool = False

    def __post_init__(self) -> None:
        for name in (
            "power",
            "rgb",
            "brightness",
            "color_temperature",
            "pattern_direction",
            "reconnect",
            "host_music",
            "device_reported_state",
        ):
            if not isinstance(getattr(self, name), bool):
                raise TypeError(f"{name} must be a boolean")
        for options in (self.patterns, self.music_modes):
            if not isinstance(options, tuple) or not all(
                isinstance(option, LightingOption) for option in options
            ):
                raise TypeError("lighting options must be a tuple of descriptors")
            if len({option.identifier for option in options}) != len(options):
                raise ValueError("lighting option identifiers must be unique")
        if any(option.identifier > 210 for option in self.patterns):
            raise ValueError("pattern identifier exceeds the supported range")
        if not isinstance(self.custom_pattern_modes, tuple) or not all(
            isinstance(mode, CustomPatternMode) for mode in self.custom_pattern_modes
        ):
            raise TypeError("custom pattern modes must be a tuple of modes")
        if self.pattern_direction and not self.custom_pattern_modes:
            raise ValueError("pattern direction requires custom patterns")


class LightingOperation(Enum):
    """Kinds of requests a presentation can track while pending."""

    CONNECT = "connect"
    DISCONNECT = "disconnect"
    RECONNECT = "reconnect"
    POWER = "power"
    COLOR = "color"
    BRIGHTNESS = "brightness"
    TEMPERATURE = "temperature"
    PATTERN = "pattern"
    MUSIC = "music"
    CUSTOM_PATTERN = "custom_pattern"
    DIRECTION = "direction"


def validate_settings(
    *,
    power_enabled: bool | None,
    color: LightingColor | None,
    brightness_percent: int | None,
    color_temperature_percent: int | None,
    pattern_index: int | None,
    music_mode: int | None,
    custom_pattern_mode: CustomPatternMode | None,
    custom_pattern_forward: bool | None,
    active_mode: LightingMode,
) -> None:
    """Validate optional settings and the selection required by an active mode."""
    for switch in (power_enabled, custom_pattern_forward):
        if switch is not None and not isinstance(switch, bool):
            raise TypeError("lighting switches must be booleans")
    if color is not None and not isinstance(color, LightingColor):
        raise TypeError("color must be a LightingColor")
    if custom_pattern_mode is not None and not isinstance(custom_pattern_mode, CustomPatternMode):
        raise TypeError("invalid custom pattern mode")
    if not isinstance(active_mode, LightingMode):
        raise TypeError("invalid lighting mode")
    for name, value, maximum in (
        ("brightness_percent", brightness_percent, 100),
        ("color_temperature_percent", color_temperature_percent, 100),
        ("pattern_index", pattern_index, 210),
        ("music_mode", music_mode, 255),
    ):
        if value is not None:
            validate_integer(name, value, maximum)
    required = {
        LightingMode.STATIC_RGB: color,
        LightingMode.HOST_MUSIC: color,
        LightingMode.COLOR_TEMPERATURE: color_temperature_percent,
        LightingMode.BUILTIN_PATTERN: pattern_index,
        LightingMode.DEVICE_MUSIC: music_mode,
        LightingMode.CUSTOM_PATTERN: custom_pattern_mode,
    }
    if (
        (active_mode is LightingMode.BUILTIN_PATTERN and pattern_index == 0)
        or (active_mode is LightingMode.DEVICE_MUSIC and music_mode == 0)
        or (
            active_mode is LightingMode.CUSTOM_PATTERN
            and custom_pattern_mode is CustomPatternMode.OFF
        )
    ):
        raise ValueError("off selections require the effect-off mode")
    if active_mode in required and required[active_mode] is None:
        raise ValueError("active mode requires its selected setting")
