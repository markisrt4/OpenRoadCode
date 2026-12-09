"""Regression coverage for the Cesium browser metrics boundary."""

import pytest

from ui.navigation.cesium_render_diagnostics import CesiumRenderDiagnostics


def _document() -> dict[str, object]:
    return {
        "rendered_frames": 100,
        "active_samples": 80,
        "frame_interval_ms": 25.0,
        "resolution_scale": 0.875,
        "target_frame_rate": 60,
    }


def test_valid_render_metrics() -> None:
    """Convert a valid snapshot into typed cadence measurements."""
    metrics = CesiumRenderDiagnostics.from_browser(_document())
    assert metrics is not None
    assert metrics.frames_per_second == 40.0
    assert metrics.resolution_scale == 0.875


def test_missing_interval() -> None:
    """An unavailable interval must not be represented as zero FPS."""
    document = _document()
    document["frame_interval_ms"] = None
    metrics = CesiumRenderDiagnostics.from_browser(document)
    assert metrics is not None
    assert metrics.frames_per_second is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("rendered_frames", True),
        ("rendered_frames", -1),
        ("active_samples", 101),
        ("frame_interval_ms", 0),
        ("frame_interval_ms", float("nan")),
        ("resolution_scale", float("inf")),
        ("resolution_scale", 1.5),
        ("target_frame_rate", 0),
    ],
)
def test_invalid_render_metrics(field: str, value: object) -> None:
    """Reject malformed measurements at the browser boundary."""
    document = _document()
    document[field] = value
    assert CesiumRenderDiagnostics.from_browser(document) is None


def test_unavailable_browser_metrics() -> None:
    """Missing browser diagnostics are unavailable."""
    assert CesiumRenderDiagnostics.from_browser(None) is None
    assert CesiumRenderDiagnostics.from_browser({}) is None
