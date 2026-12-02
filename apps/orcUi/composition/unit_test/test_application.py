# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Tests for top-level ORC UI composition ownership."""

import unittest
from unittest.mock import ANY, Mock, call, patch

from apps.orcUi.composition.application import OrcUiComposition, create_orc_ui_composition
from apps.orcUi.composition.application_resources import register_navigation_destinations


class OrcUiCompositionTest(unittest.TestCase):
    def test_shutdown_combines_updater_audio_and_android_resources_once(self) -> None:
        resources = {
            name: Mock()
            for name in (
                "core",
                "runtime",
                "radio",
                "media",
                "games",
                "weather",
                "software_update",
                "audio_settings",
                "waze",
                "android_app_view",
                "waze_app_view",
                "waze_gestures",
                "location_sharing",
            )
        }
        events = Mock()
        events.attach_mock(resources["software_update"].close, "stop_updates")
        events.attach_mock(resources["core"].app.shutdown, "shutdown_ui")
        composition = OrcUiComposition(**resources)

        composition.close()
        composition.close()

        self.assertEqual(events.mock_calls, [call.stop_updates(), call.shutdown_ui()])
        for name, resource in resources.items():
            if name == "games":
                resource.shutdown.assert_called_once_with()
            else:
                resource.close.assert_called_once_with()

    def test_diagnostics_resources_follow_current_composition_cleanup(self) -> None:
        resources = {name: Mock() for name in ("core", "runtime", "radio", "media", "games", "weather")}
        diagnostics, vehicle = Mock(), Mock()
        composition = OrcUiComposition(**resources, diagnostics_scan=diagnostics, vehicle=vehicle)
        composition.close()
        composition.close()
        diagnostics.close.assert_called_once_with()
        vehicle.close.assert_called_once_with()

    def test_shutdown_preserves_weather_and_performance_cleanup_after_failure(self) -> None:
        for failed in ("performance_status", "radar_replay"):
            with self.subTest(failed=failed):
                resources = {
                    name: Mock()
                    for name in (
                        "core",
                        "runtime",
                        "radio",
                        "media",
                        "games",
                        "weather",
                        "vision",
                        "navigation",
                        "navigation_places",
                        "weather_overlays",
                        "radar_replay",
                        "performance",
                        "performance_status",
                    )
                }
                resources[failed].close.side_effect = RuntimeError("cleanup failed")
                composition = OrcUiComposition(**resources)
                with self.assertRaisesRegex(RuntimeError, "cleanup failed"):
                    composition.run()
                for name, resource in resources.items():
                    if name == "radio":
                        continue
                    if name == "games":
                        resource.shutdown.assert_called_once()
                    else:
                        resource.close.assert_called_once()
                resources["core"].lifecycle.execute_requested_action.assert_not_called()

    def test_run_starts_ingress_and_deferred_runtime_then_closes_in_reverse(self) -> None:
        app = Mock()
        core = Mock()
        core.app = app
        runtime = Mock()
        radio = Mock()
        media = Mock()
        games = Mock()
        weather = Mock()
        vision = Mock()
        progress = Mock()
        composition = OrcUiComposition(
            core=core,
            runtime=runtime,
            radio=radio,
            media=media,
            games=games,
            weather=weather,
            vision=vision,
            startup_progress=progress,
        )

        on_ui_ready = Mock()
        composition.run(on_ui_ready=on_ui_ready)

        app.schedule_ui_callback.assert_any_call(1500, runtime.start_background_apps)
        app.schedule_ui_callback.assert_any_call(100, composition._poll_route_start)
        self.assertEqual(app.schedule_ui_callback.call_count, 2)
        core.start.assert_called_once_with()
        vision.start.assert_called_once_with()
        app.run.assert_called_once_with(on_ui_ready=on_ui_ready)
        self.assertEqual(
            progress.call_args_list,
            [
                call("runtime_start", "Starting background runtimes…"),
                call("ready", "OpenRoadCode UI ready"),
            ],
        )
        games.shutdown.assert_called_once_with()
        media.close.assert_called_once_with()
        weather.close.assert_called_once_with()
        vision.close.assert_called_once_with()
        core.close.assert_called_once_with()
        runtime.close.assert_called_once_with()
        core.lifecycle.execute_requested_action.assert_called_once_with()

    def test_run_executes_lifecycle_action_after_other_resources_close(self) -> None:
        events = Mock()
        app = Mock()
        core = Mock()
        core.app = app
        runtime = Mock()
        radio = Mock()
        media = Mock()
        games = Mock()
        weather = Mock()
        vision = Mock()
        games.shutdown.side_effect = lambda: events("games")
        media.close.side_effect = lambda: events("media")
        weather.close.side_effect = lambda: events("weather")
        vision.close.side_effect = lambda: events("vision")
        core.close.side_effect = lambda: events("core")
        runtime.close.side_effect = lambda: events("runtime")
        core.lifecycle.execute_requested_action.side_effect = lambda: events("lifecycle")
        composition = OrcUiComposition(
            core=core,
            runtime=runtime,
            radio=radio,
            media=media,
            games=games,
            weather=weather,
            vision=vision,
        )

        composition.run()

        self.assertEqual(
            [
                call("vision"),
                call("games"),
                call("media"),
                call("weather"),
                call("core"),
                call("runtime"),
                call("lifecycle"),
            ],
            events.call_args_list,
        )

    def test_run_closes_resources_when_app_raises_without_host_action(self) -> None:
        app = Mock()
        app.run.side_effect = RuntimeError("boom")
        core = Mock()
        core.app = app
        runtime = Mock()
        radio = Mock()
        media = Mock()
        games = Mock()
        weather = Mock()
        composition = OrcUiComposition(
            core=core,
            runtime=runtime,
            radio=radio,
            media=media,
            games=games,
            weather=weather,
        )

        with self.assertRaisesRegex(RuntimeError, "boom"):
            composition.run()

        games.shutdown.assert_called_once_with()
        media.close.assert_called_once_with()
        core.close.assert_called_once_with()
        runtime.close.assert_called_once_with()
        core.lifecycle.execute_requested_action.assert_not_called()

    def test_run_closes_resources_when_core_start_fails(self) -> None:
        app = Mock()
        core = Mock()
        core.app = app
        core.start.side_effect = RuntimeError("ingress failed")
        runtime = Mock()
        radio = Mock()
        media = Mock()
        games = Mock()
        weather = Mock()
        composition = OrcUiComposition(
            core=core,
            runtime=runtime,
            radio=radio,
            media=media,
            games=games,
            weather=weather,
        )

        with self.assertRaisesRegex(RuntimeError, "ingress failed"):
            composition.run()

        app.run.assert_not_called()
        games.shutdown.assert_called_once_with()
        media.close.assert_called_once_with()
        core.close.assert_called_once_with()
        runtime.close.assert_called_once_with()
        core.lifecycle.execute_requested_action.assert_not_called()

    def test_diagnostics_cleanup_failure_still_closes_every_owned_resource(self) -> None:
        for failing_resource in ("performance_status", "performance"):
            with self.subTest(resource=failing_resource):
                core = Mock()
                runtime, games, media = Mock(), Mock(), Mock()
                performance, status = Mock(), Mock()
                composition = OrcUiComposition(
                    core=core,
                    runtime=runtime,
                    radio=Mock(),
                    media=media,
                    games=games,
                    weather=Mock(),
                    performance=performance,
                    performance_status=status,
                )
                getattr(composition, failing_resource).close.side_effect = RuntimeError(
                    "cleanup failed"
                )
                with self.assertRaisesRegex(RuntimeError, "cleanup failed"):
                    composition.run()
                status.close.assert_called_once_with()
                performance.close.assert_called_once_with()
                games.shutdown.assert_called_once_with()
                media.close.assert_called_once_with()
                core.close.assert_called_once_with()
                runtime.close.assert_called_once_with()
                core.lifecycle.execute_requested_action.assert_not_called()

    @patch("apps.orcUi.composition.application.configure_weather")
    @patch("apps.orcUi.composition.application.configure_media")
    @patch("apps.orcUi.composition.vision.configure_vision")
    @patch("apps.orcUi.composition.application.configure_games")
    @patch("apps.orcUi.composition.application.configure_radio")
    @patch("apps.orcUi.composition.application.create_core_composition")
    @patch("apps.orcUi.composition.application.create_orc_ui_application_runtime")
    def test_factory_composes_every_top_level_feature(
        self,
        create_runtime: Mock,
        create_core: Mock,
        configure_radio: Mock,
        configure_games: Mock,
        configure_vision: Mock,
        configure_media: Mock,
        configure_weather: Mock,
    ) -> None:
        runtime = create_runtime.return_value
        core = create_core.return_value
        # Match the real startup state before the navigation service has a route.
        core.route_request_handler.active_route = None
        core.presentation.route_guidance = None
        app = core.app
        radio = configure_radio.return_value
        games = configure_games.return_value
        vision = configure_vision.return_value
        media = configure_media.return_value
        weather = configure_weather.return_value

        core.route_request_handler.active_route = None
        core.presentation.route_guidance = None
        progress = Mock()
        with patch("apps.orcUi.composition.application.configure_diagnostics") as diagnostics:
            composition = create_orc_ui_composition(progress=progress)
        self.assertIs(composition.diagnostics_scan, diagnostics.return_value)
        diagnostics.return_value.start.assert_called_once_with()

        self.assertIs(composition.runtime, runtime)
        self.assertIs(composition.core, core)
        self.assertIs(composition.app, app)
        self.assertIs(composition.radio, radio)
        self.assertIs(composition.games, games)
        self.assertIs(composition.vision, vision)
        self.assertIs(composition.media, media)
        self.assertIs(composition.weather, weather)
        app.set_theme_change_handler.assert_called_once_with(core.map_runtime.set_theme)
        core.map_runtime.set_theme.assert_called_once_with(app.theme_mode)
        core.presentation.observe_weather_alert.assert_called_once_with(app.present_weather_alert)
        configure_radio.assert_called_once_with(app, runtime, ANY)
        configure_games.assert_called_once_with(app)
        configure_vision.assert_called_once_with(app)
        configure_media.assert_called_once_with(app, runtime)
        configure_weather.assert_called_once()
        self.assertIs(configure_weather.call_args.args[0], app)
        self.assertEqual(
            app.register_navigation_destination.call_args_list[:8],
            [
                call("HOME"),
                call("NAVIGATION"),
                call("RADIO"),
                call("VEHICLE"),
                call("VISION"),
                call("MEDIA"),
                call("GAMES"),
                call("LIGHTING"),
            ],
        )
        with patch.object(composition.navigation, "set_radar_enabled") as enable:
            configure_weather.call_args.kwargs["on_radar_map"]()
            app.navigate_to.assert_called_with("NAVIGATION")
            enable.assert_called_once_with(True)
            composition.home._on_radar_toggle(False)
            enable.assert_called_with(False)
        self.assertEqual(composition.home._radar_enabled(), composition.navigation.radar_enabled)
        unit_system = configure_weather.call_args.kwargs["unit_system"]
        self.assertTrue(callable(unit_system))
        app.set_initial_destination.assert_called_once_with("HOME")
        app.set_settings_action.assert_called_once()
        self.assertEqual(
            [entry.args[0] for entry in progress.call_args_list],
            [
                "application_runtime",
                "core",
                "radio",
                "games",
                "vision",
                "media",
                "weather",
                "screens",
            ],
        )

    @patch("apps.orcUi.composition.application.configure_radio")
    @patch("apps.orcUi.composition.application.create_core_composition")
    @patch("apps.orcUi.composition.application.create_orc_ui_application_runtime")
    def test_factory_closes_core_and_runtime_when_feature_composition_fails(
        self,
        create_runtime: Mock,
        create_core: Mock,
        configure_radio: Mock,
    ) -> None:
        runtime = create_runtime.return_value
        core = create_core.return_value
        configure_radio.side_effect = RuntimeError("bad wiring")

        with self.assertRaisesRegex(RuntimeError, "bad wiring"):
            create_orc_ui_composition()

        core.close.assert_called_once_with()
        runtime.close.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()


def test_application_closes_places_factory_when_navigation_cleanup_fails():
    import pytest

    app, core, runtime, radio, media, games, weather = (Mock() for _ in range(7))
    core.app = app
    navigation, places = Mock(), Mock()
    navigation.close.side_effect = RuntimeError("navigation cleanup failed")
    composition = OrcUiComposition(
        core=core,
        runtime=runtime,
        radio=radio,
        media=media,
        games=games,
        weather=weather,
        navigation=navigation,
        navigation_places=places,
    )
    with pytest.raises(RuntimeError, match="navigation cleanup failed"):
        composition.run()
    places.close.assert_called_once_with()
    core.close.assert_called_once_with()
    runtime.close.assert_called_once_with()


class NavigationDestinationRegistrationTest(unittest.TestCase):
    def test_menu_keeps_its_order_with_optional_camera_destination(self):
        for disabled in ("0", "1"):
            with self.subTest(disabled=disabled), patch.dict("os.environ", ORC_NO_CAMERA=disabled):
                app = Mock()
                register_navigation_destinations(app)
                expected = ["HOME", "NAVIGATION", "RADIO", "VEHICLE"]
                if disabled != "1":
                    expected.append("VISION")
                expected.extend(["MEDIA", "GAMES", "LIGHTING"])
                self.assertEqual(
                    app.register_navigation_destination.call_args_list,
                    [call(destination) for destination in expected],
                )
