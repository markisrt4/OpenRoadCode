# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Tests for camera VISION fallback presentation."""

from unittest.mock import Mock

from apps.orcUi.frontend.tk.camera_vision_screen import CameraVisionScreen
from ui.vision.navigation_overlay import NavigationOverlayState
from ui.vision.vision_ui_state import VisionLifecycle, VisionUiState


def test_camera_error_uses_plain_message_without_dependency_details() -> None:
    """! @brief Technical failure details belong in diagnostics, not the camera view."""
    state = VisionUiState(
        lifecycle=VisionLifecycle.ERROR,
        status_message="Camera unavailable: Unable to open /dev/video0",
    )

    assert CameraVisionScreen._empty_image_message(state) == "Camera unavailable"


def test_running_without_a_frame_reports_that_capture_is_pending() -> None:
    """! @brief Distinguish a pending first frame from an unavailable camera."""
    state = VisionUiState(lifecycle=VisionLifecycle.RUNNING)

    assert CameraVisionScreen._empty_image_message(state) == "Waiting for camera frames…"


def test_camera_updates_coalesce_and_hide_cancels_render() -> None:
    """! @brief Verify that camera updates coalesce and hide cancels render."""
    host = Mock()
    screen = CameraVisionScreen(host, theme_bundle=Mock())
    screen._panel = Mock()
    first = VisionUiState(status_message="First update")
    second = VisionUiState(status_message="Latest update")

    screen.set_vision_state(first)
    screen.set_vision_state(second)

    host.schedule_ui_callback.assert_called_once()
    assert screen._state is second
    screen.hide()
    host.cancel_ui_callback.assert_called_once_with(host.schedule_ui_callback.return_value)


def test_hiding_camera_stops_overlay_and_late_state_cannot_touch_canvas():
    """! @brief Verify that hiding camera stops overlay and late state cannot touch canvas."""
    screen = object.__new__(CameraVisionScreen)
    screen._render_callback = None
    screen._navigation_handler = Mock()
    screen._request_handler = Mock()
    canvas = Mock()
    screen._canvas = canvas
    screen.hide()
    screen._navigation_handler.request_deactivate.assert_called_once()
    screen._request_handler.request_deactivate.assert_called_once()
    screen.set_navigation_overlay(NavigationOverlayState())
    assert canvas.mock_calls == []


def test_overlay_button_emits_semantic_visibility_request():
    """! @brief Verify that overlay button emits semantic visibility request."""
    screen = object.__new__(CameraVisionScreen)
    screen._navigation = NavigationOverlayState(enabled=True)
    screen._navigation_handler = Mock()
    screen._request_navigation_change()
    screen._navigation_handler.request_enabled.assert_called_once_with(False)


def test_camera_only_state_disables_ai_but_still_renders_the_video():
    """! @brief Verify that camera only state disables ai but still renders the video."""
    screen = object.__new__(CameraVisionScreen)
    screen._state = VisionUiState(
        lifecycle=VisionLifecycle.RUNNING,
        ai_enabled=False,
        ai_available=False,
        ai_unavailable_reason="Tracking unavailable",
    )
    screen._mode_label = Mock()
    screen._ai_button = Mock()
    screen._status_label = Mock()
    screen._draw_image = Mock()
    screen._render_state()
    assert screen._ai_button.configure.call_args.kwargs["text"] == "AI unavailable"
    assert screen._ai_button.configure.call_args.kwargs["state"] == "disabled"
    screen._status_label.configure.assert_called_once_with(text="")
    screen._draw_image.assert_called_once()


def test_camera_failure_does_not_repeat_diagnostics_in_sidebar():
    """! @brief Verify that camera failure does not repeat diagnostics in sidebar."""
    screen = CameraVisionScreen(Mock(), theme_bundle=Mock())
    screen._state = VisionUiState(
        lifecycle=VisionLifecycle.ERROR,
        status_message="Camera unavailable: install python3-opencv",
        ai_available=False,
        ai_unavailable_reason="Install supervision for ByteTrack",
    )
    screen._status_label = Mock()
    screen._draw_image = Mock()
    screen._render_state()
    screen._status_label.configure.assert_called_once_with(text="")
    assert screen._empty_image_message(screen._state) == "Camera unavailable"


def test_live_camera_sidebar_shows_only_concise_live_summary():
    """! @brief Verify that live camera sidebar shows only concise live summary."""
    from ui.vision.vision_ui_state import VisionImage, VisionPixelFormat

    screen = CameraVisionScreen(Mock(), theme_bundle=Mock())
    screen._state = VisionUiState(
        lifecycle=VisionLifecycle.RUNNING,
        camera_rate_hz=12.5,
        ai_enabled=False,
        ai_available=False,
        ai_unavailable_reason="Install supervision for ByteTrack",
        image=VisionImage(1, 1, 3, VisionPixelFormat.RGB888, 1.0, 0, bytes(3)),
    )
    screen._status_label = Mock()
    screen._draw_image = Mock()
    screen._render_state()
    screen._status_label.configure.assert_called_once_with(text="Camera 12.5 FPS")
