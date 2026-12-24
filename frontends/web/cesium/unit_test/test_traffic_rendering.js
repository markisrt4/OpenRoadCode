/* SPDX-License-Identifier: MIT */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const test = require('node:test');

test('traffic snapshots update only changed entities and remove expired reports', () => {
  const source = fs.readFileSync(path.join(__dirname, '../viewer.js'), 'utf8');
  const start = source.indexOf('    const trafficState = new Map();');
  const end = source.indexOf('    function setCameraPose', start);
  assert.ok(start >= 0 && end > start);
  let renders = 0, positions = 0, samples = 0;
  const entities = new Map(), window = {};
  const viewer = {
    entities: {
      add(marker) { entities.set(marker.id, marker); return marker; },
      remove(marker) { entities.delete(marker.id); }
    },
    scene: {requestRender() { renders++; }}
  };
  const C = {
    Color: {ORANGE: 1, BLACK: 2},
    Cartesian2: class {},
    Cartesian3: {fromRadians(lon, lat, alt) { positions++; return {lon,lat,alt}; }}
  };
  const terrain = {heightAt() { samples++; return 20; }};
  vm.runInNewContext(source.slice(start,end), {window,viewer,C,terrain,traffic:new Map()});
  const report = {id:'abc',longitude_rad:1,latitude_rad:0.5,altitude_m:100,label:'ABC'};
  window.ORCUpdateTraffic([]);
  assert.equal(renders,0);
  window.ORCUpdateTraffic([report]);
  window.ORCUpdateTraffic([{...report}]);
  assert.equal(renders,1);
  assert.equal(positions,1);
  assert.equal(samples,0);
  window.ORCUpdateTraffic([{...report,label:'DEF'}]);
  assert.equal(renders,2);
  assert.equal(positions,1);
  assert.equal(entities.get('adsb:abc').label.text,'DEF');
  window.ORCUpdateTraffic([{...report,altitude_m:null}]);
  assert.equal(entities.get('adsb:abc').position.alt,28);
  assert.equal(samples,1);
  window.ORCUpdateTraffic([]);
  assert.equal(entities.size,0);
  assert.equal(renders,4);
  window.ORCUpdateTraffic([report]);
  assert.equal(entities.size,1);
  assert.equal(renders,5);
});
