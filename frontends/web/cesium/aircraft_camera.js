/* SPDX-License-Identifier: MIT */
window.ORCAircraftCamera = (viewer, C, virtualFlightActive) => {
    // Keep tracked and virtual flight inputs separate while sharing the same Cesium camera.
    const input = viewer.scene.screenSpaceCameraController;
    let trackedFrame = null, previousView = null, aircraftCancel = false, drag = null;
    let lookYaw = 0, lookPitch = 0;
    const trackedCanvas = viewer.scene.canvas;
    function applyAircraftCamera() {
      const frame = trackedFrame;
      const destination = C.Cartesian3.fromRadians(
        frame.longitude_rad, frame.latitude_rad, frame.altitude_m);
      viewer.camera.setView({destination, orientation:{
        heading:frame.heading_rad + lookYaw,
        pitch:C.Math.clamp(frame.pitch_rad + lookPitch, -1.55, 1.55),
        roll:frame.roll_rad
      }});
      viewer.scene.requestRender();
    }
    function clearDrag() {
      const id = drag?.id;
      drag = null;
      if (id !== undefined && trackedCanvas.hasPointerCapture(id)) {
        trackedCanvas.releasePointerCapture(id);
      }
    }
    function update(frame) {
      if (!frame) {
        if (!previousView && !trackedFrame) return true;
        if (previousView) {
          viewer.camera.lookAtTransform(C.Matrix4.IDENTITY);
          viewer.camera.setView({
            destination:previousView.position,
            orientation:{direction:previousView.direction, up:previousView.up}
          });
          input.enableInputs = previousView.inputs;
        }
        clearDrag();
        previousView = trackedFrame = null;
        viewer.scene.requestRender();
        return true;
      }
      if (virtualFlightActive() || !['Chase', 'Cockpit', 'Orbit', 'Free-look'].includes(frame.mode) ||
          ![frame.longitude_rad, frame.latitude_rad, frame.altitude_m,
            frame.heading_rad, frame.pitch_rad, frame.roll_rad].every(Number.isFinite)) return false;
      if (!previousView) {
        previousView = {
          position:C.Cartesian3.clone(viewer.camera.positionWC),
          direction:C.Cartesian3.clone(viewer.camera.directionWC),
          up:C.Cartesian3.clone(viewer.camera.upWC), inputs:input.enableInputs
        };
        viewer.camera.lookAtTransform(C.Matrix4.IDENTITY);
        input.enableInputs = false;
      }
      if (!trackedFrame || trackedFrame.mode !== frame.mode) {
        lookYaw = lookPitch = 0;
        clearDrag();
      }
      const unchanged = trackedFrame && ['mode', 'longitude_rad', 'latitude_rad',
        'altitude_m', 'heading_rad', 'pitch_rad', 'roll_rad'].every(key => trackedFrame[key] === frame[key]);
      trackedFrame = {...frame};
      if (!unchanged) applyAircraftCamera();
      return true;
    }
    trackedCanvas.addEventListener('pointerdown', event => {
      if (trackedFrame?.mode !== 'Free-look' || drag || event.button !== 0) return;
      drag = {id:event.pointerId, x:event.clientX, y:event.clientY};
      trackedCanvas.setPointerCapture(event.pointerId);
    });
    trackedCanvas.addEventListener('pointermove', event => {
      if (!drag || drag.id !== event.pointerId || trackedFrame?.mode !== 'Free-look') return;
      lookYaw -= (event.clientX - drag.x) * 0.005;
      lookPitch = C.Math.clamp(lookPitch + (event.clientY - drag.y) * 0.005, -1.55, 1.55);
      drag.x = event.clientX;
      drag.y = event.clientY;
      applyAircraftCamera();
    });
    for (const eventName of ['pointerup', 'pointercancel', 'lostpointercapture']) {
      trackedCanvas.addEventListener(eventName, event => {
        if (drag?.id === event.pointerId) drag = null;
      });
    }
    window.addEventListener('keydown', event => {
      if (trackedFrame && event.key === 'Escape') {
        aircraftCancel = true;
        event.preventDefault();
        event.stopImmediatePropagation();
      }
    }, true);
    function consumeCancel() {
      const result = aircraftCancel;
      aircraftCancel = false;
      return result;
    }
    return {update, consumeCancel};
};
