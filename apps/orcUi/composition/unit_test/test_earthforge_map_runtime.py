# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""! @brief Exercise the owner-thread runtime without Tk, EGL or a map pack."""

from concurrent.futures import ThreadPoolExecutor
from unittest.mock import ANY, Mock, call

import pytest

from apps.orcUi.earthforge_command_publisher import EarthForgeCommandPublisher
from apps.orcUi.earthforge_map_runtime import EarthForgeMapRuntime
from protocols.map_renderer.map_renderer_client import MapRendererClient
from ui.navigation.map_runtime_if import MapRuntimeState
from ui.theme import ThemeMode


class Scheduler:
    """! @brief Deterministic single-callback test scheduler."""

    def __init__(self):
        """! @brief Initialize the fake scheduler and failure switch.
        @param self Instance owning this operation.
        """
        self.pending = {}
        self.delays = []
        self.fail = False

    def after(self, delay, callback):
        """! @brief Record a single pending callback or simulate scheduling failure.
        @param self Instance owning this operation.
        @param delay Callback delay in milliseconds.
        @param callback Callback to schedule.
        """
        if self.fail:
            raise RuntimeError("schedule failed")
        assert not self.pending
        self.delays.append(delay)
        token = str(len(self.delays))
        self.pending[token] = callback
        return token

    def tick(self):
        """! @brief Execute the pending callback.
        @param self Instance owning this operation.
        """
        self.pending.popitem()[1]()


@pytest.fixture
def host(monkeypatch):
    """! @brief Construct a runtime with mocked native resources and deterministic scheduling.
    @param monkeypatch Pytest fixture for temporary environment and attribute changes.
    """
    for name in ("ORC_NO_NATIVE_MAP", "ORC_NO_OPENGL"):
        monkeypatch.delenv(name, raising=False)
    scheduler = Scheduler()
    publisher = EarthForgeCommandPublisher()
    client = MapRendererClient(publisher)
    events = Mock()
    events.surface.render.return_value = True
    events.surface.view.return_value = (-82, 43, 15, 50, 25)
    events.second.view.return_value = (-82, 43, 15, 50, 25)
    events.second.render.return_value = True
    events.create.return_value = events.surface
    events.cancel.side_effect = scheduler.pending.pop
    events.detach.side_effect = publisher.detach
    monkeypatch.setattr(publisher, "detach", events.detach)

    def replay():
        client.set_camera(42, -83, 12, 30, 20, follow_position=True)
        client.set_position(42, -83)

    events.replay.side_effect = replay
    runtime = EarthForgeMapRuntime(
        publisher,
        map_pack="pack",
        initial_view=(-83, 42, 12),
        replay=events.replay,
        after=scheduler.after,
        after_cancel=events.cancel,
        surface_factory=events.create,
        drain_deferred=events.drain,
    )
    return runtime, scheduler, events, client


def test_replay_commands_cadence_and_shutdown(host, monkeypatch):
    """! @brief Verify replay, frame cadence and idempotent shutdown.
    @param host Runtime fixture with mocked native resources and scheduler.
    @param monkeypatch Pytest fixture for temporary environment and attribute changes.
    """
    runtime, scheduler, events, client = host
    clock = Mock()
    monkeypatch.setattr("apps.orcUi.earthforge_map_runtime.time", clock)

    clock.monotonic.side_effect = [1, 1, 1.005, 1.017, 1.06]
    runtime.launch(10)
    runtime.launch(10)
    assert runtime.state == MapRuntimeState(running=True)
    assert events.mock_calls == [
        call.create(10, "pack", -83, 42, 12),
        call.replay(),
        call.surface.set_camera(-83, 42, 12, 30, 20, True),
        call.surface.set_position(-83, 42, None, None, None, False, ANY),
        call.surface.render(1),
    ]
    client.set_follow(False)
    scheduler.tick()
    assert events.mock_calls[-2:] == [call.surface.set_follow(False), call.surface.render(1.017)]
    assert scheduler.delays == [12, 1]
    runtime.stop()
    runtime.stop()
    assert events.mock_calls[-5:] == [
        call.cancel("2"),
        call.surface.view(),
        call.detach(),
        call.surface.close(),
        call.drain(),
    ]
    assert not scheduler.pending
    assert runtime.state == MapRuntimeState()


def test_drawable_replacement_and_stale_callbacks(host):
    """! @brief Verify camera retention and rejection of stale generation callbacks.
    @param host Runtime fixture with mocked native resources and scheduler.
    """
    runtime, scheduler, events, client = host
    runtime.launch(10)
    stale = scheduler.pending["1"]
    client.set_follow(False)
    events.create.return_value = events.second
    runtime.launch(11)
    assert events.mock_calls[5:12] == [
        call.cancel("1"),
        call.surface.set_follow(False),
        call.surface.view(),
        call.detach(),
        call.surface.close(),
        call.drain(),
        call.create(11, "pack", -83, 42, 12),
    ]
    events.second.set_follow.assert_not_called()
    events.second.set_camera.assert_called_with(-82, 43, 15, 50, 25, False)
    events.second.set_position.assert_called_once()
    stale()
    events.second.render.assert_called_once()
    late = scheduler.pending["2"]
    runtime.stop()
    late()
    assert not scheduler.pending
    events.second.render.assert_called_once()


@pytest.mark.parametrize("stage", ["create", "replay", "command", "render", "schedule"])
def test_failure_releases_resources_and_allows_retry(host, stage):
    """! @brief Verify cleanup and retry after each launch-stage failure.
    @param host Runtime fixture with mocked native resources and scheduler.
    @param stage Launch stage at which to inject failure.
    """
    runtime, scheduler, events, client = host
    if stage == "schedule":
        scheduler.fail = True
    elif stage == "render":
        events.surface.render.return_value = False
    elif stage == "command":
        events.surface.set_camera.side_effect = RuntimeError(stage)
    else:
        getattr(events, stage).side_effect = RuntimeError(stage)
    runtime.launch(10)
    assert not runtime.state.running and runtime.state.error
    events.drain.assert_called_once()
    assert events.detach.call_count == events.surface.close.call_count == int(stage != "create")
    assert not scheduler.pending
    scheduler.fail = False
    events.create.side_effect = events.surface.set_camera.side_effect = None
    events.replay.side_effect = None
    events.surface.render.return_value = True
    runtime.launch(10)
    assert runtime.state == MapRuntimeState(running=True)
    runtime.stop()


def test_frame_failure_and_failed_cancellation(host):
    """! @brief Verify cleanup continues after frame and cancellation failures.
    @param host Runtime fixture with mocked native resources and scheduler.
    """
    runtime, scheduler, events, client = host
    runtime.launch(10)
    events.surface.render.side_effect = RuntimeError("swap failed")
    scheduler.tick()
    assert runtime.state == MapRuntimeState(error="swap failed")
    assert not scheduler.pending
    events.surface.render.side_effect = None
    runtime.launch(11)
    events.cancel.side_effect = RuntimeError("cancel failed")
    events.surface.close.side_effect = RuntimeError("close failed")
    runtime.stop()
    assert runtime.state.error == "cancel failed; close failed"
    scheduler.tick()
    assert not scheduler.pending
    assert events.drain.call_count == 2


@pytest.mark.parametrize("flag", ["ORC_NO_NATIVE_MAP", "ORC_NO_OPENGL"])
def test_disabled_and_unsupported_theme(host, monkeypatch, flag, caplog):
    """! @brief Verify disabled rendering and unsupported theme diagnostics.
    @param host Runtime fixture with mocked native resources and scheduler.
    @param monkeypatch Pytest fixture for temporary environment and attribute changes.
    @param flag Environment flag disabling native rendering.
    @param caplog Pytest log capture fixture.
    """
    runtime, scheduler, events, client = host
    caplog.set_level("DEBUG")
    monkeypatch.setenv(flag, "1")
    runtime.launch(10)
    runtime.set_theme(ThemeMode.DARK)
    assert "does not support theme" in caplog.text
    assert not events.mock_calls and not scheduler.pending


def test_owner_only(host):
    """! @brief Verify runtime operations reject worker-thread calls.
    @param host Runtime fixture with mocked native resources and scheduler.
    """
    runtime, scheduler, events, client = host
    runtime.launch(10)
    with ThreadPoolExecutor(max_workers=1) as worker:
        for action in (lambda: runtime.launch(11), runtime.stop, scheduler.pending["1"]):
            with pytest.raises(RuntimeError, match="owner thread"):
                worker.submit(action).result()
    events.surface.render.assert_called_once()
    runtime.stop()
