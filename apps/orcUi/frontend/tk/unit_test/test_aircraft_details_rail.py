# SPDX-License-Identifier: MIT
"""Regression tests for Tk aircraft instruments and their lifecycle."""

import tkinter as tk
from dataclasses import replace
from math import radians
from pathlib import Path
from unittest.mock import Mock

import pytest

from apps.orcUi.frontend.tk.aircraft_details_rail import AircraftDetailsRail
from apps.orcUi.frontend.tk.aircraft_instruments import AltitudeHistory, instrument_values
from apps.orcUi.theme_runtime import theme_bundle
from ui.adsb.aircraft_details_ui_if import AircraftDetailsState
from ui.adsb.aircraft_overlay_state import AircraftPoint
from ui.navigation import GeoPoint
from ui.navigation.aircraft_camera_if import (
    AircraftCameraMode,
    AircraftCameraOption,
    AircraftCameraState,
)
from ui.theme import ThemeMode


def test_si_display_units_and_missing_telemetry() -> None:
    aircraft = AircraftPoint(
        "ABC123",
        speed_m_s=1852 / 36,
        position=GeoPoint(0, 0, 3048),
        heading_rad=radians(-30),
        vertical_speed_m_s=-2.54,
    )
    state = AircraftDetailsState(aircraft, distance_m=3704, bearing_rad=radians(359.9))
    assert instrument_values(state) == ("10,000", "100", "330", "-500", "2", "000")
    assert instrument_values(replace(state, stale=True)) == ("—",) * 6
    assert instrument_values(AircraftDetailsState(AircraftPoint("ABC456"))) == ("—",) * 6


def test_history_handles_irregular_missing_stale_and_out_of_order_samples() -> None:
    history = AltitudeHistory()
    first = AircraftPoint("ABC123", last_seen=1, altitude_m=1300)
    assert history.record(first, stale=False)
    assert not history.record(first, stale=False)
    assert history.record(replace(first, last_seen=4.4, altitude_m=None), stale=False)
    assert not history.record(replace(first, last_seen=3), stale=False)
    assert not history.record(replace(first, last_seen=5), stale=True)
    assert history.record(replace(first, last_seen=13.8), stale=False)
    assert list(history.samples) == [(1, 1300), (4.4, None), (13.8, 1300)]
    for stamp in range(20, 150):
        history.record(replace(first, last_seen=stamp), stale=False)
    assert len(history.samples) == 120
    history.record(replace(first, last_seen=500), stale=False)
    assert list(history.samples) == [(500, 1300)]


@pytest.mark.parametrize(
    ("geometry", "width", "mode"),
    [("1280x720", 320, ThemeMode.DARK), ("800x480", 250, ThemeMode.LIGHT)],
)
def test_responsive_rail_actions_and_cleanup(
    geometry: str,
    width: int,
    mode: ThemeMode,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk display unavailable")
    try:
        root.geometry(geometry)
        tk.Frame(root, height=45).pack(side=tk.TOP, fill=tk.X)
        tk.Frame(root, height=45).pack(side=tk.BOTTOM, fill=tk.X)
        content = tk.Frame(root)
        content.pack(expand=True, fill=tk.BOTH)
        panel = tk.Frame(content)
        panel.pack(side=tk.LEFT, expand=True, fill=tk.BOTH)
        handler = Mock()
        theme = theme_bundle(mode).ui
        rail = AircraftDetailsRail(content, panel, handler, theme=theme)
        first = AircraftPoint(
            "ABC123",
            position=GeoPoint(0, 0, 3048),
            callsign="SIM001",
            last_seen=1,
            simulated=True,
        )
        state = AircraftDetailsState(first, expanded=True)
        rail.set_aircraft_details_state(state)
        root.update()
        assert rail.winfo_width() == width
        assert rail._chart.winfo_height() >= 40
        assert rail._close.winfo_ismapped() and rail._close.winfo_width() == 44
        assert rail._follow.winfo_height() >= 44
        assert rail._follow.winfo_y() < rail.winfo_height()
        assert rail._header.find_withtag("artwork")
        assert any(rail._header.type(item) == "image" for item in rail._header.find_all())
        labels = [
            rail._header.itemcget(item, "text")
            for item in rail._header.find_all()
            if rail._header.type(item) == "text"
        ]
        assert "ICAO: ABC123" in labels
        assert {"TRACKING", "SIMULATED", "Illustration"} <= set(labels)
        assert rail._trail.active

        rail._follow.invoke()
        rail._trail.invoke()
        handler.request_selected_aircraft_follow.assert_called_once_with(True)
        handler.request_selected_aircraft_trail.assert_called_once_with(False)
        rail.set_aircraft_details_state(replace(state, following=True, trail_visible=False))
        assert rail._follow.active
        assert not rail._trail.active
        rail._more.invoke()
        root.update()
        assert rail._more_panel.winfo_ismapped()
        assert "SIM001" in rail._details.itemcget(rail._details_text, "text")

        cameras = AircraftCameraState(
            AircraftCameraMode.OVERHEAD,
            (
                AircraftCameraOption(AircraftCameraMode.OVERHEAD),
                AircraftCameraOption(AircraftCameraMode.CHASE),
                AircraftCameraOption(AircraftCameraMode.COCKPIT, "3D map unavailable"),
            ),
        )
        rail.set_aircraft_details_state(replace(state, camera=cameras))
        rail._show_more_page(True)
        root.update()
        controls = rail._camera_controls
        assert (
            controls._buttons[AircraftCameraMode.OVERHEAD].cget("bg") == rail._theme.control_active
        )
        assert controls._buttons[AircraftCameraMode.COCKPIT].cget("state") == tk.DISABLED
        assert controls._buttons[AircraftCameraMode.CHASE].winfo_ismapped()
        controls._buttons[AircraftCameraMode.CHASE].invoke()
        controls._buttons[None].invoke()
        assert [call.args for call in handler.request_aircraft_camera.call_args_list] == [
            (AircraftCameraMode.CHASE,),
            (None,),
        ]

        other = replace(first, icao="ABC456", callsign=None, last_seen=3)
        rail.set_aircraft_details_state(replace(state, aircraft=other, following=False))
        root.update()
        assert not rail._more_panel.winfo_ismapped()
        assert list(rail._history.samples) == [(3, 3048)]
        monkeypatch.setattr(
            "apps.orcUi.frontend.tk.aircraft_rail_style._ASSETS",
            tmp_path,
        )
        # Clear the cache to exercise the same path as an incomplete offline installation.
        rail._header._photos.clear()
        rail._draw_header()
        assert rail._header.find_withtag("artwork")
        assert not any(rail._header.type(item) == "image" for item in rail._header.find_all())
        rail._close.invoke()
        handler.request_aircraft_details_expanded.assert_called_once_with(False)
        rail.set_aircraft_details_state(AircraftDetailsState())
        assert not rail.winfo_manager()
        assert not rail._history.samples
        assert not root.tk.call("after", "info")
        rail.destroy()
        root.update()
    finally:
        root.destroy()
