"""Validated browser rendering metrics, independent of the UI toolkit."""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class CesiumRenderDiagnostics:
    """A snapshot of rendered-frame cadence and resolution."""

    rendered_frames: int
    active_samples: int
    frame_interval_ms: float | None
    resolution_scale: float
    target_frame_rate: int

    @property
    def frames_per_second(self) -> float | None:
        """Return observed cadence, not GPU execution throughput."""
        return None if self.frame_interval_ms is None else 1000.0 / self.frame_interval_ms

    @classmethod
    def from_browser(cls, value: object) -> "CesiumRenderDiagnostics | None":
        """Reject missing or malformed browser measurements."""
        if not isinstance(value, dict):
            return None
        frames = value.get("rendered_frames")
        samples = value.get("active_samples")
        interval = value.get("frame_interval_ms")
        scale = value.get("resolution_scale")
        target = value.get("target_frame_rate")
        if type(frames) is not int or frames < 0:
            return None
        if type(samples) is not int or not 0 <= samples <= frames:
            return None
        if interval is not None and (
            type(interval) not in (int, float) or not math.isfinite(interval) or interval <= 0
        ):
            return None
        if type(scale) is not int and type(scale) is not float:
            return None
        if not math.isfinite(scale) or not 0 < scale <= 1:
            return None
        if type(target) is not int or target <= 0:
            return None
        return cls(frames, samples, interval, scale, target)
