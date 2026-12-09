/* SPDX-License-Identifier: MIT */
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const test = require('node:test');
const source = fs.readFileSync(path.join(__dirname, '../viewer.js'), 'utf8');
function section(start, end) {
  const a = source.indexOf(start), b = source.indexOf(end, a);
  assert.ok(a >= 0 && b > a);
  return source.slice(a,b);
}
test('hover picks latest pointer once per frame and cancels on shutdown', () => {
  let move, hide, next = 0;
  const pending = new Map(), picks = [], focused = [];
  const window = {
    requestAnimationFrame(fn) { pending.set(++next,fn); return next; },
    cancelAnimationFrame(id) { pending.delete(id); },
    addEventListener(name,fn) { assert.equal(name,'pagehide'); hide=fn; }
  };
  const viewer = {
    isDestroyed:()=>false,
    screenSpaceEventHandler:{setInputAction(fn){move=fn;}},
    scene:{pick(position){picks.push(position.x); return {id:{id:position.x}};}}
  };
  const C = {Cartesian2:{clone:(p,out)=>Object.assign(out||{},p)},ScreenSpaceEventType:{MOUSE_MOVE:1}};
  vm.runInNewContext(section('    let hoverFrame = null;', '    routeOverlay='),
    {window,viewer,C,closing:false,poiOverlay:{focus:id=>focused.push(id)}});
  const position={x:1};
  move({endPosition:position});
  position.x=2;
  move({endPosition:position});
  position.x=3;
  assert.equal(pending.size,1);
  const [id,fn]=pending.entries().next().value;
  pending.delete(id);
  fn();
  assert.deepEqual(picks,[2]);
  assert.deepEqual(focused,[2]);
  move({endPosition:{x:4}});
  hide();
  assert.equal(pending.size,0);
  assert.deepEqual(picks,[2]);
});
test('adaptive resolution ignores idle gaps and recovers within bounds', () => {
  let now=0, render, requests=0;
  const window={};
  const viewer={resolutionScale:1,scene:{
    postRender:{addEventListener(fn){render=fn;}},
    requestRender(){requests++;}
  }};
  const context={window,viewer,performance:{now:()=>now},flightActive:false};
  vm.runInNewContext(section('    let previousFrameTime = null;', "    window.ORCViewerStage = 'local-layers';"),context);
  function frames(count,interval){for(let i=0;i<count;i++){now+=interval;render();}}
  frames(300,50);
  assert.equal(viewer.resolutionScale,1);
  context.flightActive=true;
  frames(300,1000);
  assert.equal(viewer.resolutionScale,1);
  assert.equal(window.ORCRenderDiagnostics().frame_interval_ms,null);
  frames(100,50);
  assert.equal(viewer.resolutionScale,.875);
  frames(200,50);
  assert.equal(viewer.resolutionScale,.75);
  frames(600,16);
  assert.equal(viewer.resolutionScale,1);
  assert.equal(requests,4);
  assert.equal(window.ORCRenderDiagnostics().target_frame_rate,60);
});
