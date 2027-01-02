/* SPDX-License-Identifier: MIT */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const test = require('node:test');

test('terrain axis coverage agrees with exhaustive vertex search', () => {
  const source=fs.readFileSync(path.join(__dirname,'../local_terrain.js'),'utf8');
  const start=source.indexOf('        const longitudeAt=');
  const end=source.indexOf('        await Promise.all([...wanted].map(loadTile));',start);
  assert.ok(start>=0 && end>start);
  const rectangle={west:-1.5,east:-1.25,south:.5,north:.75};
  const level=12;
  const catalog=[
    {west_rad:-1.5,east_rad:-1.5,south_rad:.75,north_rad:.75},
    {west_rad:-1.4,east_rad:-1.3,south_rad:.6,north_rad:.7},
    {west_rad:-1.499,east_rad:-1.498,south_rad:.5,north_rad:.75},
    {west_rad:-1.5,east_rad:-1.25,south_rad:.5,north_rad:.75,minimum_zoom:13},
    {west_rad:-1.25,east_rad:-1.25,south_rad:.5,north_rad:.5}
  ];
  const wanted=new Set(), expected=new Set();
  vm.runInNewContext(source.slice(start,end),{rectangle,level,catalog,wanted});
  for(let row=0;row<33;row++)for(let col=0;col<33;col++){
    const lon=rectangle.west+(rectangle.east-rectangle.west)*col/32;
    const lat=rectangle.north-(rectangle.north-rectangle.south)*row/32;
    for(const tile of catalog)if((tile.minimum_zoom||0)<=level &&
      lon>=tile.west_rad && lon<=tile.east_rad &&
      lat>=tile.south_rad && lat<=tile.north_rad)expected.add(tile);
  }
  assert.deepEqual(wanted,expected);
  assert.equal(wanted.size,3);
});

test('unchanged tile membership does not request another render', () => {
  const source=fs.readFileSync(path.join(__dirname,'../local_map_tiles.js'),'utf8');
  const start=source.indexOf('    const next = new Set(candidates.slice(0,4)');
  const end=source.indexOf('  const unbind =',start);
  assert.ok(start>=0 && end>start);
  let renders=0, pumps=0;
  const context=vm.createContext({
    candidates:[{id:'a'},{id:'b'}],wanted:new Set(),entries:new Map(),
    report(){},pump(){pumps++;},remove(){},
    viewer:{scene:{requestRender(){renders++;}}}
  });
  const update=vm.runInContext('(function(){'+source.slice(start,end)+')',context);
  update();
  update();
  context.candidates.reverse();
  update();
  assert.equal(renders,1);
  context.candidates=[{id:'c'}];
  update();
  assert.equal(renders,2);
  assert.equal(pumps,4);
});
