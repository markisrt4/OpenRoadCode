# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Catalog of lighting commands available through LEDDMX."""

from collections import Counter

from protocols.leddmx.patterns import PATTERN_NAMES
from ui.lighting.lighting_values import CustomPatternMode, LightingCapabilities, LightingOption

# Preserve the semantic indices and labels of the existing lighting screen.
_FEATURED_PATTERNS = (
    ("Off", 0),
    ("Dreaming", 1),
    ("7 Color Flow", 3),
    ("Trail 7 Color", 23),
    ("Stream 7 Color", 39),
    ("Curtain 7 Color", 57),
    ("Hop 7 Color", 75),
    ("Strobe 7 Color", 78),
    ("Gradual 7 Color", 81),
)
_FEATURED_IDS = frozenset(index for _, index in _FEATURED_PATTERNS)
_PATTERN_OPTIONS = _FEATURED_PATTERNS + tuple(
    (label.strip(), index)
    for index, label in enumerate(PATTERN_NAMES[:211])
    if index not in _FEATURED_IDS
)
_LABEL_COUNTS = Counter(label for label, _ in _PATTERN_OPTIONS)

LEDDMX_CAPABILITIES = LightingCapabilities(
    power=True,
    rgb=True,
    brightness=True,
    color_temperature=True,
    patterns=tuple(
        LightingOption(index, label if _LABEL_COUNTS[label] == 1 else f"{label} ({index})")
        for label, index in _PATTERN_OPTIONS
    ),
    music_modes=(LightingOption(0, "Off"),)
    + tuple(LightingOption(index, f"Music EQ {index}") for index in range(1, 5)),
    custom_pattern_modes=tuple(CustomPatternMode),
    pattern_direction=True,
    reconnect=True,
)
