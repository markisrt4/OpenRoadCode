/* SPDX-License-Identifier: MIT */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const test = require('node:test');

test('terrain coverage search matches exhaustive vertex selection', () => {
  const source=fs.readFileSync(path.join(__dirname,'../local_terrain.js'),'utf8');
  const start=source.indexOf('        const wanted=new Set();');
  const end=source.indexOf('        await Promise.all([...wanted].map(loadTile));',start);
  assert.ok(start>=0 && end>start);
  const rectangle={west:-1.5,east:-1.25,south:.5,north:.75};
  const catalog=[];
  for(let i=0;i<100;i++){
    const west=-1.55+i*.0037, south=.45+(i%17)*.018;
    catalog.push({west_rad:west,east_rad:west+.009,south_rad:south,
      north_rad:south+.012,minimum_zoom:i%15});
  }
  catalog.push({west_rad:rectangle.west,east_rad:rectangle.west,
    south_rad:rectangle.north,north_rad:rectangle.north});
  catalog.push({west_rad:-1.499,east_rad:-1.498,south_rad:.501,north_rad:.502});
  for(const level of [0,5,12,20]){
    const expected=new Set();
    for(let row=0;row<33;row++)for(let col=0;col<33;col++){
      const longitude=rectangle.west+(rectangle.east-rectangle.west)*col/32;
      const latitude=rectangle.north-(rectangle.north-rectangle.south)*row/32;
      for(const tile of catalog)if((tile.minimum_zoom||0)<=level &&
        longitude>=tile.west_rad && longitude<=tile.east_rad &&
        latitude>=tile.south_rad && latitude<=tile.north_rad)expected.add(tile);
    }
    const actual=vm.runInNewContext(source.slice(start,end)+'\n wanted;',
      {rectangle,catalog,level});
    assert.equal(actual.size,expected.size);
    for(const tile of expected)assert.ok(actual.has(tile));
  }
});
