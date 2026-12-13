# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Resolve ORC's local model path and preserve structured diagnostics."""

from pathlib import Path

from avforge_vision.model_readiness import YoloModel as YoloModel
from avforge_vision.model_readiness import YoloModelReadiness as ModelReadiness
from avforge_vision.model_readiness import load_yolo_model as load_yolo_model

from common.logging.diagnostics import ComponentLog
from common.xdg_paths import openroadcode_data_dir


def vision_model_path() -> Path:
    """Return the path shared by the installer and Vision."""
    return openroadcode_data_dir("vision", "models", "yolo11n.pt")


class YoloModelReadiness(ModelReadiness):
    """Load only local weights selected by ORC."""

    log_factory = ComponentLog

    def __init__(self, model_name: str | None = None) -> None:
        super().__init__(model_name if model_name is not None else str(vision_model_path()))
