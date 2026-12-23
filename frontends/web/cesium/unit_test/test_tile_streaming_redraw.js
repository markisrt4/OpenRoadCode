/* SPDX-License-Identifier: MIT */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const test = require('node:test');

test('unchanged tile membership does not redraw; changed membership removes stale entries', () => {
  const source=fs.readFileSync(path.join(__dirname,'../local_map_tiles.js'),'utf8');
  const start=source.indexOf('    const next = new Set(candidates.slice(0,4)');
  const end=source.indexOf('  const unbind =',start);
  assert.ok(start>=0 && end>start);
  let renders=0,pumps=0;
  const removed=[];
  const context={
    candidates:[{id:'a'},{id:'b'}],wanted:new Set(['a','b']),
    entries:new Map([['a',{id:'a'}],['b',{id:'b'}]]),
    remove:entry=>removed.push(entry.id),report(){},pump(){pumps++;},
    viewer:{scene:{requestRender(){renders++;}}}
  };
  const update=vm.runInNewContext('(function(){'+source.slice(start,end)+')',context);
  update();
  assert.equal(renders,0);
  context.candidates.reverse();
  update();
  assert.equal(renders,0);
  context.candidates=[{id:'b'},{id:'c'}];
  update();
  assert.equal(renders,1);
  assert.deepEqual(removed,['a']);
  assert.equal(context.entries.has('a'),false);
  assert.equal(pumps,3);
});
