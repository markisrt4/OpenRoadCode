# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

from unittest.mock import Mock

from controllers.weather import RadarFrame, RadarPalette, RadarProviderIf, WeatherRadarController


class _Provider(RadarProviderIf):
    @property
    def provider_id(self) -> str:
        return "test"

    def get_frames(self) -> tuple[RadarFrame, ...]:
        return (
            RadarFrame(timestamp=100, tile_url="https://example.test/100/{z}/{x}/{y}.png"),
            RadarFrame(
                timestamp=200, tile_url="https://example.test/200/{z}/{x}/{y}.png", max_zoom=7
            ),
        )


class _Renderer:
    def __init__(self) -> None:
        self.commands: list[tuple[str | None, bool, int | None, float, int]] = []

    def set_weather_radar(
        self,
        tile_url: str | None,
        *,
        enabled: bool = True,
        frame_time: int | None = None,
        opacity: float = 0.65,
        max_zoom: int = 22,
    ) -> None:
        self.commands.append((tile_url, enabled, frame_time, opacity, max_zoom))


def test_show_latest_publishes_newest_frame() -> None:
    renderer = _Renderer()
    controller = WeatherRadarController(_Provider(), renderer)

    frame = controller.show_latest()

    assert frame.timestamp == 200
    assert controller.enabled is True
    assert renderer.commands[-1] == (
        "https://example.test/200/{z}/{x}/{y}.png",
        True,
        200,
        0.65,
        7,
    )


def test_hide_preserves_frame_for_renderer_restart() -> None:
    renderer = _Renderer()
    controller = WeatherRadarController(_Provider(), renderer)
    controller.show_latest()

    controller.hide()
    controller.refresh_renderer_state()

    assert controller.enabled is False
    assert renderer.commands[-1] == (None, False, None, 0.65, 22)


def test_refresh_renderer_state_replays_visible_frame() -> None:
    renderer = _Renderer()
    controller = WeatherRadarController(_Provider(), renderer)
    controller.show_latest()
    renderer.commands.clear()

    controller.refresh_renderer_state()

    assert renderer.commands == [("https://example.test/200/{z}/{x}/{y}.png", True, 200, 0.65, 7)]


def test_opacity_update_does_not_refetch_frame() -> None:
    renderer = _Renderer()
    controller = WeatherRadarController(_Provider(), renderer)
    controller.show_latest()
    renderer.commands.clear()

    controller.set_opacity(0.4)

    assert renderer.commands == [(None, True, None, 0.4, 22)]


def _tile_url(frame: RadarFrame, palette: RadarPalette) -> str:
    return f"http://127.0.0.1/radar/{frame.timestamp}/{palette.value}/{{z}}/{{x}}/{{y}}.png"


def test_palette_change_republishes_same_frame_through_tile_service() -> None:
    renderer = _Renderer()
    tiles = Mock()
    tiles.tile_url.side_effect = _tile_url
    controller = WeatherRadarController(_Provider(), renderer, tile_service=tiles)
    controller.show_latest()
    renderer.commands.clear()

    controller.set_palette(RadarPalette.CLASSIC)

    assert controller.palette is RadarPalette.CLASSIC
    assert renderer.commands == [
        (
            "http://127.0.0.1/radar/200/classic/{z}/{x}/{y}.png",
            True,
            200,
            0.65,
            7,
        )
    ]


def test_loading_frames_does_not_publish_or_change_visibility() -> None:
    renderer = _Renderer()
    controller = WeatherRadarController(_Provider(), renderer)
    frames = controller.load_frames()
    assert len(frames) == 2
    assert controller.enabled is False
    assert renderer.commands == []
    controller.show_frames(frames)
    assert controller.enabled is True
    assert renderer.commands[-1][2] == 200
