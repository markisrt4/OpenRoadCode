# SPDX-License-Identifier: MIT

"""Static binding checks for structural UI protocols; never construct resources."""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from apps.orcUi.frontend.tk.context_rail import ContextRail
    from apps.orcUi.frontend.tk.home_screen import HomeScreen
    from controllers.navigation.road_speed_limit_provider_if import RoadLimitProvider
    from controllers.navigation.valhalla_speed_limit_provider import ValhallaSpeedLimitProvider
    from ui.navigation.road_speed_limit_ui_if import RoadSpeedLimitUiIf

    def road_limit_home(view: HomeScreen) -> RoadSpeedLimitUiIf:
        return view

    def road_limit_context(view: ContextRail) -> RoadSpeedLimitUiIf:
        return view

    def road_limit_provider(provider: ValhallaSpeedLimitProvider) -> RoadLimitProvider:
        return provider

    from frontends.tk.touch_button import TouchButton
    from ui.ui_widget import UiWidget

    def touch_button_widget(button: TouchButton) -> UiWidget:
        return button

    from adapters.radio.json_radio_visualization_settings import JsonRadioVisualizationSettings
    from adapters.radio.sdrforge_rf_hardware_config import SdrForgeRfHardwareConfig
    from ui.radio.radio_visualization_config import RadioVisualizationSettingsIf
    from ui.radio.rf_hardware_config_if import RfHardwareConfigIf

    def rf_visualization_settings(
        store: JsonRadioVisualizationSettings,
    ) -> RadioVisualizationSettingsIf:
        return store

    def rf_hardware_config(adapter: SdrForgeRfHardwareConfig) -> RfHardwareConfigIf:
        return adapter

    from controllers.audio.linux_audio_settings import LinuxAudioSettings
    from ui.system.audio_settings_if import AudioSettingsIf

    def audio_settings(controller: LinuxAudioSettings) -> AudioSettingsIf:
        return controller

    from apps.orcUi.frontend.tk.orc_ui_app import OrcUiApp
    from frontends.tk.tk_screen_host_if import TkScreenHostIf
    from ui.ui_dispatcher_if import UiDispatcherIf

    def shell_dispatcher(shell: OrcUiApp) -> UiDispatcherIf:
        return shell

    def shell_screen_host(shell: OrcUiApp) -> TkScreenHostIf:
        return shell

    from controllers.games.games_session import GamesSession
    from frontends.tk.games.games_screen import GamesScreen
    from frontends.x11.x11_window_embedder import X11WindowEmbedder
    from ui.games.game_window_embedder_if import GameWindowEmbedderIf
    from ui.games.games_session_if import GamesRuntimeUiIf, GamesSessionIf

    def games_session(session: GamesSession) -> GamesSessionIf:
        return session

    def games_surface(screen: GamesScreen) -> GamesRuntimeUiIf:
        return screen

    def games_embedder(adapter: X11WindowEmbedder) -> GameWindowEmbedderIf:
        return adapter

    from controllers.radio.streaming_radio_backend_if import (
        StreamingRadioBackendIf,
        StreamingRadioFavoritesIf,
    )
    from controllers.radio.streaming_radio_browser import StreamingRadioBrowser
    from controllers.radio.streaming_radio_controller import StreamingRadioController
    from controllers.radio.streaming_radio_favorites import StreamingRadioFavorites
    from frontends.tk.radio.streaming_radio_panel import StreamingRadioPanel
    from ui.radio.streaming_radio_session_if import StreamingRadioSessionIf, StreamingRadioUiIf
    from ui.radio.streaming_radio_state_source_if import StreamingRadioStateSourceIf

    def radio_session(session: StreamingRadioBrowser) -> StreamingRadioSessionIf:
        return session

    def radio_browser(view: StreamingRadioPanel) -> StreamingRadioUiIf:
        return view

    def radio_summary(source: StreamingRadioController) -> StreamingRadioStateSourceIf:
        return source

    def radio_backend(backend: StreamingRadioController) -> StreamingRadioBackendIf:
        return backend

    def radio_favorites(storage: StreamingRadioFavorites) -> StreamingRadioFavoritesIf:
        return storage

    from controllers.radio.receiver_settings_controller import ReceiverSettingsController
    from ui.radio.receiver_settings_if import ReceiverSettingsIf

    def receiver_settings(controller: ReceiverSettingsController) -> ReceiverSettingsIf:
        return controller

    from apps.orcUi.frontend.tk.radio_panel import RadioPanel
    from controllers.radio.rf_radio_session import ReceiverSession
    from ui.radio.rf_radio_if import RadioNativeSurface, RfRadioSession, RfRadioUi

    def rf_session(session: ReceiverSession) -> RfRadioSession:
        return session

    def rf_view(view: RadioPanel) -> RfRadioUi:
        return view

    def rf_surface(adapter: X11WindowEmbedder) -> RadioNativeSurface:
        return adapter

    from controllers.spotify.spotify_presentation import SpotifyPresentation
    from frontends.tk.media.spotify_now_playing import SpotifyNowPlaying
    from frontends.tk.media.spotify_playback_panel import SpotifyPlaybackPanel
    from ui.media import VolumeRequestHandlerIf
    from ui.media.spotify_presentation_if import SpotifyPresentationSession, SpotifyPresentationUi

    def spotify_session(session: SpotifyPresentation) -> SpotifyPresentationSession:
        return session

    def spotify_summary(view: SpotifyNowPlaying) -> SpotifyPresentationUi:
        return view

    def spotify_panel(view: SpotifyPlaybackPanel) -> SpotifyPresentationUi:
        return view

    def spotify_volume(session: SpotifyPresentation) -> VolumeRequestHandlerIf:
        return session

    from controllers.spotify.spotify_browser import SpotifyBrowser
    from frontends.tk.media.spotify_browse_panel import SpotifyBrowsePanel
    from frontends.tk.media.spotify_screen import SpotifyScreen
    from ui.media.spotify_browse_if import SpotifyBrowseSession, SpotifyBrowseUi
    from ui.media.spotify_presentation_if import SpotifyNativeSurface

    def spotify_browser_session(session: SpotifyBrowser) -> SpotifyBrowseSession:
        return session

    def spotify_browser_view(view: SpotifyBrowsePanel) -> SpotifyBrowseUi:
        return view

    def spotify_screen_view(view: SpotifyScreen) -> SpotifyPresentationUi:
        return view

    def spotify_native_surface(adapter: X11WindowEmbedder) -> SpotifyNativeSurface:
        return adapter


if TYPE_CHECKING:
    from controllers.spotify.spotify_account import SpotifyAccountBinding
    from frontends.tk.media.media_screen import MediaScreen
    from frontends.tk.media.spotify_account_dialog import SpotifyAccountDialog
    from ui.media.spotify_account_if import SpotifyAccountSession, SpotifyAccountUi

    def spotify_account_session(session: SpotifyAccountBinding) -> SpotifyAccountSession:
        return session

    def spotify_account_media(view: MediaScreen) -> SpotifyAccountUi:
        return view

    def spotify_account_screen(view: SpotifyScreen) -> SpotifyAccountUi:
        return view

    def spotify_account_dialog(view: SpotifyAccountDialog) -> SpotifyAccountUi:
        return view

    from apps.orcUi.frontend.tk.aircraft_details_rail import AircraftDetailsRail
    from apps.orcUi.tracked_camera_runtime import TrackedCameraRuntimeMixin
    from controllers.adsb.aircraft_overlay_controller import AircraftOverlayController
    from ui.adsb.aircraft_details_ui_if import AircraftDetailsRequestHandlerIf, AircraftDetailsUiIf
    from ui.navigation.aircraft_camera_if import AircraftCameraBackend

    def aircraft_details_view(rail: AircraftDetailsRail) -> AircraftDetailsUiIf:
        return rail

    def aircraft_details_requests(
        controller: AircraftOverlayController,
    ) -> AircraftDetailsRequestHandlerIf:
        return controller

    def tracked_camera_runtime(runtime: TrackedCameraRuntimeMixin) -> AircraftCameraBackend:
        return runtime

    from apps.webUi.music_reactive_lighting_session import WebMusicReactiveLightingSession
    from controllers.lighting.adapters.leddmx_bluetooth_controller import LedDmxBluetoothController
    from controllers.lighting.dummy_lighting_controller import DummyLightingController
    from controllers.lighting.host_music_lighting_if import HostMusicLightingIf
    from controllers.lighting.lighting_controller_if import LightingControllerIf
    from controllers.lighting.lighting_controller_stub import LightingControllerStub
    from controllers.lighting.lighting_presenter import LightingPresenter
    from frontends.tk.lighting.lighting_screen import LightingScreen
    from ui.lighting import LightingRequestHandlerIf, LightingRequestHandlerStub, LightingUiIf
    from ui.lighting.host_music_request_if import HostMusicRequestIf

    def lighting_backend(
        backend: LedDmxBluetoothController | DummyLightingController | LightingControllerStub,
    ) -> LightingControllerIf:
        return backend

    def lighting_screen(screen: LightingScreen) -> LightingUiIf:
        return screen

    def lighting_requests(
        handler: LightingPresenter | LightingRequestHandlerStub,
    ) -> LightingRequestHandlerIf:
        return handler

    def music_lighting_backend(backend: DummyLightingController) -> HostMusicLightingIf:
        return backend

    def web_music_lighting(session: WebMusicReactiveLightingSession) -> HostMusicRequestIf:
        return session
