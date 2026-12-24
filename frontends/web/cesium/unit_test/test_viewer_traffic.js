/* SPDX-License-Identifier: MIT */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const test = require('node:test');

test('traffic updates only changed entities and removes expired state', () => {
  const source = fs.readFileSync(path.join(__dirname, '../viewer.js'), 'utf8');
  const start = source.indexOf('    const traffic = new Map();');
  const end = source.indexOf('    function setCameraPose', start);
  assert.ok(start >= 0 && end > start);
  const window = {}, markers = new Map();
  let renders = 0, positions = 0, samples = 0, ground = 10;
  const viewer = {
    entities: {
      add(marker) { markers.set(marker.id, marker); return marker; },
      remove(marker) { markers.delete(marker.id); }
    },
    scene: {requestRender() { renders++; }}
  };
  const C = {
    Color: {ORANGE: {}, BLACK: {}},
    Cartesian2: class {},
    Cartesian3: {fromRadians(lon, lat, alt) { positions++; return {lon, lat, alt}; }}
  };
  const terrain = {heightAt() { samples++; return ground; }};
  vm.runInNewContext(source.slice(start, end), {window, viewer, C, terrain});
  const update = window.ORCUpdateTraffic;
  const report = {id:'a', longitude_rad:1, latitude_rad:0.5, altitude_m:100, label:'A'};
  update([]);
  assert.equal(renders, 0);
  update([report]);
  update([{...report}]);
  assert.equal(renders, 1);
  assert.equal(positions, 1);
  assert.equal(samples, 0);
  update([{...report, label:'B'}]);
  assert.equal(markers.get('adsb:a').label.text, 'B');
  assert.equal(positions, 1);
  assert.equal(renders, 2);
  update([{...report, altitude_m:NaN}]);
  assert.equal(markers.get('adsb:a').position.alt, 18);
  ground = 20;
  update([{...report, altitude_m:NaN}]);
  assert.equal(markers.get('adsb:a').position.alt, 28);
  assert.equal(samples, 2);
  update([{...report, latitude_rad:NaN}]);
  assert.equal(markers.size, 0);
  const before = renders;
  update([]);
  assert.equal(renders, before);
  update([report]);
  assert.equal(markers.get('adsb:a').position.alt, 100);
  assert.equal(renders, before + 1);
});
