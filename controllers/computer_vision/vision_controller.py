# SPDX-FileCopyrightText: 2026 Mark G. Russell
# SPDX-License-Identifier: MIT

"""Own camera capture and perception independently of GUI toolkits."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable

from common.logging.diagnostics import ComponentLog, diagnostic_action
from common.logging.structured import current_operation, operation
from controllers.computer_vision.camera_frame_processor import CameraFrameProcessor, CameraMode
from controllers.computer_vision.object_detector_if import DetectionFrame
from controllers.computer_vision.object_tracker_if import TrackFrame
from controllers.computer_vision.perception_worker import PerceptionWorker
from hardware_io.camera.camera_controls_if import CameraControlsIf, CameraProfile
from hardware_io.camera.camera_if import CameraFrame, CameraIf
from ui.ui_dispatcher_if import UiDispatcherIf
from ui.vision.vision_request_handler_if import VisionRequestHandlerIf
from ui.vision.vision_ui_if import VisionUiIf
from ui.vision.vision_ui_state import (
    VisionCameraMode,
    VisionImage,
    VisionLifecycle,
    VisionObject,
    VisionPixelFormat,
    VisionUiState,
)


class VisionController(VisionRequestHandlerIf):
    """Coordinate capture, preprocessing, inference, tracking, and UI state."""

    def __init__(
        self,
        dispatcher: UiDispatcherIf,
        ui: VisionUiIf,
        camera: CameraIf,
        controls: CameraControlsIf,
        processor: CameraFrameProcessor,
        worker: PerceptionWorker | None,
        *,
        source_label: str,
        prepare_model: Callable[[], object] | None = None,
        ai_unavailable_reason: str = "",
    ) -> None:
        self._diagnostics = ComponentLog("vision.session", "vision")
        self._operation_id = None
        self._dispatcher = dispatcher
        self._ui = ui
        self._camera = camera
        self._controls = controls
        self._processor = processor
        self._worker = worker
        self._source_label = source_label
        self._prepare_model = prepare_model
        self._lock = threading.RLock()
        self._generation = 0
        self._active = False
        self._closed = False
        self._ai_enabled = worker is not None
        self._hardware_profiles_available = True
        self._ai_unavailable_reason = ai_unavailable_reason or (
            "AI processing is not configured" if worker is None else ""
        )
        self._thread: threading.Thread | None = None
        self._pending_delivery: tuple[int, VisionUiState, str | None] | None = None
        self._delivery_scheduled = False
        self._camera_rate_hz = 0.0
        self._inference_rate_hz = 0.0
        self._last_capture_time = 0.0
        self._last_inference_time = 0.0
        self._last_processed_count = 0
        self._ui.set_vision_request_handler(self)
        self._ui.set_vision_state(self._state(VisionLifecycle.INACTIVE))

    @diagnostic_action("activate")
    def request_activate(self) -> None:
        """Start a new camera session when one is not already active."""
        with self._lock:
            if self._closed or self._active:
                return
            if self._thread is not None and self._thread.is_alive():
                raise RuntimeError("Previous camera session is still stopping")
            self._generation += 1
            generation = self._generation
            self._operation_id = current_operation()
            self._active = True
            self._reset_metrics()
            thread = threading.Thread(
                target=self._run,
                args=(generation, self._operation_id),
                name="VisionController",
                daemon=False,
            )
            self._thread = thread
            self._publish(generation, self._state(VisionLifecycle.STARTING, "Starting camera…"))
            try:
                thread.start()
            except Exception as error:
                self._active = False
                self._thread = None
                self._publish(
                    generation, self._state(VisionLifecycle.ERROR, f"Camera unavailable: {error}")
                )
                self._diagnostics.changed("lifecycle", "error", self._operation_id)
                raise
            self._diagnostics.changed("lifecycle", "starting", self._operation_id)

    @diagnostic_action("deactivate")
    def request_deactivate(self) -> None:
        """Stop the current session and invalidate all queued frame deliveries."""
        with self._lock:
            if not self._active:
                return
            self._active = False
            self._generation += 1
            generation = self._generation
            thread = self._thread
        # The capture thread owns release. Releasing OpenCV here can race read().
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=2.0)
        with self._lock:
            if thread is not None and thread.is_alive():
                self._diagnostics.failed("stop", operation_id=self._operation_id, reason="timeout")
            elif self._thread is thread:
                self._thread = None
                self._diagnostics.succeeded("stop", self._operation_id)
            if not self._closed:
                self._publish(generation, self._state(VisionLifecycle.INACTIVE))
            self._diagnostics.changed("lifecycle", "inactive", self._operation_id)

    def request_camera_mode(self, mode: VisionCameraMode) -> None:
        """Apply a semantic processing mode to the current or next session.

        @param mode Desired processing mode.
        """
        selected = VisionCameraMode(mode)
        with self._lock:
            if self._closed:
                return
            self._processor.set_mode(CameraMode(selected.value))
            self._diagnostics.changed("camera_mode", selected.value, self._operation_id)
            self._publish(self._generation, self._state(self._lifecycle()))

    def request_ai_enabled(self, enabled: bool) -> None:
        """Set the desired inference state.

        @param enabled True to submit frames for inference.
        """
        with self._lock:
            if self._closed:
                return
            self._ai_enabled = bool(enabled) and self._worker is not None
            self._diagnostics.changed("ai_enabled", self._ai_enabled, self._operation_id)
            self._publish(self._generation, self._state(self._lifecycle()))

    def close(self) -> None:
        """Release transient resources and permanently disconnect the UI."""
        self.request_deactivate()
        with self._lock:
            if self._closed:
                return
            self._closed = True
            self._generation += 1
            self._pending_delivery = None
        self._diagnostics.changed("lifecycle", "closed", self._operation_id)
        self._ui.set_vision_request_handler(None)

    def _run(self, generation: int, operation_id: str) -> None:
        with operation(operation_id):
            self._capture_session(generation)

    def _capture_session(self, generation: int) -> None:
        try:
            if self._prepare_model is not None and self._worker is not None:
                self._publish(
                    generation,
                    self._state(VisionLifecycle.STARTING, "Preparing vision model…"),
                )
                try:
                    self._prepare_model()
                except Exception as exc:
                    with self._lock:
                        if not self._is_current(generation):
                            return
                        self._diagnostics.failed("model_prepare", exc)
                        self._worker = None
                        self._ai_enabled = False
                        self._ai_unavailable_reason = str(exc)
                        self._prepare_model = None
                if not self._is_current(generation):
                    return
            self._camera.open()
            if not self._is_current(generation):
                self._diagnostics.emit(logging.DEBUG, "result_discarded")
                return
            self._controls.invalidate()
            self._hardware_profiles_available = True
            self._apply_hardware_profile(CameraProfile.DAY)
            if self._worker is not None:
                self._worker.start()
            with self._lock:
                self._last_processed_count = self._worker.processed_frames if self._worker else 0
            self._diagnostics.succeeded("capture_session")
            self._diagnostics.changed("lifecycle", "running")
            self._publish(generation, self._state(VisionLifecycle.RUNNING))
            while self._is_current(generation):
                frame = self._camera.read()
                if not self._is_current(generation):
                    break
                self._capture_frame(generation, frame)
        except Exception as exc:
            if self._is_current(generation):
                self._diagnostics.failed("capture_session", exc)
                self._diagnostics.changed("lifecycle", "error")
                with self._lock:
                    self._active = False
                self._publish(
                    generation,
                    self._state(VisionLifecycle.ERROR, f"Camera unavailable: {exc}"),
                )
        finally:
            cleanup_steps: tuple[tuple[str, Callable[[], None]], ...] = (
                ("restore_profile", self._controls.restore_day_defaults),
                ("camera_close", self._camera.close),
            )
            if self._worker is not None:
                cleanup_steps = (("worker_stop", self._worker.stop), *cleanup_steps)
            for stage, cleanup in cleanup_steps:
                try:
                    with self._diagnostics.action(stage):
                        cleanup()
                except Exception:
                    # Record failures while still releasing the other resources.
                    pass
            with self._lock:
                if generation == self._generation:
                    self._active = False
                if self._thread is threading.current_thread():
                    self._thread = None

    def _capture_frame(self, generation: int, frame: CameraFrame) -> None:
        now = time.perf_counter()
        with self._lock:
            elapsed = now - self._last_capture_time
            if self._last_capture_time > 0.0 and elapsed > 0.0:
                measured = 1.0 / elapsed
                self._camera_rate_hz = self._smooth(self._camera_rate_hz, measured, 0.1)
            self._last_capture_time = now
            processed = self._processor.process(frame.image)
            effective_mode = self._processor.last_effective_mode
            target_profile = (
                CameraProfile.LOW_LIGHT
                if effective_mode is CameraMode.LOW_LIGHT
                else CameraProfile.DAY
            )
            self._apply_hardware_profile(target_profile)
            self._diagnostics.changed("effective_profile", target_profile.value)
            ai_enabled = self._ai_enabled

        processed_frame = CameraFrame(processed, frame.timestamp_s, frame.sequence)
        worker = self._worker
        if ai_enabled and worker is not None:
            worker.submit(processed_frame)
            detection = worker.latest_result
            tracks = worker.latest_tracks
            self._update_inference_rate(now, worker.processed_frames)
        else:
            detection = None
            tracks = None
        image = self._to_ui_image(processed_frame)
        objects = self._objects(detection, tracks)
        latency_s = 0.0 if detection is None else detection.inference_time_ms / 1000.0
        self._publish(
            generation,
            self._state(
                VisionLifecycle.RUNNING,
                image=image,
                objects=objects,
                inference_latency_s=latency_s,
            ),
        )

    def _apply_hardware_profile(self, profile: CameraProfile) -> None:
        if self._hardware_profiles_available:
            try:
                if profile is CameraProfile.DAY:
                    self._controls.restore_day_defaults()
                else:
                    self._controls.apply(profile)
            except (OSError, RuntimeError) as exc:
                self._hardware_profiles_available = False
                self._diagnostics.failed("camera_profile", exc)

    def _update_inference_rate(self, now: float, processed_count: int) -> None:
        with self._lock:
            if processed_count == self._last_processed_count:
                return
            elapsed = now - self._last_inference_time
            delta = processed_count - self._last_processed_count
            if self._last_inference_time > 0.0 and elapsed > 0.0 and delta > 0:
                measured = delta / elapsed
                self._inference_rate_hz = self._smooth(self._inference_rate_hz, measured, 0.2)
            self._last_processed_count = processed_count
            self._last_inference_time = now

    def _state(
        self,
        lifecycle: VisionLifecycle,
        status_message: str = "",
        *,
        image: VisionImage | None = None,
        objects: tuple[VisionObject, ...] = (),
        inference_latency_s: float = 0.0,
    ) -> VisionUiState:
        with self._lock:
            requested = VisionCameraMode(self._processor.mode.value)
            effective = VisionCameraMode(self._processor.last_effective_mode.value)
            luminance = max(0.0, min(1.0, self._processor.last_luminance / 255.0))
            return VisionUiState(
                lifecycle=lifecycle,
                requested_mode=requested,
                effective_mode=effective,
                ai_enabled=self._ai_enabled,
                ai_available=self._worker is not None,
                camera_rate_hz=self._camera_rate_hz,
                inference_rate_hz=self._inference_rate_hz,
                inference_latency_s=inference_latency_s,
                luminance_ratio=luminance,
                source_label=self._source_label,
                status_message=status_message,
                image=image,
                objects=objects,
                ai_available=self._worker is not None,
                ai_unavailable_reason=self._ai_unavailable_reason,
            )

    def _publish(self, generation: int, state: VisionUiState) -> None:
        with self._lock:
            if self._closed or generation != self._generation:
                self._diagnostics.emit(logging.DEBUG, "result_discarded")
                return
            self._pending_delivery = (generation, state, current_operation() or self._operation_id)
            if self._delivery_scheduled:
                return
            self._delivery_scheduled = True
        try:
            self._dispatcher.dispatch_ui(self._deliver_pending)
            self._diagnostics.succeeded("dispatch")
        except Exception as error:
            self._diagnostics.failed("dispatch", error)
            with self._lock:
                self._delivery_scheduled = False
            raise

    def _deliver_pending(self) -> None:
        with self._lock:
            pending = self._pending_delivery
            self._pending_delivery = None
            self._delivery_scheduled = False
            if pending is None:
                return
            generation, state, operation_id = pending
            if self._closed or generation != self._generation:
                self._diagnostics.emit(logging.DEBUG, "result_discarded", operation_id)
                return
        with self._diagnostics.action("delivery", operation_id):
            self._ui.set_vision_state(state)

    def _is_current(self, generation: int) -> bool:
        with self._lock:
            return self._active and not self._closed and generation == self._generation

    def _lifecycle(self) -> VisionLifecycle:
        if self._closed or not self._active:
            return VisionLifecycle.INACTIVE
        return VisionLifecycle.RUNNING if self._camera.is_open else VisionLifecycle.STARTING

    def _reset_metrics(self) -> None:
        self._camera_rate_hz = 0.0
        self._inference_rate_hz = 0.0
        self._last_capture_time = 0.0
        self._last_inference_time = 0.0
        self._last_processed_count = self._worker.processed_frames if self._worker else 0

    @staticmethod
    def _smooth(previous: float, measured: float, weight: float) -> float:
        return measured if previous == 0.0 else (1.0 - weight) * previous + weight * measured

    @staticmethod
    def _to_ui_image(frame: CameraFrame) -> VisionImage:
        image = frame.image
        height, width = image.shape[:2]
        rgb_bytes = image[:, :, ::-1].tobytes()
        return VisionImage(
            width=width,
            height=height,
            stride_bytes=width * 3,
            pixel_format=VisionPixelFormat.RGB888,
            timestamp_s=frame.timestamp_s,
            sequence=frame.sequence,
            data=rgb_bytes,
        )

    @staticmethod
    def _objects(
        detection: DetectionFrame | None, tracks: TrackFrame | None
    ) -> tuple[VisionObject, ...]:
        if tracks is not None and tracks.tracks:
            return tuple(
                VisionObject(
                    label=track.label,
                    confidence=track.confidence,
                    x=track.x,
                    y=track.y,
                    width=track.width,
                    height=track.height,
                    track_id=track.track_id,
                    track_age_s=track.age_s,
                )
                for track in tracks.tracks
            )
        if detection is None:
            return ()
        return tuple(
            VisionObject(
                label=item.label,
                confidence=item.confidence,
                x=item.x,
                y=item.y,
                width=item.width,
                height=item.height,
            )
            for item in detection.detections
        )
