/* SPDX-License-Identifier: MIT */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const test = require('node:test');

test('aircraft camera applies altitude and attitude, preserves look offset, and restores the map', () => {
  const events = {}, pointer = {};
  const window = {addEventListener: (name, listener) => events[name] = listener};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../aircraft_camera.js'), 'utf8'), {window});
  const canvas = {
    addEventListener: (name, listener) => pointer[name] = listener,
    setPointerCapture(id) { assert.equal(id, 1); },
    hasPointerCapture() { return true; },
    releasePointerCapture(id) { assert.equal(id, 1); }
  };
  let renders = 0;
  const views = [], input = {enableInputs:true};
  const positionWC = {x:8}, directionWC = {x:1}, upWC = {z:1};
  const viewer = {
    camera:{positionWC, directionWC, upWC, lookAtTransform(){}, setView:view => views.push(view)},
    scene:{canvas, screenSpaceCameraController:input, requestRender(){ renders++; }}
  };
  const C = {
    Cartesian3:{clone: value => ({...value}), fromRadians:(lon,lat,alt) => ({lon,lat,alt})},
    Matrix4:{IDENTITY:{}}, Math:{clamp:(n, lo, hi) => Math.min(hi,Math.max(lo,n))}
  };
  let virtual = true;
  const camera = window.ORCAircraftCamera(viewer, C, () => virtual);
  const update = {
    mode:'Cockpit', longitude_rad:-1.4, latitude_rad:0.7, altitude_m:2800,
    heading_rad:0.4, pitch_rad:0.1, roll_rad:-0.04
  };
  assert.equal(camera.update(null), true);
  assert.equal(renders, 0);
  assert.equal(camera.update(update), false);
  virtual = false;
  assert.equal(camera.update({...update,altitude_m:NaN}), false);
  assert.equal(camera.update({...update, mode:'Chase'}), true);
  assert.equal(camera.update({...update, mode:'Orbit', heading_rad:1.1}), true);
  assert.equal(views.at(-1).orientation.heading, 1.1);
  assert.equal(camera.update(update), true);
  const beforeDuplicate = views.length;
  const beforeRender = renders;
  assert.equal(camera.update({...update}), true);
  assert.equal(views.length, beforeDuplicate);
  assert.equal(renders, beforeRender);
  assert.equal(input.enableInputs, false);
  assert.equal(views.at(-1).destination.alt, 2800);
  assert.equal(views.at(-1).orientation.roll, -0.04);
  camera.update({...update, mode:'Free-look'});
  pointer.pointerdown({pointerId:1, button:0, clientX:100, clientY:100});
  pointer.pointermove({pointerId:1, clientX:120, clientY:105});
  assert.ok(Math.abs(views.at(-1).orientation.heading - 0.3) < 1e-8);
  camera.update({...update, mode:'Free-look', altitude_m:2810});
  assert.equal(views.at(-1).destination.alt, 2810);
  assert.ok(Math.abs(views.at(-1).orientation.heading - 0.3) < 1e-8);
  events.keydown({key:'Escape', preventDefault(){}, stopImmediatePropagation(){}});
  assert.equal(camera.consumeCancel(), true);
  assert.equal(camera.consumeCancel(), false);
  camera.update(null);
  assert.equal(input.enableInputs, true);
  assert.equal(views.at(-1).destination.x, positionWC.x);
  assert.equal(views.at(-1).orientation.up.z, upWC.z);
  const afterRestore = renders;
  camera.update(null);
  assert.equal(renders, afterRestore);
});
