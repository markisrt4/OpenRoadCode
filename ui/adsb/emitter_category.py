# SPDX-License-Identifier: MIT
"""ADS-B emitter category labels for aircraft presentation."""


def emitter_label(type_code: int | None, category: int | None) -> str:
    """Return a broadcast category, not an inferred aircraft model."""
    categories = {
        4: (
            "Unknown",
            "Light aircraft",
            "Small aircraft",
            "Large aircraft",
            "High vortex aircraft",
            "Heavy aircraft",
            "High performance",
            "Rotorcraft",
        ),
        3: (
            "Unknown",
            "Glider",
            "Lighter than air",
            "Parachutist",
            "Ultralight",
            "Reserved",
            "Unmanned aircraft",
            "Space vehicle",
        ),
        2: (
            "Unknown",
            "Emergency surface vehicle",
            "Service surface vehicle",
            "Fixed obstruction",
            "Cluster obstruction",
            "Line obstruction",
            "Reserved",
            "Reserved",
        ),
    }
    labels = categories.get(type_code) if type_code is not None else None
    return (
        labels[category]
        if labels is not None and category is not None and 0 < category < len(labels)
        else "Unknown aircraft"
    )
