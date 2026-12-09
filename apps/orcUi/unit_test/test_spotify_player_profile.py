"""! @brief Check the Spotify player's dedicated Chromium profile configuration."""

import json
import socket

from apps.orcUi.adapters import spotify_local_player_factory
from apps.orcUi.adapters.spotify_local_player_factory import _make_browser


def test_player_enables_protected_audio_in_its_dedicated_profile(monkeypatch, tmp_path):
    """! @brief Verify that player enables protected audio in its dedicated profile.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    @param tmp_path Isolated directory for temporary files created by the test.
    """
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    profile = tmp_path / "openroadcode" / "spotify-player-browser"
    preferences = profile / "Default" / "Preferences"
    preferences.parent.mkdir(parents=True)
    preferences.write_text(
        '{"webkit":{"webprefs":{"encrypted_media_enabled":false,"other":3}},"other":1}',
        encoding="utf-8",
    )

    browser = _make_browser("http://127.0.0.1:8771/")

    assert browser.profile_path == profile
    assert json.loads(preferences.read_text(encoding="utf-8")) == {
        "webkit": {"webprefs": {"encrypted_media_enabled": True, "other": 3}},
        "other": 1,
    }


def test_player_configures_a_new_profile(monkeypatch, tmp_path):
    """! @brief Verify that player configures a new profile.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    @param tmp_path Isolated directory for temporary files created by the test.
    """
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))

    browser = _make_browser("http://127.0.0.1:8771/")

    assert browser.profile_path is not None
    preferences = browser.profile_path / "Default" / "Preferences"
    assert json.loads(preferences.read_text(encoding="utf-8")) == {
        "webkit": {"webprefs": {"encrypted_media_enabled": True}}
    }


def test_abandoned_socket_does_not_block_profile_setup(monkeypatch, tmp_path):
    """! @brief Verify that abandoned socket does not block profile setup.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    @param tmp_path Isolated directory for temporary files created by the test.
    """
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    profile = tmp_path / "openroadcode" / "spotify-player-browser"
    profile.mkdir(parents=True)
    (profile / "SingletonSocket").touch()
    monkeypatch.setattr(socket.socket, "connect", _refuse_singleton_connection)
    assert not spotify_local_player_factory._profile_browser_running(profile)
    assert _make_browser("http://127.0.0.1:8771/").profile_path == profile
    assert (profile / "Default" / "Preferences").exists()


def _refuse_singleton_connection(self, address):
    raise ConnectionRefusedError(address)


def test_player_hints_to_installed_pi_widevine(monkeypatch, tmp_path):
    """! @brief Verify that player hints to installed pi widevine.
    @param monkeypatch Pytest fixture that restores patched objects and environment variables.
    @param tmp_path Isolated directory for temporary files created by the test.
    """
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    cdm = tmp_path / "system" / "WidevineCdm"
    library = cdm / "_platform_specific" / "linux_arm64" / "libwidevinecdm.so"
    library.parent.mkdir(parents=True)
    library.touch()
    (cdm / "manifest.json").touch()
    monkeypatch.setattr(spotify_local_player_factory, "SYSTEM_WIDEVINE", cdm)

    browser = _make_browser("http://127.0.0.1:8771/")

    assert browser.profile_path is not None
    hint = browser.profile_path / "WidevineCdm" / "latest-component-updated-widevine-cdm"
    assert json.loads(hint.read_text(encoding="utf-8")) == {"Path": str(cdm)}
