# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Regression coverage for in-process native command ingress."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest

from apps.orcUi.earthforge_command_publisher import EarthForgeCommandPublisher
from protocols.map_renderer.map_renderer_client import MapRendererClient


def test_camera_translation_and_worker_submission():
    """! @brief Verify worker ingress and owner-only camera command translation."""
    publisher = EarthForgeCommandPublisher()
    surface = Mock()
    surface.view.return_value = (-83.0, 42.0, 12.0, 30.0, 20.0)
    publisher.attach(surface)
    client = MapRendererClient(publisher)
    with ThreadPoolExecutor(max_workers=1) as worker:
        worker.submit(
            client.set_camera, 42.0, -83.0, 12.0, 30.0, 20.0, follow_position=True
        ).result()
        with pytest.raises(RuntimeError, match="owner thread"):
            worker.submit(publisher.drain).result()
    surface.set_camera.assert_not_called()
    client.set_zoom(14.0)
    client.set_bearing(45.0)
    assert publisher.drain(1) == 1
    surface.set_camera.assert_called_once_with(-83.0, 42.0, 12.0, 30.0, 20.0, True)
    assert publisher.drain() == 2
    surface.zoom.assert_called_once_with(2.0)
    surface.set_camera.assert_called_with(-83.0, 42.0, 12.0, 45.0, 20.0, False)


def test_position_coalescing_preserves_command_barriers():
    """! @brief Verify adjacent positions coalesce without crossing camera commands."""
    publisher = EarthForgeCommandPublisher()
    surface = Mock()
    publisher.attach(surface)
    client = MapRendererClient(publisher)
    client.set_position(42.0, -83.0)
    client.set_position(43.0, -84.0)
    client.set_follow(False)
    client.pan_screen(10.0, 20.0)
    client.set_position(44.0, -85.0, heading_deg=90.0, smooth=True)
    assert publisher.drain() == 4
    assert [call[0] for call in surface.method_calls] == [
        "set_position",
        "set_follow",
        "pan",
        "set_position",
    ]
    first, last = surface.set_position.call_args_list
    assert first.args[:6] == (-84.0, 43.0, None, None, None, False)
    assert last.args[:6] == (-85.0, 44.0, 90.0, None, None, True)


def test_capacity_and_detach_discard():
    """! @brief Verify queue bounds, generation isolation and permanent closure."""
    publisher = EarthForgeCommandPublisher(capacity=1)
    surface = Mock()
    client = MapRendererClient(publisher)
    client.set_zoom(10.0)
    publisher.attach(surface)
    assert publisher.drain() == 0
    client.set_zoom(12.0)
    with pytest.raises(ValueError, match="queue is full"):
        client.set_zoom(13.0)
    publisher.detach()
    replacement = Mock()
    publisher.attach(replacement)
    assert publisher.drain() == 0
    client.set_follow(True)
    assert publisher.drain() == 1
    replacement.set_follow.assert_called_once_with(True)
    surface.assert_not_called()
    publisher.close()
    assert publisher.drain() == 0
    with pytest.raises(RuntimeError, match="cannot attach"):
        publisher.attach(surface)


def test_unsupported_commands_are_reported_once(caplog):
    """! @brief Verify repeated unsupported commands produce one debug record.
    @param caplog Pytest log capture fixture.
    """
    caplog.set_level("DEBUG")
    publisher = EarthForgeCommandPublisher()
    publisher.attach(Mock())
    client = MapRendererClient(publisher)
    client.fit_dataset()
    client.fit_dataset()
    assert publisher.drain() == 0
    assert caplog.text.count("EarthForge command not supported:") == 1
